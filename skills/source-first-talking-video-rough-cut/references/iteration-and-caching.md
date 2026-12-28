# Iteration and Caching

Use this workflow after a rendered rough cut receives a cut-point correction,
or when repeatedly exporting a mostly unchanged source-first plan.

## Render Atom Granularity

Do not make an entire script section the minimum cache unit. A long section can
contain several independently reusable render atoms.

- Keep short sections as one atom.
- Split long sections at real pauses, normally into approximately 20–30 second
  atoms.
- A split is only a rendering boundary; it does not remove content or create a
  new editorial cut.
- Adjacent atoms meet at the same midpoint in the source pause.
- If no safe pause exists, keep the longer atom and mark it for review rather
  than turning the split into an editorial hard cut.
- Cache-atom splitting is lossless: the two atoms share the exact boundary and
  are concatenated without dropping duration. Therefore, when a long section
  has no measurable pause, the splitter may fall back to an exact word boundary
  for caching only. Record that atom as `cache_split_kind: word_boundary`.
- Use `--require-pause` when even a cache-only word-boundary split is not
  acceptable.

Create an atom plan before the first cached render:

```powershell
python scripts/split_plan_for_cache.py `
  --plan source_plan.json `
  --transcript source_transcript.json `
  --output source_plan_atoms.json `
  --report source_plan_atoms_report.json `
  --max-seconds 20
```

The report must show that atom duration equals original plan duration and list
any long clip that had no safe pause for splitting.

Examples:

- A 94-second section with several pauses may become five atoms.
- A correction in atom `S10-01-A03` invalidates only that atom; `A01`, `A02`,
  `A04`, and every atom in other sections remain cacheable.

## Correction Plan

Create a small JSON array containing only the ranges that must be reviewed:

```json
[
  {
    "clip_id": "fix-02",
    "label": "restore first syllable",
    "section": 2,
    "start": 124.01,
    "end": 133.61
  }
]
```

The start/end values must already include the chosen room-tone or `KEEP_MORE`
connector. Do not ask the user to review the whole program for an isolated
cut-point defect.

## Correction Preview Gate

```powershell
python scripts/render_correction_previews.py `
  --input source.mp4 `
  --plan corrections/fix.json `
  --output-dir corrections/fix `
  --prefix fix
```

The script writes one MP4 per correction plus `correction_previews.json`.

For every correction clip:

1. Verify duration, stream count, dimensions, and frame rate.
2. Run targeted ASR or an exact source-word check around both boundaries.
3. Deliver the isolated clips for user review.
4. Stop before changing the complete output.

Record a passing isolated clip as `TARGETED_PASS`.

## Persistent Segment Cache

```powershell
python scripts/render_source_first_plan.py `
  --input source.mp4 `
  --plan confirmed_plan.json `
  --output rough_cut.mp4 `
  --cache-dir .rough_cut_cache `
  --allow-repeated-source
```

The cache stores the encoded PCM intermediate for each render atom or black
holder under `.rough_cut_cache/parts/`. Use the atom plan as `--plan`.

- A cache key includes the resolved source identity, source size and mtime,
  start/end, output geometry, frame rate, audio format, CRF, and preset.
- Unchanged ranges are reused.
- The report includes per-section `atoms`, `cache_hits`, and `cache_misses` so
  a one-atom correction is visible in the result.
- Changed ranges are rendered into a temporary file and atomically replace the
  cached part.
- `--force-rerender` ignores existing parts.
- Final concatenation and H.264/AAC assembly still run because the complete
  timestamps and output file must be rebuilt.

The render report must include:

- `cache_hits`
- `cache_misses`
- cache directory
- rendered duration
- expected duration

## Verification Ladder

### TARGETED_CLIP_CHECK

Use for each correction preview:

- decode the clip end to end
- verify duration and stream metadata
- targeted ASR or source-word check
- inspect the requested syllable, name, number, negation, or boundary

### FULL_RENDER_REVERSE

Run only after all correction clips are approved and the complete plan is
rebuilt:

- reverse-transcribe the complete output
- compare with the approved spoken manifest
- check names, numbers, negations, relationship words, and brand terms
- report accepted ASR variants separately

### Invalidation

If any source range changes after `FULL_RENDER_REVERSE`, the full verification
is stale. Return to `TARGETED_CLIP_CHECK`, then rebuild and run a new complete
reverse transcription only when the correction set is stable.

Use these statuses:

- `TARGETED_PASS`: isolated correction passed
- `FULL_VERIFY_PENDING`: complete output rebuilt but not reverse-verified
- `FULL_VERIFIED`: stable complete output passed full verification

## Expected Savings

A full render has two costs:

1. extracting and normalizing every source range
2. encoding the complete concatenated program

Caching eliminates the first cost for unchanged ranges. It does not eliminate
the final assembly encode. Therefore a one-clip correction should:

1. render one correction preview
2. run targeted ASR
3. rerender one uncached part
4. reuse all other cached parts
5. encode the complete output once
6. run full reverse transcription only once, after approval
