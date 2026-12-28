#!/usr/bin/env python3
"""Subtract approved content-removal ranges from a kept-segment timeline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def subtract(
    start: float,
    end: float,
    removal_start: float,
    removal_end: float,
) -> list[tuple[float, float]]:
    if removal_end <= start or removal_start >= end:
        return [(start, end)]
    pieces = []
    if removal_start > start:
        pieces.append((start, min(end, removal_start)))
    if removal_end < end:
        pieces.append((max(start, removal_end), end))
    return [(left, right) for left, right in pieces if right > left]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--segments", required=True, type=Path)
    parser.add_argument("--removals", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--min-keep-seconds", type=float, default=0.08)
    args = parser.parse_args()

    segments = json.loads(args.segments.read_text(encoding="utf-8-sig"))
    removals = json.loads(args.removals.read_text(encoding="utf-8-sig"))
    if not isinstance(segments, list) or not segments:
        raise RuntimeError("segments must be a non-empty JSON array")
    if not isinstance(removals, list) or not removals:
        raise RuntimeError("removals must be a non-empty JSON array")

    normalized_removals = []
    for item in removals:
        start = float(item["start"])
        end = float(item["end"])
        if end <= start:
            raise RuntimeError("removal start must be before end")
        normalized_removals.append(
            {
                **item,
                "start": start,
                "end": end,
            }
        )
    normalized_removals.sort(key=lambda item: item["start"])

    output_segments = []
    removed_by_id = {
        str(item.get("id", index)): 0.0
        for index, item in enumerate(normalized_removals, start=1)
    }
    for segment_index, segment in enumerate(segments):
        pieces = [(float(segment["start"]), float(segment["end"]))]
        for removal_index, removal in enumerate(normalized_removals, start=1):
            next_pieces = []
            for left, right in pieces:
                next_pieces.extend(
                    subtract(left, right, removal["start"], removal["end"])
                )
            pieces = next_pieces
        for piece_index, (left, right) in enumerate(pieces):
            if right - left < args.min_keep_seconds:
                continue
            output_segments.append(
                {
                    "start": round(left, 3),
                    "end": round(right, 3),
                    "source_segment_index": segment_index,
                    "source_piece_index": piece_index,
                }
            )

    output_segments.sort(key=lambda item: item["start"])
    for removal in normalized_removals:
        removal_id = str(
            removal.get(
                "id",
                normalized_removals.index(removal) + 1,
            )
        )
        removed_by_id[removal_id] = round(
            removal["end"] - removal["start"],
            3,
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(output_segments, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report = {
        "input_segments": len(segments),
        "input_duration": round(
            sum(float(item["end"]) - float(item["start"]) for item in segments),
            3,
        ),
        "output_segments": len(output_segments),
        "output_duration": round(
            sum(
                float(item["end"]) - float(item["start"])
                for item in output_segments
            ),
            3,
        ),
        "removals": normalized_removals,
        "removed_duration": round(
            sum(item["end"] - item["start"] for item in normalized_removals),
            3,
        ),
        "output": str(args.output.resolve()),
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
