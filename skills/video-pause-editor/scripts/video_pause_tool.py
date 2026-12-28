from __future__ import annotations

import argparse
import difflib
import json
import os
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

try:
    import numpy as np
except ImportError as exc:
    raise SystemExit(
        "numpy is required. Use the runtime described in references/runtime.md."
    ) from exc


SAMPLE_RATE = 16000
KNOWN_FFMPEG = (
    Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
)
KNOWN_MODEL_DIR = Path(
    os.environ.get(
        "VIDEO_PAUSE_WHISPER_MODEL_DIR",
        str(Path.home() / ".cache" / "whisper"),
    )
)
PUNCTUATION = set("，。！？；,.!?;:：、")

try:
    from opencc import OpenCC

    CHINESE_CONVERTER = OpenCC("t2s")
except ImportError:
    CHINESE_CONVERTER = None


def resolve_ffmpeg(explicit: str | None) -> str:
    candidates = [
        explicit,
        os.environ.get("VIDEO_PAUSE_FFMPEG"),
        shutil.which("ffmpeg"),
        str(KNOWN_FFMPEG) if KNOWN_FFMPEG.exists() else None,
    ]
    for candidate in candidates:
        if candidate:
            return candidate
    raise SystemExit("FFmpeg was not found. Set VIDEO_PAUSE_FFMPEG.")


def resolve_ffprobe(ffmpeg: str) -> str:
    ffmpeg_path = Path(ffmpeg)
    sibling_candidates = [
        ffmpeg_path.with_name("ffprobe.exe"),
        ffmpeg_path.with_name("ffprobe"),
    ]
    for candidate in sibling_candidates:
        if candidate.exists():
            return str(candidate)
    discovered = shutil.which("ffprobe")
    if discovered:
        return discovered
    raise SystemExit("FFprobe was not found next to FFmpeg or on PATH.")


def probe_frame_rate(video: Path, ffprobe: str) -> float:
    process = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=avg_frame_rate",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video),
        ],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if process.returncode != 0:
        raise RuntimeError(process.stderr.strip() or "FFprobe frame-rate query failed")
    rate = process.stdout.strip()
    if "/" in rate:
        numerator, denominator = rate.split("/", 1)
        return float(numerator) / float(denominator)
    return float(rate)


def resolve_model_dir(explicit: str | None) -> str | None:
    candidates = [
        explicit,
        os.environ.get("VIDEO_PAUSE_WHISPER_MODEL_DIR"),
        str(KNOWN_MODEL_DIR) if KNOWN_MODEL_DIR.exists() else None,
    ]
    for candidate in candidates:
        if candidate:
            return str(Path(candidate).expanduser().resolve())
    return None


