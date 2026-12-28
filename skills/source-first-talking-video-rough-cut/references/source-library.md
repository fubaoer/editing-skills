# Lightweight Source Clip Library

The library is an internal index of usable original speech, not the final edit
and not a set of rendered clips.

## Build

Reuse the existing Whisper transcript:

```powershell
python scripts/build_source_clip_library.py `
  --transcript source_transcript.json `
  --source source.mp4 `
  --output source_clips.json `
  --markdown source_clips.md
```

Defaults:

- target long blocks split near `30s`
- prefer pauses of at least `350ms`
- record `clip_id`, `take_id`, `speaker_id`, word-timed range, text, and
  boundaries
- do not render media
- do not repeat transcription

## Selection

- Search the library by transcript text and source time.
- Map approved script sections to one or more source clip IDs.
- Create a separate edit plan; never modify the source library in place.
- If a phrase must be removed from the head of a source clip, create
  `U017-R1` with a later `start` and reference `source_clip_id: U017`.
- If a phrase must be removed from the middle, create two derived ranges only
  after finding safe boundaries.

## Review Economy

- Do not make the user approve the whole library.
- Surface only selected blocks, duplicates, uncertain boundaries, and missing
  target content.
- Treat `speaker_id: null` as unknown and therefore unsafe for automatic
  merging.
- Preserve very long unsplittable blocks but mark them for review; split them
  later only when the script actually needs a boundary inside them.
