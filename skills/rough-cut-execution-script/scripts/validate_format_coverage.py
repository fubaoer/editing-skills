#!/usr/bin/env python3
"""Validate a rough-cut script manifest against a formatting ledger."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return "".join(
        char
        for char in text
        if not char.isspace() and unicodedata.category(char)[0] not in {"P", "S"}
    )


def ngrams(text: str, size: int) -> list[str]:
    if not text:
        return []
    if len(text) < size:
        return [text]
    return [text[index : index + size] for index in range(len(text) - size + 1)]


def coverage(target: str, source: str) -> float:
    if len(target) < 3:
        return 1.0 if target in source else 0.0
    target_ngrams = ngrams(target, 3)
    if not target_ngrams:
        return 1.0
    source_ngrams = set(ngrams(source, 3))
    covered = sum(1 for item in target_ngrams if item in source_ngrams)
    return covered / len(target_ngrams)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--json-report", type=Path)
    parser.add_argument("--threshold", type=float, default=0.70)
    parser.add_argument("--require-runs", action="store_true")
    args = parser.parse_args()

    ledger = load_json(args.ledger)
    manifest = load_json(args.manifest)
    errors: list[str] = []
    warnings: list[str] = []
    section_results: list[dict[str, Any]] = []

    paragraphs: dict[str, dict[str, Any]] = {}
    for paragraph in ledger.get("paragraphs", []):
        paragraph_id = str(paragraph.get("id", "")).strip()
        if not paragraph_id:
            errors.append("A ledger paragraph is missing an id.")
            continue
        if paragraph_id in paragraphs:
            errors.append(f"Duplicate paragraph id: {paragraph_id}")
            continue

        runs = paragraph.get("runs")
        if runs is None:
            text = str(paragraph.get("text", ""))
            fully_struck = bool(paragraph.get("fully_struck", False))
            eligible_text = "" if fully_struck else text
            struck_text = text if fully_struck else ""
            run_level = False
        else:
            eligible_parts: list[str] = []
            struck_parts: list[str] = []
            for run in runs:
                text = str(run.get("text", ""))
                if bool(run.get("strike", False)):
                    struck_parts.append(text)
                else:
                    eligible_parts.append(text)
            eligible_text = "".join(eligible_parts)
            struck_text = "".join(struck_parts)
            fully_struck = not normalize(eligible_text) and bool(normalize(struck_text))
            run_level = True
            supplied_fully_struck = paragraph.get("fully_struck")
            if supplied_fully_struck is not None and bool(supplied_fully_struck) != fully_struck:
                errors.append(
                    f"{paragraph_id}: fully_struck does not match its runs."
                )

        paragraphs[paragraph_id] = {
            **paragraph,
            "eligible_text": eligible_text,
            "struck_text": struck_text,
            "fully_struck": fully_struck,
            "run_level": run_level,
        }

    all_eligible = "".join(normalize(item["eligible_text"]) for item in paragraphs.values())
    all_struck = "".join(normalize(item["struck_text"]) for item in paragraphs.values())

    previous_spoken: list[tuple[str, str]] = []
    for section_index, section in enumerate(manifest.get("sections", []), start=1):
        section_id = str(section.get("id", section_index))
        spoken_raw = str(section.get("spoken", "")).strip()
        spoken = normalize(spoken_raw)
        source_ids = [str(value) for value in section.get("source_paragraph_ids", [])]
        missing_ids = [value for value in source_ids if value not in paragraphs]
        if missing_ids:
            errors.append(f"{section_id}: missing source paragraphs {missing_ids}")

        referenced = [paragraphs[value] for value in source_ids if value in paragraphs]
        fully_struck_refs = [
            item.get("id", "?") for item in referenced if item["fully_struck"]
        ]
        approved_exceptions = section.get("approved_strike_exceptions", [])
        approved_exception_ids: set[str] = set()
        approved_exception_ngrams: set[str] = set()
        approved_exception_text = ""
        for exception in approved_exceptions:
            exception_text = normalize(str(exception.get("text", "")))
            exception_ids = [
                str(value) for value in exception.get("source_paragraph_ids", [])
            ]
            if not bool(exception.get("confirmed", False)):
                errors.append(
                    f"{section_id}: strike exception is not explicitly confirmed"
                )
                continue
            if not exception_text or exception_text not in spoken:
                errors.append(
                    f"{section_id}: approved strike exception text is not present "
                    "in the spoken copy"
                )
                continue
            missing_exception_ids = [
                value for value in exception_ids if value not in paragraphs
            ]
            if missing_exception_ids or not exception_ids:
                errors.append(
                    f"{section_id}: invalid strike exception source ids "
                    f"{missing_exception_ids or exception_ids}"
                )
                continue
            exception_source = "".join(
                normalize(paragraphs[value]["struck_text"])
                for value in exception_ids
            )
            exception_coverage = coverage(exception_text, exception_source)
            if exception_coverage < 0.15:
                errors.append(
                    f"{section_id}: approved strike exception '{exception.get('text')}' "
                    f"has only {exception_coverage:.0%} support in the named source"
                )
                continue
            approved_exception_ids.update(exception_ids)
            approved_exception_ngrams.update(ngrams(exception_text, 4))
            approved_exception_text += exception_text

        unapproved_struck_refs = [
            value for value in fully_struck_refs if value not in approved_exception_ids
        ]
        if spoken and unapproved_struck_refs:
            errors.append(
                f"{section_id}: spoken copy references fully struck paragraphs "
                f"{unapproved_struck_refs}"
            )

        if spoken and not source_ids:
            errors.append(f"{section_id}: spoken copy has no source paragraph ids")

        for referenced_paragraph in referenced:
            if args.require_runs and not referenced_paragraph["run_level"]:
                errors.append(
                    f"{section_id}: {referenced_paragraph.get('id')} has no run-level formatting"
                )

        eligible = "".join(normalize(item["eligible_text"]) for item in referenced)
        coverage_source = eligible + approved_exception_text
        struck = "".join(normalize(item["struck_text"]) for item in referenced)
        local_coverage = coverage(spoken, coverage_source) if spoken else 1.0
        if spoken and local_coverage < args.threshold:
            errors.append(
                f"{section_id}: source coverage {local_coverage:.1%} is below "
                f"{args.threshold:.0%}"
            )

        leaked: list[str] = []
        for item in ngrams(spoken, 4):
            if (
                item not in approved_exception_ngrams
                and item in struck
                and item not in eligible
                and item not in all_eligible
            ):
                leaked.append(item)
        if leaked:
            errors.append(
                f"{section_id}: struck-text fragments leaked into spoken copy: "
                f"{sorted(set(leaked))[:6]}"
            )

        for card in section.get("visual_cards", []):
            card_ids = [str(value) for value in card.get("source_paragraph_ids", [])]
            card_refs = [paragraphs[value] for value in card_ids if value in paragraphs]
            has_fully_struck = any(item["fully_struck"] for item in card_refs)
            if has_fully_struck and not bool(card.get("confirmed_visual_exception", False)):
                errors.append(
                    f"{section_id}: visual card uses fully struck source without "
                    "confirmed_visual_exception"
                )

        if spoken:
            for previous_id, previous_text in previous_spoken:
                similarity = difflib.SequenceMatcher(
                    None, spoken, previous_text
                ).ratio()
                if similarity >= 0.82 and not bool(section.get("intentional_recap", False)):
                    warnings.append(
                        f"{section_id}: possible unapproved recap of section "
                        f"{previous_id} ({similarity:.0%} similarity)"
                    )
            previous_spoken.append((section_id, spoken))

        section_results.append(
            {
                "id": section_id,
                "source_paragraph_ids": source_ids,
                "fully_struck_references": fully_struck_refs,
                "approved_strike_exception_ids": sorted(approved_exception_ids),
                "coverage": round(local_coverage, 4),
                "struck_fragment_leaks": sorted(set(leaked)),
            }
        )

    result = {
        "ok": not errors,
        "errors": errors,
        "warnings": sorted(set(warnings)),
        "summary": {
            "paragraphs": len(paragraphs),
            "fully_struck_paragraphs": sum(
                1 for item in paragraphs.values() if item["fully_struck"]
            ),
            "sections": len(section_results),
            "eligible_characters": len(all_eligible),
            "struck_characters": len(all_struck),
        },
        "sections": section_results,
    }

    if args.json_report:
        args.json_report.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
