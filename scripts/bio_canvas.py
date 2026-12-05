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


_L_DARK_TEXT = _luminance("#0F172A")


def _best_text_color(hex_color: str) -> str:
    """Return '#FFFFFF' or '#0F172A' maximizing exact WCAG 2.x contrast ratio."""
    lum = _luminance(hex_color)
    cr_w = 1.05 / (lum + 0.05)
    cr_d = (lum + 0.05) / (_L_DARK_TEXT + 0.05)
    return "#FFFFFF" if cr_w > cr_d else "#0F172A"


_DIR_DASH: Dict[str, Optional[str]] = {
    "direct": None,
    "indirect": "9,6",
    "hypothetical": "2,5.5",
}

_MARKER_PULLBACK: Dict[str, float] = {
    "mk-activation": 5.5,
    "mk-inhibition": 4.5,
    "mk-catalysis": 8.8,
    "mk-rev-end": 5.5,
    "mk-rev-start": 5.5,
    "mk-binding": 8.0,
    "mk-recruitment": 6.5,
    "mk-translocation": 5.5,
    "mk-cleavage": 9.5,
    "mk-unspecified": 9.8,
}


def _marker_pullback(pol_cfg: Dict[str, Any], end: str = "end") -> float:
    """Return exact pullback so 1.40x marker tips stop flush ~1.5-2.5px outside node borders."""
    mk = pol_cfg.get("marker_end" if end == "end" else "marker_start")
    if mk and mk in _MARKER_PULLBACK:
        return _MARKER_PULLBACK[mk]
    return 2.5 if end == "end" else 0.0


_HAS_NUM_FC_RE = re.compile(r"[+\-−]?\d+\.\d+")
_HAS_NA_TOK_RE = re.compile(r"(?:\bNA\b|\bn\.d\.?\b|缺失)", re.I)
_PILL_NODE_KINDS = frozenset(("metabolite", "cytokine", "ligand", "process"))
_NON_GENE_WORDS = frozenset((
    "gene", "genes", "mrna", "rna", "dna", "protein", "proteins", "locus", "loci",
    "promoter", "enhancer", "expression", "log2fc", "na", "ecm", "ros", "mtros",
    "atp", "adp", "amp", "gsh", "gssg", "nadph", "nadp", "tca", "oxphos",
))
_PURE_GENE_TOK_RE = re.compile(r"^[A-Za-z][A-Za-z0-9\-]{1,10}$")
_MIXED_GENE_LINE_RE = re.compile(
    r"^([A-Za-z][A-Za-z0-9\-/, ]*?[A-Za-z0-9])"
    r"(\s*(?:[\(（\u4e00-\u9fff]|[+\-−]?\d+\.\d+|\b(?:gene|genes|mRNA|protein|locus|promoter|log2FC|NA)\b).*)$",
    re.I,
)


def _is_gene_sym_seq(text: str) -> bool:
    toks = [t for t in re.split(r"[\s/,·]+", str(text or "").strip()) if t]
    return bool(toks) and all(
        bool(_PURE_GENE_TOK_RE.match(t)) and t.lower() not in _NON_GENE_WORDS for t in toks
    )


def _enrich_quant_sublabel(
    label: str,
    sublabel: Optional[str],
    log2fc: Optional[float] = None,
    is_na: bool = False,
) -> Optional[str]:
    """Append compact inline numeric log2FC ('+3.42') or 'NA' readout when absent."""
    sub = str(sublabel).strip() if sublabel else ""
    combined = f"{label or ''} {sub}"
    if is_na:
        if not _HAS_NA_TOK_RE.search(combined):
            if not sub:
                return "NA"
            return f"{sub} · NA" if _estimate_text_px(sub, 12.0) <= 88.0 else f"{sub}\nNA"
        return sublabel
    if log2fc is not None and not _HAS_NUM_FC_RE.search(combined):
        fv = float(log2fc)
        val_tok = "0.00" if abs(fv) < 1e-9 else f"{fv:+.2f}"
        if not sub:
            return val_tok
        return f"{sub} · {val_tok}" if _estimate_text_px(sub, 12.0) <= 88.0 else f"{sub}\nlog2FC {val_tok}"
    return sublabel


def map_rdbu_r(val: float, vlim: float = 3.5, palette: Optional[Dict[str, Any]] = None) -> Tuple[str, str]:
    """Map numeric value to zero-centered RdBu_r fill hex + WCAG-optimal contrasting text hex."""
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
            return fill, _best_text_color(fill)
    fill = stops[-1][1] if norm >= 0 else stops[0][1]
    return fill, _best_text_color(fill)


def _estimate_text_px(text: str, font_size: float) -> float:
    w = 0.0
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef":
            w += font_size * 1.08
        elif ch in "MW@#%&":
            w += font_size * 0.90
        elif ch in "ilI.,:;|! ":
            w += font_size * 0.34
        elif ch in "()[]{}":
            w += font_size * 0.40
        elif "0" <= ch <= "9":
            w += font_size * 0.60
        elif "A" <= ch <= "Z":
            w += font_size * 0.74
        elif "a" <= ch <= "z":
            w += font_size * 0.58
        else:
            w += font_size * 0.62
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


_NO_LINE_START = frozenset(")）]】}》」』”’.,;:!?，。、；：！？%‰·")
_NO_LINE_END = frozenset("(（[【{《「『“‘")
_CLOSE_TO_OPEN = {
    ")": "(", "）": "（", "]": "[", "】": "【", "}": "{",
    "》": "《", "」": "「", "』": "『", "”": "“",
}


