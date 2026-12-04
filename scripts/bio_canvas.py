#!/usr/bin/env python3
"""Entrypoint 2: Single-Source-of-Truth Bio-Pathway Canvas + Micro-Layout + Surgical Edit Re-exports.

Runtime-loads ../references/palettes_and_motifs.json.
Provides 9 multi-topology biological primitives, 3-axis orthogonal edges (polarity x PTM x directness),
opt-in micro-layout helpers (grid_pos, distribute_row, auto_wrap_box, obstacle-avoiding add_edge),
CSS-scoped nested-<svg> embed_matplotlib_panel, and re-exports lxml _svg_edit helpers.
"""

from __future__ import annotations

import io
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape as _xml_escape

os.environ.setdefault("MPLBACKEND", "Agg")
sys.dont_write_bytecode = True

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from _svg_edit import (  # noqa: E402, F401
    SvgEditDoc,
    add_badge_near,
    edit_text,
    ensure_marker,
    load_svg,
    save_svg,
    set_attr,
    set_edge_polarity,
)

try:
    from lxml import etree as _ET
    _HAS_LXML = True
except ImportError:
    import xml.etree.ElementTree as _ET  # type: ignore
    _HAS_LXML = False

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
PALETTE_PATH = _HERE.parent / "references" / "palettes_and_motifs.json"


