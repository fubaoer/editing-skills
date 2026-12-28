# Pause Editing Rules

Read this file before changing generated cut points or deciding that a rendered version is safe.

## Priority Order

1. Preserve every spoken word and syllable.
2. Preserve intelligible phrase boundaries.
3. Reduce breath noise and long empty pauses.
4. Match a target duration.

Never reverse this order to make the edit shorter.

## Why Word Timestamps Are Not Cut Points

Whisper word timestamps are approximate, especially for Chinese:

- A word start can be `150-250ms` earlier than audible voicing.
- A final nasal, fricative, or plosive release can be quieter than `-35dB` and be misclassified as silence.
- A token can absorb a following pause into its displayed end time.

Use word timestamps to define protected regions, then choose cuts from the acoustic pause.

## Conservative Cut Construction

- Keep a head guard of at least `80-120ms` before the first word.
- Keep a tail guard of at least `120-180ms` after the last word.
- Preserve all gaps shorter than `300ms` unless there is a confirmed breath that can be attenuated without removing speech.
- For longer gaps, leave about `100-200ms` of low-energy room tone after concatenation.
- Cut from the center of the quiet interval, never from the edge reported by VAD.
- Add a short `5-10ms` audio fade at each splice to prevent clicks.

When uncertain, keep more audio. A slightly longer pause is less damaging than a clipped word.

## Breath Versus Speech Tail

A low-energy region can still contain speech:

- Nasal endings and vowel decay remain harmonic and should be preserved.
- Breath or room noise is more broadband and lacks stable harmonic structure.
- Do not infer silence from amplitude alone. Check word timestamps, waveform continuity, and spectral shape.

If a breath overlaps a word tail, reduce its level or leave it. Do not delete the overlap blindly.

## Mandatory Verification

After rendering:

1. Re-transcribe the complete output with the same language and model.
2. Compare source and output transcripts, emphasizing nouns, numbers, English names, and short UI labels.
3. Audition at least `300ms` on both sides of each splice.
4. Full-decode the MP4 and confirm one video and one audio stream.

A changed word in re-transcription is not proof of clipping, but it requires review. A missing or altered content word must not be shipped without checking the source at that boundary.

## Common Failure Pattern

The line `邮件 → 画板` may have only `200-300ms` between tokens. The final `件` can sit below the VAD threshold. Cutting that short gap creates a splice through the word tail. The correct action is to keep the entire short gap, even if that leaves a small pause.
