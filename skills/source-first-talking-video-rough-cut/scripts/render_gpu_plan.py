#!/usr/bin/env python3
"""GPU-priority renderer for a source-first plan (Windows Media Foundation h264_mf).

Companion to render_source_first_plan.py. It reuses the same plan JSON schema
([{clip_id, section, start, end}, ...]) and the same visual normalisation:
keep source frame size/fps, preserve aspect with pad (no crop/stretch), PCM
audio in .mkv intermediates, concatenate, then one final H.264/AAC MP4.

Encoder:
  * Windows only. Uses ffmpeg's `h264_mf` with `-hw_encoding true` (confirmed
    to select "NVIDIA H.264 Encoder MFT" on the RTX 2060 test machine).
  * `h264_nvenc` may fail on older NVIDIA drivers; use this script or update the
    driver before switching to nvenc.
  * Intermediates: h264_mf quality 100 / b:v 20M (near-transparent, larger
    files); final: h264_mf pc_vbr target --final-bitrate (default 3M), AAC 192k.
  * Validated vs CPU libx264 (same plan, 625s 1080p30 clip): SSIM 0.9881,
    PSNR 39.33 dB, GPU file ~8.7% larger at 3M target. Always run decode/black
    checks and (for delivery) a CPU x264 baseline comparison before adopting.

Cache: per-clip parts are reused by clip_id + range + intermediate settings.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path


def run(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, text=True, encoding="utf-8", errors="replace", capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError("command failed:\n" + " ".join(cmd) + "\n" + (proc.stderr or proc.stdout))
    return proc.stdout


def probe(path: Path) -> dict:
    raw = run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,width,height,avg_frame_rate,sample_rate,channels",
        "-of", "json", str(path),
    ])
    data = json.loads(raw)
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    audio = next(s for s in data["streams"] if s["codec_type"] == "audio")
    rate = str(video.get("avg_frame_rate", "30/1"))
    fps = float(rate.split("/")[0]) / float(rate.split("/")[1]) if "/" in rate else float(rate)
    return {
        "duration": float(data["format"]["duration"]),
        "width": int(video["width"]),
        "height": int(video["height"]),
        "fps": fps,
        "sample_rate": int(audio["sample_rate"]),
        "channels": int(audio["channels"]),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-i", "--input", type=Path, required=True)
    ap.add_argument("-p", "--plan", type=Path, required=True)
    ap.add_argument("-o", "--output", type=Path, required=True)
    ap.add_argument("--cache-dir", type=Path, required=True)
    ap.add_argument("--final-bitrate", default="3M")
    ap.add_argument("--final-audio-bitrate", default="192k")
    ap.add_argument("--intermediate-quality", type=int, default=100)
    ap.add_argument("--intermediate-bitrate", default="20M")
    ap.add_argument("--allow-repeated-source", action="store_true")
    args = ap.parse_args()

    source = probe(args.input)
    clips = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    if not isinstance(clips, list) or not clips:
        raise SystemExit("plan must be a non-empty JSON array")
    for i, clip in enumerate(clips):
        for prev in clips[:i]:
            overlap = min(float(clip["end"]), float(prev["end"])) - max(float(clip["start"]), float(prev["start"]))
            if overlap > 0.001 and not args.allow_repeated_source:
                raise SystemExit(f"source overlap {prev.get('clip_id')} / {clip.get('clip_id')}: {overlap:.3f}s")
        if float(clip["end"]) <= float(clip["start"]) or float(clip["end"]) > source["duration"] + 0.05:
            raise SystemExit(f"{clip.get('clip_id')}: invalid range")

    parts_dir = args.cache_dir.resolve() / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tag = f"q{args.intermediate_quality}_{args.intermediate_bitrate}"

    t_parts0 = time.monotonic()
    parts = []
    hit = 0
    for clip in clips:
        cid = str(clip.get("clip_id", len(parts) + 1))
        start, end = float(clip["start"]), float(clip["end"])
        part = parts_dir / f"{cid}_{start:.3f}_{end:.3f}_{tag}.mkv"
        if part.exists() and part.stat().st_size > 0:
            hit += 1
        else:
            run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{start:.3f}", "-i", str(args.input), "-t", f"{end - start:.3f}",
                "-map", "0:v:0", "-map", "0:a:0",
                "-vf",
                f"setpts=PTS-STARTPTS,fps={source['fps']:.6f},"
                f"scale={source['width']}:{source['height']}:force_original_aspect_ratio=decrease,"
                f"pad={source['width']}:{source['height']}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=nv12",
                "-af",
                f"aresample={source['sample_rate']},"
                f"aformat=sample_fmts=fltp:sample_rates={source['sample_rate']}:channel_layouts=stereo,"
                "asetpts=PTS-STARTPTS",
                "-c:v", "h264_mf", "-hw_encoding", "true",
                "-rate_control", "quality", "-quality", str(args.intermediate_quality),
                "-b:v", args.intermediate_bitrate, "-pix_fmt", "nv12",
                "-c:a", "pcm_s16le", "-ar", str(source["sample_rate"]), "-ac", "2",
                str(part),
            ])
        parts.append(part)
    t_parts = time.monotonic() - t_parts0

    concat_file = args.cache_dir.resolve() / "concat.txt"
    concat_file.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    t_final0 = time.monotonic()
    run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-map", "0:v:0", "-map", "0:a:0",
        "-vf", f"setpts=N/({source['fps']:.6f}*TB),fps={source['fps']:.6f}",
        "-c:v", "h264_mf", "-hw_encoding", "true",
        "-rate_control", "pc_vbr", "-b:v", args.final_bitrate, "-pix_fmt", "nv12",
        "-af", "aresample=async=1:first_pts=0",
        "-c:a", "aac", "-b:a", args.final_audio_bitrate,
        "-ar", str(source["sample_rate"]), "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(args.output),
    ])
    t_final = time.monotonic() - t_final0

    rendered = probe(args.output)
    expected = sum(float(c["end"]) - float(c["start"]) for c in clips)
    if abs(rendered["duration"] - expected) > 0.6:
        raise SystemExit(f"duration mismatch: actual {rendered['duration']:.3f}, expected {expected:.3f}")
    report = {
        "output": str(args.output.resolve()),
        "clips": len(clips),
        "cache_hits": hit,
        "cache_misses": len(clips) - hit,
        "expected_duration": round(expected, 3),
        "actual_duration": rendered["duration"],
        "parts_seconds": round(t_parts, 2),
        "final_concat_seconds": round(t_final, 2),
        "total_seconds": round(t_parts + t_final, 2),
        "final_bitrate_arg": args.final_bitrate,
        "encoder": "h264_mf -hw_encoding true (Media Foundation hardware)",
        "intermediate": f"h264_mf hw quality {args.intermediate_quality} b:v {args.intermediate_bitrate}",
        "cache_dir": str(args.cache_dir.resolve()),
    }
    (args.cache_dir.resolve() / "gpu_render_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