def resolve_device(requested: str) -> str:
    if requested != "auto":
        return requested
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def run_command(command: list[str]) -> None:
    process = subprocess.run(
        command,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if process.returncode != 0:
        detail = process.stderr.strip() or process.stdout.strip()
        raise RuntimeError(f"Command failed:\n{' '.join(command)}\n\n{detail}")


def extract_audio(video: Path, output: Path, ffmpeg: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    run_command(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            str(output),
        ]
    )


def load_wave(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError("Expected 16-bit PCM WAV")
        sample_rate = wav.getframerate()
        channels = wav.getnchannels()
        raw = wav.readframes(wav.getnframes())
    audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    return audio, sample_rate


def transcribe(
    audio_path: Path,
    language: str,
    model_name: str,
    model_dir: str | None,
    device: str,
) -> dict[str, Any]:
    try:
        import torch
        import whisper
    except ImportError as exc:
        raise SystemExit(
            "Whisper and torch are required. Use references/runtime.md."
        ) from exc

    resolved_device = resolve_device(device)
    model = whisper.load_model(
        model_name,
        device=resolved_device,
        download_root=model_dir,
    )
    result = model.transcribe(
        str(audio_path),
        task="transcribe",
        language=None if language == "auto" else language,
        word_timestamps=True,
        verbose=False,
        temperature=0.0,
        condition_on_previous_text=False,
        fp16=resolved_device == "cuda" and torch.cuda.is_available(),
    )
    result["_video_pause_device"] = resolved_device
    result["_video_pause_model"] = model_name
    return result


def normalized_words(result: dict[str, Any]) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for segment in result.get("segments", []):
        for word in segment.get("words", []):
            start = float(word.get("start", 0.0))
            end = float(word.get("end", 0.0))
            token = str(word.get("word", "")).strip()
            if token and end > start:
                words.append({"start": start, "end": end, "word": token})
    return words


def group_phrases(
    words: list[dict[str, Any]],
    min_pause: float,
    max_phrase_gap: float,
) -> list[dict[str, Any]]:
    phrases: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []

    def flush() -> None:
        if not current:
            return
        phrases.append(
            {
                "start": current[0]["start"],
                "end": current[-1]["end"],
                "words": [item["word"] for item in current],
                "text": "".join(item["word"] for item in current),
            }
        )
        current.clear()

    for index, word in enumerate(words):
        current.append(word)
        next_gap = (
            words[index + 1]["start"] - word["end"]
            if index + 1 < len(words)
            else 0.0
        )
        token_has_punctuation = bool(word["word"]) and word["word"][-1] in PUNCTUATION
        if token_has_punctuation or next_gap >= max_phrase_gap:
            flush()
    flush()

    if len(phrases) < 2:
        return phrases

    merged: list[dict[str, Any]] = [phrases[0]]
    for phrase in phrases[1:]:
        gap = phrase["start"] - merged[-1]["end"]
        if gap < min_pause:
            merged[-1]["end"] = phrase["end"]
            merged[-1]["words"].extend(phrase["words"])
            merged[-1]["text"] += phrase["text"]
        else:
            merged.append(phrase)
    return merged


def build_segments(
    phrases: list[dict[str, Any]],
    duration: float,
    head_guard: float,
    tail_guard: float,
) -> tuple[list[dict[str, float]], list[dict[str, Any]]]:
    segments: list[dict[str, float]] = []
    gaps: list[dict[str, Any]] = []

    for phrase in phrases:
        start = max(0.0, float(phrase["start"]) - head_guard)
        end = min(duration, float(phrase["end"]) + tail_guard)
        segments.append({"start": round(start, 3), "end": round(end, 3)})

    for left, right, segment_left, segment_right in zip(
        phrases, phrases[1:], segments, segments[1:]
    ):
        gap = float(right["start"]) - float(left["end"])
        removal = float(segment_right["start"]) - float(segment_left["end"])
        if gap >= 0.0 and removal > 0:
            gaps.append(
                {
                    "source_word_gap": round(gap, 3),
                    "cut_start": round(float(segment_left["end"]), 3),
                    "cut_end": round(float(segment_right["start"]), 3),
                    "removed_duration": round(removal, 3),
                    "left_text": left["text"].strip(),
                    "right_text": right["text"].strip(),
                }
            )
    return segments, gaps


def frame_level_summary(audio: np.ndarray, sample_rate: int) -> dict[str, float]:
    frame_length = max(32, int(sample_rate * 0.025))
    hop = max(16, int(sample_rate * 0.010))
    if audio.size < frame_length:
        audio = np.pad(audio, (0, frame_length - audio.size))
    count = 1 + (audio.size - frame_length) // hop
    frames = np.lib.stride_tricks.as_strided(
        audio,
        shape=(count, frame_length),
        strides=(audio.strides[0] * hop, audio.strides[0]),
        writeable=False,
    )
    rms = np.sqrt(np.mean(np.square(frames), axis=1) + 1e-12)
    db = 20.0 * np.log10(np.maximum(rms, 1e-9))
    return {
        "noise_floor_dbfs": round(float(np.percentile(db, 10)), 2),
        "median_dbfs": round(float(np.percentile(db, 50)), 2),
        "speech_level_dbfs": round(float(np.percentile(db, 90)), 2),
        "peak_dbfs": round(float(np.max(db)), 2),
    }


def normalize_text(text: str) -> str:
    if CHINESE_CONVERTER is not None:
        text = CHINESE_CONVERTER.convert(text)
    return "".join(
        char.lower()
        for char in text
        if char not in PUNCTUATION and not char.isspace()
    )


def write_analysis_report(
    path: Path,
    source: Path,
    duration: float,
    phrases: list[dict[str, Any]],
    segments: list[dict[str, float]],
    gaps: list[dict[str, Any]],
    frame_summary: dict[str, float],
) -> None:
    lines = [
        "# Pause Analysis",
        "",
        f"- Source: `{source}`",
        f"- Duration: `{duration:.2f}s`",
        f"- Estimated edit duration: `{sum(x['end'] - x['start'] for x in segments):.2f}s`",
        f"- Noise floor: `{frame_summary['noise_floor_dbfs']:.1f} dBFS`",
        "- Rule: preserve words first; compress only long, acoustically safe pauses.",
        "",
        "## Phrases",
        "",
        "| # | Start | End | Text |",
        "|---:|---:|---:|---|",
    ]
    for index, phrase in enumerate(phrases, start=1):
        lines.append(
            f"| {index} | {phrase['start']:.2f} | {phrase['end']:.2f} | "
            f"{phrase['text'].replace('|', '/')} |"
        )
    lines.extend(
        [
            "",
            "## Candidate Cuts",
            "",
            "| Removed | Left context | Right context | Source gap |",
            "|---:|---|---|---:|",
        ]
    )
    for gap in gaps:
        lines.append(
            f"| {gap['removed_duration']:.2f}s | "
            f"{gap['left_text'].replace('|', '/')} | "
            f"{gap['right_text'].replace('|', '/')} | "
            f"{gap['source_word_gap']:.2f}s |"
        )
    lines.extend(
        [
            "",
            "## Required Review",
            "",
            "- Check every phrase is covered.",
            "- Keep all short pauses below the configured minimum unchanged.",
            "- Re-transcribe the render and compare content words.",
            "- Move uncertain cuts outward by 100-200ms.",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def command_analyze(args: argparse.Namespace) -> None:
    source = args.input.resolve()
    out_dir = args.output.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = resolve_ffmpeg(args.ffmpeg)
    model_dir = resolve_model_dir(args.model_dir)
    audio_path = out_dir / "audio_16k.wav"
    extract_audio(source, audio_path, ffmpeg)
    audio, sample_rate = load_wave(audio_path)
    duration = audio.size / sample_rate

    result = transcribe(
        audio_path,
        args.language,
        args.model,
        model_dir,
        args.device,
    )
    (out_dir / "source_transcript.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "source_transcript.txt").write_text(
        result.get("text", "").strip(),
        encoding="utf-8",
    )

    words = normalized_words(result)
    if not words:
        raise SystemExit(
            "No word timestamps were produced. Re-run with a compatible Whisper model."
        )
    phrases = group_phrases(words, args.min_pause, args.max_phrase_gap)
    segments, gaps = build_segments(
        phrases,
        duration,
        args.head_guard,
        args.tail_guard,
    )
    if segments:
        segments[0]["start"] = round(max(0.0, segments[0]["start"]), 3)
        segments[-1]["end"] = round(min(duration, segments[-1]["end"]), 3)

    segments_path = out_dir / "draft_segments.json"
    segments_path.write_text(
        json.dumps(segments, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    analysis = {
        "source": str(source),
        "duration": round(duration, 3),
        "device": result.get("_video_pause_device"),
        "model": result.get("_video_pause_model"),
        "head_guard": args.head_guard,
        "tail_guard": args.tail_guard,
        "min_pause": args.min_pause,
        "frame_summary": frame_level_summary(audio, sample_rate),
        "phrases": phrases,
        "segments": segments,
        "candidate_gaps": gaps,
    }
    (out_dir / "analysis.json").write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_analysis_report(
        out_dir / "report.md",
        source,
        duration,
        phrases,
        segments,
        gaps,
        analysis["frame_summary"],
    )
    print(result.get("text", "").strip())
    print(f"Wrote {segments_path}")


def command_render(args: argparse.Namespace) -> None:
    source = args.input.resolve()
    output = args.output.resolve()
    segments = json.loads(args.segments.read_text(encoding="utf-8-sig"))
    if not segments:
        raise SystemExit("Segment list is empty")
    ffmpeg = resolve_ffmpeg(args.ffmpeg)
    ffprobe = resolve_ffprobe(ffmpeg)
    frame_rate = probe_frame_rate(source, ffprobe)

    filters: list[str] = []
    concat_inputs: list[str] = []
    for index, segment in enumerate(segments):
        start = float(segment["start"])
        end = float(segment["end"])
        duration = end - start
        if duration <= 0:
            raise SystemExit(f"Invalid segment {index}: start must be before end")
        fade = max(0.0, duration - args.fade)
        filters.append(
            f"[0:v]trim=start={start:.3f}:end={end:.3f},"
            f"setpts=PTS-STARTPTS[v{index}]"
        )
        filters.append(
            f"[0:a]atrim=start={start:.3f}:end={end:.3f},"
            f"asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={args.fade:.3f},"
            f"afade=t=out:st={fade:.3f}:d={args.fade:.3f}[a{index}]"
        )
        concat_inputs.append(f"[v{index}][a{index}]")

    filter_graph = ";".join(filters) + (
        ";"
        + "".join(concat_inputs)
        + f"concat=n={len(segments)}:v=1:a=1[outv][outa]"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    run_command(
        [
            ffmpeg,
            "-hide_banner",
            "-y",
            "-i",
            str(source),
            "-filter_complex",
            filter_graph,
            "-map",
            "[outv]",
            "-map",
            "[outa]",
            "-c:v",
            "libx264",
            "-preset",
            args.preset,
            "-crf",
            str(args.crf),
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-r",
            f"{frame_rate:.6f}",
            "-fps_mode",
            "cfr",
            "-movflags",
            "+faststart",
            str(output),
        ]
    )
    print(str(output))


def command_verify(args: argparse.Namespace) -> None:
    source = args.input.resolve()
    rendered = args.render.resolve()
    out_dir = args.output.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = resolve_ffmpeg(args.ffmpeg)
    model_dir = resolve_model_dir(args.model_dir)
    baseline = json.loads(args.source_transcript.read_text(encoding="utf-8-sig"))
    source_text = str(baseline.get("text", "")).strip()

    rendered_audio = out_dir / "rendered_audio_16k.wav"
    extract_audio(rendered, rendered_audio, ffmpeg)
    rendered_result = transcribe(
        rendered_audio,
        args.language,
        args.model,
        model_dir,
        args.device,
    )
    rendered_text = str(rendered_result.get("text", "")).strip()
    (out_dir / "rendered_transcript.json").write_text(
        json.dumps(rendered_result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "rendered_transcript.txt").write_text(rendered_text, encoding="utf-8")

    source_norm = normalize_text(source_text)
    rendered_norm = normalize_text(rendered_text)
    matcher = difflib.SequenceMatcher(None, source_norm, rendered_norm)
    similarity = matcher.ratio()
    changes: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal":
            changes.append(
                f"{tag}: source={source_norm[i1:i2]!r}, "
                f"rendered={rendered_norm[j1:j2]!r}"
            )

    verification = {
        "source": str(source),
        "rendered": str(rendered),
        "source_text": source_text,
        "rendered_text": rendered_text,
        "similarity": round(similarity, 4),
        "changes": changes,
        "review_required": similarity < 0.92 or bool(changes),
    }
    (out_dir / "verification.json").write_text(
        json.dumps(verification, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report = [
        "# Render Verification",
        "",
        f"- Transcript similarity: `{similarity:.1%}`",
        f"- Review required: `{verification['review_required']}`",
        "",
        "## Source",
        "",
        source_text,
        "",
        "## Rendered",
        "",
        rendered_text,
        "",
        "## Differences",
        "",
        *(changes or ["No text differences detected."]),
        "",
        "Re-transcription is a warning signal, not proof. Review any changed content word at the source boundary.",
    ]
    (out_dir / "verification.md").write_text("\n".join(report), encoding="utf-8")
    print(rendered_text)
    print(
        f"similarity={similarity:.4f} "
        f"review_required={verification['review_required']}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze, cut, and verify talking videos without swallowing words."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze")
    analyze.add_argument("-i", "--input", type=Path, required=True)
    analyze.add_argument("-o", "--output", type=Path, required=True)
    analyze.add_argument("--language", default="zh")
    analyze.add_argument("--model", default="medium")
    analyze.add_argument("--model-dir")
    analyze.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    analyze.add_argument("--ffmpeg")
    analyze.add_argument("--head-guard", type=float, default=0.08)
    analyze.add_argument("--tail-guard", type=float, default=0.12)
    analyze.add_argument("--min-pause", type=float, default=0.30)
    analyze.add_argument("--max-phrase-gap", type=float, default=0.75)
    analyze.set_defaults(func=command_analyze)

    render = subparsers.add_parser("render")
    render.add_argument("-i", "--input", type=Path, required=True)
    render.add_argument("-s", "--segments", type=Path, required=True)
    render.add_argument("-o", "--output", type=Path, required=True)
    render.add_argument("--ffmpeg")
    render.add_argument("--fade", type=float, default=0.008)
    render.add_argument("--preset", default="medium")
    render.add_argument("--crf", type=int, default=18)
    render.set_defaults(func=command_render)

    verify = subparsers.add_parser("verify")
    verify.add_argument("-i", "--input", type=Path, required=True)
    verify.add_argument("-r", "--render", type=Path, required=True)
    verify.add_argument("-s", "--source-transcript", type=Path, required=True)
    verify.add_argument("-o", "--output", type=Path, required=True)
    verify.add_argument("--language", default="zh")
    verify.add_argument("--model", default="medium")
    verify.add_argument("--model-dir")
    verify.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    verify.add_argument("--ffmpeg")
    verify.set_defaults(func=command_verify)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
