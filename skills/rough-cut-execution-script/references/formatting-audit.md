# Formatting Audit and Coverage Gate

Use this reference whenever a Word document, rich-text export, or comparable source contains strikethrough, shading, highlighting, color, or comments.

The audit prevents both directions of failure:

- Deleted text entering the script.
- Non-deleted gray/highlighted text being removed as if it were deleted.

## 1. Build a format ledger

Create `format_ledger.json` from a formatting-aware reader. Preserve paragraph order, source locators, and runs. Do not use a plain `~~text~~` conversion as the only source for later editing.

Minimum schema:

```json
{
  "source": "文稿.doc",
  "paragraphs": [
    {
      "id": "p1713",
      "locator": "17:13",
      "speaker": "1",
      "runs": [
        {
          "text": "现在我们关系也是非常好的",
          "strike": true,
          "background": "gray",
          "color": "black"
        }
      ],
      "fully_struck": true
    },
    {
      "id": "p1807",
      "locator": "18:07",
      "speaker": "1",
      "runs": [
        {
          "text": "我觉得第一个就是我学会了管理情绪",
          "strike": false,
          "background": "gray",
          "color": "black"
        },
        {
          "text": "也拿到了王博士的3000元奖学金",
          "strike": true,
          "background": "gray",
          "color": "black"
        }
      ],
      "fully_struck": false
    }
  ]
}
```

Rules:

- `strike: true` always excludes that run, regardless of background.
- `background: gray` without strike does not exclude text.
- Compute `fully_struck` from runs; if the source provides it, verify it.
- Record comments, red text, and visual-only runs separately.

## 2. Build a script manifest

Create `script_manifest.json` with provenance for every script section and visual card:

```json
{
  "sections": [
    {
      "id": "01",
      "spoken": "我觉得第一个就是我学会了管理情绪。",
      "source_paragraph_ids": ["p1807"],
      "visual_cards": [],
      "intentional_recap": false
    }
  ]
}
```

For a visual card derived from a fully struck interviewer paragraph, include:

```json
{
  "text": "有人问我，最有力量感的一句话是什么？",
  "source_paragraph_ids": ["p1756"],
  "confirmed_visual_exception": true
}
```

If the user explicitly authorizes borrowing a specific spoken word from fully struck source, record that narrow exception:

```json
{
  "approved_strike_exceptions": [
    {
      "text": "那天",
      "source_paragraph_ids": ["p0252"],
      "confirmed": true,
      "reason": "User identified this exact word in the source audio and requested it at the opening"
    }
  ]
}
```

Never use a broad exception such as "this paragraph may be used". The exception must name the exact retained text and source paragraph.

## 3. Run the validator

From this skill directory:

```bash
python scripts/validate_format_coverage.py \
  --ledger format_ledger.json \
  --manifest script_manifest.json \
  --json-report format_validation.json
```

The validator checks:

- All referenced paragraph IDs exist.
- A fully struck paragraph is never used as spoken source.
- A user-approved spoken exception names the exact text and is limited to that text.
- A fully struck paragraph used only as a visual card has explicit user confirmation.
- Script text coverage against non-struck text is sufficient.
- Four-character fragments unique to struck text do not leak into spoken copy.
- Possible duplicate/recap sections are flagged for explicit review.

Exit code `1` means at least one hard error exists. Fix the script manifest or format ledger before asking the user to approve the script.

## 4. Audit table for confirmation

Include these rows in the confirmation sheet:

| Paragraph | Locator | Formatting | Decision | Script reference |
|---|---|---|---|---|
| `p1713` | `17:13` | Entire paragraph struck | Exclude from spoken and visual copy | None |
| `p1807` | `18:07` | Gray background; mixed struck runs | Keep unstruck runs; remove struck runs | Section 19 |

Also list:

- Fully struck paragraphs excluded.
- Gray/highlighted paragraphs retained.
- Internal deletion ranges.
- Duplicate or recap decisions requiring approval.
- Minimal grammar repairs.

## 5. Approval gate

Do not mark the execution script confirmed while the validator has hard errors.

Re-run the audit whenever the source document, deletion rule, paragraph order, or visual/spoken classification changes. A previously approved script does not satisfy the gate after the formatting source changes.

## 6. Bidirectional anti-omission gate (v2.1)

`validate_format_coverage.py` checks that spoken text is supported by the
source and that struck text does not leak in. It cannot detect omitted unstruck
text (dropping an unstruck clause leaves coverage at 100%).

Run the companion gate from `source-first-talking-video-rough-cut`:

```bash
python scripts/validate_bidirectional_coverage.py \
  --ledger format_ledger.json \
  --manifest script_manifest.json \
  --json-report bidirectional_coverage_check.json
```

It must report `ok: true` before delivering the HTML review page: every
unstruck, non-visual, non-locator paragraph must be fully contained in the
spoken copy of the section(s) that reference it. See the real failure case in
`source-first-talking-video-rough-cut/references/gpu-workflow.md` section 6.
