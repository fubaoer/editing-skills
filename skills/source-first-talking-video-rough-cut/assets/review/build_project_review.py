import argparse
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--script-name", required=True)
    args = parser.parse_args()

    data = json.loads(args.data.read_text(encoding="utf-8"))
    for item in data.get("items", []):
        previews = item.get("audioPreviews", [])
        if item.get("previewPolicy") == "REQUIRED" and not previews:
            parser.error(f"required audio preview missing for item {item.get('id')}")
        for preview in previews:
            if not preview.get("label") or not preview.get("path"):
                parser.error(f"invalid audio preview for item {item.get('id')}")
            preview_path = Path(str(preview["path"]))
            if not preview_path.is_absolute():
                preview_path = args.data.parent / preview_path
            if not preview_path.exists():
                parser.error(f"audio preview file not found: {preview_path}")

    template = (ROOT / "script-review.html").read_text(encoding="utf-8")

    items_js = json.dumps(data["items"], ensure_ascii=False, indent=6)
    items_js = items_js.replace("\n", "\n    ")
    template = re.sub(
        r"const items = \[.*?\n    \];",
        lambda _match: f"const items = {items_js};",
        template,
        count=1,
        flags=re.S,
    )

    targets_js = json.dumps(data["scriptTargets"], ensure_ascii=False, indent=6)
    targets_js = targets_js.replace("\n", "\n    ")
    template = re.sub(
        r"const scriptTargets = \{.*?\n    \};",
        lambda _match: f"const scriptTargets = {targets_js};",
        template,
        count=1,
        flags=re.S,
    )

    review_name = args.output.name
    state_version = int(data.get("stateVersion", 2))
    template = template.replace(
        "const STATE_VERSION = 2;",
        f"const STATE_VERSION = {state_version};",
        1,
    )
    replacements = {
        "毕跃森采访粗剪评审": data["projectTitle"],
        "byston-roughcut-review-v2": data["storageKey"],
        "提交毕跃森粗剪评审": f"提交{data['projectTitle'].replace('采访粗剪评审', '')}粗剪评审",
        "document: \"毕跃森采访粗剪执行脚本\"": (
            f"document: \"{data['projectTitle'].replace('评审', '执行脚本')}\""
        ),
        "已应用上一轮反馈；请继续核对脚本原话与生成口播": (
            "请逐段核对脚本原话、生成口播与剪辑风险"
        ),
        "点击提交后会启动一次性 Codex 任务，并自动关闭页面。": (
            "点击提交后会保存本轮反馈，提交成功后自动关闭页面。"
        ),
        "点击提交后会启动一次性 Codex 任务，成功后自动关闭页面。": (
            "点击提交后会保存本轮反馈，成功后自动关闭页面。"
        ),
        (
            "用户已通过粗剪评审页提交反馈。请读取下面的评审数据，"
            "按建议更新粗剪执行脚本和评审页。"
        ): (
            f"用户已通过{data['projectTitle']}页提交反馈。请读取下面的评审数据，"
            f"更新 `{args.script_name}` 和 `{review_name}`。"
        ),
    }
    for old, new in replacements.items():
        template = template.replace(old, new)

    item_count = len(data["items"])
    template = template.replace("0 / 21", f"0 / {item_count}")
    template = template.replace(
        'aria-valuemax="21"',
        f'aria-valuemax="{item_count}"',
    )
    template = template.replace(
        '<div id="pendingMetric" class="metric-value">21</div>',
        f'<div id="pendingMetric" class="metric-value">{item_count}</div>',
    )
    template = template.replace(
        '<div id="statusTitle" class="status-title">还有 21 项待审</div>',
        f'<div id="statusTitle" class="status-title">还有 {item_count} 项待审</div>',
    )

    args.output.write_text(template, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
