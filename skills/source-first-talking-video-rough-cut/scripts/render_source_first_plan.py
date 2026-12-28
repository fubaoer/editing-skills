#!/usr/bin/env python3
"""Render an ordered source-first plan from one video without fades."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def run(command: list[str]) -> str:
    process = subprocess.run(
        command,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if process.returncode != 0:
        detail = process.stderr.strip() or process.stdout.strip()
        raise RuntimeError(f"command failed:\n{' '.join(command)}\n\n{detail}")
    return process.stdout


def probe_source(source: Path) -> dict:
    raw = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,width,height,avg_frame_rate,"
            "sample_rate,channels",
            "-of",
            "json",
            str(source),
        ]
    )
    data = json.loads(raw)
    video = next(
        (stream for stream in data["streams"] if stream["codec_type"] == "video"),
        None,
    )
    audio = next(
        (stream for stream in data["streams"] if stream["codec_type"] == "audio"),
        None,
    )
    if video is None or audio is None:
        raise RuntimeError("source requires one video and one audio stream")
    rate = str(video.get("avg_frame_rate", "30/1"))
    if "/" in rate:
        numerator, denominator = rate.split("/", 1)
        fps = float(numerator) / float(denominator)
    else:
        fps = float(rate)
    return {
        "duration": float(data["format"]["duration"]),
        "width": int(video["width"]),
        "height": int(video["height"]),
        "fps": fps,
        "sample_rate": int(audio["sample_rate"]),
        "channels": int(audio["channels"]),
    }


def source_identity(source: Path) -> dict:
    resolved = source.resolve()
    stat = resolved.stat()
    return {
        "path": str(resolved),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def encoder_identity(source: dict, crf: int, preset: str) -> dict:
    return {
        "version": 1,
        "width": source["width"],
        "height": source["height"],
        "fps": round(source["fps"], 6),
        "sample_rate": source["sample_rate"],
        "channels": source["channels"],
        "crf": crf,
        "preset": preset,
        "video_codec": "libx264",
        "audio_codec": "pcm_s16le",
    }


def operation_cache_key(
    operation: dict,
    source_id: dict,
    encode_id: dict,
) -> str:
    if operation["kind"] == "source":
        clip = operation["clip"]
        payload = {
            "kind": "source",
            "source": source_id,
            "encoder": encode_id,
            "start": round(float(clip["start"]), 6),
            "end": round(float(clip["end"]), 6),
        }
    else:
        payload = {
            "kind": "black",
            "source": source_id,
            "encoder": encode_id,
            "duration": round(float(operation["duration"]), 6),
        }
    raw = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def validate_plan(
    clips: list[dict],
    source_duration: float,
    allow_repeated_source: bool,
) -> None:
    for index, clip in enumerate(clips):
        clip_id = clip.get("clip_id", index + 1)
        start = float(clip["start"])
        end = float(clip["end"])
        if start < 0 or end <= start or end > source_duration + 0.05:
            raise RuntimeError(
                f"{clip_id}: invalid range {start:.3f}-{end:.3f}"
            )
        for previous in clips[:index]:
            overlap = min(end, float(previous["end"])) - max(
                start, float(previous["start"])
            )
            if overlap > 0.001 and not allow_repeated_source:
                raise RuntimeError(
                    f"source overlap: {previous.get('clip_id')} and {clip_id} "
                    f"share {overlap:.3f}s"
                )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input", type=Path, required=True)
    parser.add_argument("-p", "--plan", type=Path, required=True)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--transition-after-section", type=int)
    parser.add_argument("--transition-duration", type=float, default=0.8)
    parser.add_argument(
        "--allow-repeated-source",
        action="store_true",
        help="Allow an intentional source recap, such as a cold-open reuse.",
    )
    parser.add_argument("--crf", type=int, default=18)
    parser.add_argument("--preset", default="medium")
    parser.add_argument(
        "--cache-dir",
        type=Path,
        help=(
            "Persist rendered PCM intermediates here and reuse unchanged "
            "clip ranges on later runs."
        ),
    )
    parser.add_argument(
        "--force-rerender",
        action="store_true",
        help="Ignore existing cached parts and replace them.",
    )
    args = parser.parse_args()

    clips = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    if not isinstance(clips, list) or not clips:
        raise RuntimeError("plan must be a non-empty JSON array")
    source = probe_source(args.input)
    source_id = source_identity(args.input)
    encode_id = encoder_identity(source, args.crf, args.preset)
    validate_plan(clips, source["duration"], args.allow_repeated_source)

    operations = []
    transition_added = False
    for index, clip in enumerate(clips):
        duration = float(clip["end"]) - float(clip["start"])
        if duration <= 0:
            raise RuntimeError(f"{clip.get('clip_id')}: zero duration")
        operations.append({"kind": "source", "clip": clip})

        is_transition = (
            args.transition_after_section is not None
            and int(clip["section"]) == args.transition_after_section
            and (
                index == len(clips) - 1
                or int(clips[index + 1]["section"])
                != args.transition_after_section
            )
        )
        if is_transition:
            transition_duration = args.transition_duration
            operations.append(
                {"kind": "black", "duration": transition_duration}
            )
            transition_added = True

    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(
        tempfile.mkdtemp(prefix="source_first_render_", dir=args.output.parent)
    )
    cache_parts_dir = None
    if args.cache_dir:
        cache_parts_dir = args.cache_dir.resolve() / "parts"
        cache_parts_dir.mkdir(parents=True, exist_ok=True)
    parts = []
    cache_hits = 0
    cache_misses = 0
    cache_entries = {}
    section_stats = {}
    try:
        common_output = [
            "-c:v",
            "libx264",
            "-preset",
            args.preset,
            "-crf",
            str(args.crf),
            "-pix_fmt",
            "yuv420p",
            "-video_track_timescale",
            "90000",
            "-c:a",
            "pcm_s16le",
            "-ar",
            str(source["sample_rate"]),
            "-ac",
            "2",
        ]
        for operation_index, operation in enumerate(operations):
            section_id = (
                str(operation["clip"].get("section"))
                if operation["kind"] == "source"
                else "transition"
            )
            stats = section_stats.setdefault(
                section_id,
                {"atoms": 0, "cache_hits": 0, "cache_misses": 0},
            )
            stats["atoms"] += 1
            cache_key = operation_cache_key(operation, source_id, encode_id)
            if cache_parts_dir is not None:
                part = cache_parts_dir / f"{cache_key}.mkv"
            else:
                part = temp_dir / f"part_{operation_index:04d}.mkv"

            cached = (
                cache_parts_dir is not None
                and not args.force_rerender
                and part.exists()
                and part.stat().st_size > 0
            )
            if cached:
                cache_hits += 1
                stats["cache_hits"] += 1
                parts.append(part)
                cache_entries[cache_key] = {
                    "file": part.name,
                    "size": part.stat().st_size,
                    "kind": operation["kind"],
                }
                continue

            if cache_parts_dir is not None:
                cache_misses += 1
                stats["cache_misses"] += 1
                render_part = (
                    cache_parts_dir
                    / f".{cache_key}.{os.getpid()}.{operation_index:04d}.tmp.mkv"
                )
            else:
                render_part = part

            if operation["kind"] == "black":
                duration = float(operation["duration"])
                command = [
                    "ffmpeg",
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    (
                        f"color=c=black:s={source['width']}x{source['height']}:"
                        f"r={source['fps']:.6f}:d={duration:.3f}"
                    ),
                    "-f",
                    "lavfi",
                    "-i",
                    (
                        "anullsrc=channel_layout=stereo:"
                        f"sample_rate={source['sample_rate']}"
                    ),
                    "-t",
                    f"{duration:.3f}",
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                ]
            else:
                clip = operation["clip"]
                start = float(clip["start"])
                end = float(clip["end"])
                duration = end - start
                command = [
                    "ffmpeg",
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-ss",
                    f"{start:.3f}",
                    "-i",
                    str(args.input),
                    "-t",
                    f"{duration:.3f}",
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0",
                    "-vf",
                    (
                        f"setpts=PTS-STARTPTS,fps={source['fps']:.6f},"
                        f"scale={source['width']}:{source['height']}:"
                        "force_original_aspect_ratio=decrease,"
                        f"pad={source['width']}:{source['height']}:"
                        "(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p"
                    ),
                    "-af",
                    (
                        f"aresample={source['sample_rate']},"
                        "aformat=sample_fmts=fltp:"
                        f"sample_rates={source['sample_rate']}:"
                        "channel_layouts=stereo,"
                        "asetpts=PTS-STARTPTS"
                    ),
                ]
            command.extend(common_output)
            command.append(str(render_part))
            run(command)

            if cache_parts_dir is not None:
                os.replace(render_part, part)
                cache_entries[cache_key] = {
                    "file": part.name,
                    "size": part.stat().st_size,
                    "kind": operation["kind"],
                }
            parts.append(part)

        if args.cache_dir:
            cache_root = args.cache_dir.resolve()
            manifest = {
                "version": 1,
                "source": source_id,
                "encoder": encode_id,
                "parts": cache_entries,
            }
            manifest_tmp = cache_root / "manifest.json.tmp"
            manifest_tmp.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            os.replace(manifest_tmp, cache_root / "manifest.json")

        concat_file = temp_dir / "concat.txt"
        concat_file.write_text(
            "".join(f"file '{part.as_posix()}'\n" for part in parts),
            encoding="utf-8",
        )
        run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-vf",
                (
                    f"setpts=N/({source['fps']:.6f}*TB),"
                    f"fps={source['fps']:.6f}"
                ),
                "-c:v",
                "libx264",
                "-preset",
                args.preset,
                "-crf",
                str(args.crf),
                "-pix_fmt",
                "yuv420p",
                "-af",
                "aresample=async=1:first_pts=0",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                str(source["sample_rate"]),
                "-ac",
                "2",
                "-shortest",
                "-movflags",
                "+faststart",
                str(args.output),
            ]
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    rendered = probe_source(args.output)
    expected = sum(
        float(clip["end"]) - float(clip["start"]) for clip in clips
    ) + (
        args.transition_duration
        if transition_added
        else 0.0
    )
    if abs(rendered["duration"] - expected) > 0.5:
        raise RuntimeError(
            f"rendered duration {rendered['duration']:.3f}s differs from "
            f"planned {expected:.3f}s"
        )
    print(args.output)
    print(
        json.dumps(
            {
                "duration": rendered["duration"],
                "expected_duration": expected,
                "clips": len(clips),
                "segments_rendered": len(parts),
                "cache_enabled": args.cache_dir is not None,
                "cache_dir": str(args.cache_dir.resolve())
                if args.cache_dir
                else None,
                "cache_hits": cache_hits,
                "cache_misses": cache_misses,
                "section_cache": dict(
                    sorted(
                        section_stats.items(),
                        key=lambda item: (
                            item[0] != "transition",
                            int(item[0]) if item[0].isdigit() else 0,
                        ),
                    )
                ),
                "transition_after_section": args.transition_after_section,
                "transition_duration": args.transition_duration
                if transition_added
                else 0,
                "allow_repeated_source": args.allow_repeated_source,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
