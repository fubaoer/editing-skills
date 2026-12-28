#!/usr/bin/env python3
"""Validate a source-first cut plan and merge only explicit safe groups."""

import argparse
import json
import sys
from pathlib import Path


HARD_BARRIERS = {"hard", "hard_barrier"}
UNCERTAIN_BARRIERS = {"uncertain"}
SOFT_BARRIERS = {"soft", "soft_merge"}


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def normalized_id(value):
    return str(value) if value not in (None, "") else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input", type=Path, required=True)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("-r", "--report", type=Path)
    parser.add_argument(
        "--allow-repeated-source",
        action="store_true",
        help="Allow intentional source-range reuse in different output clips.",
    )
    args = parser.parse_args()

    clips = json.loads(args.input.read_text(encoding="utf-8-sig"))
    if not isinstance(clips, list) or not clips:
        fail("input plan must be a non-empty JSON array")

    for clip in clips:
        clip_id = clip.get("clip_id", "<missing>")
        if "section" not in clip:
            fail(f"{clip_id}: missing section")
        try:
            start = float(clip["start"])
            end = float(clip["end"])
        except (KeyError, TypeError, ValueError) as exc:
            fail(f"{clip_id}: invalid start/end: {exc}")
        if start < 0 or end <= start:
            fail(f"{clip_id}: require 0 <= start < end")
        if "merge_with_previous" in clip and not isinstance(
            clip["merge_with_previous"], bool
        ):
            fail(f"{clip_id}: merge_with_previous must be a JSON boolean")

    repeated_ranges = []
    for index, current in enumerate(clips):
        for previous in clips[:index]:
            overlap = min(float(previous["end"]), float(current["end"])) - max(
                float(previous["start"]), float(current["start"])
            )
            if overlap > 0.001:
                repeated_ranges.append(
                    {
                        "previous_clip": previous.get("clip_id"),
                        "next_clip": current.get("clip_id"),
                        "overlap": round(overlap, 3),
                    }
                )
    if repeated_ranges and not args.allow_repeated_source:
        fail(
            "source ranges overlap; resolve them or pass "
            "--allow-repeated-source for an intentional recap"
        )

    output = []
    merged_joins = []
    rejected_merges = []
    for item_raw in clips:
        item = dict(item_raw)
        item.setdefault("source_clip_ids", [str(item.get("clip_id", ""))])
        if not output:
            output.append(item)
            continue

        previous = output[-1]
        requested = item.get("merge_with_previous", False) is True
        if not requested:
            output.append(item)
            continue

        same_section = int(previous["section"]) == int(item["section"])
        previous_speaker = normalized_id(previous.get("speaker_id"))
        current_speaker = normalized_id(item.get("speaker_id"))
        previous_take = normalized_id(previous.get("take_id"))
        current_take = normalized_id(item.get("take_id"))
        same_speaker = (
            previous_speaker is not None
            and current_speaker is not None
            and previous_speaker == current_speaker
        )
        same_take = (
            previous_take is not None
            and current_take is not None
            and previous_take == current_take
        )
        forward = float(item["start"]) >= float(previous["start"])
        barrier = str(item.get("boundary_before", "")).strip().lower()
        hard_barrier = barrier in HARD_BARRIERS
        uncertain_barrier = barrier in UNCERTAIN_BARRIERS
        soft_barrier = barrier in SOFT_BARRIERS
        overlap = min(float(previous["end"]), float(item["end"])) - max(
            float(previous["start"]), float(item["start"])
        )

        reasons = []
        if not same_section:
            reasons.append("section differs")
        if not same_speaker:
            reasons.append("speaker_id is missing or differs")
        if not same_take:
            reasons.append("take_id is missing or differs")
        if not forward:
            reasons.append("source order moves backward")
        if hard_barrier:
            reasons.append("boundary_before is hard")
        if uncertain_barrier:
            reasons.append("boundary_before is uncertain")
        elif not soft_barrier:
            reasons.append("boundary_before is not explicitly soft")
        if overlap > 0.001:
            reasons.append("source ranges overlap")

        if reasons:
            rejected_merges.append(
                {
                    "previous_clip": previous.get("clip_id"),
                    "next_clip": item.get("clip_id"),
                    "reasons": reasons,
                }
            )
            output.append(item)
            continue

        original_previous_id = previous.get("clip_id")
        original_next_id = item.get("clip_id")
        previous["end"] = round(max(float(previous["end"]), float(item["end"])), 3)
        previous["script"] = str(previous.get("script", "")) + str(
            item.get("script", "")
        )
        previous["source_clip_ids"] = list(previous.get("source_clip_ids", [])) + list(
            item.get("source_clip_ids", [])
        )
        previous["clip_id"] = f"{original_previous_id}+{original_next_id}"
        merged_joins.append(
            {
                "previous_clip": original_previous_id,
                "next_clip": original_next_id,
                "result_clip": previous["clip_id"],
            }
        )

    report = {
        "input": str(args.input),
        "output": str(args.output),
        "input_clips": len(clips),
        "output_clips": len(output),
        "merged_joins": merged_joins,
        "rejected_merges": rejected_merges,
        "repeated_source_ranges": repeated_ranges,
        "duration": round(
            sum(float(item["end"]) - float(item["start"]) for item in output),
            3,
        ),
        "merge_policy": "explicit_only",
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
