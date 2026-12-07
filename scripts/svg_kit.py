"""Publication-grade stateless SVG primitives and Matplotlib embedding helpers."""

from __future__ import annotations

import html
import io
import json
import math
import os
import re
import tempfile
from typing import NamedTuple

os.environ["MPLBACKEND"] = "Agg"

FONT_SANS = (
    "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', "
    "'Noto Sans CJK SC', 'Source Han Sans SC', 'WenQuanYi Micro Hei', "
    "'WenQuanYi Zen Hei', 'Noto Sans SC', 'Microsoft YaHei', sans-serif"
)
FONT_MONO = "Consolas, monospace"

_RDBU_STOPS = (
    "2166AC", "4393C3", "92C5DE", "D1E5F0", "F7F7F7",
    "FDDBC7", "F4A582", "D6604D", "B2182B",
)

_GRAD_SPECS = (
    ("protein", "#EFF6FF", "#DBEAFE"),
    ("kinase", "#EEF2FF", "#E0E7FF"),
    ("enzyme", "#ECFDFA", "#CCFBF1"),
    ("tf", "#FFF7ED", "#FFEDD5"),
    ("gene", "#FEFCE8", "#FEF08A"),
    ("metabolite", "#F0F9FF", "#E0F2FE"),
    ("drug", "#FFF1F2", "#FFE4E6"),
    ("complex", "#F5F3FF", "#EDE9FE"),
    ("cytokine", "#FDF2F8", "#FCE7F3"),
    ("process", "#F8FAFC", "#E2E8F0"),
    ("mito", "#FDF4F4", "#F8E5E5"),
    ("nuc", "#F5F6FC", "#E8ECF8"),
)
_GRAD_DARK_STOP = {f"grad-{name}": bottom for name, _, bottom in _GRAD_SPECS}

_KIND_TO_GRAD = {
    "protein": "grad-protein",
    "phosphatase": "grad-protein",
    "adapter": "grad-protein",
    "scaffold": "grad-protein",
    "receptor": "grad-complex",
    "kinase": "grad-kinase",
    "enzyme": "grad-enzyme",
    "tf": "grad-tf",
    "gene": "grad-gene",
    "promoter": "grad-gene",
    "mrna": "grad-gene",
    "dna": "grad-gene",
    "metabolite": "grad-metabolite",
    "ion": "grad-metabolite",
    "lipid": "grad-metabolite",
    "cofactor": "grad-metabolite",
    "drug": "grad-drug",
    "inhibitor": "grad-drug",
    "agonist": "grad-drug",
    "compound": "grad-drug",
    "complex": "grad-complex",
    "family": "grad-complex",
    "cytokine": "grad-cytokine",
    "ligand": "grad-cytokine",
    "hormone": "grad-cytokine",
    "chemokine": "grad-cytokine",
    "process": "grad-process",
    "phenotype": "grad-process",
    "outcome": "grad-process",
    "pathway": "grad-process",
    "cell": "grad-process",
}

_KIND_STROKES = {
    "protein": "#334155",
    "phosphatase": "#334155",
    "adapter": "#334155",
    "scaffold": "#334155",
    "kinase": "#3730A3",
    "enzyme": "#0F766E",
    "tf": "#C2410C",
    "gene": "#A16207",
    "promoter": "#A16207",
    "mrna": "#A16207",
    "dna": "#A16207",
    "metabolite": "#0369A1",
    "ion": "#0369A1",
    "lipid": "#0369A1",
    "cofactor": "#0369A1",
    "drug": "#BE123C",
    "inhibitor": "#BE123C",
    "agonist": "#BE123C",
    "compound": "#BE123C",
    "complex": "#6D28D9",
    "family": "#6D28D9",
    "receptor": "#6D28D9",
    "cytokine": "#BE185D",
    "ligand": "#BE185D",
    "hormone": "#BE185D",
    "chemokine": "#BE185D",
    "process": "#475569",
    "phenotype": "#475569",
    "outcome": "#475569",
    "pathway": "#475569",
    "cell": "#475569",
}

PALETTE = {
    "compartments": {
        "extracellular": "#F8FAFC",
        "cytosol": "#F4F7FA",
        "nucleus": "#F1F3FA",
        "mito": "#FAF2F2",
        "membrane": "#FDF6E3",
        "ecm": "#F8FAFC",
        "matrix": "#FAF5F5",
        "golgi": "#FEFCE8",
        "er": "#F0FDF4",
        "cell": "#F8FAFC",
        "generic": "#F8FAFC",
    },
    "nodes": {
        "protein": "#DCEBFA",
        "enzyme": "#D8F0EA",
        "receptor": "#E8E2F8",
        "tf": "#FBE5D6",
        "metabolite": "#E0F2FE",
        "kinase": "#E0E7FF",
        "gene": "#FEF08A",
        "drug": "#FFE4E6",
        "complex": "#EDE9FE",
        "cytokine": "#FCE7F3",
        "process": "#E2E8F0",
    },
    "edges": {
        "activation": "#1E293B",
        "inhibition": "#B91C1C",
        "catalysis": "#0F766E",
        "conversion": "#0F766E",
        "reversible": "#0F766E",
        "binding": "#3730A3",
        "recruitment": "#6D28D9",
        "translocation": "#0369A1",
        "cleavage": "#B45309",
        "unspecified": "#64748B",
    },
    "okabe_ito": (
        "#0072B2", "#D55E00", "#009E73", "#CC79A7",
        "#E69F00", "#56B4E9", "#64748B",
    ),
}

_DATA_KEYS = frozenset({
    "case_id", "title", "subtitle", "lang",
    "default_source_ref", "quant_label", "quant_vlim", "source_refs",
})
_PROMOTER_SKIP = frozenset({"val", "value", "adj", "min", "max", "id", "ref"})

_POL_STYLE = {
    "activation": ("#1E293B", "url(#mk-act)", ""),
    "inhibition": ("#B91C1C", "url(#mk-inh)", ""),
    "catalysis": ("#0F766E", "url(#mk-cat)", ""),
    "conversion": ("#0F766E", "url(#mk-conv)", ""),
    "reversible": ("#0F766E", "url(#mk-rev-e)", "url(#mk-rev-s)"),
    "binding": ("#3730A3", "url(#mk-bind)", ""),
    "recruitment": ("#6D28D9", "url(#mk-rec)", ""),
    "translocation": ("#0369A1", "url(#mk-trans)", ""),
    "cleavage": ("#B45309", "url(#mk-cleave)", ""),
    "unspecified": ("#64748B", "", ""),
}
_MARKER_TO_POL = {
    "mk-act": "activation",
    "mk-inh": "inhibition",
    "mk-cat": "catalysis",
    "mk-conv": "conversion",
    "mk-rev-e": "reversible",
    "mk-trans": "translocation",
    "mk-bind": "binding",
    "mk-rec": "recruitment",
    "mk-cleave": "cleavage",
}
_POL_LABELS = {
    "activation": ("activation", "激活"),
    "inhibition": ("inhibition", "抑制"),
    "catalysis": ("catalysis", "催化"),
    "conversion": ("conversion", "转化"),
    "reversible": ("reversible", "可逆"),
    "binding": ("binding", "结合"),
    "recruitment": ("recruitment", "招募"),
    "translocation": ("translocation", "转运"),
    "cleavage": ("cleavage", "剪切"),
    "unspecified": ("unspecified", "未定"),
}
_KIND_LABELS = {
    "protein": ("Protein", "蛋白"),
    "kinase": ("Kinase", "激酶"),
    "enzyme": ("Enzyme", "酶"),
    "tf": ("Transcription factor", "转录因子"),
    "gene": ("Gene / locus", "基因"),
    "metabolite": ("Metabolite / ion", "代谢物"),
    "drug": ("Drug / inhibitor", "药物/抑制剂"),
    "complex": ("Complex", "复合物"),
    "cytokine": ("Cytokine / ligand", "配体"),
    "process": ("Process / outcome", "生物学过程"),
    "receptor": ("Receptor", "受体"),
    "transporter": ("Transporter", "转运蛋白"),
}

_MC = 0
_MEMB_C = 0
_LEG_C = 0
_AUTO_LEG_C = 0


class EdgeGeom(NamedTuple):
    """Docked path geometry and midpoint for a biological edge."""

    sx: float
    sy: float
    ex: float
    ey: float
    mx: float
    my: float
    d: str


def _resolve_color(color):
    """Map url(#grad-*) fills to their darker stop color for WCAG contrast math."""
    text = str(color or "").strip()
    grad_match = re.match(r"^url\(\s*['\"]?#([^)'\"\s]+)['\"]?\s*\)$", text)
    if grad_match:
        return _GRAD_DARK_STOP.get(grad_match.group(1), "#F1F5F9")
    return text


def _hex_rgb(color):
    resolved = _resolve_color(color)
    raw = str(resolved).strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) == 6:
        try:
            val = int(raw, 16)
            return (val >> 16) & 255, (val >> 8) & 255, val & 255
        except ValueError:
            pass
    return 241, 245, 249


def _luminance(color):
    return sum(
        weight * (ch / 3294.6 if ch < 11 else ((ch / 255.0 + 0.055) / 1.055) ** 2.4)
        for weight, ch in zip((0.2126, 0.7152, 0.0722), _hex_rgb(color))
    )


def contrast_ratio(fg, bg):
    """Compute WCAG 2.1 contrast ratio between foreground and background colors."""
    l1, l2 = _luminance(fg), _luminance(bg)
    return round((max(l1, l2) + 0.05) / (min(l1, l2) + 0.05), 4)


def text_on(bg):
    """Choose WCAG-compliant text ink (#FFFFFF or #0F172A) on a solid or gradient fill."""
    return "#FFFFFF" if _luminance(bg) <= 0.20 else "#0F172A"


def esc(s):
    """XML-escape text and attribute values."""
    return html.escape(str(s), quote=True)


def _hex(color):
    text = str(color).strip()
    if text.startswith(("url(", "#")):
        return esc(text)
    return esc(f"#{text}")


def _text_w(txt, fs):
    plain = re.sub(r"<[^>]+>|\^|[{}]", "", str(txt))
    return sum(fs * (1.02 if ord(ch) > 127 else 0.54) for ch in plain)


def _rect(
    x, y, w, h, fill, stroke=None, sw=1.2, rx=0, extra="",
    op=None, fop=None, dash=None, halo=False,
):
    st = f' stroke="{esc(stroke)}" stroke-width="{sw:g}"' if stroke else ""
    rd = f' rx="{rx:.1f}"' if rx else ""
    parts = [extra]
    if halo:
        parts.append(' data-halo="1"')
    if op is not None:
        parts.append(f' opacity="{op:g}"')
    if fop is not None:
        parts.append(f' fill-opacity="{fop:g}"')
    if dash:
        parts.append(f' stroke-dasharray="{dash}"')
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"'
        f'{rd} fill="{esc(fill)}"{st}{"".join(parts)}/>'
    )


def _rounded_rect_path(x, y, w, h, rx=8.0):
    r = max(0.0, min(float(rx), w / 2.0, h / 2.0))
    if r <= 0.1:
        return f"M{x:.1f},{y:.1f}H{x + w:.1f}V{y + h:.1f}H{x:.1f}Z"
    return (
        f"M{x + r:.1f},{y:.1f}H{x + w - r:.1f}"
        f"A{r:.1f},{r:.1f} 0 0 1 {x + w:.1f},{y + r:.1f}"
        f"V{y + h - r:.1f}"
        f"A{r:.1f},{r:.1f} 0 0 1 {x + w - r:.1f},{y + h:.1f}"
        f"H{x + r:.1f}"
        f"A{r:.1f},{r:.1f} 0 0 1 {x:.1f},{y + h - r:.1f}"
        f"V{y + r:.1f}"
        f"A{r:.1f},{r:.1f} 0 0 1 {x + r:.1f},{y:.1f}Z"
    )


def _txt(x, y, inner, fs=11, fill="#0F172A", anchor="middle", weight=None, italic=False):
    anc = f' text-anchor="{anchor}"' if anchor else ""
    wt = f' font-weight="{weight}"' if weight else ""
    it = ' font-style="italic"' if italic else ""
    return f'<text x="{x:.1f}" y="{y:.1f}"{anc} font-size="{fs:g}"{wt}{it} fill="{esc(fill)}">{inner}</text>'


def _safe_id(raw):
    clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(raw or "").strip())
    return clean if (clean and (clean[0].isalpha() or clean[0] == "_")) else f"x_{clean}"


def _comp_tag(cid, kind, label, sr):
    clean_lbl = re.sub(r"\s+", " ", str(label or "")).strip()
    ca = (
        f' id="comp-{esc(_safe_id(cid))}" data-compartment-id="{esc(cid)}" '
        f'data-kind="{esc(kind)}" data-label="{esc(clean_lbl)}"'
        if cid else ""
    )
    return ca + (f' data-source-ref="{esc(sr)}"' if sr else "")


def rdbu_r(v, vlim=3.5):
    """Map quantitative scalar onto diverging ColorBrewer RdBu_r ramp."""
    if v is None or isinstance(v, bool) or type(v).__name__ == "bool_":
        return "url(#pat-na-hatch)"
    try:
        num = float(str(v).strip().replace("\u2212", "-"))
        lim = abs(float(vlim)) or 1.0
    except (TypeError, ValueError):
        return "url(#pat-na-hatch)"
    if not (math.isfinite(num) and math.isfinite(lim)):
        return "url(#pat-na-hatch)"
    pos = (max(-1.0, min(1.0, num / lim)) + 1.0) * 4.0
    idx = min(7, int(pos))
    frac = pos - idx
    r, g, b = (
        round(a + (b - a) * frac)
        for a, b in zip(_hex_rgb(_RDBU_STOPS[idx]), _hex_rgb(_RDBU_STOPS[idx + 1]))
    )
    return f"#{r:02X}{g:02X}{b:02X}"


def marker(mid, kind="act", color="#1E293B"):
    """Build an SVG <marker> definition for biological edge polarity heads."""
    if not isinstance(mid, str) or not re.fullmatch(r"[A-Za-z_][\w.-]*", mid.strip()):
        raise ValueError(
            f"marker(mid, ...) requires a valid SVG id string for <defs>, got {mid!r}; "
            "attach url(#mk-cat) via marker-end on a <path> instead."
        )
    mid = mid.strip()
    col = _hex(color)
    table = {
        "inh": (f'<path d="M3,1V11" fill="none" stroke="{col}" stroke-width="2.4"/>', 3, 6, 12),
        "cat": (f'<circle cx="5" cy="5" r="3.4" fill="#FFFFFF" stroke="{col}" stroke-width="1.8"/>', 5, 10, 10),
        "bind": (f'<circle cx="5" cy="5" r="3.2" fill="{col}"/>', 5, 10, 10),
        "rec": (f'<path d="M1,1 8,5 1,9" fill="none" stroke="{col}" stroke-width="1.9"/>', 7.5, 10, 10),
        "cleave": (f'<path d="M5,1V11M2,9 8,3" fill="none" stroke="{col}" stroke-width="2"/>', 5, 10, 12),
        "rev-s": (f'<path d="M9,8 1,6H9Z" fill="{col}"/>', 1.5, 10, 10),
        "rev-e": (f'<path d="M1,2 9,4H1Z" fill="{col}"/>', 8.5, 10, 10),
    }
    aliases = {
        "inhibition": "inh",
        "tbar": "inh",
        "catalysis": "cat",
        "binding": "bind",
        "recruitment": "rec",
        "cleavage": "cleave",
    }
    key = aliases.get(kind, kind)
    body, ref_x, mw, mh = table.get(key, (f'<path d="M0,1 9,4 0,7 2,4Z" fill="{col}"/>', 8.5, 10, 8))
    return (
        f'<marker id="{esc(mid)}" markerWidth="{mw:g}" markerHeight="{mh:g}" '
        f'refX="{ref_x:g}" refY="{mh / 2:g}" markerUnits="userSpaceOnUse" orient="auto">{body}</marker>'
    )


