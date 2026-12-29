"""Formatting-aware DOCX reader for the rough-cut audit.

Reads strike, color, shading and highlight at run level without python-docx,
and writes a JSON format ledger plus a readable annotated dump.
"""

import json
import re
import sys
import unicodedata
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS = {"w": W[1:-1]}
TIMECODE_RE = re.compile(r"[（(](\d{1,2}:\d{2}(?::\d{2})?)[）)]")


def wval(el):
    if el is None:
        return None
    return el.get(W + "val")


def load_styles(zf):
    styles = {}
    root = ET.fromstring(zf.read("word/styles.xml"))
    for st in root.findall(W + "style"):
        sid = st.get(W + "styleId")
        name_el = st.find(W + "name")
        based = st.find(W + "basedOn")
        rpr = st.find(W + "rPr")
        def rprops(rpr_el):
            out = {}
            if rpr_el is None:
                return out
            strike = rpr_el.find(W + "strike")
            if strike is not None:
                out["strike"] = wval(strike) not in ("0", "false", "none")
            color = rpr_el.find(W + "color")
            if color is not None:
                out["color"] = color.get(W + "val")
            shd = rpr_el.find(W + "shd")
            if shd is not None:
                out["shd_fill"] = shd.get(W + "fill")
                out["shd_val"] = shd.get(W + "val")
            hl = rpr_el.find(W + "highlight")
            if hl is not None:
                out["highlight"] = wval(hl)
            return out
        styles[sid] = {
            "type": st.get(W + "type"),
            "name": name_el.get(W + "val") if name_el is not None else sid,
            "basedOn": wval(based),
            "rpr": rprops(rpr),
        }
    return styles


def resolve_style(styles, sid):
    chain = []
    seen = set()
    while sid and sid in styles and sid not in seen:
        seen.add(sid)
        chain.append(styles[sid])
        sid = styles[sid]["basedOn"]
    merged = {}
    for st in reversed(chain):
        merged.update(st["rpr"])
    return merged, chain


def run_props(run, styles):
    rpr = run.find(W + "rPr")
    direct = {}
    rstyle = None
    if rpr is not None:
        rstyle = wval(rpr.find(W + "rStyle"))
        strike = rpr.find(W + "strike")
        if strike is not None:
            direct["strike"] = wval(strike) not in ("0", "false", "none")
        color = rpr.find(W + "color")
        if color is not None:
            direct["color"] = color.get(W + "val")
        shd = rpr.find(W + "shd")
        if shd is not None:
            direct["shd_fill"] = shd.get(W + "fill")
            direct["shd_val"] = shd.get(W + "val")
        hl = rpr.find(W + "highlight")
        if hl is not None:
            direct["highlight"] = wval(hl)
    inherited, chain = ({}, [])
    if rstyle:
        inherited, chain = resolve_style(styles, rstyle)
    eff = dict(inherited)
    eff.update(direct)
    return eff, rstyle, [s["name"] for s in chain]


def run_text(run):
    parts = []
    for ch in run:
        tag = ch.tag
        if tag == W + "t":
            parts.append(ch.text or "")
        elif tag == W + "tab":
            parts.append("\t")
        elif tag == W + "br":
            parts.append("\n")
        elif tag == W + "cr":
            parts.append("\n")
    return "".join(parts)


def iter_paragraphs(node):
    for child in node:
        if child.tag == W + "p":
            yield child
        else:
            yield from iter_paragraphs(child)


def child_runs(node):
    for ch in node:
        if ch.tag == W + "r":
            yield ch
        elif ch.tag in (W + "hyperlink", W + "sdt", W + "sdtContent", W + "ins", W + "smartTag", W + "fldSimple"):
            yield from child_runs(ch)


def is_red(color):
    if not color:
        return False
    c = color.upper()
    if c in ("D83931", "FF0000", "C00000", "E36C0A", "DE7802", "ED7D31"):
        return c in ("D83931", "FF0000", "C00000")
    try:
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except ValueError:
        return False
    return r >= 180 and g <= 100 and b <= 100


