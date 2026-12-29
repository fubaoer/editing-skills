#!/usr/bin/env python3
"""Bidirectional format coverage gate: unstruck source text must not go missing.

Complements the format-coverage validator. The original validator checks that
spoken copy is supported by the source and that strikethrough does not leak in.
This script checks the other direction: every unstruck, non-visual, non-locator
paragraph must be fully represented in the spoken copy of the section(s) that
reference it. It must pass before an HTML review page is delivered.

Usage:
  python validate_bidirectional_coverage.py \
    --ledger format_ledger.json \
    --manifest script_manifest.json \
    --json-report bidirectional_coverage_check.json

Optional classification overrides:
  --visual-prefix "标题：,主标题:,副标题:,【"
  --visual-paragraph p0002,p0003     # paragraphs explicitly marked visual-only
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

LOCATOR_RE = re.compile(r"^说话人\s*\d+\s*\d{1,2}:\d{2}(?::\d{2})?\s*")
DEFAULT_VISUAL_PREFIXES = ("标题：", "标题:", "主标题：", "主标题:", "副标题：", "副标题:", "【")


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return "".join(
        ch for ch in text
        if not ch.isspace() and unicodedata.category(ch)[0] not in {"P", "S"}
    )


def unstruck_text(paragraph: dict) -> str:
    runs = paragraph.get("runs")
    if runs is None:
        if paragraph.get("fully_struck"):
            return ""
        return str(paragraph.get("text", ""))
    return "".join(
        str(run.get("text", "")) for run in runs if not bool(run.get("strike", False))
    )


def classify(paragraph: dict, visual_paragraphs: set[str], visual_prefixes: tuple[str, ...]) -> str:
    if not str(paragraph.get("text", "")).strip():
        return "empty"
    if bool(paragraph.get("fully_struck", False)):
        return "fully_struck"
    unstruck = unstruck_text(paragraph).strip()
    if not unstruck or not norm(unstruck):
        return "locator_only"
    if paragraph.get("id") in visual_paragraphs:
        return "visual"
    stripped = LOCATOR_RE.sub("", unstruck).strip()
    if stripped.startswith(visual_prefixes):
        return "visual"
    if not norm(stripped):
        return "locator_only"
    return "spoken_required"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--json-report", type=Path)
    parser.add_argument("--visual-prefix", default=",".join(DEFAULT_VISUAL_PREFIXES))
    parser.add_argument("--visual-paragraph", default="")
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text(encoding="utf-8-sig"))
    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    visual_paragraphs = {p.strip() for p in args.visual_paragraph.split(",") if p.strip()}
    visual_prefixes = tuple(p for p in args.visual_prefix.split(",") if p)

    sections = manifest.get("sections", [])
    ref_by_section: dict[str, list[str]] = {}
    for section in sections:
        sid = str(section.get("id", ""))
        for pid in section.get("source_paragraph_ids", []):
            ref_by_section.setdefault(str(pid), []).append(sid)
    spoken_by_section = {
        str(section.get("id", "")): norm(str(section.get("spoken", "")))
        for section in sections
    }
    all_spoken = "".join(spoken_by_section.values())

    errors: list[str] = []
    rows = []
    for paragraph in ledger.get("paragraphs", []):
        pid = str(paragraph.get("id", "")).strip()
        kind = classify(paragraph, visual_paragraphs, visual_prefixes)
        if kind == "spoken_required":
            cleaned = LOCATOR_RE.sub("", unstruck_text(paragraph).strip())
            target = norm(cleaned)
            sections_for_pid = ref_by_section.get(pid, [])
            ok = bool(target) and target in all_spoken
            if not sections_for_pid:
                ok = False
                errors.append(f"{pid}: unstruck spoken paragraph is not referenced by any section")
            elif len(sections_for_pid) == 1:
                if target not in spoken_by_section.get(sections_for_pid[0], ""):
                    ok = False
                    errors.append(f"{pid}: unstruck text is not fully contained in section {sections_for_pid[0]}")
            else:
                joined = "".join(spoken_by_section.get(s, "") for s in sections_for_pid)
                if target not in joined:
                    ok = False
                    errors.append(f"{pid}: unstruck text is not fully contained in sections {sections_for_pid}")
            rows.append({
                "id": pid, "kind": kind, "sections": sections_for_pid, "ok": ok,
                "text": cleaned,
            })
        else:
            rows.append({"id": pid, "kind": kind, "sections": ref_by_section.get(pid, []), "ok": True})

    result = {
        "ok": not errors,
        "errors": errors,
        "summary": {
            "paragraphs": len(rows),
            "spoken_required": sum(1 for r in rows if r["kind"] == "spoken_required"),
            "fully_struck": sum(1 for r in rows if r["kind"] == "fully_struck"),
            "visual": sum(1 for r in rows if r["kind"] == "visual"),
            "locator_only": sum(1 for r in rows if r["kind"] == "locator_only"),
            "empty": sum(1 for r in rows if r["kind"] == "empty"),
        },
        "rows": rows,
    }
    if args.json_report:
        args.json_report.parent.mkdir(parents=True, exist_ok=True)
        args.json_report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("ok", "errors", "summary")}, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