def load_palette() -> Dict[str, Any]:
    return json.loads(PALETTE_PATH.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Color & Typography Utilities
# ---------------------------------------------------------------------------
def _hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def _luminance(hex_color: str) -> float:
    """Compute WCAG 2.x linearized relative luminance in [0.0, 1.0]."""
    r, g, b = _hex_to_rgb(hex_color)
    def _lin(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def map_rdbu_r(val: float, vlim: float = 3.5, palette: Optional[Dict[str, Any]] = None) -> Tuple[str, str]:
    """Map numeric value to zero-centered RdBu_r fill hex + contrasting text hex."""
    pal = palette or load_palette()
    stops = pal["rdbu_r_diverging"]["stops"]
    norm = max(-1.0, min(1.0, float(val) / max(1e-6, abs(float(vlim)))))
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t0 <= norm <= t1:
            f = (norm - t0) / max(1e-9, (t1 - t0))
            r0, g0, b0 = _hex_to_rgb(c0)
            r1, g1, b1 = _hex_to_rgb(c1)
            fill = _rgb_to_hex(int(round(r0 + f * (r1 - r0))), int(round(g0 + f * (g1 - g0))), int(round(b0 + f * (b1 - b0))))
            txt = "#FFFFFF" if _luminance(fill) < 0.34 else "#0F172A"
            return fill, txt
    fill = stops[-1][1] if norm >= 0 else stops[0][1]
    return fill, ("#FFFFFF" if _luminance(fill) < 0.34 else "#0F172A")


def _estimate_text_px(text: str, font_size: float) -> float:
    w = 0.0
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef":
            w += font_size * 1.02
        elif ch in "MW@#%&":
            w += font_size * 0.78
        elif ch in "ilI1.,:;|!()[] ":
            w += font_size * 0.34
        elif "A" <= ch <= "Z":
            w += font_size * 0.66
        elif "a" <= ch <= "z":
            w += font_size * 0.56
        else:
            w += font_size * 0.60
    return w


# ---------------------------------------------------------------------------
# Opt-In Micro-Layout Helpers (prevents raw coordinate arithmetic spirals)
# ---------------------------------------------------------------------------
def grid_pos(
    zone: Tuple[float, float, float, float],
    col: int,
    row: int,
    cols: int,
    rows: int,
    pad_x: float = 36.0,
    pad_y: float = 38.0,
    top_header: float = 28.0,
) -> Tuple[float, float]:
    """Return exact center (cx, cy) of cell (col, row) inside zone (x, y, w, h)."""
    zx, zy, zw, zh = zone
    ix = zx + pad_x
    iy = zy + top_header + pad_y * 0.5
    iw = max(20.0, zw - 2.0 * pad_x)
    ih = max(20.0, zh - top_header - 1.5 * pad_y)
    cx = ix + iw * ((col + 0.5) / max(1, cols))
    cy = iy + ih * ((row + 0.5) / max(1, rows))
    return round(cx, 1), round(cy, 1)


def distribute_row(
    zone: Tuple[float, float, float, float],
    n: int,
    y_frac: float = 0.52,
    pad_x: float = 42.0,
) -> List[Tuple[float, float]]:
    """Return n evenly spaced horizontal center positions inside zone (x, y, w, h)."""
    zx, zy, zw, zh = zone
    y = round(zy + zh * y_frac, 1)
    iw = max(20.0, zw - 2.0 * pad_x)
    return [(round(zx + pad_x + iw * ((i + 0.5) / max(1, n)), 1), y) for i in range(n)]


def _wrap_plain_lines(text: str, fs: float, max_px: float) -> List[str]:
    out: List[str] = []
    for ln in [x.strip() for x in str(text).split("\n") if x.strip()]:
        if _estimate_text_px(ln, fs) <= max_px:
            out.append(ln)
            continue
        tokens = re.findall(r"[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+|\s+", ln)
        cur = ""
        for tok in tokens:
            if not cur and tok.isspace():
                continue
            cand = (cur + tok).strip()
            if cur and _estimate_text_px(cand, fs) > max_px:
                out.append(cur.strip())
                cur = tok.lstrip()
            else:
                cur += tok
        if cur.strip():
            out.append(cur.strip())
    return out or [str(text)]


def auto_wrap_box(
    label: str,
    min_w: float = 96.0,
    max_w: float = 260.0,
    font_size: float = 14.0,
    sublabel: Optional[str] = None,
    sub_font_size: Optional[float] = None,
    pad_x: float = 26.0,
    pad_y: float = 16.0,
) -> Tuple[float, float, List[str], List[str]]:
    """Estimate Latin/CJK text width, wrap label and sublabel cleanly, return (w, h, lines, sublines)."""
    usable = max(84.0, max_w - pad_x)
    wrapped = _wrap_plain_lines(label, font_size, usable)
    sub_fs = sub_font_size if sub_font_size is not None else max(11.5, round(font_size * 0.84, 1))
    sub_wrapped = _wrap_plain_lines(sublabel, sub_fs, usable) if sublabel else []
    max_line_w = max(_estimate_text_px(l, font_size) for l in wrapped)
    if sub_wrapped:
        max_line_w = max(max_line_w, max(_estimate_text_px(sl, sub_fs) for sl in sub_wrapped))
    w = max(min_w, min(max_w + 48.0, max_line_w + pad_x))
    h = pad_y + len(wrapped) * (font_size * 1.28) + len(sub_wrapped) * (sub_fs * 1.26) + (4.0 if sub_wrapped else 0.0)
    return round(w, 1), round(max(42.0, h), 1), wrapped, sub_wrapped


def _rect_intersects(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float], pad: float = 4.0) -> bool:
    return not (
        a[0] + a[2] + pad <= b[0]
        or b[0] + b[2] + pad <= a[0]
        or a[1] + a[3] + pad <= b[1]
        or b[1] + b[3] + pad <= a[1]
    )


def _pt_in_rect(pt: Tuple[float, float], r: Tuple[float, float, float, float], pad: float = 5.0) -> bool:
    return (r[0] - pad) <= pt[0] <= (r[0] + r[2] + pad) and (r[1] - pad) <= pt[1] <= (r[1] + r[3] + pad)


def _sample_quad_pts(
    p0: Tuple[float, float], pc: Tuple[float, float], p1: Tuple[float, float], n: int = 16
) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for i in range(n + 1):
        t = i / n
        omt = 1.0 - t
        pts.append((
            omt * omt * p0[0] + 2.0 * omt * t * pc[0] + t * t * p1[0],
            omt * omt * p0[1] + 2.0 * omt * t * pc[1] + t * t * p1[1],
        ))
    return pts


def _sample_poly_pts(verts: List[Tuple[float, float]], n: int = 16) -> List[Tuple[float, float]]:
    if len(verts) < 2:
        return list(verts)
    lens = [math.hypot(verts[i + 1][0] - verts[i][0], verts[i + 1][1] - verts[i][1]) for i in range(len(verts) - 1)]
    total = sum(lens)
    if total < 1e-6:
        return [verts[0], verts[-1]]
    out: List[Tuple[float, float]] = []
    for k in range(n + 1):
        target = total * k / n
        acc = 0.0
        for i, seg_l in enumerate(lens):
            if acc + seg_l >= target or i == len(lens) - 1:
                f = 0.0 if seg_l < 1e-6 else max(0.0, min(1.0, (target - acc) / seg_l))
                out.append((
                    verts[i][0] + f * (verts[i + 1][0] - verts[i][0]),
                    verts[i][1] + f * (verts[i + 1][1] - verts[i][1]),
                ))
                break
            acc += seg_l
    return out


def _box_border_pt(box: Tuple[float, float, float, float], target: Tuple[float, float]) -> Tuple[float, float]:
    bx, by, bw, bh = box
    cx, cy = bx + bw / 2.0, by + bh / 2.0
    dx, dy = target[0] - cx, target[1] - cy
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return cx, cy
    hx, hy = max(1.0, bw / 2.0), max(1.0, bh / 2.0)
    scale = min(hx / abs(dx) if abs(dx) > 1e-6 else 1e9, hy / abs(dy) if abs(dy) > 1e-6 else 1e9)
    return cx + dx * scale, cy + dy * scale


# ---------------------------------------------------------------------------
# CSS Scoper & ID Prefixer for Nested Matplotlib SVG Panels
# ---------------------------------------------------------------------------
def _scope_css_text(css: str, scope_sel: str) -> str:
    """Prefix every CSS selector rule (including `*`) with `#panel-<pid>` so styles never leak."""
    def _repl_rule(m: re.Match) -> str:
        sel_block = m.group(1).strip()
        body = m.group(2)
        if not sel_block or sel_block.startswith("@"):
            return m.group(0)
        scoped_sels = []
        for s in sel_block.split(","):
            s = s.strip()
            if not s:
                continue
            scoped_sels.append(f"{scope_sel} {s}")
        return ", ".join(scoped_sels) + " {" + body + "}"
    return re.sub(r"([^{}@]+)\{([^{}]*)\}", _repl_rule, css)


def _prefix_svg_ids(elem: Any, prefix: str) -> None:
    """Rewrite all @id and url(#ID)/href=#ID/xlink:href=#ID inside an embedded SVG subtree."""
    id_map: Dict[str, str] = {}
    for el in elem.iter():
        if isinstance(el.tag, str):
            eid = el.get("id")
            if eid:
                new_id = f"{prefix}{eid}"
                id_map[eid] = new_id
                el.set("id", new_id)
    if not id_map:
        return
    url_pat = re.compile(r"url\(#([^)\s\"']+)\)")
    for el in elem.iter():
        if not isinstance(el.tag, str):
            continue
        for attr_k, attr_v in list(el.attrib.items()):
            if not attr_v:
                continue
            new_v = url_pat.sub(lambda m: f"url(#{id_map.get(m.group(1), m.group(1))})", attr_v)
            if (attr_k in ("href", f"{{{XLINK_NS}}}href")) and new_v.startswith("#"):
                ref = new_v[1:]
                if ref in id_map:
                    new_v = "#" + id_map[ref]
            if new_v != attr_v:
                el.set(attr_k, new_v)


# ---------------------------------------------------------------------------
# Single-Source-of-Truth Bio-Pathway Canvas
# ---------------------------------------------------------------------------
class Canvas:
    """SSOT SVG canvas emitting layered SVG + content_manifest.json simultaneously."""

    LAYERS = (
        "layer-bg",
        "layer-compartments",
        "layer-membrane",
        "layer-organelles",
        "layer-edges",
        "layer-nodes",
        "layer-badges",
        "layer-panels",
        "layer-legend",
    )

    def __init__(
        self, width: float = 1280, height: float = 780, title: str = "", subtitle: str = "",
        case_id: str = "", source_refs: Optional[List[str]] = None, quant_vlim: Optional[float] = None,
    ) -> None:
        self.width, self.height = float(width), float(height)
        self.title, self.subtitle, self.case_id = title, subtitle, case_id
        self.source_refs, self.quant_vlim = list(source_refs or []), quant_vlim
        self.palette = load_palette()
        self.font_stack = self.palette["font_stack"]["latin_first_cjk_fallback"]
        self._layers: Dict[str, List[str]] = {k: [] for k in self.LAYERS}
        self._extra_defs: List[str] = []
        self.compartments: Dict[str, Dict[str, Any]] = {}
        self.entities: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, Any]] = []
        self.panels: List[Dict[str, Any]] = []
        self.legend_items: List[Dict[str, Any]] = []
        self._placed_badges: List[Tuple[float, float, float, float]] = []
        self._edge_samples: List[List[Tuple[float, float]]] = []
        self._used_polarities: set[str] = set()
        self._used_directness: set[str] = set()
        self._used_ptms: set[str] = set()
        self._used_rdbu = self._used_na = self._used_lof = self._used_dna = False
        self._used_node_kinds: set[str] = set()
        self._panel_a_right: Optional[float] = None
        self._corridor_lanes: Dict[str, int] = {"left": 0, "right": 0}
        self._is_multi_cell: bool = False

        self._layers["layer-bg"].append(f'<rect id="bg-canvas" x="0" y="0" width="{self.width:.1f}" height="{self.height:.1f}" fill="#FFFFFF"/>')
        self.header_bottom_y = 24.0
        if title:
            t_fs, max_hdr_w = self._px(9.2), max(320.0, self.width - 72.0)
            t_lines = _wrap_plain_lines(title, t_fs, max_hdr_w)
            if len(t_lines) > 2:
                t_fs = self._px(7.8)
                t_lines = _wrap_plain_lines(title, t_fs, max_hdr_w)
            cur_y = 18.0 + t_fs
            t_tspans = [f'<tspan x="36" y="{cur_y + i * t_fs * 1.24:.1f}">{_xml_escape(ln)}</tspan>' for i, ln in enumerate(t_lines)]
            self._layers["layer-bg"].append(f'<text id="fig-title" font-size="{t_fs:.1f}" font-weight="700" fill="#0F172A">{"".join(t_tspans)}</text>')
            last_y = cur_y + (len(t_lines) - 1) * t_fs * 1.24
            if subtitle:
                s_fs = self._px(6.2)
                s_lines = _wrap_plain_lines(subtitle, s_fs, max_hdr_w)
                cur_y = last_y + s_fs * 1.38 + 4.0
                s_tspans = [f'<tspan x="36" y="{cur_y + i * s_fs * 1.22:.1f}">{_xml_escape(ln)}</tspan>' for i, ln in enumerate(s_lines)]
                self._layers["layer-bg"].append(f'<text id="fig-subtitle" font-size="{s_fs:.1f}" fill="#475569">{"".join(s_tspans)}</text>')
                last_y = cur_y + (len(s_lines) - 1) * s_fs * 1.22
            self.header_bottom_y = round(last_y + 18.0, 1)

    def _px(self, pt: float) -> float:
        """Convert desired 180mm print-width font size (pt) to exact SVG px for this canvas width."""
        return round(max(pt * 2.15, pt * self.width / 510.24), 1)

    def _build_defs(self) -> str:
        pols = self.palette["edge_polarities"]
        na = self.palette["rdbu_r_diverging"]["na_style"]
        parts = [
            f'<style type="text/css"><![CDATA[',
            f'  text {{ font-family: {self.font_stack}; }}',
            f']]></style>',
            f'<pattern id="na_hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<rect width="8" height="8" fill="{na["bg"]}"/>'
            f'<line x1="0" y1="0" x2="0" y2="8" stroke="{na["stripe"]}" stroke-width="2.0"/>'
            f'</pattern>',
            # 3-axis orthogonal markers — ALL markerUnits="userSpaceOnUse"
            f'<marker id="mk-activation" markerWidth="11" markerHeight="10" refX="10" refY="5" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M0,1 L10,5 L0,9 Z" fill="{pols["activation"]["color"]}"/></marker>',
            f'<marker id="mk-inhibition" markerWidth="10" markerHeight="14" refX="5" refY="7" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M5,1 L5,13" stroke="{pols["inhibition"]["color"]}" stroke-width="2.8" stroke-linecap="round"/></marker>',
            f'<marker id="mk-catalysis" markerWidth="10" markerHeight="10" refX="5" refY="5" orient="auto" markerUnits="userSpaceOnUse">'
            f'<circle cx="5" cy="5" r="3.8" fill="#FFFFFF" stroke="{pols["catalysis"]["color"]}" stroke-width="2.0"/></marker>',
            f'<marker id="mk-rev-end" markerWidth="10" markerHeight="10" refX="9" refY="5" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M0,1 L9,5 L0,5 Z" fill="{pols["reversible"]["color"]}"/></marker>',
            f'<marker id="mk-rev-start" markerWidth="10" markerHeight="10" refX="1" refY="5" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M10,9 L1,5 L10,5 Z" fill="{pols["reversible"]["color"]}"/></marker>',
            f'<marker id="mk-binding" markerWidth="9" markerHeight="9" refX="4.5" refY="4.5" orient="auto" markerUnits="userSpaceOnUse">'
            f'<circle cx="4.5" cy="4.5" r="3.2" fill="{pols["binding"]["color"]}"/></marker>',
            f'<marker id="mk-recruitment" markerWidth="14" markerHeight="10" refX="13" refY="5" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M0,1 L6,5 L0,9 M6,1 L12,5 L6,9" fill="none" stroke="{pols["recruitment"]["color"]}" stroke-width="2.0" stroke-linejoin="round"/></marker>',
            f'<marker id="mk-translocation" markerWidth="11" markerHeight="10" refX="10" refY="5" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M0,1 L10,5 L0,9 L2.5,5 Z" fill="{pols["translocation"]["color"]}"/></marker>',
            f'<marker id="mk-cleavage" markerWidth="12" markerHeight="12" refX="6" refY="6" orient="auto" markerUnits="userSpaceOnUse">'
            f'<circle cx="6" cy="6" r="4.2" fill="#FFFFFF" stroke="{pols["cleavage_degradation"]["color"]}" stroke-width="1.8"/>'
            f'<line x1="2.5" y1="9.5" x2="9.5" y2="2.5" stroke="{pols["cleavage_degradation"]["color"]}" stroke-width="1.8"/></marker>',
            f'<marker id="mk-unspecified" markerWidth="11" markerHeight="11" refX="5.5" refY="5.5" orient="auto" markerUnits="userSpaceOnUse">'
            f'<polygon points="5.5,1 10,5.5 5.5,10 1,5.5" fill="#FFFFFF" stroke="{pols["unspecified"]["color"]}" stroke-width="1.7"/></marker>',
            '<linearGradient id="grad-rdbu-r" x1="0%" y1="0%" x2="100%" y2="0%">'
            '<stop offset="0%" stop-color="#2166AC"/><stop offset="25%" stop-color="#92C5DE"/>'
            '<stop offset="50%" stop-color="#F7F7F7"/><stop offset="75%" stop-color="#F4A582"/>'
            '<stop offset="100%" stop-color="#B2182B"/></linearGradient>',
        ]
        parts.extend(self._extra_defs)
        return "<defs id=\"defs-main\">\n  " + "\n  ".join(parts) + "\n</defs>"

    # ---- Primitive 1: Compartment ----
    def add_compartment(self, cid: str, label: str, x: float, y: float, w: float, h: float, kind: str = "cytosol", dashed: bool = False, fill: Optional[str] = None, stroke: Optional[str] = None) -> Tuple[float, float, float, float]:
        st = self.palette["compartments"].get(kind, self.palette["compartments"]["cytosol"])
        f_col, s_col, t_col = fill or st["fill"], stroke or st["stroke"], st["title_color"]
        dash_attr, lbl_fs = (' stroke-dasharray="6,4"' if dashed else ""), self._px(6.2)
        self._layers["layer-compartments"].append(
            f'<g id="comp-{cid}"><rect id="rect-comp-{cid}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="12" fill="{f_col}" stroke="{s_col}" stroke-width="1.5"{dash_attr}/>'
            f'<text id="lbl-comp-{cid}" x="{x + 14:.1f}" y="{y + lbl_fs + 7:.1f}" font-size="{lbl_fs:.1f}" font-weight="700" fill="{t_col}">{_xml_escape(label)}</text></g>'
        )
        self._placed_badges.append((x + 12.0, y + 4.0, _estimate_text_px(label, lbl_fs) + 8.0, lbl_fs * 1.35))
        self.compartments[cid] = {"id": cid, "label": label, "kind": kind, "bbox": [x, y, w, h]}
        return (x, y, w, h)

    # ---- Primitive 2: Phospholipid Bilayer Membrane (horizontal, vertical, or angled!) ----
    def add_membrane(self, mid: str, x1: float, y1: float, x2: float, y2: float, thickness: float = 20.0, label: Optional[str] = None) -> None:
        ms = self.palette["compartments"]["membrane"]
        dx, dy = x2 - x1, y2 - y1
        ln = max(1.0, math.hypot(dx, dy))
        nx, ny, ht = -dy / ln, dx / ln, thickness / 2.0
        if abs(dy) < 1e-3:
            rx, ry, rw, rh = min(x1, x2), y1 - ht, abs(dx), thickness
            geom = (
                f'<rect id="membrane-bilayer-{mid}" x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="{ms["fill"]}" stroke="{ms["stroke"]}" stroke-width="1.5"/>'
                f'<line x1="{rx:.1f}" y1="{y1:.1f}" x2="{rx + rw:.1f}" y2="{y1:.1f}" stroke="{ms["midline"]}" stroke-width="1.1" stroke-dasharray="5,4"/>'
            )
            lx, ly, anchor = rx + rw - 10, ry - 5, "end"
        elif abs(dx) < 1e-3:
            rx, ry, rw, rh = x1 - ht, min(y1, y2), thickness, abs(dy)
            geom = (
                f'<rect id="membrane-bilayer-{mid}" x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="{ms["fill"]}" stroke="{ms["stroke"]}" stroke-width="1.5"/>'
                f'<line x1="{x1:.1f}" y1="{ry:.1f}" x2="{x1:.1f}" y2="{ry + rh:.1f}" stroke="{ms["midline"]}" stroke-width="1.1" stroke-dasharray="5,4"/>'
            )
            lx, ly, anchor = x1, ry - 6, "middle"
        else:
            pts = " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in ((x1 + nx * ht, y1 + ny * ht), (x2 + nx * ht, y2 + ny * ht), (x2 - nx * ht, y2 - ny * ht), (x1 - nx * ht, y1 - ny * ht)))
            geom = (
                f'<polygon id="membrane-bilayer-{mid}" points="{pts}" fill="{ms["fill"]}" stroke="{ms["stroke"]}" stroke-width="1.5"/>'
                f'<line id="membrane-mid-{mid}" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{ms["midline"]}" stroke-width="1.1" stroke-dasharray="5,4"/>'
            )
            lx, ly, anchor = (x1 + x2) / 2.0, min(y1, y2) - 6, "middle"
        m_fs = self._px(6.1)
        lbl_xml = f'<text id="lbl-membrane-{mid}" x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="{m_fs:.1f}" font-weight="600" fill="#92400E">{_xml_escape(label)}</text>' if label else ""
        self._layers["layer-membrane"].append(f'<g id="membrane-{mid}">{geom}{lbl_xml}</g>')

    # ---- Primitive 3: Multi-Cell TME Container ----
    def add_cell(
        self,
        cid: str,
        label: str,
        x: float,
        y: float,
        w: float,
        h: float,
        kind: str = "t_cell",
        membrane_thickness: float = 12.0,
    ) -> Tuple[float, float, float, float]:
        st = self.palette["compartments"].get(kind, self.palette["compartments"]["t_cell"])
        ms = self.palette["compartments"]["membrane"]
        mt = membrane_thickness
        c_fs = self._px(6.4)
        self._layers["layer-compartments"].append(
            f'<g id="cell-{cid}">'
            f'<rect id="cell-membrane-{cid}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="22" '
            f'fill="{ms["fill"]}" stroke="{ms["stroke"]}" stroke-width="1.6"/>'
            f'<rect id="cell-cyto-{cid}" x="{x + mt:.1f}" y="{y + mt:.1f}" width="{w - 2 * mt:.1f}" height="{h - 2 * mt:.1f}" rx="15" '
            f'fill="{st["fill"]}" stroke="{st["stroke"]}" stroke-width="1.2"/>'
            f'<text id="lbl-cell-{cid}" x="{x + mt + 12:.1f}" y="{y + mt + c_fs + 6:.1f}" font-size="{c_fs:.1f}" font-weight="700" fill="{st["title_color"]}">{_xml_escape(label)}</text>'
            f'</g>'
        )
        self.compartments[cid] = {"id": cid, "label": label, "kind": kind, "bbox": [x, y, w, h]}
        return (x + mt, y + mt, w - 2 * mt, h - 2 * mt)

    # ---- Primitive 4: Organelles (mitochondrion w/ cristae, nucleus w/ NPC, ER, Golgi, vesicle) ----
    def add_organelle(
        self,
        oid: str,
        label: str,
        x: float,
        y: float,
        w: float,
        h: float,
        kind: str = "mitochondrion",
    ) -> Tuple[float, float, float, float]:
        st = self.palette["compartments"].get(kind, self.palette["compartments"]["mitochondrion"])
        parts: List[str] = []
        o_fs = self._px(6.0)
        if kind == "mitochondrion":
            rx = min(h / 2.4, 30.0)
            parts.append(f'<rect id="org-outer-{oid}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="{st["fill"]}" stroke="{st["stroke"]}" stroke-width="2.0"/>')
            ix, iy, iw, ih = x + 6.0, y + 6.0, max(12.0, w - 12.0), max(12.0, h - 12.0)
            irx = max(6.0, rx - 5.0)
            parts.append(f'<rect id="org-inner-{oid}" x="{ix:.1f}" y="{iy:.1f}" width="{iw:.1f}" height="{ih:.1f}" rx="{irx:.1f}" fill="none" stroke="#E2B4B4" stroke-width="1.5" opacity="0.70"/>')
            cristae_d: List[str] = []
            bx0, bx1 = ix + irx + 6.0, ix + iw - irx - 6.0
            bspan = bx1 - bx0
            if bspan > 24.0 and ih > 44.0:
                n_folds = max(2, min(5, int(bspan // 52.0)))
                fw, fd, by_in = min(22.0, bspan / (n_folds * 1.9)), min(14.0, max(7.0, ih * 0.11)), iy + ih
                for i in range(n_folds):
                    fc = bx0 + bspan * ((i + 0.5) / n_folds)
                    x_l, x_r, y_c = fc - fw / 2.0, fc + fw / 2.0, by_in - fd
                    cristae_d.append(
                        f"M {x_l:.1f} {by_in:.1f} C {x_l:.1f} {by_in - fd * 0.85:.1f} {fc - fw * 0.32:.1f} {y_c:.1f} {fc:.1f} {y_c:.1f} "
                        f"C {fc + fw * 0.32:.1f} {y_c:.1f} {x_r:.1f} {by_in - fd * 0.85:.1f} {x_r:.1f} {by_in:.1f}"
                    )
            if iw >= 140.0 and ih >= 88.0:
                sd, sh, cy_s = min(11.0, iw * 0.048), min(18.0, ih * 0.16), iy + max(o_fs + 24.0, ih * 0.58)
                if cy_s + sh / 2.0 < iy + ih - irx - 4.0:
                    y_t, y_b = cy_s - sh / 2.0, cy_s + sh / 2.0
                    for x_in, sgn_s in ((ix, 1.0), (ix + iw, -1.0)):
                        cristae_d.append(
                            f"M {x_in:.1f} {y_t:.1f} C {x_in + sgn_s * sd * 0.85:.1f} {y_t:.1f} {x_in + sgn_s * sd:.1f} {cy_s - sh * 0.32:.1f} {x_in + sgn_s * sd:.1f} {cy_s:.1f} "
                            f"C {x_in + sgn_s * sd:.1f} {cy_s + sh * 0.32:.1f} {x_in + sgn_s * sd * 0.85:.1f} {y_b:.1f} {x_in:.1f} {y_b:.1f}"
                        )
            if cristae_d:
                parts.append(f'<path id="org-cristae-{oid}" d="{" ".join(cristae_d)}" fill="none" stroke="#E2B4B4" stroke-width="1.6" stroke-linecap="round" opacity="0.55"/>')
            parts.append(f'<text id="lbl-org-{oid}" x="{x + 18:.1f}" y="{y + o_fs + 10:.1f}" font-size="{o_fs:.1f}" font-weight="700" fill="{st["title_color"]}">{_xml_escape(label)}</text>')
        elif kind == "nucleus":
            parts.append(f'<rect id="org-outer-{oid}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="20" fill="{st["fill"]}" stroke="{st["stroke"]}" stroke-width="2.0" stroke-dasharray="12,5"/>')
            parts.append(f'<rect x="{x + 5:.1f}" y="{y + 5:.1f}" width="{w - 10:.1f}" height="{h - 10:.1f}" rx="16" fill="none" stroke="{st["stroke"]}" stroke-width="1.0" opacity="0.65"/>')
            parts.append(f'<text id="lbl-org-{oid}" x="{x + 16:.1f}" y="{y + o_fs + 9:.1f}" font-size="{o_fs:.1f}" font-weight="700" fill="{st["title_color"]}">{_xml_escape(label)}</text>')
        else:
            parts.append(f'<rect id="org-outer-{oid}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="16" fill="{st["fill"]}" stroke="{st["stroke"]}" stroke-width="1.6"/>')
            parts.append(f'<text id="lbl-org-{oid}" x="{x + 14:.1f}" y="{y + o_fs + 8:.1f}" font-size="{o_fs:.1f}" font-weight="700" fill="{st["title_color"]}">{_xml_escape(label)}</text>')
        self._layers["layer-organelles"].append(f'<g id="org-{oid}">{"".join(parts)}</g>')
        self._placed_badges.append((x + 12.0, y + 5.0, _estimate_text_px(label, o_fs) + 8.0, o_fs * 1.35))
        self.compartments[oid] = {"id": oid, "label": label, "kind": kind, "bbox": [x, y, w, h], "is_organelle": True}
        top_pad = o_fs + 16.0
        return (x + 10, y + top_pad, max(20.0, w - 20), max(20.0, h - top_pad - 8.0))

    # ---- Primitive 5: Transmembrane Receptor (4 archetypes; straddles horizontal OR vertical membranes!) ----
    def add_receptor(
        self,
        rid: str,
        label: str,
        cx: float,
        cy: float,
        kind: str = "rtk",
        orientation: str = "vertical",
        w: Optional[float] = None,
        h: Optional[float] = None,
        fill: Optional[str] = None,
        log2fc: Optional[float] = None,
        is_na: bool = False,
        vlim: Optional[float] = None,
        sublabel: Optional[str] = None,
        lof: bool = False,
        aliases: Optional[List[str]] = None,
        source_ref: str = "",
        **_extra: Any,
    ) -> str:
        st = self.palette["okabe_ito_nodes"]["receptor"]
        f_col = fill or st["fill"]
        s_col = st["stroke"]
        t_col = st["text"]
        dash_attr = ""
        if is_na:
            f_col = "url(#na_hatch)"
            s_col = self.palette["rdbu_r_diverging"]["na_style"]["stroke"]
            t_col = "#0F172A"
            dash_attr = f' stroke-dasharray="{self.palette["rdbu_r_diverging"]["na_style"]["dasharray"]}"'
            self._used_na = True
        elif log2fc is not None:
            lim = vlim or self.quant_vlim or 3.5
            self.quant_vlim = lim
            f_col, t_col = map_rdbu_r(log2fc, lim, self.palette)
            s_col = "#1E293B"
            self._used_rdbu = True

        r_fs = self._px(6.2)
        sub_fs = self._px(6.0)
        bw, bh, lines, sublines = auto_wrap_box(
            label,
            min_w=max(96.0, r_fs * 6.5) if orientation == "vertical" else max(88.0, r_fs * 5.8),
            max_w=max(205.0, r_fs * 13.5),
            font_size=r_fs,
            sublabel=sublabel,
            sub_font_size=sub_fs,
        )
        bw = w if (w is not None and w >= bw * 0.92) else max(bw, w or 0.0)
        bh = h if (h is not None and h >= bh * 0.92) else max(bh, h or (46.0 if orientation == "vertical" else 40.0))
        if orientation == "horizontal":
            bw = max(bw, 60.0)
        x, y = cx - bw / 2.0, cy - bh / 2.0

        extra = ""
        if kind == "rtk":
            extra = f'<line x1="{cx:.1f}" y1="{y + 3:.1f}" x2="{cx:.1f}" y2="{y + bh - 3:.1f}" stroke="{s_col}" stroke-width="1.0" opacity="0.35"/>'
        elif kind == "channel":
            extra = f'<rect x="{cx - 4:.1f}" y="{y:.1f}" width="8" height="{bh:.1f}" fill="#FFFFFF" opacity="0.45"/>'
        if is_na:
            extra += self._na_text_bg(cx, cy, bw, bh, lines, r_fs, sublines, sub_fs)
        lof_xml = ""
        if lof:
            self._used_lof = True
            lof_xml = self._lof_badge(rid, x + bw - 3.0, y + 3.0)

        txt_xml = self._render_centered_lines(
            f"lbl-{rid}", lines, cx, cy, r_fs, t_col, bold=True, sublines=sublines, sub_font_size=sub_fs, halo=bool(is_na),
        )
        self._layers["layer-nodes"].append(
            f'<g id="node-{rid}">'
            f'<rect id="box-{rid}" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="10" '
            f'fill="{f_col}" stroke="{s_col}" stroke-width="2.0"{dash_attr}/>'
            f'{extra}{txt_xml}{lof_xml}</g>'
        )
        self.entities[rid] = {
            "id": rid, "label": label, "kind": f"receptor:{kind}",
            "aliases": list(aliases or []), "log2fc": log2fc, "is_na": is_na, "lof": lof,
            "bbox": [round(x, 1), round(y, 1), round(bw, 1), round(bh, 1)],
            "center": [round(cx, 1), round(cy, 1)],
            "source_ref": source_ref,
        }
        return rid

    # ---- Primitive 6: Biological Entity Node (protein, gene, complex, family, metabolite, drug, log2FC RdBu_r, NA, LOF) ----
    @staticmethod
    def _lof_badge(eid: str, lx: float, ly: float) -> str:
        return (
            f'<g id="lof-{eid}"><circle cx="{lx:.1f}" cy="{ly:.1f}" r="9.5" fill="#FEE2E2" stroke="#B91C1C" stroke-width="1.6"/>'
            f'<path d="M {lx - 4:.1f} {ly - 4:.1f} L {lx + 4:.1f} {ly + 4:.1f} M {lx + 4:.1f} {ly - 4:.1f} L {lx - 4:.1f} {ly + 4:.1f}" '
            f'stroke="#B91C1C" stroke-width="2.0" stroke-linecap="round"/></g>'
        )

    @staticmethod
    def _na_text_bg(
        cx: float, cy: float, bw: float, bh: float,
        lines: List[str], font_size: float, sublines: List[str], sub_font_size: float,
    ) -> str:
        tw = max(
            [_estimate_text_px(l, font_size) for l in lines]
            + [_estimate_text_px(sl, sub_font_size) for sl in sublines]
            or [font_size * 2.0]
        )
        th = len(lines) * (font_size * 1.24) + len(sublines) * (sub_font_size * 1.24)
        rw = max(16.0, min(bw - 12.0, tw + 10.0))
        rh = max(12.0, min(bh - 8.0, th + 4.0))
        return f'<rect x="{cx - rw / 2.0:.1f}" y="{cy - rh / 2.0:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="4" fill="#FFFFFF" fill-opacity="0.82"/>'

    def _render_centered_lines(
        self,
        tid: str,
        lines: List[str],
        cx: float,
        cy: float,
        font_size: float,
        color: str,
        italic: bool = False,
        bold: bool = False,
        sublines: Optional[List[str]] = None,
        sub_font_size: Optional[float] = None,
        halo: bool = False,
    ) -> str:
        sublines = sublines or []
        line_h = font_size * 1.24
        sub_fs = sub_font_size if sub_font_size is not None else max(self._px(6.1), round(font_size * 0.86, 1))
        sub_h = sub_fs * 1.24
        total_h = len(lines) * line_h + len(sublines) * sub_h
        cur_y = cy - total_h / 2.0 + line_h * 0.72
        st_attr = ' font-style="italic"' if italic else ""
        wt_attr = ' font-weight="700"' if bold else ' font-weight="600"'
        halo_attr = ' paint-order="stroke" stroke="#FFFFFF" stroke-width="4.5" stroke-linejoin="round"' if halo else ""
        tspans = []
        for ln in lines:
            tspans.append(f'<tspan x="{cx:.1f}" y="{cur_y:.1f}">{_xml_escape(ln)}</tspan>')
            cur_y += line_h
        for sl in sublines:
            tspans.append(
                f'<tspan x="{cx:.1f}" y="{cur_y:.1f}" font-size="{sub_fs:.1f}" font-style="normal" font-weight="400" opacity="0.88">{_xml_escape(sl)}</tspan>'
            )
            cur_y += sub_h
        return f'<text id="{tid}" text-anchor="middle" font-size="{font_size:.1f}"{st_attr}{wt_attr}{halo_attr} fill="{color}">{"".join(tspans)}</text>'

    def add_node(
        self,
        nid: str,
        label: str,
        cx: float,
        cy: float,
        kind: str = "protein",
        fill: Optional[str] = None,
        stroke: Optional[str] = None,
        log2fc: Optional[float] = None,
        is_na: bool = False,
        vlim: Optional[float] = None,
        species: Optional[str] = None,
        sublabel: Optional[str] = None,
        lof: bool = False,
        aliases: Optional[List[str]] = None,
        w: Optional[float] = None,
        h: Optional[float] = None,
        font_size: Optional[float] = None,
        source_ref: str = "",
    ) -> str:
        st = self.palette["okabe_ito_nodes"].get(kind, self.palette["okabe_ito_nodes"]["protein"])
        f_col = fill or st["fill"]
        s_col = stroke or st["stroke"]
        t_col = st["text"]
        dash_attr = ""

        # Visual encoding mutex: log2FC RdBu_r / NA overrides categorical fill!
        if is_na:
            f_col = "url(#na_hatch)"
            s_col = self.palette["rdbu_r_diverging"]["na_style"]["stroke"]
            t_col = "#0F172A"
            dash_attr = f' stroke-dasharray="{self.palette["rdbu_r_diverging"]["na_style"]["dasharray"]}"'
            self._used_na = True
        elif log2fc is not None:
            lim = vlim or self.quant_vlim or 3.5
            self.quant_vlim = lim
            f_col, t_col = map_rdbu_r(log2fc, lim, self.palette)
            s_col = "#1E293B"
            self._used_rdbu = True
        else:
            self._used_node_kinds.add(kind)

        n_fs = max(self._px(6.2), float(font_size)) if font_size is not None else self._px(6.8)
        sub_fs = max(self._px(6.1), round(n_fs * 0.86, 1))
        # Convert accidental markdown *Gene* into true SVG italic gene label (no literal asterisks!)
        is_gene = (kind == "gene")
        if isinstance(label, str) and len(label) > 2 and label.startswith("*") and label.endswith("*") and label.count("*") == 2:
            label = label[1:-1].strip()
            is_gene = True
        bw, bh, lines, sublines = auto_wrap_box(
            label,
            min_w=max(92.0, n_fs * 6.0),
            max_w=max(230.0, n_fs * 14.8),
            font_size=n_fs,
            sublabel=sublabel,
            sub_font_size=sub_fs,
        )
        bw = max(bw, w) if w is not None else bw
        bh = max(bh, h) if h is not None else bh
        x, y = cx - bw / 2.0, cy - bh / 2.0
        rx = bh / 2.0 if kind in ("metabolite", "cytokine") else (12.0 if kind == "complex" else 8.0)

        shapes: List[str] = []
        if kind == "family":
            shapes.append(f'<rect x="{x + 6:.1f}" y="{y - 5:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="8" fill="{f_col}" stroke="{s_col}" stroke-width="1.2" opacity="0.65"/>')
        shapes.append(
            f'<rect id="box-{nid}" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="{rx:.1f}" '
            f'fill="{f_col}" stroke="{s_col}" stroke-width="1.7"{dash_attr}/>'
        )
        if kind == "complex":
            shapes.append(
                f'<rect x="{x + 3:.1f}" y="{y + 3:.1f}" width="{bw - 6:.1f}" height="{bh - 6:.1f}" rx="{max(4.0, rx - 3):.1f}" '
                f'fill="none" stroke="{s_col}" stroke-width="0.9" stroke-dasharray="3,2" opacity="0.7"/>'
            )
        if is_na:
            shapes.append(self._na_text_bg(cx, cy, bw, bh, lines, n_fs, sublines, sub_fs))

        txt_xml = self._render_centered_lines(
            f"lbl-{nid}", lines, cx, cy, n_fs, t_col,
            italic=is_gene, bold=(not is_gene), sublines=sublines, sub_font_size=sub_fs, halo=bool(is_na),
        )
        lof_xml = ""
        if lof:
            self._used_lof = True
            lof_xml = self._lof_badge(nid, x + bw - 3.0, y + 3.0)

        self._layers["layer-nodes"].append(f'<g id="node-{nid}">{"".join(shapes)}{txt_xml}{lof_xml}</g>')
        self.entities[nid] = {
            "id": nid, "label": label, "kind": kind, "species": species,
            "aliases": list(aliases or []), "log2fc": log2fc, "is_na": is_na, "lof": lof,
            "bbox": [round(x, 1), round(y, 1), round(bw, 1), round(bh, 1)],
            "center": [round(cx, 1), round(cy, 1)],
            "source_ref": source_ref,
        }
        return nid

    # ---- Primitive 7: Nuclear DNA / Promoter + Bent TSS Arrow + Italic Gene ----
    def add_dna_tss(
        self,
        gid: str,
        gene_label: str,
        cx: float,
        cy: float,
        w: float = 190.0,
        species: str = "human",
        promoter: Optional[str] = None,
        log2fc: Optional[float] = None,
        vlim: Optional[float] = None,
        source_ref: str = "",
    ) -> str:
        self._used_dna = True
        p_fs = self._px(6.1)
        g_fs = self._px(6.8)
        pw = max(42.0, _estimate_text_px(promoter, p_fs) + 14.0) if promoter else 0.0
        gw_t = _estimate_text_px(gene_label, g_fs)
        pill_w = max(46.0, gw_t + 16.0) if log2fc is not None else 0.0
        gw = (pill_w + 6.0) if log2fc is not None else (gw_t + 16.0)
        min_needed_w = (pw + 18.0 if promoter else 18.0) + 38.0 + gw + 12.0
        w = max(w, min_needed_w)
        x0, x1 = cx - w / 2.0, cx + w / 2.0
        ph = max(22.0, p_fs * 1.65) if promoter else 0.0
        arrow_h = max(24.0, g_fs * 1.55)
        pill_h = max(22.0, g_fs * 1.55) if log2fc is not None else max(14.0, g_fs * 1.1)
        up_ext = arrow_h + pill_h / 2.0 + 3.0
        dn_ext = (ph / 2.0 + 3.0) if promoter else 7.0
        dna_y = cy + (up_ext - dn_ext) / 2.0
        tss_x = x0 + 18.0
        parts = [
            f'<line x1="{x0:.1f}" y1="{dna_y - 2:.1f}" x2="{x1:.1f}" y2="{dna_y - 2:.1f}" stroke="#475569" stroke-width="2.0"/>',
            f'<line x1="{x0:.1f}" y1="{dna_y + 2:.1f}" x2="{x1:.1f}" y2="{dna_y + 2:.1f}" stroke="#64748B" stroke-width="1.5"/>',
        ]
        prom_anchor: Optional[List[float]] = None
        if promoter:
            px = x0 + 6.0
            parts.append(f'<rect id="prom-{gid}" x="{px:.1f}" y="{dna_y - ph / 2.0:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="4" fill="#FEF3C7" stroke="#B45309" stroke-width="1.4"/>')
            parts.append(f'<text x="{px + pw / 2.0:.1f}" y="{dna_y + p_fs * 0.34:.1f}" text-anchor="middle" font-size="{p_fs:.1f}" font-weight="700" fill="#78350F">{_xml_escape(promoter)}</text>')
            tss_x = px + pw + 14.0
            prom_anchor = [round(px + pw / 2.0, 1), round(dna_y - ph / 2.0, 1)]
        gene_cy = dna_y - arrow_h
        parts.append(
            f'<path d="M {tss_x:.1f} {dna_y - 2:.1f} L {tss_x:.1f} {gene_cy:.1f} L {tss_x + 26:.1f} {gene_cy:.1f}" '
            f'fill="none" stroke="#1E293B" stroke-width="2.0" marker-end="url(#mk-activation)"/>'
        )
        if log2fc is not None:
            lim = vlim or self.quant_vlim or 3.5
            self.quant_vlim = lim
            f_col, t_col = map_rdbu_r(log2fc, lim, self.palette)
            self._used_rdbu = True
            pill_x, pill_y = tss_x + 31.0, gene_cy - pill_h / 2.0
            if pill_x + pill_w + 6.0 > x1:
                x1 = pill_x + pill_w + 6.0
                w = x1 - x0
                parts[0] = f'<line x1="{x0:.1f}" y1="{dna_y - 2:.1f}" x2="{x1:.1f}" y2="{dna_y - 2:.1f}" stroke="#475569" stroke-width="2.0"/>'
                parts[1] = f'<line x1="{x0:.1f}" y1="{dna_y + 2:.1f}" x2="{x1:.1f}" y2="{dna_y + 2:.1f}" stroke="#64748B" stroke-width="1.5"/>'
            parts.append(
                f'<rect id="box-{gid}" x="{pill_x:.1f}" y="{pill_y:.1f}" width="{pill_w:.1f}" height="{pill_h:.1f}" '
                f'rx="{min(8.0, pill_h / 2.0):.1f}" fill="{f_col}" stroke="#1E293B" stroke-width="1.5"/>'
            )
            parts.append(
                f'<text id="lbl-{gid}" x="{pill_x + pill_w / 2.0:.1f}" y="{gene_cy + g_fs * 0.36:.1f}" text-anchor="middle" '
                f'font-size="{g_fs:.1f}" font-style="italic" font-weight="700" fill="{t_col}">{_xml_escape(gene_label)}</text>'
            )
        else:
            parts.append(
                f'<text id="lbl-{gid}" x="{tss_x + 34:.1f}" y="{gene_cy + g_fs * 0.36:.1f}" font-size="{g_fs:.1f}" font-style="italic" font-weight="700" fill="#0F172A">{_xml_escape(gene_label)}</text>'
            )
        self._layers["layer-nodes"].append(f'<g id="dna-{gid}">{"".join(parts)}</g>')
        top_y, bot_y = dna_y - up_ext, dna_y + dn_ext
        ent_rec: Dict[str, Any] = {
            "id": gid, "label": gene_label, "kind": "dna_tss", "species": species, "log2fc": log2fc,
            "bbox": [round(x0, 1), round(top_y, 1), round(w, 1), round(bot_y - top_y, 1)],
            "center": [round(cx, 1), round(cy, 1)],
            "source_ref": source_ref,
        }
        if prom_anchor is not None:
            ent_rec["promoter_anchor"] = prom_anchor
        self.entities[gid] = ent_rec
        return gid

    # ---- Primitive 8: Metabolic Cofactor Tangent Arc (e.g., NADPH -> NADP+) ----
    def add_cofactor_arc(self, cid: str, cx: float, cy: float, from_label: str, to_label: str, side: str = "right", radius: float = 28.0) -> str:
        cf_fs = self._px(6.1)
        rad, from_off, to_off = max(radius, cf_fs * 1.55), 9.0, 16.0
        max_lw = max(_estimate_text_px(from_label, cf_fs), _estimate_text_px(to_label, cf_fs)) + 8.0
        right_lim = (self._panel_a_right - 14.0) if (self._panel_a_right and cx < self._panel_a_right) else (self.width - 14.0)

        def _cf_score(cand_cx: float, cand_side: str) -> int:
            rx0, rx1 = (cand_cx + 2.0, cand_cx + 18.0 + to_off + max_lw) if cand_side == "right" else (cand_cx - 18.0 - to_off - max_lw, cand_cx - 2.0)
            ry0, ry1 = cy - rad - cf_fs * 0.7, cy + rad + cf_fs * 0.7
            rect = (rx0, ry0, rx1 - rx0, ry1 - ry0)
            sc = 100 if (rx0 < 14.0 or rx1 > right_lim or ry0 < 10.0 or ry1 > self.height - 10.0) else 0
            for comp in self.compartments.values():
                ob = tuple(comp["bbox"])
                if comp.get("is_organelle"):
                    if _pt_in_rect((cand_cx, cy), ob, pad=0.0):
                        if rx0 < ob[0] + 6.0 or rx1 > ob[0] + ob[2] - 6.0:
                            sc += 60
                    elif _rect_intersects(rect, ob, pad=4.0):
                        sc += 60
                elif _pt_in_rect((cand_cx, cy), ob, pad=0.0) and (rx0 < ob[0] + 4.0 or rx1 > ob[0] + ob[2] - 4.0):
                    sc += 40
            sc += 80 * sum(1 for ent in self.entities.values() if _rect_intersects(rect, tuple(ent["bbox"]), pad=4.0))
            sc += 20 * sum(1 for pb in self._placed_badges if _rect_intersects(rect, pb, pad=3.0))
            return sc

        cur_score = _cf_score(cx, side)
        if cur_score > 0:
            cands: List[Tuple[float, str]] = []
            for ent in self.entities.values():
                ex, ey, ew, eh = ent["bbox"]
                if (ey - 12.0) <= cy <= (ey + eh + 12.0):
                    if side == "right" and -8.0 <= (cx - (ex + ew)) <= 34.0:
                        cands.append((ex - 18.0, "left"))
                    elif side == "left" and -8.0 <= (ex - cx) <= 34.0:
                        cands.append((ex + ew + 18.0, "right"))
            cands.append((cx, "left" if side == "right" else "right"))
            best_cx, best_side, best_sc = cx, side, cur_score
            for cand_cx, cand_side in cands:
                sc_c = _cf_score(cand_cx, cand_side)
                if sc_c < best_sc:
                    best_cx, best_side, best_sc = cand_cx, cand_side, sc_c
            cx, side = best_cx, best_side

        sgn = 1.0 if side == "right" else -1.0
        x_end, y1, y2, ctrl_x, anch = cx + sgn * 18.0, cy - rad, cy + rad, cx - sgn * 8.0, ("start" if sgn > 0 else "end")
        self._layers["layer-edges"].append(
            f'<g id="cofactor-{cid}"><path id="arc-{cid}" d="M {x_end:.1f} {y1:.1f} Q {ctrl_x:.1f} {cy:.1f} {x_end:.1f} {y2:.1f}" '
            f'fill="none" stroke="#047857" stroke-width="1.8" marker-end="url(#mk-catalysis)"/>'
            f'<text x="{x_end + sgn * from_off:.1f}" y="{y1 + cf_fs * 0.34:.1f}" text-anchor="{anch}" font-size="{cf_fs:.1f}" font-weight="600" fill="#065F46">{_xml_escape(from_label)}</text>'
            f'<text x="{x_end + sgn * to_off:.1f}" y="{y2 + cf_fs * 0.34:.1f}" text-anchor="{anch}" font-size="{cf_fs:.1f}" font-weight="600" fill="#065F46">{_xml_escape(to_label)}</text></g>'
        )
        for lbl_t, ly_t, off_t in ((from_label, y1, from_off), (to_label, y2, to_off)):
            tw_c = _estimate_text_px(lbl_t, cf_fs) + 8.0
            tx_c = (x_end + off_t - 2.0) if sgn > 0 else (x_end - off_t + 2.0 - tw_c)
            self._placed_badges.append((tx_c, ly_t - cf_fs * 0.7, tw_c, cf_fs * 1.4))
        return cid

    # ---- Primitive 9: 3-Axis Orthogonal Biological Edge + Obstacle-Avoidance + Off-Line Badges ----
    def add_edge(
        self,
        src_id: str,
        dst_id: str,
        polarity: str = "activation",
        ptm: Optional[str] = None,
        directness: str = "direct",
        label: Optional[str] = None,
        curve: float = 0.0,
        waypoints: Optional[List[Tuple[float, float]]] = None,
        edge_id: Optional[str] = None,
        source_ref: str = "",
    ) -> str:
        if src_id not in self.entities or dst_id not in self.entities:
            raise KeyError(f"Unknown edge endpoint(s): {src_id!r} -> {dst_id!r}")
        pol_cfg = self.palette["edge_polarities"].get(polarity, self.palette["edge_polarities"]["activation"])
        dir_cfg = self.palette["edge_directness"].get(directness, self.palette["edge_directness"]["direct"])

        # Translocation MUST NEVER be dashed!
        dasharray = None if polarity == "translocation" else dir_cfg["dasharray"]
        self._used_polarities.add(polarity)
        self._used_directness.add(directness)

        sb = tuple(self.entities[src_id]["bbox"])
        db = tuple(self.entities[dst_id]["bbox"])
        sc = tuple(self.entities[src_id]["center"])
        dc = tuple(self.entities[dst_id]["center"])

        dst_ent = self.entities[dst_id]
        prom_anc = dst_ent.get("promoter_anchor") if dst_ent.get("kind") == "dna_tss" else None

        def _endpoints(wpts: Optional[List[Tuple[float, float]]]) -> Tuple[Tuple[float, float], Tuple[float, float]]:
            lo = wpts[-1] if wpts else sc
            if prom_anc and lo[1] < float(prom_anc[1]):
                pe_target = (float(prom_anc[0]), float(prom_anc[1]) - 3.0)
                ft = wpts[0] if wpts else pe_target
                ps = _box_border_pt(sb, ft)
                return ps, pe_target
            ft = wpts[0] if wpts else dc
            ps = _box_border_pt(sb, ft)
            pe_raw = _box_border_pt(db, lo)
            vx, vy = pe_raw[0] - lo[0], pe_raw[1] - lo[1]
            vlen = max(1e-6, math.hypot(vx, vy))
            pull = min(pol_cfg.get("pullback", 8.0), vlen * 0.35)
            return ps, (pe_raw[0] - vx / vlen * pull, pe_raw[1] - vy / vlen * pull)

        p_start, p_end = _endpoints(waypoints)

        def _ent_box(e: Dict[str, Any], pad: float = 0.0) -> Tuple[float, float, float, float]:
            bx, by, bw, bh = e["bbox"]
            lp = 8.0 if e.get("lof") else 0.0
            return (bx - pad, by - pad - lp, bw + 2.0 * pad + lp, bh + 2.0 * pad + lp)

        ent_obstacles: List[Tuple[float, float, float, float]] = [
            _ent_box(e) for eid, e in self.entities.items() if eid not in (src_id, dst_id)
        ]
        org_obstacles: List[Tuple[float, float, float, float]] = []
        for comp in self.compartments.values():
            if comp.get("is_organelle"):
                ob = tuple(comp["bbox"])
                if not (_pt_in_rect(sc, ob, pad=2.0) or _pt_in_rect(dc, ob, pad=2.0)):
                    org_obstacles.append(ob)
        badge_obstacles: List[Tuple[float, float, float, float]] = list(self._placed_badges)
        right_bound = (
            self._panel_a_right
            if (self._panel_a_right and max(sc[0], dc[0]) < self._panel_a_right)
            else self.width
        )
        max_edge_x = right_bound - 10.0

        def _count_hits(pts_list: List[Tuple[float, float]]) -> Tuple[int, int, int, List[Tuple[float, float, float, float]]]:
            ps0, pe0 = pts_list[0], pts_list[-1]
            interior = [
                pt for pt in pts_list[1:-1]
                if math.hypot(pt[0] - ps0[0], pt[1] - ps0[1]) > 12.0 and math.hypot(pt[0] - pe0[0], pt[1] - pe0[1]) > 12.0
            ]
            hit_obs: List[Tuple[float, float, float, float]] = []
            ent_h, oob_h, pen = 0, 0, 0
            for pt in interior:
                if pt[0] < 10.0 or pt[0] > max_edge_x or pt[1] < 10.0 or pt[1] > self.height - 10.0:
                    oob_h += 1
                    pen += 50
            for ob in ent_obstacles:
                if any(_pt_in_rect(pt, ob, pad=6.0) for pt in interior):
                    hit_obs.append(ob)
                    ent_h += 1
                    pen += 1000
            for ob in org_obstacles:
                if any(_pt_in_rect(pt, ob, pad=5.0) for pt in interior):
                    hit_obs.append(ob)
                    pen += 10
            for ob in badge_obstacles:
                if any(_pt_in_rect(pt, ob, pad=7.0) for pt in interior):
                    hit_obs.append(ob)
                    pen += 16
            return ent_h, oob_h, pen, hit_obs

        auto_curve = curve
        chosen_waypoints = list(waypoints) if waypoints else None
        if not chosen_waypoints and abs(curve) < 1e-3:
            straight_samples = _sample_poly_pts([p_start, p_end], n=48)
            s_ent, s_oob, s_pen, hit_obs = _count_hits(straight_samples)
            if s_pen > 0:
                dx, dy = p_end[0] - p_start[0], p_end[1] - p_start[1]
                ln = max(1.0, math.hypot(dx, dy))
                nx, ny = -dy / ln, dx / ln
                mx, my = (p_start[0] + p_end[0]) / 2.0, (p_start[1] + p_end[1]) / 2.0
                best_c = 0.0
                best_key = (s_ent, int(s_oob > 0), s_pen)
                if abs(dy) < 45.0:
                    up_s = -1.0 if ny >= 0.0 else 1.0
                    cands = [s * m for m in (55.0, 95.0, 135.0, 185.0) for s in (up_s, -up_s)]
                elif abs(dy) >= 200.0:
                    cands = [45.0, -45.0, 85.0, -85.0, 130.0, -130.0, 180.0, -180.0]
                else:
                    cands = [58.0, -58.0, 98.0, -98.0, 145.0, -145.0, 195.0, -195.0, 250.0, -250.0]
                for cand in cands:
                    cp = (mx + nx * cand, my + ny * cand)
                    eh, oh, hp, _ = _count_hits(_sample_quad_pts(p_start, cp, p_end, n=48))
                    ck = (eh, int(oh > 0), hp)
                    if ck < best_key:
                        best_key, best_c = ck, cand
                        if ck == (0, 0, 0):
                            break
                auto_curve = best_c
                # Long cross-band vertical edge still hitting an entity -> outer-corridor 3-segment polyline!
                if (not self._is_multi_cell) and abs(dy) >= 340.0 and (best_key[0] >= 1 or best_key[1] > 0):
                    mean_x = (sc[0] + dc[0]) * 0.5
                    sides = ("left", "right") if mean_x <= right_bound * 0.5 else ("right", "left")
                    sy_d = -1.0 if dc[1] < sc[1] else 1.0
                    ys1 = (sb[1] - 14.0) if sy_d < 0 else (sb[1] + sb[3] + 14.0)
                    ys2 = (sb[1] + sb[3] + 14.0) if sy_d < 0 else (sb[1] - 14.0)
                    yd1 = (db[1] + db[3] + 14.0) if sy_d < 0 else (db[1] - 14.0)
                    yd2 = (db[1] - 14.0) if sy_d < 0 else (db[1] + db[3] + 14.0)
                    chosen_side: Optional[str] = None
                    best_corr_len = 99
                    for side in sides:
                        l_idx = self._corridor_lanes[side]
                        lx = (16.0 + 8.0 * l_idx) if side == "left" else (right_bound - 16.0 - 8.0 * l_idx)
                        c_dets = [
                            [(lx, sc[1]), (lx, dc[1])],
                            [(sc[0], ys1), (lx, ys1), (lx, dc[1])],
                            [(lx, sc[1]), (lx, yd1), (dc[0], yd1)],
                            [(sc[0], ys1), (lx, ys1), (lx, yd1), (dc[0], yd1)],
                            [(sc[0], ys2), (lx, ys2), (lx, yd2), (dc[0], yd2)],
                        ]
                        for det in c_dets:
                            dps, dpe = _endpoints(det)
                            eh, oh, hp, _ = _count_hits(_sample_poly_pts([dps] + det + [dpe], n=48))
                            dk = (eh, int(oh > 0), hp)
                            if dk < best_key or (dk == best_key and chosen_side is not None and len(det) < best_corr_len):
                                best_key = dk
                                chosen_waypoints = det
                                p_start, p_end = dps, dpe
                                auto_curve = 0.0
                                chosen_side = side
                                best_corr_len = len(det)
                                if eh == 0 and oh == 0 and len(det) == 2:
                                    break
                        if chosen_side is not None and best_key[0] == 0 and best_key[1] == 0:
                            break
                    if chosen_side is not None:
                        self._corridor_lanes[chosen_side] += 1
                # Fallback clean L-bends & 2-waypoint obstacle detours if still intersecting
                if best_key[0] >= 1 and hit_obs:
                    min_ox = min(o[0] for o in hit_obs) - 26.0
                    max_ox = max(o[0] + o[2] for o in hit_obs) + 26.0
                    min_oy = min(o[1] for o in hit_obs) - 26.0
                    max_oy = max(o[1] + o[3] for o in hit_obs) + 26.0
                    mid_x, mid_y = (sc[0] + dc[0]) / 2.0, (sc[1] + dc[1]) / 2.0
                    detours = [
                        [(sc[0], dc[1])], [(dc[0], sc[1])],
                        [(mid_x, sc[1]), (mid_x, dc[1])], [(sc[0], mid_y), (dc[0], mid_y)],
                        [(sc[0], min_oy), (dc[0], min_oy)], [(sc[0], max_oy), (dc[0], max_oy)],
                        [(min_ox, sc[1]), (min_ox, dc[1])], [(max_ox, sc[1]), (max_ox, dc[1])],
                        [(min_ox, min_oy)], [(max_ox, min_oy)], [(min_ox, max_oy)], [(max_ox, max_oy)],
                    ]
                    for det in detours:
                        dps, dpe = _endpoints(det)
                        eh, oh, hp, _ = _count_hits(_sample_poly_pts([dps] + det + [dpe], n=48))
                        dk = (eh, int(oh > 0), hp)
                        if dk < best_key:
                            best_key, chosen_waypoints = dk, det
                            p_start, p_end = dps, dpe
                            auto_curve = 0.0
                            if dk == (0, 0, 0):
                                break

        if chosen_waypoints:
            pts = [p_start] + list(chosen_waypoints) + [p_end]
            d_str = "M " + " L ".join(f"{p[0]:.1f} {p[1]:.1f}" for p in pts)
            samples = _sample_poly_pts(pts, n=48)
        elif abs(auto_curve) >= 1e-3:
            dx, dy = p_end[0] - p_start[0], p_end[1] - p_start[1]
            ln = max(1.0, math.hypot(dx, dy))
            nx, ny = -dy / ln, dx / ln
            cx_q = (p_start[0] + p_end[0]) / 2.0 + nx * auto_curve
            cy_q = (p_start[1] + p_end[1]) / 2.0 + ny * auto_curve
            d_str = f"M {p_start[0]:.1f} {p_start[1]:.1f} Q {cx_q:.1f} {cy_q:.1f} {p_end[0]:.1f} {p_end[1]:.1f}"
            samples = _sample_quad_pts(p_start, (cx_q, cy_q), p_end, n=48)
        else:
            d_str = f"M {p_start[0]:.1f} {p_start[1]:.1f} L {p_end[0]:.1f} {p_end[1]:.1f}"
            samples = _sample_poly_pts([p_start, p_end], n=48)

        eid = edge_id or f"edge-{src_id}-to-{dst_id}-{len(self.edges) + 1}"
        attrs = [
            f'id="{eid}"',
            f'd="{d_str}"',
            'fill="none"',
            f'stroke="{pol_cfg["color"]}"',
            'stroke-width="2.2"',
            'stroke-linecap="round"',
            'stroke-linejoin="round"',
        ]
        if dasharray:
            attrs.append(f'stroke-dasharray="{dasharray}"')
        if pol_cfg.get("marker_end"):
            attrs.append(f'marker-end="url(#{pol_cfg["marker_end"]})"')
        if pol_cfg.get("marker_start"):
            attrs.append(f'marker-start="url(#{pol_cfg["marker_start"]})"')

        badge_xml = ""
        badge_text = ptm or ("?" if dir_cfg.get("question_badge") else None) or label
        if badge_text:
            ptm_key = next((k for k in self.palette["ptm_badges"] if badge_text == k or badge_text.startswith(k + " ") or f"-{k}" in badge_text), None)
            if ptm_key:
                self._used_ptms.add(ptm_key)
                b_st = self.palette["ptm_badges"][ptm_key]
            else:
                b_st = {"fill": "#FFFFFF", "stroke": "#94A3B8", "text": "#334155"}
            badge_fs = self._px(6.1)
            bw = max(badge_fs * 2.0, _estimate_text_px(badge_text, badge_fs) + 14.0)
            bh = round(badge_fs * 1.62, 1)

            all_ent_boxes = [_ent_box(e, pad=5.0) for e in self.entities.values()]
            comp_borders: List[Tuple[float, float, float, float]] = []
            for comp in self.compartments.values():
                cx_c, cy_c, cw_c, ch_c = comp["bbox"]
                comp_borders.extend([
                    (cx_c, cy_c - 3.0, cw_c, 6.0), (cx_c, cy_c + ch_c - 3.0, cw_c, 6.0),
                    (cx_c - 3.0, cy_c, 6.0, ch_c), (cx_c + cw_c - 3.0, cy_c, 6.0, ch_c),
                ])
            own_edge_pts = samples[1:-1]
            other_edges_pts = [es[1:-1] for es in self._edge_samples]
            max_badge_x = (self._panel_a_right - 8.0) if self._panel_a_right else (self.width - 8.0)

            n_s = len(samples) - 1
            base_ks = [int(round(f * n_s)) for f in (0.50, 0.40, 0.60, 0.30, 0.70, 0.22, 0.78)]
            best_pos: Optional[Tuple[float, float]] = None
            best_pen, done_b = 1e9, False
            for k in base_ks:
                if done_b or k <= 0 or k >= n_s:
                    continue
                ax, ay = samples[k]
                tx, ty = samples[k + 1][0] - samples[k - 1][0], samples[k + 1][1] - samples[k - 1][1]
                tlen = max(1e-6, math.hypot(tx, ty))
                nx_b, ny_b = -ty / tlen, tx / tlen
                base_dist = abs(nx_b) * (bw / 2.0) + abs(ny_b) * (bh / 2.0) + 12.0
                for mult, m_pen in ((0.92, 0), (1.15, 12), (1.38, 24)):
                    for sgn in (1.0, -1.0):
                        bcx, bcy = ax + sgn * nx_b * base_dist * mult, ay + sgn * ny_b * base_dist * mult
                        brect = (bcx - bw / 2.0, bcy - bh / 2.0, bw, bh)
                        pen = m_pen + sum(1 for eb in all_ent_boxes if _rect_intersects(brect, eb, pad=0.0)) * 1200
                        if brect[0] < 8.0 or brect[0] + bw > max_badge_x or brect[1] < 8.0 or brect[1] + bh > self.height - 8.0:
                            pen += 900
                        for pb in self._placed_badges:
                            if _rect_intersects(brect, pb, pad=5.0):
                                pen += 120
                        for cb in comp_borders:
                            if _rect_intersects(brect, cb, pad=1.0):
                                pen += 22
                        if any(_pt_in_rect(ep, brect, pad=6.0) for ep in own_edge_pts):
                            pen += 25
                        for epts in other_edges_pts:
                            if any(_pt_in_rect(ep, brect, pad=6.0) for ep in epts):
                                pen += 350
                        if pen < best_pen:
                            best_pen, best_pos = pen, (bcx, bcy)
                            if pen == 0:
                                done_b = True
                                break
                    if done_b:
                        break

            bcx, bcy = best_pos if best_pos is not None else samples[len(samples) // 2]
            bx, by = bcx - bw / 2.0, bcy - bh / 2.0
            self._placed_badges.append((bx, by, bw, bh))
            badge_xml = (
                f'<g id="badge-{eid}">'
                f'<rect id="badge-bg-{eid}" x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="{bh / 2.0:.1f}" '
                f'fill="{b_st["fill"]}" stroke="{b_st["stroke"]}" stroke-width="1.3"/>'
                f'<text id="badge-lbl-{eid}" x="{bcx:.1f}" y="{bcy + badge_fs * 0.35:.1f}" text-anchor="middle" font-size="{badge_fs:.1f}" font-weight="700" fill="{b_st["text"]}">{_xml_escape(badge_text)}</text>'
                f'</g>'
            )

        self._edge_samples.append(samples)
        self._layers["layer-edges"].append(f'<path {" ".join(attrs)}/>')
        if badge_xml:
            self._layers["layer-badges"].append(badge_xml)
        self.edges.append({
            "id": eid, "src": src_id, "dst": dst_id, "polarity": polarity,
            "ptm": ptm, "directness": directness, "label": label, "source_ref": source_ref,
        })
        return eid

    def add_arch_edge(
        self, src_id: str, dst_id: str, arch_y: float, polarity: str = "activation",
        ptm: Optional[str] = None, directness: str = "direct", label: Optional[str] = None,
        edge_id: Optional[str] = None, source_ref: str = "",
    ) -> str:
        """Route a clean rounded overhead arch edge above intervening cells."""
        if src_id not in self.entities or dst_id not in self.entities:
            raise KeyError(f"Unknown edge endpoint(s): {src_id!r} -> {dst_id!r}")
        pol_cfg = self.palette["edge_polarities"].get(polarity, self.palette["edge_polarities"]["activation"])
        dir_cfg = self.palette["edge_directness"].get(directness, self.palette["edge_directness"]["direct"])
        dasharray = None if polarity == "translocation" else dir_cfg["dasharray"]
        self._used_polarities.add(polarity)
        self._used_directness.add(directness)
        sb, db = tuple(self.entities[src_id]["bbox"]), tuple(self.entities[dst_id]["bbox"])
        sc, dc = tuple(self.entities[src_id]["center"]), tuple(self.entities[dst_id]["center"])
        other_boxes = [tuple(e["bbox"]) for eid, e in self.entities.items() if eid not in (src_id, dst_id)]

        def _pick_riser(box: Tuple[float, float, float, float], ctr: Tuple[float, float], prefer_dir: float) -> Tuple[float, Tuple[float, float], bool]:
            def _vert_clear(xv: float, y_lo: float, y_hi: float) -> bool:
                return not any((ob[0] - 6.0) <= xv <= (ob[0] + ob[2] + 6.0) and not (y_hi < ob[1] - 4.0 or y_lo > ob[1] + ob[3] + 4.0) for ob in other_boxes)
            bx, by, bw, bh = box
            if _vert_clear(ctr[0], arch_y, by - 2.0):
                return ctr[0], (ctr[0], by), True
            blockers = [ob for ob in other_boxes if ob[1] + ob[3] <= by + 4.0 and not (ob[0] + ob[2] < bx - 10.0 or ob[0] > bx + bw + 10.0)]
            r_out, l_out = max([bx + bw] + [ob[0] + ob[2] for ob in blockers]) + 14.0, min([bx] + [ob[0] for ob in blockers]) - 14.0
            order = [(r_out, (bx + bw, ctr[1])), (l_out, (bx, ctr[1]))] if prefer_dir >= 0 else [(l_out, (bx, ctr[1])), (r_out, (bx + bw, ctr[1]))]
            for rx_c, anchor_pt in order:
                if 12.0 <= rx_c <= self.width - 12.0 and _vert_clear(rx_c, arch_y, ctr[1]):
                    return rx_c, anchor_pt, False
            return ctr[0], (ctr[0], by), True

        sgn_x = 1.0 if dc[0] >= sc[0] else -1.0
        sx, p_start_raw, s_top = _pick_riser(sb, sc, sgn_x)
        dx, p_end_raw, d_top = _pick_riser(db, dc, -sgn_x)
        pull_e = pol_cfg.get("pullback", 8.0) if pol_cfg.get("marker_end") else 2.0
        pull_s = pol_cfg.get("pullback", 6.0) if pol_cfg.get("marker_start") else 0.0
        p_start = (p_start_raw[0], p_start_raw[1] - pull_s) if s_top else (p_start_raw[0] + (pull_s if sx > sc[0] else -pull_s), p_start_raw[1])
        p_end = (p_end_raw[0], p_end_raw[1] - pull_e) if d_top else (p_end_raw[0] + (pull_e if dx > dc[0] else -pull_e), p_end_raw[1])
        r, h_sgn = min(12.0, abs(dx - sx) * 0.25, max(4.0, min(p_start[1], p_end[1]) - arch_y - 4.0)), (1.0 if dx >= sx else -1.0)
        segs, poly_pts = [f"M {p_start[0]:.1f} {p_start[1]:.1f}"], [p_start]
        if not s_top:
            cr, s_dir = min(8.0, abs(sx - p_start[0]) * 0.45), (1.0 if sx >= p_start[0] else -1.0)
            segs.append(f"L {sx - s_dir * cr:.1f} {p_start[1]:.1f} Q {sx:.1f} {p_start[1]:.1f} {sx:.1f} {p_start[1] - cr:.1f}")
            poly_pts.append((sx, p_start[1]))
        segs.append(f"L {sx:.1f} {arch_y + r:.1f} Q {sx:.1f} {arch_y:.1f} {sx + h_sgn * r:.1f} {arch_y:.1f}")
        segs.append(f"L {dx - h_sgn * r:.1f} {arch_y:.1f} Q {dx:.1f} {arch_y:.1f} {dx:.1f} {arch_y + r:.1f}")
        poly_pts.extend([(sx, arch_y), (dx, arch_y)])
        if not d_top:
            cr, d_dir = min(8.0, abs(dx - p_end[0]) * 0.45), (1.0 if p_end[0] >= dx else -1.0)
            segs.append(f"L {dx:.1f} {p_end[1] - cr:.1f} Q {dx:.1f} {p_end[1]:.1f} {dx + d_dir * cr:.1f} {p_end[1]:.1f} L {p_end[0]:.1f} {p_end[1]:.1f}")
            poly_pts.append((dx, p_end[1]))
        else:
            segs.append(f"L {p_end[0]:.1f} {p_end[1]:.1f}")
        poly_pts.append(p_end)

        eid = edge_id or f"edge-{src_id}-to-{dst_id}-{len(self.edges) + 1}"
        attrs = [f'id="{eid}"', f'd="{" ".join(segs)}"', 'fill="none"', f'stroke="{pol_cfg["color"]}"', 'stroke-width="2.2"', 'stroke-linecap="round"', 'stroke-linejoin="round"']
        if dasharray:
            attrs.append(f'stroke-dasharray="{dasharray}"')
        if pol_cfg.get("marker_end"):
            attrs.append(f'marker-end="url(#{pol_cfg["marker_end"]})"')
        if pol_cfg.get("marker_start"):
            attrs.append(f'marker-start="url(#{pol_cfg["marker_start"]})"')
        self._layers["layer-edges"].append(f'<path {" ".join(attrs)}/>')
        self._edge_samples.append(_sample_poly_pts(poly_pts, n=32))

        badge_text = ptm or ("?" if dir_cfg.get("question_badge") else None) or label
        if badge_text:
            ptm_key = next((k for k in self.palette["ptm_badges"] if badge_text == k or badge_text.startswith(k + " ") or f"-{k}" in badge_text), None)
            if ptm_key:
                self._used_ptms.add(ptm_key)
                b_st = self.palette["ptm_badges"][ptm_key]
            else:
                b_st = {"fill": "#FFFFFF", "stroke": "#94A3B8", "text": "#334155"}
            badge_fs = self._px(6.1)
            bw, bh = max(badge_fs * 2.0, _estimate_text_px(badge_text, badge_fs) + 14.0), round(badge_fs * 1.62, 1)
            mid_x = bcx = (sx + dx) * 0.5
            lo_bx, hi_bx = min(sx, dx) + bw * 0.5 + 14.0, max(sx, dx) - bw * 0.5 - 14.0
            for shift_x in (0.0, 90.0, -90.0, 180.0, -180.0):
                cx_t = max(lo_bx, min(hi_bx, mid_x + shift_x)) if lo_bx <= hi_bx else mid_x
                if not any(_rect_intersects((cx_t - bw * 0.5, arch_y - bh * 0.5, bw, bh), pb, pad=4.0) for pb in self._placed_badges):
                    bcx = cx_t
                    break
            bx, by = bcx - bw * 0.5, arch_y - bh * 0.5
            self._placed_badges.append((bx, by, bw, bh))
            self._layers["layer-badges"].append(
                f'<g id="badge-{eid}"><rect id="badge-bg-{eid}" x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="{bh / 2.0:.1f}" '
                f'fill="{b_st["fill"]}" stroke="{b_st["stroke"]}" stroke-width="1.3"/>'
                f'<text id="badge-lbl-{eid}" x="{bcx:.1f}" y="{arch_y + badge_fs * 0.35:.1f}" text-anchor="middle" font-size="{badge_fs:.1f}" font-weight="700" fill="{b_st["text"]}">{_xml_escape(badge_text)}</text></g>'
            )
        self.edges.append({"id": eid, "src": src_id, "dst": dst_id, "polarity": polarity, "ptm": ptm, "directness": directness, "label": label, "source_ref": source_ref})
        return eid

    # ---- Panel Frame & CSS-Scoped Editable Matplotlib Embedding ----
    def add_panel_frame(self, pid: str, title: str, x: float, y: float, w: float, h: float) -> Tuple[float, float, float, float]:
        if x > self.width * 0.4:
            panel_lim = x - 10.0
            self._panel_a_right = min(self._panel_a_right, panel_lim) if self._panel_a_right is not None else panel_lim
        t_fs, max_tw = self._px(6.5), max(80.0, w - 28.0)
        est_tw = _estimate_text_px(title, t_fs) * 1.10
        if est_tw > max_tw:
            t_fs = round(max(self._px(6.1), t_fs * (max_tw / max(1.0, est_tw))), 1)
            est_tw = _estimate_text_px(title, t_fs) * 1.10
        t_lines = _wrap_plain_lines(title, t_fs, max(80.0, max_tw / 1.10)) if est_tw > max_tw else [title]
        lh = round(t_fs * 1.25, 1)
        if len(t_lines) == 1:
            t_xml = f'<text id="lbl-panel-{pid}" x="{x + 14:.1f}" y="{y + t_fs + 9:.1f}" font-size="{t_fs:.1f}" font-weight="700" fill="#0F172A">{_xml_escape(t_lines[0])}</text>'
        else:
            tsp = "".join(f'<tspan x="{x + 14:.1f}" y="{y + t_fs + 9.0 + i * lh:.1f}">{_xml_escape(ln)}</tspan>' for i, ln in enumerate(t_lines))
            t_xml = f'<text id="lbl-panel-{pid}" font-size="{t_fs:.1f}" font-weight="700" fill="#0F172A">{tsp}</text>'
        self._layers["layer-panels"].append(
            f'<g id="panel-frame-{pid}"><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="10" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.4"/>{t_xml}</g>'
        )
        top_off = t_fs + 18.0 + (len(t_lines) - 1) * lh
        return (x + 8, y + top_off, max(20.0, w - 16), max(20.0, h - top_off - 8))

    def embed_matplotlib_panel(
        self, pid: str, fig_or_svg: Any, x: float, y: float, w: float, h: float,
        data_records: Optional[List[Dict[str, Any]]] = None, source_ref: str = "",
    ) -> str:
        """Embed a matplotlib Figure or SVG string in a CSS-scoped nested <svg> with >=6.25pt print floor."""
        if x > self.width * 0.4:
            panel_lim = x - 10.0
            self._panel_a_right = min(self._panel_a_right, panel_lim) if self._panel_a_right is not None else panel_lim
        want_px, is_raw_str = self._px(6.1), isinstance(fig_or_svg, str)
        if is_raw_str:
            raw_svg = fig_or_svg
        else:
            import matplotlib as mpl
            mpl.rcParams["svg.fonttype"] = "none"
            mpl.rcParams["pdf.fonttype"] = 42
            mpl.rcParams["axes.unicode_minus"] = False
            _mpl_fb = ["Liberation Sans", "Arial", "DejaVu Sans", "Noto Sans CJK SC", "Noto Sans CJK JP", "WenQuanYi Micro Hei", "Microsoft YaHei", "SimHei"]
            cur_f = list(mpl.rcParams.get("font.sans-serif") or [])
            has_cjk = any(any(k in str(f) for k in ("CJK", "YaHei", "SimHei", "WenQuanYi", "PingFang", "Song", "Heiti")) for f in cur_f)
            mpl.rcParams["font.sans-serif"] = (cur_f + [f for f in _mpl_fb if f not in cur_f]) if has_cjk else (_mpl_fb + [f for f in cur_f if f not in _mpl_fb])

            def _apply_min_font(fig_obj: Any, pt: float) -> None:
                for ax_i in fig_obj.axes:
                    ax_i.tick_params(axis="both", which="both", labelsize=pt)
                    for lbl in (ax_i.xaxis.label, ax_i.yaxis.label, ax_i.title):
                        if lbl.get_fontsize() < pt:
                            lbl.set_fontsize(pt)
                    leg = ax_i.get_legend()
                    if leg is not None:
                        for ltxt in leg.get_texts():
                            if ltxt.get_fontsize() < pt:
                                ltxt.set_fontsize(pt)
                        if leg.get_title() is not None and leg.get_title().get_fontsize() < pt:
                            leg.get_title().set_fontsize(pt)
                    for t_i in ax_i.texts:
                        if t_i.get_fontsize() < pt:
                            t_i.set_fontsize(pt)
                for txt in fig_obj.findobj(match=mpl.text.Text):
                    if txt.get_fontsize() < pt:
                        txt.set_fontsize(pt)

            min_artist_pt, new_fw, new_fh = 11.5, max(4.3, min(5.4, w / 96.0)), max(3.6, min(6.2, h / 104.0))
            try:
                fig_or_svg.set_size_inches(new_fw, new_fh)
                eff_s_est = min(w / (new_fw * 72.0), h / (new_fh * 72.0)) * 0.78
                min_artist_pt = min(19.0, max(11.5, self._px(6.35) / max(0.2, eff_s_est)))
                for ax in fig_or_svg.axes:
                    if ax.texts:
                        xl0, xl1 = ax.get_xlim()
                        span = max(1e-6, xl1 - xl0)
                        ax.set_xlim(xl0 - span * (0.38 if xl0 < 0.0 else 0.15), xl1 + span * (0.26 if xl1 > 0.0 else 0.15))
                _apply_min_font(fig_or_svg, min_artist_pt)
                fig_or_svg.canvas.draw()
                _apply_min_font(fig_or_svg, min_artist_pt)
                try:
                    fig_or_svg.tight_layout(pad=0.55)
                except Exception:
                    pass
            except Exception:
                pass
            buf = io.StringIO()
            fig_or_svg.savefig(buf, format="svg", bbox_inches="tight", pad_inches=0.12)
            raw_svg = buf.getvalue()

            def _parse_vb(svg_s: str) -> Optional[Tuple[float, float]]:
                m_v = re.search(r'viewBox\s*=\s*["\']([^"\']+)["\']', svg_s)
                v_parts = m_v.group(1).replace(",", " ").split() if m_v else []
                return (float(v_parts[2]), float(v_parts[3])) if len(v_parts) == 4 else None

            def _guard_collapse(svg_s: str) -> Tuple[str, bool]:
                dims = _parse_vb(svg_s)
                if dims is None or (dims[0] <= new_fw * 72.0 * 1.38 and dims[1] <= new_fh * 72.0 * 1.38):
                    return svg_s, False
                for t_fig in list(getattr(fig_or_svg, "texts", [])):
                    try:
                        if len(str(t_fig.get_text() or "").strip()) > 42 or float(t_fig.get_position()[1]) < 0.04:
                            t_fig.remove()
                        else:
                            t_fig.set_wrap(True)
                    except Exception:
                        pass
                try:
                    fig_or_svg.tight_layout(pad=0.6)
                except Exception:
                    pass
                buf_g = io.StringIO()
                fig_or_svg.savefig(buf_g, format="svg", bbox_inches=None)
                return buf_g.getvalue(), True

            collapsed = False
            try:
                raw_svg, collapsed = _guard_collapse(raw_svg)
            except Exception:
                pass
            try:
                dims2 = _parse_vb(raw_svg)
                if dims2 is not None:
                    actual_eff_s = min(w / max(1.0, dims2[0]), h / max(1.0, dims2[1]))
                    req_pt = self._px(6.35) / max(0.15, actual_eff_s)
                    if req_pt > min_artist_pt + 0.2:
                        min_pt2 = min(22.0, math.ceil(req_pt * 1.04 * 2.0) / 2.0)
                        _apply_min_font(fig_or_svg, min_pt2)
                        fig_or_svg.canvas.draw()
                        _apply_min_font(fig_or_svg, min_pt2)
                        try:
                            fig_or_svg.tight_layout(pad=0.6 if collapsed else 0.55)
                        except Exception:
                            pass
                        for ax in fig_or_svg.axes:
                            for t_i in ax.texts:
                                if t_i.get_fontsize() < min_pt2:
                                    t_i.set_fontsize(min_pt2)
                        buf2 = io.StringIO()
                        fig_or_svg.savefig(buf2, format="svg", bbox_inches=(None if collapsed else "tight"), pad_inches=0.12)
                        raw_svg, _ = _guard_collapse(buf2.getvalue())
            except Exception:
                pass

        root = _ET.fromstring(raw_svg.encode("utf-8"), _ET.XMLParser(remove_comments=False, strip_cdata=False)) if _HAS_LXML else _ET.fromstring(raw_svg.encode("utf-8"))
        vb = (root.get("viewBox") or "").replace(",", " ").split()
        if is_raw_str and len(vb) == 4:
            try:
                eff_s = min(w / max(1.0, float(vb[2])), h / max(1.0, float(vb[3])))
                min_nested_px = want_px / max(0.15, eff_s)
                fs_pat, sh_pat = re.compile(r"(font-size\s*:\s*)([0-9.]+)(px|pt)?", re.I), re.compile(r"(font\s*:[^;]*?\b)([0-9.]+)(px|pt)\b", re.I)
                _bump = lambda m: (f"{m.group(1)}{min_nested_px:.1f}{m.group(3) or 'px'}" if float(m.group(2)) < min_nested_px else m.group(0))
                for el in root.iter():
                    if not isinstance(el.tag, str):
                        continue
                    if el.get("font-size"):
                        try:
                            fv = float(re.sub(r"[^0-9.]", "", el.get("font-size") or "0"))
                            if 0 < fv < min_nested_px:
                                el.set("font-size", f"{min_nested_px:.1f}")
                        except Exception:
                            pass
                    st_attr = el.get("style")
                    if st_attr and "font" in st_attr:
                        st_new = sh_pat.sub(_bump, fs_pat.sub(_bump, st_attr))
                        if st_new != st_attr:
                            el.set("style", st_new)
            except Exception:
                pass

        panel_id = f"panel-{pid}"
        for st_el in root.iter():
            if isinstance(st_el.tag, str) and st_el.tag.endswith("style") and st_el.text:
                st_el.text = _scope_css_text(st_el.text, f"#{panel_id}")
        _prefix_svg_ids(root, f"{pid}_")
        for ak, av in (("id", panel_id), ("x", f"{x:.1f}"), ("y", f"{y:.1f}"), ("width", f"{w:.1f}"), ("height", f"{h:.1f}"), ("preserveAspectRatio", "xMidYMid meet")):
            root.set(ak, av)
        self._layers["layer-panels"].append(_ET.tostring(root, encoding="unicode"))
        self.panels.append({"id": panel_id, "bbox": [x, y, w, h], "data_records": list(data_records or []), "source_ref": source_ref})
        return panel_id

    # ---- Auto-Consistent Legend Builder (auto-wrapping, scaled fonts & exact height) ----
    def add_legend(
        self, x: float = 36.0, y: Optional[float] = None, w: Optional[float] = None, h: Optional[float] = None,
        include_rdbu: Optional[bool] = None, include_na: Optional[bool] = None, extra_items: Optional[List[Tuple[str, str]]] = None,
    ) -> float:
        lw = w if w is not None else (self.width - 72.0)
        hdr_fs, it_fs, zero_fs = self._px(6.3), self._px(6.1), self._px(6.0)
        row_h, hdr_indent = max(28.0, round(it_fs * 1.95, 1)), max(84.0, _estimate_text_px("Legend:", hdr_fs) + 24.0)
        cur_x, row_idx, max_x = x + hdr_indent, 0, x + lw - 18.0

        def _next_pos(item_w: float) -> Tuple[float, int]:
            nonlocal cur_x, row_idx
            if cur_x + item_w > max_x and cur_x > x + hdr_indent + 2.0:
                cur_x, row_idx = x + hdr_indent, row_idx + 1
            px = cur_x
            cur_x += item_w
            return px, row_idx

        pols, placed = self.palette["edge_polarities"], []
        for pol in sorted(self._used_polarities):
            cfg = pols.get(pol)
            if not cfg:
                continue
            lbl = pol.replace("_", " ").title()
            px, ri = _next_pos(46.0 + _estimate_text_px(lbl, it_fs) + 20.0)
            placed.append((ri, "edge", (px, pol, cfg, lbl)))
            self.legend_items.append({"kind": "edge", "polarity": pol, "color": cfg["color"]})
        if "indirect" in self._used_directness:
            px, ri = _next_pos(46.0 + _estimate_text_px("Indirect", it_fs) + 20.0)
            placed.append((ri, "indirect", (px, "Indirect")))
        show_rdbu = self._used_rdbu if include_rdbu is None else include_rdbu
        show_na = self._used_na if include_na is None else include_na
        rdbu_rows: set[int] = set()
        if show_rdbu:
            vlim = self.quant_vlim or 3.5
            lbl_l, lbl_r = f"log2FC: -{vlim:g}", f"+{vlim:g}"
            w_l, w_r = _estimate_text_px(lbl_l, it_fs) + 8.0, _estimate_text_px(lbl_r, it_fs) + 18.0
            px, ri = _next_pos(w_l + 110.0 + w_r)
            rdbu_rows.add(ri)
            placed.append((ri, "rdbu", (px, vlim, w_l, lbl_l, lbl_r)))
            self.legend_items.append({"kind": "colorbar", "scale": "RdBu_r", "vlim": vlim})
        if show_na:
            px, ri = _next_pos(32.0 + _estimate_text_px("NA (missing)", it_fs) + 18.0)
            placed.append((ri, "na", (px, "NA (missing)")))
            self.legend_items.append({"kind": "na_swatch"})
        if self._used_lof:
            px, ri = _next_pos(26.0 + _estimate_text_px("LOF / Knockdown", it_fs) + 18.0)
            placed.append((ri, "lof", (px, "LOF / Knockdown")))
            self.legend_items.append({"kind": "lof"})
        if self._used_ptms:
            p_bw = max(22.0, _estimate_text_px("P", zero_fs) + 12.0)
            px, ri = _next_pos(p_bw + 8.0 + _estimate_text_px("PTM (e.g. P)", it_fs) + 18.0)
            placed.append((ri, "ptm", (px, p_bw, "PTM (e.g. P)")))
            self.legend_items.append({"kind": "ptm", "ptms": sorted(self._used_ptms)})
        if self._used_dna:
            px, ri = _next_pos(46.0 + _estimate_text_px("Cis-motif / TSS", it_fs) + 18.0)
            placed.append((ri, "dna", (px, "Cis-motif / TSS")))
            self.legend_items.append({"kind": "dna_tss"})
        if not show_rdbu and self._used_node_kinds:
            ok_nodes, shown_k = self.palette["okabe_ito_nodes"], 0
            for nk, nlbl in (("protein", "Protein"), ("metabolite", "Metabolite"), ("tf", "TF"), ("drug", "Drug"), ("cytokine", "Cytokine"), ("process", "Process")):
                if nk in self._used_node_kinds and nk in ok_nodes and shown_k < 5:
                    st_n = ok_nodes[nk]
                    px, ri = _next_pos(26.0 + _estimate_text_px(nlbl, it_fs) + 18.0)
                    placed.append((ri, "node_kind", (px, nk, st_n, nlbl)))
                    self.legend_items.append({"kind": "node_kind", "node_kind": nk, "fill": st_n["fill"], "stroke": st_n["stroke"]})
                    shown_k += 1

        _redundant_keys = (
            "arrow =", "arrow=", "t-bar", "blunt", "inhibition =", "activation =", "solid arrow", "open line",
            "diagonal hatch", "grey hatch", "gray hatch", "red fill", "blue fill", "red arrow", "blue arrow",
            "log2fc >", "log2fc <", "pointed arrow", "p badge", "[p]", "红色=激活", "蓝色=抑制", "红箭头", "蓝箭头", "箭头=", "平头",
        )
        for _color_hex, text_lbl in (extra_items or []):
            t_clean = str(text_lbl or "").strip()
            if t_clean and not any(rk in t_clean.lower() for rk in _redundant_keys):
                px, ri = _next_pos(_estimate_text_px(t_clean, it_fs) + 18.0)
                placed.append((ri, "extra_note", (px, t_clean)))

        row_hs = [round(row_h + zero_fs * 0.85, 1) if ri in rdbu_rows else row_h for ri in range(row_idx + 1)]
        lh = h if h is not None else max(48.0, round(18.0 + sum(row_hs), 1))
        ly = y if y is not None else (self.height - lh - 18.0)
        row_tops, acc_y = [], ly + 9.0
        for rh_i in row_hs:
            row_tops.append(acc_y)
            acc_y += rh_i

        row0_ry = row_tops[0] + (round(it_fs * 0.90, 1) if 0 in rdbu_rows else row_h * 0.5)
        parts = [
            f'<rect id="legend-box" x="{x:.1f}" y="{ly:.1f}" width="{lw:.1f}" height="{lh:.1f}" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.2"/>',
            f'<text x="{x + 14:.1f}" y="{row0_ry + hdr_fs * 0.35:.1f}" font-size="{hdr_fs:.1f}" font-weight="700" fill="#0F172A">Legend:</text>',
        ]
        for ri, kind, data in placed:
            ry = row_tops[ri] + (round(it_fs * 0.90, 1) if ri in rdbu_rows else row_h * 0.5)
            if kind == "edge":
                px, _pol, cfg, lbl = data
                me = f' marker-end="url(#{cfg["marker_end"]})"' if cfg.get("marker_end") else ""
                ms = f' marker-start="url(#{cfg["marker_start"]})"' if cfg.get("marker_start") else ""
                parts.append(f'<line x1="{px:.1f}" y1="{ry:.1f}" x2="{px + 34:.1f}" y2="{ry:.1f}" stroke="{cfg["color"]}" stroke-width="2.2"{ms}{me}/><text x="{px + 42:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(lbl)}</text>')
            elif kind == "indirect":
                px, lbl = data
                parts.append(f'<line x1="{px:.1f}" y1="{ry:.1f}" x2="{px + 34:.1f}" y2="{ry:.1f}" stroke="#475569" stroke-width="2.0" stroke-dasharray="6,4" marker-end="url(#mk-activation)"/><text x="{px + 42:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{lbl}</text>')
            elif kind == "rdbu":
                px, _vlim, w_l, lbl_l, lbl_r = data
                bar_x, bar_mid = px + w_l, px + w_l + 55.0
                parts.append(
                    f'<text x="{px:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" font-weight="600" fill="#1E293B">{lbl_l}</text>'
                    f'<rect x="{bar_x:.1f}" y="{ry - 7.0:.1f}" width="110.0" height="12.0" rx="3" fill="url(#grad-rdbu-r)" stroke="#475569" stroke-width="1"/>'
                    f'<line x1="{bar_mid:.1f}" y1="{ry - 7.0:.1f}" x2="{bar_mid:.1f}" y2="{ry + 8.5:.1f}" stroke="#334155" stroke-width="1.2"/>'
                    f'<text x="{bar_mid:.1f}" y="{ry + 8.5 + zero_fs * 0.88:.1f}" text-anchor="middle" font-size="{zero_fs:.1f}" font-weight="600" fill="#1E293B">0</text>'
                    f'<text x="{bar_x + 116.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" font-weight="600" fill="#1E293B">{lbl_r}</text>'
                )
            elif kind == "na":
                px, na_lbl = data
                parts.append(f'<rect x="{px:.1f}" y="{ry - 7:.1f}" width="22" height="14" rx="3" fill="url(#na_hatch)" stroke="#475569" stroke-width="1.2" stroke-dasharray="3,2"/><text x="{px + 28:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{na_lbl}</text>')
            elif kind == "lof":
                px, lof_lbl = data
                cx_l = px + 9.0
                parts.append(
                    f'<circle cx="{cx_l:.1f}" cy="{ry:.1f}" r="8.0" fill="#FEE2E2" stroke="#B91C1C" stroke-width="1.5"/>'
                    f'<path d="M {cx_l - 3.5:.1f} {ry - 3.5:.1f} L {cx_l + 3.5:.1f} {ry + 3.5:.1f} M {cx_l + 3.5:.1f} {ry - 3.5:.1f} L {cx_l - 3.5:.1f} {ry + 3.5:.1f}" stroke="#B91C1C" stroke-width="1.8" stroke-linecap="round"/>'
                    f'<text x="{px + 24:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(lof_lbl)}</text>'
                )
            elif kind == "ptm":
                px, p_bw, ptm_lbl = data
                p_bh = max(16.0, round(zero_fs * 1.32, 1))
                parts.append(
                    f'<rect x="{px:.1f}" y="{ry - p_bh / 2.0:.1f}" width="{p_bw:.1f}" height="{p_bh:.1f}" rx="{p_bh / 2.0:.1f}" fill="#FEF3C7" stroke="#D97706" stroke-width="1.3"/>'
                    f'<text x="{px + p_bw / 2.0:.1f}" y="{ry + zero_fs * 0.35:.1f}" text-anchor="middle" font-size="{zero_fs:.1f}" font-weight="700" fill="#92400E">P</text>'
                    f'<text x="{px + p_bw + 6.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(ptm_lbl)}</text>'
                )
            elif kind == "dna":
                px, dna_lbl = data
                by_d = ry + 5.0
                parts.append(
                    f'<line x1="{px:.1f}" y1="{by_d:.1f}" x2="{px + 38:.1f}" y2="{by_d:.1f}" stroke="#475569" stroke-width="1.8"/>'
                    f'<rect x="{px + 2:.1f}" y="{by_d - 5:.1f}" width="14" height="10" rx="2.5" fill="#FEF3C7" stroke="#B45309" stroke-width="1.2"/>'
                    f'<path d="M {px + 21:.1f} {by_d:.1f} L {px + 21:.1f} {ry - 6:.1f} L {px + 35:.1f} {ry - 6:.1f}" fill="none" stroke="#1E293B" stroke-width="1.6" marker-end="url(#mk-activation)"/>'
                    f'<text x="{px + 44:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(dna_lbl)}</text>'
                )
            elif kind == "node_kind":
                px, nk, st_n, nlbl = data
                srx = "7" if nk in ("metabolite", "cytokine") else "3"
                parts.append(f'<rect x="{px:.1f}" y="{ry - 7:.1f}" width="18" height="14" rx="{srx}" fill="{st_n["fill"]}" stroke="{st_n["stroke"]}" stroke-width="1.5"/><text x="{px + 24:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(nlbl)}</text>')
            elif kind == "extra_note":
                px, text_lbl = data
                parts.append(f'<text x="{px:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#475569">{_xml_escape(text_lbl)}</text>')

        self._layers["layer-legend"].append("".join(parts))
        return lh

    def raw(self, layer: str, xml_snippet: str) -> None:
        if layer not in self._layers:
            raise ValueError(f"Unknown layer {layer!r}; choose from {self.LAYERS}")
        self._layers[layer].append(xml_snippet)

    def to_svg(self) -> str:
        layer_blocks = []
        for lname in self.LAYERS:
            body = "\n    ".join(self._layers[lname])
            layer_blocks.append(f'  <g id="{lname}">\n    {body}\n  </g>')
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}" '
            f'id="bio-pathway-svg" viewBox="0 0 {self.width:.1f} {self.height:.1f}" '
            f'width="{self.width:.1f}" height="{self.height:.1f}">\n'
            f'{self._build_defs()}\n'
            + "\n".join(layer_blocks)
            + "\n</svg>\n"
        )

    def build_manifest(self) -> Dict[str, Any]:
        return {
            "schema_version": "bio-content-manifest/v2.0",
            "case_id": self.case_id,
            "title": self.title,
            "canvas_px": [self.width, self.height],
            "font_stack": self.font_stack,
            "source_refs": self.source_refs,
            "compartments": list(self.compartments.values()),
            "entities": list(self.entities.values()),
            "edges": self.edges,
            "panels": self.panels,
            "legend_items": self.legend_items,
            "encoding_flags": {
                "used_rdbu_r": self._used_rdbu,
                "used_na_hatch": self._used_na,
                "quant_vlim": self.quant_vlim,
                "used_polarities": sorted(self._used_polarities),
                "used_ptms": sorted(self._used_ptms),
            },
        }

    def save(self, svg_path: str | Path, manifest_path: Optional[str | Path] = None) -> Tuple[Path, Optional[Path]]:
        """Single-Source-of-Truth atomic write of SVG + content_manifest.json."""
        sp = Path(svg_path)
        sp.parent.mkdir(parents=True, exist_ok=True)
        svg_str = self.to_svg()
        # Validate XML well-formedness before writing
        _ET.fromstring(svg_str.encode("utf-8"))
        sp.write_text(svg_str, encoding="utf-8", newline="\n")

        mp: Optional[Path] = None
        if manifest_path is not None:
            mp = Path(manifest_path)
            mp.parent.mkdir(parents=True, exist_ok=True)
            mp.write_text(json.dumps(self.build_manifest(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        return sp, mp

from _auto_pathway import AutoPathway  # noqa: E402, F401