def audit(docx_path):
    with zipfile.ZipFile(docx_path) as zf:
        styles = load_styles(zf)
        root = ET.fromstring(zf.read("word/document.xml"))
        has_comments = "word/comments.xml" in zf.namelist()
        comments = []
        if has_comments:
            croot = ET.fromstring(zf.read("word/comments.xml"))
            for c in croot.findall(W + "comment"):
                txt = "".join(t.text or "" for t in c.iter(W + "t"))
                comments.append({"id": c.get(W + "id"), "author": c.get(W + "author"), "text": txt})
    body = root.find(W + "body")
    paragraphs = []
    for idx, p in enumerate(iter_paragraphs(body)):
        ppr = p.find(W + "pPr")
        pstyle = wval(ppr.find(W + "pStyle")) if ppr is not None else None
        style_name = styles.get(pstyle, {}).get("name") if pstyle else None
        runs = []
        for ridx, r in enumerate(child_runs(p)):
            txt = run_text(r)
            if not txt:
                continue
            eff, rstyle, chain = run_props(r, styles)
            runs.append({
                "run_id": f"r{ridx + 1:02d}",
                "text": txt,
                "rstyle": rstyle,
                "style_chain": chain,
                "strike": bool(eff.get("strike")),
                "color": eff.get("color"),
                "red_text": is_red(eff.get("color")),
                "shd_fill": eff.get("shd_fill"),
                "shd_val": eff.get("shd_val"),
                "highlight": eff.get("highlight"),
            })
        text = "".join(r["text"] for r in runs)
        def meaningful(text):
            return "".join(
                ch for ch in text
                if not ch.isspace() and unicodedata.category(ch)[0] not in {"P", "S"}
            )

        nonws = [r for r in runs if any(not ch.isspace() for ch in r["text"])]
        meaningful_runs = [r for r in runs if meaningful(r["text"])]
        fully_struck = bool(meaningful_runs) and all(r["strike"] for r in meaningful_runs)
        m = TIMECODE_RE.search(text)
        paragraphs.append({
            "id": f"p{idx + 1:04d}",
            "paragraph_index": idx + 1,
            "pstyle": pstyle,
            "pstyle_name": style_name,
            "text": text,
            "locator": m.group(1) if m else None,
            "runs": runs,
            "fully_struck": fully_struck,
            "has_strike": any(r["strike"] for r in nonws),
            "has_red": any(r["red_text"] for r in nonws),
            "has_shading": any((r.get("shd_fill") or "").upper() not in ("", "AUTO", "FFFFFF") for r in nonws),
            "has_highlight": any(r.get("highlight") for r in nonws),
        })
    return {
        "source": str(docx_path),
        "has_comments": has_comments,
        "comments": comments,
        "paragraph_count": len(paragraphs),
        "paragraphs": paragraphs,
    }


def annotated(ledger):
    lines = []
    for p in ledger["paragraphs"]:
        flags = []
        if p["fully_struck"]:
            flags.append("FULLY_STRUCK")
        elif p["has_strike"]:
            flags.append("PARTIAL_STRIKE")
        if p["has_red"]:
            flags.append("RED")
        if p["has_shading"]:
            flags.append("SHADE")
        if p["has_highlight"]:
            flags.append("HL")
        if p["pstyle"]:
            flags.append("STYLE=" + str(p["pstyle_name"] or p["pstyle"]))
        flag_s = ",".join(flags) if flags else "-"
        loc = p["locator"] or ""
        lines.append(f"[{p['id']}] {flag_s} {loc}")
        for r in p["runs"]:
            tags = []
            if r["strike"]:
                tags.append("S")
            if r["red_text"]:
                tags.append("RED")
            if r["shd_fill"] and r["shd_fill"].upper() not in ("AUTO", "FFFFFF"):
                tags.append("SHD=" + r["shd_fill"])
            if r["highlight"]:
                tags.append("HL=" + str(r["highlight"]))
            if not tags:
                lines.append("    " + r["text"].replace("\n", "\\n").replace("\t", " "))
            else:
                lines.append(f"    <{'+'.join(tags)}>{r['text']!r}</>")
        lines.append("")
    return "\n".join(lines)


def main():
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    for arg in sys.argv[2:]:
        p = Path(arg)
        ledger = audit(str(p))
        stem = p.stem
        (out_dir / f"{stem}_format_ledger.json").write_text(
            json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (out_dir / f"{stem}_annotated.txt").write_text(
            annotated(ledger), encoding="utf-8"
        )
        ps = ledger["paragraphs"]
        print(
            stem,
            "paragraphs:", len(ps),
            "fully_struck:", sum(1 for x in ps if x["fully_struck"]),
            "partial_strike:", sum(1 for x in ps if x["has_strike"] and not x["fully_struck"]),
            "red:", sum(1 for x in ps if x["has_red"]),
            "shaded:", sum(1 for x in ps if x["has_shading"]),
            "highlight:", sum(1 for x in ps if x["has_highlight"]),
            "comments:", len(ledger["comments"]),
        )


if __name__ == "__main__":
    main()