def _wrap_plain_lines(text: str, fs: float, max_px: float) -> List[str]:
    out: List[str] = []
    for ln in [x.strip() for x in str(text).split("\n") if x.strip()]:
        if _estimate_text_px(ln, fs) <= max_px:
            out.append(ln)
            continue
        raw_toks = re.findall(
            r"[\u4e00-\u9fff]|[\u3000-\u303f\uff00-\uffef]|[^\s\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]+|\s+",
            ln,
        )
        tokens: List[str] = []
        i = 0
        while i < len(raw_toks):
            tok = raw_toks[i]
            if tok and all(ch in _NO_LINE_END for ch in tok):
                buf = tok
                j = i + 1
                while j < len(raw_toks) and raw_toks[j].isspace():
                    buf += raw_toks[j]
                    j += 1
                if j < len(raw_toks):
                    buf += raw_toks[j]
                    j += 1
                tokens.append(buf)
                i = j
                continue
            if tok and all(ch in _NO_LINE_START for ch in tok):
                if tokens and not tokens[-1].isspace():
                    tokens[-1] += tok
                elif len(tokens) >= 2 and tokens[-1].isspace():
                    sp = tokens.pop()
                    tokens[-1] += sp + tok
                else:
                    tokens.append(tok)
                i += 1
                continue
            tokens.append(tok)
            i += 1

        para_lines: List[str] = []
        cur = ""
        for tok in tokens:
            if not cur and tok.isspace():
                continue
            cand = (cur + tok).strip()
            if cur and _estimate_text_px(cand, fs) > max_px:
                para_lines.append(cur.strip())
                cur = tok.lstrip()
            else:
                cur += tok
        if cur.strip():
            para_lines.append(cur.strip())

        idx = 1
        while idx < len(para_lines):
            prev_l, cur_l = para_lines[idx - 1], para_lines[idx]
            while prev_l and prev_l[-1] in _NO_LINE_END and len(prev_l) > 1:
                cur_l = prev_l[-1] + cur_l
                prev_l = prev_l[:-1].rstrip()
            if cur_l and all(ch in _NO_LINE_START for ch in cur_l):
                if _estimate_text_px(prev_l + cur_l, fs) <= max_px * 1.10:
                    para_lines[idx - 1] = prev_l + cur_l
                    para_lines.pop(idx)
                    continue
                m_tail = re.search(r"(?:[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+)\s*$", prev_l)
                if m_tail and m_tail.start() > 0:
                    pulled = prev_l[m_tail.start():].strip()
                    prev_l = prev_l[:m_tail.start()].rstrip()
                    cur_l = pulled + cur_l
                else:
                    para_lines[idx - 1] = prev_l + cur_l
                    para_lines.pop(idx)
                    continue
            if cur_l and cur_l[0] in _NO_LINE_START:
                if _estimate_text_px(prev_l + cur_l, fs) <= max_px * 1.10:
                    para_lines[idx - 1] = prev_l + cur_l
                    para_lines.pop(idx)
                    continue
                m_tail = re.search(r"(?:[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+)\s*$", prev_l)
                if m_tail and m_tail.start() > 0:
                    pulled = prev_l[m_tail.start():].strip()
                    prev_l = prev_l[:m_tail.start()].rstrip()
                    cur_l = pulled + cur_l
            base_cur = cur_l.rstrip(".,;:!?，。、；：！？")
            if base_cur and base_cur[-1] in _CLOSE_TO_OPEN:
                op = _CLOSE_TO_OPEN[base_cur[-1]]
                if op not in cur_l and op in prev_l:
                    op_pos = prev_l.rfind(op)
                    prefix = prev_l[:op_pos].rstrip()
                    tail = prev_l[op_pos:]
                    sep = "" if (tail and ("\u4e00" <= tail[-1] <= "\u9fff" or "\u4e00" <= cur_l[0] <= "\u9fff" or tail[-1] in _NO_LINE_END)) else " "
                    moved = (tail + sep + cur_l).strip()
                    if prefix and _estimate_text_px(moved, fs) <= max_px * 1.06:
                        prev_l, cur_l = prefix, moved
            while prev_l and prev_l[-1] in _NO_LINE_END and len(prev_l) > 1:
                cur_l = prev_l[-1] + cur_l
                prev_l = prev_l[:-1].rstrip()
            para_lines[idx - 1], para_lines[idx] = prev_l, cur_l
            idx += 1

        if len(para_lines) >= 2:
            prev_l, cur_l = para_lines[-2], para_lines[-1]
            if len(cur_l) == 1 and "\u4e00" <= cur_l <= "\u9fff":
                if _estimate_text_px(prev_l + cur_l, fs) <= max_px * 1.12:
                    para_lines[-2] = prev_l + cur_l
                    para_lines.pop()
                elif len(prev_l) >= 3 and all("\u4e00" <= ch <= "\u9fff" for ch in prev_l[-3:]):
                    para_lines[-2] = prev_l[:-1]
                    para_lines[-1] = prev_l[-1] + cur_l

        out.extend(para_lines)
    return out or [str(text)]