def defs_bundle(vlim=None, bilayer_h=20, extra=""):
    """Emit shared markers, bilayer & NA patterns, RdBu_r ramp, and top-lit gradients."""
    _ = vlim
    thick = max(10.0, float(bilayer_h))
    rad = round(min(3.4, thick * 0.15), 1)
    pitch = round(max(6.8, rad * 3.0), 1)
    cx, hy, dx = pitch / 2.0, rad + 0.6, rad * 0.4
    tails = "".join(
        f"M{cx + sign * dx:.1f},{y0:.1f}Q{cx:.1f},{(y0 + y1) / 2:.1f} {cx + sign * dx:.1f},{y1:.1f}"
        for y0, y1 in ((hy + rad, thick / 2 - 0.5), (thick - hy - rad, thick / 2 + 0.5))
        for sign in (-1, 1)
    )
    heads = "".join(
        f'<circle cx="{cx:g}" cy="{cy:.1f}" r="{rad:g}" fill="#F59E0B" stroke="#B45309"/>'
        for cy in (hy, thick - hy)
    )
    tile = (
        f'<rect width="{pitch:g}" height="{thick:g}" fill="#FDF6E3"/>'
        f'<path d="{tails}" fill="none" stroke="#D97706" stroke-width="0.8"/>{heads}'
    )

    def _pat(pid, body, deg=0, pw=pitch, ph=thick):
        return (
            f'<pattern id="pat-{pid}" width="{pw:g}" height="{ph:g}" '
            f'patternUnits="userSpaceOnUse" patternTransform="rotate({deg:g})">{body}</pattern>'
        )

    marker_specs = (
        ("act", "act", "#1E293B"),
        ("conv", "act", "#0F766E"),
        ("trans", "act", "#0369A1"),
        ("inh", "inh", "#B91C1C"),
        ("cat", "cat", "#0F766E"),
        ("rev-s", "rev-s", "#0F766E"),
        ("rev-e", "rev-e", "#0F766E"),
        ("bind", "bind", "#3730A3"),
        ("rec", "rec", "#6D28D9"),
        ("cleave", "cleave", "#B45309"),
    )
    mks = "".join(marker(f"mk-{name}", kind, col) for name, kind, col in marker_specs)
    na_tile = '<rect width="8" height="8" fill="#F1F5F9"/><line y2="8" stroke="#CBD5E1" stroke-width="2.4"/>'
    rdbu_stops = "".join(
        f'<stop offset="{i / 8:g}" stop-color="#{hx}"/>'
        for i, hx in enumerate(_RDBU_STOPS)
    )
    depth_grads = "".join(
        f'<linearGradient id="grad-{name}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{top}"/>'
        f'<stop offset="1" stop-color="{bot}"/>'
        f'</linearGradient>'
        for name, top, bot in _GRAD_SPECS
    )
    return (
        f'<defs>{mks}{_pat("bilayer-h", tile)}{_pat("bilayer-v", tile, 90)}'
        f'{_pat("na-hatch", na_tile, 45, 8, 8)}'
        f'<linearGradient id="grad-rdbu">{rdbu_stops}</linearGradient>'
        f'{depth_grads}{extra}</defs>'
    )


def header(title, subtitle="", x=24.0, y=32.0, title_fs=19.0, sub_fs=11.5):
    """Render top figure title and optional subtitle block."""
    parts = [_txt(x, y, fmt_chem(title, title_fs), title_fs, "#0F172A", anchor="start", weight=700)]
    if subtitle:
        parts.append(_txt(x, y + title_fs * 0.98, fmt_chem(subtitle, sub_fs), sub_fs, "#475569", anchor="start"))
    return f'<g id="figure-header">{"".join(parts)}</g>'


def panel_frame(x, y, w, h, letter="", title="", subtitle="", fill="#FFFFFF", stroke="#CBD5E1", rx=12):
    """Render an editorial multi-panel card with letter badge and heading."""
    parts = [_rect(x, y, w, h, fill, stroke, 1.1, rx)]
    tx = x + 14.0
    if letter:
        parts.append(
            _rect(x + 12, y + 10, 22, 22, "#0F172A", rx=5)
            + _txt(x + 23, y + 25.5, esc(letter), 13, "#FFFFFF", weight=700)
        )
        tx = x + 42.0
        if title:
            title = re.sub(rf"^{re.escape(str(letter).strip())}\s*[\u00b7:.\-\u2013\u2014]\s*", "", str(title).strip())
    if title:
        parts.append(_txt(tx, y + 25, fmt_chem(title, 13.5), 13.5, "#0F172A", anchor="start", weight=700))
    if subtitle:
        parts.append(_txt(tx, y + (40 if title else 25), fmt_chem(subtitle, 10.0), 10, "#64748B", anchor="start"))
    def _clean_attr(val):
        return re.sub(r"(?<![\w*])\*([A-Za-z][A-Za-z0-9-]{1,18})\*(?![\w*])", r"\1", str(val))

    pa = "".join(
        f' data-panel-{key}="{esc(_clean_attr(val))}"'
        for key, val in (("letter", letter), ("title", title), ("subtitle", subtitle))
        if val
    )
    return f'<g{pa}>{"".join(parts)}</g>'


def comp_box(
    cid, x, y, w, h, label="", kind="compartment", fill="#F4F7FA", stroke="#CBD5E1",
    rx=10, sr="", label_pos="tl", fs=11.0, label_color="#334155",
):
    """Render a labeled biological compartment container."""
    if isinstance(rx, str):
        if not sr:
            sr = rx
        rx = 10
    lbl = ""
    if label and str(label).strip():
        lp = str(label_pos or "tl").lower()
        if lp == "tc":
            lx, anc = x + w / 2.0, "middle"
        elif lp == "tr":
            lx, anc = x + w - 12.0, "end"
        else:
            lx, anc = x + 12.0, "start"
        lbl = _txt(lx, y + 20.0, fmt_chem(label, fs), fs, label_color, anchor=anc, weight=700)
    return f'<g{_comp_tag(cid, kind, label, sr)}>{_rect(x, y, w, h, fill, stroke, 1.3, rx)}{lbl}</g>'


def cell_frame(cid, x, y, w, h, label="", fill="#F8FAFC", stroke="#64748B", sr="", label_pos="tl"):
    """Render an organic double-membrane cell compartment frame."""
    rx = min(28.0, min(w, h) * 0.16)
    inner_rx = max(6.0, rx - 5.0)
    lbl = ""
    if label and str(label).strip():
        lp = str(label_pos or "tl").lower()
        inset = max(16.0, min(rx * 0.72, w * 0.22))
        if lp == "tc":
            lx, anc = x + w / 2.0, "middle"
        elif lp == "tr":
            lx, anc = x + w - inset, "end"
        else:
            lx, anc = x + inset, "start"
        lbl = _txt(lx, y + 22.0, fmt_chem(label, 11.2), 11.2, "#1E293B", anchor=anc, weight=700)
    outer = _rect(x, y, w, h, fill, stroke, 1.9, rx)
    inner = _rect(x + 5.5, y + 5.5, max(8.0, w - 11.0), max(8.0, h - 11.0), "none", stroke, 1.0, inner_rx, op=0.55)
    return f'<g{_comp_tag(cid, "cell", label, sr)}>{outer}{inner}{lbl}</g>'


