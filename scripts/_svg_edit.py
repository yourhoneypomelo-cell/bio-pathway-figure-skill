#!/usr/bin/env python3
"""Internal lxml-first source-preserving SVG surgical edit helpers (re-exported by bio_canvas.py).

Preserves XML comments, processing instructions, CDATA <style> blocks, third-party namespaces
(xmlns:xlink, xmlns:inkscape), matrix transforms, and untouched elements byte/structure-intact.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

try:
    from lxml import etree as _ET
    _USING_LXML = True
except ImportError:
    import xml.etree.ElementTree as _ET  # type: ignore
    _USING_LXML = False

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"


class SvgEditDoc:
    """Wrapper around a parsed SVG tree recording every surgical edit for edit_record.json."""

    def __init__(self, tree: Any, source_path: Path) -> None:
        self.tree = tree
        self.root = tree.getroot()
        self.source_path = Path(source_path)
        self.operations: List[Dict[str, Any]] = []

    def find_by_id(self, elem_id: str) -> Any:
        for el in self.root.iter():
            if isinstance(el.tag, str) and el.get("id") == elem_id:
                return el
        return None

    def find_parent(self, target: Any) -> Any:
        if _USING_LXML:
            return target.getparent()
        for parent in self.root.iter():
            if isinstance(parent.tag, str):
                for child in parent:
                    if child is target:
                        return parent
        return None


def _local_name(tag: Any) -> str:
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _svg_tag(name: str) -> str:
    return f"{{{SVG_NS}}}{name}"


def _parse_inline_style(style_str: Optional[str]) -> List[Tuple[str, str]]:
    if not style_str:
        return []
    out: List[Tuple[str, str]] = []
    for part in style_str.split(";"):
        part = part.strip()
        if not part or ":" not in part:
            continue
        k, v = part.split(":", 1)
        out.append((k.strip(), v.strip()))
    return out


def _format_inline_style(pairs: List[Tuple[str, str]]) -> str:
    return ";".join(f"{k}:{v}" for k, v in pairs)


_CSS_PRESENTATION_PROPS = frozenset({
    "stroke", "fill", "stroke-dasharray", "stroke-width", "marker-end", "marker-start", "opacity",
})


def _update_style_prop(el: Any, prop: str, value: Optional[str]) -> None:
    """Update or remove a CSS property inside inline style="..." to avoid specificity conflicts."""
    cur = el.get("style")
    has_class = bool(el.get("class"))
    if not cur:
        if has_class and value is not None and prop.lower() in _CSS_PRESENTATION_PROPS:
            el.set("style", f"{prop}:{value}")
        return
    pairs = _parse_inline_style(cur)
    found = False
    new_pairs: List[Tuple[str, str]] = []
    for k, v in pairs:
        if k.lower() == prop.lower():
            found = True
            if value is not None:
                new_pairs.append((k, value))
        else:
            new_pairs.append((k, v))
    if not found and has_class and value is not None and prop.lower() in _CSS_PRESENTATION_PROPS:
        new_pairs.append((prop, value))
        found = True
    if found:
        if new_pairs:
            el.set("style", _format_inline_style(new_pairs))
        else:
            del el.attrib["style"]


def load_svg(path: str | Path) -> SvgEditDoc:
    """Parse an existing SVG preserving XML comments, CDATA, namespaces, and transforms."""
    p = Path(path)
    if _USING_LXML:
        parser = _ET.XMLParser(remove_comments=False, strip_cdata=False, resolve_entities=False)
        tree = _ET.parse(str(p), parser)
    else:
        tree = _ET.parse(str(p))
    return SvgEditDoc(tree=tree, source_path=p)


def save_svg(doc: SvgEditDoc, out_path: str | Path, edit_log_path: Optional[str | Path] = None) -> Path:
    """Write edited SVG (UTF-8, XML declaration) and optional JSON edit_record."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if _USING_LXML:
        raw = _ET.tostring(doc.tree, encoding="utf-8", xml_declaration=True)
        out.write_bytes(raw)
    else:
        doc.tree.write(str(out), encoding="utf-8", xml_declaration=True)

    if edit_log_path is not None:
        lp = Path(edit_log_path)
        lp.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "mode": "edit_existing_svg",
            "source_svg": str(doc.source_path),
            "edited_svg": str(out),
            "lxml_used": _USING_LXML,
            "operations_count": len(doc.operations),
            "operations": doc.operations,
        }
        lp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return out


