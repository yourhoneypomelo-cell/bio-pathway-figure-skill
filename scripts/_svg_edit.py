#!/usr/bin/env python3
"""lxml-first source-preserving SVG surgical edit helpers (re-exported by bio_canvas.py)."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
try:
    from lxml import etree as _ET
    _USING_LXML = True
except ImportError:
    import xml.etree.ElementTree as _ET  # type: ignore
    _USING_LXML = False

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
_FONT = (
    "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', 'Noto Sans CJK SC', "
    "'Source Han Sans SC', 'WenQuanYi Micro Hei', 'WenQuanYi Zen Hei', "
    "'Noto Sans CJK JP', 'Noto Sans SC', 'Droid Sans Fallback', 'Microsoft YaHei', 'SimHei', sans-serif"
)
_CSS = frozenset({"stroke", "fill", "stroke-dasharray", "stroke-width", "marker-end", "marker-start", "opacity"})
_SHAPES = frozenset({"rect", "circle", "ellipse", "polygon", "polyline", "line", "path"})
_LEAVES = _SHAPES | frozenset({"text", "image", "use"})
_EDGE = {
    "activation": ("#1E293B", "activation", False), "inhibition": ("#B91C1C", "inhibition", False),
    "tbar": ("#B91C1C", "inhibition", False), "blunt": ("#B91C1C", "inhibition", False),
    "catalysis": ("#047857", "catalysis", False), "translocation": ("#0F766E", "activation", False),
    "recruitment": ("#6D28D9", "activation", False), "reversible": ("#0369A1", "activation", True),
    "binding": ("#4338CA", "catalysis", True), "unspecified": ("#475569", "", False),
}


class SvgEditDoc:
    """Parsed SVG tree wrapper recording surgical edits."""
    def __init__(self, tree: Any, source_path: Path) -> None:
        self.tree, self.root, self.source_path = tree, tree.getroot(), Path(source_path)
        self.operations: list[dict[str, Any]] = []
    def find_by_id(self, elem_id: str) -> Any:
        return _by_id(self.root, elem_id)
    def find_parent(self, target: Any) -> Any:
        return _parent(self.root, target)


def _ln(t): return (t.split("}", 1)[1] if "}" in t else t) if isinstance(t, str) else ""
def _tag(n): return f"{{{SVG_NS}}}{n}"
def _log(ops, op, **kw): ops is not None and ops.append({"op": op, **kw})
def _res(tree): return (tree, tree.root, tree.operations) if isinstance(tree, SvgEditDoc) else ((None, tree.getroot(), None) if hasattr(tree, "getroot") else (None, tree, None))
def _by_id(root, eid): return next((e for e in root.iter() if _ln(e.tag) and e.get("id") == eid), None)
def _parent(root, target): return target.getparent() if _USING_LXML else next((p for p in root.iter() if _ln(p.tag) and any(c is target for c in p)), None)

def _pref(root, ref):
    if ref is None or ref in ("", "root"): return root
    if isinstance(ref, str):
        p = _by_id(root, ref)
        if p is None: raise KeyError(f"Parent id={ref!r} not found")
        return p
    return ref

def _eref(root, ref):
    if isinstance(ref, str):
        el = _by_id(root, ref)
        if el is None: raise KeyError(f"Element id={ref!r} not found")
        return el, ref
    return ref, ref.get("id") or _xpath(root, ref)

def _xpath(root, cur):
    parts = []
    while cur is not None:
        t, par = _ln(cur.tag) or "node", None if cur is root else _parent(root, cur)
        if par is None:
            parts.append(f"{t}[1]")
            break
        sibs = list(par)
        parts.append(f"{t}[{1 + sum(1 for s in sibs[:sibs.index(cur)] if _ln(s.tag) == t)}]")
        cur = par
    return "/" + "/".join(reversed(parts))

def _txt(par, x, y, text, sz=11.0, wt="600", fill="#0F172A", tid=None):
    at = {"x": f"{x:.1f}", "y": f"{y:.1f}", "text-anchor": "middle", "font-family": _FONT, "font-size": f"{sz:.1f}", "font-weight": wt, "fill": fill}
    if tid: at["id"] = tid
    el = _ET.SubElement(par, _tag("text"), **at)
    el.text = text
    return el

def _style(el, prop, val, ensure=False):
    cur, cls, pl = el.get("style"), bool(el.get("class")), prop.lower()
    if not cur:
        if cls and val is not None and pl in _CSS:
            el.set("style", f"{prop}:{val}")
        return
    found, out = False, []
    for p in cur.split(";"):
        if ":" in p:
            k, v = (x.strip() for x in p.split(":", 1))
            if k.lower() == pl:
                found = True
                if val is not None:
                    out.append((k, val))
            else:
                out.append((k, v))
    if not found and (cls or ensure) and val is not None and pl in _CSS:
        out.append((prop, val))
        found = True
    if found:
        el.set("style", ";".join(f"{k}:{v}" for k, v in out)) if out else el.attrib.pop("style", None)

def _apply_text(el, text, preserve_tspans=True):
    ts = [c for c in el if _ln(c.tag) == "tspan"]
    if preserve_tspans and ts:
        m = re.match(r"^([^\(]+?)(\s*\([^)]+\)\s*)$", text) if len(ts) == 2 else None
        if m:
            ts[0].text, ts[1].text = m.group(1), m.group(2)
        else:
            ts[0].text = text
            for ex in ts[1:]:
                ex.text = ex.tail = ""
        if el.text and el.text.strip():
            el.text = ""
    else:
        for c in list(el):
            el.remove(c)
        el.text = text

def load_svg(path: str | Path) -> SvgEditDoc:
    p = Path(path)
    t = _ET.parse(str(p), _ET.XMLParser(remove_comments=False, strip_cdata=False, resolve_entities=False)) if _USING_LXML else _ET.parse(str(p))
    return SvgEditDoc(t, p)

def save_svg(doc: SvgEditDoc, out_path: str | Path, edit_log_path: str | Path | None = None) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(_ET.tostring(doc.tree, encoding="utf-8", xml_declaration=True)) if _USING_LXML else doc.tree.write(str(out), encoding="utf-8", xml_declaration=True)
    if edit_log_path is not None:
        lp = Path(edit_log_path)
        lp.parent.mkdir(parents=True, exist_ok=True)
        lp.write_text(json.dumps({"mode": "edit_existing_svg", "source_svg": str(doc.source_path), "edited_svg": str(out), "lxml_used": _USING_LXML, "operations_count": len(doc.operations), "operations": doc.operations}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return out

def edit_text(doc: SvgEditDoc, elem_id: str, new_text: str, preserve_tspans: bool = True) -> bool:
    el, _ = _eref(doc.root, elem_id)
    before = "".join(el.itertext())
    _apply_text(el, new_text, preserve_tspans)
    _log(doc.operations, "edit_text", target_id=elem_id, before=before, after=new_text, preserve_tspans=preserve_tspans)
    return True

def set_attr(doc: SvgEditDoc, elem_id: str, **attrs: str | None) -> bool:
    el, _ = _eref(doc.root, elem_id)
    ch = {}
    for rk, val in attrs.items():
        k = rk.replace("_", "-")
        old = el.get(k)
        el.attrib.pop(k, None) if val is None else el.set(k, str(val))
        _style(el, k, None if val is None else str(val))
        ch[k] = {"before": old, "after": val}
    _log(doc.operations, "set_attr", target_id=elem_id, changes=ch)
    return True

def ensure_marker(doc: Any, marker_id: str, kind: str = "activation", color: str = "#334155") -> bool:
    _, root, ops = _res(doc)
    if _by_id(root, marker_id) is not None: return False
    defs = next((c for c in root if _ln(c.tag) == "defs"), None)
    if defs is None:
        defs = _ET.Element(_tag("defs"))
        root.insert(0, defs)
    kl = kind.lower()
    if kl in ("inhibition", "tbar", "blunt"): sp = ("14", "5", "7", "path", {"d": "M5,1 L5,13", "stroke": color, "stroke-width": "2.6", "stroke-linecap": "round"})
    elif kl in ("catalysis", "circle"): sp = ("10", "5", "5", "circle", {"cx": "5", "cy": "5", "r": "3.8", "fill": "#FFFFFF", "stroke": color, "stroke-width": "1.8"})
    elif kl in ("unspecified", "diamond"): sp = ("10", "5", "5", "polygon", {"points": "5,1 9,5 5,9 1,5", "fill": "#FFFFFF", "stroke": color, "stroke-width": "1.6"})
    else: sp = ("10", "9", "5", "path", {"d": "M0,1 L10,5 L0,9 Z", "fill": color})
    mk = _ET.SubElement(defs, _tag("marker"), id=marker_id, markerWidth="10", markerHeight=sp[0], refX=sp[1], refY=sp[2], orient="auto", markerUnits="userSpaceOnUse")
    _ET.SubElement(mk, _tag(sp[3]), **sp[4])
    _log(ops, "ensure_marker", marker_id=marker_id, kind=kind, color=color)
    return True

def set_edge_polarity(doc: SvgEditDoc, elem_id: str, marker_end_id: str | None = None, stroke: str | None = None, dasharray: str | None = None, auto_create_kind: str | None = None) -> bool:
    if stroke is None and ((marker_end_id and any(t in marker_end_id.lower() for t in ("tbar", "inh", "block", "repress"))) or (auto_create_kind and auto_create_kind.lower() in ("inhibition", "tbar", "blunt"))):
        stroke = "#B91C1C"
    if marker_end_id and auto_create_kind: ensure_marker(doc, marker_end_id, auto_create_kind, stroke or "#334155")
    return set_attr(doc, elem_id, **{k: v for k, v in (("marker-end", f"url(#{marker_end_id})" if marker_end_id is not None else None), ("stroke", stroke), ("stroke-dasharray", dasharray)) if v is not None})

def _edge_ep(el):
    t = _ln(el.tag)
    if t == "line": return tuple(float(el.get(a, "0")) for a in ("x1", "y1", "x2", "y2"))
    if t == "path":
        n = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", el.get("d") or "")]
        if len(n) >= 4: return n[0], n[1], n[-2 if len(n) % 2 == 0 else -3], n[-1 if len(n) % 2 == 0 else -2]
    return None

def add_badge_near(doc: SvgEditDoc, ref_elem_id: str, text: str, badge_id: str | None = None, dx: float = 42.0, dy: float = 0.0, fill: str = "#FEF3C7", stroke: str = "#D97706", text_color: str = "#92400E", font_size: float = 11.0) -> str:
    ref, _ = _eref(doc.root, ref_elem_id)
    par = doc.find_parent(ref)
    if par is None: par = doc.root
    ew, eh = max(28.0, sum(1.02 if ord(c) > 0x2E7F else 0.64 for c in text) * font_size + 14.0), font_size + 10.0
    ep = _edge_ep(ref)
    mx, my = ((ep[0] + ep[2]) / 2, (ep[1] + ep[3]) / 2) if ep else (float(ref.get("x", "0")) + float(ref.get("width", "0")) / 2, float(ref.get("y", "0")) + float(ref.get("height", "0")) / 2)
    if dy == 0.0 and ep and abs(ep[3] - ep[1]) > 1.8 * abs(ep[2] - ep[0]) and abs(ep[3] - ep[1]) >= 60.0:
        x1, y1, x2, y2 = ep
        my, mx = min(y1, y2) + abs(y2 - y1) * 0.34, (x1 + (x2 - x1) * 0.34) if y1 <= y2 else (x2 + (x1 - x2) * 0.34)
    edx = (1 if dx > 0 else -1) * max(abs(dx), ew / 2 + 10.0) if (ep and abs(ep[2] - ep[0]) < 12.0 and dx != 0) else dx
    cx, cy = mx + edx, my + dy
    bid = badge_id or f"badge-{ref_elem_id}-{re.sub(r'[^A-Za-z0-9]+', '_', text).strip('_').lower()}"
    g = _ET.SubElement(par, _tag("g"), id=bid)
    _ET.SubElement(g, _tag("rect"), x=f"{cx - ew / 2:.1f}", y=f"{cy - eh / 2:.1f}", width=f"{ew:.1f}", height=f"{eh:.1f}", rx=f"{eh / 2:.1f}", ry=f"{eh / 2:.1f}", fill=fill, stroke=stroke, **{"stroke-width": "1.3"})
    _txt(g, cx, cy + font_size * 0.35, text, font_size, "700", text_color)
    _log(doc.operations, "add_badge_near", ref_elem_id=ref_elem_id, badge_id=bid, text=text, local_center=[round(cx, 1), round(cy, 1)])
    return bid

def find_text_by_content(tree: Any, substr: str, regex: bool = False, auto_id: bool = False) -> list[Any]:
    _, root, _ = _res(tree)
    pat = re.compile(substr) if regex else None
    hit = (lambda s: bool(pat.search(s))) if pat else (lambda s: substr in s)
    out = []
    for el in root.iter():
        if _ln(el.tag) != "text": continue
        lts = [c for c in el.iter() if c is not el and _ln(c.tag) == "tspan" and not any(_ln(k.tag) == "tspan" for k in c)]
        other = bool((el.text or "").strip()) or any((c.tail or "").strip() for c in lts)
        th = [c for c in lts if hit("".join(c.itertext()))] if (len(lts) > 1 or (len(lts) == 1 and other)) else []
        if th: out.extend(th)
        elif hit("".join(el.itertext())) or hit(" ".join(t.strip() for t in el.itertext() if t and t.strip())): out.append(el)
    if auto_id:
        used, n = {e.get("id") for e in root.iter() if _ln(e.tag) and e.get("id")}, 1
        for m in out:
            if not m.get("id"):
                while f"auto-txt-{n}" in used: n += 1
                m.set("id", f"auto-txt-{n}")
                used.add(f"auto-txt-{n}")
    return out

def edit_text_by_content(tree: Any, old_substr: str, new_text: str, regex: bool = False, preserve_tspans: bool = True, replace_all: bool = False, replace_substring: bool = False, assign_id: bool = False) -> int:
    _, root, ops = _res(tree)
    tgts = find_text_by_content(tree, old_substr, regex, assign_id)
    tgts = tgts if replace_all else tgts[:1]
    pat = re.compile(old_substr) if (regex and replace_substring) else None
    for el in tgts:
        before = "".join(el.itertext())
        upd = (pat.sub(new_text, before) if pat else before.replace(old_substr, new_text)) if replace_substring else new_text
        _apply_text(el, upd, preserve_tspans)
        _log(ops, "edit_text_by_content", target_id=el.get("id") or _xpath(root, el), before=before, after=upd, matched_substr=old_substr)
    return len(tgts)

def recolor(tree: Any, elem_id_or_el: Any, fill: str | None = None, stroke: str | None = None) -> bool:
    _, root, ops = _res(tree)
    el, tid = _eref(root, elem_id_or_el)
    t = _ln(el.tag)
    if t == "g":
        tgts = [c for c in el.iter() if c is not el and _ln(c.tag) in _SHAPES] or [el]
    elif t == "text":
        tgts = [el] + [c for c in el.iter() if c is not el and _ln(c.tag) == "tspan" and (c.get("fill") or c.get("stroke") or any(p in (c.get("style") or "").lower() for p in ("fill", "stroke")))]
    else:
        tgts = [el]
    for node in tgts:
        for prop, val in (("fill", fill), ("stroke", stroke)):
            if val is not None:
                node.set(prop, str(val))
                _style(node, prop, str(val), True)
    _log(ops, "recolor", target_id=tid, fill=fill, stroke=stroke)
    return True

def add_node(tree: Any, parent_id_or_root: Any, nid: str, label: str, x: float, y: float, w: float, h: float, fill: str = "#F8FAFC", stroke: str = "#334155", text_color: str = "#0F172A", font_size: float = 12.0, rx: float = 8.0) -> Any:
    _, root, ops = _res(tree)
    g = _ET.SubElement(_pref(root, parent_id_or_root), _tag("g"), id=nid)
    _ET.SubElement(g, _tag("rect"), id=f"box-{nid}", x=f"{x:.1f}", y=f"{y:.1f}", width=f"{w:.1f}", height=f"{h:.1f}", rx=f"{rx:.1f}", ry=f"{rx:.1f}", fill=fill, stroke=stroke, **{"stroke-width": "1.6"})
    cx, lines = x + w / 2, [ln for ln in str(label).splitlines() if ln.strip()] or [str(label)]
    if len(lines) == 1:
        _txt(g, cx, y + h / 2 + font_size * 0.35, lines[0], font_size, "600", text_color, f"lbl-{nid}")
    else:
        lh = font_size * 1.25
        t = _txt(g, cx, y + h / 2 - (len(lines) - 1) * lh / 2 + font_size * 0.35, "", font_size, "600", text_color, f"lbl-{nid}")
        t.text = None
        for i, ln in enumerate(lines):
            _ET.SubElement(t, _tag("tspan"), x=f"{cx:.1f}", dy="0" if i == 0 else f"{lh:.1f}").text = ln
    _log(ops, "add_node", node_id=nid, label=label, bbox=[x, y, w, h])
    return g

def add_edge(tree: Any, parent_id_or_root: Any, eid: str, x1: float, y1: float, x2: float, y2: float, polarity: str = "activation", label: str | None = None, stroke: str | None = None, dasharray: str | None = None, stroke_width: float = 2.0) -> Any:
    _, root, ops = _res(tree)
    par = _pref(root, parent_id_or_root)
    dcol, mkind, both = _EDGE.get(polarity.lower(), ("#1E293B", "activation", False))
    col = stroke or dcol
    at = {"id": eid, "d": f"M{x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f}", "fill": "none", "stroke": col, "stroke-width": f"{stroke_width:.1f}"}
    if dasharray:
        at["stroke-dasharray"] = dasharray
    if mkind:
        mk_id = f"mk-edit-{mkind}-{re.sub(r'[^A-Za-z0-9]', '', col).lower()}"
        ensure_marker(tree, mk_id, mkind, col)
        at["marker-end"] = f"url(#{mk_id})"
        if both:
            at["marker-start"] = f"url(#{mk_id})"
    pel = _ET.SubElement(par, _tag("path"), **at)
    if label:
        _txt(par, (x1 + x2) / 2, (y1 + y2) / 2 - 6, label, 11.0, "600", col, f"lbl-{eid}")
    _log(ops, "add_edge", edge_id=eid, polarity=polarity, points=[x1, y1, x2, y2], label=label)
    return pel

def remove_element(tree: Any, elem_id: Any) -> bool:
    _, root, ops = _res(tree)
    el, tid = _eref(root, elem_id)
    par = _parent(root, el)
    if par is None: return False
    par.remove(el)
    _log(ops, "remove_element", target_id=tid, tag=_ln(el.tag))
    return True

def _fp(el):
    def _s(n):
        t = _ln(n.tag)
        if not t: return ""
        at = sorted((k, re.sub(r"\s+", " ", v.strip())) for k, v in n.attrib.items())
        return json.dumps([t, at, re.sub(r"\s+", " ", (n.text or "").strip()), [_s(c) for c in n if _ln(c.tag)]], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(_s(el).encode("utf-8")).hexdigest()[:16]

def _parse_root(src):
    if isinstance(src, SvgEditDoc): return src.root
    if isinstance(src, (str, Path)):
        raw = src.lstrip("\ufeff").encode("utf-8") if (isinstance(src, str) and src.lstrip().startswith("<")) else Path(src).read_bytes()
        raw = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
        return _ET.fromstring(raw, _ET.XMLParser(remove_comments=False, strip_cdata=False, resolve_entities=False)) if _USING_LXML else _ET.fromstring(raw)
    return src.getroot() if hasattr(src, "getroot") else src

def _struct_fps(root):
    xps, bag = {}, Counter()
    def _w(node, pref):
        cnt = {}
        for ch in node:
            t = _ln(ch.tag)
            if not t or t in ("defs", "style", "metadata", "title", "desc"): continue
            cnt[t] = cnt.get(t, 0) + 1
            xp = f"{pref}/{t}[{cnt[t]}]"
            if t in _LEAVES:
                fp = _fp(ch)
                xps[xp], bag[(t, fp)] = fp, bag[(t, fp)] + 1
            else: _w(ch, xp)
    _w(root, f"/{_ln(root.tag) or 'svg'}[1]")
    return xps, bag

def compute_diff_source_proof(orig_svg: Any, edited_svg: Any, orig_render: Any = None, edit_render: Any = None, orig_png: Any = None, edit_png: Any = None, modified_ids_hint: Any = None) -> dict[str, Any]:
    o_r, e_r = _parse_root(orig_svg), _parse_root(edited_svg)
    o_id = {e.get("id"): e for e in o_r.iter() if _ln(e.tag) and e.get("id")}
    e_id = {e.get("id"): e for e in e_r.iter() if _ln(e.tag) and e.get("id")}
    c_id = {e.get("id") for e in list(o_r) + [o_r] if _ln(e.tag) and e.get("id")}
    added, removed = sorted((set(e_id) - set(o_id)) - c_id), sorted((set(o_id) - set(e_id)) - c_id)
    common = sorted((set(o_id) & set(e_id)) - c_id)
    changed = [i for i in common if _fp(o_id[i]) != _fp(e_id[i])]
    cons_id, tot_id = len(common) - len(changed), len(set(o_id) - c_id)
    ox, ob = _struct_fps(o_r)
    ex, eb = _struct_fps(e_r)
    s_cons = max(sum(1 for xp, fp in ox.items() if ex.get(xp) == fp), sum((ob & eb).values()))
    s_tot, s_rat = len(ox), round(s_cons / len(ox), 4) if ox else 0.0
    non_empty, sparse = bool(changed or added or removed) or (_fp(o_r) != _fp(e_r)), tot_id < 3
    ok = bool(non_empty and s_cons > 0 and s_rat >= 0.5) if sparse else bool(non_empty and cons_id > 0 and (cons_id / tot_id) >= 0.5)
    return {
        "conserved_elements": s_cons if sparse else cons_id, "conserved_id_elements": cons_id,
        "total_orig_id_elements": tot_id, "preserved_id_ratio": round(cons_id / tot_id, 4) if tot_id else None,
        "conserved_structural_elements": s_cons, "total_orig_structural_elements": s_tot,
        "preserved_structural_ratio": s_rat, "id_sparse_mode": sparse,
        "changed_elements": changed[:20], "added_elements": added[:20], "removed_elements": removed[:20],
        "non_empty_diff": non_empty, "passed": ok,
    }