def bilayer(x, y, length, orient="h", h=20, label="", sr="", label_pos="center", label_x=None):
    """Render a pure-vector phospholipid bilayer strip."""
    global _MEMB_C
    _MEMB_C += 1
    is_h = orient == "h"
    bw, bh = (length, h) if is_h else (h, length)
    thick = max(10.0, float(h))
    rad = round(min(3.2, thick * 0.145), 1)
    pitch = round(max(7.6, rad * 3.0), 1)
    hy, dx = rad + 0.7, rad * 0.38
    n_lip = max(1, int(float(length) // pitch))
    x_pad = (float(length) - n_lip * pitch) / 2.0
    tails, heads = [], []
    r2 = 2.0 * rad
    for idx in range(n_lip):
        cx = x_pad + (idx + 0.5) * pitch
        for y0, y1 in ((hy + rad, thick / 2.0 - 0.6), (thick - hy - rad, thick / 2.0 + 0.6)):
            ym = (y0 + y1) / 2.0
            tails.append(
                f"M{cx - dx:.1f},{y0:.1f}Q{cx:.1f},{ym:.1f} {cx - dx:.1f},{y1:.1f}"
                f"M{cx + dx:.1f},{y0:.1f}Q{cx:.1f},{ym:.1f} {cx + dx:.1f},{y1:.1f}"
            )
        for cy in (hy, thick - hy):
            heads.append(
                f"M{cx - rad:.1f},{cy:.1f}a{rad:g},{rad:g} 0 1,0 {r2:g},0"
                f"a{rad:g},{rad:g} 0 1,0 -{r2:g},0"
            )
    tx, rot = (x, "") if is_h else (x + thick, " rotate(90)")
    lip = (
        f'<g transform="translate({tx:g},{y:g}){rot}">'
        f'<path d="{"".join(tails)}" fill="none" stroke="#D97706" stroke-width="0.8"/>'
        f'<path d="{"".join(heads)}" fill="#F59E0B" stroke="#B45309" stroke-width="0.9"/></g>'
    )
    lbl = ""
    if label:
        hw = max(48.0, _text_w(label, 9.8) + 12.0)
        ly = y - (5.0 if is_h else 7.0)
        if is_h:
            if label_x is not None:
                lx = max(x + hw / 2.0 + 4.0, min(x + length - hw / 2.0 - 4.0, float(label_x)))
            elif str(label_pos or "center").lower() == "left":
                lx = x + hw / 2.0 + 10.0
            elif str(label_pos or "center").lower() == "right":
                lx = x + length - hw / 2.0 - 10.0
            else:
                lx = x + length / 2.0
        else:
            lx = x + thick / 2.0
        lbl = (
            _rect(lx - hw / 2.0, ly - 11.0, hw, 14.0, "#FFFFFF", rx=3, fop=0.92, halo=True)
            + _txt(lx, ly, esc(label), 9.8, "#92400E", weight=600)
        )
    sa = f' data-source-ref="{esc(sr)}"' if sr else ""
    return (
        f'<g id="membrane-{_MEMB_C}" data-membrane="1" data-membrane-orient="{"h" if is_h else "v"}"{sa}>'
        f'{_rect(x, y, bw, bh, "#FDF6E3", "#D97706", 0.9)}{lip}{lbl}</g>'
    )


def mito(x, y, w, h, cid="", label="Mitochondrion", sr="", fill="url(#grad-mito)", stroke="#B97B7B", label_pos="tc"):
    """Render an organic double-membrane mitochondrion with smooth scalloped cristae."""
    rx = min(w, h) * 0.30
    ix, iy = x + 9.0, y + 9.0
    iw, ih = max(18.0, w - 18.0), max(18.0, h - 18.0)
    irx = max(6.0, rx - 7.5)
    rr = min(irx, iw / 2.0, ih / 2.0)
    span_x = ix + rr + 6.0
    span_w = max(16.0, iw - 2.0 * rr - 12.0)
    count = max(2, min(5, int(span_w / 52.0) + 1))
    step = span_w / (count + 1)
    depth = min(ih * 0.14, 21.0)
    cristae = []
    for idx in range(1, count + 1):
        cx = span_x + idx * step
        for is_top in (True, False):
            if (idx + (0 if is_top else 1)) % 2 != 0:
                continue
            y0 = iy if is_top else iy + ih
            y1 = (iy + depth) if is_top else (iy + ih - depth)
            ym = (y0 + y1) / 2.0
            cristae.append(
                f'<path d="M{cx - 9.0:.1f},{y0:.1f}'
                f'C{cx - 5.5:.1f},{y0:.1f} {cx - 6.5:.1f},{ym:.1f} {cx - 5.2:.1f},{y1:.1f}'
                f'C{cx - 3.0:.1f},{y1 + (3.0 if is_top else -3.0):.1f} '
                f'{cx + 3.0:.1f},{y1 + (3.0 if is_top else -3.0):.1f} {cx + 5.2:.1f},{y1:.1f}'
                f'C{cx + 6.5:.1f},{ym:.1f} {cx + 5.5:.1f},{y0:.1f} {cx + 9.0:.1f},{y0:.1f}" '
                f'fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.15" opacity="0.78"/>'
            )
    lbl = ""
    if label and str(label).strip():
        hw = max(48.0, _text_w(label, 11.0) + 10.0)
        lp = str(label_pos or "tc").lower()
        if lp == "tl":
            lx = x + rx * 0.7 + hw / 2.0
        elif lp == "tr":
            lx = x + w - rx * 0.7 - hw / 2.0
        else:
            lx = x + w / 2.0
        lbl = (
            _rect(lx - hw / 2.0, y - 16.5, hw, 14.0, "#FFFFFF", rx=3, fop=0.92, halo=True)
            + _txt(lx, y - 6.0, esc(label), 11.0, "#7F1D1D", weight=700)
        )
    mid = _safe_id(cid or "mito")
    imm = (
        f'<path id="{esc(mid)}-inner-membrane" d="{_rounded_rect_path(ix, iy, iw, ih, rr)}" '
        f'fill="#FEF9F9" stroke="{esc(stroke)}" stroke-width="1.2" opacity="0.92"/>'
    )
    return (
        f'<g{_comp_tag(cid, "mitochondrion", label, sr)}>'
        f'{_rect(x, y, w, h, fill, stroke, 1.9, rx)}'
        f'{imm}{"".join(cristae)}{lbl}</g>'
    )


def nucleus(x, y, w, h, cid="", label="Nucleus", sr="", fill="url(#grad-nuc)", stroke="#6366F1", label_pos="tl"):
    """Render a double-walled nuclear envelope with crisp nuclear pore breaks."""
    rx = min(w, h) * 0.22
    lbl = ""
    if label and str(label).strip():
        avail = max(24.0, w - 24.0)
        tw = _text_w(label, 11.0)
        inset = max(16.0, min(rx * 0.72, w * 0.24))
        lp = str(label_pos or "tl").lower()
        if lp == "tc" or tw > w - inset - 16.0:
            nfs = 11.0 if tw <= avail else max(8.2, round(11.0 * avail / max(1.0, tw), 1))
            lbl = _txt(x + w / 2.0, y + 22.0, esc(label), nfs, "#312E81", anchor="middle", weight=700)
        elif lp == "tr":
            lbl = _txt(x + w - inset, y + 23.0, esc(label), 11.0, "#312E81", anchor="end", weight=700)
        else:
            lbl = _txt(x + inset, y + 23.0, esc(label), 11.0, "#312E81", anchor="start", weight=700)
    outer_env = _rect(x, y, w, h, fill, stroke, 1.85, rx, dash="18 5.5")
    inner_env = _rect(
        x + 6.0, y + 6.0, max(8.0, w - 12.0), max(8.0, h - 12.0),
        "#F8F9FD", stroke, 1.1, max(4.0, rx - 5.0), dash="18 5.5", op=0.84,
    )
    return f'<g{_comp_tag(cid, "nucleus", label, sr)}>{outer_env}{inner_env}{lbl}</g>'


def golgi(x, y, w, h, cid="", label="Golgi", sr="", fill="#FEFCE8", stroke="#CA8A04"):
    """Render stacked curved Golgi cisternae with budding secretory vesicles."""
    cx, arch = x + w / 2.0, min(h * 0.14, 12.0)
    sac_h = max(4.0, (h - arch - 8.0) / 6.2)
    step = (h - arch - sac_h - 4.0) / 3.0 if h > sac_h + arch + 4.0 else sac_h * 1.1
    fc, sc, sacs = esc(fill), esc(stroke), []
    for idx, frac in enumerate((0.78, 0.92, 0.94, 0.80)):
        hw = max(8.0, w * frac / 2.0 - 4.0)
        yc = y + arch + sac_h / 2.0 + 2.0 + idx * step
        dip, rim = arch * (0.95 - 0.12 * idx), sac_h * 0.62
        ty, by, xl, xr = yc - sac_h * 0.42, yc + sac_h * 0.42, cx - hw, cx + hw
        sacs.append(
            f'<path d="M{xl:.1f},{ty:.1f}Q{cx:.1f},{ty - dip:.1f} {xr:.1f},{ty:.1f}'
            f'C{xr + rim:.1f},{ty - 1.2:.1f} {xr + rim:.1f},{by + 1.2:.1f} {xr:.1f},{by:.1f}'
            f'Q{cx:.1f},{by - dip:.1f} {xl:.1f},{by:.1f}'
            f'C{xl - rim:.1f},{by + 1.2:.1f} {xl - rim:.1f},{ty - 1.2:.1f} {xl:.1f},{ty:.1f}Z" '
            f'fill="{fc}" stroke="{sc}" stroke-width="1.35"/>'
        )
    vr = max(2.2, min(4.2, sac_h * 0.42))
    ves = (
        f'<circle cx="{x + vr + 1.5:.1f}" cy="{y + h * 0.72:.1f}" r="{vr:.1f}" fill="{fc}" stroke="{sc}" stroke-width="1.1"/>'
        f'<circle cx="{x + w - vr - 1.5:.1f}" cy="{y + h * 0.30:.1f}" r="{vr:.1f}" fill="{fc}" stroke="{sc}" stroke-width="1.1"/>'
    )
    lbl = _txt(cx, y - 6.0, esc(label), 11.0, "#854D0E", weight=700) if label else ""
    return f'<g{_comp_tag(cid, "golgi", label, sr)}>{"".join(sacs)}{ves}{lbl}</g>'


def er_mesh(x, y, w, h, cid="", label="ER", sr="", fill="#F0FDF4", stroke="#15803D"):
    """Render a folded tubular endoplasmic reticulum compartment."""
    folds = max(3, min(5, int(h // 22) + 1))
    step = max(8.0, (h - 14.0) / max(1, folds - 1))
    tube = max(4.0, min(11.0, step * 0.44))
    turn = min(step * 0.5, max(4.0, w * 0.12))
    xl, xr = x + tube / 2.0 + turn + 3.0, x + w - tube / 2.0 - turn - 3.0
    if xr <= xl:
        xl, xr = x + w * 0.3, x + w * 0.7
    y0, segs = y + 7.0, [f"M{xl:.1f},{y + 7.0:.1f}"]
    for idx in range(folds):
        yi, right = y0 + idx * step, idx % 2 == 0
        xe = xr if right else xl
        segs.append(f"L{xe:.1f},{yi:.1f}")
        if idx < folds - 1:
            yn, bx = y0 + (idx + 1) * step, xe + (turn if right else -turn)
            segs.append(f"C{bx:.1f},{yi:.1f} {bx:.1f},{yn:.1f} {xe:.1f},{yn:.1f}")
    pd = "".join(segs)
    lbl = _txt(x + w / 2.0, y - 6.0, esc(label), 11.0, "#14532D", weight=700) if label else ""
    return (
        f'<g{_comp_tag(cid, "er", label, sr)}>'
        f'{_rect(x, y, w, h, fill, rx=min(14.0, min(w, h) * 0.2), fop=0.45)}'
        f'<path d="{pd}" fill="none" stroke="{esc(stroke)}" stroke-width="{tube + 2.6:.1f}" '
        f'stroke-linecap="round" stroke-linejoin="round" opacity="0.88"/>'
        f'<path d="{pd}" fill="none" stroke="{esc(fill)}" stroke-width="{tube:.1f}" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        f"{lbl}</g>"
    )


def receptor(
    x, y, kind="dimer", orient="v", fill="#E8E2F8", stroke="#4C1D95", w=34, h=52,
    label="", label_side="", eid="", sr="", log2fc=None, vlim=3.5, sub="", show_fc=True,
):
    """Render a transmembrane receptor (dimer, GPCR, or Y-shaped) spanning a bilayer."""
    mapped = rdbu_r(log2fc, vlim) if log2fc is not None else None
    eff_fill = mapped if (mapped is not None and not mapped.startswith("url(")) else fill
    hw, hh, fc, sc = w / 2.0, h / 2.0, esc(eff_fill), esc(stroke)
    if kind == "y":
        sh = (
            f'<path d="M{-hw * 0.16:.1f},{hh:.1f}V{hh * 0.12:.1f}'
            f'L{-hw * 0.88:.1f},{-hh * 0.78:.1f}L{-hw * 0.56:.1f},{-hh * 0.94:.1f}'
            f'L0,{-hh * 0.22:.1f}L{hw * 0.56:.1f},{-hh * 0.94:.1f}'
            f'L{hw * 0.88:.1f},{-hh * 0.78:.1f}L{hw * 0.16:.1f},{hh * 0.12:.1f}'
            f'V{hh:.1f}Z" fill="{fc}" stroke="{sc}" stroke-width="1.45" stroke-linejoin="round"/>'
        )
    elif kind == "gpcr":
        dx, ty, by = w / 6.0, -hh * 0.56, hh * 0.56
        loops = "".join(
            f"M{-hw + i * dx:.1f},{ty if i % 2 else by:.1f}"
            f"Q{-hw + (i + 0.5) * dx:.1f},{(ty - hh * 0.24) if i % 2 else (by + hh * 0.24):.1f} "
            f"{-hw + (i + 1) * dx:.1f},{ty if i % 2 else by:.1f}"
            for i in range(1, 5)
        )
        tms = "".join(_rect(-hw + i * dx - 2.5, ty, 5.0, by - ty, eff_fill, stroke, 1.2, 2.5) for i in range(1, 6))
        sh = f'<path d="{loops}" fill="none" stroke="{sc}" stroke-width="1.2"/>{tms}'
    else:
        sh = "".join(
            f'<path d="M{sign * hw * 0.82:.1f},{-hh * 0.92:.1f}'
            f'Q{sign * hw * 0.78:.1f},{-hh * 0.32:.1f} {sign * hw * 0.38:.1f},{-hh * 0.18:.1f}'
            f'V{hh * 0.48:.1f}Q{sign * hw * 0.72:.1f},{hh * 0.96:.1f} {sign * hw * 0.34:.1f},{hh * 0.98:.1f}'
            f'Q{sign * hw * 0.12:.1f},{hh * 0.98:.1f} {sign * hw * 0.14:.1f},{hh * 0.48:.1f}'
            f'V{-hh * 0.22:.1f}Q{sign * hw * 0.42:.1f},{-hh * 0.42:.1f} {sign * hw * 0.54:.1f},{-hh * 0.92:.1f}Z" '
            f'fill="{fc}" stroke="{sc}" stroke-width="1.35"/>'
            for sign in (-1, 1)
        )
    rot = " rotate(-90)" if orient == "h" else ""
    icon = f'<g transform="translate({x:g},{y:g}){rot}">{sh}</g>'
    sub_disp = _fmt_fc_sub(label, sub, log2fc, show_fc)
    lbl_svg = ""
    if label or sub_disp:
        ex_x = (hh if orient == "h" else hw) + 7.0
        ex_y = (hw if orient == "h" else hh) + 10.0
        side = (label_side or ("top" if orient == "h" else "right")).lower()
        clean_l = re.sub(r"<[^>]+>", "", str(label)).strip()
        clean_s = re.sub(r"<[^>]+>", "", str(sub_disp)).strip()
        lw = max(24.0, _text_w(clean_l, 10.2) + 8.0, (_text_w(clean_s, 8.6) + 8.0) if clean_s else 0.0)
        lh = 25.0 if clean_s else 14.0
        if side == "left":
            lx, ly, anc, hx = x - ex_x, y + (0.0 if clean_s else 3.5), "end", x - ex_x - lw + 3.0
        elif side == "right":
            lx, ly, anc, hx = x + ex_x, y + (0.0 if clean_s else 3.5), "start", x + ex_x - 3.0
        elif side == "bottom":
            lx, ly, anc, hx = x, y + ex_y + 3.0, "middle", x - lw / 2.0
        else:
            lx, ly, anc, hx = x, y - ex_y - (8.0 if clean_s else 0.0), "middle", x - lw / 2.0
        hy = ly - 10.5
        sub_txt = _txt(lx, ly + 11.0, fmt_chem(sub_disp, 8.6), 8.6, "#475569", anchor=anc) if clean_s else ""
        lbl_svg = (
            f'<g data-halo="1">{_rect(hx, hy, lw, lh, "#FFFFFF", rx=3, fop=0.93, halo=True)}'
            f'{_txt(lx, ly, fmt_chem(label, 10.2), 10.2, "#0F172A", anchor=anc, weight=600)}{sub_txt}</g>'
        )
    if eid:
        clean_dl = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(label or eid))).strip()
        attrs = [
            f'id="node-{esc(_safe_id(eid))}"',
            f'data-entity-id="{esc(eid)}"',
            'data-kind="receptor"',
            f'data-orient="{"h" if orient == "h" else "v"}"',
            f'data-label="{esc(clean_dl)}"',
        ]
        if log2fc is not None and mapped is not None and not mapped.startswith("url("):
            attrs.append(f'data-log2fc="{float(str(log2fc).strip().replace(chr(0x2212), "-")):g}"')
        if sr:
            attrs.append(f'data-source-ref="{esc(sr)}"')
        return f'<g {" ".join(attrs)}>{icon}{lbl_svg}</g>'
    return f"<g>{icon}{lbl_svg}</g>" if lbl_svg else icon


def transporter(
    x, y, orient="h", fill=None, stroke="#0369A1", w=54, h=46,
    label="", sub="", eid="", is_na=False, log2fc=None, vlim=3.5,
    sr="", label_side="center", padj=None, lof=False, ptm="", conflict="",
    significance="", show_fc=True,
):
    """Render a 2-lobe transmembrane barrel/antiporter spanning a lipid bilayer."""
    na = bool(is_na)
    mapped = rdbu_r(log2fc, vlim) if (not na and log2fc is not None) else None
    if na or (mapped is not None and mapped.startswith("url(")):
        lobe_fill, na = "url(#pat-na-hatch)", True
    elif mapped is not None:
        lobe_fill = mapped
    else:
        lobe_fill = fill or "url(#grad-metabolite)"

    is_v = str(orient or "h").lower() == "v"
    bw, bh = (float(h), float(w)) if is_v else (float(w), float(h))
    hw, hh = float(w) / 2.0, float(h) / 2.0
    lobe_w = max(12.0, float(w) * 0.36)
    gap = max(8.0, float(w) - 2.0 * lobe_w)
    lrx = min(lobe_w * 0.48, float(h) * 0.32)
    fc, sc = esc(lobe_fill), esc(stroke)

    left_lobe = _rounded_rect_path(-hw, -hh, lobe_w, float(h), lrx)
    right_lobe = _rounded_rect_path(hw - lobe_w, -hh, lobe_w, float(h), lrx)
    pore_bg = (
        f'<path d="M{-gap / 2.0 - 1.5:.1f},{-hh * 0.86:.1f}'
        f'Q0,{-hh * 0.52:.1f} {gap / 2.0 + 1.5:.1f},{-hh * 0.86:.1f}'
        f'V{hh * 0.86:.1f}Q0,{hh * 0.52:.1f} {-gap / 2.0 - 1.5:.1f},{hh * 0.86:.1f}Z" '
        f'fill="#FFFFFF" fill-opacity="0.82" stroke="{sc}" stroke-width="0.9" stroke-dasharray="2.5,2"/>'
    )
    channel_arrows = (
        f'<path d="M0,{-hh * 0.62:.1f}V{hh * 0.62:.1f}" fill="none" '
        f'stroke="{sc}" stroke-width="1.15" opacity="0.55"/>'
    )
    rot = " rotate(90)" if is_v else ""
    barrel = (
        f'<g transform="translate({x:g},{y:g}){rot}">'
        f'{pore_bg}{channel_arrows}'
        f'<path d="{left_lobe}" fill="{fc}" stroke="{sc}" stroke-width="1.45"/>'
        f'<path d="{right_lobe}" fill="{fc}" stroke="{sc}" stroke-width="1.45"/></g>'
    )

    sub_disp = _fmt_fc_sub(label, sub, log2fc, show_fc and not na)
    lbl_svg = ""
    if label or sub_disp:
        clean_l = re.sub(r"<[^>]+>", "", str(label)).strip()
        clean_s = re.sub(r"<[^>]+>", "", str(sub_disp)).strip()
        lw = max(32.0, _text_w(clean_l, 10.2) + 10.0, (_text_w(clean_s, 8.6) + 10.0) if clean_s else 0.0)
        lh = 25.0 if clean_s else 14.5
        side = str(label_side or "center").lower()
        if side == "top":
            lx, ly, anc = x, y - bh / 2.0 - (14.0 if clean_s else 7.0), "middle"
            hx = lx - lw / 2.0
        elif side == "bottom":
            lx, ly, anc = x, y + bh / 2.0 + 14.0, "middle"
            hx = lx - lw / 2.0
        elif side == "left":
            lx, ly, anc = x - bw / 2.0 - 7.0, y + (0.0 if clean_s else 3.4), "end"
            hx = lx - lw + 4.0
        elif side == "right":
            lx, ly, anc = x + bw / 2.0 + 7.0, y + (0.0 if clean_s else 3.4), "start"
            hx = lx - 4.0
        else:
            lx, ly, anc = x, y + (-3.0 if clean_s else 3.4), "middle"
            hx = lx - lw / 2.0
        hy = ly - 10.5
        sub_txt = _txt(lx, ly + 10.8, fmt_chem(sub_disp, 8.6), 8.6, "#475569", anchor=anc) if clean_s else ""
        lbl_svg = (
            f'<g data-halo="1">{_rect(hx, hy, lw, lh, "#FFFFFF", stroke, 0.75, rx=4, fop=0.95, halo=True)}'
            f'{_txt(lx, ly, fmt_chem(label, 10.2), 10.2, "#0F172A", anchor=anc, weight=700)}{sub_txt}</g>'
        )

    bbox_anchor = _rect(x - bw / 2.0, y - bh / 2.0, bw, bh, "none")
    badges = _render_node_badges(
        x - bw / 2.0, y - bh / 2.0, bw, bh,
        ptm=ptm, lof=lof, conflict=conflict, significance=significance,
    )
    if eid:
        clean_dl = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(label or eid))).strip()
        pairs = [
            ("entity-id", eid),
            ("kind", "transporter"),
            ("orient", "v" if is_v else "h"),
            ("label", clean_dl),
        ]
        if log2fc is not None and not na:
            pairs.append(("log2fc", f"{float(str(log2fc).strip().replace(chr(0x2212), '-')):g}"))
        for key, val in (
            ("padj", padj),
            ("is-na", "true" if na else None),
            ("lof", "true" if lof else None),
            ("ptm", ptm or None),
            ("conflict", conflict or None),
            ("significance", significance or None),
            ("source-ref", sr or None),
        ):
            if val is not None:
                pairs.append((key, val))
        attr_str = " ".join(f'data-{key}="{esc(val)}"' for key, val in pairs)
        return f'<g id="node-{esc(_safe_id(eid))}" {attr_str}>{bbox_anchor}{barrel}{lbl_svg}{badges}</g>'
    return f"<g>{bbox_anchor}{barrel}{lbl_svg}{badges}</g>"


def vesicle(x, y, r=24, label="", fill="#FEFCE8", stroke="#CA8A04", eid="", sr=""):
    """Render a double-ring secretory/endocytic vesicle or lysosome."""
    rad = max(10.0, float(r))
    inner_r = max(4.0, rad - 4.2)
    outer = f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rad:.1f}" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.6"/>'
    inner = (
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{inner_r:.1f}" fill="#FFFFFF" fill-opacity="0.52" '
        f'stroke="{esc(stroke)}" stroke-width="0.9" stroke-dasharray="3,2" opacity="0.78"/>'
    )
    lbl_svg = ""
    if label and str(label).strip():
        clean_l = re.sub(r"<[^>]+>", "", str(label)).strip()
        avail = max(16.0, (inner_r * 1.85))
        fs = 10.0
        tw = _text_w(clean_l, fs)
        if tw <= avail:
            lbl_svg = _txt(x, y + fs * 0.35, fmt_chem(label, fs), fs, text_on(fill), weight=700)
        elif tw <= rad * 2.2:
            fs = max(8.4, round(fs * avail / max(1.0, tw), 1))
            lbl_svg = _txt(x, y + fs * 0.35, fmt_chem(label, fs), fs, text_on(fill), weight=700)
        else:
            hw = max(24.0, _text_w(clean_l, 9.6) + 8.0)
            ly = y + rad + 13.0
            lbl_svg = (
                f'<g data-halo="1">{_rect(x - hw / 2.0, ly - 10.0, hw, 13.5, "#FFFFFF", rx=3, fop=0.92, halo=True)}'
                f'{_txt(x, ly, fmt_chem(label, 9.6), 9.6, "#0F172A", weight=600)}</g>'
            )
    if eid:
        clean_dl = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(label or eid))).strip()
        sa = f' data-source-ref="{esc(sr)}"' if sr else ""
        return (
            f'<g id="node-{esc(_safe_id(eid))}" data-entity-id="{esc(eid)}" '
            f'data-kind="vesicle" data-label="{esc(clean_dl)}"{sa}>{outer}{inner}{lbl_svg}</g>'
        )
    return f"<g>{outer}{inner}{lbl_svg}</g>"


