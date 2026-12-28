#!/usr/bin/env python3
"""Split long source clips into safe-pause render atoms for cache reuse."""

from __future__ import annotations

import argparse
import copy
import json
import math
from pathlib import Path


def word_text(word: dict) -> str:
    return str(word.get("word", word.get("text", ""))).strip()


def select_words(transcript: dict, start: float, end: float) -> list[dict]:
    words = []
    for segment in transcript.get("segments", []):
        for word in segment.get("words", []) or []:
            word_start = float(word["start"])
            word_end = float(word["end"])
            if (
                word_text(word)
                and word_end > word_start
                and word_start >= start - 0.001
                and word_end <= end + 0.001
            ):
                words.append(
                    {
                        "start": word_start,
                        "end": word_end,
                        "text": word_text(word),
                    }
                )
    words.sort(key=lambda item: (item["start"], item["end"]))
    return words


def split_words(
    words: list[dict],
    max_seconds: float,
    min_pause: float,
    min_atom_seconds: float,
    fallback_to_word_boundaries: bool,
) -> list[list[dict]]:
    if not words:
        return []
    duration = words[-1]["end"] - words[0]["start"]
    if duration <= max_seconds:
        return [words]

    atom_count = max(2, math.ceil(duration / max_seconds))
    target_size = duration / atom_count
    candidates = []
    for index in range(1, len(words)):
        pause = words[index]["start"] - words[index - 1]["end"]
        if pause < min_pause and not fallback_to_word_boundaries:
            continue
        left_duration = words[index - 1]["end"] - words[0]["start"]
        right_duration = words[-1]["end"] - words[index]["start"]
        if left_duration < min_atom_seconds or right_duration < min_atom_seconds:
            continue
        pause_bonus = pause * 4.0 if pause >= min_pause else -1.0
        score = pause_bonus - abs(left_duration - target_size)
        candidates.append((score, index, left_duration))

    if not candidates:
        return [words]

    target_candidates = [
        candidate
        for candidate in candidates
        if candidate[2] <= max_seconds + 0.25
    ]
    score, split_index, _ = max(target_candidates or candidates)
    left = words[:split_index]
    right = words[split_index:]
    left_result = split_words(
        left,
        max_seconds,
        min_pause,
        min_atom_seconds,
        fallback_to_word_boundaries,
    )
    right_result = split_words(
        right,
        max_seconds,
        min_pause,
        min_atom_seconds,
        fallback_to_word_boundaries,
    )
    return left_result + right_result


def split_clip(
    clip: dict,
    words: list[dict],
    groups: list[list[dict]],
) -> list[dict]:
    boundaries = [float(clip["start"])]
    for left, right in zip(groups, groups[1:]):
        boundaries.append(round((left[-1]["end"] + right[0]["start"]) / 2, 3))
    boundaries.append(float(clip["end"]))

    atoms = []
    atom_count = len(groups)
    for index, group in enumerate(groups):
        atom = copy.deepcopy(clip)
        parent_id = str(clip.get("clip_id", "clip"))
        atom["parent_clip_id"] = parent_id
        atom["clip_id"] = f"{parent_id}-A{index + 1:02d}"
        atom["atom_index"] = index + 1
        atom["atom_count"] = atom_count
        atom["start"] = round(boundaries[index], 3)
        atom["end"] = round(boundaries[index + 1], 3)
        atom["atom_text"] = "".join(word["text"] for word in group)
        atom["merge_with_previous"] = False
        atom["boundary_before"] = (
            "soft_internal_cache_split" if index else clip.get("boundary_before")
        )
        if index:
            previous = groups[index - 1]
            gap = max(0.0, group[0]["start"] - previous[-1]["end"])
            atom["cache_split_gap"] = round(gap, 3)
            atom["cache_split_kind"] = (
                "pause" if gap > 0.0 else "word_boundary"
            )
        atoms.append(atom)
    return atoms


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--transcript", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--max-seconds", type=float, default=20.0)
    parser.add_argument("--min-pause", type=float, default=0.35)
    parser.add_argument("--min-atom-seconds", type=float, default=2.0)
    parser.add_argument(
        "--require-pause",
        action="store_true",
        help=(
            "Refuse cache-only splits at word boundaries when no pause is "
            "available. By default, exact word boundaries are allowed because "
            "atoms are concatenated without dropping source time."
        ),
    )
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    transcript = json.loads(args.transcript.read_text(encoding="utf-8-sig"))
    if not isinstance(plan, list) or not plan:
        raise RuntimeError("plan must be a non-empty JSON array")

    atoms = []
    split_clips = []
    unsplittable = []
    original_duration = 0.0
    atom_duration = 0.0

    for clip in plan:
        start = float(clip["start"])
        end = float(clip["end"])
        duration = end - start
        original_duration += duration
        words = select_words(transcript, start, end)
        groups = split_words(
            words,
            args.max_seconds,
            args.min_pause,
            args.min_atom_seconds,
            not args.require_pause,
        )
        if len(groups) == 1:
            atoms.append(copy.deepcopy(clip))
            atom_duration += duration
            if duration > args.max_seconds:
                unsplittable.append(
                    {
                        "clip_id": clip.get("clip_id"),
                        "section": clip.get("section"),
                        "start": start,
                        "end": end,
                        "duration": round(duration, 3),
                        "reason": "no safe pause split below max-seconds",
                    }
                )
            continue

        clip_atoms = split_clip(clip, words, groups)
        atoms.extend(clip_atoms)
        atom_duration += sum(
            float(atom["end"]) - float(atom["start"]) for atom in clip_atoms
        )
        split_clips.append(
            {
                "clip_id": clip.get("clip_id"),
                "section": clip.get("section"),
                "duration": round(duration, 3),
                "atoms": len(clip_atoms),
                "atom_ids": [atom["clip_id"] for atom in clip_atoms],
            }
        )
        for atom in clip_atoms:
            atom_duration_value = float(atom["end"]) - float(atom["start"])
            if atom_duration_value > args.max_seconds:
                unsplittable.append(
                    {
                        "clip_id": atom["clip_id"],
                        "parent_clip_id": atom.get("parent_clip_id"),
                        "section": atom.get("section"),
                        "start": atom["start"],
                        "end": atom["end"],
                        "duration": round(atom_duration_value, 3),
                        "reason": "no additional safe pause below max-seconds",
                    }
                )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(atoms, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report = {
        "input_clips": len(plan),
        "output_atoms": len(atoms),
        "max_seconds": args.max_seconds,
        "min_pause": args.min_pause,
        "fallback_to_word_boundaries": not args.require_pause,
        "original_duration": round(original_duration, 3),
        "atom_duration": round(atom_duration, 3),
        "duration_delta": round(atom_duration - original_duration, 3),
        "split_clips": split_clips,
        "unsplittable": unsplittable,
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
