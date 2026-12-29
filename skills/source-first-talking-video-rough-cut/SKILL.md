---
name: source-first-talking-video-rough-cut
description: Create a conservative no-subtitle rough cut from a long talking-head or interview video and a messy client script. Coordinates rough-cut-execution-script, mandatory per-item HTML review, and video-pause-editor while gating footage editing on explicit content approval.
metadata:
  version: "2.1.0"
  updated: "2026-12-29"
---

# Source-First Talking Video Rough Cut

Create a reviewable rough cut from the speaker's continuous original audio. The
client script controls the intended story and final words, but the footage
controls what can be said without clipping speech.

This skill ends at an approved rough cut. Do not perform detailed pause or
breath polishing in the same pass.

## Required Companion Skills

This skill coordinates two existing workflows; do not duplicate their logic.

1. Before auditing the client document or drafting the execution script, read
   and follow `rough-cut-execution-script`. Use it for formatting-aware Word
   extraction, strikethrough/highlight rules, duplicate decisions, manifest
   validation, the draft confirmation gate, and the confirmed-script format.
2. After the complete rough cut has been approved, read and follow
   `video-pause-editor` for pause/breath polishing and no-swallow verification.

Do not start the `video-pause-editor` pass while the rough cut is awaiting
approval. Do not replace the client-text audit with this skill's source-first
planning.

## Non-Negotiable Rules

1. Never swallow, truncate, or replace a main-content syllable.
2. When a safe exact-word cut is impossible, keep a continuous original
   passage, even if it contains a short extra filler. Mark it `KEEP_MORE`.
3. Prefer whole source takes over word-level mosaics.
4. Do not add a uniform fade to every clip. Default to no fade.
5. Do not allow overlapping source ranges in adjacent output clips.
6. Do not polish short pauses until the rough-cut content has been approved.
7. Do not add subtitles, title cards, or text tracks unless explicitly asked.
8. When a rendered rough cut needs a cut-point repair, verify the repaired
   source range as an isolated clip before replacing the full program.
9. Do not begin the rough render until the per-item HTML review has every item
   passed, no item requests changes, and the review result is marked ready.
10. After a rough cut has already been approved, deliver small change-audition
    clips directly as local MP4 files. Do not build an HTML listening page
    unless the user explicitly asks for one.
11. If the source resolution exceeds 1080p, create a 1080p working copy before
    the formal rough cut. Keep every rough-cut render, correction preview, and
    review delivery at 1080p; preserve the original source and fit the picture
    to a 1920x1080 landscape or 1080x1920 portrait canvas without cropping or
    stretching unless the user explicitly directs otherwise.
12. Run a bidirectional coverage gate before delivering the HTML: every
    unstruck, non-visual, non-locator paragraph must be fully contained in the
    spoken copy of its referenced section(s). `validate_format_coverage.py`
    alone only proves added text is supported; it cannot catch omitted
    unstruck text.
13. Never delete an unstruck word or clause as a “minimum repair” without an
    explicit review item. Keep the unstruck wording (even if the sentence ends
    in a comma/fragment) and let the user decide; never silently shorten.
14. When the user asks for a from-scratch run or says “no cache”, do not read
    or inherit old confirmed scripts, repair decisions, plans, renders or
    transcripts. Regenerate source audio, source transcript, ledger, manifests
    and plan from the original files. Model weights are not task cache.
15. Prefer GPU when available and requested: faster-whisper CUDA float16 for
    source/full reverse transcription, GPU hardware encoding for review/final
    renders (`render_gpu_plan.py`, Windows Media Foundation `h264_mf`). Always
    verify decode/blackdetect and compare GPU output quality against the CPU
    reference before adoption. See [references/gpu-workflow.md](references/gpu-workflow.md).
16. Run full reverse transcription only on a stable frozen candidate; use
    targeted clip checks during iteration. Any source-range change invalidates
    the full result. Fix only the affected render atom, reuse the cache, and
    rerun full reverse once for the new frozen candidate.
17. Record per-stage timing with `scripts/stage_timer.py` (start/end/elapsed,
    parallel stages, cache hits, user review wait) and deliver a
    `流程耗时记录.md` with the project.

If keeping a short extra word and preserving script exactness conflict,
preserve intelligible continuous speech and report the deviation.

Script-external complete phrases are removable by default. For example, if the
script says “孩子后来没有学习的动力” and the source continues with “找不到学习的
兴趣”, remove that extra phrase when it has safe boundaries. Keep it only when
removing it would damage an adjacent required word.

