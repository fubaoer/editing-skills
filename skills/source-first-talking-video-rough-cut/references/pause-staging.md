# Pause Staging

## Rough-Cut Pass

- Process silence regions of at least `800ms`.
- Cut only the quiet middle and preserve about `150-200ms` of room tone on both
  sides.
- Leave pauses shorter than `800ms` unchanged.
- Leave all pauses at section boundaries, emotional turns, contrasts, and
  question boundaries unless the user explicitly requests otherwise.
- Never remove a breath that overlaps a word tail, consonant release, or early
  onset of the next word.
- Treat uncertain breath content as speech and keep it.

## Fine Pass

Run only after the complete rough cut has been approved.

- Use `video-pause-editor` for detailed pause and breath work.
- Consider pauses of about `300-800ms`.
- Keep emotional pauses even when they exceed the ordinary threshold.
- Re-transcribe after editing.
- If content or word tails regress, restore the rough-cut version.

## Classification

- `KEEP_NATURAL`: under `800ms` during the rough pass, or semantically important.
- `ROUGH_COMPRESS`: at least `800ms`, with safe room tone on both sides.
- `FINE_ONLY`: about `300-800ms`; wait for the fine pass.
- `REVIEW`: breath or silence overlaps unclear speech boundaries.

The default thresholds are project-configurable, but the rough pass must remain
conservative.
