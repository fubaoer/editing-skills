# Script-Aligned Fine Cut

Use this pass after the rough cut is approved and before final pause polishing.
The approved spoken copy controls content; the footage still controls whether a
word can be removed without clipping speech.

## What To Remove

Prefer, in this order:

1. complete script-external phrases
2. repeated connector words
3. pure tone particles and fillers absent from the approved copy
4. obvious redundant restarts

Examples of filler candidates:

`嗯`, `啊`, `呀`, `哦`, `诶`, `吧`, `呢`, `嘛`, `然后`, `所以`,
`其实`, `就是`, `这个`, `那个`.

These words are candidates, not automatic deletions. They may carry grammar,
time, causality, contrast, or tone and must be retained when the approved copy
depends on them.

## Safety Gate

For a single filler or complete extra phrase:

- require a safe boundary before and after
- default minimum boundary: about `80ms` on each side
- preserve word tails and the next word's onset
- if either boundary is shorter, mark `KEEP_MORE`
- never remove a fact, name, number, negation, relationship word, or required
  connector to make the cut shorter

When multiple fillers are contiguous, remove the complete bounded run rather
than one character inside a token.

## Candidate Analysis

```powershell
python scripts/plan_script_filler_removals.py `
  --plan confirmed_plan.json `
  --transcript fine_cut/analysis/source_transcript.json `
  --output fine_cut/analysis/script_filler_candidates.json
```

Review:

- `candidates[].risk = SAFE`: eligible for a local deletion preview
- `candidates[].risk = KEEP_MORE`: connected speech is too tight
- `unmatched_runs`: complete source spans not aligned to the target; review
  larger runs for script-external phrases

Do not render a full program from this report alone.

## Preview And Apply

1. Render isolated previews for candidate deletions.
2. Run targeted ASR around both boundaries.
3. Approve only clips that remain natural and preserve the following word.
4. Apply approved deletions to the kept-segment plan.
5. Reuse the approved rough-cut baseline and all safe pause edits.
6. Run full reverse verification once after the content set is stable.

If a phrase is semantically redundant but removal produces a visible or audible
jump, retain it as `KEEP_MORE`. The final result should sound like a tighter
continuous interview, not a collection of word-level splices.
