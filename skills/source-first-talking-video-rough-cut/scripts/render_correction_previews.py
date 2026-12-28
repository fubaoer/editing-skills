#!/usr/bin/env python3
"""Render isolated correction clips for review before replacing a full cut."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from render_source_first_plan import probe_source, run


def safe_name(value: str) -> str:
    normalized = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff._-]+", "_", value).strip("._")
    return normalized or "clip"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input", required=True, type=Path)
    parser.add_argument("-p", "--plan", required=True, type=Path)
    parser.add_argument("-o", "--output-dir", required=True, type=Path)
    parser.add_argument("--prefix", default="correction")
    parser.add_argument("--crf", type=int, default=18)
    parser.add_argument("--preset", default="medium")
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    if not isinstance(plan, list) or not plan:
        raise RuntimeError("correction plan must be a non-empty JSON array")

    source = probe_source(args.input)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    results = []

    for index, item in enumerate(plan, start=1):
        clip_id = str(item.get("clip_id", f"correction-{index:02d}"))
        label = str(item.get("label", "")).strip()
        start = float(item["start"])
        end = float(item["end"])
        if start < 0 or end <= start or end > source["duration"] + 0.05:
            raise RuntimeError(f"{clip_id}: invalid range {start:.3f}-{end:.3f}")

        duration = end - start
        filename = f"{safe_name(args.prefix)}_{safe_name(clip_id)}.mp4"
        output = args.output_dir / filename
        temp_output = args.output_dir / f".{filename}.{os.getpid()}.tmp.mp4"
        run(
            [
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
                    "channel_layouts=stereo,asetpts=PTS-STARTPTS"
                ),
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
                "-ar",
                str(source["sample_rate"]),
                "-ac",
                "2",
                "-movflags",
                "+faststart",
                str(temp_output),
            ]
        )
        os.replace(temp_output, output)
        rendered = probe_source(output)
        if abs(rendered["duration"] - duration) > 0.35:
            raise RuntimeError(
                f"{clip_id}: rendered duration {rendered['duration']:.3f}s "
                f"differs from planned {duration:.3f}s"
            )
        results.append(
            {
                "clip_id": clip_id,
                "label": label,
                "section": item.get("section"),
                "start": round(start, 3),
                "end": round(end, 3),
                "duration": round(rendered["duration"], 3),
                "path": str(output.resolve()),
                "sha256": file_sha256(output),
            }
        )

    report = {
        "source": str(args.input.resolve()),
        "source_duration": round(source["duration"], 3),
        "clips": results,
    }
    report_path = args.output_dir / "correction_previews.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(report_path)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
