#!/usr/bin/env python3
"""Tiny stage timer for source-first rough-cut runs.

Records start/end wall-clock times per stage and renders a Markdown timing
table so every run has comparable numbers (including parallel stages, cache
hits and user review wait).

Examples:
  python stage_timer.py --log run/timing.json start "阶段1 格式审计" --note "docx 75 段"
  python stage_timer.py --log run/timing.json end   "阶段1 格式审计"
  python stage_timer.py --log run/timing.json report --markdown run/流程耗时记录.md
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

TZ = timezone(timedelta(hours=8))


def now():
    return datetime.now(TZ)


def load(path: Path):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"events": []}


def fmt_ts(t):
    return t.strftime("%H:%M:%S")


def fmt_dur(sec: float) -> str:
    sec = round(sec, 1)
    if sec < 60:
        return f"{sec:g}s"
    return f"{int(sec // 60)}m{sec % 60:04.1f}s"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("action", choices=["start", "end", "note", "report"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--note", default="")
    ap.add_argument("--markdown", type=Path)
    args = ap.parse_args()
    data = load(args.log)
    if args.action in ("start", "end", "note"):
        if not args.name:
            raise SystemExit("name is required")
        t = now()
        event = next((e for e in reversed(data["events"]) if e["name"] == args.name), None)
        if args.action == "start":
            data["events"].append({"name": args.name, "start": t.isoformat(), "note": args.note})
        elif args.action == "end":
            if event is None:
                raise SystemExit(f"no start event for {args.name}")
            event["end"] = t.isoformat()
            event["seconds"] = round((t - datetime.fromisoformat(event["start"])).total_seconds(), 1)
            if args.note:
                event["note"] = (event.get("note", "") + " " + args.note).strip()
        else:
            data["events"].append({"name": args.name, "at": t.isoformat(), "note": args.note})
        args.log.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{args.action} {args.name} @ {fmt_ts(t)}")
        return
    lines = ["# 流程耗时记录", ""]
    lines += ["| 阶段 | 开始 | 结束 | 用时 | 说明 |", "|---|---|---|---:|---|"]
    for e in data["events"]:
        if e.get("start") and e.get("end"):
            lines.append(
                f"| {e['name']} | {fmt_ts(datetime.fromisoformat(e['start']))} | "
                f"{fmt_ts(datetime.fromisoformat(e['end']))} | {fmt_dur(e.get('seconds', 0))} | {e.get('note', '')} |"
            )
        elif e.get("at"):
            lines.append(f"| {e['name']} | - | {fmt_ts(datetime.fromisoformat(e['at']))} | - | {e.get('note', '')} |")
        else:
            lines.append(f"| {e['name']} | {fmt_ts(datetime.fromisoformat(e['start']))} | 进行中 | - | {e.get('note', '')} |")
    text = "\n".join(lines) + "\n"
    if args.markdown:
        args.markdown.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
