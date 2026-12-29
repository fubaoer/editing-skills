---
name: rough-cut-execution-script
description: Create formatting-audited, per-item confirmation-gated rough-cut execution scripts from interviews, voiceover, or documentary transcripts, including Word strikethrough and highlight handling and optional HTML review generation.
metadata:
  version: "1.2.1"
  updated: "2026-12-29"
---

# Rough-Cut Execution Script

## Objective

Turn source footage and written references into a rough-cut execution script that tells the editor what to keep, omit, reorder, and match to source audio. The script is an editing blueprint, not a final essay, subtitle file, or verbatim transcript.

The normal input is a long raw transcript. A final edited reference is optional. Do not require the user to supply one before helping.

## Script review gate

The default deliverable is a draft rough-cut execution script delivered together with its confirmation notes.

1. Audit the supplied sources.
2. For formatting-aware documents, build a character- or run-level format ledger and run the coverage gate described in [references/formatting-audit.md](references/formatting-audit.md).
   In the local Codex workflow, also run the source-to-spoken bidirectional gate
   (`scripts/validate_bidirectional_coverage.py` in `source-first-talking-video-rough-cut`):
   every unstruck, non-visual, non-locator paragraph must be fully contained in
   the spoken copy of its referenced section(s).
3. Build the draft script and a short confirmation sheet using [references/confirmation-checklist.md](references/confirmation-checklist.md).
4. In the local Codex video workflow, generate a per-item HTML review with
   `../source-first-talking-video-rough-cut/assets/review/build_project_review.py`
   when that skill is installed. A single chat-level approval is not sufficient
   for that workflow.
   - Combine global rules into one `global-rules` card; keep every spoken
     section as its own Pass / Revise row.
   - Attach local source previews only to audible-risk/decision rows: keep
     each preview 5–12 seconds around the risk window, never full section
     blocks. Low-risk rows can be text-only.
   - Show literal document text in the “脚本原话” column, not a silently
     repaired spoken copy.
5. Present the proposed deletion rule, format exclusions, segment order, duplicate choices, spoken/visual text split, draft spoken copy, and unresolved conflicts in the same response or document.
6. Mark the script clearly as a draft awaiting approval.
7. Ask the user to review every HTML item and pass or revise each one.
8. Do not start editing footage until every item passes and no changes remain.

Do not block script generation while waiting for a separate pre-script approval. If an ambiguity affects the draft, state the assumption in the confirmation sheet and draft the best-supported version.

If the user changes the source, order, deletion rule, or visual-text classification, invalidate the relevant part of the previous draft and regenerate it.

Do not treat an older "confirmed" script as a new formatting audit. If the formatting source or deletion rules have changed, re-audit every included and excluded paragraph before reusing it.

### Script-to-footage gate

After delivering the draft rough-cut execution script, stop and ask the user to
complete the per-item review.

- Approval of the analysis, deletion rules, or segment order is not approval to start cutting footage.
- Do not inspect, trim, reorder, or edit source video/audio until the user explicitly approves the rough-cut script.
- For this local Codex workflow, an unreviewed row, a revise row, or an empty
  approval without per-item results keeps the footage gate closed.
- If HTML generation is unavailable, produce an equivalent per-item Markdown
  review table and explicitly report that the HTML gate could not be generated.
- Once approved, treat the approved script as the source of truth for the footage rough cut.
- If the script changes after approval, pause the footage edit and ask whether the existing cut should be adjusted or rebuilt.

## When only a raw transcript is provided

This is the default workflow.

1. Read the full transcript and map the story: setup, conflict, turning point, change, result, and ending.
2. Identify repeated passages, alternate takes, weak digressions, incomplete sentences, and visual-only text.
3. Propose the final segment order, which content to keep, which to remove, and which duplicate take to use.
4. Separate spoken copy from questions, 花字, titles, closing subtitles, and keyword lists.
5. Write the draft rough-cut execution script in the proposed order and attach the confirmation sheet.
6. Mark the order and spoken copy as proposed and awaiting approval.
7. Wait for the user to confirm or revise it before editing footage.

Do not block the task because no edited reference exists. The assistant owns the editorial proposal; the user owns approval.

## Source hierarchy

Use the source type for the job it controls:

- **Formatting-aware original document**: controls which source words exist and which marked text is excluded.
- **User-edited reference text**: controls final order, segmentation, omissions, and narrative shape only when the user explicitly designates it as the authoritative edit reference.
- **Assistant-proposed sequence**: used when no edited reference exists; it controls the draft only after the user confirms it.
- **Original video/audio**: controls whether spoken text can actually be located and which take is usable.
- **On-screen text list or file tail**: controls visual copy only when identified as such; do not assume it is spoken narration.

When sources conflict, report the conflict instead of silently deciding.