When the client script and source audio differ because of a likely typo,
homophone, or colloquial variant with the same meaning, prefer the actual source
wording and record `SOURCE_WORDING_ACCEPTED`. Update the expected spoken
manifest so later reverse transcription does not treat the approved wording as
an error. A changing fact, negation, number, name, or relationship still
requires explicit review.

## Workflow

### 1. Audit Inputs

- Load `rough-cut-execution-script` before processing a Word client script.
- Identify the client script, raw video, and any user-created references.
- Treat the client script as the content and word-order authority unless the
  user explicitly changes it.
- If the source resolution exceeds 1080p, generate a 1080p working copy and
  use it for the rough-cut pipeline so the delivered rough cut can move
  directly into Jianying for later handling. Do not overwrite or degrade the
  original source.
- For Word documents, read strikethrough, gray shading, red text, comments, and
  speaker/timecode markers through formatting-aware APIs. Read
  [references/editing-rules.md](references/editing-rules.md).
- Build the format ledger with `scripts/audit_docx_format.py`, then run both
  `validate_format_coverage.py` and
  `validate_bidirectional_coverage.py` before delivering the HTML review page.
  The bidirectional report must show every unstruck, non-visual, non-locator
  paragraph as fully represented in its spoken section.
- Do not edit footage until the execution script is approved.

### 2. Build the Execution Script

- Use `rough-cut-execution-script` to produce and validate the draft execution
  script and confirmation notes. Add the source-audio evidence below to that
  output.

For every target segment record:

- intended client wording
- actual source wording
- source in/out times
- required words that cannot be lost
- allowed filler to remove
- direct / stitched / `KEEP_MORE` / `BLOCKED`
- reason for any deviation

Use [references/confirmation-template.md](references/confirmation-template.md)
as the review format. Deliver the script and confirmation notes together.

### 2a. Per-Item HTML Review Gate

For this local Codex workflow, the HTML review is mandatory. A Markdown draft or
a single chat reply of "looks good" does not replace it.

Review-page sizing (validated):

- Combine global decisions (spec, deletion/keep rules, interviewer-question
  handling, unscripted follow-ups) into **one** `global-rules` card; keep
  every spoken section as its own Pass / Revise row.
- Attach local source-audio previews only to audible-risk or decision items and
  keep each preview **5–12 seconds** around the actual risk window (cut
  boundary, crossed-out phrase, reorder, source reuse). Do not attach full
  section blocks or long previews; low-risk rows can be text-only.
- The “脚本原话” column must show literal document text after formatting
  cleanup, never a silently repaired spoken copy.
- The HTML gate is still mandatory: every item must be reviewed, with
  `readyForEdit=true`, before any render.

1. Create a `review_data.json` containing the project title, storage key,
   per-segment display data, and the full script targets.
2. Generate the review page with the bundled builder:

```powershell
python <skill-dir>/assets/review/build_project_review.py `
  --data <project>/review_data.json `
  --output <project>/<name>_粗剪评审.html `
  --script-name <project>/<name>_粗剪执行脚本_草案.md
