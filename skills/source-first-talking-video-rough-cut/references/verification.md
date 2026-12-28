# Rough-Cut Verification

## Verification Ladder

Do not run a complete reverse transcription after every small cut-point change.

1. `TARGETED_CLIP_CHECK`: For each changed render atom, render or extract the
   isolated correction clip, decode it, check metadata, and run targeted ASR or
   an exact source-word check around both boundaries. Reuse neighboring atoms
   whenever they did not change.
2. `FULL_RENDER_REVERSE`: After all isolated corrections are approved and the
   complete program is rebuilt, reverse-transcribe the full output once.
3. Invalidate the full reverse transcript if any source range changes again.
   Return to targeted clip checks before another complete rebuild.

See [iteration-and-caching.md](iteration-and-caching.md) for the correction
preview and cache workflow.

## Required Technical Checks

- tier-appropriate decode and metadata checks
- video stream decodes end to end
- exactly one intended video and audio stream unless the user asked otherwise
- duration matches the sum of the approved plan
- no missing media
- no unintended text or subtitle tracks
- no adjacent source-range overlap

## Required Content Checks

- targeted boundary checks for every iteration clip
- reverse-transcribe the complete rendered audio
- build the expected spoken manifest from the approved script plus every
  user-approved `KEEP_MORE` passage and accepted pronunciation difference
- replace likely client-script typos and colloquial variants with the accepted
  source wording before creating that manifest
- compare with that manifest, not the full unedited source and not the isolated
  script text
- inspect names, numbers, negations, relationship words, and brand terms
- inspect every `KEEP_MORE` block for whether its extra speech is acceptable
- audition both sides of every hard join
- classify each difference as homophone/ASR error, intended `KEEP_MORE`, or
  actual missing/altered speech

## Required Report

Include:

- verification tier and status
- source and output paths
- source and output durations
- segment count after merging
- number of overlaps normalized
- number of continuous joins merged
- obvious pauses removed
- rough-pass silence count, fine-only pause count, and preserved semantic pauses
- fade policy
- verification transcript path
- unresolved `REVIEW` and `BLOCKED` items
- whether detailed pause editing has started
- the approved rough-cut baseline path and checksum before fine editing begins

For correction-only reports, include the isolated clip path, changed range,
targeted transcript, and whether the full program is still pending verification.