def domain_bar(x, y, w, h, domains, mutations=None, label="", eid="", sr=""):
    """Render a publication protein domain track with staggered non-overlapping mutation lollipops."""
    bx, by, bw, bh = float(x), float(y), max(40.0, float(w)), max(14.0, float(h))
    parts = []
    backbone_h = max(4.5, bh * 0.28)
    parts.append(
        _rect(bx, by + (bh - backbone_h) / 2.0, bw, backbone_h, "#E2E8F0", "#64748B", 0.9, rx=backbone_h / 2.0)
    )
    below_slots: list[tuple[float, float]] = []
    for dom in (domains or ()):
        if len(dom) < 4:
            continue
        d_name, s_frac, e_frac, d_col = dom[0], float(dom[1]), float(dom[2]), str(dom[3])
        sf = max(0.0, min(1.0, s_frac))
        ef = max(sf + 0.01, min(1.0, e_frac))
        dx = bx + sf * bw
        dw = max(6.0, (ef - sf) * bw)
        parts.append(_rect(dx, by, dw, bh, d_col, "#334155", 1.0, rx=4.0))
        if d_name:
            tw = _text_w(d_name, 9.4)
            cx = dx + dw / 2.0
            if tw <= dw - 6.0:
                parts.append(_txt(cx, by + bh / 2.0 + 3.3, fmt_chem(d_name, 9.4), 9.4, text_on(d_col), weight=700))
            else:
                ly = by + bh + 13.0
                for prev_l, prev_r in below_slots:
                    if not (cx + tw / 2.0 + 4.0 < prev_l or cx - tw / 2.0 - 4.0 > prev_r):
                        ly += 12.5
                below_slots.append((cx - tw / 2.0, cx + tw / 2.0))
                parts.append(
                    f'<line x1="{cx:.1f}" y1="{by + bh:.1f}" x2="{cx:.1f}" y2="{ly - 9.0:.1f}" '
                    f'stroke="#64748B" stroke-width="0.9"/>'
                    f'{_txt(cx, ly, fmt_chem(d_name, 9.0), 9.0, "#334155", weight=600)}'
                )

    placed_lollies: list[tuple[float, float, int]] = []
    sorted_muts = sorted(
        (
            (max(0.0, min(1.0, float(m[0]))), str(m[1]), str(m[2]) if len(m) >= 3 and m[2] else "#DC2626")
            for m in (mutations or ()) if len(m) >= 2
        ),
        key=lambda item: item[0],
    )
    max_stem = 0.0
    for frac, m_txt, m_col in sorted_muts:
        mx = bx + frac * bw
        mw = max(20.0, _text_w(m_txt, 8.8) + 8.0)
        tier = 0
        while True:
            conflict_found = any(
                t == tier and not (mx + mw / 2.0 + 3.0 < pl or mx - mw / 2.0 - 3.0 > pr)
                for pl, pr, t in placed_lollies
            )
            if not conflict_found or tier >= 3:
                break
            tier += 1
        placed_lollies.append((mx - mw / 2.0, mx + mw / 2.0, tier))
        stem_h = 18.0 + tier * 17.0
        max_stem = max(max_stem, stem_h)
        hy = by - stem_h
        mc = _hex(m_col)
        parts.append(
            f'<line x1="{mx:.1f}" y1="{by:.1f}" x2="{mx:.1f}" y2="{hy + 4.0:.1f}" '
            f'stroke="{mc}" stroke-width="1.25"/>'
            f'<circle cx="{mx:.1f}" cy="{hy:.1f}" r="3.9" fill="{mc}" stroke="#0F172A" stroke-width="0.85"/>'
            f'{_txt(mx, hy - 6.0, fmt_chem(m_txt, 8.8), 8.8, mc, weight=600)}'
        )

    if label and str(label).strip():
        lbl_y = by - (max_stem + 22.0 if sorted_muts else 9.0)
        parts.append(_txt(bx, lbl_y, fmt_chem(label, 10.5), 10.5, "#0F172A", anchor="start", weight=700))

    if eid:
        clean_dl = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(label or eid))).strip()
        sa = f' data-source-ref="{esc(sr)}"' if sr else ""
        return (
            f'<g id="node-{esc(_safe_id(eid))}" data-entity-id="{esc(eid)}" '
            f'data-kind="domain" data-label="{esc(clean_dl)}"{sa}>{"".join(parts)}</g>'
        )
    return f'<g data-domain-track="1">{"".join(parts)}</g>'


def promoter_tss(x, y, label="", direction=1, height=18, width=22, color="#1E293B"):
    """Render a bent transcription start site (TSS) arrow."""
    sign = 1 if direction >= 0 else -1
    col, ty, tip = _hex(color), y - height, x + sign * width
    base = tip - sign * 5.5
    lbl = ""
    if label:
        anc = "start" if sign >= 0 else "end"
        lx = (x + 2.0) if sign >= 0 else (x - 2.0)
        lw = max(24.0, _text_w(label, 9.5) + 8.0)
        rx = (lx - 4.0) if sign >= 0 else (lx - lw + 4.0)
        lbl = (
            f'<g data-halo="1">{_rect(rx, ty - 15.0, lw, 13.5, "#FFFFFF", rx=3, fop=0.92, halo=True)}'
            f'{_txt(lx, ty - 5.0, fmt_chem(label, 9.5), 9.5, col, anchor=anc, weight=600)}</g>'
        )
    return (
        f'<g><path d="M{x:g},{y:g}V{ty:g}H{base:.1f}" fill="none" stroke="{col}" stroke-width="1.7" stroke-linejoin="round"/>'
        f'<path d="M{tip:.1f},{ty:g}L{base:.1f},{ty - 3.6:.1f}L{base:.1f},{ty + 3.6:.1f}Z" fill="{col}"/>{lbl}</g>'
    )


def dna_locus(x, y, w, tss_x=None, direction=1, label="", color="#6366F1", eid="", sr=""):
    """Render a double-stranded DNA track with rungs and optional bent promoter TSS."""
    col = _hex(color)
    rungs = "".join(
        f"M{rx:.1f},{y:.1f}V{y + 6.0:.1f}"
        for rx in (x + i * 10.0 for i in range(1, max(2, int(w // 10))))
        if rx < x + w - 2.0
    )
    if tss_x is not None:
        tss = promoter_tss(tss_x, y, label=label, direction=direction, color=col)
    else:
        tss = _txt(x + w / 2.0, y - 6.0, fmt_chem(label, 9.5), 9.5, col, weight=600) if label else ""
    body = (
        f'<path d="M{x:.1f},{y:.1f}H{x + w:.1f}M{x:.1f},{y + 6.0:.1f}H{x + w:.1f}" '
        f'fill="none" stroke="{col}" stroke-width="1.7" stroke-linecap="round"/>'
        f'<path d="{rungs}" fill="none" stroke="{col}" stroke-width="0.9" opacity="0.55"/>'
        f"{tss}"
    )
    if eid:
        clean_dl = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(label or eid))).strip()
        sa = f' data-source-ref="{esc(sr)}"' if sr else ""
        bbox_anchor = _rect(x, y - 4.0, w, 14.0, "none")
        return (
            f'<g id="node-{esc(_safe_id(eid))}" data-entity-id="{esc(eid)}" '
            f'data-kind="dna" data-dna-locus="1" data-label="{esc(clean_dl)}"{sa}>{bbox_anchor}{body}</g>'
        )
    return f'<g data-dna-locus="1">{body}</g>'


def edge_label(x, y, txt, fs=9.8, color="#334155", bg="#FFFFFF", italic=False):
    """Render a crisp haloed edge label."""
    ew, eh = max(18.0, _text_w(txt, fs) + 8.0), fs + 5.0
    return (
        f'<g data-halo="1">{_rect(x - ew / 2.0, y - eh / 2.0, ew, eh, bg, rx=3, fop=0.93, halo=True)}'
        f'{_txt(x, y + fs * 0.34, fmt_chem(txt, fs), fs, color, italic=italic)}</g>'
    )


def _fmt_chem_seg(seg, fs, offset=0.0):
    wb, we = r"(?<!\w)", r"(?![\w+-])"
    text = seg.replace("+/-", "\u00b1").replace(" -> ", " \u2192 ")
    rules = (
        (r"(?<![A-Za-z_])u(M|g|L|mol)\b", "\u00b5\\1"),
        (r"(\d(?:\.\d+)?)\s*[xX\u00d7]\s*10\^?([+\-\u2212]?\d+)", "\\1\u00d710^{\\2}"),
        (wb + r"(O)(2)\^?(\d?[+-])" + we, r"\1_{\2}^{\3}"),
        (wb + r"(NH|NO|SO|PO|HCO)([234])\^?(\d?[+-])" + we, r"\1_{\2}^{\3}"),
        (r"\^([+\-\u2212]?\d+[+-]?|[+-]+|[A-Za-z\d]+)", r"^{\1}"),
        (
            wb + r"(?:H2O2?|CO2|O2|N2|H2S?|NH3|CoQ10(?:H2)?|FADH2|IP3|PIP[23]|[IELG]C50|[EL]D50)" + we,
            lambda m: re.sub(r"\d+", r"_{\g<0>}", m.group(0)),
        ),
        (wb + r"([A-Z][a-z]|S)([23][+-])" + we, r"\1^{\2}"),
        (wb + r"([A-Z][A-Za-z\d]{0,9})(-/-|\+/+)(?=$|[\s,;)\]}])", r"\1^{\2}"),
        (wb + r"([A-Z][A-Za-z\d]{0,9})([+-]{1,2})(?=$|[\s/,;:)\]}])", r"\1^{\2}"),
        (
            wb + r"P_([a-z][A-Za-z\d]{1,7})\b",
            lambda m: m.group(0) if m.group(1) in _PROMOTER_SKIP else f"P_{{{m.group(1)}}}",
        ),
    )
    for pat, repl in rules:
        text = re.sub(pat, repl, text)
    sf, out = max(9.0, round(fs * 0.78, 1)), []
    for tok in re.split(r"([_^]\{[^}]+\})", text):
        if not tok:
            continue
        is_sc = tok[:2] in ("^{", "_{")
        dz = round(((-fs * 0.26 if tok[0] == "^" else fs * 0.19) if is_sc else 0.0) - offset, 1)
        offset = round(offset + dz, 1)
        attrs = (f' font-size="{sf:g}"' if is_sc else "") + (f' dy="{dz:g}"' if dz else "")
        inner = tok[2:-1] if is_sc else tok
        if is_sc and tok[0] == "^" and re.match(r"^-\d+$", inner):
            inner = inner.replace("-", "\u2212")
        out.append(f"<tspan{attrs}>{esc(inner)}</tspan>" if attrs else esc(inner))
    return "".join(out), offset


def fmt_chem(s, fs=11.0):
    """Format inline biological text with chemical subscripts, superscripts, and italics."""
    text = re.sub(r"(?<![\w*])\*([A-Za-z][A-Za-z0-9-]{1,18})\*(?![\w*])", r"<i>\1</i>", str(s or ""))
    if not re.search(r"<i(?:\s[^>]*)?>", text, re.I):
        return _fmt_chem_seg(text, fs)[0]
    out, offset = [], 0.0
    for part in re.split(r"(<i(?:\s[^>]*)?>.*?</i>)", text, flags=re.I | re.S):
        if not part:
            continue
        match = re.match(r"^<i(?:\s[^>]*)?>(.*)</i>$", part, flags=re.I | re.S)
        chunk, offset = _fmt_chem_seg(match.group(1) if match else part, fs, offset)
        out.append(f'<tspan font-style="italic">{chunk}</tspan>' if match else chunk)
    return "".join(out)


def _convert_text_html(inner):
    if not re.search(r"</?(?:i|em|b|strong|sub|sup)(?=\s|>)", inner, re.I):
        return inner
    tok_re = re.compile(r"(</?(?:i|em|b|strong|sub|sup)(?:\s[^>]*)?>|<tspan(?:\s[^>]*)?>|</tspan>)", re.I)
    alias = {"em": "i", "strong": "b"}
    style = {"i": 'font-style="italic"', "b": 'font-weight="700"', "sub": 'font-size="9"', "sup": 'font-size="9"'}
    stack, cur_dy, out = [], 0.0, []

    def _tgt():
        for tag in reversed(stack):
            if tag in ("sub", "sup"):
                return 2.2 if tag == "sub" else -3.2
        return 0.0

    for tok in tok_re.split(inner):
        if not tok:
            continue
        om = re.match(r"^<(i|em|b|strong|sub|sup)(?:\s[^>]*)?>$", tok, re.I)
        if om:
            norm = alias.get(om.group(1).lower(), om.group(1).lower())
            stack.append(norm)
            dz = round(_tgt() - cur_dy, 1)
            cur_dy = round(cur_dy + dz, 1)
            out.append(f'<tspan {style[norm]}{f" dy={chr(34)}{dz:g}{chr(34)}" if dz else ""}>')
        elif (cm := re.match(r"^</(i|em|b|strong|sub|sup)\s*>$", tok, re.I)):
            norm = alias.get(cm.group(1).lower(), cm.group(1).lower())
            if norm in stack:
                while stack:
                    out.append("</tspan>")
                    if stack.pop() == norm:
                        break
        elif tok.lower().startswith("<tspan"):
            dm = re.search(r'\bdy="([^"]+)"', tok)
            if dm:
                try:
                    cur_dy = round(cur_dy + float(dm.group(1)), 1)
                except ValueError:
                    pass
                out.append(tok)
            else:
                dz = round(_tgt() - cur_dy, 1)
                cur_dy = round(cur_dy + dz, 1)
                out.append(tok[:-1] + f' dy="{dz:g}">' if dz else tok)
        elif tok.lower() == "</tspan>":
            out.append(tok)
        else:
            dz = round(_tgt() - cur_dy, 1)
            cur_dy = round(cur_dy + dz, 1)
            out.append(f'<tspan dy="{dz:g}">{tok}</tspan>' if dz else tok)

    out.extend("</tspan>" for _ in stack)
    return "".join(out)


_VALID_TEXT_TAG_RE = re.compile(r"(</?(?:tspan|text|i|em|b|strong|sub|sup|a)(?:\s[^<>]*)?/?>)", re.I)
_BARE_AMP_RE = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);)")