```

3. The page must show, per item: script target, generated spoken copy, source
   locator and evidence, question-card text and insertion point, risks,
   pass/revise controls, and comments.
4. Every audible risk or source-decision item must include local source-audio
   previews with exact source time labels. Set `previewPolicy: "REQUIRED"` and
   provide `audioPreviews: [{label, path}]`; a required preview with a missing
   file must fail review-page generation.
5. All items must be reviewed. At least one revise item keeps
   `readyForEdit=false`.
6. Preserve the submitted feedback and regenerate the execution script and HTML
   after any revision.
7. Only an all-pass result with no requested changes may become
   `READY_FOR_EDIT`.

Read [references/html-review-gate.md](references/html-review-gate.md) before
building or changing the review page. Read
[references/end-to-end-workflow.md](references/end-to-end-workflow.md) when the
task covers the full project workflow rather than a narrow cut-point repair.

### 3. Build a Source Clip Library

- Start from the HTML-approved content order.
- When no source library exists, run
  `scripts/build_source_clip_library.py` against the Whisper transcript. This is
  a lightweight index: it creates roughly 30-second candidate blocks, prefers
  real pauses, and does not render clips or repeat ASR.
- Represent usable original speech as explicit source clips. Each clip should
  carry `clip_id`, `section`, `start`, `end`, `script`, `speaker_id`,
  `take_id`, `boundary_before`, and `merge_with_previous` when known.
- Default every clip to `merge_with_previous: false`.
- Never merge based only on elapsed time.
- Merge only when `merge_with_previous` is explicitly true, the clips are in the
  same section and take, the speaker does not change, the source order moves
  forward, and `boundary_before` is not `hard`.
- Treat `uncertain` boundaries as separate clips and mark them `REVIEW`.
- Treat overlapping source ranges as a plan error. Do not silently choose a
  midpoint or hide the overlap.
- Preserve source frame size, frame rate, video layout, and original voice.

Use `scripts/normalize_source_first_plan.py` when a JSON plan contains
`section`, `clip_id`, `start`, and `end`. Inspect the generated report before
rendering. The script name is retained for compatibility, but its policy is
now **explicit merge only**: time gaps never trigger a merge.

Read [references/source-library.md](references/source-library.md) before
presenting or reusing a library. Do not show the entire library to the user when
only a few blocks are needed by the approved script.

Read [references/iteration-and-caching.md](references/iteration-and-caching.md)
before handling a post-render cut-point correction or a repeated export of the
same plan.

When long sections are expected to need another review pass, split the approved
source plan into safe-pause cache atoms with
`scripts/split_plan_for_cache.py`. Use roughly 20–30 second atoms. Prefer real
pauses; when none exist, the cache-only splitter may use an exact word boundary
because both atoms retain their shared boundary and are concatenated without
dropping duration. This is not permission to create an editorial hard cut.

### 4. Rough Render

- Prefer `scripts/render_source_first_plan.py` for a single-source rough cut. It
  renders each approved range as a separate intermediate with PCM audio, then
  concatenates the parts and performs a normalized final H.264/AAC encode. This
  keeps FFmpeg memory bounded on long plans and avoids per-clip AAC padding or
  timestamp drift.
- Keep the rough-cut program at the 1080p working resolution when the source
  exceeds 1080p. Correction previews, cards, and the complete review file must
  use the same working resolution.
- For plans that may need another cut-point pass, pass a persistent
  `--cache-dir`. Unchanged ranges are reused automatically. The final assembly
  still re-encodes the program, but source extraction, scaling, resampling, and
  PCM part generation are skipped for cache hits.
- Cache at render-atom granularity, not only section granularity. A long section
  may contain several 20–30 second atoms; a fix inside one atom must not
  invalidate the entire section.
- Pass `--allow-repeated-source` only for an explicitly approved recap, such as
  reusing a later scene in a cold open. Otherwise source overlaps must fail.
- GPU-first option (when GPU encoding is requested/available):
  `scripts/render_gpu_plan.py` renders per-clip intermediates and the final
  programme with Windows Media Foundation `h264_mf -hw_encoding true`
  (validated as NVIDIA H.264 Encoder MFT). Use it for faster review/final
  renders, but compare SSIM/PSNR and decode/blackdetect against the CPU x264
  reference before locking a delivery version. See
  [references/gpu-workflow.md](references/gpu-workflow.md).
- Render source ranges without a uniform audio fade.
- Do not add crossfades between speech clips.
- Keep natural pauses inside a retained source block.
- In the rough pass, compress only silence regions at least `800ms` long.
- Keep about `150-200ms` of room tone on both sides of a rough-pass cut.
- Never auto-remove a pause at a section boundary, emotional turn, question, or
  contrast. Read [references/pause-staging.md](references/pause-staging.md).
- If a real click is found at an otherwise safe join, use only a `2-5ms`
  de-click fade on that join.

### 4a. Correction Preview Loop

- When the user reports a swallowed word, clipped onset, or wrong boundary in
  an already rendered rough cut, do not immediately rebuild the whole program.
- Freeze the current output and revise only the affected source ranges.
- Identify the smallest safe render atom that contains the defect. If a long
  section is still one atom and contains safe pauses, split it only at those
  pauses before the correction.
- Build a small correction plan and run
  `scripts/render_correction_previews.py`. Deliver the isolated clips first as
  directly playable local MP4 files in chat, clearly ordered and named. Do not
  create an HTML audition page for this post-approval correction gate unless
  the user explicitly requests one.
- Verify each correction clip with metadata checks and targeted ASR or exact
  source-word checks. Ask the user to approve the clips when the issue is
  audible.
- After approval, update the full plan and rerender with the persistent cache.
- If the user changes the correction again, repeat the isolated-clip gate; do
  not perform another full render and full reverse transcription.

The mandatory HTML gate in section 2a applies to the initial per-item execution
script review. It does not apply to later cut-point or post-rough-cut change
auditions, which should be delivered directly as MP4 clips.

### 5. No-Swallow Verification

Use a two-stage verification ladder:

1. During cut-point iteration, run `TARGETED_CLIP_CHECK` on every changed clip.
2. After the complete plan is stable, run `FULL_RENDER_REVERSE` on the entire
   rendered program.
3. If any source range changes after full verification, invalidate the full
   result and return to targeted clip checks before rerendering.

For the final complete candidate:

- decode the complete file
- reverse-transcribe the complete audio with Whisper medium for Chinese; use
  faster-whisper CUDA float16 when available (GPU ~4.5x faster than CPU int8),
  fallback CPU int8. Do this once on the frozen candidate; use targeted clip
  ASR on changed atoms during iteration.
- compare against the approved execution script at content-word level
- spot-check every `KEEP_MORE`, stitched boundary, number, name, negation, and
  short final syllable
- report ASR homophones separately from actual missing speech

Read [references/verification.md](references/verification.md) for the required
checks and report fields.

## Timing

Use `scripts/stage_timer.py` to record each stage (start/end, seconds, note,
parallel stages, cache hits, user review wait). Deliver `流程耗时记录.md`
(and the JSON) beside the project so projects can be compared stage by stage.
Validated v2.1 timing examples and the GPU playbook live in
[references/gpu-workflow.md](references/gpu-workflow.md).

### 6. Approval Gate

Deliver:

- no-subtitle rough-cut MP4
- approved HTML review result
- confirmed execution script
- source-range plan
- reverse transcript
- rough-cut report

Do not create the Jianying project yet. Stop and request review of the complete
no-subtitle rough-cut video.

When the user approves it:

- preserve the approved MP4 as an immutable baseline
- record its path and SHA-256
- name it or copy it as `approved_rough_cut.mp4`
- begin the fine pass from that approved file, not by rebuilding the content
  from the raw source

### 7. Post-Approval Pause Pass

Only after rough-cut approval:

- load and follow `video-pause-editor`
- use `approved_rough_cut.mp4` as the video/audio input
- generate a new transcript from the approved rough cut for pause analysis
- first run a script-aligned content-tightening pass. Read
  [references/script-aligned-fine-cut.md](references/script-aligned-fine-cut.md)
  and remove complete script-external phrases or pure filler tokens only when
  both boundaries are safe. Keep connected-speech fillers as `KEEP_MORE`.
- reuse only rough-cut sections already marked safe
- after script-aligned removals, change pauses and breaths
- in the fine pass, consider short pauses of about `300-800ms`
- never reinterpret or rewrite content
- rerender only affected sections where practical
- re-transcribe the resulting cut and reject any main-content regression

### 8. Delivery

- Keep the approved rough cut, the fine-cut result, and a clean Jianying project
  made only after the fine cut is approved.
- Put the script, plan, reverse transcript, and report beside the source
  material unless the user requests another location.
- Preserve the original source and client document.
- Delete superseded intermediates only when the user asks.

## Status Vocabulary

- `PASS`: direct source mapping is credible; still requires final audio check.
- `KEEP_MORE`: extra source filler or a complete extra phrase had to be retained
  because no safe removal boundary existed; user may approve deletion later.
- `REVIEW`: short word, hard seam, homophone, or wording mismatch needs review.
- `SOURCE_WORDING_ACCEPTED`: source wording replaces a likely client-script
  typo or colloquial variant with the same meaning.
- `BLOCKED`: required speech is absent from the source and cannot be produced
  by a safe cut.
- `TARGETED_PASS`: an isolated correction clip passed duration and content
  checks; the complete program has not yet been re-verified.
- `ATOM_TARGETED_PASS`: one cached render atom passed boundary and content
  checks while neighboring atoms were reused.
- `FULL_VERIFY_PENDING`: the complete program was rebuilt and still needs a
  complete reverse transcription.
- `FULL_VERIFIED`: the stable complete program passed full reverse-transcription
  and no-swallow checks.
- `CONTENT_TIGHTENED_PASS`: script-external speech was removed only in approved
  safe boundaries; unresolved connected fillers remain `KEEP_MORE`.

## Output Requirements

Keep the rough cut conservative and slightly long. A longer usable cut is
preferable to an irrecoverable missing word.

Every draft and confirmed execution script must end with a consolidated
`Final complete spoken copy` in final playback order. Omit timecodes, source
labels, statuses, visual copy, and editing notes from that closing section.
Use `scripts/append_spoken_summary.py` when the script uses `### NN Title` and
`**甲方目标口播**` sections.