## Reference purpose

Classify every edited text before using it:

- **Authoritative edit reference**: the user explicitly says its order and omissions should control the cut.
- **Accuracy-check reference**: the user supplied a completed edit or final script so the assistant can compare drafts and identify errors. Use it only as a benchmark; it does not control future drafts.
- **Example or context**: the text illustrates style or expected quality but is not an edit authority.

If the purpose is unclear and would materially change the order, ask before using the reference as an authority. When a reference is for accuracy checking, compare the draft against it after drafting and report differences; do not silently replace the generated script with the benchmark.

## Required extraction behavior

- Read Word strikethrough, red text, background shading, highlights, comments, speaker labels, and timestamps through formatting-aware APIs. Plain-text extraction is insufficient.
- Formatting signals compose. They do not override one another:

| Text style | Decision |
|---|---|
| Strikethrough, any background | Delete |
| Gray shading or highlight, no strikethrough | Keep |
| White background, no strikethrough | Keep |
| Red text or other visual-text marking | Visual text, not spoken narration |

- Treat strikethrough as a hard exclusion at character/run level. A gray paragraph without strikethrough is not deleted text.
- Mark a paragraph as `fully_struck` when every non-whitespace character is struck. Never use a fully struck paragraph as spoken source.
- Treat red text, 花字, title cards, and closing copy as visual text unless the user confirms otherwise.
- Treat speaker labels and timecodes as source locators. Do not include them in spoken copy.
- If removing strikethrough creates a grammatical fragment, prefer keeping the
  unstruck words. A repair may normalize punctuation or reconnect grammar but
  must not silently delete any unstruck word or clause. Any proposed deletion
  of unstruck text needs its own explicit HTML review item; default is KEEP.
- Unstruck repeated material is eligible source. Do not remove it merely because it repeats another section. List the duplicate and obtain user approval before deletion, or retain it as an intentional recap.
- Preserve provenance for every retained line: source paragraph, source locator, and whether any internal words were removed.

## Drafting rules

- Preserve the speaker's wording and tone unless the user authorizes copywriting.
- A rough-cut script may normalize punctuation, remove filler repetitions, and reconnect interrupted grammar. It must not turn the material into an essay.
- Follow the confirmed edited or proposed order instead of source timecode order.
- Keep one take of repeated material and identify why it was chosen.
- When duplicate-looking passages are both unstruck, present them as a duplicate decision; do not silently discard either version.
- Separate spoken copy, visual text, and source-location metadata.
- Keep claims, numbers, names, brand spellings, and pronouns faithful. Flag conflicts such as two spellings of a brand.
- Do not invent transitions, background facts, or emotional reactions.
- If no edited reference exists, derive the strongest narrative order from the raw transcript and present it in the confirmation sheet before drafting.

## After script approval

Read [references/output-format.md](references/output-format.md) and produce the confirmed script in that structure. Keep source locators outside the spoken copy.

Before delivery, verify:

- All marked-as-deleted content is excluded.
- No fully struck paragraph is used as spoken source.
- Gray or highlighted text is retained unless it also has strikethrough.
- Character-level deletion inside a retained paragraph is reflected in the spoken copy.
- The order matches the confirmed edited reference or approved proposal.
- Duplicate passages appear only once, or every intentional recap is explicitly approved.
- Spoken copy is grammatically runnable after cuts.
- Visual text and closing copy are not mixed into narration.
- Names, brands, pronouns, and numbers are consistent.
- Ambiguous or missing source lines are listed rather than invented.
- The format coverage validator has no errors. See [references/formatting-audit.md](references/formatting-audit.md).
- The bidirectional coverage gate (`validate_bidirectional_coverage.py`) reports
  no omitted unstruck paragraphs.

## After footage editing

Treat the approved script as an execution contract, not a suggestion.

- Cut at complete word boundaries. If a target sentence requires deleting words inside one source sentence, preserve the needed runs and remove only the intervening runs.
- Prefer a different complete take when it can satisfy the target without synthetic reconstruction.
- Compress dead air and unnecessary breaths without flattening meaningful pauses. Keep extra room around emotional turns, questions, contrasts, and section breaks.
- Do not add interviewer speech unless approved. Convert unavailable spoken lines to visual text only under the user's confirmed rule.
- Subtitles must describe the retained spoken audio. Do not silently substitute cleaner script wording for different audible words.
- Re-transcribe the rendered cut and compare it with the approved script manifest before delivery.
- Produce a post-edit verification report containing: final duration and paths, section order, source locators, final spoken text, sub-string removals, borrowed phrases, compressed pauses, visual replacements, subtitle/audio mismatches, and unresolved deviations.
- Check the final project and video for missing media, timeline overlap, black frames, silence defects, duplicate burnt-in text, and wrong-version file names.
