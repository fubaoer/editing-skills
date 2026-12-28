# Per-Item HTML Review Gate

## Purpose

The HTML review page is the content and cut-plan approval surface for this local
Codex workflow. It prevents a whole-response "looks good" from hiding a wrong
question-card position, omitted section, source-wording mismatch, or unsafe cut.

## Required Artifacts

- `<project>_粗剪执行脚本_草案.md`
- `review_data.json`
- `<project>_粗剪评审.html`
- submitted feedback JSON or an exported review result
- confirmation result with `readyForEdit`

## `review_data.json`

Minimum shape:

```json
{
  "projectTitle": "项目名采访粗剪评审",
  "storageKey": "project-roughcut-review-v1",
  "items": [
    {
      "id": "segment-01",
      "group": "段落",
      "label": "01 学习安排",
      "speaker": "孩子",
      "goal": "建立日常使用场景",
      "target": "实际生成口播",
      "source": "源片定位、实际措辞和取舍依据",
      "risk": "切点、同音、KEEP_MORE 或源声差异",
      "locator": "00:01:30",
      "previewPolicy": "REQUIRED",
      "audioPreviews": [
        {
          "label": "句头切点原声 · 00:01:28–00:01:34",
          "path": "previews/segment-01-r01.mp3"
        }
      ],
      "draftStatus": "PENDING"
    }
  ],
  "scriptTargets": {
    "segment-01": "客户脚本原话"
  }
}
```

Question-card rows belong in the same ordered item list. Do not review only the
spoken segments while leaving card placement implicit.

## Build

From the installed skill directory:

```powershell
python .\assets\review\build_project_review.py `
  --data <project>\review_data.json `
  --output <project>\<project>_粗剪评审.html `
  --script-name <project>\<project>_粗剪执行脚本_草案.md
```

The bundled builder injects `items` and `scriptTargets` into
`assets/review/script-review.html`.

## Review Contract

Each row must expose:

- intended script wording
- generated spoken copy
- source evidence and locator
- a local source-audio player for every audible risk, with exact source times
- question-card text and insertion point
- cut-point and wording risks
- pass or revise
- a comment field when revised

Audible decisions without a local source preview are a page-generation failure,
not a cosmetic omission. Use `previewPolicy: "REQUIRED"` for each item whose
approval depends on hearing wording, a cut boundary, source reuse, a large
deletion, or visual-text-versus-spoken-text classification.

The review is complete only when:

- every item is reviewed
- no item requests a revision
- unresolved comments are empty
- `readyForEdit` is true

## Revision Loop

1. Read submitted feedback.
2. Update the draft execution script.
3. Update `review_data.json`.
4. Regenerate the HTML.
5. Resume review from the changed items.
6. Keep the footage gate closed until the regenerated page fully passes.

## Hard Failures

- Rendering after a partial review.
- Treating an empty comment as approval for an unreviewed row.
- Omitting a section from `items` while leaving it in the script.
- Leaving an audible risk without a playable source-audio window.
- Putting a question card before the wrong answer segment.
- Calling a source mismatch `PASS` without recording
  `SOURCE_WORDING_ACCEPTED`, `KEEP_MORE`, or `BLOCKED`.

