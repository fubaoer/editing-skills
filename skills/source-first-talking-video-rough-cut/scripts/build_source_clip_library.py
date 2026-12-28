#!/usr/bin/env python3
"""Build a lightweight source-audio library from Whisper word timestamps."""

import argparse
import json
from pathlib import Path


def split_long_chunk(
    words: list[dict],
    max_seconds: float,
    min_split_pause: float,
) -> list[list[dict]]:
    if not words:
        return []
    duration = float(words[-1]["end"]) - float(words[0]["start"])
    if duration <= max_seconds or len(words) < 3:
        return [words]

    candidates = []
    for index in range(1, len(words)):
        left_duration = float(words[index - 1]["end"]) - float(words[0]["start"])
        right_duration = float(words[-1]["end"]) - float(words[index]["start"])
        if left_duration < 0.45 or right_duration < 0.45:
            continue
        gap = float(words[index]["start"]) - float(words[index - 1]["end"])
        if gap >= min_split_pause:
            midpoint = (float(words[0]["start"]) + float(words[-1]["end"])) / 2
            boundary = (
                float(words[index - 1]["end"]) + float(words[index]["start"])
            ) / 2
            candidates.append((gap - abs(boundary - midpoint) * 0.01, index))

    if not candidates:
        return [words]

    _, split_index = max(candidates, key=lambda item: item[0])
    left = words[:split_index]
    right = words[split_index:]
    return split_long_chunk(left, max_seconds, min_split_pause) + split_long_chunk(
        right, max_seconds, min_split_pause
    )


def collect_segment_chunks(
    transcript: dict,
    max_seconds: float,
    min_split_pause: float,
) -> list[dict]:
    all_words = []
    for segment_index, segment in enumerate(transcript.get("segments", []), start=1):
        for word in segment.get("words", []):
            start = float(word["start"])
            end = float(word["end"])
            text = str(word.get("word", "")).strip()
            if end > start and text:
                all_words.append(
                    {
                        "start": start,
                        "end": end,
                        "text": text,
                        "segment_index": segment_index,
                        "speaker": segment.get("speaker"),
                    }
                )
    all_words.sort(key=lambda item: (item["start"], item["end"]))

    chunks = []
    for word_chunk in split_long_chunk(all_words, max_seconds, min_split_pause):
        segment_indices = [int(word["segment_index"]) for word in word_chunk]
        speakers = {
            word.get("speaker") for word in word_chunk if word.get("speaker")
        }
        chunks.append(
            {
                "segment_index": segment_indices[0],
                "segment_index_end": segment_indices[-1],
                "speaker": next(iter(speakers)) if len(speakers) == 1 else None,
                "words": word_chunk,
            }
        )
    chunks.sort(key=lambda item: (item["words"][0]["start"], item["words"][-1]["end"]))
    return chunks


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-t", "--transcript", type=Path, required=True)
    parser.add_argument("-s", "--source", type=Path, required=True)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--max-unit-seconds", type=float, default=30.0)
    parser.add_argument("--min-split-pause", type=float, default=0.35)
    parser.add_argument("--head-guard", type=float, default=0.08)
    parser.add_argument("--tail-guard", type=float, default=0.12)
    args = parser.parse_args()

    transcript = json.loads(args.transcript.read_text(encoding="utf-8-sig"))
    chunks = collect_segment_chunks(
        transcript,
        args.max_unit_seconds,
        args.min_split_pause,
    )
    if not chunks:
        raise RuntimeError("transcript contains no word timestamps")

    take_id = args.source.stem
    library = []
    for index, chunk in enumerate(chunks, start=1):
        words = chunk["words"]
        first = words[0]
        last = words[-1]
        start = max(0.0, float(first["start"]) - args.head_guard)
        end = float(last["end"]) + args.tail_guard
        text = "".join(word["text"] for word in words).strip()
        duration = end - start
        item = {
            "clip_id": f"U{index:04d}",
            "source_file": str(args.source),
            "take_id": take_id,
            "speaker_id": chunk.get("speaker"),
            "segment_index": chunk["segment_index"],
            "segment_index_end": chunk["segment_index_end"],
            "start": round(start, 3),
            "end": round(end, 3),
            "text": text,
            "boundary_before": "uncertain",
            "boundary_after": "uncertain",
            "merge_with_previous": False,
            "status": "CANDIDATE",
            "needs_review": duration > args.max_unit_seconds or duration < 0.6,
        }
        library.append(item)

    # Keep the library non-overlapping. This only adjusts guard regions around
    # natural word boundaries; it never merges clips.
    for index in range(1, len(library)):
        previous = library[index - 1]
        current = library[index]
        boundary_gap = float(current["start"]) - float(previous["end"])
        if boundary_gap >= args.min_split_pause:
            previous["boundary_after"] = "soft"
            current["boundary_before"] = "soft"
        if float(current["start"]) < float(previous["end"]):
            cut_point = round(
                (float(previous["end"]) + float(current["start"])) / 2,
                3,
            )
            previous["end"] = cut_point
            current["start"] = cut_point
            previous["boundary_after"] = "uncertain"
            current["boundary_before"] = "uncertain"
            previous["needs_review"] = True
            current["needs_review"] = True

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(library, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "# Source Clip Library",
            "",
            f"- Source: `{args.source}`",
            f"- Take ID: `{take_id}`",
            f"- Max unit: `{args.max_unit_seconds:.1f}s`",
            f"- Clips: `{len(library)}`",
            "",
            "| ID | Start | End | Boundary | Text |",
            "|---|---:|---:|---|---|",
        ]
        for item in library:
            lines.append(
                f"| {item['clip_id']} | {item['start']:.3f} | "
                f"{item['end']:.3f} | {item['boundary_before']} | "
                f"{item['text'].replace('|', '/')} |"
            )
        args.markdown.write_text("\n".join(lines) + "\n", encoding="utf-8")

    durations = [item["end"] - item["start"] for item in library]
    report = {
        "source": str(args.source),
        "transcript": str(args.transcript),
        "output": str(args.output),
        "clips": len(library),
        "duration": round(sum(durations), 3),
        "min_clip_seconds": round(min(durations), 3),
        "max_clip_seconds": round(max(durations), 3),
        "review_clips": sum(bool(item["needs_review"]) for item in library),
        "overlaps": sum(
            max(0.0, float(library[i - 1]["end"]) - float(library[i]["start"]))
            for i in range(1, len(library))
        ),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