def auto_wrap_box(
    label: str,
    min_w: float = 96.0,
    max_w: float = 260.0,
    font_size: float = 14.0,
    sublabel: Optional[str] = None,
    sub_font_size: Optional[float] = None,
    pad_x: float = 36.0,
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
    w = max(min_w, min(max_w + max(48.0, pad_x), max_line_w + pad_x))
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
        self._pending_badges: List[Dict[str, Any]] = []
        self._edge_samples: List[List[Tuple[float, float]]] = []
        self._used_polarities: set[str] = set()
        self._used_directness: set[str] = set()
        self._used_edge_pairs: set[Tuple[str, str]] = set()
        self._used_ptms: set[str] = set()
        self._used_ptm_tokens: set[str] = set()
        self._used_rdbu = self._used_na = self._used_lof = self._used_dna = False
        self._used_unmeasured = self._used_question_badge = self._has_log2fc_context = False
        self._used_node_kinds: set[str] = set()
        self._panel_a_right: Optional[float] = None
        self._panel_b_x: Optional[float] = None
        self._corridor_lanes: Dict[str, int] = {"left": 0, "right": 0}
        self._is_multi_cell: bool = False
        self._membranes: List[Tuple[float, float]] = []

        self._layers["layer-bg"].append(f'<rect id="bg-canvas" x="0" y="0" width="{self.width:.1f}" height="{self.height:.1f}" fill="#FFFFFF"/>')
        self.header_bottom_y = 24.0
        if title:
            disp_title = _format_plain_sci_text(title)
            t_fs, max_hdr_w = self._px(9.2), max(320.0, self.width - 72.0)
            t_lines = _wrap_plain_lines(disp_title, t_fs, max_hdr_w)
            if len(t_lines) > 2:
                t_fs = self._px(7.8)
                t_lines = _wrap_plain_lines(disp_title, t_fs, max_hdr_w)
            cur_y = 18.0 + t_fs
            t_tspans = [
                f'<tspan x="36.0" y="{cur_y + i * t_fs * 1.24:.1f}">{_xml_escape(ln)}</tspan>'
                for i, ln in enumerate(t_lines)
            ]
            self._layers["layer-bg"].append(f'<text id="fig-title" font-size="{t_fs:.1f}" font-weight="700" fill="#0F172A">{"".join(t_tspans)}</text>')
            last_y = cur_y + (len(t_lines) - 1) * t_fs * 1.24
            if subtitle:
                disp_sub = _format_plain_sci_text(subtitle)
                s_fs = self._px(6.2)
                s_lines = _wrap_plain_lines(disp_sub, s_fs, max_hdr_w)
                cur_y = last_y + s_fs * 1.38 + 4.0
                s_tspans = [
                    f'<tspan x="36.0" y="{cur_y + i * s_fs * 1.22:.1f}">{_xml_escape(ln)}</tspan>'
                    for i, ln in enumerate(s_lines)
                ]
                self._layers["layer-bg"].append(f'<text id="fig-subtitle" font-size="{s_fs:.1f}" fill="#475569">{"".join(s_tspans)}</text>')
                last_y = cur_y + (len(s_lines) - 1) * s_fs * 1.22
            self.header_bottom_y = round(last_y + 18.0, 1)

    def _px(self, pt: float) -> float:
        """Convert desired 180mm print-width font size (pt) to exact SVG px for this canvas width."""
        return math.ceil(max(pt * 2.15, pt * self.width / 510.24) * 10.0) / 10.0

    def _build_defs(self) -> str:
        pols = self.palette["edge_polarities"]
        na = self.palette["rdbu_r_diverging"]["na_style"]
        parts = [
            f'<style type="text/css"><![CDATA[',
            f'  text {{ font-family: {self.font_stack}; }}',
            f']]></style>',
            f'<pattern id="na_hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<rect width="8" height="8" fill="#F1F5F9"/>'
            f'<line x1="0" y1="0" x2="0" y2="8" stroke="#64748B" stroke-width="1.7"/>'
            f'</pattern>',
            # 3-axis orthogonal markers — ALL markerUnits="userSpaceOnUse", 1.40x publication scale
            f'<marker id="mk-activation" markerWidth="15.4" markerHeight="14" refX="11" refY="7" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M0,1.4 L14,7 L0,12.6 Z" fill="{pols["activation"]["color"]}"/></marker>',
            f'<marker id="mk-inhibition" markerWidth="14" markerHeight="19.6" refX="7" refY="9.8" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M7,1.4 L7,18.2" stroke="{pols["inhibition"]["color"]}" stroke-width="3.6" stroke-linecap="round"/></marker>',
            f'<marker id="mk-catalysis" markerWidth="14" markerHeight="14" refX="7" refY="7" orient="auto" markerUnits="userSpaceOnUse">'
            f'<circle cx="7" cy="7" r="5.2" fill="#FFFFFF" stroke="{pols["catalysis"]["color"]}" stroke-width="2.4"/></marker>',
            f'<marker id="mk-rev-end" markerWidth="15.4" markerHeight="14" refX="11" refY="7" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M0,1.4 L14,7 L0,12.6 Z" fill="{pols["reversible"]["color"]}"/></marker>',
            f'<marker id="mk-rev-start" markerWidth="15.4" markerHeight="14" refX="3" refY="7" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M14,1.4 L0,7 L14,12.6 Z" fill="{pols["reversible"]["color"]}"/></marker>',
            f'<marker id="mk-binding" markerWidth="15.4" markerHeight="15.4" refX="7.7" refY="7.7" orient="auto" markerUnits="userSpaceOnUse">'
            f'<circle cx="7.7" cy="7.7" r="5.6" fill="{pols["binding"]["color"]}"/></marker>',
            f'<marker id="mk-recruitment" markerWidth="19.6" markerHeight="14" refX="14.5" refY="7" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M0.8,1.4 L9.2,7 L0.8,12.6 M9.2,1.4 L17.6,7 L9.2,12.6" fill="none" stroke="{pols["recruitment"]["color"]}" stroke-width="2.5" stroke-linejoin="round"/></marker>',
            f'<marker id="mk-translocation" markerWidth="15.4" markerHeight="14" refX="11" refY="7" orient="auto" markerUnits="userSpaceOnUse">'
            f'<path d="M0,1.4 L14,7 L0,12.6 L3.5,7 Z" fill="{pols["translocation"]["color"]}"/></marker>',
            f'<marker id="mk-cleavage" markerWidth="16.8" markerHeight="16.8" refX="8.4" refY="8.4" orient="auto" markerUnits="userSpaceOnUse">'
            f'<circle cx="8.4" cy="8.4" r="5.8" fill="#FFFFFF" stroke="{pols["cleavage_degradation"]["color"]}" stroke-width="2.3"/>'
            f'<line x1="3.6" y1="13.2" x2="13.2" y2="3.6" stroke="{pols["cleavage_degradation"]["color"]}" stroke-width="2.3"/></marker>',
            f'<marker id="mk-unspecified" markerWidth="15.4" markerHeight="15.4" refX="7.7" refY="7.7" orient="auto" markerUnits="userSpaceOnUse">'
            f'<polygon points="7.7,1.4 14,7.7 7.7,14 1.4,7.7" fill="#FFFFFF" stroke="{pols["unspecified"]["color"]}" stroke-width="2.2"/></marker>',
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
            f'<text id="lbl-comp-{cid}" x="{x + 14:.1f}" y="{y + lbl_fs + 7:.1f}" font-size="{lbl_fs:.1f}" font-weight="700" fill="{t_col}">{_format_bio_svg_text(label, lbl_fs)}</text></g>'
        )
        hdr_box = (x + 10.0, y + 3.0, _estimate_text_px(label, lbl_fs) * 1.12 + 12.0, lbl_fs * 1.45)
        self._placed_badges.append(hdr_box)
        self.compartments[cid] = {"id": cid, "label": label, "kind": kind, "bbox": [x, y, w, h], "header_bbox": hdr_box}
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
            self._membranes.append((round(ry, 1), round(ry + rh, 1)))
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
        lbl_xml = f'<text id="lbl-membrane-{mid}" x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="{m_fs:.1f}" font-weight="600" fill="#92400E">{_format_bio_svg_text(label, m_fs)}</text>' if label else ""
        self._layers["layer-membrane"].append(f'<g id="membrane-{mid}">{geom}{lbl_xml}</g>')
        if label:
            mw = _estimate_text_px(label, m_fs) * 1.12 + 10.0
            mx0 = (lx - mw) if anchor == "end" else ((lx - mw * 0.5) if anchor == "middle" else lx)
            m_box = (mx0, ly - m_fs, mw, m_fs * 1.35)
            self._placed_badges.append(m_box)
            self._mem_hdrs = getattr(self, "_mem_hdrs", []) + [m_box]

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
        st = self.palette["compartments"].get(kind) or _EXTRA_CELL_PALETTES.get(kind, self.palette["compartments"]["t_cell"])
        ms = self.palette["compartments"]["membrane"]
        mt = membrane_thickness
        c_fs = self._px(6.4)
        self._layers["layer-compartments"].append(
            f'<g id="cell-{cid}">'
            f'<rect id="cell-membrane-{cid}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="22" '
            f'fill="{ms["fill"]}" stroke="{ms["stroke"]}" stroke-width="1.6"/>'
            f'<rect id="cell-cyto-{cid}" x="{x + mt:.1f}" y="{y + mt:.1f}" width="{w - 2 * mt:.1f}" height="{h - 2 * mt:.1f}" rx="15" '
            f'fill="{st["fill"]}" stroke="{st["stroke"]}" stroke-width="1.2"/>'
            f'<text id="lbl-cell-{cid}" x="{x + mt + 12:.1f}" y="{y + mt + c_fs + 6:.1f}" font-size="{c_fs:.1f}" font-weight="700" fill="{st["title_color"]}">{_format_bio_svg_text(label, c_fs)}</text>'
            f'</g>'
        )
        hdr_box = (x + mt + 10.0, y + mt + 4.0, _estimate_text_px(label, c_fs) * 1.12 + 12.0, c_fs * 1.45)
        self._placed_badges.append(hdr_box)
        self.compartments[cid] = {"id": cid, "label": label, "kind": kind, "bbox": [x, y, w, h], "is_cell": True, "header_bbox": hdr_box}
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
            parts.append(f'<text id="lbl-org-{oid}" x="{x + 18:.1f}" y="{y + o_fs + 10:.1f}" font-size="{o_fs:.1f}" font-weight="700" fill="{st["title_color"]}">{_format_bio_svg_text(label, o_fs)}</text>')
        elif kind == "nucleus":
            parts.append(f'<rect id="org-outer-{oid}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="20" fill="{st["fill"]}" stroke="{st["stroke"]}" stroke-width="2.0" stroke-dasharray="12,5"/>')
            parts.append(f'<rect x="{x + 5:.1f}" y="{y + 5:.1f}" width="{w - 10:.1f}" height="{h - 10:.1f}" rx="16" fill="none" stroke="{st["stroke"]}" stroke-width="1.0" opacity="0.65"/>')
            parts.append(f'<text id="lbl-org-{oid}" x="{x + 16:.1f}" y="{y + o_fs + 9:.1f}" font-size="{o_fs:.1f}" font-weight="700" fill="{st["title_color"]}">{_format_bio_svg_text(label, o_fs)}</text>')
        else:
            parts.append(f'<rect id="org-outer-{oid}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="16" fill="{st["fill"]}" stroke="{st["stroke"]}" stroke-width="1.6"/>')
            parts.append(f'<text id="lbl-org-{oid}" x="{x + 14:.1f}" y="{y + o_fs + 8:.1f}" font-size="{o_fs:.1f}" font-weight="700" fill="{st["title_color"]}">{_format_bio_svg_text(label, o_fs)}</text>')
        self._layers["layer-organelles"].append(f'<g id="org-{oid}">{"".join(parts)}</g>')
        hdr_box = (x + 12.0, y + 4.0, _estimate_text_px(label, o_fs) * 1.12 + 12.0, o_fs * 1.45)
        self._placed_badges.append(hdr_box)
        self.compartments[oid] = {"id": oid, "label": label, "kind": kind, "bbox": [x, y, w, h], "is_organelle": True, "header_bbox": hdr_box}
        top_pad = o_fs + 16.0
        return (x + 10, y + top_pad, max(20.0, w - 20), max(20.0, h - top_pad - 8.0))

    @staticmethod
    def _is_inner_leaflet(kind: str, label: str, sublabel: Optional[str] = None) -> bool:
        return (kind in ("peripheral", "inner_leaflet", "lipid_anchored")) or bool(
            re.search(r"inner\s+leaflet|myristoyl|palmitoyl|cytosolic\s+face|\bperipheral\b", f"{label} {sublabel or ''}", re.I)
        )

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
        s_col = _extra.get("stroke") or st["stroke"]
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
        elif fill and fill.startswith("#") and len(fill) == 7:
            t_col = _best_text_color(f_col)
            if f_col in ("#F1F5F9", "#F8FAFC") and s_col == "#64748B":
                self._used_unmeasured = True
        elif self._has_log2fc_context and kind in ("receptor", "rtk", "gpcr", "channel", "peripheral", "inner_leaflet"):
            f_col = "#F1F5F9"
            s_col = _extra.get("stroke") or "#64748B"
            t_col = "#0F172A"
            self._used_unmeasured = True

        r_fs = self._px(6.2)
        sub_fs = self._px(6.0)
        eff_sub = _enrich_quant_sublabel(label, sublabel, log2fc=log2fc, is_na=is_na)
        r_max_w = float(_extra["max_w"]) if _extra.get("max_w") is not None else max(215.0, r_fs * 14.0)
        bw, bh, lines, sublines = auto_wrap_box(
            label,
            min_w=max(96.0, r_fs * 6.5) if orientation == "vertical" else max(88.0, r_fs * 5.8),
            max_w=r_max_w,
            font_size=r_fs,
            sublabel=eff_sub,
            sub_font_size=sub_fs,
            pad_x=36.0,
        )
        bw = w if (w is not None and w >= bw * 0.98) else max(bw, w or 0.0)
        bh = h if (h is not None and h >= bh * 0.95) else max(bh, h or (46.0 if orientation == "vertical" else 40.0))
        if orientation == "horizontal":
            bw = max(bw, 60.0)
        is_inner = self._is_inner_leaflet(kind, label, sublabel)
        x = cx - bw / 2.0
        extra = ""
        if is_inner and orientation == "vertical":
            y = cy + 8.0
            cy_box = y + bh / 2.0
            extra = f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{cx:.1f}" y2="{y:.1f}" stroke="{s_col}" stroke-width="2.0"/>'
        else:
            y, cy_box = cy - bh / 2.0, cy
            if kind == "rtk":
                extra = f'<line x1="{cx:.1f}" y1="{y + 3:.1f}" x2="{cx:.1f}" y2="{y + bh - 3:.1f}" stroke="{s_col}" stroke-width="1.0" opacity="0.35"/>'
            elif kind == "channel":
                extra = f'<rect x="{cx - 4:.1f}" y="{y:.1f}" width="8" height="{bh:.1f}" fill="#FFFFFF" opacity="0.45"/>'
        if is_na:
            extra += self._na_text_bg(cx, cy_box, bw, bh, lines, r_fs, sublines, sub_fs)
        lof_xml = ""
        if lof:
            self._used_lof = True
            lof_xml = self._lof_badge(rid, x + bw - 3.0, y + 3.0)

        txt_xml = self._render_centered_lines(
            f"lbl-{rid}", lines, cx, cy_box, r_fs, t_col, bold=True, sublines=sublines, sub_font_size=sub_fs, halo=bool(is_na),
        )
        self._layers["layer-nodes"].append(
            f'<g id="node-{rid}">'
            f'<rect id="box-{rid}" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="10" '
            f'fill="{f_col}" stroke="{s_col}" stroke-width="2.0"{dash_attr}/>'
            f'{extra}{txt_xml}{lof_xml}</g>'
        )
        ent_rec: Dict[str, Any] = {
            "id": rid, "label": label, "kind": f"receptor:{kind}",
            "aliases": list(aliases or []), "log2fc": log2fc, "is_na": is_na, "lof": lof,
            "bbox": [round(x, 1), round(y, 1), round(bw, 1), round(bh, 1)],
            "center": [round(cx, 1), round(cy_box, 1)],
            "source_ref": source_ref,
        }
        if is_inner and orientation == "vertical":
            ent_rec["dock"] = "inner_leaflet"
        self.entities[rid] = ent_rec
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
        """Emit tight slim translucent per-line text backdrops so NA diagonal stripes stay boldly visible."""
        line_h = font_size * 1.24
        sub_h = sub_font_size * 1.24
        total_h = len(lines) * line_h + len(sublines) * sub_h
        base_y = cy - total_h / 2.0 + line_h * 0.72
        pills: List[str] = []
        for ln in lines:
            lw = _estimate_text_px(ln, font_size) * 0.92
            rw = max(14.0, min(bw - 26.0, bw * 0.74, lw + 6.0))
            rh = max(9.5, min(font_size * 1.04, bh * 0.40))
            ly = (base_y - font_size * 0.34) - rh * 0.5
            pills.append(
                f'<rect x="{cx - rw / 2.0:.1f}" y="{ly:.1f}" width="{rw:.1f}" height="{rh:.1f}" '
                f'rx="3" fill="#FFFFFF" fill-opacity="0.78"/>'
            )
            base_y += line_h
        for sl in sublines:
            sw = _estimate_text_px(sl, sub_font_size) * 0.92
            rw = max(12.0, min(bw - 30.0, bw * 0.56, sw + 6.0))
            rh = max(8.5, min(sub_font_size * 1.02, bh * 0.32))
            ly = (base_y - sub_font_size * 0.34) - rh * 0.5
            pills.append(
                f'<rect x="{cx - rw / 2.0:.1f}" y="{ly:.1f}" width="{rw:.1f}" height="{rh:.1f}" '
                f'rx="3" fill="#FFFFFF" fill-opacity="0.78"/>'
            )
            base_y += sub_h
        return "".join(pills)

    @staticmethod
    def _flat_inline_tspans(raw_text: str, attrs: str) -> str:
        plain, runs = _tokenize_bio_text(raw_text)
        if not runs:
            return f"<tspan{attrs}>{_xml_escape(plain)}</tspan>"
        sub_attrs = re.sub(r'\s+font-size="[^"]*"', "", attrs)
        out: List[str] = []
        for txt, shift in runs:
            if not txt:
                continue
            if shift:
                out.append(f'<tspan{sub_attrs} baseline-shift="{shift}" font-size="84%">{_xml_escape(txt)}</tspan>')
            else:
                out.append(f"<tspan{attrs}>{_xml_escape(txt)}</tspan>")
        return "".join(out)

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
        all_pure_gene = bool(italic and lines and all(_is_gene_sym_seq(ln) and not _HAS_NUM_FC_RE.search(ln) for ln in lines))
        st_attr = ' font-style="italic"' if all_pure_gene else ""
        wt_attr = ' font-weight="700"' if bold else ' font-weight="600"'
        tspans = []
        p_attrs = f' fill="{color}"'
        s_attrs = f' font-size="{sub_fs:.1f}" font-style="normal" font-weight="400" fill="{color}" opacity="0.88"'
        for li, ln in enumerate(lines):
            if italic and not all_pure_gene:
                if _is_gene_sym_seq(ln) and not _HAS_NUM_FC_RE.search(ln):
                    tspans.append(_format_svg_line_tspans(ln, font_size, cx, cur_y, f' fill="{color}" font-style="italic"'))
                else:
                    m_g = _MIXED_GENE_LINE_RE.match(ln) if li == 0 else None
                    if m_g and _is_gene_sym_seq(m_g.group(1)):
                        g_part, r_part = m_g.group(1), m_g.group(2)
                        tspans.append(
                            _format_svg_line_tspans(g_part, font_size, cx, cur_y, f' fill="{color}" font-style="italic"')
                            + self._flat_inline_tspans(r_part, f' fill="{color}" font-style="normal"')
                        )
                    else:
                        tspans.append(_format_svg_line_tspans(ln, font_size, cx, cur_y, f' fill="{color}" font-style="normal"'))
            else:
                tspans.append(_format_svg_line_tspans(ln, font_size, cx, cur_y, p_attrs))
            cur_y += line_h
        for sl in sublines:
            tspans.append(_format_svg_line_tspans(sl, sub_fs, cx, cur_y, s_attrs))
            cur_y += sub_h
        return f'<text id="{tid}" text-anchor="middle" font-size="{font_size:.1f}"{st_attr}{wt_attr} fill="{color}">{"".join(tspans)}</text>'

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
        max_w: Optional[float] = None,
    ) -> str:
        st = self.palette["okabe_ito_nodes"].get(kind, self.palette["okabe_ito_nodes"]["protein"])
        if kind == "process":
            f_col = fill or "#E2E8F0"
            s_col = stroke or "#475569"
        elif kind == "cell":
            f_col = fill or "#FEF3C7"
            s_col = stroke or "#B45309"
        elif kind == "ligand":
            f_col = fill or "#E8F5E9"
            s_col = stroke or "#2E7D32"
        elif kind == "metabolite" and (self._used_rdbu or self._has_log2fc_context):
            f_col = fill or "#F0FDF4"
            s_col = stroke or "#0D9488"
        elif (
            self._has_log2fc_context
            and not is_na
            and log2fc is None
            and not fill
            and kind in ("protein", "kinase", "tf", "receptor", "rtk", "gpcr", "channel", "enzyme")
        ):
            f_col = "#F1F5F9"
            s_col = stroke or "#64748B"
        else:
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
            if f_col.startswith("#") and len(f_col) == 7:
                t_col = _best_text_color(f_col)
                if f_col in ("#F1F5F9", "#F8FAFC") and s_col == "#64748B":
                    self._used_unmeasured = True
            self._used_node_kinds.add(kind)

        n_fs = max(self._px(6.2), float(font_size)) if font_size is not None else self._px(6.8)
        sub_fs = max(self._px(6.0), round(n_fs * 0.86, 1)) if max_w is not None else max(self._px(6.1), round(n_fs * 0.86, 1))
        # Convert accidental markdown *Gene* into true SVG italic gene label (no literal asterisks!)
        is_gene = (kind == "gene")
        if isinstance(label, str) and len(label) > 2 and label.startswith("*") and label.endswith("*") and label.count("*") == 2:
            label = label[1:-1].strip()
            is_gene = True
        eff_sub = _enrich_quant_sublabel(label, sublabel, log2fc=log2fc, is_na=is_na)
        pad_x_node = 48.0 if kind in _PILL_NODE_KINDS else 36.0
        eff_max_w = float(max_w) if max_w is not None else max(240.0, n_fs * 15.2)
        bw, bh, lines, sublines = auto_wrap_box(
            label,
            min_w=max(92.0, n_fs * 6.0),
            max_w=eff_max_w,
            font_size=n_fs,
            sublabel=eff_sub,
            sub_font_size=sub_fs,
            pad_x=pad_x_node,
        )
        bw = max(bw, w) if w is not None else bw
        bh = max(bh, h) if h is not None else bh
        x, y = cx - bw / 2.0, cy - bh / 2.0
        rx = bh / 2.0 if kind in ("metabolite", "cytokine", "ligand") else (min(18.0, bh / 2.0) if kind == "process" else (min(14.0, bh / 2.5) if kind == "cell" else (12.0 if kind == "complex" else 8.0)))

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
        pw = max(42.0, _estimate_text_px(promoter, p_fs) + 18.0) if promoter else 0.0
        fc_tok = ""
        if log2fc is not None and not _HAS_NUM_FC_RE.search(str(gene_label or "")):
            fv = float(log2fc)
            fc_tok = "0.00" if abs(fv) < 1e-9 else f"{fv:+.2f}"
        gw_t = _estimate_text_px(gene_label, g_fs) + (_estimate_text_px(f" {fc_tok}", g_fs * 0.84) if fc_tok else 0.0)
        pill_w = max(52.0, gw_t + 26.0) if log2fc is not None else 0.0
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
            parts.append(f'<text x="{px + pw / 2.0:.1f}" y="{dna_y + p_fs * 0.34:.1f}" text-anchor="middle" font-size="{p_fs:.1f}" font-weight="700" fill="#78350F">{_format_bio_svg_text(promoter, p_fs)}</text>')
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
            if fc_tok:
                g_inner = self._flat_inline_tspans(gene_label, f' fill="{t_col}" font-style="italic"')
                fc_span = f'<tspan font-style="normal" font-weight="600" font-size="84%" fill="{t_col}" opacity="0.90"> {_xml_escape(fc_tok)}</tspan>'
                parts.append(
                    f'<text id="lbl-{gid}" x="{pill_x + pill_w / 2.0:.1f}" y="{gene_cy + g_fs * 0.36:.1f}" text-anchor="middle" '
                    f'font-size="{g_fs:.1f}" font-weight="700" fill="{t_col}">{g_inner}{fc_span}</text>'
                )
            else:
                parts.append(
                    f'<text id="lbl-{gid}" x="{pill_x + pill_w / 2.0:.1f}" y="{gene_cy + g_fs * 0.36:.1f}" text-anchor="middle" '
                    f'font-size="{g_fs:.1f}" font-style="italic" font-weight="700" fill="{t_col}">{_format_bio_svg_text(gene_label, g_fs)}</text>'
                )
        else:
            parts.append(
                f'<text id="lbl-{gid}" x="{tss_x + 34:.1f}" y="{gene_cy + g_fs * 0.36:.1f}" font-size="{g_fs:.1f}" font-style="italic" font-weight="700" fill="#0F172A">{_format_bio_svg_text(gene_label, g_fs)}</text>'
            )
        self._layers["layer-nodes"].append(f'<g id="dna-{gid}">{"".join(parts)}</g>')
        top_y, bot_y = dna_y - up_ext, dna_y + dn_ext
        tss_ax = (tss_x + 31.0 + pill_w * 0.5) if log2fc is not None else (tss_x + 34.0 + gw_t * 0.5)
        ent_rec: Dict[str, Any] = {
            "id": gid, "label": gene_label, "kind": "dna_tss", "species": species, "log2fc": log2fc,
            "bbox": [round(x0, 1), round(top_y, 1), round(w, 1), round(bot_y - top_y, 1)],
            "center": [round(cx, 1), round(cy, 1)],
            "tss_anchor": [round(min(x1 - 4.0, max(tss_x + 6.0, tss_ax)), 1), round(top_y, 1)],
            "source_ref": source_ref,
        }
        if prom_anchor is not None:
            ent_rec["promoter_anchor"] = prom_anchor
        self.entities[gid] = ent_rec
        return gid

    # ---- Primitive 8: Metabolic Cofactor Tangent Arc (e.g., NADPH -> NADP+) ----
    def _score_cofactor_cand(
        self, cx: float, cy: float, from_label: str, to_label: str, side: str, radius: float,
        orig_cy: Optional[float] = None,
    ) -> int:
        import _auto_pathway as _ap
        return _ap._score_cofactor_cand(self, cx, cy, from_label, to_label, side, radius, orig_cy=orig_cy)

    def add_cofactor_arc(self, cid: str, cx: float, cy: float, from_label: str, to_label: str, side: str = "right", radius: float = 28.0) -> str:
        import _auto_pathway as _ap
        return _ap._add_cofactor_arc(self, cid, cx, cy, from_label, to_label, side=side, radius=radius)

    # ---- Primitive 9: 3-Axis Orthogonal Biological Edge + Obstacle-Avoidance + 2-Pass Badges ----
    def _queue_edge_badge(
        self, kind: str, eid: str, src_id: str, dst_id: str, edge_idx: int,
        samples: List[Tuple[float, float]], badge_text: str, total_len: float,
        arch_y: float = 0.0, sx: float = 0.0, dx: float = 0.0,
    ) -> None:
        ptm_key = next(
            (k for k in self.palette["ptm_badges"] if re.search(rf"(?:^|[\s\-/(]){re.escape(k)}(?:$|[\s),/])", badge_text)),
            None,
        )
        if ptm_key:
            self._used_ptms.add(ptm_key)
            self._used_ptm_tokens.add(badge_text.strip())
            b_st = self.palette["ptm_badges"][ptm_key]
        else:
            if badge_text.strip() == "?":
                self._used_question_badge = True
            b_st = {"fill": "#FFFFFF", "stroke": "#94A3B8", "text": "#334155"}
        badge_fs = self._px(6.1)
        bw = round(max(badge_fs * 2.0, _estimate_text_px(badge_text, badge_fs) * 1.06 + 14.0), 1)
        bh = round(badge_fs * 1.62, 1)
        self._pending_badges.append({
            "kind": kind, "eid": eid, "src_id": src_id, "dst_id": dst_id,
            "edge_idx": edge_idx, "samples": samples, "total_len": total_len,
            "arch_y": arch_y, "sx": sx, "dx": dx,
            "text": badge_text, "style": b_st, "fs": badge_fs, "bw": bw, "bh": bh,
        })

    def finalize_badges(self) -> None:
        """Resolve all deferred edge/arch badges globally against every entity, edge, header, panel, and legend."""
        if not self._pending_badges:
            return
        import _auto_pathway as _ap
        _ap._resolve_canvas_badges(self)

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
        eff_pol = polarity if polarity in self.palette["edge_polarities"] else "activation"
        eff_dir = directness if directness in self.palette["edge_directness"] else "direct"
        pol_cfg = self.palette["edge_polarities"][eff_pol]
        dir_cfg = self.palette["edge_directness"][eff_dir]

        # Translocation MUST NEVER be dashed!
        dasharray = None if eff_pol == "translocation" else _DIR_DASH.get(eff_dir, dir_cfg["dasharray"])
        vis_dir = "direct" if dasharray is None else eff_dir
        self._used_polarities.add(eff_pol)
        self._used_directness.add(vis_dir)
        self._used_edge_pairs.add((eff_pol, vis_dir))

        import _auto_pathway as _ap
        d_str, samples = _ap._route_edge_geometry(self, src_id, dst_id, pol_cfg, curve, waypoints)

        eid = edge_id or f"edge-{src_id}-to-{dst_id}-{len(self.edges) + 1}"
        sw = "2.6" if self.width >= 1500 else "2.2"
        attrs = [
            f'id="{eid}"',
            f'd="{d_str}"',
            'fill="none"',
            f'stroke="{pol_cfg["color"]}"',
            f'stroke-width="{sw}"',
            'stroke-linecap="round"',
            'stroke-linejoin="round"',
        ]
        if dasharray:
            attrs.append(f'stroke-dasharray="{dasharray}"')
        if pol_cfg.get("marker_end"):
            attrs.append(f'marker-end="url(#{pol_cfg["marker_end"]})"')
        if pol_cfg.get("marker_start"):
            attrs.append(f'marker-start="url(#{pol_cfg["marker_start"]})"')

        edge_idx = len(self._edge_samples)
        self._edge_samples.append(samples)
        self._layers["layer-edges"].append(f'<path {" ".join(attrs)}/>')

        badge_text = ptm or ("?" if dir_cfg.get("question_badge") else None) or label
        if badge_text:
            tot_len = sum(
                math.hypot(samples[i + 1][0] - samples[i][0], samples[i + 1][1] - samples[i][1])
                for i in range(len(samples) - 1)
            )
            self._queue_edge_badge("edge", eid, src_id, dst_id, edge_idx, samples, badge_text, tot_len)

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
        eff_pol = polarity if polarity in self.palette["edge_polarities"] else "activation"
        eff_dir = directness if directness in self.palette["edge_directness"] else "direct"
        pol_cfg = self.palette["edge_polarities"][eff_pol]
        dir_cfg = self.palette["edge_directness"][eff_dir]
        dasharray = None if eff_pol == "translocation" else _DIR_DASH.get(eff_dir, dir_cfg["dasharray"])
        vis_dir = "direct" if dasharray is None else eff_dir
        self._used_polarities.add(eff_pol)
        self._used_directness.add(vis_dir)
        self._used_edge_pairs.add((eff_pol, vis_dir))
        sb, db = tuple(self.entities[src_id]["bbox"]), tuple(self.entities[dst_id]["bbox"])
        sc, dc = tuple(self.entities[src_id]["center"]), tuple(self.entities[dst_id]["center"])
        other_boxes = [tuple(e["bbox"]) for eid, e in self.entities.items() if eid not in (src_id, dst_id)]

        def _pick_riser(box: Tuple[float, float, float, float], ctr: Tuple[float, float], prefer_dir: float) -> Tuple[float, Tuple[float, float], bool]:
            def _vert_clear(xv: float, y_lo: float, y_hi: float) -> bool:
                return not any((ob[0] - 6.0) <= xv <= (ob[0] + ob[2] + 6.0) and not (y_hi < ob[1] - 4.0 or y_lo > ob[1] + ob[3] + 4.0) for ob in other_boxes)
            bx, by, bw, bh = box
            if _vert_clear(ctr[0], arch_y, by - 2.0):
                return ctr[0], (ctr[0], by), True
            blockers = [ob for ob in other_boxes if ob[1] + ob[3] <= by + 4.0 and ob[1] + ob[3] >= arch_y - 4.0 and not (ob[0] + ob[2] < bx - 10.0 or ob[0] > bx + bw + 10.0)]
            r_out, l_out = max([bx + bw] + [ob[0] + ob[2] for ob in blockers]) + 14.0, min([bx] + [ob[0] for ob in blockers]) - 14.0
            order = [(r_out, (bx + bw, ctr[1])), (l_out, (bx, ctr[1]))] if prefer_dir >= 0 else [(l_out, (bx, ctr[1])), (r_out, (bx + bw, ctr[1]))]
            for rx_c, anchor_pt in order:
                if 12.0 <= rx_c <= self.width - 12.0 and _vert_clear(rx_c, arch_y, ctr[1]):
                    return rx_c, anchor_pt, False
            return ctr[0], (ctr[0], by), True

        sgn_x = 1.0 if dc[0] >= sc[0] else -1.0
        sx, p_start_raw, s_top = _pick_riser(sb, sc, sgn_x)
        dx, p_end_raw, d_top = _pick_riser(db, dc, -sgn_x)
        if d_top and self.entities[dst_id].get("lof") and dx > db[0] + db[2] - 28.0:
            dx = max(db[0] + 6.0, db[0] + db[2] - 28.0)
            p_end_raw = (dx, db[1])
        pull_e = _marker_pullback(pol_cfg, "end")
        pull_s = _marker_pullback(pol_cfg, "start")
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
        sw = "2.6" if self.width >= 1500 else "2.2"
        attrs = [f'id="{eid}"', f'd="{" ".join(segs)}"', 'fill="none"', f'stroke="{pol_cfg["color"]}"', f'stroke-width="{sw}"', 'stroke-linecap="round"', 'stroke-linejoin="round"']
        if dasharray:
            attrs.append(f'stroke-dasharray="{dasharray}"')
        if pol_cfg.get("marker_end"):
            attrs.append(f'marker-end="url(#{pol_cfg["marker_end"]})"')
        if pol_cfg.get("marker_start"):
            attrs.append(f'marker-start="url(#{pol_cfg["marker_start"]})"')
        self._layers["layer-edges"].append(f'<path {" ".join(attrs)}/>')
        arch_samples = _sample_poly_pts(poly_pts, n=64)
        edge_idx = len(self._edge_samples)
        self._edge_samples.append(arch_samples)

        badge_text = ptm or ("?" if dir_cfg.get("question_badge") else None) or label
        if badge_text:
            self._queue_edge_badge(
                "arch", eid, src_id, dst_id, edge_idx, arch_samples, badge_text, abs(dx - sx),
                arch_y=arch_y, sx=sx, dx=dx,
            )
        self.edges.append({"id": eid, "src": src_id, "dst": dst_id, "polarity": polarity, "ptm": ptm, "directness": directness, "label": label, "source_ref": source_ref})
        return eid

    # ---- Panel Frame & CSS-Scoped Editable Matplotlib Embedding ----
    def add_panel_frame(self, pid: str, title: str, x: float, y: float, w: float, h: float) -> Tuple[float, float, float, float]:
        title = _clean_human_phrase(title)
        if x > self.width * 0.4:
            panel_lim = x - 10.0
            self._panel_a_right = min(self._panel_a_right, panel_lim) if self._panel_a_right is not None else panel_lim
            self._panel_b_x = min(self._panel_b_x, x) if self._panel_b_x is not None else x
        t_fs, max_tw = self._px(6.5), max(80.0, w - 28.0)
        est_tw = _estimate_text_px(title, t_fs) * 1.10
        if est_tw > max_tw:
            t_fs = round(max(self._px(6.1), t_fs * (max_tw / max(1.0, est_tw))), 1)
            est_tw = _estimate_text_px(title, t_fs) * 1.10
        t_lines = _wrap_plain_lines(title, t_fs, max(80.0, max_tw / 1.10)) if est_tw > max_tw else [title]
        lh = round(t_fs * 1.25, 1)
        if len(t_lines) == 1:
            t_xml = f'<text id="lbl-panel-{pid}" x="{x + 14:.1f}" y="{y + t_fs + 9:.1f}" font-size="{t_fs:.1f}" font-weight="700" fill="#0F172A">{_format_bio_svg_text(t_lines[0], t_fs)}</text>'
        else:
            tsp = "".join(_format_svg_line_tspans(ln, t_fs, x + 14.0, y + t_fs + 9.0 + i * lh) for i, ln in enumerate(t_lines))
            t_xml = f'<text id="lbl-panel-{pid}" font-size="{t_fs:.1f}" font-weight="700" fill="#0F172A">{tsp}</text>'
        self._layers["layer-panels"].append(
            f'<g id="panel-frame-{pid}"><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="10" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.4"/>{t_xml}</g>'
        )
        self._placed_badges.append((x - 4.0, y, w + 8.0, h))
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
            self._panel_b_x = min(self._panel_b_x, x) if self._panel_b_x is not None else x
        want_px, is_raw_str = self._px(6.1), isinstance(fig_or_svg, str)
        if is_raw_str:
            raw_svg = fig_or_svg
        else:
            import matplotlib as mpl
            mpl.rcParams["svg.fonttype"] = "none"
            mpl.rcParams["pdf.fonttype"] = 42
            mpl.rcParams["axes.unicode_minus"] = False
            _mpl_fb = [
                "Liberation Sans", "Arial", "DejaVu Sans", "Noto Sans CJK SC", "Noto Sans CJK JP",
                "Noto Sans SC", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei", "Droid Sans Fallback",
                "Microsoft YaHei", "SimHei",
            ]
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

            def _is_barh_axes(ax_i: Any) -> bool:
                if ax_i.images or ax_i.collections:
                    return False
                rects = [p for p in ax_i.patches if isinstance(p, mpl.patches.Rectangle) and abs(p.get_width()) > 1e-9 and abs(p.get_height()) > 1e-9]
                if len(rects) < 2:
                    return False
                if all(abs(p.get_y()) < 1e-6 or abs(p.get_y() + p.get_height()) < 1e-6 for p in rects):
                    return False
                hs = {round(abs(p.get_height()), 3) for p in rects}
                anchored_x = all(abs(p.get_x()) < 1e-6 or abs(p.get_x() + p.get_width()) < 1e-6 for p in rects)
                return len(hs) <= 2 and anchored_x

            min_artist_pt, new_fw, new_fh = 11.5, max(4.3, min(5.4, w / 96.0)), max(3.6, min(6.2, h / 104.0))
            try:
                fig_or_svg.set_size_inches(new_fw, new_fh)
                eff_s_est = min(w / (new_fw * 72.0), h / (new_fh * 72.0)) * 0.78
                min_artist_pt = min(19.0, max(11.5, self._px(6.35) / max(0.2, eff_s_est)))
                for ax in fig_or_svg.axes:
                    if ax.texts and _is_barh_axes(ax):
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
        import _auto_pathway as _ap
        return _ap._build_canvas_legend(
            self, x=x, y=y, w=w, h=h, include_rdbu=include_rdbu, include_na=include_na, extra_items=extra_items,
        )

    def raw(self, layer: str, xml_snippet: str) -> None:
        if layer not in self._layers:
            raise ValueError(f"Unknown layer {layer!r}; choose from {self.LAYERS}")
        self._layers[layer].append(xml_snippet)

    def to_svg(self) -> str:
        self.finalize_badges()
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

from _auto_pathway import (  # noqa: E402, F401
    AutoPathway,
    _EXTRA_CELL_PALETTES,
    _clean_human_phrase,
    _format_bio_svg_text,
    _format_plain_sci_text,
    _format_svg_line_tspans,
    _tokenize_bio_text,
)
