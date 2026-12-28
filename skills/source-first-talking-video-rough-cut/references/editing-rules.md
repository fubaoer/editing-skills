# Editing Rules

## Source Priority

1. Complete, continuous original take.
2. Another complete original take with the same meaning.
3. Continuous passage with a harmless extra filler.
4. Multiple source runs joined only in real pauses.

Never choose a fragmented edit merely because it matches punctuation or line
breaks in the script.

## Client Script Handling

- The client script determines the required story and final wording.
- Strikethrough is excluded regardless of background.
- Gray or highlighted text without strikethrough is retained.
- Red text, 花字, titles, and closing copy are visual text unless the user says
  they are spoken.
- Speaker labels and timestamps are locators only.
- Do not rewrite quoted facts, names, numbers, negations, or stated
  relationships.
- If an exact word does not exist in the source, mark it `BLOCKED`; do not
  silently substitute a different word.

## Source Wording Wins For Typo Or Colloquial Variants

The client script is an editorial specification, not necessarily a perfect
verbatim transcript. When the spoken source contains a likely typo correction,
homophone, or colloquial wording with the same meaning, prefer the source audio
and record `SOURCE_WORDING_ACCEPTED`.

Example:

```text
Script: 我又不忍心
Source: 我又不冷心
Decision: use the source wording and update the expected spoken manifest
```

This does not authorize semantic changes. Changes to negation, numbers, names,
entities, or stated relationships still require explicit confirmation.

## Safe Cutting

- Use word timestamps as protection bounds, not as automatic cut points.
- Protect approximately `80-120ms` before the first retained word and
  `120-180ms` after the last retained word when silence is available.
- Preserve gaps under about `300ms`.
- For longer gaps, remove only the quiet middle and retain room tone at both
  ends.
- Never cut through a nasal, fricative, plosive release, or vowel decay.
- If no safe gap exists, keep the extra connector and mark `KEEP_MORE`.

## Script-External Phrases

Complete phrases absent from the approved script are removable by default, even
when they are grammatically smooth and informative. Remove the whole bounded
phrase, not a word inside adjacent required content.

Example:

```text
Script: 孩子后来没有学习的动力
Source: 孩子后来也没有学习的动力，找不到学习的兴趣
Action: remove “找不到学习的兴趣” when the surrounding pauses are safe
```

Words such as “然后”, “所以”, “其实”, or “你看” do not receive a permanent
keep-or-delete classification. Apply the same rule: remove the whole extra run
when safe; otherwise retain it as `KEEP_MORE` and report the reason.

## Source Clip Library

Treat source clips as explicit editing units instead of raw timestamps to be
merged later. Each unit should identify:

- `clip_id`
- `section`
- `speaker_id`
- `take_id`
- `start` and `end`
- `boundary_before`: `hard`, `soft`, or `uncertain`
- `merge_with_previous`: explicit boolean

Defaults:

- Missing `merge_with_previous` means `false`.
- Missing speaker or take identity prevents automatic merging.
- `hard` and `uncertain` boundaries never merge automatically.
- No elapsed-time threshold may trigger a merge.
- Any accidental source-range overlap is an error, not something to normalize
  silently.

## Rendering

- No audio fade by default.
- No crossfade over speech.
- No adjacent source-range overlap.
- Render each approved range as a separate intermediate with PCM audio, then
  concatenate the parts and perform one normalized final H.264/AAC encode.
  PCM intermediates avoid per-clip AAC padding and timestamp drift, while
  per-range rendering keeps FFmpeg memory bounded on long plans.
- Keep the original video geometry and frame rate unless asked otherwise.

## Rough Versus Fine

Rough cut:

- content and order
- source take selection
- obvious dead-air and independent breath removal
- no-swallow verification

Fine cut, only after approval:

- short pauses
- filler removal
- soft breathing
- seam smoothing
- pacing