def _escape_raw_text_xml(inner):
    if "<" not in inner and ">" not in inner and "&" not in inner:
        return inner
    parts = _VALID_TEXT_TAG_RE.split(inner)
    for idx in range(0, len(parts), 2):
        seg = parts[idx]
        if seg:
            seg = _BARE_AMP_RE.sub("&amp;", seg)
            parts[idx] = seg.replace("<", "&lt;").replace(">", "&gt;")
    return "".join(parts)


def _fix_ht(body):
    return re.sub(
        r"(<text\b[^>]*?)(?<!/)>(.*?)(</text>)",
        lambda m: f"{m.group(1)}>{_convert_text_html(_escape_raw_text_xml(m.group(2)))}{m.group(3)}",
        body,
        flags=re.I | re.S,
    )


def ring_pts(x, y, rx, ry, n, start_deg=-90.0):
    """Return n (cx, cy, deg) anchor tuples around an ellipse."""
    if n <= 0:
        return []
    step = 360.0 / n
    return [
        (
            round(x + rx * math.cos(math.radians(start_deg + i * step)), 2),
            round(y + ry * math.sin(math.radians(start_deg + i * step)), 2),
            round(start_deg + i * step, 2),
        )
        for i in range(n)
    ]


def grid_pos(x, y, w, h, cols, rows, top_pad=42.0, pad_x=24.0, pad_y=20.0):
    """Return stateless (col, row) -> (cx, cy) mapper inside rectangle (x, y, w, h)."""
    c_n, r_n = max(1, int(cols)), max(1, int(rows))
    ux = max(10.0, float(w) - 2.0 * float(pad_x))
    uy = max(10.0, float(h) - float(top_pad) - float(pad_y))
    cw, rh = ux / c_n, uy / r_n

    def _at(col, row):
        cx = float(x) + float(pad_x) + (float(col) + 0.5) * cw
        cy = float(y) + float(top_pad) + (float(row) + 0.5) * rh
        return round(cx, 1), round(cy, 1)

    return _at


def _edge_hits_boxes(geom, boxes, skip_ids):
    pts = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", geom.d)]
    ts = tuple(i / 24.0 for i in range(2, 23))
    if "Q" in geom.d and len(pts) >= 6:
        x0, y0, cx, cy, x1, y1 = pts[:6]
        samples = [
            (
                (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1,
                (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1,
            )
            for t in ts
        ]
    else:
        x0, y0, x1, y1 = geom.sx, geom.sy, geom.ex, geom.ey
        samples = [
            (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            for t in ts
        ]
    hits = 0
    for key, box in boxes.items():
        if key in skip_ids or len(box) < 4:
            continue
        bx, by, bw, bh = float(box[0]), float(box[1]), float(box[2]), float(box[3])
        hx, hy = bw / 2.0 + 4.0, bh / 2.0 + 4.0
        if any(bx - hx <= px <= bx + hx and by - hy <= py <= by + hy for px, py in samples):
            hits += 1
    return hits


def auto_dock(boxes, src, dst, pad=5.0, curve=None, shapes=None):
    """Stateless obstacle-avoiding dock_edge over a plain {id: (cx, cy, w, h)} dict."""
    sh = shapes or {}
    s_box = boxes[src]
    s0 = sh.get(src, "rect")
    if isinstance(dst, (tuple, list)) and len(dst) == 2:
        return dock_edge(
            s_box[0], s_box[1], s_box[2], s_box[3],
            float(dst[0]), float(dst[1]), 0.0, 0.0,
            pad=pad, curve=float(curve or 0.0), shape0=s0,
        )
    if isinstance(dst, EdgeGeom):
        return dock_edge(
            s_box[0], s_box[1], s_box[2], s_box[3],
            dst.mx, dst.my, 0.0, 0.0,
            pad=pad, curve=float(curve or 0.0), shape0=s0,
        )
    d_box = boxes[dst]
    s1 = sh.get(dst, "rect")
    if curve is not None:
        return dock_edge(
            s_box[0], s_box[1], s_box[2], s_box[3],
            d_box[0], d_box[1], d_box[2], d_box[3],
            pad=pad, curve=float(curve), shape0=s0, shape1=s1,
        )
    skip = {src, dst}
    best = None
    for cand_c in (0.0, 36.0, -36.0, 68.0, -68.0, 104.0, -104.0):
        geom = dock_edge(
            s_box[0], s_box[1], s_box[2], s_box[3],
            d_box[0], d_box[1], d_box[2], d_box[3],
            pad=pad, curve=cand_c, shape0=s0, shape1=s1,
        )
        hits = _edge_hits_boxes(geom, boxes, skip)
        if hits == 0:
            return geom
        if best is None or hits < best[0]:
            best = (hits, geom)
    return best[1]


def _clip(cx, cy, w, h, ux, uy, pad, shape):
    hx, hy = max(0.0, w / 2.0), max(0.0, h / 2.0)
    if hx == 0.0 and hy == 0.0:
        return cx, cy
    if shape in ("ellipse", "circle", "oval"):
        denom = math.hypot(ux / hx if hx > 1e-12 else 0.0, uy / hy if hy > 1e-12 else 0.0)
        dist = 1.0 / denom if denom > 1e-12 else 0.0
    else:
        dist = min(
            hx / abs(ux) if abs(ux) > 1e-12 else float("inf"),
            hy / abs(uy) if abs(uy) > 1e-12 else float("inf"),
        )
    return cx + (dist + pad) * ux, cy + (dist + pad) * uy


def dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=5.0, curve=0.0, shape0="rect", shape1="rect"):
    """Compute cleanly docked start/end coordinates and SVG path between two nodes."""
    dist = math.hypot(x1 - x0, y1 - y0)
    if dist < 1e-9:
        return EdgeGeom(
            round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2),
            round(x0, 2), round(y0, 2), f"M{x0:.1f},{y0:.1f}L{x1:.1f},{y1:.1f}",
        )
    ux, uy = (x1 - x0) / dist, (y1 - y0) / dist
    if abs(curve) < 1e-9:
        sx, sy = _clip(x0, y0, w0, h0, ux, uy, pad, shape0)
        ex, ey = _clip(x1, y1, w1, h1, -ux, -uy, pad, shape1)
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        path = f"M{sx:.1f},{sy:.1f}L{ex:.1f},{ey:.1f}"
    elif abs(curve) >= 24.0:
        cx, cy = (x0 + x1) / 2.0 - uy * curve, (y0 + y1) / 2.0 + ux * curve
        d0 = math.hypot(cx - x0, cy - y0) or 1.0
        d1 = math.hypot(cx - x1, cy - y1) or 1.0
        sx, sy = _clip(x0, y0, w0, h0, (cx - x0) / d0, (cy - y0) / d0, pad, shape0)
        ex, ey = _clip(x1, y1, w1, h1, (cx - x1) / d1, (cy - y1) / d1, pad, shape1)
        mx, my = (sx + 2.0 * cx + ex) / 4.0, (sy + 2.0 * cy + ey) / 4.0
        path = f"M{sx:.1f},{sy:.1f}Q{cx:.1f},{cy:.1f} {ex:.1f},{ey:.1f}"
    else:
        sx, sy = _clip(x0, y0, w0, h0, ux, uy, pad, shape0)
        ex, ey = _clip(x1, y1, w1, h1, -ux, -uy, pad, shape1)
        cx, cy = (sx + ex) / 2.0 - uy * curve, (sy + ey) / 2.0 + ux * curve
        mx, my = (sx + 2.0 * cx + ex) / 4.0, (sy + 2.0 * cy + ey) / 4.0
        path = f"M{sx:.1f},{sy:.1f}Q{cx:.1f},{cy:.1f} {ex:.1f},{ey:.1f}"
    return EdgeGeom(round(sx, 2), round(sy, 2), round(ex, 2), round(ey, 2), round(mx, 2), round(my, 2), path)


def _weight_stroke_width(weight, pol):
    if weight is not None:
        try:
            wv = float(str(weight).strip().replace("\u2212", "-"))
            if math.isfinite(wv) and wv > 0.0:
                if wv <= 1.0:
                    return round(1.3 + 2.1 * wv, 2)
                return round(min(3.4, max(1.3, 1.2 + 0.55 * wv)), 2)
        except (TypeError, ValueError):
            pass
    return 2.0 if pol == "inhibition" else 1.7


def edge_parts(
    eid, src, dst, geom, polarity="activation", directness="direct", label="",
    color=None, width=None, sr="", label_dx=0.0, label_dy=0.0, weight=None,
    fs=9.8, evidence="", label_pos=None,
):
    """Return (path_svg, label_svg) so edges and haloed labels can sit on separate SVG layers."""
    pol = str(polarity or "activation").lower()
    dirn = str(directness or "direct").lower()
    dcol, me, ms = _POL_STYLE.get(pol, _POL_STYLE["activation"])
    col = _hex(color) if color else dcol
    sw = float(width) if width is not None else _weight_stroke_width(weight, pol)
    dash = (
        ' stroke-dasharray="6,4"' if dirn == "indirect" else
        ' stroke-dasharray="2.6,3.4"' if dirn == "hypothetical" else
        ' stroke-dasharray="5,4"' if pol == "unspecified" else ""
    )
    if isinstance(geom, EdgeGeom):
        d_str, sx, sy, ex, ey, mx, my = geom.d, geom.sx, geom.sy, geom.ex, geom.ey, geom.mx, geom.my
    else:
        d_str = str(geom)
        pts = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d_str)]
        sx, sy = (pts[0], pts[1]) if len(pts) >= 2 else (0.0, 0.0)
        ex, ey = (pts[-2], pts[-1]) if len(pts) >= 4 else (sx, sy)
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
    wa = f' data-weight="{esc(weight)}"' if weight is not None else ""
    la = f' data-label="{esc(label)}"' if label else ""
    eva = f' data-evidence="{esc(evidence)}"' if evidence else ""
    sra = f' data-source-ref="{esc(sr)}"' if sr else ""
    msa = f' marker-start="{ms}"' if ms else ""
    mea = f' marker-end="{me}"' if me else ""
    path = (
        f'<path id="edge-{esc(_safe_id(eid))}" data-edge-id="{esc(eid)}" '
        f'data-src="{esc(src)}" data-dst="{esc(dst)}" '
        f'data-polarity="{esc(pol)}" data-directness="{esc(dirn)}"{la}{wa}{eva}{sra} '
        f'd="{esc(d_str)}" fill="none" stroke="{col}" stroke-width="{sw:g}" '
        f'stroke-linecap="round"{dash}{msa}{mea}/>'
    )
    if not label:
        return path, ""
    lcol = col if pol == "inhibition" else "#334155"
    if label_pos is not None:
        lx, ly = float(label_pos[0]), float(label_pos[1])
    else:
        dx_e, dy_e = ex - sx, ey - sy
        elen = math.hypot(dx_e, dy_e)
        ldx, ldy = float(label_dx), float(label_dy)
        if elen < 78.0 and ldx == 0.0 and ldy == 0.0:
            eh = fs + 5.0
            ew = max(18.0, _text_w(label, fs) + 8.0)
            if abs(dx_e) >= abs(dy_e):
                ldy = -(eh / 2.0 + 7.5)
            else:
                ldx = max(14.0, ew / 2.0 + 9.0)
        lx, ly = mx + ldx, my + ldy
    return path, edge_label(lx, ly, label, fs=fs, color=lcol)


def edge_svg(
    eid, src, dst, geom, polarity="activation", directness="direct", label="",
    color=None, width=None, sr="", label_dx=0.0, label_dy=0.0, weight=None,
    fs=9.8, evidence="", split_label=False, label_pos=None,
):
    """Render a semantic biological edge (or return (path, label) when split_label=True)."""
    path, lbl = edge_parts(
        eid, src, dst, geom, polarity=polarity, directness=directness, label=label,
        color=color, width=width, sr=sr, label_dx=label_dx, label_dy=label_dy,
        weight=weight, fs=fs, evidence=evidence, label_pos=label_pos,
    )
    return (path, lbl) if split_label else (path + lbl)