def edit_text(doc: SvgEditDoc, elem_id: str, new_text: str, preserve_tspans: bool = True) -> bool:
    """Surgically replace text of a <text> or <tspan> by @id while preserving styles/classes."""
    el = doc.find_by_id(elem_id)
    if el is None:
        raise KeyError(f"Element id={elem_id!r} not found in {doc.source_path}")
    before = "".join(el.itertext())
    tspans = [c for c in el if isinstance(c.tag, str) and _local_name(c.tag) == "tspan"]
    if preserve_tspans and tspans:
        # Place updated text in primary tspan (or split parenthetical suffix cleanly into 2nd tspan if 2 exist)
        m = re.match(r"^([^\(]+?)(\s*\([^)]+\)\s*)$", new_text) if len(tspans) == 2 else None
        if m:
            tspans[0].text = m.group(1)
            tspans[1].text = m.group(2)
        else:
            tspans[0].text = new_text
            for extra in tspans[1:]:
                extra.text = ""
                extra.tail = ""
        if el.text and el.text.strip():
            el.text = ""
    else:
        for child in list(el):
            el.remove(child)
        el.text = new_text

    doc.operations.append({
        "op": "edit_text",
        "target_id": elem_id,
        "before": before,
        "after": new_text,
        "preserve_tspans": preserve_tspans,
    })
    return True


def set_attr(doc: SvgEditDoc, elem_id: str, **attrs: Optional[str]) -> bool:
    """Set or update attributes on an element by @id (synchronizing inline CSS style properties)."""
    el = doc.find_by_id(elem_id)
    if el is None:
        raise KeyError(f"Element id={elem_id!r} not found in {doc.source_path}")
    changes: Dict[str, Any] = {}
    for raw_k, val in attrs.items():
        k = raw_k.replace("_", "-")
        old_val = el.get(k)
        if val is None:
            if k in el.attrib:
                del el.attrib[k]
            _update_style_prop(el, k, None)
        else:
            el.set(k, str(val))
            _update_style_prop(el, k, str(val))
        changes[k] = {"before": old_val, "after": val}
    doc.operations.append({"op": "set_attr", "target_id": elem_id, "changes": changes})
    return True


def ensure_marker(
    doc: SvgEditDoc,
    marker_id: str,
    kind: str = "activation",
    color: str = "#334155",
) -> bool:
    """Ensure <marker id=marker_id markerUnits='userSpaceOnUse'> exists inside <defs>."""
    if doc.find_by_id(marker_id) is not None:
        return False
    defs = None
    for child in doc.root:
        if isinstance(child.tag, str) and _local_name(child.tag) == "defs":
            defs = child
            break
    if defs is None:
        defs = _ET.Element(_svg_tag("defs"))
        doc.root.insert(0, defs)

    kind_l = kind.lower()
    if kind_l in ("inhibition", "tbar", "blunt"):
        mk = _ET.SubElement(
            defs, _svg_tag("marker"),
            id=marker_id, markerWidth="10", markerHeight="14",
            refX="5", refY="7", orient="auto", markerUnits="userSpaceOnUse",
        )
        _ET.SubElement(mk, _svg_tag("path"), d="M5,1 L5,13", stroke=color, **{"stroke-width": "2.6", "stroke-linecap": "round"})
    elif kind_l in ("catalysis", "circle"):
        mk = _ET.SubElement(
            defs, _svg_tag("marker"),
            id=marker_id, markerWidth="10", markerHeight="10",
            refX="5", refY="5", orient="auto", markerUnits="userSpaceOnUse",
        )
        _ET.SubElement(mk, _svg_tag("circle"), cx="5", cy="5", r="3.8", fill="#FFFFFF", stroke=color, **{"stroke-width": "1.8"})
    elif kind_l in ("unspecified", "diamond"):
        mk = _ET.SubElement(
            defs, _svg_tag("marker"),
            id=marker_id, markerWidth="10", markerHeight="10",
            refX="5", refY="5", orient="auto", markerUnits="userSpaceOnUse",
        )
        _ET.SubElement(mk, _svg_tag("polygon"), points="5,1 9,5 5,9 1,5", fill="#FFFFFF", stroke=color, **{"stroke-width": "1.6"})
    else:
        mk = _ET.SubElement(
            defs, _svg_tag("marker"),
            id=marker_id, markerWidth="10", markerHeight="10",
            refX="9", refY="5", orient="auto", markerUnits="userSpaceOnUse",
        )
        _ET.SubElement(mk, _svg_tag("path"), d="M0,1 L10,5 L0,9 Z", fill=color)

    doc.operations.append({"op": "ensure_marker", "marker_id": marker_id, "kind": kind, "color": color})
    return True


