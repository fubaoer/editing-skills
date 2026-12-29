#!/usr/bin/env python3
"""Build a fine-cut handoff package from an approved rough cut + its existing reverse transcript.

Skips the expensive Whisper re-transcription performed by
`video_pause_tool.py analyze`. Reuses the GPU reverse transcript produced during
rough-cut verification and computes the pause analysis directly.

Outputs into --output-dir:
  source_transcript.json / .txt   (schema compatible with video_pause_tool.py)
  audio_16k.wav                   (unless --audio-wav is given and reused)
  draft_segments.json             (segments keeping >= min_pause gaps protected)
  analysis.json / report.md       (same fields as video_pause_tool analyze)
  handoff_manifest.json           (inputs, timings, fingerprints)

Optional fine-cut master (no transcode, video/audio stream copy):
  --parts-dir + --plan + --master-out
  Concatenates the high-quality cached per-clip .mkv parts into one .mkv.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import time
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000
PUNCTUATION = set("，。！？；,.!?;:：、")


def run(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, text=True, encoding="utf-8", errors="replace", capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError("command failed:\n" + " ".join(cmd) + "\n" + (proc.stderr or proc.stdout))
    return proc.stdout


def probe_duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return float(out.strip())


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_wave(path: Path):
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError("Expected 16-bit PCM WAV")
        sr = wav.getframerate()
        channels = wav.getnchannels()
        raw = wav.readframes(wav.getnframes())
    audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    return audio, sr


def frame_level_summary(audio, sample_rate):
    frame_length = max(32, int(sample_rate * 0.025))
    hop = max(16, int(sample_rate * 0.010))
    if audio.size < frame_length:
        audio = np.pad(audio, (0, frame_length - audio.size))
    count = 1 + (audio.size - frame_length) // hop
    frames = np.lib.stride_tricks.as_strided(
        audio, shape=(count, frame_length),
        strides=(audio.strides[0] * hop, audio.strides[0]), writeable=False,
    )
    rms = np.sqrt(np.mean(np.square(frames), axis=1) + 1e-12)
    db = 20.0 * np.log10(np.maximum(rms, 1e-9))
    return {
        "noise_floor_dbfs": round(float(np.percentile(db, 10)), 2),
        "median_dbfs": round(float(np.percentile(db, 50)), 2),
        "speech_level_dbfs": round(float(np.percentile(db, 90)), 2),
        "peak_dbfs": round(float(np.max(db)), 2),
    }


def convert_transcript(source: dict) -> dict:
    segments = []
    texts = []
    for seg in source.get("segments", []):
        words = []
        for w in seg.get("words", []) or []:
            token = str(w.get("word", w.get("text", ""))).strip()
            start = float(w.get("start", 0.0))
            end = float(w.get("end", 0.0))
            if token and end > start:
                words.append({"start": round(start, 3), "end": round(end, 3), "word": token})
        text = str(seg.get("text", "")).strip()
        if text:
            texts.append(text)
        segments.append({
            "id": seg.get("id"),
            "start": round(float(seg.get("start", 0.0)), 3),
            "end": round(float(seg.get("end", 0.0)), 3),
            "text": text,
            "words": words,
        })
    return {
        "text": "".join(texts),
        "segments": segments,
        "_converted_from_existing_transcript": True,
    }


def normalized_words(result: dict) -> list[dict]:
    words = []
    for segment in result.get("segments", []):
        for word in segment.get("words", []):
            token = str(word.get("word", "")).strip()
            start = float(word.get("start", 0.0))
            end = float(word.get("end", 0.0))
            if token and end > start:
                words.append({"start": start, "end": end, "word": token})
    return words


def group_phrases(words: list[dict], min_pause: float, max_phrase_gap: float) -> list[dict]:
    phrases: list[dict] = []
    current: list[dict] = []

    def flush():
        if not current:
            return
        phrases.append({
            "start": current[0]["start"],
            "end": current[-1]["end"],
            "words": [item["word"] for item in current],
            "text": "".join(item["word"] for item in current),
        })
        current.clear()

    for index, word in enumerate(words):
        current.append(word)
        next_gap = words[index + 1]["start"] - word["end"] if index + 1 < len(words) else 0.0
        if (word["word"] and word["word"][-1] in PUNCTUATION) or next_gap >= max_phrase_gap:
            flush()
    flush()
    if len(phrases) < 2:
        return phrases
    merged = [phrases[0]]
    for phrase in phrases[1:]:
        gap = phrase["start"] - merged[-1]["end"]
        if gap < min_pause:
            merged[-1]["end"] = phrase["end"]
            merged[-1]["words"].extend(phrase["words"])
            merged[-1]["text"] += phrase["text"]
        else:
            merged.append(phrase)
    return merged


def build_segments(phrases, duration, head_guard, tail_guard):
    segments, gaps = [], []
    for phrase in phrases:
        segments.append({
            "start": round(max(0.0, float(phrase["start"]) - head_guard), 3),
            "end": round(min(duration, float(phrase["end"]) + tail_guard), 3),
        })
    for left, right, seg_left, seg_right in zip(phrases, phrases[1:], segments, segments[1:]):
        gap = float(right["start"]) - float(left["end"])
        removal = float(seg_right["start"]) - float(seg_left["end"])
        if gap >= 0.0 and removal > 0:
            gaps.append({
                "source_word_gap": round(gap, 3),
                "cut_start": round(float(seg_left["end"]), 3),
                "cut_end": round(float(seg_right["start"]), 3),
                "removed_duration": round(removal, 3),
                "left_text": left["text"].strip(),
                "right_text": right["text"].strip(),
            })
    return segments, gaps


def write_report(path: Path, source: Path, duration, phrases, segments, gaps, frame_summary):
    lines = [
        "# Pause Analysis (handoff reuse — no Whisper re-run)",
        "",
        f"- Source: `{source}`",
        f"- Duration: `{duration:.3f}s`",
        f"- Transcript: reused rough-cut reverse transcript",
        f"- Phrases: `{len(phrases)}`",
        f"- Segments: `{len(segments)}`",
        f"- Candidate gaps: `{len(gaps)}`",
        f"- Estimated edit duration: `{sum(x['end'] - x['start'] for x in segments):.3f}s`",
        f"- Noise floor: `{frame_summary['noise_floor_dbfs']:.1f} dBFS`",
        "",
        "## Candidate Cuts",
        "",
        "| # | Removed | Cut start | Cut end | Source gap | Left | Right |",
        "|---:|---:|---:|---:|---:|---|---|",
    ]
    for i, g in enumerate(gaps, 1):
        lines.append(
            f"| {i} | {g['removed_duration']:.2f}s | {g['cut_start']:.2f} | {g['cut_end']:.2f} | "
            f"{g['source_word_gap']:.2f}s | {g['left_text'].replace('|', '/')} | {g['right_text'].replace('|', '/')} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, required=True, help="approved rough cut mp4")
    ap.add_argument("--transcript", type=Path, required=True, help="existing reverse transcript JSON")
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--audio-wav", type=Path, help="existing 16k mono WAV to reuse")
    ap.add_argument("--min-pause", type=float, default=0.30)
    ap.add_argument("--max-phrase-gap", type=float, default=0.75)
    ap.add_argument("--head-guard", type=float, default=0.08)
    ap.add_argument("--tail-guard", type=float, default=0.12)
    ap.add_argument("--parts-dir", type=Path)
    ap.add_argument("--plan", type=Path)
    ap.add_argument("--master-out", type=Path)
    args = ap.parse_args()

    t0 = time.monotonic()
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    times = {}

    # 1. Convert transcript (seconds)
    t = time.monotonic()
    source = json.loads(args.transcript.read_text(encoding="utf-8-sig"))
    converted = convert_transcript(source)
    (out_dir / "source_transcript.json").write_text(
        json.dumps(converted, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "source_transcript.txt").write_text(converted["text"], encoding="utf-8")
    times["convert_transcript_s"] = round(time.monotonic() - t, 2)

    # 2. Audio (reuse or extract)
    t = time.monotonic()
    audio_path = out_dir / "audio_16k.wav"
    if args.audio_wav and args.audio_wav.exists():
        if args.audio_wav.resolve() != audio_path.resolve():
            shutil.copyfile(args.audio_wav, audio_path)
        audio_source = f"reused {args.audio_wav}"
    else:
        run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(args.input), "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
            "-c:a", "pcm_s16le", str(audio_path),
        ])
        audio_source = "extracted from input"
    audio, sample_rate = load_wave(audio_path)
    duration = audio.size / sample_rate
    times["audio_s"] = round(time.monotonic() - t, 2)

    # 3. Pause analysis
    t = time.monotonic()
    words = normalized_words(converted)
    if not words:
        raise SystemExit("No word timestamps in transcript")
    phrases = group_phrases(words, args.min_pause, args.max_phrase_gap)
    segments, gaps = build_segments(phrases, duration, args.head_guard, args.tail_guard)
    if segments:
        segments[0]["start"] = round(max(0.0, segments[0]["start"]), 3)
        segments[-1]["end"] = round(min(duration, segments[-1]["end"]), 3)
    frame_summary = frame_level_summary(audio, sample_rate)
    (out_dir / "draft_segments.json").write_text(
        json.dumps(segments, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    analysis = {
        "source": str(args.input.resolve()),
        "duration": round(duration, 3),
        "device": "handoff-reuse",
        "model": "existing reverse transcript",
        "audio_source": audio_source,
        "head_guard": args.head_guard,
        "tail_guard": args.tail_guard,
        "min_pause": args.min_pause,
        "max_phrase_gap": args.max_phrase_gap,
        "frame_summary": frame_summary,
        "phrases": phrases,
        "segments": segments,
        "candidate_gaps": gaps,
    }
    (out_dir / "analysis.json").write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_report(out_dir / "report.md", args.input, duration, phrases, segments, gaps, frame_summary)
    times["pause_analysis_s"] = round(time.monotonic() - t, 2)

    # 4. Optional fine-cut master (stream copy concat of high-quality parts)
    master_info = None
    if args.parts_dir and args.plan and args.master_out:
        t = time.monotonic()
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        parts = []
        for clip in plan:
            name = f"{clip['clip_id']}_{float(clip['start']):.3f}_{float(clip['end']):.3f}.mkv"
            candidate = args.parts_dir / name
            if not candidate.exists():
                # fallback: glob for clip id/start/end prefix
                matches = sorted(args.parts_dir.glob(f"{clip['clip_id']}_{float(clip['start']):.3f}_{float(clip['end']):.3f}*.mkv"))
                if not matches:
                    raise SystemExit(f"part missing for {clip['clip_id']}: {candidate}")
                candidate = matches[0]
            parts.append(candidate)
        concat_file = out_dir / "master_concat.txt"
        concat_file.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-map", "0:v:0", "-map", "0:a:0", "-c", "copy",
            str(args.master_out),
        ])
        master_duration = probe_duration(args.master_out)
        if abs(master_duration - duration) > 0.6:
            raise SystemExit(f"master duration mismatch: {master_duration:.3f} vs {duration:.3f}")
        master_info = {
            "path": str(args.master_out.resolve()),
            "duration": round(master_duration, 3),
            "size": args.master_out.stat().st_size,
            "sha256": sha256(args.master_out),
            "parts": len(parts),
            "method": "ffmpeg concat stream copy (no transcode)",
        }
        times["master_concat_s"] = round(time.monotonic() - t, 2)

    manifest = {
        "input": str(args.input.resolve()),
        "input_sha256": sha256(args.input),
        "transcript": str(args.transcript.resolve()),
        "transcript_sha256": sha256(args.transcript),
        "duration": round(duration, 3),
        "phrases": len(phrases),
        "segments": len(segments),
        "candidate_gaps": len(gaps),
        "estimated_edit_duration": round(sum(x["end"] - x["start"] for x in segments), 3),
        "times": times,
        "total_s": round(time.monotonic() - t0, 2),
        "master": master_info,
    }
    (out_dir / "handoff_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
