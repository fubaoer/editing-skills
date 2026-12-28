#!/usr/bin/env python3
"""Find script-external filler candidates with conservative risk labels."""

from __future__ import annotations

import argparse
import difflib
import json
import unicodedata
from pathlib import Path

try:
    from opencc import OpenCC

    CHINESE_CONVERTER = OpenCC("t2s")
except ImportError:
    CHINESE_CONVERTER = None


FILLERS = {
    "嗯",
    "啊",
    "呀",
    "哦",
    "诶",
    "欸",
    "吧",
    "呢",
    "嘛",
    "然后",
    "所以",
    "其实",
    "就是",
    "这个",
    "那个",
}


def normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text).lower()
    if CHINESE_CONVERTER is not None:
        value = CHINESE_CONVERTER.convert(value)
    return "".join(
        char
        for char in value
        if not char.isspace() and unicodedata.category(char)[0] not in {"P", "S"}
    )


def section_ranges(plan: dict) -> list[dict]:
    ranges = []
    cursor = 0.0
    for section in plan["sections"]:
        duration = float(section["estimated_duration"])
        ranges.append(
            {
                "section": str(section["id"]),
                "target": str(section["target"]),
                "start": cursor,
                "end": cursor + duration,
            }
        )
        cursor += duration
    return ranges


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--transcript", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--min-safe-boundary", type=float, default=0.08)
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    transcript = json.loads(args.transcript.read_text(encoding="utf-8-sig"))
    words = []
    for segment in transcript.get("segments", []):
        for word in segment.get("words", []) or []:
            text = str(word.get("word", word.get("text", ""))).strip()
            start = float(word.get("start", 0))
            end = float(word.get("end", 0))
            if text and end > start:
                words.append(
                    {
                        "start": start,
                        "end": end,
                        "word": text,
                        "normalized": normalize(text),
                    }
                )
    words.sort(key=lambda item: (item["start"], item["end"]))

    candidates = []
    unmatched_runs = []
    for section in section_ranges(plan):
        section_words = [
            word
            for word in words
            if word["start"] >= section["start"] - 0.001
            and word["end"] <= section["end"] + 0.001
        ]
        target = normalize(section["target"])
        actual = ""
        char_word = []
        for index, word in enumerate(section_words):
            actual += word["normalized"]
            char_word.extend([index] * len(word["normalized"]))
        matcher = difflib.SequenceMatcher(None, target, actual, autojunk=False)
        matched_actual = set()
        for block in matcher.get_matching_blocks():
            matched_actual.update(range(block.b, block.b + block.size))

        unmatched_by_word = {}
        for index, word in enumerate(section_words):
            positions = [
                position
                for position, word_index in enumerate(char_word)
                if word_index == index
            ]
            unmatched = sum(1 for position in positions if position not in matched_actual)
            if positions and unmatched / len(positions) >= 0.5:
                unmatched_by_word[index] = unmatched

        run = []
        for index in range(len(section_words) + 1):
            if index in unmatched_by_word:
                run.append(index)
                continue
            if run:
                previous = section_words[run[0] - 1] if run[0] > 0 else None
                following = (
                    section_words[run[-1] + 1]
                    if run[-1] + 1 < len(section_words)
                    else None
                )
                unmatched_runs.append(
                    {
                        "section": section["section"],
                        "start": section_words[run[0]]["start"],
                        "end": section_words[run[-1]]["end"],
                        "text": "".join(section_words[i]["word"] for i in run),
                        "left": previous["word"] if previous else "",
                        "right": following["word"] if following else "",
                        "gap_before": round(
                            section_words[run[0]]["start"] - previous["end"], 3
                        )
                        if previous
                        else 0.0,
                        "gap_after": round(
                            following["start"] - section_words[run[-1]]["end"], 3
                        )
                        if following
                        else 0.0,
                    }
                )
                run = []

        for index in unmatched_by_word:
            word = section_words[index]
            if normalize(word["word"]) not in FILLERS:
                continue
            previous = section_words[index - 1] if index > 0 else None
            following = (
                section_words[index + 1]
                if index + 1 < len(section_words)
                else None
            )
            gap_before = word["start"] - previous["end"] if previous else 0.0
            gap_after = following["start"] - word["end"] if following else 0.0
            min_gap = min(max(0.0, gap_before), max(0.0, gap_after))
            candidates.append(
                {
                    "section": section["section"],
                    "start": round(word["start"], 3),
                    "end": round(word["end"], 3),
                    "duration": round(word["end"] - word["start"], 3),
                    "word": word["word"],
                    "gap_before": round(gap_before, 3),
                    "gap_after": round(gap_after, 3),
                    "risk": (
                        "SAFE"
                        if min_gap >= args.min_safe_boundary
                        else "KEEP_MORE"
                    ),
                    "left": previous["word"] if previous else "",
                    "right": following["word"] if following else "",
                }
            )

    result = {
        "plan": str(args.plan.resolve()),
        "transcript": str(args.transcript.resolve()),
        "min_safe_boundary": args.min_safe_boundary,
        "candidates": candidates,
        "safe_count": sum(1 for item in candidates if item["risk"] == "SAFE"),
        "keep_more_count": sum(
            1 for item in candidates if item["risk"] == "KEEP_MORE"
        ),
        "candidate_duration": round(
            sum(item["duration"] for item in candidates), 3
        ),
        "safe_duration": round(
            sum(
                item["duration"]
                for item in candidates
                if item["risk"] == "SAFE"
            ),
            3,
        ),
        "unmatched_runs": unmatched_runs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "safe_count": result["safe_count"],
                "keep_more_count": result["keep_more_count"],
                "safe_duration": result["safe_duration"],
                "output": str(args.output.resolve()),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