def cofactor_parts(
    eid, target_geom, label, side="top", offset=28.0, span=40.0,
    color="#0F766E", sr="", direction="auto", target_edge="", label_pos=None,
    t_shift=0.0,
):
    """Return (path_svg, label_svg, (lx, ly, ew, eh)) for a metabolic cofactor arc."""
    dx, dy = target_geom.ex - target_geom.sx, target_geom.ey - target_geom.sy
    ln = math.hypot(dx, dy) or 1.0
    tx, ty = dx / ln, dy / ln
    nx, ny = -ty, tx
    if isinstance(side, (tuple, list)) and len(side) == 2:
        want = (float(side[0]), float(side[1]))
    else:
        want = {"top": (0, -1), "bottom": (0, 1), "left": (-1, 0), "right": (1, 0)}.get(side, (0, -1))
    if nx * want[0] + ny * want[1] < 0:
        nx, ny = -nx, -ny
    tmx = target_geom.mx + tx * float(t_shift)
    tmy = target_geom.my + ty * float(t_shift)
    hs = span / 2.0
    ax, ay = tmx - tx * hs + nx * offset, tmy - ty * hs + ny * offset
    bx, by = tmx + tx * hs + nx * offset, tmy + ty * hs + ny * offset
    cx, cy = tmx + nx * (8.0 - offset), tmy + ny * (8.0 - offset)
    is_pair = bool(re.search(r"->|\u2192|\u2194", str(label or "")))
    d_mode = str(direction or "auto").lower()
    if is_pair or d_mode == "pair":
        d_path = f"M{ax:.1f},{ay:.1f}Q{cx:.1f},{cy:.1f} {bx:.1f},{by:.1f}"
    else:
        is_in = d_mode == "in" or (
            d_mode == "auto"
            and bool(re.search(r"aspartate|glutamate|nh4|hco3|co2|h2o|atp|nadph|nadh|o2|donor|\+", str(label or ""), re.I))
            and not re.search(r"\b(pi|ppi|adp|amp|urea|fumarate|nadp)\b", str(label or ""), re.I)
        )
        mid_cx = tmx + nx * offset * 0.45
        mid_cy = tmy + ny * offset * 0.45
        d_path = (
            f"M{ax:.1f},{ay:.1f}Q{mid_cx:.1f},{mid_cy:.1f} {tmx:.1f},{tmy:.1f}"
            if is_in else
            f"M{tmx:.1f},{tmy:.1f}Q{mid_cx:.1f},{mid_cy:.1f} {bx:.1f},{by:.1f}"
        )
    te = target_edge or eid
    sra = f' data-source-ref="{esc(sr)}"' if sr else ""
    cla = f' data-label="{esc(label)}"' if label else ""
    path = (
        f'<path id="edge-{esc(_safe_id(eid))}" data-edge-id="{esc(eid)}" '
        f'data-src="{esc(te)}" data-dst="{esc(te)}" '
        f'data-polarity="conversion" data-directness="direct"{cla}{sra} '
        f'd="{d_path}" fill="none" stroke="{_hex(color)}" stroke-width="1.35" marker-end="url(#mk-conv)"/>'
    )
    ew = max(18.0, _text_w(label, 9.0) * 1.08 + 10.0)
    eh = 14.5
    if label_pos is not None:
        lx, ly = float(label_pos[0]), float(label_pos[1])
        lbl = edge_label(lx, ly, label, fs=9.0, color="#334155")
    elif abs(nx) > 0.65:
        anc = "end" if nx < 0 else "start"
        raw_lx = tmx + nx * (offset + 12.0)
        ly = tmy + ny * (offset + 12.0)
        rx = (raw_lx - ew + 5.0) if anc == "end" else (raw_lx - 5.0)
        lx = rx + ew / 2.0
        lbl = (
            f'<g data-halo="1">{_rect(rx, ly - eh / 2.0, ew, eh, "#FFFFFF", rx=3, fop=0.93, halo=True)}'
            f'{_txt(raw_lx, ly + 3.1, fmt_chem(label, 9.0), 9.0, "#334155", anchor=anc)}</g>'
        )
    else:
        lx = tmx + nx * (offset + 19.0)
        ly = tmy + ny * (offset + 19.0)
        lbl = edge_label(lx, ly, label, fs=9.0, color="#334155")
    return path, lbl, (lx, ly, ew, eh)


def cofactor_svg(
    eid, target_geom, label, side="top", offset=28.0, span=40.0,
    color="#0F766E", sr="", direction="auto", target_edge="",
    split_label=False, label_pos=None,
):
    """Render a metabolic cofactor entry/exit/pair arc attached to a reaction edge."""
    path, lbl, _ = cofactor_parts(
        eid, target_geom, label, side=side, offset=offset, span=span,
        color=color, sr=sr, direction=direction, target_edge=target_edge,
        label_pos=label_pos,
    )
    return (path, lbl) if split_label else (path + lbl)


def _fmt_fc_sub(label, sub, log2fc, show_fc):
    if not show_fc or log2fc is None or isinstance(log2fc, bool):
        return sub
    try:
        fv = float(str(log2fc).strip().replace("\u2212", "-"))
    except (TypeError, ValueError):
        return sub
    if not math.isfinite(fv):
        return sub
    hay = f"{label} {sub}".replace("\u2212", "-")
    if f"{abs(fv):.2f}" in hay or (f"{abs(fv):.1f}" in hay and re.search(r"[+-]\s*\d", hay)):
        return sub
    tag = f"+{fv:.2f}" if fv > 0 else (f"\u2212{abs(fv):.2f}" if fv < 0 else "0.00")
    return f"{sub} \u00b7 {tag}" if sub else f"log2FC {tag}"


def scaled_node_dims(w, h, size_scale=None, has_sub=False):
    """Apply clamped size_scale (0.82..1.30) gently to node width and height."""
    bw, bh = float(w), float(h)
    if size_scale is None or isinstance(size_scale, bool):
        return bw, bh
    try:
        sc = float(size_scale)
    except (TypeError, ValueError):
        return bw, bh
    if not math.isfinite(sc):
        return bw, bh
    sc = max(0.82, min(1.30, sc))
    h_sc = max(0.92, sc) if has_sub else sc
    return round(bw * sc, 1), round(bh * h_sc, 1)


def _node_box_dims(w, label, sub_disp, fs, auto_fit, pad_x=14.0):
    bw = float(w)
    lfs = float(fs)
    sfs = max(9.0, round(lfs * 0.78, 1))
    if not auto_fit:
        return bw, lfs, sfs
    cl = re.sub(r"<[^>]+>", "", str(label or "")).strip()
    cs = re.sub(r"<[^>]+>", "", str(sub_disp or "")).strip()
    avail = max(24.0, bw - pad_x)
    lw = _text_w(cl, lfs)
    if lw > avail and cl:
        lfs = max(8.8, round(lfs * avail / max(1.0, lw), 1))
    sw = _text_w(cs, sfs) if cs else 0.0
    if sw > avail and cs:
        sfs = max(7.6, round(sfs * avail / max(1.0, sw), 1))
    # Never silently widen caller's box (preserves exact dock_edge / auto_dock T-bar clearance)
    return bw, lfs, sfs


def _render_node_badges(bx, by, w, h, ptm="", lof=False, conflict="", significance=""):
    badges = []
    ptm_left = bx + w
    if ptm:
        pw = max(16.0, _text_w(ptm, 9.0) + 6.0)
        px, py = bx + w - pw / 2.0 - 2.0, by - 5.0
        ptm_left = px
        badges.append(
            _rect(px, py, pw, 14.0, "#FEF3C7", "#B45309", 1.0, 7.0)
            + _txt(px + pw / 2.0, py + 10.2, esc(ptm), 9.0, "#78350F", weight=700)
        )
    if significance:
        sig_str = str(significance).strip()
        sw_b = max(16.0, _text_w(sig_str, 8.8) + 6.0)
        sx = (ptm_left - sw_b - 3.0) if ptm else (bx + w - sw_b - 1.0)
        sy = by - 5.0
        badges.append(
            _rect(sx, sy, sw_b, 13.5, "#EEF2FF", "#4338CA", 0.95, 6.5)
            + _txt(sx + sw_b / 2.0, sy + 9.8, esc(sig_str), 8.8, "#312E81", weight=700)
        )
    if lof:
        badges.append(
            f'<circle cx="{bx + 2:.1f}" cy="{by + 1:.1f}" r="7.5" fill="#FEE2E2" stroke="#B91C1C" stroke-width="1.2"/>'
            + _txt(bx + 2.0, by + 4.4, "\u00d7", 10.0, "#991B1B", weight=700)
        )
    if conflict:
        badges.append(
            f'<circle cx="{bx + w - 2:.1f}" cy="{by + h - 1:.1f}" r="7.5" fill="#FEF9C3" stroke="#CA8A04" stroke-width="1.1"/>'
            + _txt(bx + w - 2.0, by + h + 2.2, "\u26a0", 9.5, "#854D0E", weight=700)
        )
    return "".join(badges)


def _node_silhouette(kind, bx, by, w, h, y_mid, box_fill, stroke, rx, accent_color, is_quant, na, qual_tint):
    """Build semantic vector shape silhouette strictly bounded within [bx..bx+w, by..by+h]."""
    k = str(kind or "protein").lower()
    if k in ("tf", "drug", "inhibitor", "agonist", "compound"):
        chamfer = min(12.0 if k in ("drug", "inhibitor", "agonist", "compound") else 10.0, w * 0.16, h * 0.42)
        pts = (
            f"{bx + chamfer:.1f},{by:.1f} {bx + w - chamfer:.1f},{by:.1f} "
            f"{bx + w:.1f},{y_mid:.1f} {bx + w - chamfer:.1f},{by + h:.1f} "
            f"{bx + chamfer:.1f},{by + h:.1f} {bx:.1f},{y_mid:.1f}"
        )
        # Invisible bbox rect first so SVG bounding-box extractors get exact (bx, by, w, h)
        anchor = _rect(bx, by, w, h, "none")
        poly = (
            f'<polygon points="{pts}" fill="{esc(box_fill)}" '
            f'stroke="{esc(stroke)}" stroke-width="1.45" stroke-linejoin="round"/>'
        )
        return anchor + poly, 0.0, chamfer * 1.4

    if k == "enzyme":
        erx = min(6.0, h / 2.0)
        main = _rect(bx, by, w, h, box_fill, stroke, 1.45, erx)
        bar_r = min(5.5, erx)
        bar_d = (
            f"M{bx + bar_r:.1f},{by + 0.7:.1f}V{by + h - 0.7:.1f}"
            f"A{bar_r:.1f},{bar_r:.1f} 0 0 1 {bx + 0.7:.1f},{by + h - bar_r:.1f}"
            f"V{by + bar_r:.1f}"
            f"A{bar_r:.1f},{bar_r:.1f} 0 0 1 {bx + bar_r:.1f},{by + 0.7:.1f}Z"
        )
        bar_col = "#0F766E" if not is_quant else "#334155"
        bar = f'<path d="{bar_d}" fill="{bar_col}" fill-opacity="{0.82 if not is_quant else 0.55}"/>'
        return main + bar, 2.2, 18.0

    if k in ("gene", "promoter", "mrna", "dna"):
        main = _rect(bx, by, w, h, box_fill, stroke, 1.5, 3.0)
        bar_d = (
            f"M{bx + 0.8:.1f},{by + 3.4:.1f}V{by + 2.4:.1f}"
            f"A2.0,2.0 0 0 1 {bx + 2.8:.1f},{by + 0.8:.1f}"
            f"H{bx + w - 2.8:.1f}"
            f"A2.0,2.0 0 0 1 {bx + w - 0.8:.1f},{by + 2.4:.1f}"
            f"V{by + 3.4:.1f}Z"
        )
        top_bar = f'<path d="{bar_d}" fill="{esc(accent_color)}" fill-opacity="{0.75 if not is_quant else 0.45}"/>'
        return main + top_bar, 0.0, 14.0

    if k in ("metabolite", "ion", "lipid", "cofactor"):
        mrx = min(h / 2.0, 22.0)
        return _rect(bx, by, w, h, box_fill, stroke, 1.4, mrx), 0.0, 18.0

    if k in ("cytokine", "ligand", "hormone", "chemokine"):
        return _rect(bx, by, w, h, box_fill, stroke, 1.4, h / 2.0), 0.0, 18.0

    if k in ("complex", "family"):
        back_fill = "#EDE9FE" if (qual_tint and not is_quant and not na) else "#F1F5F9"
        back = (
            f'<path d="{_rounded_rect_path(bx + 3.0, by - 3.0, w, h, 8.0)}" '
            f'fill="{back_fill}" stroke="{esc(stroke)}" stroke-width="1.05" opacity="0.82"/>'
        )
        front = _rect(bx, by, w, h, box_fill, stroke, 1.45, 8.0)
        return back + front, 0.0, 14.0

    if k in ("process", "phenotype", "outcome", "pathway"):
        outer = _rect(bx, by, w, h, box_fill, stroke, 1.5, 12.0)
        inner = _rect(bx + 2.8, by + 2.8, max(8.0, w - 5.6), max(8.0, h - 5.6), "none", stroke, 1.0, 9.5, op=0.45)
        return outer + inner, 0.0, 16.0

    if k == "cell":
        crx = min(20.0, h * 0.42)
        outer = _rect(bx, by, w, h, box_fill, stroke, 1.65, crx)
        inner = _rect(
            bx + 3.4, by + 3.4, max(8.0, w - 6.8), max(8.0, h - 6.8),
            "none", stroke, 1.0, max(4.0, crx - 3.2), op=0.52,
        )
        return outer + inner, 0.0, 18.0

    # protein / kinase / phosphatase / default: sleek rounded pill-capsule
    prx = min(14.0, h * 0.34) if rx == 8 else float(rx)
    main = _rect(bx, by, w, h, box_fill, stroke, 1.45, prx)
    spec = ""
    if not na and not is_quant and w > 2 * prx + 8.0:
        spec = (
            f'<path d="M{bx + prx:.1f},{by + 1.2:.1f}H{bx + w - prx:.1f}" '
            f'fill="none" stroke="#FFFFFF" stroke-width="1.0" opacity="0.58"/>'
        )
    return main + spec, 0.0, 14.0


def _prepare_gene_label(label, kind, italic_label):
    """Apply biological gene-symbol italicization convention safely."""
    k = str(kind or "protein").lower()
    raw = str(label or "")
    if k in ("metabolite", "ion", "lipid", "process", "phenotype", "outcome", "cell"):
        return raw, False
    if italic_label is True:
        return raw, True
    if italic_label is False:
        return raw, False
    # italic_label is None -> smart default
    if k in ("gene", "promoter"):
        prom_match = re.match(r"^(.+?)(\s+promoter\b.*)$", raw, flags=re.I)
        if prom_match:
            gene_tok, rest = prom_match.group(1), prom_match.group(2)
            if not re.search(r"<i\b|\*[^*]+\*", gene_tok, re.I):
                return f"<i>{gene_tok}</i>{rest}", False
            return raw, False
        if k == "gene":
            return raw, True
    return raw, False


