# Rough-Cut Confirmation Checklist

Attach this checklist to every draft rough-cut execution script.

## 1. Source audit

Record:

- Each source file and its role.
- Whether formatting was read correctly.
- Count of paragraphs containing strikethrough when a Word source is used.
- Count of fully struck paragraphs.
- Count of retained paragraphs with gray shading or highlighting.
- Whether a run-level `format_ledger.json` was generated.
- Which source controls final order, or whether the order is being proposed by the assistant.
- Which source controls actual usable wording.
- Whether any final edited text is an authoritative edit reference, an accuracy-check reference, or merely context.

If no edited final text exists, say so explicitly and propose a complete order for user review.
If an edited text was supplied only for accuracy comparison, do not treat it as the order authority.

## 2. Marking rules

Confirm:

- Strikethrough content is excluded, including strikethrough inside gray or highlighted text.
- Gray shading or highlighting without strikethrough is retained.
- Fully struck paragraphs are absent from spoken and visual copy unless the user explicitly confirms a visual-only exception.
- Red text or 花字 is visual text, not spoken copy.
- Speaker labels and timecodes are locators only.
- The lower section of a reference file is a keyword or shot list rather than continuous narration when it has that shape.

## 3. Proposed sequence

Provide a compact table:

| Order | Segment | Source locator | Keep / omit / move | Reason |
|---|---|---|---|---|

Call out any moved passage and the exact target position.

When deriving the order from a raw transcript, include:

- The narrative arc: setup, conflict, turning point, change, result, ending.
- Passages proposed for removal because they are repetitive or weak.
- Passages proposed for movement and their new position.
- The intended purpose of each segment.

## 4. Duplicate decisions

For each repeated passage, show:

- All candidate source locations.
- The version proposed for use.
- Why the other versions are omitted.
- Confirmation status. An unstruck duplicate must not be deleted without explicit approval.
- Whether the later passage is an intentional recap rather than an accidental duplicate.

## 5. Repair decisions

List sentences that become incomplete after removing strikethrough. Propose the minimum repair and label it as a repair, not original wording.

## 6. Open questions

Limit the confirmation request to decisions that materially change the edit:

1. Final order.
2. Deletion rule.
3. Repeated-take choice.
4. Brand spelling, names, and pronouns.
5. Spoken versus visual text classification.
6. Whether duplicate or recap material should remain.

## 7. Format validation gate

Before requesting script approval:

- Generate `format_ledger.json` with run-level strike and background data.
- Generate `script_manifest.json` with source paragraph IDs for every spoken section and visual card.
- Run `scripts/validate_format_coverage.py`.
- Include the validation result in the confirmation sheet.

Do not request approval while the validator reports hard errors.

## Script review prompt template

> 请审阅这份粗剪执行脚本草案：
> 1. 删除线内容全部不使用。
> 2. 最终顺序采用我整理的顺序，或按 [参考文件] 调整。
> 3. 重复段落采用 [方案]。
> 4. [品牌名、代词、待定句] 按 [方案] 统一。
> 5. 重复内容及灰色底中无删除线内容是否保留，按清单确认。
> 6. 格式覆盖校验已通过。
> 7. 确认脚本后再开始素材粗剪。

Do not edit footage until the user explicitly confirms or corrects the draft.

## Footage gate

The script review is the footage gate:

1. Generate the draft execution script and checklist together.
2. Wait for the user to approve or revise the script.
3. Start cutting footage only after approval.