def set_edge_polarity(
    doc: SvgEditDoc,
    elem_id: str,
    marker_end_id: Optional[str] = None,
    stroke: Optional[str] = None,
    dasharray: Optional[str] = None,
    auto_create_kind: Optional[str] = None,
) -> bool:
    """Update an existing edge's marker-end/stroke/dasharray safely across XML attrs and inline CSS."""
    if stroke is None and (
        (marker_end_id and any(tok in marker_end_id.lower() for tok in ("tbar", "inh", "block", "repress")))
        or (auto_create_kind and auto_create_kind.lower() in ("inhibition", "tbar", "blunt"))
    ):
        stroke = "#B91C1C"
    if marker_end_id and auto_create_kind:
        ensure_marker(doc, marker_end_id, kind=auto_create_kind, color=stroke or "#334155")
    updates: Dict[str, Optional[str]] = {}
    if marker_end_id is not None:
        updates["marker-end"] = f"url(#{marker_end_id})"
    if stroke is not None:
        updates["stroke"] = stroke
    if dasharray is not None:
        updates["stroke-dasharray"] = dasharray
    return set_attr(doc, elem_id, **updates)


def _extract_edge_endpoints(el: Any) -> Optional[Tuple[float, float, float, float]]:
    tag = _local_name(el.tag)
    if tag == "line":
        return (
            float(el.get("x1", "0")), float(el.get("y1", "0")),
            float(el.get("x2", "0")), float(el.get("y2", "0")),
        )
    if tag == "path":
        d = el.get("d") or ""
        nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", d)]
        if len(nums) >= 4:
            pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            return pts[0][0], pts[0][1], pts[-1][0], pts[-1][1]
    return None


def _extract_edge_midpoint(el: Any) -> Tuple[float, float]:
    ep = _extract_edge_endpoints(el)
    if ep is not None:
        x1, y1, x2, y2 = ep
        return (x1 + x2) / 2.0, (y1 + y2) / 2.0
    x = float(el.get("x", "0"))
    y = float(el.get("y", "0"))
    w = float(el.get("width", "0"))
    h = float(el.get("height", "0"))
    return x + w / 2.0, y + h / 2.0


def add_badge_near(
    doc: SvgEditDoc,
    ref_elem_id: str,
    text: str,
    badge_id: Optional[str] = None,
    dx: float = 42.0,
    dy: float = 0.0,
    fill: str = "#FEF3C7",
    stroke: str = "#D97706",
    text_color: str = "#92400E",
    font_size: float = 11.0,
) -> str:
    """Insert a compact pill badge into the SAME coordinate group as ref_elem_id (inherits matrix CTM!)."""
    ref = doc.find_by_id(ref_elem_id)
    if ref is None:
        raise KeyError(f"Reference element id={ref_elem_id!r} not found in {doc.source_path}")
    parent = doc.find_parent(ref)
    if parent is None:
        parent = doc.root

    text_w = sum(1.02 if ord(ch) > 0x2E7F else 0.64 for ch in text) * font_size
    est_w = max(28.0, text_w + 14.0)
    est_h = font_size + 10.0

    mx, my = _extract_edge_midpoint(ref)
    ep = _extract_edge_endpoints(ref)
    if dy == 0.0 and ep is not None:
        x1, y1, x2, y2 = ep
        if abs(y2 - y1) > 1.8 * abs(x2 - x1) and abs(y2 - y1) >= 60.0:
            my = min(y1, y2) + abs(y2 - y1) * 0.34
            mx = (x1 + (x2 - x1) * 0.34) if y1 <= y2 else (x2 + (x1 - x2) * 0.34)
    eff_dx = dx
    if ep is not None and abs(ep[2] - ep[0]) < 12.0:
        if dx > 0:
            eff_dx = max(dx, est_w / 2.0 + 10.0)
        elif dx < 0:
            eff_dx = -max(abs(dx), est_w / 2.0 + 10.0)
    cx, cy = mx + eff_dx, my + dy
    bid = badge_id or f"badge-{ref_elem_id}-{re.sub(r'[^A-Za-z0-9]+', '_', text).strip('_').lower()}"

    g = _ET.SubElement(parent, _svg_tag("g"), id=bid)
    _ET.SubElement(
        g, _svg_tag("rect"),
        x=f"{cx - est_w / 2.0:.1f}", y=f"{cy - est_h / 2.0:.1f}",
        width=f"{est_w:.1f}", height=f"{est_h:.1f}",
        rx=f"{est_h / 2.0:.1f}", ry=f"{est_h / 2.0:.1f}",
        fill=fill, stroke=stroke, **{"stroke-width": "1.3"},
    )
    t = _ET.SubElement(
        g, _svg_tag("text"),
        x=f"{cx:.1f}", y=f"{cy + font_size * 0.35:.1f}",
        **{
            "text-anchor": "middle",
            "font-family": "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', 'Noto Sans CJK SC', 'Noto Sans CJK JP', 'Microsoft YaHei', 'SimHei', sans-serif",
            "font-size": f"{font_size:.1f}",
            "font-weight": "700",
            "fill": text_color,
        },
    )
    t.text = text

    doc.operations.append({
        "op": "add_badge_near",
        "ref_elem_id": ref_elem_id,
        "badge_id": bid,
        "text": text,
        "local_center": [round(cx, 1), round(cy, 1)],
    })
    return bid