def node_box(
    eid, x, y, w, h, label, sub="", kind="protein", fill=None, stroke=None, rx=8,
    log2fc=None, vlim=3.5, padj=None, is_na=False, lof=False, ptm="", conflict="",
    sr="", italic_label=None, fs=12.0, auto_fit=True, show_fc=True,
    qual_tint=True, species="", aliases=None, authority_id="", significance="",
    size_scale=None,
):
    """Render a semantic biological node with kind-specific vector silhouette, badges, and WCAG contrast."""
    k = str(kind or "protein").lower()
    na = bool(is_na)
    mapped = rdbu_r(log2fc, vlim) if (not na and log2fc is not None) else None
    is_quant = mapped is not None and not mapped.startswith("url(")

    if na or (mapped is not None and mapped.startswith("url(")):
        box_fill, fg, na, halo = "url(#pat-na-hatch)", "#0F172A", True, True
    elif is_quant:
        box_fill, fg, halo = mapped, text_on(mapped), False
    else:
        if fill:
            box_fill = fill
        elif qual_tint:
            grad_id = _KIND_TO_GRAD.get(k, "grad-protein")
            box_fill = f"url(#{grad_id})"
        else:
            box_fill = "#F8FAFC"
        fg, halo = text_on(box_fill), False

    kind_stroke = _KIND_STROKES.get(k, "#334155")
    eff_stroke = stroke if stroke is not None else ("#334155" if is_quant else kind_stroke)

    sub_disp = _fmt_fc_sub(label, sub, log2fc, show_fc and not na)
    w, h = scaled_node_dims(w, h, size_scale=size_scale, has_sub=bool(sub_disp))
    disp_label, eff_it = _prepare_gene_label(label, k, italic_label)

    # First pass for silhouette horizontal padding
    bx, by = x - w / 2.0, y - h / 2.0
    shape_svg, text_dx, pad_x = _node_silhouette(
        k, bx, by, w, h, y, box_fill, eff_stroke, rx, kind_stroke, is_quant, na, qual_tint,
    )
    w, fs, sfs = _node_box_dims(w, label, sub_disp, fs, auto_fit, pad_x=pad_x)

    clean_label = re.sub(r"(?<![\w*])\*([A-Za-z][A-Za-z0-9-]{1,18})\*(?![\w*])", r"\1", str(label or ""))
    clean_label = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", clean_label)).strip() or str(eid)
    alias_str = (
        ";".join(str(a).strip() for a in aliases if str(a).strip())
        if isinstance(aliases, (list, tuple, set)) else str(aliases or "").strip()
    )

    pairs = [("entity-id", eid), ("kind", k), ("label", clean_label)]
    if log2fc is not None and not na:
        pairs.append(("log2fc", f"{float(str(log2fc).strip().replace(chr(0x2212), '-')):g}"))
    for attr_k, attr_v in (
        ("padj", padj),
        ("is-na", "true" if na else None),
        ("lof", "true" if lof else None),
        ("ptm", ptm or None),
        ("conflict", conflict or None),
        ("species", species or None),
        ("aliases", alias_str or None),
        ("authority-id", authority_id or None),
        ("significance", significance or None),
        ("size-scale", f"{float(size_scale):g}" if (size_scale is not None and not isinstance(size_scale, bool)) else None),
        ("source-ref", sr or None),
    ):
        if attr_v is not None:
            pairs.append((attr_k, attr_v))
    attr_str = " ".join(f'data-{attr_k}="{esc(attr_v)}"' for attr_k, attr_v in pairs)

    tx = x + text_dx
    halo_svg = ""
    if halo:
        tw = max(
            _text_w(clean_label, fs),
            _text_w(re.sub(r"<[^>]+>", "", sub_disp), sfs) if sub_disp else 0.0,
        )
        hw = min(max(12.0, w - 8.0), max(22.0, tw + 10.0))
        hh = min(max(12.0, h - 6.0), (fs + sfs + 8.0) if sub_disp else (fs + 5.0))
        halo_svg = _rect(tx - hw / 2.0, y - hh / 2.0, hw, hh, "#FFFFFF", rx=3, fop=0.93, halo=True)

    if sub_disp:
        sfg = "#E2E8F0" if fg == "#FFFFFF" else "#475569"
        sfg = sfg if (halo or contrast_ratio(sfg, box_fill) >= 4.5) else fg
        if h >= 42.0:
            y_lbl = y - sfs * 0.42
            y_sub = y + fs * 0.86
        else:
            y_lbl = y - sfs * 0.30
            y_sub = y + fs * 0.72
        sub_svg = _txt(tx, y_sub, fmt_chem(sub_disp, sfs), sfs, sfg)
    else:
        y_lbl, sub_svg = y + fs * 0.35, ""

    badges_svg = _render_node_badges(
        bx, by, w, h, ptm=ptm, lof=lof, conflict=conflict, significance=significance,
    )
    return (
        f'<g id="node-{esc(_safe_id(eid))}" {attr_str}>{shape_svg}{halo_svg}'
        f'{_txt(tx, y_lbl, fmt_chem(disp_label, fs), fs, fg, weight=700, italic=eff_it)}'
        f'{sub_svg}{badges_svg}</g>'
    )


def polarity_legend(
    x, y, kinds, cols=2, title="", lang="en", col_w=148.0, row_h=20.0,
    indirect=False, hypothetical=False,
):
    """Render an edge-polarity legend synchronized with used markers."""
    global _LEG_C
    pols = list(dict.fromkeys(str(k).lower() for k in (kinds or ()) if str(k).lower() in _POL_STYLE))
    ll = str(lang or "en").lower()

    def _lbl(en, zh):
        if ll in ("zh-en", "bilingual", "bi"):
            return f"{zh} {en}"
        return zh if ll.startswith("zh") else en

    items = []
    for pol in pols:
        col, me, ms = _POL_STYLE[pol]
        sw = 2.0 if pol == "inhibition" else 1.7
        en, zh = _POL_LABELS.get(pol, (pol, pol))
        items.append((col, sw, "5,4" if pol == "unspecified" else "", me, ms, _lbl(en, zh)))
    if indirect:
        ind_me = "url(#mk-act)" if "activation" in pols else ""
        items.append(("#475569", 1.7, "6,4", ind_me, "", _lbl("indirect", "间接作用")))
    if hypothetical:
        items.append(("#64748B", 1.7, "2.6,3.4", "", "", _lbl("hypothetical", "推测")))
    if not items:
        return ""
    max_lw = max(_text_w(item[5], 9.6) for item in items)
    eff_col_w = max(float(col_w), round(max_lw + 58.0, 1))
    nc = max(1, int(cols))
    parts = []
    y0 = float(y)
    if title:
        parts.append(_txt(x, y0, esc(title), 10.2, "#0F172A", anchor="start", weight=700))
        y0 += 16.0
    for idx, (col, sw, dash, me, ms, text) in enumerate(items):
        row, col_i = divmod(idx, nc)
        ix, iy = float(x) + col_i * eff_col_w, y0 + row * float(row_h)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        msa = f' marker-start="{ms}"' if ms else ""
        mea = f' marker-end="{me}"' if me else ""
        parts.append(
            f'<line x1="{ix:.1f}" y1="{iy:.1f}" x2="{ix + 34.0:.1f}" y2="{iy:.1f}" '
            f'stroke="{col}" stroke-width="{sw:g}" stroke-linecap="round"{da}{msa}{mea}/>'
            f'{_txt(ix + 42.0, iy + 3.5, esc(text), 9.6, "#334155", anchor="start")}'
        )
    _LEG_C += 1
    lid = "legend-polarity" if _LEG_C == 1 else f"legend-polarity-{_LEG_C}"
    return f'<g id="{lid}" data-legend-group="polarity">{"".join(parts)}</g>'


def legend_badge(kind, x, y, label="", text=""):
    """Render a legend item for LOF, PTM, conflict, significance, or NA hatch."""
    k = str(kind or "").lower()
    if k == "lof":
        glyph = (
            f'<circle cx="{x + 9:.1f}" cy="{y:.1f}" r="7.5" fill="#FEE2E2" stroke="#B91C1C" stroke-width="1.2"/>'
            + _txt(x + 9.0, y + 3.4, "\u00d7", 10.0, "#991B1B", weight=700)
        )
        lg, tx = "lof", x + 24.0
    elif k == "ptm":
        pt = text or "P"
        if len(pt) > 12 and " " in pt:
            label = f"{label} ({pt})" if label else pt
            pt = "P"
        pw = max(16.0, _text_w(pt, 9.0) + 6.0)
        glyph = (
            _rect(x, y - 7.0, pw, 14.0, "#FEF3C7", "#B45309", 1.0, 7.0)
            + _txt(x + pw / 2.0, y + 3.2, esc(pt), 9.0, "#78350F", weight=700)
        )
        lg, tx = "ptm", x + pw + 7.0
    elif k == "conflict":
        glyph = (
            f'<circle cx="{x + 9:.1f}" cy="{y:.1f}" r="7.5" fill="#FEF9C3" stroke="#CA8A04" stroke-width="1.1"/>'
            + _txt(x + 9.0, y + 3.2, "\u26a0", 9.5, "#854D0E", weight=700)
        )
        lg, tx = "conflict", x + 24.0
    elif k == "significance":
        sig = text or "*"
        pw = max(16.0, _text_w(sig, 8.8) + 6.0)
        glyph = (
            _rect(x, y - 6.8, pw, 13.5, "#EEF2FF", "#4338CA", 0.95, 6.5)
            + _txt(x + pw / 2.0, y + 3.1, esc(sig), 8.8, "#312E81", weight=700)
        )
        lg, tx = "significance", x + pw + 7.0
    else:
        glyph = _rect(x, y - 7.0, 26.0, 14.0, "url(#pat-na-hatch)", "#64748B", 0.9, 3.0)
        lg, tx = "is_na", x + 33.0
    lt = _txt(tx, y + 3.5, fmt_chem(label, 9.8), 9.8, "#334155", anchor="start") if label else ""
    return f'<g data-legend-group="{lg}">{glyph}{lt}</g>'


def colorbar(x, y, w, h, vlim=3.5, label="log2FC"):
    """Render a quantitative RdBu_r colorbar legend widget."""
    vl, yb = abs(float(vlim)) or 1.0, y + h
    neg_lbl = f"\u2212{vl:g}"
    ttl = _txt(x + w / 2.0, y - 5.0, fmt_chem(label, 9.5), 9.5, "#1E293B", weight=600) if label else ""
    return (
        f'<g data-legend-group="quant">{ttl}{_rect(x, y, w, h, "url(#grad-rdbu)", "#64748B", 0.8, 2)}'
        f'<path d="M{x:g},{yb:g}v3M{x + w / 2:.1f},{yb:g}v3M{x + w:g},{yb:g}v3" stroke="#475569" stroke-width="0.9"/>'
        f'{_txt(x, yb + 12.0, neg_lbl, 9.0, "#334155", "start")}'
        f'{_txt(x + w / 2.0, yb + 12.0, "0", 9.0, "#334155")}'
        f'{_txt(x + w, yb + 12.0, f"+{vl:g}", 9.0, "#334155", "end")}</g>'
    )


def _mini_shape_icon(kind, x, y):
    k = str(kind or "protein").lower()
    col = _KIND_STROKES.get(k, "#334155")
    fill = f"url(#{_KIND_TO_GRAD.get(k, 'grad-protein')})"
    if k in ("tf", "drug"):
        ch = 4.5
        pts = f"{x + ch:.1f},{y - 6:.1f} {x + 22 - ch:.1f},{y - 6:.1f} {x + 22:.1f},{y:.1f} {x + 22 - ch:.1f},{y + 6:.1f} {x + ch:.1f},{y + 6:.1f} {x:.1f},{y:.1f}"
        return f'<polygon points="{pts}" fill="{fill}" stroke="{col}" stroke-width="1.1"/>'
    if k == "enzyme":
        return _rect(x, y - 6, 22, 12, fill, col, 1.1, 3) + f'<path d="M{x + 3:.1f},{y - 5.5:.1f}V{y + 5.5:.1f}H{x + 0.8:.1f}V{y - 5.5:.1f}Z" fill="#0F766E"/>'
    if k == "gene":
        return _rect(x, y - 6, 22, 12, fill, col, 1.1, 1.5) + f'<path d="M{x + 0.6:.1f},{y - 3.6:.1f}V{y - 5.4:.1f}H{x + 21.4:.1f}V{y - 3.6:.1f}Z" fill="#A16207"/>'
    if k in ("metabolite", "cytokine"):
        return _rect(x, y - 6, 22, 12, fill, col, 1.1, 6.0)
    if k == "complex":
        return _rect(x + 2, y - 8, 20, 11, "#EDE9FE", col, 0.9, 3) + _rect(x, y - 5.5, 20, 11, fill, col, 1.1, 3)
    if k == "process":
        return _rect(x, y - 6, 22, 12, fill, col, 1.1, 4.5) + _rect(x + 2, y - 4, 18, 8, "none", col, 0.8, 3, op=0.5)
    if k == "receptor":
        return f'<path d="M{x + 4:.1f},{y - 6:.1f}Q{x + 7:.1f},{y:.1f} {x + 7:.1f},{y + 6:.1f}M{x + 16:.1f},{y - 6:.1f}Q{x + 13:.1f},{y:.1f} {x + 13:.1f},{y + 6:.1f}" fill="none" stroke="#4C1D95" stroke-width="2.0" stroke-linecap="round"/>'
    if k == "transporter":
        return _rect(x + 2, y - 6, 7, 12, "url(#grad-metabolite)", "#0369A1", 1.0, 3) + _rect(x + 13, y - 6, 7, 12, "url(#grad-metabolite)", "#0369A1", 1.0, 3)
    return _rect(x, y - 6, 22, 12, fill, col, 1.1, 5.0)


