#!/usr/bin/env python3
"""Append a clean final spoken-copy section to a Markdown execution script."""

import argparse
import re
from pathlib import Path


SECTION_RE = re.compile(r"^###\s+(\d{2})\s+(.+)$", re.MULTILINE)
SUMMARY_HEADER = "## 六、最终完整口播汇总"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input", type=Path, required=True)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()

    text = args.input.read_text(encoding="utf-8-sig")
    text = text.split(SUMMARY_HEADER, 1)[0].rstrip()
    matches = list(SECTION_RE.finditer(text))
    spoken_sections = []

    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        block = text[start:end]
        spoken_match = re.search(
            r"\*\*甲方目标口播\*\*\s*\n+\s*(.*?)\s*(?=\n\*\*|\Z)",
            block,
            flags=re.DOTALL,
        )
        if not spoken_match:
            spoken_match = re.search(
                r"\*\*口播\*\*\s*\n+\s*(.*?)\s*(?=\n\*\*|\Z)",
                block,
                flags=re.DOTALL,
            )
        if not spoken_match:
            continue
        spoken = spoken_match.group(1).strip()
        if spoken == "无。":
            continue
        spoken_sections.append((match.group(1), match.group(2).strip(), spoken))

    lines = [
        SUMMARY_HEADER,
        "",
        "以下按最终顺序连续展示全部口播，不包含时间码、剪辑提示和状态。",
        "",
    ]
    for section_id, title, spoken in spoken_sections:
        lines.extend([f"### {section_id} {title}", "", spoken, ""])

    output = args.output or args.input
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        (text + "\n\n" + "\n".join(lines)).rstrip() + "\n",
        encoding="utf-8",
    )
    print(output)
    print(f"spoken_sections={len(spoken_sections)}")


if __name__ == "__main__":
    main()