def auto_legend_box(
    svg_body, x, y, cols=2, lang="auto", vlim=None, quant_label="log2FC",
    max_w=None, show_shapes=False,
):
    """Scan drawn SVG fragments and build a 1:1 synced collision-free legend returning (svg, height)."""
    global _AUTO_LEG_C
    body = str(svg_body or "")

    # Auto-detect language
    eff_lang = str(lang or "auto").lower()
    if eff_lang == "auto":
        cjk_n = len(re.findall(r"[\u4e00-\u9fff]", re.sub(r"<[^>]+>", " ", body)))
        eff_lang = "zh" if cjk_n >= 6 else "en"

    def _lbl(en, zh):
        if eff_lang in ("zh-en", "bilingual", "bi"):
            return f"{zh} {en}"
        return zh if eff_lang.startswith("zh") else en

    # Scan edge tags for exact marker + polarity + directness + weight parity
    pols_used: list[str] = []
    seen_pols: set[str] = set()
    has_indirect = False
    has_hypothetical = False
    has_weight = False
    for tag_m in re.finditer(r"<[^>]+data-edge-id=\"[^\"]+\"[^>]*>", body):
        tag_str = tag_m.group(0)
        mk_matches = re.findall(
            r"url\(\s*#(mk-(?:act|inh|cat|conv|rev-e|trans|bind|rec|cleave))(?:-[0-9a-f]{6})?\s*\)",
            tag_str,
        )
        for mk in mk_matches:
            mapped_p = _MARKER_TO_POL.get(mk)
            if mapped_p and mapped_p not in seen_pols:
                seen_pols.add(mapped_p)
                pols_used.append(mapped_p)
        pm = re.search(r'data-polarity="([^"]+)"', tag_str)
        if pm and pm.group(1).lower() == "unspecified" and "unspecified" not in seen_pols:
            seen_pols.add("unspecified")
            pols_used.append("unspecified")
        dm = re.search(r'data-directness="([^"]+)"', tag_str)
        if dm:
            dv = dm.group(1).lower()
            if dv == "indirect":
                has_indirect = True
            elif dv == "hypothetical":
                has_hypothetical = True
        if 'data-weight="' in tag_str:
            has_weight = True

    fc_vals = [
        abs(float(val.replace("\u2212", "-")))
        for val in re.findall(r'data-log2fc="([^"]+)"', body)
        if re.fullmatch(r"[+\-\u2212]?\d+(?:\.\d+)?", val.strip())
    ]
    has_quant = bool(fc_vals)
    has_na = 'data-is-na="true"' in body
    has_lof = 'data-lof="true"' in body
    ptm_vals = list(dict.fromkeys(re.findall(r'data-ptm="([^"]+)"', body)))
    has_ptm = bool(ptm_vals)
    has_conflict = bool(re.search(r'data-conflict="[^"]+"', body))
    sig_vals = list(dict.fromkeys(re.findall(r'data-significance="([^"]+)"', body)))
    has_sig = bool(sig_vals)
    has_size_scale = bool(re.search(r'data-size-scale="[^"]+"', body))

    eff_vlim = vlim
    if has_quant and eff_vlim is None:
        eff_vlim = max(1.0, math.ceil(max(fc_vals) * 2.0) / 2.0)

    avail_w = float(max_w) if max_w else 920.0
    parts = []
    cur_y = float(y)

    # Row block 1: Polarity items
    pol_item_count = len(pols_used) + int(has_indirect) + int(has_hypothetical)
    if pol_item_count > 0:
        sample_labels = [
            _lbl(*_POL_LABELS.get(p, (p, p))) for p in pols_used
        ]
        if has_indirect:
            sample_labels.append(_lbl("indirect", "间接作用"))
        if has_hypothetical:
            sample_labels.append(_lbl("hypothetical", "推测"))
        est_col_w = max(124.0, round(max(_text_w(s, 9.6) for s in sample_labels) + 56.0, 1))
        if max_w:
            eff_cols = max(1, min(pol_item_count, int(avail_w // est_col_w)))
        else:
            eff_cols = max(1, int(cols))
        row_h = 20.0
        parts.append(
            polarity_legend(
                x, cur_y + 8.0, pols_used, cols=eff_cols, lang=eff_lang,
                col_w=est_col_w, row_h=row_h, indirect=has_indirect, hypothetical=has_hypothetical,
            )
        )
        n_rows = math.ceil(pol_item_count / eff_cols)
        cur_y += n_rows * row_h + 10.0

    # Row block 2: Quantitative colorbar + badges + weight + size_scale wrapped neatly within avail_w
    widgets: list[tuple[float, float, callable]] = []
    if has_quant:
        cb_w = min(190.0, max(130.0, avail_w * 0.25))
        widgets.append((cb_w + 18.0, 34.0, lambda wx, wy, cw=cb_w: colorbar(wx, wy + 7.0, cw, 11.0, vlim=eff_vlim, label=quant_label)))
    if has_na:
        lbl_t = _lbl("Not measured (NA)", "未检测 (NA)")
        widgets.append((_text_w(lbl_t, 9.8) + 46.0, 22.0, lambda wx, wy, lt=lbl_t: legend_badge("is_na", wx, wy + 12.0, label=lt)))
    if has_lof:
        lbl_t = _lbl("Loss-of-function (LOF)", "功能缺失 (LOF)")
        widgets.append((_text_w(lbl_t, 9.8) + 38.0, 22.0, lambda wx, wy, lt=lbl_t: legend_badge("lof", wx, wy + 12.0, label=lt)))
    if has_ptm:
        short_ptm = ptm_vals[0] if len(ptm_vals[0]) <= 6 else "P"
        extra_ptm = ", ".join(ptm_vals[:3])
        lbl_t = _lbl(f"PTM ({extra_ptm})", f"修饰 ({extra_ptm})")
        widgets.append((_text_w(lbl_t, 9.8) + max(24.0, _text_w(short_ptm, 9.0) + 18.0), 22.0, lambda wx, wy, lt=lbl_t, pt=short_ptm: legend_badge("ptm", wx, wy + 12.0, label=lt, text=pt)))
    if has_conflict:
        lbl_t = _lbl("Literature / data conflict", "数据冲突")
        widgets.append((_text_w(lbl_t, 9.8) + 38.0, 22.0, lambda wx, wy, lt=lbl_t: legend_badge("conflict", wx, wy + 12.0, label=lt)))
    if has_sig:
        short_sig = sig_vals[0] if len(sig_vals[0]) <= 4 else "*"
        lbl_t = _lbl("Statistically significant", "统计学显著")
        widgets.append((_text_w(lbl_t, 9.8) + max(24.0, _text_w(short_sig, 8.8) + 18.0), 22.0, lambda wx, wy, lt=lbl_t, sg=short_sig: legend_badge("significance", wx, wy + 12.0, label=lt, text=sg)))
    if has_weight:
        lbl_t = _lbl("Edge weight / flux", "边权重")
        ww = _text_w(lbl_t, 9.6) + 64.0

        def _weight_w(wx, wy, lt=lbl_t):
            return (
                f'<g data-legend-group="weight">'
                f'<line x1="{wx:.1f}" y1="{wy + 9.0:.1f}" x2="{wx + 20.0:.1f}" y2="{wy + 9.0:.1f}" stroke="#475569" stroke-width="1.3" stroke-linecap="round"/>'
                f'<line x1="{wx + 26.0:.1f}" y1="{wy + 9.0:.1f}" x2="{wx + 48.0:.1f}" y2="{wy + 9.0:.1f}" stroke="#1E293B" stroke-width="3.2" stroke-linecap="round"/>'
                f'{_txt(wx + 55.0, wy + 12.5, esc(lt), 9.6, "#334155", anchor="start")}</g>'
            )

        widgets.append((ww, 22.0, _weight_w))
    if has_size_scale:
        lbl_t = _lbl("Node size scale", "节点尺度")
        sw_w = _text_w(lbl_t, 9.6) + 58.0

        def _size_w(wx, wy, lt=lbl_t):
            return (
                f'<g data-legend-group="size_scale">'
                f'{_rect(wx, wy + 6.0, 14.0, 9.0, "#F1F5F9", "#475569", 1.0, 3.0)}'
                f'{_rect(wx + 19.0, wy + 3.0, 22.0, 14.0, "#F1F5F9", "#475569", 1.1, 4.0)}'
                f'{_txt(wx + 48.0, wy + 13.5, esc(lt), 9.6, "#334155", anchor="start")}</g>'
            )

        widgets.append((sw_w, 22.0, _size_w))

    if widgets:
        cur_x = float(x)
        row_max_h = 0.0
        for item_w, item_h, builder in widgets:
            if cur_x > float(x) + 1.0 and cur_x + item_w > float(x) + avail_w:
                cur_y += row_max_h + 8.0
                cur_x = float(x)
                row_max_h = 0.0
            parts.append(builder(cur_x, cur_y))
            cur_x += item_w + 14.0
            row_max_h = max(row_max_h, item_h)
        cur_y += row_max_h + 6.0

    # Row block 3: Optional semantic node-shape key
    if show_shapes:
        kinds_seen = list(dict.fromkeys(
            k.lower() for k in re.findall(r'data-entity-id="[^"]+"[^>]*data-kind="([^"]+)"', body)
            if k.lower() in _KIND_LABELS
        ))
        if kinds_seen:
            shape_items = []
            cur_x = float(x)
            row_y = cur_y + 10.0
            for k in kinds_seen:
                k_lbl = _lbl(*_KIND_LABELS[k])
                iw = _text_w(k_lbl, 9.4) + 34.0
                if cur_x > float(x) + 1.0 and cur_x + iw > float(x) + avail_w:
                    row_y += 20.0
                    cur_x = float(x)
                shape_items.append(
                    _mini_shape_icon(k, cur_x, row_y)
                    + _txt(cur_x + 28.0, row_y + 3.4, esc(k_lbl), 9.4, "#334155", anchor="start")
                )
                cur_x += iw + 12.0
            parts.append(f'<g data-legend-group="kind">{"".join(shape_items)}</g>')
            cur_y = row_y + 14.0

    if not parts:
        return "", 0.0
    _AUTO_LEG_C += 1
    aid = "auto-legend" if _AUTO_LEG_C == 1 else f"auto-legend-{_AUTO_LEG_C}"
    total_h = max(20.0, round(cur_y - float(y), 1))
    return f'<g id="{aid}">{"".join(parts)}</g>', total_h


def auto_legend(
    svg_body, x, y, cols=2, lang="auto", vlim=None, quant_label="log2FC",
    max_w=None, show_shapes=False,
):
    """Scan drawn SVG fragments and emit a compact 1:1 synced legend <g id='auto-legend'>."""
    svg, _ = auto_legend_box(
        svg_body, x, y, cols=cols, lang=lang, vlim=vlim,
        quant_label=quant_label, max_w=max_w, show_shapes=show_shapes,
    )
    return svg


def embed_mpl(fig, x, y, w, h, prefix=None, lang=None, transparent=True):
    """Embed a Matplotlib figure as scoped pure vector SVG inside a biological diagram."""
    global _MC
    _MC += 1
    os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "mpl"))
    import matplotlib as mpl

    has_cjk = False
    for tobj in fig.findobj(mpl.text.Text):
        txt = tobj.get_text()
        if "\n" in txt:
            tobj.set_linespacing(max(tobj._linespacing, 1.48))
        if re.search(r"[\u4e00-\u9fff]", txt):
            has_cjk = True
        fams = [str(f).lower() for f in (tobj.get_fontfamily() or ())]
        if not any(k in f for f in fams for k in ("mono", "courier", "consolas", "serif")):
            tobj.set_fontfamily("sans-serif")
    use_zh = (lang is not None and "zh" in str(lang).lower()) or (lang is None and has_cjk)
    raw_p = f"mpl{_MC}" if not prefix or (prefix == "mpl" and _MC > 1) else str(prefix)
    pref = f"m_{re.sub(r'[^A-Za-z0-9_]', '_', raw_p)}_"
    named = [f.strip(" '") for f in FONT_SANS.split(",") if f.strip(" '") != "sans-serif"]
    chain = (named[4:] + named[:4] if use_zh else named) + ["sans-serif"]

    if transparent:
        fig.patch.set_facecolor("none")
        fig.patch.set_alpha(0.0)
    buf = io.BytesIO()
    rc = {
        "svg.fonttype": "none",
        "axes.unicode_minus": False,
        "font.family": "sans-serif",
        "font.sans-serif": chain,
    }
    save_kw = {"format": "svg", "bbox_inches": "tight"}
    if transparent:
        save_kw.update(facecolor="none", edgecolor="none")
    with mpl.rc_context(rc):
        fig.savefig(buf, **save_kw)
    sm = re.search(r"<svg([^>]*)>(.*)</svg>", buf.getvalue().decode("utf-8"), flags=re.I | re.S)
    vbm = re.search(r'viewBox="([^"]+)"', sm.group(1))
    vb = vbm.group(1) if vbm else f"0 0 {w:g} {h:g}"
    inner = sm.group(2)
    full_ff = ", ".join((f"'{f}'" if " " in f else f) for f in chain)
    inner = re.sub(
        r"(font-family\s*:\s*)([^;\"]+)",
        lambda m: m.group(0) if ("Noto Sans CJK" in m.group(2) or "monospace" in m.group(2).lower()) else f"{m.group(1)}{full_ff}",
        inner,
    )
    imap = {oid: f"{pref}{oid}" for oid in re.findall(r'(?<![A-Za-z0-9_-])id="([^"]+)"', inner)}
    inner = re.sub(
        r'((?<![A-Za-z0-9_-])id="|\b(?:xlink:)?href="#|url\([\'"]?#)([^)"\']+)',
        lambda m: m.group(1) + imap.get(m.group(2), m.group(2)),
        inner,
    )

    def _scope(match):
        def _rule(rule_m):
            if "@" in rule_m.group(1):
                return rule_m.group(0)
            sels = [
                f"#{pref}r " + re.sub(r"#([\w-]+)", lambda c: "#" + imap.get(c.group(1), c.group(1)), s.strip())
                for s in rule_m.group(1).split(",") if s.strip()
            ]
            return ",".join(sels) + rule_m.group(2)

        return "<style>" + re.sub(r"([^{}]+)(\{[^}]*\})", _rule, match.group(1)) + "</style>"

    inner = re.sub(r"<style[^>]*>(.*?)</style>", _scope, inner, flags=re.I | re.S)
    return (
        f'<svg id="{pref}r" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" viewBox="{vb}">{inner}</svg>'
    )


def embed_svg(svg_source, x, y, w, h, prefix=None):
    """Embed an external/edited SVG file or XML string proportionally with ID/CSS scoping."""
    global _MC
    _MC += 1
    if isinstance(svg_source, (str, os.PathLike)):
        src_s = str(svg_source)
        if not src_s.lstrip().startswith("<") and os.path.isfile(src_s):
            raw = open(src_s, encoding="utf-8", errors="replace").read()
        else:
            raw = src_s
    else:
        raw = str(svg_source or "")
    sm = re.search(r"<svg([^>]*)>(.*)</svg>", raw, flags=re.I | re.S)
    if not sm:
        return ""
    hdr, inner = sm.group(1), sm.group(2)
    vbm = re.search(r'viewBox\s*=\s*["\']([^"\']+)["\']', hdr, re.I)
    if vbm:
        vb = vbm.group(1)
    else:
        wm = re.search(r'\bwidth\s*=\s*["\']([\d.]+)', hdr, re.I)
        hm = re.search(r'\bheight\s*=\s*["\']([\d.]+)', hdr, re.I)
        vb = f"0 0 {wm.group(1) if wm else w:g} {hm.group(1) if hm else h:g}"
    raw_p = f"emb{_MC}" if not prefix else str(prefix)
    pref = f"e_{re.sub(r'[^A-Za-z0-9_]', '_', raw_p)}_"
    inner = re.sub(r"<metadata\b[^>]*>.*?</metadata>", "", inner, flags=re.I | re.S)
    imap = {oid: f"{pref}{oid}" for oid in re.findall(r'(?<![A-Za-z0-9_-])id="([^"]+)"', inner)}
    inner = re.sub(
        r'((?<![A-Za-z0-9_-])id="|\b(?:xlink:)?href="#|url\([\'"]?#)([^)"\']+)',
        lambda m: m.group(1) + imap.get(m.group(2), m.group(2)),
        inner,
    )

    def _scope(match):
        def _rule(rule_m):
            if "@" in rule_m.group(1):
                return rule_m.group(0)
            sels = [
                f"#{pref}r " + re.sub(r"#([\w-]+)", lambda c: "#" + imap.get(c.group(1), c.group(1)), s.strip())
                for s in rule_m.group(1).split(",") if s.strip()
            ]
            return ",".join(sels) + rule_m.group(2)

        return "<style>" + re.sub(r"([^{}]+)(\{[^}]*\})", _rule, match.group(1)) + "</style>"

    inner = re.sub(r"<style[^>]*>(.*?)</style>", _scope, inner, flags=re.I | re.S)
    return (
        f'<svg id="{pref}r" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" viewBox="{vb}" '
        f'preserveAspectRatio="xMidYMid meet">{inner}</svg>'
    )


def layers(**parts):
    """Wrap non-empty SVG fragments into clean semantic <g id='layer-...'> groups."""
    return "".join(f'<g id="layer-{esc(_safe_id(k))}">{v}</g>' for k, v in parts.items() if v)


def wrap_svg(w, h, body, defs=None, meta=None, bg="#FFFFFF", **kw):
    """Wrap layered SVG body, defs, and JSON metadata into a valid standalone SVG document."""
    if "font_family" not in kw and "font-family" not in kw:
        kw["font_family"] = FONT_SANS
    resolved = {}
    for key, val in kw.items():
        if val is None or val == "":
            continue
        explicit = key.startswith(("data_", "data-"))
        name = f"data-{key.replace('_', '-')}" if key in _DATA_KEYS else key.replace("_", "-")
        sval = ";".join(str(x) for x in val) if isinstance(val, (list, tuple)) else str(val)
        if not (name in resolved and resolved[name][1] and not explicit):
            resolved[name] = (sval, explicit)
    undbl = re.compile(r"&amp;(amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);")
    clean_attr = lambda val: undbl.sub(lambda m: f"&{m.group(1)};", esc(val))
    attrs = "".join(f' {name}="{clean_attr(val)}"' for name, (val, _) in resolved.items())
    meta_obj = meta if meta is not None else {}
    m_svg = (
        f'\n<metadata id="bio-meta" type="application/json">'
        f'<![CDATA[{json.dumps(meta_obj, ensure_ascii=False).replace("]]>", "]]]]><![CDATA[>")}]]></metadata>'
    )
    b_str = layers(**body) if isinstance(body, dict) else str(body or "")
    bg_rect = ""
    if bg and not re.match(r'\s*<rect\b[^>]*width="(?:100%|' + re.escape(f"{w:g}") + r')"', b_str):
        bg_rect = f'<rect id="canvas-bg" width="{w:g}" height="{h:g}" fill="{esc(bg)}"/>'
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{w:g}" height="{h:g}" viewBox="0 0 {w:g} {h:g}"{attrs}>'
        f'{m_svg}\n{defs or ""}\n{bg_rect}{_fix_ht(b_str)}\n</svg>\n'
    ).replace("\r", "")
