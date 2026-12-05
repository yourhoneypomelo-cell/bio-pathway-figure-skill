#!/usr/bin/env python3
"""Internal module: Zero-Pixel Declarative Topological Auto-Layout (AutoPathway)."""

from __future__ import annotations

import itertools
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape as _xml_escape

sys.dont_write_bytecode = True

import bio_canvas as _bc

_estimate_text_px = _bc._estimate_text_px
_wrap_plain_lines = _bc._wrap_plain_lines
_rect_intersects = _bc._rect_intersects
_pt_in_rect = _bc._pt_in_rect
_sample_poly_pts = _bc._sample_poly_pts
_sample_quad_pts = _bc._sample_quad_pts
_box_border_pt = _bc._box_border_pt
auto_wrap_box = _bc.auto_wrap_box
Canvas = _bc.Canvas


def _ent_box_with_lof(e: Dict[str, Any], pad: float = 0.0) -> Tuple[float, float, float, float]:
    bx, by, bw, bh = e["bbox"]
    lp = 8.0 if e.get("lof") else 0.0
    return (bx - pad, by - pad - lp, bw + 2.0 * pad + lp, bh + 2.0 * pad + lp)


def _path_len(pts_list: Sequence[Tuple[float, float]]) -> float:
    return sum(
        math.hypot(pts_list[i + 1][0] - pts_list[i][0], pts_list[i + 1][1] - pts_list[i][1])
        for i in range(len(pts_list) - 1)
    )


_NEUTRAL_KINDS = frozenset(("protein", "kinase", "tf", "receptor", "rtk", "gpcr", "channel", "enzyme"))

_EXTRA_CELL_PALETTES: Dict[str, Dict[str, str]] = {
    "macrophage": {"fill": "#F2F8F6", "stroke": "#7FB5A4", "title_color": "#115E59"},
    "fibroblast": {"fill": "#FAF6F0", "stroke": "#C9A87C", "title_color": "#78350F"},
    "neuron": {"fill": "#F3F4FB", "stroke": "#98A2D6", "title_color": "#312E81"},
    "microglia": {"fill": "#F4F8F2", "stroke": "#8FB886", "title_color": "#365314"},
    "dendritic": {"fill": "#FBF5F8", "stroke": "#C796B2", "title_color": "#831843"},
    "b_cell": {"fill": "#F0F7FA", "stroke": "#7BB0C9", "title_color": "#0C4A6E"},
    "endothelial": {"fill": "#FAF3F2", "stroke": "#CA9791", "title_color": "#7F1D1D"},
    "hepatocyte": {"fill": "#F9F7F0", "stroke": "#BFA97A", "title_color": "#713F12"},
    "epithelial": {"fill": "#F2F7F9", "stroke": "#8BAFC2", "title_color": "#155E75"},
}

_BIO_SKIP_RE = re.compile(r"://|[A-Za-z]:\\|/(?:usr|home|tmp|var|app|data)/|\.(?:py|svg|png|pdf|csv|xlsx|json|md)\b")
_GREEK_SUBS = (
    (re.compile(r"(?i)(?:(?<=[A-Za-z0-9\-])|\b)alpha(?=\d|\b)"), "α"),
    (re.compile(r"(?i)(?:(?<=[A-Za-z0-9\-])|\b)beta(?=\d|\b)"), "β"),
    (re.compile(r"(?i)(?:(?<=[A-Za-z0-9\-])|\b)gamma(?=\d|\b)"), "γ"),
    (re.compile(r"(?i)(?:(?<=[A-Za-z0-9\-])|\b)delta(?=\d|\b)"), "δ"),
)
_RAW_SUBSUP_NORM = (
    ("CoQ₁₀H₂", "CoQ10H2"), ("CoQ₁₀", "CoQ10"), ("SMAD4⁻/⁻", "SMAD4-/-"),
    ("FOXP3⁺", "FOXP3+"), ("NADP⁺", "NADP+"), ("NAD⁺", "NAD+"),
    ("H₂O₂", "H2O2"), ("H₂O", "H2O"), ("CCl₄", "CCl4"), ("CO₂", "CO2"),
    ("Fe²⁺", "Fe2+"), ("Fe³⁺", "Fe3+"), ("Ca²⁺", "Ca2+"),
    ("CD8⁺", "CD8+"), ("Xc⁻", "Xc-"), ("O₂", "O2"),
)
_FORMULA_PARTS: Dict[str, Tuple[Tuple[str, Optional[str]], ...]] = {
    "CoQ10H2": (("CoQ", None), ("10", "sub"), ("H", None), ("2", "sub")),
    "CoQ10": (("CoQ", None), ("10", "sub")),
    "SMAD4-/-": (("SMAD4", None), ("-/-", "super")),
    "FOXP3+": (("FOXP3", None), ("+", "super")),
    "NADP+": (("NADP", None), ("+", "super")),
    "NAD+": (("NAD", None), ("+", "super")),
    "H2O2": (("H", None), ("2", "sub"), ("O", None), ("2", "sub")),
    "H2O": (("H", None), ("2", "sub"), ("O", None)),
    "CCl4": (("CCl", None), ("4", "sub")),
    "CO2": (("CO", None), ("2", "sub")),
    "Fe2+": (("Fe", None), ("2+", "super")),
    "Fe3+": (("Fe", None), ("3+", "super")),
    "Ca2+": (("Ca", None), ("2+", "super")),
    "CD8+": (("CD8", None), ("+", "super")),
    "Xc-": (("Xc", None), ("-", "super")),
    "O2": (("O", None), ("2", "sub")),
}
_FORMULA_RE = re.compile(
    r"(?<![A-Za-z0-9])("
    r"(?:SMAD4-/-|FOXP3\+|NADP\+|NAD\+|Fe2\+|Fe3\+|Ca2\+|CD8\+|Xc-)(?![A-Za-z0-9+\-])"
    r"|(?:CoQ10H2|CoQ10|H2O2|H2O|CCl4|CO2|O2)(?![A-Za-z0-9])"
    r")"
)
_ATTR_FS_RE = re.compile(r'\s+font-size="[^"]*"')
_URL_OR_FILE_RE = re.compile(
    r"(https?://\S+|[A-Za-z]:\\\S+|/(?:usr|home|tmp|var|app|data)/\S+|\b[A-Za-z0-9_\-]+\.(?:py|svg|png|pdf|csv|xlsx|xls|tsv|json|md|txt|drawio|docx|pptx|yaml|yml)\b)",
    re.I,
)
_SNAKE_PHRASE_RE = re.compile(
    r"(?<![A-Za-z0-9/\\\.])([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+)(?![A-Za-z0-9/\\\.])"
)
_EN_DASH_RE = re.compile(r"(?<=[A-Za-z0-9\u4e00-\u9fff])--(?=[A-Za-z0-9\u4e00-\u9fff])")


def _clean_human_phrase(raw_text: str) -> str:
    """Humanize raw colormap names (RdBu_r -> diverging) and snake_case phrases outside URLs/filenames."""
    s = str(raw_text or "")
    if not s:
        return s
    chunks = _URL_OR_FILE_RE.split(s)
    for idx in range(0, len(chunks), 2):
        seg = chunks[idx]
        if not seg:
            continue
        seg = re.sub(r"\bdiverging\s+RdBu_r\b", "diverging", seg)
        seg = re.sub(r"\bRdBu_r\s+diverging\b", "diverging", seg)
        seg = re.sub(r"\bRdBu_r\b", "diverging", seg)

        def _repl_snake(m: re.Match) -> str:
            tok = m.group(1)
            if re.match(r"^L\d+_", tok):
                return tok
            parts_t = tok.split("_")
            if "_vs_" in tok or len(parts_t) >= 3 or (len(parts_t) == 2 and min(len(p) for p in parts_t) >= 3):
                return " ".join(parts_t)
            return tok

        chunks[idx] = _SNAKE_PHRASE_RE.sub(_repl_snake, seg)
    return "".join(chunks)


def _format_plain_sci_text(raw_text: str) -> str:
    """Single-string Arial/Liberation-safe scientific typography (NO sibling <tspan> splitting)."""
    s = str(raw_text or "")
    if not s:
        return s
    chunks = _URL_OR_FILE_RE.split(s)
    for idx in range(0, len(chunks), 2):
        seg = chunks[idx]
        if not seg:
            continue
        for pat, repl in _GREEK_SUBS:
            seg = pat.sub(repl, seg)
        seg = seg.replace("+/-", "±").replace("<->", "↔").replace("->", "→").replace(" -- ", " – ")
        seg = _EN_DASH_RE.sub("–", seg)
        for src_u, dst_a in _RAW_SUBSUP_NORM:
            if src_u in seg:
                seg = seg.replace(src_u, dst_a)
        seg = _clean_human_phrase(seg)
        chunks[idx] = seg
    return "".join(chunks)


def _tokenize_bio_text(raw_text: str) -> Tuple[str, Optional[List[Tuple[str, Optional[str]]]]]:
    s = str(raw_text or "")
    if not s or _BIO_SKIP_RE.search(s):
        return s, None
    for pat, repl in _GREEK_SUBS:
        s = pat.sub(repl, s)
    s = s.replace("+/-", "±").replace("<->", "↔").replace("->", "→")
    for src_u, dst_a in _RAW_SUBSUP_NORM:
        if src_u in s:
            s = s.replace(src_u, dst_a)
    if not _FORMULA_RE.search(s):
        return s, None
    runs: List[Tuple[str, Optional[str]]] = []
    pos = 0
    for m in _FORMULA_RE.finditer(s):
        if m.start() > pos:
            runs.append((s[pos : m.start()], None))
        for txt_p, shift_p in _FORMULA_PARTS[m.group(1)]:
            if shift_p is None and runs and runs[-1][1] is None:
                runs[-1] = (runs[-1][0] + txt_p, None)
            else:
                runs.append((txt_p, shift_p))
        pos = m.end()
    if pos < len(s):
        tail = s[pos:]
        if runs and runs[-1][1] is None:
            runs[-1] = (runs[-1][0] + tail, None)
        else:
            runs.append((tail, None))
    return s, runs


def _format_bio_svg_text(raw_text: str, font_size: float = 14.0) -> str:
    """Format scientific Greek/operators & flat sibling sub/sup <tspan>s (Arial/Liberation safe)."""
    plain, runs = _tokenize_bio_text(raw_text)
    if not runs:
        return _xml_escape(plain)
    out: List[str] = []
    for txt, shift in runs:
        if not txt:
            continue
        if shift:
            out.append(f'<tspan baseline-shift="{shift}" font-size="84%">{_xml_escape(txt)}</tspan>')
        else:
            out.append(f"<tspan>{_xml_escape(txt)}</tspan>")
    return "".join(out)


def _format_svg_line_tspans(raw_text: str, font_size: float, x: float, y: float, attrs: str = "") -> str:
    """Emit flat sibling <tspan>s for a positioned text line, keeping 1 <tspan> when no formulas match."""
    plain, runs = _tokenize_bio_text(raw_text)
    if not runs:
        return f'<tspan x="{x:.1f}" y="{y:.1f}"{attrs}>{_xml_escape(plain)}</tspan>'
    sub_attrs = _ATTR_FS_RE.sub("", attrs)
    out: List[str] = []
    first = True
    for txt, shift in runs:
        if not txt:
            continue
        pos_a = f' x="{x:.1f}" y="{y:.1f}"' if first else ""
        first = False
        if shift:
            out.append(f'<tspan{pos_a}{sub_attrs} baseline-shift="{shift}" font-size="84%">{_xml_escape(txt)}</tspan>')
        else:
            out.append(f'<tspan{pos_a}{attrs}>{_xml_escape(txt)}</tspan>')
    return "".join(out) or f'<tspan x="{x:.1f}" y="{y:.1f}"{attrs}>{_xml_escape(plain)}</tspan>'


def _is_zh_figure(canvas: Canvas) -> bool:
    sample = f"{canvas.title or ''} {canvas.subtitle or ''}".strip()
    if not sample:
        sample = " ".join(str(c.get("label", "")) for c in canvas.compartments.values())
    chars = [ch for ch in sample if not ch.isspace()]
    if not chars:
        return False
    zh_cnt = sum(1 for ch in chars if "\u4e00" <= ch <= "\u9fff")
    return (zh_cnt / len(chars)) >= 0.25


_ZH_LEGEND_MAP = {
    "Legend:": "图例:",
    "Activation": "激活",
    "Inhibition": "抑制",
    "Indirect Inhibition": "间接抑制",
    "Catalysis": "催化",
    "Reversible": "可逆反应",
    "Binding": "结合",
    "Recruitment": "募集",
    "Translocation": "转运/入核",
    "Cleavage Degradation": "降解/裂解",
    "Unspecified": "未明关系",
    "Indirect": "间接",
    "Hypothetical": "假定",
    "NA (missing)": "缺失 (NA)",
    "Unmeasured": "未测蛋白",
    "LOF / Knockdown": "功能缺失 (LOF)",
    "PTM badge": "修饰位点",
    "Uncertain / Unresolved": "不确定/待证",
    "Cis-motif / TSS": "顺式元件/TSS",
    "Protein": "蛋白",
    "Kinase": "激酶",
    "Complex": "复合物",
    "Family": "家族",
    "Metabolite": "代谢物",
    "TF": "转录因子",
    "Gene": "基因",
    "Drug": "药物",
    "Cytokine": "细胞因子",
    "Ligand": "配体",
    "Cell": "细胞",
    "Process": "生物学过程",
}


def _build_canvas_legend(
    canvas: Canvas, x: float = 36.0, y: Optional[float] = None, w: Optional[float] = None, h: Optional[float] = None,
    include_rdbu: Optional[bool] = None, include_na: Optional[bool] = None, extra_items: Optional[List[Tuple[str, str]]] = None,
) -> float:
    lw = w if w is not None else (canvas.width - 72.0)
    hdr_fs, it_fs, zero_fs = canvas._px(6.3), canvas._px(6.1), canvas._px(6.0)
    sc_l = 1.0 if canvas.width <= 1450.0 else min(1.8, it_fs / 15.0)
    is_zh = _is_zh_figure(canvas)
    _loc = (lambda s: _ZH_LEGEND_MAP.get(s, s)) if is_zh else (lambda s: s)
    hdr_txt = _loc("Legend:")
    row_h = max(28.0, round(it_fs * 1.95, 1))
    hdr_indent = max(round(84.0 * sc_l, 1) if not is_zh else round(66.0 * sc_l, 1), _estimate_text_px(hdr_txt, hdr_fs) + 24.0)
    cur_x, row_idx, max_x = x + hdr_indent, 0, x + lw - 18.0

    def _next_pos(item_w: float) -> Tuple[float, int]:
        nonlocal cur_x, row_idx
        if cur_x + item_w > max_x and cur_x > x + hdr_indent + 2.0:
            cur_x, row_idx = x + hdr_indent, row_idx + 1
        px_out = cur_x
        cur_x += item_w
        return px_out, row_idx

    pols, placed = canvas.palette["edge_polarities"], []
    pairs = canvas._used_edge_pairs or {(p, "direct") for p in canvas._used_polarities}
    edge_slot_w = round(48.0 * sc_l, 1)
    edge_txt_off = round(44.0 * sc_l, 1)
    gap_item = round(24.0 * sc_l, 1)
    ind_dash = _bc._DIR_DASH["indirect"]
    hyp_dash = _bc._DIR_DASH["hypothetical"]
    merged_ind_pols: set[str] = {"inhibition"}
    merged_hyp_pols: set[str] = set()

    for pol in sorted(canvas._used_polarities):
        cfg = pols.get(pol)
        if not cfg:
            continue
        if pol == "inhibition":
            if ("inhibition", "direct") in pairs:
                lbl_d = _loc("Inhibition")
                px, ri = _next_pos(edge_slot_w + _estimate_text_px(lbl_d, it_fs) + gap_item)
                placed.append((ri, "edge", (px, pol, cfg, lbl_d, None)))
                canvas.legend_items.append({"kind": "edge", "polarity": pol, "color": cfg["color"]})
            if ("inhibition", "indirect") in pairs:
                lbl_i = _loc("Indirect Inhibition")
                px, ri = _next_pos(edge_slot_w + _estimate_text_px(lbl_i, it_fs) + gap_item)
                placed.append((ri, "edge", (px, pol, cfg, lbl_i, ind_dash)))
                canvas.legend_items.append({"kind": "edge", "polarity": pol, "directness": "indirect", "color": cfg["color"]})
            if ("inhibition", "direct") not in pairs and ("inhibition", "indirect") not in pairs:
                merged_hyp_pols.add("inhibition")
                lbl_h = _loc("Inhibition")
                px, ri = _next_pos(edge_slot_w + _estimate_text_px(lbl_h, it_fs) + gap_item)
                placed.append((ri, "edge", (px, pol, cfg, lbl_h, hyp_dash)))
                canvas.legend_items.append({"kind": "edge", "polarity": pol, "color": cfg["color"]})
            continue
        lbl = _loc(pol.replace("_", " ").title())
        p_dirs = {d for p, d in pairs if p == pol}
        u_dash: Optional[str] = None
        if p_dirs == {"indirect"}:
            u_dash = ind_dash
            merged_ind_pols.add(pol)
        elif p_dirs == {"hypothetical"}:
            u_dash = hyp_dash
            merged_hyp_pols.add(pol)
        px, ri = _next_pos(edge_slot_w + _estimate_text_px(lbl, it_fs) + gap_item)
        placed.append((ri, "edge", (px, pol, cfg, lbl, u_dash)))
        canvas.legend_items.append({"kind": "edge", "polarity": pol, "color": cfg["color"]})

    if any(d == "indirect" and p not in merged_ind_pols for p, d in pairs):
        lbl_ind = _loc("Indirect")
        px, ri = _next_pos(edge_slot_w + _estimate_text_px(lbl_ind, it_fs) + gap_item)
        placed.append((ri, "edge_style", (px, lbl_ind, ind_dash)))
    if any(d == "hypothetical" and p not in merged_hyp_pols for p, d in pairs):
        lbl_hyp = _loc("Hypothetical")
        px, ri = _next_pos(edge_slot_w + _estimate_text_px(lbl_hyp, it_fs) + gap_item)
        placed.append((ri, "edge_style", (px, lbl_hyp, hyp_dash)))

    show_rdbu = canvas._used_rdbu if include_rdbu is None else include_rdbu
    show_na = canvas._used_na if include_na is None else include_na
    rdbu_rows: set[int] = set()
    bar_w, bar_h = round(110.0 * sc_l, 1), round(12.0 * sc_l, 1)
    if show_rdbu:
        vlim = canvas.quant_vlim or 3.5
        lbl_l, lbl_r = f"log2FC: -{vlim:g}", f"+{vlim:g}"
        w_l, w_r = _estimate_text_px(lbl_l, it_fs) + 8.0, _estimate_text_px(lbl_r, it_fs) + 18.0
        px, ri = _next_pos(w_l + bar_w + w_r)
        rdbu_rows.add(ri)
        placed.append((ri, "rdbu", (px, vlim, w_l, lbl_l, lbl_r)))
        canvas.legend_items.append({"kind": "colorbar", "scale": "RdBu_r", "vlim": vlim})
    if show_na:
        na_lbl = _loc("NA (missing)")
        px, ri = _next_pos(round(32.0 * sc_l, 1) + _estimate_text_px(na_lbl, it_fs) + 18.0)
        placed.append((ri, "na", (px, na_lbl)))
        canvas.legend_items.append({"kind": "na_swatch"})
    if show_rdbu and getattr(canvas, "_used_unmeasured", False):
        unm_lbl = _loc("Unmeasured")
        px, ri = _next_pos(round(28.0 * sc_l, 1) + _estimate_text_px(unm_lbl, it_fs) + 18.0)
        placed.append((ri, "unmeasured", (px, unm_lbl)))
        canvas.legend_items.append({"kind": "unmeasured", "fill": "#F1F5F9", "stroke": "#64748B"})
    if canvas._used_lof:
        lof_lbl = _loc("LOF / Knockdown")
        px, ri = _next_pos(round(26.0 * sc_l, 1) + _estimate_text_px(lof_lbl, it_fs) + 18.0)
        placed.append((ri, "lof", (px, lof_lbl)))
        canvas.legend_items.append({"kind": "lof"})
    if canvas._used_ptms:
        ptm_toks = getattr(canvas, "_used_ptm_tokens", set())
        if "P" in canvas._used_ptms:
            has_site_p = any(re.search(r"(?:Ser|Thr|Tyr)\d+", t, re.I) for t in ptm_toks)
            ptm_disp = "Ser-P" if has_site_p else "P"
            ptm_st = canvas.palette["ptm_badges"]["P"]
        else:
            ptm_disp = sorted(canvas._used_ptms)[0]
            ptm_st = canvas.palette["ptm_badges"].get(ptm_disp, canvas.palette["ptm_badges"]["P"])
        ptm_lbl = _loc("PTM badge")
        p_bw = max(round(28.0 * sc_l, 1), _estimate_text_px(ptm_disp, zero_fs) + 14.0)
        px, ri = _next_pos(p_bw + 8.0 + _estimate_text_px(ptm_lbl, it_fs) + 18.0)
        placed.append((ri, "ptm", (px, p_bw, ptm_disp, ptm_st, ptm_lbl)))
        canvas.legend_items.append({"kind": "ptm", "ptms": sorted(canvas._used_ptms)})
    if getattr(canvas, "_used_question_badge", False):
        q_lbl = _loc("Uncertain / Unresolved")
        q_bw = max(round(24.0 * sc_l, 1), _estimate_text_px("?", zero_fs) + 14.0)
        px, ri = _next_pos(q_bw + 8.0 + _estimate_text_px(q_lbl, it_fs) + 18.0)
        placed.append((ri, "question", (px, q_bw, q_lbl)))
        canvas.legend_items.append({"kind": "question_badge"})
    if canvas._used_dna:
        dna_lbl = _loc("Cis-motif / TSS")
        px, ri = _next_pos(round(50.0 * sc_l, 1) + _estimate_text_px(dna_lbl, it_fs) + 18.0)
        placed.append((ri, "dna", (px, dna_lbl)))
        canvas.legend_items.append({"kind": "dna_tss"})
    if canvas._used_node_kinds:
        ok_nodes, shown_k = canvas.palette["okabe_ito_nodes"], 0
        nk_specs = (
            (("cell", "Cell"), ("ligand", "Ligand"), ("metabolite", "Metabolite"), ("process", "Process"), ("complex", "Complex"), ("drug", "Drug"), ("cytokine", "Cytokine"), ("gene", "Gene"))
            if show_rdbu
            else (
                ("cell", "Cell"), ("ligand", "Ligand"), ("protein", "Protein"), ("kinase", "Kinase"), ("complex", "Complex"), ("family", "Family"),
                ("metabolite", "Metabolite"), ("tf", "TF"), ("gene", "Gene"), ("drug", "Drug"), ("cytokine", "Cytokine"), ("process", "Process"),
            )
        )
        for nk, nlbl_en in nk_specs:
            if nk in canvas._used_node_kinds and (nk in ok_nodes or nk in ("cell", "ligand")) and shown_k < 9:
                if nk == "metabolite" and show_rdbu:
                    st_n = {"fill": "#F0FDF4", "stroke": "#0D9488"}
                elif nk == "process":
                    st_n = {"fill": "#E2E8F0", "stroke": "#475569"}
                elif nk == "cell":
                    st_n = {"fill": "#FEF3C7", "stroke": "#B45309"}
                elif nk == "ligand":
                    st_n = {"fill": "#E8F5E9", "stroke": "#2E7D32"}
                else:
                    st_n = ok_nodes[nk]
                nlbl = _loc(nlbl_en)
                nk_w = round((26.0 if nk == "process" else 18.0) * sc_l, 1)
                px, ri = _next_pos(nk_w + 8.0 + _estimate_text_px(nlbl, it_fs) + 18.0)
                placed.append((ri, "node_kind", (px, nk, st_n, nlbl)))
                canvas.legend_items.append({"kind": "node_kind", "node_kind": nk, "fill": st_n["fill"], "stroke": st_n["stroke"]})
                shown_k += 1

    _redundant_keys = (
        "arrow =", "arrow=", "t-bar", "blunt", "inhibition =", "activation =", "solid arrow", "open line",
        "diagonal hatch", "grey hatch", "gray hatch", "red fill", "blue fill", "red arrow", "blue arrow",
        "log2fc >", "log2fc <", "pointed arrow", "p badge", "[p]", "红色=激活", "蓝色=抑制", "红箭头", "蓝箭头",
        "红色箭头", "蓝色箭头", "蓝色钝端", "红色钝端", "钝端", "实线 =", "实线=", "虚线 =", "虚线=",
        "箭头 =", "箭头=", "平头", "红=激活", "蓝=抑制",
    )
    _up_dn_orphan_re = re.compile(
        r"^(?:(?:上调|下调|高表达|低表达|正调|负调|up[- ]?reg(?:ulated)?|down[- ]?reg(?:ulated)?|up|down|positive|negative)"
        r"[\s/·,，、:：()（）+\-]*)+$",
        re.I,
    )
    has_hyp_drawn = "hypothetical" in canvas._used_directness
    moved_notes = getattr(canvas, "_panel_b_moved_notes", set())
    for color_hex, text_lbl in (extra_items or []):
        t_clean = str(text_lbl or "").strip()
        if not t_clean or t_clean in moved_notes:
            continue
        if (not has_hyp_drawn) and re.search(r"\bhypothetical\b|假定|假设", t_clean, re.I):
            continue
        if any(rk in t_clean.lower() for rk in _redundant_keys):
            continue
        if _up_dn_orphan_re.match(t_clean):
            if show_rdbu:
                continue  # diverging log2FC colorbar already encodes up/down
            has_u = bool(re.search(r"上调|高表达|正调|\bup\b|up[- ]?reg|\bpositive\b", t_clean, re.I))
            has_d = bool(re.search(r"下调|低表达|负调|\bdown\b|down[- ]?reg|\bnegative\b", t_clean, re.I))
            ch_s = str(color_hex or "").strip()
            valid_hex = ch_s if re.match(r"^#[0-9A-Fa-f]{6}$", ch_s) and ch_s.upper() not in ("#475569", "#64748B", "#334155") else None
            sw_cols = (["#B2182B", "#2166AC"] if (has_u and has_d) else ([valid_hex or ("#B2182B" if has_u else "#2166AC")]))
            sq_sz = round(12.0 * sc_l, 1)
            sw_span = len(sw_cols) * (sq_sz + 3.0) + 4.0
            px, ri = _next_pos(sw_span + _estimate_text_px(t_clean, it_fs) + 18.0)
            placed.append((ri, "extra_swatch", (px, sw_cols, sq_sz, t_clean)))
            continue
        px, ri = _next_pos(_estimate_text_px(t_clean, it_fs) + 18.0)
        placed.append((ri, "extra_note", (px, t_clean)))

    rdbu_need_h = round(it_fs * 0.90 + bar_h * 0.5 + 3.5 + zero_fs * 1.15 + 10.0, 1)
    row_hs = [
        max(round(row_h + zero_fs * 0.95 + 10.0, 1), rdbu_need_h) if ri in rdbu_rows else row_h
        for ri in range(row_idx + 1)
    ]
    lh = h if h is not None else max(48.0, round(24.0 + sum(row_hs), 1))
    ly = y if y is not None else (canvas.height - lh - 18.0)
    row_tops, acc_y = [], ly + 10.0
    for rh_i in row_hs:
        row_tops.append(acc_y)
        acc_y += rh_i

    row0_ry = row_tops[0] + (round(it_fs * 0.90, 1) if 0 in rdbu_rows else row_h * 0.5)
    parts = [
        f'<rect id="legend-box" x="{x:.1f}" y="{ly:.1f}" width="{lw:.1f}" height="{lh:.1f}" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.2"/>',
        f'<text x="{x + 14:.1f}" y="{row0_ry + hdr_fs * 0.35:.1f}" font-size="{hdr_fs:.1f}" font-weight="700" fill="#0F172A">{_xml_escape(hdr_txt)}</text>',
    ]
    sw_w, sw_h = round(18.0 * sc_l, 1), round(14.0 * sc_l, 1)
    for ri, kind, data in placed:
        ry = row_tops[ri] + (round(it_fs * 0.90, 1) if ri in rdbu_rows else row_h * 0.5)
        if kind == "edge":
            px, pol_k, cfg, lbl, dash = data
            x2 = px + round((30.0 if pol_k in ("catalysis", "cleavage_degradation", "binding", "unspecified") else 34.0) * sc_l, 1)
            me = f' marker-end="url(#{cfg["marker_end"]})"' if cfg.get("marker_end") else ""
            ms = f' marker-start="url(#{cfg["marker_start"]})"' if cfg.get("marker_start") else ""
            da = f' stroke-dasharray="{dash}"' if dash else ""
            sw_e = "2.6" if canvas.width >= 1500 else "2.2"
            parts.append(f'<line x1="{px:.1f}" y1="{ry:.1f}" x2="{x2:.1f}" y2="{ry:.1f}" stroke="{cfg["color"]}" stroke-width="{sw_e}" stroke-linecap="round"{da}{ms}{me}/><text x="{px + edge_txt_off:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_format_bio_svg_text(lbl, it_fs)}</text>')
        elif kind == "edge_style":
            px, lbl, dash = data
            x2_s = px + round(34.0 * sc_l, 1)
            sw_e = "2.6" if canvas.width >= 1500 else "2.2"
            parts.append(f'<line x1="{px:.1f}" y1="{ry:.1f}" x2="{x2_s:.1f}" y2="{ry:.1f}" stroke="#475569" stroke-width="{sw_e}" stroke-linecap="round" stroke-dasharray="{dash}" marker-end="url(#mk-activation)"/><text x="{px + edge_txt_off:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_format_bio_svg_text(lbl, it_fs)}</text>')
        elif kind == "rdbu":
            px, _vlim, w_l, lbl_l, lbl_r = data
            bar_x = px + w_l
            bar_mid = bar_x + bar_w * 0.5
            bar_q1, bar_q3 = bar_x + bar_w * 0.25, bar_x + bar_w * 0.75
            by_top = ry - bar_h * 0.5 - 1.0
            by_bot = by_top + bar_h
            parts.append(
                f'<text x="{px:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" font-weight="600" fill="#1E293B">{_xml_escape(lbl_l)}</text>'
                f'<rect x="{bar_x:.1f}" y="{by_top:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" rx="3" fill="url(#grad-rdbu-r)" stroke="#475569" stroke-width="1"/>'
                f'<line x1="{bar_x:.1f}" y1="{by_bot:.1f}" x2="{bar_x:.1f}" y2="{by_bot + 3.5:.1f}" stroke="#334155" stroke-width="1.2"/>'
                f'<line x1="{bar_q1:.1f}" y1="{by_bot - 3.0:.1f}" x2="{bar_q1:.1f}" y2="{by_bot + 3.0:.1f}" stroke="#475569" stroke-width="1.0"/>'
                f'<line x1="{bar_q3:.1f}" y1="{by_bot - 3.0:.1f}" x2="{bar_q3:.1f}" y2="{by_bot + 3.0:.1f}" stroke="#475569" stroke-width="1.0"/>'
                f'<line x1="{bar_x + bar_w:.1f}" y1="{by_bot:.1f}" x2="{bar_x + bar_w:.1f}" y2="{by_bot + 3.5:.1f}" stroke="#334155" stroke-width="1.2"/>'
                f'<line x1="{bar_mid:.1f}" y1="{by_top:.1f}" x2="{bar_mid:.1f}" y2="{by_bot + 3.5:.1f}" stroke="#334155" stroke-width="1.2"/>'
                f'<text x="{bar_mid:.1f}" y="{by_bot + 3.5 + zero_fs * 0.90:.1f}" text-anchor="middle" font-size="{zero_fs:.1f}" font-weight="600" fill="#1E293B">0</text>'
                f'<text x="{bar_x + bar_w + 6.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" font-weight="600" fill="#1E293B">{_xml_escape(lbl_r)}</text>'
            )
        elif kind == "na":
            px, na_lbl = data
            nw = round(22.0 * sc_l, 1)
            parts.append(f'<rect x="{px:.1f}" y="{ry - sw_h * 0.5:.1f}" width="{nw:.1f}" height="{sw_h:.1f}" rx="3" fill="url(#na_hatch)" stroke="#475569" stroke-width="1.2" stroke-dasharray="3,2"/><text x="{px + nw + 6.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(na_lbl)}</text>')
        elif kind == "unmeasured":
            px, unm_lbl = data
            parts.append(f'<rect x="{px:.1f}" y="{ry - sw_h * 0.5:.1f}" width="{sw_w:.1f}" height="{sw_h:.1f}" rx="3" fill="#F1F5F9" stroke="#64748B" stroke-width="1.5"/><text x="{px + sw_w + 6.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(unm_lbl)}</text>')
        elif kind == "lof":
            px, lof_lbl = data
            rad_l = round(8.0 * sc_l, 1)
            cx_l = px + rad_l + 1.0
            d_x = round(3.5 * sc_l, 1)
            parts.append(
                f'<circle cx="{cx_l:.1f}" cy="{ry:.1f}" r="{rad_l:.1f}" fill="#FEE2E2" stroke="#B91C1C" stroke-width="1.5"/>'
                f'<path d="M {cx_l - d_x:.1f} {ry - d_x:.1f} L {cx_l + d_x:.1f} {ry + d_x:.1f} M {cx_l + d_x:.1f} {ry - d_x:.1f} L {cx_l - d_x:.1f} {ry + d_x:.1f}" stroke="#B91C1C" stroke-width="1.8" stroke-linecap="round"/>'
                f'<text x="{px + 2.0 * rad_l + 8.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(lof_lbl)}</text>'
            )
        elif kind == "ptm":
            px, p_bw, ptm_disp, ptm_st, ptm_lbl = data
            p_bh = max(16.0, round(zero_fs * 1.32, 1))
            parts.append(
                f'<rect x="{px:.1f}" y="{ry - p_bh / 2.0:.1f}" width="{p_bw:.1f}" height="{p_bh:.1f}" rx="{p_bh / 2.0:.1f}" fill="{ptm_st["fill"]}" stroke="{ptm_st["stroke"]}" stroke-width="1.3"/>'
                f'<text x="{px + p_bw / 2.0:.1f}" y="{ry + zero_fs * 0.35:.1f}" text-anchor="middle" font-size="{zero_fs:.1f}" font-weight="700" fill="{ptm_st["text"]}">{_xml_escape(ptm_disp)}</text>'
                f'<text x="{px + p_bw + 6.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(ptm_lbl)}</text>'
            )
        elif kind == "question":
            px, q_bw, q_lbl = data
            q_bh = max(16.0, round(zero_fs * 1.32, 1))
            parts.append(
                f'<rect x="{px:.1f}" y="{ry - q_bh / 2.0:.1f}" width="{q_bw:.1f}" height="{q_bh:.1f}" rx="{q_bh / 2.0:.1f}" fill="#FFFFFF" stroke="#94A3B8" stroke-width="1.3"/>'
                f'<text x="{px + q_bw / 2.0:.1f}" y="{ry + zero_fs * 0.35:.1f}" text-anchor="middle" font-size="{zero_fs:.1f}" font-weight="700" fill="#334155">?</text>'
                f'<text x="{px + q_bw + 6.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(q_lbl)}</text>'
            )
        elif kind == "dna":
            px, dna_lbl = data
            by_d = ry + round(5.0 * sc_l, 1)
            dw = round(42.0 * sc_l, 1)
            pw_d = round(14.0 * sc_l, 1)
            ph_d = round(10.0 * sc_l, 1)
            tx_d = px + round(21.0 * sc_l, 1)
            parts.append(
                f'<line x1="{px:.1f}" y1="{by_d:.1f}" x2="{px + dw:.1f}" y2="{by_d:.1f}" stroke="#475569" stroke-width="1.8"/>'
                f'<rect x="{px + 2:.1f}" y="{by_d - ph_d * 0.5:.1f}" width="{pw_d:.1f}" height="{ph_d:.1f}" rx="2.5" fill="#FEF3C7" stroke="#B45309" stroke-width="1.2"/>'
                f'<path d="M {tx_d:.1f} {by_d:.1f} L {tx_d:.1f} {ry - round(6.0 * sc_l, 1):.1f} L {px + round(36.0 * sc_l, 1):.1f} {ry - round(6.0 * sc_l, 1):.1f}" fill="none" stroke="#1E293B" stroke-width="1.6" marker-end="url(#mk-activation)"/>'
                f'<text x="{px + dw + 6.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(dna_lbl)}</text>'
            )
        elif kind == "node_kind":
            px, nk, st_n, nlbl = data
            nw_s = round(26.0 * sc_l, 1) if nk == "process" else sw_w
            nh_s = round(13.0 * sc_l, 1) if nk == "process" else sw_h
            srx = (
                round(nh_s * 0.5, 1) if nk in ("metabolite", "cytokine", "ligand")
                else (round(5.0 * sc_l, 1) if nk == "process"
                      else (round(5.5 * sc_l, 1) if nk == "cell"
                            else (round(5.0 * sc_l, 1) if nk == "complex" else round(3.0 * sc_l, 1))))
            )
            c_in = (
                f'<rect x="{px + 2.2 * sc_l:.1f}" y="{ry - nh_s * 0.5 + 2.2 * sc_l:.1f}" width="{nw_s - 4.4 * sc_l:.1f}" height="{nh_s - 4.4 * sc_l:.1f}" rx="{max(2.0, srx - 2.0):.1f}" fill="none" stroke="{st_n["stroke"]}" stroke-width="0.9" stroke-dasharray="3,2" opacity="0.75"/>'
                if nk == "complex" else ""
            )
            parts.append(f'<rect x="{px:.1f}" y="{ry - nh_s * 0.5:.1f}" width="{nw_s:.1f}" height="{nh_s:.1f}" rx="{srx:.1f}" fill="{st_n["fill"]}" stroke="{st_n["stroke"]}" stroke-width="1.5"/>{c_in}<text x="{px + nw_s + 6.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_xml_escape(nlbl)}</text>')
        elif kind == "extra_swatch":
            px, sw_cols, sq_sz, text_lbl = data
            sq_xml = []
            sx_c = px
            for sc_hex in sw_cols:
                sq_xml.append(
                    f'<rect x="{sx_c:.1f}" y="{ry - sq_sz * 0.5:.1f}" width="{sq_sz:.1f}" height="{sq_sz:.1f}" '
                    f'rx="2.5" fill="{sc_hex}" stroke="#1E293B" stroke-width="0.9"/>'
                )
                sx_c += sq_sz + 3.0
            parts.append("".join(sq_xml) + f'<text x="{sx_c + 4.0:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#1E293B">{_format_bio_svg_text(text_lbl, it_fs)}</text>')
        elif kind == "extra_note":
            px, text_lbl = data
            parts.append(f'<text x="{px:.1f}" y="{ry + it_fs * 0.35:.1f}" font-size="{it_fs:.1f}" fill="#475569">{_format_bio_svg_text(text_lbl, it_fs)}</text>')

    canvas._layers["layer-legend"].append("".join(parts))
    canvas._placed_badges.append((x, ly, lw, lh))
    return lh


def _cofactor_geom(
    canvas: Canvas, cx: float, cy: float, from_label: str, to_label: str, side: str, radius: float,
) -> Tuple[str, float, float, List[Tuple[float, float, float, float]], Dict[str, Any]]:
    cf_fs = canvas._px(6.1)
    rad, from_off, to_off = max(radius, cf_fs * 1.55), 9.0, 16.0
    tw_f = _estimate_text_px(from_label, cf_fs) * 1.12 + 8.0
    tw_t = _estimate_text_px(to_label, cf_fs) * 1.12 + 8.0
    lh = cf_fs * 1.44
    eff_side = side if side in ("right", "left", "bottom") else "right"
    eff_cy = float(cy)
    if eff_side == "bottom":
        for my_t, my_b in canvas._membranes:
            if (eff_cy + 48.0) > my_t and (eff_cy - cf_fs * 0.72) < (my_b + 14.0):
                eff_cy = max(eff_cy, my_b + 14.0 + cf_fs * 0.72)
        span = max(18.0, min(22.0, rad * 0.72))
        x1, x2 = cx - span, cx + span
        ctrl_y = eff_cy + max(16.0, cf_fs * 0.85)
        path_d = f"M {x1:.1f} {eff_cy:.1f} Q {cx:.1f} {ctrl_y:.1f} {x2:.1f} {eff_cy:.1f}"
        fx, tx = x1 - 7.0, x2 + 12.0
        f_rect = (fx - tw_f + 2.0, eff_cy - lh * 0.5, tw_f, lh)
        t_rect = (tx - 2.0, eff_cy - lh * 0.5, tw_t, lh)
        apex_y = 0.5 * eff_cy + 0.5 * ctrl_y
        a_rect = (x1 - 3.0, eff_cy - 3.0, (x2 - x1) + 6.0, (apex_y - eff_cy) + 7.0)
        meta = {"fx": fx, "fy": eff_cy, "fa": "end", "tx": tx, "ty": eff_cy, "ta": "start", "fs": cf_fs}
        return path_d, cx, eff_cy, [f_rect, t_rect, a_rect], meta
    for my_t, my_b in canvas._membranes:
        if (eff_cy + rad + cf_fs * 0.72) > (my_t - 4.0) and (eff_cy - rad - cf_fs * 0.72) < (my_b + 8.0):
            eff_cy = max(eff_cy, my_b + 10.0 + rad + cf_fs * 0.75)
    sgn = 1.0 if eff_side == "right" else -1.0
    x_end, y1, y2, ctrl_x = cx + sgn * 18.0, eff_cy - rad, eff_cy + rad, cx - sgn * 8.0
    anch = "start" if sgn > 0 else "end"
    path_d = f"M {x_end:.1f} {y1:.1f} Q {ctrl_x:.1f} {eff_cy:.1f} {x_end:.1f} {y2:.1f}"
    fx, tx = x_end + sgn * from_off, x_end + sgn * to_off
    f_rect = ((fx - 2.0) if sgn > 0 else (fx + 2.0 - tw_f), y1 - lh * 0.5, tw_f, lh)
    t_rect = ((tx - 2.0) if sgn > 0 else (tx + 2.0 - tw_t), y2 - lh * 0.5, tw_t, lh)
    a_rect = (min(x_end, ctrl_x) - 3.0, y1 - 3.0, abs(x_end - ctrl_x) + 6.0, (y2 - y1) + 6.0)
    meta = {"fx": fx, "fy": y1, "fa": anch, "tx": tx, "ty": y2, "ta": anch, "fs": cf_fs}
    return path_d, cx, eff_cy, [f_rect, t_rect, a_rect], meta


def _score_cofactor_cand(
    canvas: Canvas, cx: float, cy: float, from_label: str, to_label: str, side: str, radius: float,
    orig_cy: Optional[float] = None,
) -> int:
    _, _, eff_cy, rects, _ = _cofactor_geom(canvas, cx, cy, from_label, to_label, side, radius)
    right_lim = (canvas._panel_a_right - 14.0) if (canvas._panel_a_right and cx < canvas._panel_a_right) else (canvas.width - 14.0)
    rx0 = min(r[0] for r in rects)
    ry0 = min(r[1] for r in rects)
    rx1 = max(r[0] + r[2] for r in rects)
    ry1 = max(r[1] + r[3] for r in rects)
    sc = 220 if (rx0 < 14.0 or rx1 > right_lim or ry0 < 10.0 or ry1 > canvas.height - 10.0) else 0
    ref_y = cy if orig_cy is None else orig_cy
    for my_t, my_b in canvas._membranes:
        m_rect = (0.0, my_t, canvas.width, my_b - my_t)
        if any(_rect_intersects(r, m_rect, pad=2.0) for r in rects):
            sc += 260
        elif ref_y >= my_t - 4.0 and ry0 < my_b + 4.0:
            sc += 260
    for comp in canvas.compartments.values():
        ob = tuple(comp["bbox"])
        if comp.get("is_organelle"):
            if _pt_in_rect((cx, eff_cy), ob, pad=0.0):
                if rx0 < ob[0] + 6.0 or rx1 > ob[0] + ob[2] - 6.0 or ry0 < ob[1] + 6.0 or ry1 > ob[1] + ob[3] - 6.0:
                    sc += 110
            elif any(_rect_intersects(r, ob, pad=4.0) for r in rects):
                sc += 110
        elif _pt_in_rect((cx, eff_cy), ob, pad=0.0) and (rx0 < ob[0] + 4.0 or rx1 > ob[0] + ob[2] - 4.0):
            sc += 45
    for ent in canvas.entities.values():
        eb = tuple(ent["bbox"])
        if any(_rect_intersects(r, eb, pad=4.0) for r in rects):
            sc += 140
    for pb in canvas._placed_badges:
        if any(_rect_intersects(r, pb, pad=3.0) for r in rects):
            sc += 95
    if abs(eff_cy - ref_y) > 2.0:
        sc += int(min(30, abs(eff_cy - ref_y) * 0.25))
    return sc


def _add_cofactor_arc(
    canvas: Canvas, cid: str, cx: float, cy: float, from_label: str, to_label: str, side: str = "right", radius: float = 28.0,
) -> str:
    eff_side = side if side in ("right", "left", "bottom") else "right"
    best_cx, best_cy, best_side = float(cx), float(cy), eff_side
    best_sc = _score_cofactor_cand(canvas, best_cx, best_cy, from_label, to_label, best_side, radius, orig_cy=cy)
    if best_sc > 0:
        cf_fs = canvas._px(6.1)
        bot_dy = cf_fs * 0.78 + 8.0
        rad_e = max(radius, cf_fs * 1.55)
        span_b = max(18.0, min(22.0, rad_e * 0.72))
        tw_f = _estimate_text_px(from_label, cf_fs) * 1.12 + 8.0
        tw_t = _estimate_text_px(to_label, cf_fs) * 1.12 + 8.0
        cands: List[Tuple[float, float, str]] = []
        for ent in canvas.entities.values():
            ex, ey, ew, eh = ent["bbox"]
            if (ey - 16.0) <= cy <= (ey + eh + bot_dy + 16.0):
                near_r = eff_side == "right" and -8.0 <= (cx - (ex + ew)) <= 36.0
                near_l = eff_side == "left" and -8.0 <= (ex - cx) <= 36.0
                near_b = eff_side == "bottom" and (ex - 10.0) <= cx <= (ex + ew + 10.0)
                if near_r or near_l or near_b:
                    cands.extend([
                        (ex + ew + 18.0, ey + eh * 0.5, "right"),
                        (ex - 18.0, ey + eh * 0.5, "left"),
                        (ex + ew * 0.5, ey + eh + bot_dy, "bottom"),
                        (ex + ew * 0.5, ey - bot_dy, "bottom"),
                        (ex - 16.0 - span_b - tw_t, ey + eh * 0.5, "bottom"),
                        (ex + ew + 11.0 + span_b + tw_f, ey + eh * 0.5, "bottom"),
                    ])
        alt_h = "left" if eff_side == "right" else "right"
        cands.extend([(cx, cy, alt_h), (cx, cy + bot_dy + 6.0, "bottom")])
        for c_cx, c_cy, c_sd in cands:
            sc_c = _score_cofactor_cand(canvas, c_cx, c_cy, from_label, to_label, c_sd, radius, orig_cy=cy)
            if sc_c < best_sc:
                best_cx, best_cy, best_side, best_sc = c_cx, c_cy, c_sd, sc_c
    path_d, _, _, rects, meta = _cofactor_geom(canvas, best_cx, best_cy, from_label, to_label, best_side, radius)
    cf_fs = meta["fs"]
    canvas._layers["layer-edges"].append(
        f'<g id="cofactor-{cid}"><path id="arc-{cid}" d="{path_d}" '
        f'fill="none" stroke="#334155" stroke-width="1.8" marker-end="url(#mk-activation)"/>'
        f'<text x="{meta["fx"]:.1f}" y="{meta["fy"] + cf_fs * 0.34:.1f}" text-anchor="{meta["fa"]}" font-size="{cf_fs:.1f}" font-weight="600" fill="#1E293B">{_format_bio_svg_text(from_label, cf_fs)}</text>'
        f'<text x="{meta["tx"]:.1f}" y="{meta["ty"] + cf_fs * 0.34:.1f}" text-anchor="{meta["ta"]}" font-size="{cf_fs:.1f}" font-weight="600" fill="#1E293B">{_format_bio_svg_text(to_label, cf_fs)}</text></g>'
    )
    canvas._placed_badges.extend(rects)
    return cid


def _seg_strict_cross(
    p1: Tuple[float, float], p2: Tuple[float, float], p3: Tuple[float, float], p4: Tuple[float, float]
) -> bool:
    if (
        max(p1[0], p2[0]) < min(p3[0], p4[0])
        or max(p3[0], p4[0]) < min(p1[0], p2[0])
        or max(p1[1], p2[1]) < min(p3[1], p4[1])
        or max(p3[1], p4[1]) < min(p1[1], p2[1])
    ):
        return False
    d1 = (p1[1] - p3[1]) * (p4[0] - p3[0]) - (p4[1] - p3[1]) * (p1[0] - p3[0])
    d2 = (p2[1] - p3[1]) * (p4[0] - p3[0]) - (p4[1] - p3[1]) * (p2[0] - p3[0])
    if (d1 >= 0.0 and d2 >= 0.0) or (d1 <= 0.0 and d2 <= 0.0):
        return False
    d3 = (p3[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p3[0] - p1[0])
    d4 = (p4[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p4[0] - p1[0])
    return (d3 > 0.0 and d4 < 0.0) or (d3 < 0.0 and d4 > 0.0)


def _subsample_16(pts: Sequence[Tuple[float, float]]) -> List[Tuple[float, float]]:
    n = len(pts)
    if n <= 17:
        return list(pts)
    step = max(1, (n - 1) // 16)
    out = [pts[i] for i in range(0, n, step)]
    if out[-1] != pts[-1]:
        out.append(pts[-1])
    return out


def _edge_crossing_count(
    pts_list: Sequence[Tuple[float, float]],
    existing_sub: Sequence[Tuple[List[Tuple[float, float]], Tuple[float, float, float, float]]],
) -> int:
    if not existing_sub or len(pts_list) < 2:
        return 0
    sub = _subsample_16(pts_list)
    if len(sub) < 2:
        return 0
    ps0, pe0 = sub[0], sub[-1]
    xs = [p[0] for p in sub]
    ys = [p[1] for p in sub]
    bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
    cnt = 0
    for esub, (ex0, ex1, ey0, ey1) in existing_sub:
        if bx1 < ex0 or ex1 < bx0 or by1 < ey0 or ey1 < by0 or len(esub) < 2:
            continue
        es0, ee0 = esub[0], esub[-1]
        for i in range(len(sub) - 1):
            p1, p2 = sub[i], sub[i + 1]
            # Skip segments right at either endpoint (avoids false hits at shared nodes)
            if i == 0 and (
                math.hypot(ps0[0] - es0[0], ps0[1] - es0[1]) < 24.0
                or math.hypot(ps0[0] - ee0[0], ps0[1] - ee0[1]) < 24.0
            ):
                continue
            if i == len(sub) - 2 and (
                math.hypot(pe0[0] - es0[0], pe0[1] - es0[1]) < 24.0
                or math.hypot(pe0[0] - ee0[0], pe0[1] - ee0[1]) < 24.0
            ):
                continue
            for j in range(len(esub) - 1):
                if _seg_strict_cross(p1, p2, esub[j], esub[j + 1]):
                    cnt += 1
                    break
            else:
                continue
            break
    return cnt


def _collinear_overlap_count(
    pts_list: Sequence[Tuple[float, float]],
    ex_int: Sequence[Tuple[List[Tuple[float, float]], Tuple[float, float, float, float]]],
) -> int:
    """Count prior edges with >=4 interior samples within <=7.0px of candidate (skipping first/last 15%)."""
    np_ = len(pts_list)
    if not ex_int or np_ < 6:
        return 0
    i0 = max(1, int(np_ * 0.15))
    i1 = min(np_ - 1, int(math.ceil(np_ * 0.85)))
    cand = pts_list[i0:i1:2]
    if len(cand) < 4:
        cand = pts_list[i0:i1]
    if len(cand) < 4:
        return 0
    cxs = [p[0] for p in cand]
    cys = [p[1] for p in cand]
    cx0, cx1, cy0, cy1 = min(cxs), max(cxs), min(cys), max(cys)
    co_edges = 0
    for es_in, (ex0, ex1, ey0, ey1) in ex_int:
        if cx1 < ex0 or ex1 < cx0 or cy1 < ey0 or ey1 < cy0:
            continue
        hits = 0
        for px, py in cand:
            if ex0 <= px <= ex1 and ey0 <= py <= ey1:
                for qx, qy in es_in:
                    dx_ = px - qx
                    if -7.0 <= dx_ <= 7.0:
                        dy_ = py - qy
                        if dx_ * dx_ + dy_ * dy_ <= 49.0:
                            hits += 1
                            break
                if hits >= 4:
                    co_edges += 1
                    break
    return co_edges


def _avoid_lof_corner(
    pt: Tuple[float, float],
    box: Tuple[float, float, float, float],
    has_lof: bool,
    margin_px: float = 28.0,
) -> Tuple[float, float]:
    """Shift border anchor away from top-right LOF (x) badge so arrowheads/T-bars never collide."""
    if not has_lof:
        return pt
    bx, by, bw, bh = box
    tr_x, tr_y = bx + bw, by
    if math.hypot(pt[0] - tr_x, pt[1] - tr_y) >= margin_px:
        return pt
    px, py = pt
    if abs(py - by) <= 1.5:
        return (max(bx + 6.0, tr_x - margin_px), by)
    if abs(px - tr_x) <= 1.5:
        return (tr_x, min(by + bh - 6.0, by + margin_px))
    return pt


def _route_edge_geometry(
    canvas: Canvas,
    src_id: str,
    dst_id: str,
    pol_cfg: Dict[str, Any],
    curve: float,
    waypoints: Optional[List[Tuple[float, float]]],
) -> Tuple[str, List[Tuple[float, float]]]:
    """Obstacle-aware vertical/curved edge router: checks obstacles and edge crossings."""
    sb = tuple(canvas.entities[src_id]["bbox"])
    db = tuple(canvas.entities[dst_id]["bbox"])
    sc = tuple(canvas.entities[src_id]["center"])
    dc = tuple(canvas.entities[dst_id]["center"])
    src_ent = canvas.entities[src_id]
    dst_ent = canvas.entities[dst_id]
    tss_anc = src_ent.get("tss_anchor") if src_ent.get("kind") == "dna_tss" else None
    prom_anc = dst_ent.get("promoter_anchor") if dst_ent.get("kind") == "dna_tss" else None
    upward_tss = bool(tss_anc and dc[1] < sc[1])
    is_dst_dna = (dst_ent.get("kind") == "dna_tss")
    strict_down = dc[1] > sb[1] + sb[3] + 10.0

    def _pull_start(ps0: Tuple[float, float], target0: Tuple[float, float], is_tss0: bool) -> Tuple[float, float]:
        if pol_cfg.get("marker_start") and not is_tss0:
            svx, svy = target0[0] - ps0[0], target0[1] - ps0[1]
            vlen_s = math.hypot(svx, svy)
            if vlen_s > 1e-6:
                pull_s = min(_bc._marker_pullback(pol_cfg, "start"), vlen_s * 0.25)
                return (ps0[0] + svx / vlen_s * pull_s, ps0[1] + svy / vlen_s * pull_s)
        return ps0

    def _endpoints(wpts: Optional[List[Tuple[float, float]]]) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        ft = wpts[0] if wpts else dc
        use_tss = bool(upward_tss and ft[1] <= float(tss_anc[1]) + 2.0)
        if prom_anc:
            lo_p = wpts[-1] if wpts else ((float(tss_anc[0]), float(tss_anc[1])) if use_tss else sc)
            if lo_p[1] < float(prom_anc[1]):
                pe_target = (float(prom_anc[0]), float(prom_anc[1]) - _bc._marker_pullback(pol_cfg, "end"))
                ft_p = wpts[0] if wpts else pe_target
                use_tss_p = bool(upward_tss and ft_p[1] <= float(tss_anc[1]) + 2.0)
                ps_p = (float(tss_anc[0]), float(tss_anc[1])) if use_tss_p else _box_border_pt(sb, ft_p)
                return _pull_start(ps_p, ft_p, use_tss_p), pe_target
        ps = (float(tss_anc[0]), float(tss_anc[1])) if use_tss else _avoid_lof_corner(_box_border_pt(sb, ft), sb, bool(src_ent.get("lof")))
        ps = _pull_start(ps, ft, use_tss)
        lo = wpts[-1] if wpts else (ps if use_tss else sc)
        pe_raw = _avoid_lof_corner(_box_border_pt(db, lo), db, bool(dst_ent.get("lof")))
        vx, vy = pe_raw[0] - lo[0], pe_raw[1] - lo[1]
        vlen = max(1e-6, math.hypot(vx, vy))
        pull = min(_bc._marker_pullback(pol_cfg, "end"), vlen * 0.35)
        return ps, (pe_raw[0] - vx / vlen * pull, pe_raw[1] - vy / vlen * pull)

    p_start, p_end = _endpoints(waypoints)
    if waypoints:
        pts_w = [p_start] + list(waypoints) + [p_end]
        return "M " + " L ".join(f"{p[0]:.1f} {p[1]:.1f}" for p in pts_w), _sample_poly_pts(pts_w, n=64)

    ent_obstacles = [_ent_box_with_lof(e) for eid, e in canvas.entities.items() if eid not in (src_id, dst_id)]
    org_obstacles: List[Tuple[float, float, float, float]] = []
    for comp in canvas.compartments.values():
        if comp.get("is_organelle"):
            ob = tuple(comp["bbox"])
            if not (_pt_in_rect(sc, ob, pad=2.0) or _pt_in_rect(dc, ob, pad=2.0)):
                org_obstacles.append(ob)
    hdr_obstacles = [
        tuple(c["header_bbox"]) for c in canvas.compartments.values() if c.get("header_bbox")
    ] + list(getattr(canvas, "_mem_hdrs", []))
    hdr_set = set(hdr_obstacles)
    badge_obstacles = [ob for ob in canvas._placed_badges if ob not in hdr_set]

    existing_sub: List[Tuple[List[Tuple[float, float]], Tuple[float, float, float, float]]] = []
    existing_interior: List[Tuple[List[Tuple[float, float]], Tuple[float, float, float, float]]] = []
    for es in canvas._edge_samples:
        if len(es) >= 2:
            sub_e = _subsample_16(es)
            exs = [p[0] for p in sub_e]
            eys = [p[1] for p in sub_e]
            existing_sub.append((sub_e, (min(exs), max(exs), min(eys), max(eys))))
        if len(es) >= 6:
            ei0 = max(1, int(len(es) * 0.15))
            ei1 = min(len(es) - 1, int(math.ceil(len(es) * 0.85)))
            if ei1 > ei0:
                es_in = es[ei0:ei1:2]
                ixs = [p[0] for p in es_in]
                iys = [p[1] for p in es_in]
                existing_interior.append((es_in, (min(ixs) - 7.5, max(ixs) + 7.5, min(iys) - 7.5, max(iys) + 7.5)))

    used_v = getattr(canvas, "_used_v_channels", None)
    if used_v is None:
        used_v = []
        setattr(canvas, "_used_v_channels", used_v)
    used_h = getattr(canvas, "_used_h_channels", None)
    if used_h is None:
        used_h = []
        setattr(canvas, "_used_h_channels", used_h)

    def _record_channels(poly: Sequence[Tuple[float, float]]) -> None:
        for i_r in range(len(poly) - 1):
            rx0, ry0 = poly[i_r]
            rx1, ry1 = poly[i_r + 1]
            if abs(rx1 - rx0) <= 1.5 and abs(ry1 - ry0) >= 16.0:
                used_v.append(((rx0 + rx1) * 0.5, min(ry0, ry1), max(ry0, ry1)))
            elif abs(ry1 - ry0) <= 1.5 and abs(rx1 - rx0) >= 16.0:
                used_h.append(((ry0 + ry1) * 0.5, min(rx0, rx1), max(rx0, rx1)))

    def _channel_overlap_pen(poly: Sequence[Tuple[float, float]]) -> int:
        if len(poly) < 2:
            return 0
        cpen = 0
        for i in range(len(poly) - 1):
            x0, y0 = poly[i]
            x1, y1 = poly[i + 1]
            if abs(x1 - x0) <= 1.5 and abs(y1 - y0) >= 16.0:
                xm, ylo, yhi = (x0 + x1) * 0.5, min(y0, y1), max(y0, y1)
                if any(abs(xm - ux) <= 13.0 and (min(yhi, uy1) - max(ylo, uy0)) >= 14.0 for ux, uy0, uy1 in used_v):
                    cpen += 260
            elif abs(y1 - y0) <= 1.5 and abs(x1 - x0) >= 16.0:
                ym, xlo, xhi = (y0 + y1) * 0.5, min(x0, x1), max(x0, x1)
                if any(abs(ym - uy) <= 13.0 and (min(xhi, ux1) - max(xlo, ux0)) >= 14.0 for uy, ux0, ux1 in used_h):
                    cpen += 260
        return cpen

    if canvas._panel_b_x is not None and max(sc[0], dc[0]) < canvas._panel_b_x:
        right_bound = canvas._panel_b_x
        max_edge_x = canvas._panel_b_x - 6.0
    elif canvas._panel_a_right is not None and max(sc[0], dc[0]) < canvas._panel_a_right:
        right_bound = canvas._panel_a_right
        max_edge_x = canvas._panel_a_right - 6.0
    else:
        right_bound = canvas.width
        max_edge_x = canvas.width - 10.0

    a_comps = [tuple(c["bbox"]) for c in canvas.compartments.values() if c["bbox"][0] < right_bound]
    comp_min_x = min((b[0] for b in a_comps), default=36.0)
    comp_max_x = max((b[0] + b[2] for b in a_comps), default=right_bound - 36.0)

    def _out_comp_pen(pts_seq: Sequence[Tuple[float, float]]) -> int:
        if canvas._is_multi_cell or not a_comps:
            return 0
        return 60 if any(pt[0] < comp_min_x + 4.0 or pt[0] > comp_max_x - 4.0 for pt in pts_seq) else 0

    def _count_hits(
        pts_list: List[Tuple[float, float]], check_self_boxes: bool = False
    ) -> Tuple[int, int, int, int, int, List[Tuple[float, float, float, float]]]:
        ps0, pe0 = pts_list[0], pts_list[-1]
        interior = [
            pt for pt in pts_list[1:-1]
            if math.hypot(pt[0] - ps0[0], pt[1] - ps0[1]) > 12.0 and math.hypot(pt[0] - pe0[0], pt[1] - pe0[1]) > 12.0
        ]
        hit_obs: List[Tuple[float, float, float, float]] = []
        ent_h, org_h, hdr_h, oob_h, pen = 0, 0, 0, 0, 0
        for pt in interior:
            if pt[0] < 10.0 or pt[0] > max_edge_x or pt[1] < 10.0 or pt[1] > canvas.height - 10.0:
                oob_h += 1
                pen += 80
        if check_self_boxes or (is_dst_dna and prom_anc):
            deep_pts = [
                pt for pt in interior
                if math.hypot(pt[0] - ps0[0], pt[1] - ps0[1]) > 16.0 and math.hypot(pt[0] - pe0[0], pt[1] - pe0[1]) > 16.0
            ]
            def _hits_db(pt: Tuple[float, float]) -> bool:
                if not _pt_in_rect(pt, db, pad=-2.0):
                    return False
                if prom_anc and pe0[1] <= float(prom_anc[1]) and abs(pt[0] - float(prom_anc[0])) <= 12.0 and pt[1] <= float(prom_anc[1]):
                    return False
                return True
            hit_self = any((_pt_in_rect(pt, sb, pad=-2.0) if check_self_boxes else False) or _hits_db(pt) for pt in deep_pts)
            if hit_self:
                ent_h += 1
                pen += 1000
        for ob in ent_obstacles:
            if any(_pt_in_rect(pt, ob, pad=6.0) for pt in interior):
                hit_obs.append(ob)
                ent_h += 1
                pen += 1000
        for ob in org_obstacles:
            if any(_pt_in_rect(pt, ob, pad=5.0) for pt in interior):
                hit_obs.append(ob)
                org_h += 1
                pen += 450
        for ob in hdr_obstacles:
            if any(_pt_in_rect(pt, ob, pad=8.0) for pt in interior):
                hit_obs.append(ob)
                hdr_h += 1
                pen += 240
        for ob in badge_obstacles:
            if any(_pt_in_rect(pt, ob, pad=7.0) for pt in interior):
                if ob[2] < 640.0 and ob[3] < 90.0:
                    hit_obs.append(ob)
                pen += 80
        cross_c = _edge_crossing_count(pts_list, existing_sub)
        if cross_c:
            pen += cross_c * 150
        co_c = _collinear_overlap_count(pts_list, existing_interior)
        if co_c:
            pen += co_c * 220
        return ent_h, org_h, hdr_h, oob_h, pen, hit_obs

    def _emit_quad(ps: Tuple[float, float], pe: Tuple[float, float], c_val: float) -> Tuple[str, List[Tuple[float, float]]]:
        dx_q, dy_q = pe[0] - ps[0], pe[1] - ps[1]
        ln_q = max(1.0, math.hypot(dx_q, dy_q))
        nx_q, ny_q = -dy_q / ln_q, dx_q / ln_q
        cx_q = (ps[0] + pe[0]) * 0.5 + nx_q * c_val
        cy_q = (ps[1] + pe[1]) * 0.5 + ny_q * c_val
        return (
            f"M {ps[0]:.1f} {ps[1]:.1f} Q {cx_q:.1f} {cy_q:.1f} {pe[0]:.1f} {pe[1]:.1f}",
            _sample_quad_pts(ps, (cx_q, cy_q), pe, n=64),
        )

    dx, dy = p_end[0] - p_start[0], p_end[1] - p_start[1]
    ln = max(1.0, math.hypot(dx, dy))
    nx, ny = -dy / ln, dx / ln
    mx, my = (p_start[0] + p_end[0]) * 0.5, (p_start[1] + p_end[1]) * 0.5
    init_curve = (curve * min(220.0, max(90.0, ln * 0.45))) if (1e-3 <= abs(curve) <= 1.5 and ln > 60.0) else curve

    # Step A: Evaluate initial path (straight or normalized caller curve)
    if abs(init_curve) >= 1e-3:
        init_d, init_pts = _emit_quad(p_start, p_end, init_curve)
    else:
        init_d = f"M {p_start[0]:.1f} {p_start[1]:.1f} L {p_end[0]:.1f} {p_end[1]:.1f}"
        init_pts = _sample_poly_pts([p_start, p_end], n=64)

    s_ent, s_org, s_hdr, s_oob, s_pen, hit_obs = _count_hits(init_pts)
    if (s_ent, s_org, s_hdr, s_oob, s_pen) == (0, 0, 0, 0, 0):
        if abs(init_curve) < 1e-3:
            _record_channels([p_start, p_end])
        return init_d, init_pts

    best_key = (s_ent, s_org, s_hdr, int(s_oob > 0), s_pen, round(_path_len(init_pts) / 1000.0, 3))
    auto_curve = init_curve
    chosen_waypoints: Optional[List[Tuple[float, float]]] = None
    best_hit_obs = list(hit_obs)
    straight_hit_obs: List[Tuple[float, float, float, float]] = list(hit_obs)

    # Step A2: Vertically-aligned adjacent-band direct port priority (avoids huge lateral detours!)
    best_direct_v: Optional[Tuple[int, float, Tuple[float, float], Tuple[float, float], List[Tuple[float, float]]]] = None
    ov_x0, ov_x1 = max(sb[0], db[0]), min(sb[0] + sb[2], db[0] + db[2])
    ov_w = ov_x1 - ov_x0
    v_down = dc[1] > sc[1] and db[1] > sb[1] + sb[3] + 4.0
    v_up = dc[1] < sc[1] and sb[1] > db[1] + db[3] + 4.0
    if abs(init_curve) < 1e-3 and ov_w >= 24.0 and abs(dc[1] - sc[1]) > 40.0 and (v_down or v_up):
        pad_ov = min(10.0, max(6.0, ov_w * 0.25))
        lo_xc, hi_xc = ov_x0 + pad_ov, ov_x1 - pad_ov
        mid_ov = 0.5 * (ov_x0 + ov_x1)
        if upward_tss:
            tx_a = float(tss_anc[0])
            v_xcands = [tx_a] if (ov_x0 + 4.0 <= tx_a <= ov_x1 - 4.0) else []
        elif prom_anc and strict_down:
            px_a = float(prom_anc[0])
            v_xcands = [px_a] if (ov_x0 + 4.0 <= px_a <= ov_x1 - 4.0) else []
        else:
            raw_xc: List[float] = [mid_ov]
            max_off = max(mid_ov - lo_xc, hi_xc - mid_ov)
            off = 12.0
            while off < max_off - 1e-6:
                if mid_ov + off <= hi_xc:
                    raw_xc.append(mid_ov + off)
                if mid_ov - off >= lo_xc:
                    raw_xc.append(mid_ov - off)
                off += 12.0
            raw_xc.extend([hi_xc, lo_xc])
            for h_ob in hdr_obstacles:
                for hx_c in (h_ob[0] + h_ob[2] + 9.0, h_ob[0] - 9.0):
                    if ov_x0 + 8.0 <= hx_c <= ov_x1 - 8.0:
                        raw_xc.append(hx_c)
            if v_down and dst_ent.get("lof"):
                lof_lim = db[0] + db[2] - 28.0
                if lo_xc <= lof_lim <= hi_xc:
                    raw_xc.append(lof_lim)
            raw_xc.sort(key=lambda xv: abs(xv - mid_ov))
            v_xcands = []
            for xc0 in raw_xc:
                xc_cl = round(max(ov_x0 + 8.0, min(ov_x1 - 8.0, xc0)), 1)
                if xc_cl not in v_xcands:
                    v_xcands.append(xc_cl)
        for xc in v_xcands:
            if v_down and dst_ent.get("lof") and xc > db[0] + db[2] - 28.0:
                continue
            if v_up and src_ent.get("lof") and xc > sb[0] + sb[2] - 28.0:
                continue
            if v_down:
                ys0, ye0 = sb[1] + sb[3], db[1]
                vspan = max(1e-6, ye0 - ys0)
                pe_pull = min(_bc._marker_pullback(pol_cfg, "end"), vspan * 0.35)
                ps_pull = min(_bc._marker_pullback(pol_cfg, "start"), vspan * 0.25) if pol_cfg.get("marker_start") else 0.0
                vp_s, vp_e = (xc, ys0 + ps_pull), (xc, ye0 - pe_pull)
            else:
                ys0 = float(tss_anc[1]) if upward_tss else sb[1]
                ye0 = db[1] + db[3]
                vspan = max(1e-6, ys0 - ye0)
                pe_pull = min(_bc._marker_pullback(pol_cfg, "end"), vspan * 0.35)
                ps_pull = min(_bc._marker_pullback(pol_cfg, "start"), vspan * 0.25) if (pol_cfg.get("marker_start") and not upward_tss) else 0.0
                vp_s, vp_e = (xc, ys0 - ps_pull), (xc, ye0 + pe_pull)
            v_pts = _sample_poly_pts([vp_s, vp_e], n=64)
            veh, vorgh, vhdrh, voh, vpen, vhobs = _count_hits(v_pts)
            vcpen = _channel_overlap_pen([vp_s, vp_e])
            if (veh, vorgh, vhdrh, voh) == (0, 0, 0, 0) and (vpen + vcpen) == 0:
                _record_channels([vp_s, vp_e])
                return f"M {vp_s[0]:.1f} {vp_s[1]:.1f} L {vp_e[0]:.1f} {vp_e[1]:.1f}", v_pts
            if (veh, vorgh, vhdrh, voh) == (0, 0, 0, 0) and vcpen == 0 and _collinear_overlap_count(v_pts, existing_interior) == 0:
                cand_v = (vpen, abs(xc - mid_ov), vp_s, vp_e, v_pts)
                if best_direct_v is None or cand_v[:2] < best_direct_v[:2]:
                    best_direct_v = cand_v
                vk = (0, 0, 0, 0, vpen, round(_path_len(v_pts) / 1000.0, 3))
                if vk < best_key:
                    best_key = vk
                    p_start, p_end = vp_s, vp_e
                    mx, my = (vp_s[0] + vp_e[0]) * 0.5, (vp_s[1] + vp_e[1]) * 0.5
                    nx, ny = (-1.0 if vp_e[1] >= vp_s[1] else 1.0), 0.0
                    auto_curve = 0.0
                    chosen_waypoints = None
                    best_hit_obs = list(vhobs)

    # Step B: Quadratic Bezier bow search preferring caller's curve sign (+ straight fallback), up to 265px
    if abs(init_curve) >= 1e-3:
        pref_s = 1.0 if init_curve > 0.0 else -1.0
    elif abs(dy) < 45.0:
        pref_s = -1.0 if ny >= 0.0 else 1.0
    else:
        pref_s = 1.0
    if abs(dy) < 45.0:
        mags = (48.0, 88.0, 130.0, 180.0, 235.0, 265.0)
    elif abs(dy) >= 200.0:
        mags = (45.0, 85.0, 130.0, 180.0, 225.0, 265.0)
    else:
        mags = (55.0, 95.0, 140.0, 185.0, 225.0, 265.0)
    cands: List[float] = ([0.0] if abs(init_curve) >= 1e-3 else []) + [s * m for m in mags for s in (pref_s, -pref_s)]
    for cand in cands:
        if abs(cand) < 1e-3:
            c_pts = _sample_poly_pts([p_start, p_end], n=64)
        else:
            c_pts = _sample_quad_pts(p_start, (mx + nx * cand, my + ny * cand), p_end, n=64)
        eh, orgh, hdrh, oh, hp, hobs = _count_hits(c_pts)
        if abs(cand) < 1e-3 and hobs:
            straight_hit_obs = list(hobs)
        ck = (eh, orgh, hdrh, int(oh > 0), hp, round(_path_len(c_pts) / 1000.0, 3))
        if ck < best_key:
            best_key, auto_curve, best_hit_obs = ck, cand, list(hobs)
            if ck[:5] == (0, 0, 0, 0, 0):
                break

    # Step C (BEFORE outer corridor!): Local 4-pt vertical & horizontal channels + interior gutters + L/Z-bends
    if best_key[:4] != (0, 0, 0, 0) or best_key[4] > 0:
        obs_set: List[Tuple[float, float, float, float]] = list(dict.fromkeys(best_hit_obs + straight_hit_obs))
        going_down = dc[1] >= sc[1]
        going_right = dc[0] >= sc[0]
        mid_x, mid_y = (sc[0] + dc[0]) * 0.5, (sc[1] + dc[1]) * 0.5
        if going_down:
            sb_exit_y, db_enter_y = sb[1] + sb[3] + 8.0, db[1] - 8.0
            ys_c = min(sb[1] + sb[3] + 14.0, (sb[1] + sb[3] + db[1]) * 0.5) if db[1] > sb[1] + sb[3] else sb[1] + sb[3] + 14.0
            yd_c = max(db[1] - 14.0, (sb[1] + sb[3] + db[1]) * 0.5) if db[1] > sb[1] + sb[3] else db[1] - 14.0
        else:
            sb_exit_y, db_enter_y = sb[1] - 8.0, db[1] + db[3] + 8.0
            ys_c = max(sb[1] - 14.0, (db[1] + db[3] + sb[1]) * 0.5) if sb[1] > db[1] + db[3] else sb[1] - 14.0
            yd_c = min(db[1] + db[3] + 14.0, (db[1] + db[3] + sb[1]) * 0.5) if sb[1] > db[1] + db[3] else db[1] + db[3] + 14.0
        if going_right:
            sb_exit_x, db_enter_x = sb[0] + sb[2] + 8.0, db[0] - 8.0
            xs_c = min(sb[0] + sb[2] + 14.0, (sb[0] + sb[2] + db[0]) * 0.5) if db[0] > sb[0] + sb[2] else sb[0] + sb[2] + 14.0
            xd_c = max(db[0] - 14.0, (sb[0] + sb[2] + db[0]) * 0.5) if db[0] > sb[0] + sb[2] else db[0] - 14.0
        else:
            sb_exit_x, db_enter_x = sb[0] - 8.0, db[0] + db[2] + 8.0
            xs_c = max(sb[0] - 14.0, (db[0] + db[2] + sb[0]) * 0.5) if sb[0] > db[0] + db[2] else sb[0] - 14.0
            xd_c = min(db[0] + db[2] + 14.0, (db[0] + db[2] + sb[0]) * 0.5) if sb[0] > db[0] + db[2] else db[0] + db[2] + 14.0

        src_exit_x = float(tss_anc[0]) if upward_tss else sc[0]
        dst_enter_x = float(prom_anc[0]) if (prom_anc and strict_down) else dc[0]
        in_gutters_c: List[float] = []
        if (not canvas._is_multi_cell) and a_comps:
            l_lanes = [comp_min_x + 12.0 + k * 16.0 for k in range(4)]
            r_lanes = [comp_max_x - 12.0 - k * 16.0 for k in range(4)]
            in_gutters_c = sorted(
                [gx for gx in (l_lanes + r_lanes) if 10.0 <= gx <= max_edge_x],
                key=lambda gx: (
                    1 if any(abs(gx - ux) <= 13.0 for ux, _, _ in used_v) else 0,
                    abs(gx - mid_x),
                ),
            )
        for _exp_pass in range(2):
            if (not obs_set) and _exp_pass > 0:
                break
            detours: List[List[Tuple[float, float]]] = [
                [(src_exit_x, dc[1])],
                [(dst_enter_x, sc[1])],
                [(mid_x, sc[1]), (mid_x, dc[1])],
                [(src_exit_x, mid_y), (dst_enter_x, mid_y)],
            ]
            for gx in in_gutters_c:
                detours.append([(src_exit_x, ys_c), (gx, ys_c), (gx, yd_c), (dst_enter_x, yd_c)])
                detours.append([(gx, sc[1]), (gx, yd_c), (dst_enter_x, yd_c)])
                if not is_dst_dna:
                    detours.append([(gx, sc[1]), (gx, dc[1])])
                    detours.append([(src_exit_x, ys_c), (gx, ys_c), (gx, dc[1])])
            if obs_set:
                obs_x0 = min(o[0] for o in obs_set)
                obs_x1 = max(o[0] + o[2] for o in obs_set)
                obs_y0 = min(o[1] for o in obs_set)
                obs_y1 = max(o[1] + o[3] for o in obs_set)
                for pad_c in (14.0, 30.0, 46.0):
                    min_ox, max_ox = obs_x0 - pad_c, obs_x1 + pad_c
                    min_oy, max_oy = obs_y0 - pad_c, obs_y1 + pad_c
                    ys_p = (sb[1] + sb[3] + pad_c) if going_down else (sb[1] - pad_c)
                    yd_p = (db[1] - pad_c) if going_down else (db[1] + db[3] + pad_c)
                    y_en = max(sb_exit_y, min_oy) if going_down else min(sb_exit_y, max_oy)
                    y_ex = min(db_enter_y, max_oy) if going_down else max(db_enter_y, min_oy)
                    x_en = max(sb_exit_x, min_ox) if going_right else min(sb_exit_x, max_ox)
                    x_ex = min(db_enter_x, max_ox) if going_right else max(db_enter_x, min_ox)
                    for sx_c in (min_ox, max_ox):
                        if (going_down and y_en <= y_ex) or ((not going_down) and y_en >= y_ex):
                            detours.append([(src_exit_x, y_en), (sx_c, y_en), (sx_c, y_ex), (dst_enter_x, y_ex)])
                        detours.append([(src_exit_x, ys_c), (sx_c, ys_c), (sx_c, yd_c), (dst_enter_x, yd_c)])
                        detours.append([(src_exit_x, ys_p), (sx_c, ys_p), (sx_c, yd_p), (dst_enter_x, yd_p)])
                        detours.append([(sx_c, sc[1]), (sx_c, dc[1])])
                        detours.append([(src_exit_x, ys_c), (sx_c, ys_c), (sx_c, dc[1])])
                        detours.append([(src_exit_x, ys_p), (sx_c, ys_p), (sx_c, dc[1])])
                        detours.append([(sx_c, sc[1]), (sx_c, yd_c), (dst_enter_x, yd_c)])
                        detours.append([(sx_c, sc[1]), (sx_c, yd_p), (dst_enter_x, yd_p)])
                    for sy_c in (min_oy, max_oy):
                        if (going_right and x_en <= x_ex) or ((not going_right) and x_en >= x_ex):
                            detours.append([(x_en, sc[1]), (x_en, sy_c), (x_ex, sy_c), (x_ex, dc[1])])
                        detours.append([(xs_c, sc[1]), (xs_c, sy_c), (xd_c, sy_c), (xd_c, dc[1])])
                        detours.append([(src_exit_x, sy_c), (dst_enter_x, sy_c)])
                    detours.extend([
                        [(min_ox, min_oy)], [(max_ox, min_oy)], [(min_ox, max_oy)], [(max_ox, max_oy)],
                    ])

            for det in detours:
                if upward_tss and det[0][1] > float(tss_anc[1]) + 2.0:
                    continue
                if is_dst_dna and strict_down and prom_anc and det[-1][1] >= float(prom_anc[1]):
                    continue
                if any(pt[0] < 8.0 or pt[0] > max_edge_x + 2.0 or pt[1] < 8.0 or pt[1] > canvas.height - 8.0 for pt in det):
                    continue
                dps, dpe = _endpoints(det)
                poly = [dps] + det + [dpe]
                d_pts = _sample_poly_pts(poly, n=64)
                eh, orgh, hdrh, oh, hp, hobs = _count_hits(d_pts, check_self_boxes=True)
                hp += _channel_overlap_pen(poly) + _out_comp_pen(det)
                dk = (eh, orgh, hdrh, int(oh > 0), hp, round(_path_len(d_pts) / 1000.0, 3))
                if dk < best_key:
                    best_key, chosen_waypoints = dk, det
                    p_start, p_end = dps, dpe
                    auto_curve = 0.0
                    best_hit_obs = list(hobs)

            if best_key[:4] == (0, 0, 0, 0) and best_key[4] == 0:
                break
            added = False
            for hob in best_hit_obs:
                if hob not in obs_set:
                    obs_set.append(hob)
                    added = True
            if not added:
                break

    # Step D: Inside-compartment gutter FIRST, outside-border gutter SECOND, backwards fallback LAST
    if (not canvas._is_multi_cell) and abs(dy) >= 240.0 and (best_key[:4] != (0, 0, 0, 0) or best_key[4] >= 60):
        left_in = [lx for lx in (comp_min_x + 12.0, comp_min_x + 28.0, comp_min_x + 44.0, comp_min_x + 60.0) if 10.0 <= lx <= max_edge_x]
        right_in = [lx for lx in (comp_max_x - 12.0, comp_max_x - 28.0, comp_max_x - 44.0, comp_max_x - 60.0) if 10.0 <= lx <= max_edge_x]
        left_out = list(dict.fromkeys(
            round(lx, 1) for lx in (comp_min_x - 10.0, comp_min_x - 24.0, 22.0, 10.5) if 10.0 <= lx < comp_min_x
        ))
        if not left_out and comp_min_x > 11.0:
            left_out = [max(10.5, comp_min_x * 0.5)]
        right_out = list(dict.fromkeys(
            round(lx, 1) for lx in (comp_max_x + 8.0, comp_max_x + 22.0, comp_max_x + 14.0, comp_max_x + 36.0)
            if comp_max_x < lx <= max_edge_x
        ))
        if not right_out and max_edge_x > comp_max_x + 1.0:
            right_out = [(comp_max_x + max_edge_x) * 0.5]
        mean_x = (sc[0] + dc[0]) * 0.5
        sides = ("left", "right") if mean_x <= (comp_min_x + comp_max_x) * 0.5 else ("right", "left")
        sy_d = -1.0 if dc[1] < sc[1] else 1.0
        chosen_side: Optional[str] = None

        def _eval_corridor_tier(tier_gutters: Dict[str, List[float]], allow_back: bool) -> None:
            nonlocal best_key, chosen_waypoints, p_start, p_end, auto_curve, chosen_side
            for side in sides:
                gutters = tier_gutters[side]
                if not gutters:
                    continue
                lane_idx = canvas._corridor_lanes[side]
                rot = lane_idx % len(gutters)
                ordered_gutters = gutters[rot:] + gutters[:rot]
                rail_shift = (lane_idx % 4) * 14.0
                sh_cands = [rail_shift] + [s for s in (0.0, 14.0, 28.0) if s != rail_shift]
                for lx in ordered_gutters:
                    sx_d = float(tss_anc[0]) if upward_tss else sc[0]
                    dx_d = float(prom_anc[0]) if (prom_anc and sy_d > 0) else dc[0]
                    c_dets: List[List[Tuple[float, float]]] = []
                    for rsh in sh_cands:
                        ys1 = (sb[1] - 14.0 - rsh) if sy_d < 0 else (sb[1] + sb[3] + 14.0 + rsh)
                        yd1 = (db[1] + db[3] + 14.0 + rsh) if sy_d < 0 else (db[1] - 14.0 - rsh)
                        ys2 = (sb[1] + sb[3] + 14.0 + rsh) if sy_d < 0 else (sb[1] - 14.0 - rsh)
                        yd2 = (db[1] - 14.0 - rsh) if sy_d < 0 else (db[1] + db[3] + 14.0 + rsh)
                        if not allow_back:
                            c_dets.append([(sx_d, ys1), (lx, ys1), (lx, yd1), (dx_d, yd1)])
                            c_dets.append([(lx, sc[1]), (lx, yd1), (dx_d, yd1)])
                            if not is_dst_dna:
                                c_dets.append([(sx_d, ys1), (lx, ys1), (lx, dc[1])])
                                c_dets.append([(lx, sc[1]), (lx, dc[1])])
                        else:
                            if is_dst_dna:
                                if sy_d > 0:
                                    c_dets.append([(sc[0], ys2), (lx, ys2), (lx, yd1), (dx_d, yd1)])
                            else:
                                c_dets.append([(sc[0], ys2), (lx, ys2), (lx, yd1), (dx_d, yd1)])
                                c_dets.append([(sc[0], ys2), (lx, ys2), (lx, yd2), (dc[0], yd2)])
                                c_dets.append([(sx_d, ys1), (lx, ys1), (lx, yd2), (dc[0], yd2)])
                    for det in c_dets:
                        if upward_tss and det[0][1] > float(tss_anc[1]) + 2.0:
                            continue
                        if any(pt[0] < 8.0 or pt[0] > max_edge_x + 2.0 or pt[1] < 8.0 or pt[1] > canvas.height - 8.0 for pt in det):
                            continue
                        dps, dpe = _endpoints(det)
                        poly = [dps] + det + [dpe]
                        d_pts = _sample_poly_pts(poly, n=64)
                        eh, orgh, hdrh, oh, hp, _ = _count_hits(d_pts, check_self_boxes=True)
                        hp += _channel_overlap_pen(poly) + _out_comp_pen(det)
                        dk = (eh, orgh, hdrh, int(oh > 0), hp, round(_path_len(d_pts) / 1000.0, 3))
                        if dk < best_key:
                            best_key = dk
                            chosen_waypoints = det
                            p_start, p_end = dps, dpe
                            auto_curve = 0.0
                            chosen_side = side
                    if chosen_side == side and best_key[:5] == (0, 0, 0, 0, 0):
                        break
                if chosen_side is not None and best_key[:5] == (0, 0, 0, 0, 0):
                    break

        in_tier = {"left": left_in, "right": right_in}
        out_tier = {"left": left_out, "right": right_out}
        _eval_corridor_tier(in_tier, allow_back=False)
        if best_key[:3] != (0, 0, 0):
            _eval_corridor_tier(out_tier, allow_back=False)
        if best_key[:3] != (0, 0, 0):
            _eval_corridor_tier(in_tier, allow_back=True)
        if best_key[:3] != (0, 0, 0):
            _eval_corridor_tier(out_tier, allow_back=True)
        if chosen_side is not None:
            canvas._corridor_lanes[chosen_side] += 1

    if best_direct_v is not None and chosen_waypoints and best_direct_v[0] <= 150:
        vp_s_b, vp_e_b, v_pts_b = best_direct_v[2], best_direct_v[3], best_direct_v[4]
        v_span_b = abs(vp_e_b[1] - vp_s_b[1])
        det_len_b = _path_len([p_start] + list(chosen_waypoints) + [p_end])
        if det_len_b > max(v_span_b * 2.6, v_span_b + 220.0):
            _record_channels([vp_s_b, vp_e_b])
            return f"M {vp_s_b[0]:.1f} {vp_s_b[1]:.1f} L {vp_e_b[0]:.1f} {vp_e_b[1]:.1f}", v_pts_b

    if chosen_waypoints:
        pts_f = [p_start] + list(chosen_waypoints) + [p_end]
        _record_channels(pts_f)
        if any(pt[0] <= comp_min_x + 64.0 for pt in chosen_waypoints):
            canvas._corridor_lanes["left"] += 1
        elif any(pt[0] >= comp_max_x - 64.0 for pt in chosen_waypoints):
            canvas._corridor_lanes["right"] += 1
        return "M " + " L ".join(f"{p[0]:.1f} {p[1]:.1f}" for p in pts_f), _sample_poly_pts(pts_f, n=64)
    if abs(auto_curve) >= 1e-3:
        return _emit_quad(p_start, p_end, auto_curve)
    _record_channels([p_start, p_end])
    return (
        f"M {p_start[0]:.1f} {p_start[1]:.1f} L {p_end[0]:.1f} {p_end[1]:.1f}",
        _sample_poly_pts([p_start, p_end], n=64),
    )


_PTM_TARGET_RE = re.compile(
    r"^(?:P|Ub|Ac|Me|SUMO|OH|Gly|(?:Ser|Thr|Tyr|[STY])\d*-P|P\s*\((?:Ser|Thr|Tyr)\d+\)|\?)$",
    re.I,
)
_EXEMPT_ONLINE_RE = re.compile(r"^(?:P|Ub|Ac|Me|SUMO|OH|Gly|(?:Ser|Thr|Tyr)\d*-P|\?)$", re.I)


def _rect_rect_min_dist(
    a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]
) -> float:
    dx = max(0.0, max(a[0] - (b[0] + b[2]), b[0] - (a[0] + a[2])))
    dy = max(0.0, max(a[1] - (b[1] + b[3]), b[1] - (a[1] + a[3])))
    return math.hypot(dx, dy)


def _rect_pts_min_dist(r: Tuple[float, float, float, float], pts: Sequence[Tuple[float, float]]) -> float:
    x0, y0, w0, h0 = r
    x1, y1 = x0 + w0, y0 + h0
    best = 1e9
    for px, py in pts:
        dx = (x0 - px) if px < x0 else ((px - x1) if px > x1 else 0.0)
        dy = (y0 - py) if py < y0 else ((py - y1) if py > y1 else 0.0)
        d = math.hypot(dx, dy)
        if d < best:
            best = d
            if best <= 0.0:
                return 0.0
    return best


def _resolve_canvas_badges(canvas: Canvas) -> None:
    """Pass-2 global edge/arch badge placement with <=36px hard attachment cap and foreign-edge guard."""
    pending = list(canvas._pending_badges)
    if not pending:
        return
    canvas._pending_badges.clear()

    all_ent_boxes = [_ent_box_with_lof(e, pad=2.5) for e in canvas.entities.values()]
    comp_borders: List[Tuple[float, float, float, float]] = []
    organelle_boxes: List[Tuple[float, float, float, float]] = []
    cell_boxes: List[Tuple[float, float, float, float]] = []
    _org_kinds = ("nucleus", "mitochondrion", "er", "golgi")
    _cell_kinds = ("t_cell", "tumor_cell", "treg_cell") + tuple(_EXTRA_CELL_PALETTES.keys())
    for comp in canvas.compartments.values():
        cx_c, cy_c, cw_c, ch_c = comp["bbox"]
        comp_borders.extend([
            (cx_c, cy_c - 3.0, cw_c, 6.0), (cx_c, cy_c + ch_c - 3.0, cw_c, 6.0),
            (cx_c - 3.0, cy_c, 6.0, ch_c), (cx_c + cw_c - 3.0, cy_c, 6.0, ch_c),
        ])
        ck = str(comp.get("kind", ""))
        if comp.get("is_organelle") or ck in _org_kinds:
            organelle_boxes.append((cx_c, cy_c, cw_c, ch_c))
        elif canvas._is_multi_cell and (comp.get("is_cell") or ck in _cell_kinds):
            cell_boxes.append((cx_c, cy_c, cw_c, ch_c))

    all_edge_pts = [es[1:-1] for es in canvas._edge_samples]
    all_edge_sub: List[Tuple[List[Tuple[float, float]], Tuple[float, float, float, float]]] = []
    for epts in all_edge_pts:
        sub_e = epts[::2] if len(epts) > 8 else list(epts)
        if sub_e:
            exs = [p[0] for p in sub_e]
            eys = [p[1] for p in sub_e]
            all_edge_sub.append((sub_e, (min(exs), max(exs), min(eys), max(eys))))
        else:
            all_edge_sub.append(([], (1e9, -1e9, 1e9, -1e9)))

    max_badge_x = (canvas._panel_a_right - 8.0) if canvas._panel_a_right else (canvas.width - 8.0)
    min_badge_y = max(8.0, canvas.header_bottom_y - 12.0) if canvas.title else 8.0
    max_badge_y = canvas.height - 8.0

    indexed = list(enumerate(pending))
    indexed.sort(key=lambda pr: (0 if pr[1]["kind"] == "arch" else 1, pr[1]["total_len"] / max(1.0, pr[1]["bw"]), pr[0]))

    pair_used_side: Dict[frozenset, float] = {}
    fracs_std = (0.50, 0.38, 0.62, 0.28, 0.72, 0.20, 0.80, 0.14, 0.86)
    fracs_ptm = (0.52, 0.44, 0.60, 0.36, 0.66, 0.28, 0.72, 0.22)
    gaps_std = (7.0, 12.0, 18.0, 26.0, 34.0)
    gaps_ptm = (10.0, 16.0, 7.0, 22.0, 28.0)

    for _, it in indexed:
        eid, bw, bh, badge_fs = it["eid"], it["bw"], it["bh"], it["fs"]
        b_st, badge_text = it["style"], it["text"]
        edge_idx = it["edge_idx"]
        own_pts = all_edge_pts[edge_idx] if 0 <= edge_idx < len(all_edge_pts) else it["samples"][1:-1]
        own_sub = all_edge_sub[edge_idx][0] if 0 <= edge_idx < len(all_edge_sub) else own_pts[::2]
        other_edges = [(pts, all_edge_sub[j]) for j, pts in enumerate(all_edge_pts) if j != edge_idx]
        s_id_i, d_id_i = it.get("src_id", ""), it.get("dst_id", "")
        sc_pt = tuple(canvas.entities[s_id_i]["center"]) if s_id_i in canvas.entities else None
        dc_pt = tuple(canvas.entities[d_id_i]["center"]) if d_id_i in canvas.entities else None
        s_end = it["samples"][0] if it["samples"] else (sc_pt or (0.0, 0.0))
        d_end = it["samples"][-1] if it["samples"] else (dc_pt or (0.0, 0.0))
        is_ptm_target = bool(_PTM_TARGET_RE.match(badge_text.strip()))
        is_ptm_badge = bool(
            (is_ptm_target and badge_text.strip() != "?")
            or any(
                re.search(rf"(?:^|[\s\-/(]){re.escape(k)}(?:$|[\s),/])", badge_text)
                for k in canvas.palette["ptm_badges"]
            )
        )
        foreign_ent_boxes = [
            tuple(e_f["bbox"]) for eid_f, e_f in canvas.entities.items() if eid_f not in (s_id_i, d_id_i)
        ]
        is_exempt_online = bool(_EXEMPT_ONLINE_RE.match(badge_text.strip()))

        foreign_orgs = [
            ob for ob in organelle_boxes
            if not ((sc_pt and _pt_in_rect(sc_pt, ob, pad=0.0)) or (dc_pt and _pt_in_rect(dc_pt, ob, pad=0.0)))
        ]
        foreign_cells: List[Tuple[Tuple[float, float, float, float], Tuple[float, float, float, float]]] = []
        if canvas._is_multi_cell and sc_pt and dc_pt:
            for cb_box in cell_boxes:
                inner_cb = (cb_box[0] + 14.0, cb_box[1] + 14.0, max(1.0, cb_box[2] - 28.0), max(1.0, cb_box[3] - 28.0))
                if not (_pt_in_rect(sc_pt, inner_cb, pad=0.0) or _pt_in_rect(dc_pt, inner_cb, pad=0.0)):
                    foreign_cells.append((cb_box, inner_cb))

        mem_bands: List[Tuple[Tuple[float, float, float, float], int]] = []
        for my_t, my_b in canvas._membranes:
            m_mid = 0.5 * (my_t + my_b)
            anchored = min(abs(s_end[1] - m_mid), abs(d_end[1] - m_mid)) < 50.0
            mem_bands.append(((0.0, my_t - 2.0, canvas.width, (my_b - my_t) + 4.0), 600 if anchored else 1600))

        def _base_penalty(brect: Tuple[float, float, float, float], check_own: bool) -> int:
            pen = 0
            bx0, by0, bw0, bh0 = brect
            bx1, by1 = bx0 + bw0, by0 + bh0
            if bx0 < 8.0 or bx1 > max_badge_x or by0 < min_badge_y or by1 > max_badge_y:
                pen += 5000
            for eb in all_ent_boxes:
                if _rect_intersects(brect, eb, pad=0.0):
                    pen += 3000
            for pb in canvas._placed_badges:
                if _rect_intersects(brect, pb, pad=6.0):
                    pen += 3200
            for fo in foreign_orgs:
                if _rect_intersects(brect, fo, pad=2.0):
                    pen += 2200
            for cb_box, inner_cb in foreign_cells:
                if _rect_intersects(brect, inner_cb, pad=0.0):
                    pen += 1800
                elif _rect_intersects(brect, cb_box, pad=0.0):
                    pen += 350
            for m_rect, m_pen in mem_bands:
                if _rect_intersects(brect, m_rect, pad=0.0):
                    pen += m_pen
            d_own = _rect_pts_min_dist(brect, own_sub) if own_sub else 0.0
            d_for_thresh = d_own + 6.0
            foreign_too_close = False
            for epts, (esub, (ex0, ex1, ey0, ey1)) in other_edges:
                if bx1 + 7.0 >= ex0 and ex1 + 7.0 >= bx0 and by1 + 7.0 >= ey0 and ey1 + 7.0 >= by0:
                    hit_oe = False
                    for ep_i, ep in enumerate(epts):
                        if _pt_in_rect(ep, brect, pad=7.0):
                            hit_oe = True
                            break
                        if ep_i > 0:
                            ep0 = epts[ep_i - 1]
                            if _pt_in_rect(((ep0[0] + ep[0]) * 0.5, (ep0[1] + ep[1]) * 0.5), brect, pad=7.0):
                                hit_oe = True
                                break
                    if hit_oe:
                        pen += 2800
                if (not foreign_too_close) and esub:
                    if bx1 + d_for_thresh >= ex0 and ex1 + d_for_thresh >= bx0 and by1 + d_for_thresh >= ey0 and ey1 + d_for_thresh >= by0:
                        if _rect_pts_min_dist(brect, esub) < d_for_thresh:
                            foreign_too_close = True
            if foreign_too_close:
                pen += 1400
            if is_ptm_badge and own_pts and foreign_ent_boxes:
                d_own_ptm = _rect_pts_min_dist(brect, own_pts)
                if any(_rect_rect_min_dist(brect, feb) < d_own_ptm for feb in foreign_ent_boxes):
                    pen += 1800
            if check_own and any(_pt_in_rect(ep, brect, pad=5.0) for ep in own_pts):
                pen += 2600 if not is_exempt_online else 650
            if it["total_len"] >= 48.0 and _rect_pts_min_dist(brect, (d_end,)) < 12.0:
                pen += 900
            for cb in comp_borders:
                if _rect_intersects(brect, cb, pad=2.0):
                    pen += 420
            return pen

        badge_lines: Optional[List[str]] = None
        if it["kind"] == "arch":
            sx_a, dx_a, arch_y = it["sx"], it["dx"], it["arch_y"]
            mid_x = (sx_a + dx_a) * 0.5
            lo_bx, hi_bx = min(sx_a, dx_a) + bw * 0.5 + 14.0, max(sx_a, dx_a) - bw * 0.5 - 14.0
            best_pen_a, best_pos_a = 10**9, (mid_x, arch_y - (bh * 0.5 + 7.0))
            dy_opts = (-(bh * 0.5 + 7.0), +(bh * 0.5 + 7.0), 0.0) if not is_exempt_online else (-(bh * 0.5 + 7.0), 0.0, +(bh * 0.5 + 7.0))
            for dy_r, dy_off in enumerate(dy_opts):
                on_bar = abs(dy_off) < 1e-6
                for sx_r, shift_x in enumerate((0.0, 70.0, -70.0, 140.0, -140.0, 220.0, -220.0)):
                    cx_t = max(lo_bx, min(hi_bx, mid_x + shift_x)) if lo_bx <= hi_bx else mid_x
                    cy_t = arch_y + dy_off
                    brect = (cx_t - bw * 0.5, cy_t - bh * 0.5, bw, bh)
                    on_pen = (18 if is_exempt_online else 950) if on_bar else 0
                    pen = on_pen + dy_r * 4 + sx_r * 2 + _base_penalty(brect, check_own=not on_bar)
                    if pen < best_pen_a:
                        best_pen_a, best_pos_a = pen, (cx_t, cy_t)
                        if pen == 0:
                            break
                if best_pen_a == 0:
                    break
            bcx, bcy = best_pos_a
        else:
            samples = it["samples"]
            n_s = len(samples) - 1
            src_id, dst_id = it["src_id"], it["dst_id"]
            pair_key = frozenset((src_id, dst_id))
            canon_sign = 1.0 if src_id <= dst_id else -1.0
            if pair_key in pair_used_side:
                pref_sgn = -pair_used_side[pair_key] * canon_sign
                signs = (pref_sgn, -pref_sgn)
            else:
                signs = (1.0, -1.0)
            best_pen, best_pos, best_sgn = 10**9, samples[len(samples) // 2], signs[0]
            fracs = fracs_ptm if is_ptm_target else fracs_std
            sb_ent = canvas.entities[src_id]["bbox"] if src_id in canvas.entities else None
            db_ent = canvas.entities[dst_id]["bbox"] if dst_id in canvas.entities else None
            narrow_h = False
            narrow_v = False
            clear_perp_cands: List[float] = []
            if sb_ent and db_ent:
                h_gap_e = max(db_ent[0] - (sb_ent[0] + sb_ent[2]), sb_ent[0] - (db_ent[0] + db_ent[2]))
                v_gap_e = max(db_ent[1] - (sb_ent[1] + sb_ent[3]), sb_ent[1] - (db_ent[1] + db_ent[3]))
                v_ov_e = min(sb_ent[1] + sb_ent[3], db_ent[1] + db_ent[3]) > max(sb_ent[1], db_ent[1])
                h_ov_e = min(sb_ent[0] + sb_ent[2], db_ent[0] + db_ent[2]) > max(sb_ent[0], db_ent[0])
                if v_ov_e and -4.0 <= h_gap_e < bw + 12.0 and abs(d_end[1] - s_end[1]) < 24.0:
                    narrow_h = True
                    mid_ey = 0.5 * (s_end[1] + d_end[1])
                    c_up = mid_ey - min(sb_ent[1], db_ent[1]) + 6.0
                    c_dn = max(sb_ent[1] + sb_ent[3], db_ent[1] + db_ent[3]) - mid_ey + 6.0
                    clear_perp_cands = [round(bh * 0.1 + 12.0, 1), round(c_up, 1), round(c_dn, 1)]
                elif h_ov_e and -4.0 <= v_gap_e < bh + 12.0 and abs(d_end[0] - s_end[0]) < 24.0:
                    narrow_v = True
                    mid_ex = 0.5 * (s_end[0] + d_end[0])
                    c_lt = mid_ex - min(sb_ent[0], db_ent[0]) + 6.0
                    c_rt = max(sb_ent[0] + sb_ent[2], db_ent[0] + db_ent[2]) - mid_ex + 6.0
                    clear_perp_cands = [round(bw * 0.1 + 12.0, 1), round(c_lt, 1), round(c_rt, 1)]
            is_short_p = badge_text.strip().upper() == "P"
            gaps_use: Tuple[float, ...] = ((16.0, 10.0, 7.0, 22.0, 28.0) if is_short_p else (gaps_ptm if is_ptm_target else gaps_std))
            if narrow_h or narrow_v:
                extra_g = [g for g in clear_perp_cands if 7.0 <= g <= 34.5]
                gaps_use = tuple(dict.fromkeys(extra_g + list(gaps_use)))
            done_b = False
            for f_rank, frac in enumerate(fracs):
                k = int(round(frac * n_s))
                if done_b or k <= 0 or k >= n_s:
                    continue
                ax, ay = samples[k]
                tx, ty = samples[k + 1][0] - samples[k - 1][0], samples[k + 1][1] - samples[k - 1][1]
                tlen = max(1e-6, math.hypot(tx, ty))
                nx_b, ny_b = -ty / tlen, tx / tlen
                is_vert_or_diag = (abs(ty) / tlen) >= 0.25
                half_proj = abs(nx_b) * (bw * 0.5) + abs(ny_b) * (bh * 0.5)
                dirs_cand: List[Tuple[float, float, float, int]] = [(nx_b, ny_b, half_proj, 0)]
                if abs(nx_b) > 0.2 and abs(ny_b) > 0.2:
                    dirs_cand.append((1.0, 0.0, bw * 0.5, 4))
                    dirs_cand.append((0.0, 1.0, bh * 0.5, 4))
                for dx_u, dy_u, h_pr, dir_pen in dirs_cand:
                    for gap in gaps_use:
                        dist_v = max(16.0, h_pr + gap) if (is_short_p and is_vert_or_diag) else (h_pr + gap)
                        if is_short_p and is_vert_or_diag and gap == 16.0:
                            gap_pen = 16 + dir_pen
                        else:
                            gap_pen = int(gap * 2.5) + dir_pen
                        for sgn in signs:
                            bcx_t = ax + sgn * dx_u * dist_v
                            bcy_t = ay + sgn * dy_u * dist_v
                            brect = (bcx_t - bw * 0.5, bcy_t - bh * 0.5, bw, bh)
                            if own_sub and _rect_pts_min_dist(brect, own_sub) > 34.5:
                                continue
                            same_pen = 16 if (pair_key in pair_used_side and (sgn * canon_sign) == pair_used_side[pair_key]) else 0
                            pen = gap_pen + f_rank * 3 + same_pen + _base_penalty(brect, check_own=True)
                            if pen < best_pen:
                                best_pen, best_pos, best_sgn = pen, (bcx_t, bcy_t), sgn
                                if pen <= 25:
                                    done_b = True
                                    break
                        if done_b:
                            break
                    if done_b:
                        break
                if (not done_b) and is_exempt_online:
                    brect0 = (ax - bw * 0.5, ay - bh * 0.5, bw, bh)
                    pen0 = 420 + f_rank * 3 + _base_penalty(brect0, check_own=False)
                    if pen0 < best_pen:
                        best_pen, best_pos, best_sgn = pen0, (ax, ay), signs[0]
            if best_pen >= 2800 and (narrow_h or narrow_v) and clear_perp_cands and n_s >= 2:
                k_m = max(1, min(n_s - 1, n_s // 2))
                ax, ay = samples[k_m]
                dx_n, dy_n, h_pr_n = (0.0, 1.0, bh * 0.5) if narrow_h else (1.0, 0.0, bw * 0.5)
                for cg in sorted(set(clear_perp_cands + [g + 4.0 for g in clear_perp_cands])):
                    if cg > 54.0:
                        continue
                    dist_n = h_pr_n + max(12.0, cg)
                    for sgn in (-1.0, 1.0):
                        bcx_t, bcy_t = ax + sgn * dx_n * dist_n, ay + sgn * dy_n * dist_n
                        brect = (bcx_t - bw * 0.5, bcy_t - bh * 0.5, bw, bh)
                        pen_n = int(cg * 2.5) + _base_penalty(brect, check_own=True)
                        if pen_n < best_pen:
                            best_pen, best_pos, best_sgn = pen_n, (bcx_t, bcy_t), sgn
            if best_pen >= 2400 and n_s >= 2:
                for rf in (0.50, 0.35, 0.65, 0.22, 0.78):
                    k_r = max(1, min(n_s - 1, int(round(rf * n_s))))
                    ax, ay = samples[k_r]
                    tx, ty = samples[k_r + 1][0] - samples[k_r - 1][0], samples[k_r + 1][1] - samples[k_r - 1][1]
                    tlen = max(1e-6, math.hypot(tx, ty))
                    nx_b, ny_b = -ty / tlen, tx / tlen
                    tx_u, ty_u = tx / tlen, ty / tlen
                    half_proj = abs(nx_b) * (bw * 0.5) + abs(ny_b) * (bh * 0.5)
                    for gap in (7.0, 14.0, 24.0, 32.0):
                        dist_v = half_proj + gap
                        for tang in (14.0, -14.0, 26.0, -26.0):
                            for sgn in signs:
                                bcx_t = ax + sgn * nx_b * dist_v + tx_u * tang
                                bcy_t = ay + sgn * ny_b * dist_v + ty_u * tang
                                brect = (bcx_t - bw * 0.5, bcy_t - bh * 0.5, bw, bh)
                                if own_sub and _rect_pts_min_dist(brect, own_sub) > 34.5:
                                    continue
                                pen = int(gap * 2.5) + int(abs(tang)) + _base_penalty(brect, check_own=True)
                                if pen < best_pen:
                                    best_pen, best_pos, best_sgn = pen, (bcx_t, bcy_t), sgn
            if best_pen >= 2400 and n_s >= 2:
                b_words = badge_text.strip().split()
                lines2: Optional[List[str]] = None
                if len(b_words) >= 2:
                    k_sp = min(
                        range(1, len(b_words)),
                        key=lambda kk: max(len(" ".join(b_words[:kk])), len(" ".join(b_words[kk:]))),
                    )
                    lines2 = [" ".join(b_words[:k_sp]), " ".join(b_words[k_sp:])]
                else:
                    bt_s = badge_text.strip()
                    m_op = re.search(r"(->|→|↔|/)", bt_s)
                    if m_op and 1 <= m_op.start() and m_op.end() < len(bt_s):
                        lines2 = [bt_s[: m_op.end()], bt_s[m_op.end():]]
                    elif len(bt_s) >= 4 and sum(1 for ch in bt_s if "\u4e00" <= ch <= "\u9fff") >= 4:
                        mid_c = (len(bt_s) + 1) // 2
                        lines2 = [bt_s[:mid_c], bt_s[mid_c:]]
                if lines2:
                    bw2 = round(max(_estimate_text_px(ln, badge_fs) for ln in lines2) * 1.12 + 20.0, 1)
                    bh2 = round(badge_fs * 1.22 * 2.0 + 10.0, 1)
                    if bw2 < bw - 14.0:
                        best2_pen, best2_pos, best2_sgn = best_pen, best_pos, best_sgn
                        for f_rank, frac in enumerate(fracs):
                            k = int(round(frac * n_s))
                            if k <= 0 or k >= n_s:
                                continue
                            ax, ay = samples[k]
                            tx, ty = samples[k + 1][0] - samples[k - 1][0], samples[k + 1][1] - samples[k - 1][1]
                            tlen = max(1e-6, math.hypot(tx, ty))
                            nx_b, ny_b = -ty / tlen, tx / tlen
                            hp2 = abs(nx_b) * (bw2 * 0.5) + abs(ny_b) * (bh2 * 0.5)
                            dirs2: List[Tuple[float, float, float, int]] = [(nx_b, ny_b, hp2, 0), (1.0, 0.0, bw2 * 0.5, 4), (0.0, 1.0, bh2 * 0.5, 4)]
                            for dx_u, dy_u, h_pr, dir_pen in dirs2:
                                for gap in gaps_std:
                                    dist_v = h_pr + gap
                                    gap_pen = int(gap * 2.5) + dir_pen
                                    for sgn in signs:
                                        bcx_t = ax + sgn * dx_u * dist_v
                                        bcy_t = ay + sgn * dy_u * dist_v
                                        brect2 = (bcx_t - bw2 * 0.5, bcy_t - bh2 * 0.5, bw2, bh2)
                                        if own_sub and _rect_pts_min_dist(brect2, own_sub) > 34.5:
                                            continue
                                        pen2 = gap_pen + f_rank * 3 + _base_penalty(brect2, check_own=True)
                                        if pen2 < best2_pen:
                                            best2_pen, best2_pos, best2_sgn = pen2, (bcx_t, bcy_t), sgn
                        if best2_pen <= best_pen - 500:
                            best_pen, best_pos, best_sgn = best2_pen, best2_pos, best2_sgn
                            bw, bh, badge_lines = bw2, bh2, lines2
            bcx, bcy = best_pos
            pair_used_side[pair_key] = best_sgn * canon_sign

        bx, by = bcx - bw * 0.5, bcy - bh * 0.5
        canvas._placed_badges.append((bx - 2.0, by - 1.0, bw + 4.0, bh + 2.0))
        if it["kind"] != "arch" and badge_lines:
            lh_b = badge_fs * 1.22
            fy_b = bcy - lh_b * 0.5 + badge_fs * 0.35
            tsp_b = "".join(_format_svg_line_tspans(ln, badge_fs, bcx, fy_b + li * lh_b) for li, ln in enumerate(badge_lines))
            b_rx = min(14.0, bh * 0.35)
            txt_xml = f'<text id="badge-lbl-{eid}" text-anchor="middle" font-size="{badge_fs:.1f}" font-weight="700" fill="{b_st["text"]}">{tsp_b}</text>'
        else:
            b_rx = bh / 2.0
            txt_xml = f'<text id="badge-lbl-{eid}" x="{bcx:.1f}" y="{bcy + badge_fs * 0.35:.1f}" text-anchor="middle" font-size="{badge_fs:.1f}" font-weight="700" fill="{b_st["text"]}">{_format_bio_svg_text(badge_text, badge_fs)}</text>'
        canvas._layers["layer-badges"].append(
            f'<g id="badge-{eid}">'
            f'<rect id="badge-bg-{eid}" x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="{b_rx:.1f}" '
            f'fill="{b_st["fill"]}" stroke="{b_st["stroke"]}" stroke-width="1.3"/>'
            f'{txt_xml}'
            f'</g>'
        )


class AutoPathway:
    """Declarative zero-pixel biological pathway builder (vertical_cascade & multi_cell)."""

    def __init__(
        self, title: str = "", subtitle: str = "", case_id: str = "",
        source_refs: Optional[List[str]] = None, quant_vlim: Optional[float] = None,
        layout: str = "vertical_cascade",
        footnotes: Optional[List[str]] = None, notes: Optional[List[str]] = None,
    ) -> None:
        self.title, self.subtitle, self.case_id = title, subtitle, case_id
        self.source_refs = list(source_refs or [])
        self.quant_vlim, self.layout = quant_vlim, layout
        self.footnotes: List[str] = list(footnotes or [])
        self.notes: List[str] = list(notes or [])
        self._bands: List[Dict[str, Any]] = []
        self._membranes, self._organelles, self._cells = [], [], []
        self._synapse_receptors, self._receptors, self._nodes = [], [], []
        self._dna_loci, self._cofactors, self._edges = [], [], []
        self._right_panel: Optional[Dict[str, Any]] = None
        self._right_barh_panels, self._state_cards, self._extra_legend = [], [], []
        self._right_panels: List[Tuple[str, Dict[str, Any]]] = []

    def band(self, bid: str, label: str, kind: str = "cytosol", dashed: bool = False, **_extra: Any) -> str:
        self._bands.append({"id": bid, "label": label, "kind": kind, "dashed": dashed, "after_membranes": []})
        return bid

    def membrane(self, mid: str, label: str = "Plasma Membrane", **_extra: Any) -> str:
        self._membranes.append({"id": mid, "label": label, "after_band": self._bands[-1]["id"] if self._bands else None})
        return mid

    def organelle(self, oid: str, label: str, in_band: str, kind: str = "mitochondrion", **_extra: Any) -> str:
        self._organelles.append({"id": oid, "label": label, "in_band": in_band, "kind": kind})
        return oid

    def cell(self, cid: str, label: str, kind: str = "t_cell", has_nucleus: bool = False, nucleus_label: str = "Nucleus", **_extra: Any) -> str:
        self._cells.append({"id": cid, "label": label, "kind": kind, "has_nucleus": has_nucleus, "nucleus_label": nucleus_label})
        return cid

    def receptor(self, rid: str, label: str, on: str, kind: str = "rtk", col: Optional[int] = None, log2fc: Optional[float] = None, is_na: bool = False, sublabel: Optional[str] = None, lof: bool = False, aliases: Optional[List[str]] = None, source_ref: str = "", **_extra: Any) -> str:
        rec: Dict[str, Any] = {"id": rid, "label": label, "on": on, "kind": kind, "col": col, "log2fc": log2fc, "is_na": is_na, "sublabel": sublabel, "lof": lof, "aliases": aliases, "source_ref": source_ref}
        if _extra.get("fill") is not None:
            rec["fill"] = _extra["fill"]
        if _extra.get("stroke") is not None:
            rec["stroke"] = _extra["stroke"]
        self._receptors.append(rec)
        return rid

    def synapse_receptor(self, rid: str, label: str, cell_id: str, side: str = "right", row: Optional[int] = None, kind: str = "tcr_mhc", log2fc: Optional[float] = None, is_na: bool = False, sublabel: Optional[str] = None, lof: bool = False, aliases: Optional[List[str]] = None, source_ref: str = "", **_extra: Any) -> str:
        self._synapse_receptors.append({"id": rid, "label": label, "cell_id": cell_id, "side": side, "row": row, "kind": kind, "log2fc": log2fc, "is_na": is_na, "sublabel": sublabel, "lof": lof, "aliases": aliases, "source_ref": source_ref})
        return rid

    def node(self, nid: str, label: str, in_: str, kind: str = "protein", col: Optional[int] = None, row: Optional[int] = None, log2fc: Optional[float] = None, is_na: bool = False, species: Optional[str] = None, sublabel: Optional[str] = None, lof: bool = False, aliases: Optional[List[str]] = None, source_ref: str = "", **_extra: Any) -> str:
        rec: Dict[str, Any] = {"id": nid, "label": label, "in_": in_, "kind": kind, "col": col, "row": row, "log2fc": log2fc, "is_na": is_na, "species": species, "sublabel": sublabel, "lof": lof, "aliases": aliases, "source_ref": source_ref}
        if _extra.get("between") is not None:
            rec["between"] = _extra["between"]
        if _extra.get("fill") is not None:
            rec["fill"] = _extra["fill"]
        if _extra.get("stroke") is not None:
            rec["stroke"] = _extra["stroke"]
        self._nodes.append(rec)
        return nid

    def dna_tss(self, gid: str, gene_label: str, in_: str, promoter: Optional[str] = None, col: Optional[int] = None, row: Optional[int] = None, species: str = "human", log2fc: Optional[float] = None, source_ref: str = "", **_extra: Any) -> str:
        self._dna_loci.append({"id": gid, "gene_label": gene_label, "in_": in_, "promoter": promoter, "col": col, "row": row, "species": species, "log2fc": log2fc, "source_ref": source_ref})
        return gid

    def cofactor(self, cid: str, near_node: str, from_label: str, to_label: str, side: str = "right", **_extra: Any) -> str:
        self._cofactors.append({"id": cid, "near_node": near_node, "from_label": from_label, "to_label": to_label, "side": side})
        return cid

    def edge(self, src: str, dst: str, polarity: str = "activation", ptm: Optional[str] = None, directness: str = "direct", label: Optional[str] = None, curve: float = 0.0, source_ref: str = "", **_extra: Any) -> None:
        is_unspec = (polarity == "unspecified") or any(k in str(label or "").lower() for k in ("?", "unresolved", "undirected", "uncertain", "unknown"))
        pair = frozenset((src, dst))
        if is_unspec:
            new_ed = {"src": src, "dst": dst, "polarity": "unspecified", "ptm": ptm, "directness": directness, "label": label, "curve": curve, "source_ref": source_ref}
            replaced, kept = False, []
            for ex in self._edges:
                if frozenset((ex["src"], ex["dst"])) == pair:
                    if not replaced:
                        if not new_ed["source_ref"] and ex.get("source_ref"):
                            new_ed["source_ref"] = ex["source_ref"]
                        kept.append(new_ed)
                        replaced = True
                else:
                    kept.append(ex)
            if not replaced:
                kept.append(new_ed)
            self._edges = kept
            return
        if any(frozenset((ex["src"], ex["dst"])) == pair and ex.get("polarity") == "unspecified" for ex in self._edges):
            return
        self._edges.append({"src": src, "dst": dst, "polarity": polarity, "ptm": ptm, "directness": directness, "label": label, "curve": curve, "source_ref": source_ref})

    def right_matplotlib(self, pid: str, fig_or_svg: Any, title: str = "Panel B: Quantitative Data", data_records: Optional[List[Dict[str, Any]]] = None, source_ref: str = "", width_px: float = 520.0) -> None:
        rec = {"pid": pid, "fig": fig_or_svg, "title": self._norm_panel_b_title(title), "data_records": data_records, "source_ref": source_ref, "width_px": width_px}
        self._right_panel = rec
        self._right_panels.append(("mpl", rec))

    @staticmethod
    def _norm_panel_b_title(title: str) -> str:
        t = _clean_human_phrase(str(title or "").strip())
        if not t:
            return "Panel B"
        m_b = re.match(r"^(?:[Pp]anel\s+[Bb](?:\s*[:：·•\-—]\s*|\s+|$)|B(?:\s*[:：·•\-—]\s*|\s+|$))(.*)$", t)
        if m_b:
            rest = m_b.group(1).strip()
            return f"Panel B: {rest}" if rest else "Panel B"
        t = re.sub(r"^(?:[Pp]anel\s+[Aa]\s*[:：·•\-—]?\s*|A\s*[:：]\s*|A\s+)", "", t).strip()
        return f"Panel B: {t}" if t else "Panel B"

    def right_barh_panel(self, pid: str, labels: Sequence[str], values: Sequence[float], errors: Optional[Sequence[float]] = None, title: str = "Panel B: Pathway Enrichment", xlabel: str = "NES ± SEM", data_records: Optional[List[Dict[str, Any]]] = None, source_ref: str = "", **_extra: Any) -> str:
        lbls, vals = [str(x) for x in labels], [float(v) for v in values]
        n = min(len(lbls), len(vals))
        lbls, vals = lbls[:n], vals[:n]
        errs = [abs(float(errors[i])) if i < len(errors) and errors[i] is not None else 0.0 for i in range(n)] if errors is not None else None
        raw_cols = _extra.get("colors")
        custom_cols = [str(c) if c else None for c in list(raw_cols)[:n]] if raw_cols is not None else None
        rec = {
            "pid": pid, "labels": lbls, "values": vals, "errors": errs, "colors": custom_cols,
            "title": self._norm_panel_b_title(title), "xlabel": xlabel,
            "data_records": list(data_records) if data_records is not None else None,
            "source_ref": source_ref, "width_px": max(480.0, min(920.0, float(_extra.get("width_px", 640.0)))),
        }
        self._right_barh_panels.append(rec)
        self._right_panels.append(("barh", rec))
        return pid

    def state_card(self, title: str, bullets: List[str], kind: str = "untreated") -> None:
        self._state_cards.append({"title": title, "bullets": list(bullets), "kind": kind})

    def extra_legend(self, color_hex: str, label: str) -> None:
        self._extra_legend.append((color_hex, label))

    def note(self, text: str) -> None:
        t = str(text or "").strip()
        if t:
            self.notes.append(t)

    def footnote(self, text: str) -> None:
        t = str(text or "").strip()
        if t:
            self.footnotes.append(t)

    @staticmethod
    def _grid_w(cws: Sequence[float], lofs: Sequence[float], gap: float) -> float:
        return sum(cws) + sum(lofs) + max(0, len(cws) - 1) * gap

    def _graph_topo_comps(self, ids: set[str], d_ord: Dict[str, int]) -> Tuple[List[str], Dict[str, List[str]], Dict[str, List[str]], List[List[str]]]:
        ao, ai, au = {u: [] for u in ids}, {u: [] for u in ids}, {u: [] for u in ids}
        for ed in self._edges:
            s, d = ed["src"], ed["dst"]
            if s in ids and d in ids and s != d and d not in ao[s]:
                ao[s].append(d); ai[d].append(s)
                if d not in au[s]:
                    au[s].append(d); au[d].append(s)
        rem, inc, topo = set(ids), {u: len(ai[u]) for u in ids}, []
        while rem:
            pk = min(rem, key=lambda u: (inc[u], d_ord[u]))
            topo.append(pk); rem.remove(pk)
            for v in ao[pk]:
                if v in rem:
                    inc[v] = max(0, inc[v] - 1)
        vis, comps = set(), []
        for u0 in topo:
            if u0 in vis:
                continue
            stk, cp = [u0], []
            vis.add(u0)
            while stk:
                cur = stk.pop(); cp.append(cur)
                for nb in au[cur]:
                    if nb not in vis:
                        vis.add(nb); stk.append(nb)
            comps.append(cp)
        return topo, ai, au, comps

    def _assign_grid_items(self, items: List[Dict[str, Any]], max_cols: int = 4) -> Tuple[int, int, Dict[str, Tuple[int, int]]]:
        """Assign collision-free (col, row) slots via edge-driven topological auto-layout + barycenter ordering."""
        occupied: set[Tuple[int, int]] = set()
        assigned: Dict[str, Tuple[int, int]] = {}
        decl_order = {it["id"]: i for i, it in enumerate(items)}
        for it in items:
            if it.get("col") is not None and it.get("row") is not None:
                c, r = max(0, int(it["col"])), max(0, int(it["row"]))
                while (c, r) in occupied:
                    c += 1
                occupied.add((c, r))
                assigned[it["id"]] = (c, r)
        for it in items:
            if it["id"] in assigned or (it.get("col") is None and it.get("row") is None):
                continue
            c, r = max(0, int(it["col"]) if it.get("col") is not None else 0), max(0, int(it["row"]) if it.get("row") is not None else 0)
            while (c, r) in occupied:
                c += 1
                if c >= max_cols and it.get("col") is None:
                    c, r = 0, r + 1
            occupied.add((c, r))
            assigned[it["id"]] = (c, r)
        auto_items = [it for it in items if it["id"] not in assigned]
        if auto_items:
            topo, adj_in, undir, comps = self._graph_topo_comps({it["id"] for it in auto_items}, decl_order)
            tpos = {u: i for i, u in enumerate(topo)}
            depth = {}
            for u in topo:
                ps = [p for p in adj_in[u] if tpos[p] < tpos[u]]
                depth[u] = (max(depth[p] for p in ps) + 1) if ps else 0
            row_buckets: List[List[str]] = []
            if max(depth.values(), default=0) >= 4 and len(auto_items) >= 6 and max_cols >= 3:
                for cp in comps:
                    cp.sort(key=lambda x: (depth[x], decl_order[x]))
                comps.sort(key=lambda cp: min(decl_order[x] for x in cp))
                for cp in comps:
                    for k in range(0, len(cp), max_cols):
                        row_buckets.append(cp[k : k + max_cols])
            else:
                by_d: Dict[int, List[str]] = {}
                for u in topo:
                    by_d.setdefault(depth[u], []).append(u)
                for d_k in sorted(by_d):
                    for k in range(0, len(by_d[d_k]), max_cols):
                        row_buckets.append(by_d[d_k][k : k + max_cols])
            x_rank = {u: float(ci) for bkt in row_buckets for ci, u in enumerate(bkt)}
            for _ in range(2):
                for bkt in row_buckets:
                    if len(bkt) <= 1:
                        continue
                    bkt.sort(key=lambda u: (sum(nbs) / len(nbs) if (nbs := [x_rank[v] for v in undir[u] if v in x_rank and v not in bkt]) else x_rank[u], decl_order[u]))
                    for ci, u in enumerate(bkt):
                        x_rank[u] = float(ci)
            base_r = (max((cr[1] for cr in occupied), default=-1) + 1) if occupied else 0
            for ro, bkt in enumerate(row_buckets):
                r = base_r + ro
                for ci, u in enumerate(bkt):
                    c = ci
                    while (c, r) in occupied:
                        c += 1
                    occupied.add((c, r)); assigned[u] = (c, r)
        return max((cr[0] + 1 for cr in assigned.values()), default=1), max((cr[1] + 1 for cr in assigned.values()), default=1), assigned

    def _measure_item(self, it: Dict[str, Any], n_fs: float, sub_fs: float, max_box_w: float) -> Tuple[float, float]:
        if it.get("_is_dna"):
            pw = max(42.0, _estimate_text_px(it["promoter"], sub_fs) + 18.0) if it.get("promoter") else 0.0
            gl = str(it["gene_label"])
            fc_tok = ""
            if it.get("log2fc") is not None and not _bc._HAS_NUM_FC_RE.search(gl):
                fv = float(it["log2fc"])
                fc_tok = "0.00" if abs(fv) < 1e-9 else f"{fv:+.2f}"
            gw_t = _estimate_text_px(gl, n_fs) + (_estimate_text_px(f" {fc_tok}", n_fs * 0.84) if fc_tok else 0.0)
            gw = (max(52.0, gw_t + 26.0) + 6.0) if it.get("log2fc") is not None else (gw_t + 16.0)
            w = max(160.0, (pw + 18.0 if it.get("promoter") else 18.0) + 38.0 + gw + 12.0)
            arrow_h = max(24.0, n_fs * 1.55)
            h = max(96.0, arrow_h + max(24.0, sub_fs * 1.9) + 24.0)
            return round(w, 1), round(h, 1)
        lbl = it["label"]
        if isinstance(lbl, str) and len(lbl) > 2 and lbl.startswith("*") and lbl.endswith("*") and lbl.count("*") == 2:
            lbl = lbl[1:-1].strip()
        eff_sub = _bc._enrich_quant_sublabel(lbl, it.get("sublabel"), log2fc=it.get("log2fc"), is_na=bool(it.get("is_na")))
        pad_x_node = 48.0 if it.get("kind") in _bc._PILL_NODE_KINDS else 36.0
        bw, bh, _, _ = auto_wrap_box(lbl, min_w=max(92.0, n_fs * 6.0), max_w=max_box_w, font_size=n_fs, sublabel=eff_sub, sub_font_size=max(sub_fs, round(n_fs * 0.86, 1)), pad_x=pad_x_node)
        return bw, bh

    @staticmethod
    def _measure_synapse_receptor(sr: Dict[str, Any], r_fs: float, sub_fs: float, max_w: Optional[float] = None) -> Tuple[float, float]:
        eff_mw = float(max_w) if max_w is not None else max(215.0, r_fs * 14.0)
        eff_sub = _bc._enrich_quant_sublabel(sr["label"], sr.get("sublabel"), log2fc=sr.get("log2fc"), is_na=bool(sr.get("is_na")))
        bw, bh, _, _ = auto_wrap_box(sr["label"], min_w=max(88.0, r_fs * 5.8), max_w=eff_mw, font_size=r_fs, sublabel=eff_sub, sub_font_size=sub_fs, pad_x=36.0)
        bw = 96.0 if 96.0 >= bw * 0.98 else max(bw, 96.0)
        bh = 42.0 if 42.0 >= bh * 0.95 else max(bh, 42.0)
        return max(bw, 60.0), bh

    @staticmethod
    def _col_lof_margins(items: List[Dict[str, Any]], slot_map: Dict[str, Tuple[int, int]], ncols: int) -> List[float]:
        lofs = [0.0] * max(1, ncols)
        for it in items:
            if it.get("lof") and it["id"] in slot_map:
                c_i = slot_map[it["id"]][0]
                if 0 <= c_i < len(lofs):
                    lofs[c_i] = 14.0
        return lofs

    def _measure_container_grid(
        self, items: List[Dict[str, Any]], max_cols: int, n_fs: float, sub_fs: float,
        max_box_w: float, row_gap: float = 34.0, col_gap: float = 34.0,
    ) -> Tuple[int, int, Dict[str, Tuple[int, int]], List[float], List[float]]:
        if not items:
            return 1, 1, {}, [120.0], [56.0]
        ncols, nrows, slot_map = self._assign_grid_items(items, max_cols=max_cols)
        col_ws, row_hs = [96.0] * ncols, [52.0] * nrows
        for it in items:
            c, r = slot_map[it["id"]]
            bw, bh = self._measure_item(it, n_fs, sub_fs, max_box_w)
            col_ws[c] = max(col_ws[c], bw)
            row_hs[r] = max(row_hs[r], bh)
        return ncols, nrows, slot_map, col_ws, row_hs

    def _place_container_items(
        self, canvas: Canvas, zone: Tuple[float, float, float, float], items: List[Dict[str, Any]],
        max_cols: int = 4, pad_left: float = 26.0, pad_right: float = 26.0,
        top_hdr: float = 38.0, row_gap: float = 32.0, min_col_gap: float = 32.0,
        node_pt: float = 7.15, max_box_w: Optional[float] = None,
    ) -> List[str]:
        if not items:
            return []
        n_fs = canvas._px(node_pt)
        sub_fs = max(canvas._px(6.0 if max_box_w is not None else 6.1), round(n_fs * 0.86, 1))
        eff_max_bw = float(max_box_w) if max_box_w is not None else max(240.0, n_fs * 15.2)
        ncols, nrows, slot_map, col_ws, row_hs = self._measure_container_grid(items, max_cols, n_fs, sub_fs, eff_max_bw, row_gap)
        lof_r = self._col_lof_margins(items, slot_map, ncols)
        zx, zy, zw, zh = zone
        usable_w, usable_h = max(80.0, zw - pad_left - pad_right), max(56.0, zh - top_hdr - 18.0)

        sum_cw, sum_lof = sum(col_ws), sum(lof_r)
        need_min_w = sum_cw + sum_lof + max(0, ncols - 1) * min_col_gap
        col_centers: List[float] = []
        if ncols == 1:
            col_centers.append(zx + pad_left + max(0.0, usable_w - lof_r[0]) * 0.5)
        elif usable_w >= sum_cw + sum_lof:
            extra = max(0.0, usable_w - need_min_w)
            outer_pad = extra / (2.0 * ncols) if usable_w >= need_min_w else 0.0
            gap_c = (min_col_gap + extra / ncols) if usable_w >= need_min_w else (usable_w - sum_cw - sum_lof) / max(1, ncols - 1)
            cx_acc = zx + pad_left + outer_pad
            for c in range(ncols):
                col_centers.append(cx_acc + col_ws[c] * 0.5)
                cx_acc += col_ws[c] + lof_r[c] + gap_c
        else:
            sc = usable_w / max(1.0, sum_cw + sum_lof)
            cx_acc = zx + pad_left
            for c in range(ncols):
                col_centers.append(cx_acc + col_ws[c] * sc * 0.5)
                cx_acc += (col_ws[c] + lof_r[c]) * sc

        has_dna = any(it.get("_is_dna") for it in items)
        min_rg = max(24.0 if has_dna else 18.0, round(row_gap * 0.65, 1))
        row_gap_eff = max(min_rg, (usable_h - sum(row_hs)) / max(1, nrows))
        row_centers: List[float] = []
        cy_acc = zy + top_hdr + row_gap_eff * 0.5
        for r in range(nrows):
            row_centers.append(cy_acc + row_hs[r] * 0.5)
            cy_acc += row_hs[r] + row_gap_eff

        placed: List[List[Any]] = []
        for it in items:
            c, r = slot_map[it["id"]]
            bw_i, bh_i = self._measure_item(it, n_fs, sub_fs, eff_max_bw)
            if it.get("_is_dna"):
                bw_i = max(bw_i, min(max(180.0, col_ws[c]), max(150.0, usable_w / ncols - 18.0)))
            lof_i = 14.0 if it.get("lof") else 0.0
            cx, cy = col_centers[c], row_centers[r]
            lo_x, hi_x = zx + pad_left + bw_i * 0.5, zx + zw - pad_right - bw_i * 0.5 - lof_i
            if lo_x <= hi_x:
                cx = max(lo_x, min(hi_x, cx))
            placed.append([it, cx, cy, bw_i, bh_i, lof_i])

        for _ in range(3):
            moved = False
            for i in range(len(placed)):
                for j in range(i + 1, len(placed)):
                    it_i, xi, yi, wi, hi, li = placed[i]
                    it_j, xj, yj, wj, hj, lj = placed[j]
                    v_sep = max(24.0 if (it_i.get("_is_dna") or it_j.get("_is_dna")) else 18.0, round(row_gap * 0.78, 1))
                    if abs(xi - xj) < (wi + wj) * 0.5 + (li if xi <= xj else lj) + 14.0 and abs(yi - yj) < (hi + hj) * 0.5 + (24.0 if v_sep > 18.0 else 14.0):
                        moved = True
                        if abs(yi - yj) < min(hi, hj) * 0.65:
                            l_i, r_i = (i, j) if xi <= xj else (j, i)
                            _, xl, yl, wl, hl, ll = placed[l_i]
                            _, xr, _, wr, hr, lr = placed[r_i]
                            gap_n = (wl + wr) * 0.5 + ll + 16.0
                            sh = (gap_n - (xr - xl)) * 0.5
                            n_xl, n_xr = max(zx + pad_left + wl * 0.5, xl - sh), min(zx + zw - pad_right - wr * 0.5 - lr, xr + sh)
                            if n_xr - n_xl >= gap_n - 1.0:
                                placed[l_i][1], placed[r_i][1] = n_xl, n_xr
                            else:
                                placed[r_i][2] = yl + (hl + hr) * 0.5 + v_sep
                        else:
                            t_i, b_i = (i, j) if yi <= yj else (j, i)
                            placed[b_i][2] = placed[t_i][2] + (placed[t_i][4] + placed[b_i][4]) * 0.5 + v_sep
            if not moved:
                break

        eids: List[str] = []
        for it, cx, cy, bw_i, _, _ in placed:
            if it.get("_is_dna"):
                eids.append(canvas.add_dna_tss(it["id"], it["gene_label"], cx, cy, w=bw_i, species=it["species"], promoter=it["promoter"], log2fc=it.get("log2fc"), source_ref=it["source_ref"]))
            else:
                nf, ns = it.get("fill"), it.get("stroke")
                if getattr(self, "_neutral_unmapped", False) and it.get("log2fc") is None and not it.get("is_na") and not nf:
                    if it.get("kind") in _NEUTRAL_KINDS:
                        nf, ns = "#F1F5F9", "#64748B"
                        canvas._used_unmeasured = True
                    elif it.get("kind") == "metabolite":
                        nf, ns = "#F0FDF4", "#0D9488"
                eids.append(canvas.add_node(it["id"], it["label"], cx, cy, kind=it["kind"], fill=nf, stroke=ns, log2fc=it["log2fc"], is_na=it["is_na"], species=it["species"], sublabel=it["sublabel"], lof=it["lof"], aliases=it["aliases"], font_size=n_fs, max_w=eff_max_bw, source_ref=it["source_ref"]))
        return eids

    @staticmethod
    def _wrap_barh_label(lb: str, lbl_fs: float, wrap_lim: float) -> List[str]:
        s = str(lb or "").strip()
        if not s or _estimate_text_px(s, lbl_fs) <= wrap_lim:
            return [s] if s else [""]
        if " " in s:
            words = [w for w in s.split() if w]
            if len(words) >= 2 and all(_estimate_text_px(w, lbl_fs) <= wrap_lim * 1.12 for w in words):
                lines: List[str] = []
                cur = words[0]
                for w in words[1:]:
                    cand = f"{cur} {w}"
                    if _estimate_text_px(cand, lbl_fs) <= wrap_lim * 1.02:
                        cur = cand
                    else:
                        lines.append(cur)
                        cur = w
                lines.append(cur)
                return lines
        return _wrap_plain_lines(s, lbl_fs, wrap_lim)

    @staticmethod
    def _is_pure_gene_symbol(lbl: str, is_log2fc_panel: bool = False, is_lin_pos: bool = False) -> bool:
        s = str(lbl or "").strip()
        if not s or not re.match(r"^[A-Za-z][A-Za-z0-9\-]{1,10}$", s):
            return False
        _non_gene = {
            "oxphos", "glycolysis", "normoxia", "hypoxia", "control", "ctrl", "treated", "untreated",
            "baseline", "vehicle", "fibrosis", "apoptosis", "autophagy", "ferroptosis", "necroptosis",
            "pyroptosis", "inflammation", "metabolism", "angiogenesis", "proliferation", "metastasis",
            "senescence", "emt", "ros", "mtros", "atp", "adp", "amp", "camp", "gsh", "gssg", "nadph",
            "nadp", "ecm", "tca", "ppp", "fao", "nes", "fdr", "sem", "cell", "mock", "sham", "tumor",
            "liver", "mouse", "human", "total", "other", "ratio", "score", "index", "model", "group",
            "state", "stage", "phase", "early", "late", "high", "low", "wt", "ko", "het", "lof", "gof",
        }
        if s.lower() in _non_gene:
            return False
        if re.match(r"^[A-Z][A-Z0-9\-]{1,9}$", s):
            return True
        if re.match(r"^[A-Z][a-z]{1,6}[0-9][a-z0-9\-]{0,3}$", s):
            return True
        if is_log2fc_panel and not is_lin_pos and re.match(r"^[A-Z][a-z]{2,6}$", s):
            return True
        return False

    @staticmethod
    def _canon_deg_symbol(label: str) -> str:
        """Canonical lowercase gene/protein symbol for DEG deduplication (PPARG == Pparg == PPARG (NR1C3))."""
        s = re.sub(r"\s*[\(（].*?[\)）]", "", str(label or "")).strip()
        s = re.sub(r"\s+(?:gene|protein|mrna|蛋白|基因|配体|受体)$", "", s, flags=re.I).strip()
        return s.strip("*").strip().lower()

    @classmethod
    def _dedup_entities_by_symbol(
        cls, ents: Sequence[Dict[str, Any]], by_abs_fc: bool = False
    ) -> List[Dict[str, Any]]:
        seen: Dict[str, Dict[str, Any]] = {}
        order: List[str] = []
        for e_o in ents:
            key = cls._canon_deg_symbol(str(e_o.get("label", ""))) or str(e_o.get("id", "")).lower()
            if key not in seen:
                seen[key] = e_o
                order.append(key)
            elif by_abs_fc and e_o.get("log2fc") is not None:
                prev_fc = seen[key].get("log2fc")
                if prev_fc is None or abs(float(e_o["log2fc"])) > abs(float(prev_fc)):
                    seen[key] = e_o
        return [seen[k] for k in order]

    @staticmethod
    def _is_linear_pos_barh(bp: Dict[str, Any]) -> bool:
        vals = bp.get("values") or []
        if not vals or not all(v >= 0.0 for v in vals):
            return False
        hdr = f"{bp.get('title', '')} {bp.get('xlabel', '')}"
        return bool(
            re.search(r"\b(fold|ratio|uptake|relative|enrichment\s+ratio)\b", hdr, re.I)
            and not re.search(r"(log2|log10|log_|nes\b|z[-_\s]?score|delta)", hdr, re.I)
        )

    def _estimate_barh_min_w(self, bp: Dict[str, Any], total_w: float) -> float:
        t_fs = math.ceil(max(13.98, 6.5 * total_w / 510.24) * 10.0) / 10.0
        lbl_fs = math.ceil(max(13.22, 6.15 * total_w / 510.24) * 10.0) / 10.0
        title_w = round(_estimate_text_px(self._norm_panel_b_title(bp["title"]), t_fs) * 1.08 + 34.0, 1)
        lbls, vals = bp["labels"], bp["values"]
        n = min(len(lbls), len(vals))
        errs = bp.get("errors")
        is_lin = self._is_linear_pos_barh(bp)
        raw_lbl = max((_estimate_text_px(lb, lbl_fs) * 1.08 for lb in lbls[:n]), default=64.0)
        if is_lin:
            v_strs = [f"{vals[i]:.2f}" + (f" ± {errs[i]:.2f}" if errs is not None else "") for i in range(n)]
        else:
            v_strs = [f"{('0.00' if abs(vals[i]) < 1e-9 else f'{vals[i]:+.2f}')}" + (f" ± {errs[i]:.2f}" if errs is not None else "") for i in range(n)]
        v_ws = [_estimate_text_px(s, lbl_fs) * 1.04 for s in v_strs]
        max_pos_w = max((v_ws[i] for i in range(n) if vals[i] >= 0.0), default=0.0)
        max_neg_w = max((v_ws[i] for i in range(n) if vals[i] < 0.0), default=0.0)
        left_val_pad = (max_neg_w + 16.0) if (not is_lin and max_neg_w > 0.0) else 0.0
        right_val_pad = (max_pos_w + 18.0) if (is_lin or max_pos_w > 0.0) else 14.0
        val_need = left_val_pad + right_val_pad
        want_span = max(264.0, total_w * 0.168)
        k_req = want_span + val_need + 30.0
        l_req = min(max(124.0, raw_lbl + 16.0), max(156.0, total_w * 0.135))
        need_iw = min(k_req + l_req, k_req / 0.68)
        need_pw = round(need_iw + 28.0, 1)
        cap_w = min(980.0, max(780.0, round(total_w * 0.46, 1)))
        return min(cap_w, max(title_w, need_pw))

    def _estimate_barh_min_h(self, bp: Dict[str, Any], panel_w: float, total_w: float) -> float:
        lbls = bp["labels"]
        n = max(1, min(len(lbls), len(bp["values"])))
        t_fs = math.ceil(max(13.98, 6.5 * total_w / 510.24) * 10.0) / 10.0
        max_tw = max(80.0, panel_w - 28.0)
        full_title = self._norm_panel_b_title(bp["title"])
        est_tw = _estimate_text_px(full_title, t_fs) * 1.10
        if est_tw > max_tw:
            t_fs = round(max(math.ceil(max(13.12, 6.1 * total_w / 510.24) * 10.0) / 10.0, t_fs * (max_tw / max(1.0, est_tw))), 1)
            est_tw = _estimate_text_px(full_title, t_fs) * 1.10
        n_tl = len(_wrap_plain_lines(full_title, t_fs, max(80.0, max_tw / 1.10))) if est_tw > max_tw else 1
        title_h = (t_fs + 26.0) + max(0, n_tl - 1) * round(t_fs * 1.25, 1)
        lbl_fs = math.ceil(max(13.22, 6.15 * total_w / 510.24) * 10.0) / 10.0
        iw = max(240.0, panel_w - 16.0)
        raw_lbl = max((_estimate_text_px(lb, lbl_fs) * 1.04 for lb in lbls[:n]), default=80.0)
        wrap_lim = max(64.0, (min(iw * 0.285, max(78.0, raw_lbl + 8.0)) - 6.0) / 1.04)
        max_lines = max((len(self._wrap_barh_label(lb, lbl_fs, wrap_lim)) for lb in lbls[:n]), default=1)
        if self._is_linear_pos_barh(bp):
            leg_w = 58.0 + (_estimate_text_px("Elevated (>1.0)", lbl_fs) + _estimate_text_px("Baseline (1.0)", lbl_fs)) * 1.1
        else:
            leg_w = 58.0 + (_estimate_text_px("Positive (Up)", lbl_fs) + _estimate_text_px("Negative (Down)", lbl_fs)) * 1.1
        if bp.get("errors") is not None:
            leg_w += 46.0 + _estimate_text_px("± SEM", lbl_fs) * 1.1
        leg_h = (2 if leg_w > iw - 14.0 else 1) * max(24.0, lbl_fs * 1.38) + 20.0
        row_h = max(lbl_fs * 1.75, max_lines * (lbl_fs * 1.26) + 12.0)
        return round(title_h + leg_h + n * row_h + (30.0 + 2.35 * lbl_fs) + 12.0, 1)

    def _render_barh_panel(
        self, canvas: Canvas, bp: Dict[str, Any],
        frame_bbox: Tuple[float, float, float, float], inner_bbox: Tuple[float, float, float, float],
    ) -> str:
        pid = bp["pid"]
        panel_id = f"panel-{pid}"
        bp_title = self._norm_panel_b_title(bp["title"])
        labels, values = list(bp["labels"]), list(bp["values"])
        n = min(len(labels), len(values))
        errs: Optional[List[float]] = bp.get("errors")
        ix, iy, iw, ih = inner_bbox
        fx, fy, fw, fh = frame_bbox
        if n == 0:
            canvas.panels.append({"id": panel_id, "kind": "pure_svg_barh", "title": bp_title, "bbox": [round(fx, 1), round(fy, 1), round(fw, 1), round(fh, 1)], "data_records": list(bp.get("data_records") or []), "source_ref": bp["source_ref"]})
            return panel_id

        lbl_fs, parts = canvas._px(6.15), []
        is_zh = _is_zh_figure(canvas)
        is_lin_pos = self._is_linear_pos_barh(bp)
        hdr_blob = f"{bp_title} {bp.get('xlabel', '')}"
        is_log2fc_panel = (
            (not is_lin_pos)
            and bool(canvas._used_rdbu or getattr(self, "_neutral_unmapped", False))
            and bool(re.search(r"log[2₂]|log\s*[2₂]\s*fc|\blfc\b|差异表达|differential\s+expr|\bdeg", hdr_blob, re.I))
        )
        custom_cols: Optional[List[Optional[str]]] = bp.get("colors")
        ref_val = (1.0 if (min(values[:n]) <= 1.05 <= max(values[:n])) else 0.0) if is_lin_pos else 0.0
        if is_lin_pos:
            leg_specs: List[Tuple[str, str, str, str, str]] = []
            if ref_val == 1.0:
                if any(v > 1.0 + 1e-6 for v in values[:n]):
                    leg_specs.append(("swatch", "#0F766E", "#115E59", "升高 (>1.0)" if is_zh else "Elevated (>1.0)", f"{panel_id}-leg-pos"))
                if any(abs(v - 1.0) <= 1e-6 for v in values[:n]):
                    leg_specs.append(("swatch", "#64748B", "#334155", "基线 (1.0)" if is_zh else "Baseline (1.0)", f"{panel_id}-leg-base"))
                if any(v < 1.0 - 1e-6 for v in values[:n]):
                    leg_specs.append(("swatch", "#2166AC", "#1E3A8A", "降低 (<1.0)" if is_zh else "Reduced (<1.0)", f"{panel_id}-leg-low"))
            if not leg_specs:
                leg_specs.append(("swatch", "#0F766E", "#115E59", "倍数 / 比值" if is_zh else "Fold / Ratio", f"{panel_id}-leg-pos"))
        else:
            leg_specs = [
                ("swatch", "#B2182B", "#7F1D1D", "正调 (+)" if is_zh else "Positive (Up)", f"{panel_id}-leg-pos"),
                ("swatch", "#2166AC", "#1E3A8A", "负调 (-)" if is_zh else "Negative (Down)", f"{panel_id}-leg-neg"),
            ]
        if errs is not None:
            leg_specs.append(("errbar", "#1E293B", "#1E293B", "± SEM", f"{panel_id}-leg-err"))
        leg_row_h = max(24.0, lbl_fs * 1.38)
        cur_lx, leg_row = ix + 8.0, 0
        for kind_l, col_f, col_s, ltxt, lid in leg_specs:
            icon_w = 22.0 if kind_l == "errbar" else 14.0
            txt_gap = 9.0 if kind_l == "errbar" else 7.0
            item_w = icon_w + txt_gap + _estimate_text_px(ltxt, lbl_fs) * 1.06 + 18.0
            if cur_lx + item_w - 18.0 > ix + iw - 6.0 and cur_lx > ix + 10.0:
                cur_lx, leg_row = ix + 8.0, leg_row + 1
            cy_l = iy + 6.0 + leg_row * leg_row_h + leg_row_h * 0.5
            if kind_l == "swatch":
                parts.append(f'<rect x="{cur_lx:.1f}" y="{cy_l - 7:.1f}" width="14" height="14" rx="3" fill="{col_f}" stroke="{col_s}" stroke-width="0.9"/>')
            else:
                parts.append(f'<path d="M {cur_lx + 1:.1f} {cy_l:.1f} L {cur_lx + 21:.1f} {cy_l:.1f} M {cur_lx + 1:.1f} {cy_l - 5:.1f} L {cur_lx + 1:.1f} {cy_l + 5:.1f} M {cur_lx + 21:.1f} {cy_l - 5:.1f} L {cur_lx + 21:.1f} {cy_l + 5:.1f}" fill="none" stroke="{col_s}" stroke-width="1.8" stroke-linecap="round"/>')
            parts.append(f'<text id="{lid}" x="{cur_lx + icon_w + txt_gap:.1f}" y="{cy_l + lbl_fs * 0.35:.1f}" font-size="{lbl_fs:.1f}" font-weight="600" fill="#1E293B">{_format_bio_svg_text(ltxt, lbl_fs)}</text>')
            cur_lx += item_w

        leg_bottom = iy + 10.0 + (leg_row + 1) * leg_row_h
        parts.append(f'<line x1="{ix + 6:.1f}" y1="{leg_bottom:.1f}" x2="{ix + iw - 6:.1f}" y2="{leg_bottom:.1f}" stroke="#E2E8F0" stroke-width="1.0"/>')
        plot_top = leg_bottom + 12.0

        # 3. Tight data-driven xlim FIRST so exact interior slack reclaims wide plot axis (>=52-58% of card!)
        if is_lin_pos:
            max_pos = max(0.4, max(values[i] + (errs[i] if errs is not None else 0.0) for i in range(n)))
            xlim = max(max_pos * 1.06, math.ceil((max_pos * 1.15 - (0.04 if max_pos >= 1.5 else 0.0)) * 2.0) / 2.0)
            val_strs = [f"{values[i]:.2f}" + (f" ± {errs[i]:.2f}" if errs is not None else "") for i in range(n)]
        else:
            max_abs = max(0.4, max(abs(values[i]) + (errs[i] if errs is not None else 0.0) for i in range(n)))
            xlim = max(max_abs * 1.06, math.ceil((max_abs * 1.12 - (0.04 if max_abs >= 1.5 else 0.0)) * 2.0) / 2.0)
            val_strs = [f"{('0.00' if abs(values[i]) < 1e-9 else f'{values[i]:+.2f}')}" + (f" ± {errs[i]:.2f}" if errs is not None else "") for i in range(n)]
        val_ws = [_estimate_text_px(s, lbl_fs) * 1.04 for s in val_strs]

        raw_max_lbl = max(_estimate_text_px(lb, lbl_fs) * 1.04 for lb in labels[:n])
        max_lbl_cap = min(iw * 0.285, max(78.0, raw_max_lbl + 8.0))
        wrapped_lbls = [self._wrap_barh_label(lb, lbl_fs, max(64.0, (max_lbl_cap - 6.0) / 1.04)) for lb in labels[:n]]
        actual_lbl_w = max(_estimate_text_px(ln, lbl_fs) * 1.04 for wls in wrapped_lbls for ln in wls)
        lbl_right_x = ix + 8.0 + min(max_lbl_cap, actual_lbl_w + 4.0)

        base_left = lbl_right_x + 12.0
        avail_w_raw = max(140.0, (ix + iw - 10.0) - base_left)
        if is_lin_pos:
            def _lin_rpad(span_c: float) -> float:
                rp = 6.0
                for ii in range(n):
                    ri = (values[ii] + (errs[ii] if errs is not None else 0.0)) / max(1e-6, xlim)
                    rp = max(rp, val_ws[ii] + 12.0 - max(0.0, 1.0 - ri) * span_c)
                return rp
            lo_s, hi_s = 120.0, avail_w_raw
            if lo_s + _lin_rpad(lo_s) > avail_w_raw:
                axis_span = max(120.0, avail_w_raw - min(avail_w_raw * 0.35, _lin_rpad(lo_s)))
                left_val_pad = 0.0
                right_val_pad = max(4.0, avail_w_raw - axis_span)
            else:
                for _ in range(14):
                    mid_s = 0.5 * (lo_s + hi_s)
                    if mid_s + _lin_rpad(mid_s) <= avail_w_raw:
                        lo_s = mid_s
                    else:
                        hi_s = mid_s
                axis_span = lo_s
                left_val_pad = 0.0
                right_val_pad = max(6.0, avail_w_raw - axis_span)
            half_span = axis_span * 0.5
        else:
            def _div_pads(hs_c: float) -> Tuple[float, float]:
                lp, rp = 0.0, 6.0
                for ii in range(n):
                    ei = errs[ii] if errs is not None else 0.0
                    vi = values[ii]
                    if vi < 0.0:
                        rn = (abs(vi) + ei) / max(1e-6, xlim)
                        lp = max(lp, val_ws[ii] + 12.0 - max(0.0, 1.0 - rn) * hs_c)
                    else:
                        rp_i = (vi + ei) / max(1e-6, xlim)
                        rp = max(rp, val_ws[ii] + 12.0 - max(0.0, 1.0 - rp_i) * hs_c)
                return lp, rp
            lo_h, hi_h = 60.0, avail_w_raw * 0.5
            lp0, rp0 = _div_pads(lo_h)
            if lp0 + 2.0 * lo_h + rp0 > avail_w_raw:
                s_pad = max(0.0, avail_w_raw - 120.0) / max(1.0, lp0 + rp0)
                left_val_pad, right_val_pad = lp0 * s_pad, rp0 * s_pad
                axis_span = max(120.0, avail_w_raw - left_val_pad - right_val_pad)
                half_span = axis_span * 0.5
            else:
                for _ in range(14):
                    mid_h = 0.5 * (lo_h + hi_h)
                    lpm, rpm = _div_pads(mid_h)
                    if lpm + 2.0 * mid_h + rpm <= avail_w_raw:
                        lo_h = mid_h
                    else:
                        hi_h = mid_h
                half_span = lo_h
                left_val_pad, right_val_pad = _div_pads(half_span)
                axis_span = 2.0 * half_span
        plot_left = base_left + left_val_pad
        plot_x_max = plot_left + axis_span
        x_zero = plot_left if is_lin_pos else (plot_left + half_span)
        xlabel_cx = plot_left + half_span

        # 4. Vertical axis: compact pitch for sparse charts (n<8); full comfortable height for dense charts (n>=8)
        tick_h = lbl_fs * 1.15
        bottom_axis_h = 30.0 + 2.30 * lbl_fs
        max_lbl_lines = max((len(wls) for wls in wrapped_lbls), default=1)
        min_safe_row_h = max(lbl_fs * 1.65, max_lbl_lines * (lbl_fs * 1.24) + 10.0)
        avail_plot_h = max(n * min_safe_row_h, (iy + ih - bottom_axis_h) - plot_top)
        if n >= 8:
            has_notes_b = bool(getattr(self, "notes", None) or getattr(self, "footnotes", None))
            sum_res = (
                210.0 if (has_notes_b and avail_plot_h > n * 52.0 + 210.0)
                else (165.0 if avail_plot_h > n * 58.0 + 165.0 else 0.0)
            )
            max_row_h = max(min_safe_row_h, max(46.0, min(68.0, (avail_plot_h - sum_res) / n)))
        else:
            cap_stride = 52.0 if n <= 6 else 48.0
            max_row_h = max(min_safe_row_h, min(cap_stride, round(lbl_fs * 2.55, 1)))
        row_h = min(max_row_h, avail_plot_h / n)
        plot_bottom = plot_top + n * row_h
        bar_h = min(30.0 if n >= 8 else 28.0, max(16.0, row_h * 0.56))

        # 5. Integer ticks & subtle dashed vertical gridlines
        if is_lin_pos:
            if xlim < 1.0:
                ticks = [0.0, round(xlim * 0.5, 2), xlim]
            else:
                max_int = int(math.floor(xlim + 1e-9))
                chosen_step = 1
                for cand_step in (1, 2, 5, 10, 20, 50, 100):
                    cticks = [float(t) for t in range(0, max_int + 1) if t % cand_step == 0]
                    max_tw = max((len(f"{t:g}") * lbl_fs * 0.54 for t in cticks), default=lbl_fs)
                    chosen_step = cand_step
                    if (cand_step / xlim) * axis_span >= (max_tw + 10.0):
                        break
                ticks = [float(t) for t in range(0, max_int + 1) if t % chosen_step == 0]
            px_scale = axis_span / xlim
        else:
            if xlim < 1.0:
                ticks = [-xlim, 0.0, xlim]
            else:
                max_int = int(math.floor(xlim + 1e-9))
                chosen_step = 1
                for cand_step in (1, 2, 5, 10, 20, 50, 100):
                    cticks = [float(t) for t in range(-max_int, max_int + 1) if t % cand_step == 0]
                    max_tw = max((len(f"{t:g}") * lbl_fs * 0.54 for t in cticks), default=lbl_fs)
                    chosen_step = cand_step
                    if (cand_step / (2.0 * xlim)) * axis_span >= (max_tw + 10.0):
                        break
                ticks = [float(t) for t in range(-max_int, max_int + 1) if t % chosen_step == 0]
            px_scale = half_span / xlim

        def _x(val: float) -> float:
            return x_zero + val * px_scale

        for k, tv in enumerate(ticks):
            if abs(tv) >= 1e-9 and (not is_lin_pos or abs(tv - ref_val) >= 1e-9):
                tx_g = _x(tv)
                parts.append(f'<line id="{panel_id}-grid-{k}" x1="{tx_g:.1f}" y1="{plot_top:.1f}" x2="{tx_g:.1f}" y2="{plot_bottom:.1f}" stroke="#E2E8F0" stroke-width="1.0" stroke-dasharray="3,3"/>')
        parts.append(f'<line id="{panel_id}-zero-axis" x1="{x_zero:.1f}" y1="{plot_top:.1f}" x2="{x_zero:.1f}" y2="{plot_bottom:.1f}" stroke="#475569" stroke-width="1.8"/>')
        if is_lin_pos and ref_val == 1.0:
            x_ref = _x(1.0)
            parts.append(f'<line id="{panel_id}-ref-axis" x1="{x_ref:.1f}" y1="{plot_top:.1f}" x2="{x_ref:.1f}" y2="{plot_bottom:.1f}" stroke="#475569" stroke-width="1.6" stroke-dasharray="5,3"/>')
        parts.append(f'<line id="{panel_id}-xaxis" x1="{plot_left:.1f}" y1="{plot_bottom:.1f}" x2="{plot_x_max:.1f}" y2="{plot_bottom:.1f}" stroke="#64748B" stroke-width="1.4"/>')

        tick_lbl_y = plot_bottom + 7.0 + lbl_fs * 0.92
        for k, tv in enumerate(ticks):
            tx_g = _x(tv)
            t_txt = "0" if abs(tv) < 1e-9 else f"{tv:g}"
            parts.append(f'<line x1="{tx_g:.1f}" y1="{plot_bottom:.1f}" x2="{tx_g:.1f}" y2="{plot_bottom + 5:.1f}" stroke="#64748B" stroke-width="1.3"/>')
            parts.append(f'<text id="{panel_id}-xtick-{k}" x="{tx_g:.1f}" y="{tick_lbl_y:.1f}" text-anchor="middle" font-size="{lbl_fs:.1f}" fill="#334155">{_xml_escape(t_txt)}</text>')

        raw_xl = _clean_human_phrase(str(bp.get("xlabel") or "").strip())
        if raw_xl:
            if errs is None and ("±" in raw_xl or "+/-" in raw_xl):
                raw_xl = re.sub(r"\s*\(?\s*(?:±|\+/-)\s*.*$", "", raw_xl).strip() or "log2FC"
            xlabel_y = plot_bottom + 18.0 + tick_h + lbl_fs * 0.92
            parts.append(f'<text id="{panel_id}-xlabel" x="{xlabel_cx:.1f}" y="{xlabel_y:.1f}" text-anchor="middle" font-size="{lbl_fs:.1f}" font-weight="600" fill="#0F172A">{_format_bio_svg_text(raw_xl, lbl_fs)}</text>')
            axis_bottom_y = xlabel_y + lbl_fs * 0.35
        else:
            axis_bottom_y = tick_lbl_y + lbl_fs * 0.35

        # 6. Bars, error bars, right-aligned y-labels (auto-italic pure gene symbols), and zero-collision value labels
        line_h = lbl_fs * 1.24
        cap_h = min(10.0, bar_h * 0.46)
        bar_vlim = (
            (canvas.quant_vlim or 3.5)
            if (is_log2fc_panel or (canvas._used_rdbu and canvas.quant_vlim and max(abs(x) for x in values[:n]) <= canvas.quant_vlim * 1.35))
            else max(0.4, max(abs(x) for x in values[:n]) * 1.05)
        )
        for i in range(n):
            cy = plot_top + (i + 0.5) * row_h
            v, e = values[i], (errs[i] if errs is not None else 0.0)
            x_val, err_px = _x(v), e * px_scale

            wlines = wrapped_lbls[i]
            is_gene_lbl = len(wlines) == 1 and self._is_pure_gene_symbol(wlines[0], is_log2fc_panel=is_log2fc_panel, is_lin_pos=is_lin_pos)
            it_attr = ' font-style="italic"' if is_gene_lbl else ""
            fy_l = cy - (len(wlines) - 1) * line_h / 2.0 + lbl_fs * 0.35
            tspans = "".join(_format_svg_line_tspans(ls, lbl_fs, lbl_right_x, fy_l + li * line_h) for li, ls in enumerate(wlines))
            parts.append(f'<text id="{panel_id}-ylbl-{i}" text-anchor="end" font-size="{lbl_fs:.1f}"{it_attr} font-weight="600" fill="#0F172A">{tspans}</text>')

            c_override = custom_cols[i] if (custom_cols and i < len(custom_cols) and custom_cols[i]) else None
            if is_lin_pos:
                if ref_val == 1.0 and abs(v - 1.0) <= 1e-6:
                    bfill, bstroke, vcol = c_override or "#64748B", "#334155", "#334155"
                elif ref_val == 1.0 and v < 1.0 - 1e-6:
                    bfill, bstroke, vcol = c_override or "#2166AC", "#1E3A8A", "#1E3A8A"
                else:
                    bfill, bstroke, vcol = c_override or "#0F766E", "#115E59", "#115E59"
                bx, bw = x_zero, max(1.5, x_val - x_zero)
            elif v >= 0.0:
                bx, bw = x_zero, max(1.5, x_val - x_zero)
                bfill = c_override or _bc.map_rdbu_r(v, bar_vlim, canvas.palette)[0]
                bstroke, vcol = "#7F1D1D", "#7F1D1D"
            else:
                bx, bw = x_val, max(1.5, x_zero - x_val)
                bfill = c_override or _bc.map_rdbu_r(v, bar_vlim, canvas.palette)[0]
                bstroke, vcol = "#1E3A8A", "#1E3A8A"
            parts.append(f'<rect id="{panel_id}-bar-{i}" x="{bx:.1f}" y="{cy - bar_h / 2:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" rx="3" fill="{bfill}" stroke="{bstroke}" stroke-width="0.9"/>')

            eff_lo, eff_hi = x_val, x_val
            if errs is not None and e > 1e-9:
                x_lo = max(plot_left + 2.0, x_val - err_px)
                x_hi = min(plot_x_max - 2.0, x_val + err_px)
                eff_lo, eff_hi = min(x_lo, x_val - err_px), max(x_hi, x_val + err_px)
                d_err = (
                    f"M {x_lo:.1f} {cy:.1f} L {x_hi:.1f} {cy:.1f} "
                    f"M {x_lo:.1f} {cy - cap_h / 2:.1f} L {x_lo:.1f} {cy + cap_h / 2:.1f} "
                    f"M {x_hi:.1f} {cy - cap_h / 2:.1f} L {x_hi:.1f} {cy + cap_h / 2:.1f}"
                )
                parts.append(f'<path d="{d_err}" fill="none" stroke="#FFFFFF" stroke-width="3.8" stroke-linecap="round" opacity="0.92"/>')
                parts.append(f'<path id="{panel_id}-err-{i}" d="{d_err}" fill="none" stroke="#0F172A" stroke-width="1.8" stroke-linecap="round"/>')

            if is_lin_pos or v >= 0.0:
                v_tx, v_anch = eff_hi + 10.0, "start"
            else:
                v_tx, v_anch = eff_lo - 10.0, "end"
            parts.append(f'<text id="{panel_id}-val-{i}" x="{v_tx:.1f}" y="{cy + lbl_fs * 0.35:.1f}" text-anchor="{v_anch}" font-size="{lbl_fs:.1f}" font-weight="600" fill="{vcol}">{_xml_escape(val_strs[i])}</text>')

        records = bp.get("data_records")
        if records is None:
            records = [
                ({"label": labels[i], "value": values[i], "error": errs[i]} if errs is not None else {"label": labels[i], "value": values[i]})
                for i in range(n)
            ]

        # 7. Publication-style Quantitative & Pathway Summary when leftover vertical space >= 120px
        leftover_h = (iy + ih) - axis_bottom_y
        if leftover_h >= 120.0:
            sum_fs = canvas._px(6.1)
            hdr_s_fs = canvas._px(6.25)
            div_y = round(axis_bottom_y + 16.0, 1)
            box_x, box_w = ix + 8.0, max(120.0, iw - 16.0)
            box_y = round(div_y + 12.0, 1)
            box_h = round(max(84.0, (iy + ih - 4.0) - box_y), 1)
            parts.append(f'<line id="{panel_id}-summary-div" x1="{box_x:.1f}" y1="{div_y:.1f}" x2="{box_x + box_w:.1f}" y2="{div_y:.1f}" stroke="#E2E8F0" stroke-width="1.2"/>')
            parts.append(f'<rect id="{panel_id}-summary-box" x="{box_x:.1f}" y="{box_y:.1f}" width="{box_w:.1f}" height="{box_h:.1f}" rx="8" fill="#F8FAFC" stroke="#E2E8F0" stroke-width="1.0"/>')
            sum_title = "定量与通路摘要" if is_zh else "Quantitative & Pathway Summary"
            cur_sy = box_y + hdr_s_fs + 12.0
            parts.append(f'<text id="{panel_id}-summary-title" x="{box_x + 14.0:.1f}" y="{cur_sy:.1f}" font-size="{hdr_s_fs:.1f}" font-weight="700" fill="#0F172A">{_xml_escape(sum_title)}</text>')
            cur_sy += 10.0

            n_up = sum(1 for v_i in values[:n] if (v_i > ref_val + 1e-6 if is_lin_pos else v_i > 1e-9))
            n_dn = sum(1 for v_i in values[:n] if (v_i < ref_val - 1e-6 if is_lin_pos else v_i < -1e-9))
            n_eq = n - n_up - n_dn
            # Deduplicate pathway entities by canonical symbol so PPARG + Pparg count as 1 unique DEG!
            p_meas = self._dedup_entities_by_symbol(
                [e_o for e_o in canvas.entities.values() if e_o.get("log2fc") is not None], by_abs_fc=True
            )
            p_na = self._dedup_entities_by_symbol([e_o for e_o in canvas.entities.values() if e_o.get("is_na")])
            p_unm = self._dedup_entities_by_symbol([
                e_o for e_o in canvas.entities.values()
                if e_o.get("log2fc") is None and not e_o.get("is_na") and e_o.get("kind") in _NEUTRAL_KINDS
            ])
            p_lof = self._dedup_entities_by_symbol([e_o for e_o in canvas.entities.values() if e_o.get("lof")])

            # Labeled compact data-driven stacked proportion bar (never an unlabeled decorative bar!)
            if (n_up + n_dn) > 0 and box_h >= 150.0:
                pb_x, pb_w, pb_h = box_x + 14.0, max(60.0, box_w - 28.0), 10.0
                na_seg = len(p_na) if is_log2fc_panel else n_eq
                tot_seg = max(1, n_up + n_dn + na_seg)
                w_up = pb_w * (n_up / tot_seg)
                w_dn = pb_w * (n_dn / tot_seg)
                w_na = max(0.0, pb_w - w_up - w_dn)
                c_up = "#0F766E" if is_lin_pos else "#B2182B"
                if is_lin_pos:
                    pb_lbl = (f"分布: {n_up} 升高 / {n_eq} 基线 / {n_dn} 降低" if is_zh else f"Chart balance: {n_up} elev / {n_eq} base / {n_dn} low")
                elif is_log2fc_panel:
                    na_suf = f" / {len(p_na)} NA" if p_na else ""
                    pb_lbl = (f"分布: {n_up} 上调 / {n_dn} 下调{na_suf}" if is_zh else f"Chart balance: {n_up} up / {n_dn} down{na_suf}")
                else:
                    pb_lbl = (f"分布: {n_up} 正向 / {n_dn} 负向" if is_zh else f"Chart balance: {n_up} pos / {n_dn} neg")
                bl_fs = canvas._px(6.0)
                cur_sy += bl_fs * 0.85
                parts.append(f'<text id="{panel_id}-summary-barlbl" x="{pb_x:.1f}" y="{cur_sy:.1f}" font-size="{bl_fs:.1f}" font-weight="600" fill="#475569">{_xml_escape(pb_lbl)}</text>')
                cur_sy += 6.0
                parts.append(f'<rect x="{pb_x:.1f}" y="{cur_sy:.1f}" width="{pb_w:.1f}" height="{pb_h:.1f}" rx="4" fill="#E2E8F0"/>')
                if w_up > 0.5:
                    parts.append(f'<rect x="{pb_x:.1f}" y="{cur_sy:.1f}" width="{w_up:.1f}" height="{pb_h:.1f}" rx="3" fill="{c_up}"/>')
                if w_dn > 0.5:
                    parts.append(f'<rect x="{pb_x + w_up:.1f}" y="{cur_sy:.1f}" width="{w_dn:.1f}" height="{pb_h:.1f}" rx="3" fill="#2166AC"/>')
                if w_na > 0.5:
                    parts.append(f'<rect x="{pb_x + w_up + w_dn:.1f}" y="{cur_sy:.1f}" width="{w_na:.1f}" height="{pb_h:.1f}" rx="3" fill="#94A3B8"/>')
                cur_sy += pb_h + 10.0

            def _short_lbl(s_lb: str) -> str:
                s_c = _format_plain_sci_text(str(s_lb or "").strip())
                return (s_c[:22] + "…") if len(s_c) > 23 else s_c

            def _fmt_v(val_x: float) -> str:
                return f"{val_x:.2f}" if is_lin_pos else f"{val_x:+.2f}"

            sum_bullets: List[Tuple[str, Optional[str]]] = []
            # Priority 1: Concise deduplicated unique counts
            if is_lin_pos:
                sum_bullets.append((f"定量条目 (n={n}): 升高 {n_up}, 基线 {n_eq}, 降低 {n_dn}" if is_zh else f"Measured entries (n={n}): {n_up} elevated, {n_eq} baseline, {n_dn} reduced", None))
            elif is_log2fc_panel:
                deg_note = ""
                if p_meas and len(p_meas) != n:
                    pm_up = sum(1 for e_o in p_meas if float(e_o["log2fc"]) > 1e-9)
                    pm_dn = sum(1 for e_o in p_meas if float(e_o["log2fc"]) < -1e-9)
                    deg_note = (f" | 通路去重 DEG: {len(p_meas)} ({pm_up}↑/{pm_dn}↓)" if is_zh else f" | Pathway unique DEGs: {len(p_meas)} ({pm_up} up, {pm_dn} down)")
                sum_bullets.append((
                    (f"定量标志物 (n={n}): 上调 {n_up}, 下调 {n_dn}{deg_note}" if is_zh else f"Measured markers (n={n}): {n_up} up, {n_dn} down{deg_note}"),
                    None,
                ))
            else:
                if p_meas:
                    pm_up = sum(1 for e_o in p_meas if float(e_o["log2fc"]) > 1e-9)
                    pm_dn = sum(1 for e_o in p_meas if float(e_o["log2fc"]) < -1e-9)
                    sum_bullets.append((
                        f"通路唯一 DEG (n={len(p_meas)}): 上调 {pm_up}, 下调 {pm_dn}" if is_zh
                        else f"Pathway unique DEGs (n={len(p_meas)}): {pm_up} up, {pm_dn} down",
                        None,
                    ))
                else:
                    sum_bullets.append((f"图表条目 (n={n}): 正向 {n_up}, 负向 {n_dn}" if is_zh else f"Chart entries (n={n}): {n_up} pos, {n_dn} neg", None))

            # Priority 2: Deduplicated NA / Unmeasured / LOF status
            status_bits: List[str] = []
            if p_na:
                na_names = ", ".join(_short_lbl(str(e_o["label"])) for e_o in p_na[:3])
                status_bits.append(f"NA: {len(p_na)} ({na_names})" if len(p_na) <= 3 else f"NA: {len(p_na)} ({na_names}…)")
            if p_unm:
                status_bits.append(f"未测蛋白: {len(p_unm)}" if is_zh else f"Unmeasured: {len(p_unm)}")
            if p_lof:
                lof_names = ", ".join(_short_lbl(str(e_o["label"])) for e_o in p_lof[:3])
                status_bits.append(f"LOF: {len(p_lof)} ({lof_names})" if len(p_lof) <= 3 else f"LOF: {len(p_lof)} ({lof_names}…)")
            if status_bits:
                sum_bullets.append(("; ".join(status_bits), None))

            # Priority 3: Optional FDR / padj range if present in data_records
            q_vals: List[float] = []
            q_key_lbl = "FDR q"
            for dr in records:
                if not isinstance(dr, dict):
                    continue
                for qk, ql in (("FDR_q", "FDR q"), ("fdr_q", "FDR q"), ("fdr", "FDR"), ("padj", "padj"), ("pvalue", "p")):
                    qv = dr.get(qk)
                    if isinstance(qv, (int, float)) and not math.isnan(float(qv)):
                        q_vals.append(float(qv))
                        q_key_lbl = ql
                        break
            if q_vals:
                q_lo, q_hi = min(q_vals), max(q_vals)
                sum_bullets.append((f"{q_key_lbl} (n={len(q_vals)}): {q_lo:.4g}–{q_hi:.4g}", None))

            # Priority 4: Explicit footnotes/notes & conflict/missing disclosures
            for fn_txt in list(getattr(self, "notes", [])) + list(getattr(self, "footnotes", [])):
                fn_c = _format_plain_sci_text(str(fn_txt or "").strip())
                if fn_c:
                    sum_bullets.append((fn_c, None))

            _note_kw = re.compile(r"conflict|contradict|missing|caveat|source|note[:：]|矛盾|冲突|缺失|注[:：]|未提供|采信", re.I)
            moved_set = getattr(canvas, "_panel_b_moved_notes", None)
            if moved_set is None:
                moved_set = set()
                setattr(canvas, "_panel_b_moved_notes", moved_set)
            for _chx, raw_el in self._extra_legend:
                el_c = str(raw_el or "").strip()
                if el_c and el_c not in moved_set and (len(el_c) >= 34 or _note_kw.search(el_c)):
                    sum_bullets.append((_format_plain_sci_text(el_c), el_c))

            # Priority 5: Compact single-line range ONLY when chart is sparse & room is generous (avoid repeating bar labels!)
            if n <= 6 and box_h >= 210.0 and len(sum_bullets) < 5:
                if is_lin_pos:
                    top_hi = max(zip(values[:n], labels[:n]), default=None)
                    if top_hi:
                        sum_bullets.append(((f"最高值: {_short_lbl(top_hi[1])} ({_fmt_v(top_hi[0])})" if is_zh else f"Peak: {_short_lbl(top_hi[1])} ({_fmt_v(top_hi[0])})"), None))
                else:
                    src_pairs = (
                        [(float(e_o["log2fc"]), str(e_o["label"])) for e_o in p_meas]
                        if (p_meas and not is_log2fc_panel)
                        else [(values[i], labels[i]) for i in range(n)]
                    )
                    max_p = max((pr for pr in src_pairs if pr[0] > 1e-9), default=None)
                    min_p = min((pr for pr in src_pairs if pr[0] < -1e-9), default=None)
                    r_bits = []
                    if max_p:
                        r_bits.append(f"{_short_lbl(max_p[1])} ({max_p[0]:+.2f})")
                    if min_p:
                        r_bits.append(f"{_short_lbl(min_p[1])} ({min_p[0]:+.2f})")
                    if r_bits:
                        sum_bullets.append(((("极值: " if is_zh else "Range: ") + " / ".join(r_bits)), None))

            lh_s = round(sum_fs * 1.40, 1)
            max_sum_w = max(80.0, (box_w - 28.0) / 1.08)
            max_sy = box_y + box_h - 10.0
            cur_sy += sum_fs * 0.85
            s_idx = 0
            for bul_txt, orig_extra in sum_bullets:
                if s_idx >= 5:
                    break
                wls_s = _wrap_plain_lines(f"• {bul_txt}", sum_fs, max_sum_w)
                need_y = cur_sy + (len(wls_s) - 1) * lh_s + sum_fs * 0.30
                if need_y > max_sy:
                    continue
                tsp_s = "".join(
                    f'<tspan x="{box_x + 14.0:.1f}" y="{cur_sy + li * lh_s:.1f}">{_xml_escape(ln)}</tspan>'
                    for li, ln in enumerate(wls_s)
                )
                parts.append(f'<text id="{panel_id}-summary-{s_idx}" font-size="{sum_fs:.1f}" fill="#334155">{tsp_s}</text>')
                cur_sy += len(wls_s) * lh_s + 4.0
                s_idx += 1
                if orig_extra is not None:
                    moved_set.add(orig_extra)

        canvas.raw("layer-panels", f'<g id="{panel_id}">{"".join(parts)}</g>')
        canvas.panels.append({"id": panel_id, "kind": "pure_svg_barh", "title": bp_title, "bbox": [round(fx, 1), round(fy, 1), round(fw, 1), round(fh, 1)], "data_records": records, "source_ref": bp["source_ref"]})
        return panel_id

    def _order_cleft_items(self, ci: List[Dict[str, Any]]) -> None:
        auto = [it for it in ci if it.get("row") is None]
        if len(auto) <= 1:
            return
        rk = {"metabolite": 0, "protein": 1, "enzyme": 1, "complex": 1, "kinase": 1, "cytokine": 2, "drug": 3}
        by_id, d_ord = {it["id"]: it for it in auto}, {it["id"]: i for i, it in enumerate(auto)}
        topo, _, _, comps = self._graph_topo_comps(set(by_id), d_ord)
        tpos = {u: i for i, u in enumerate(topo)}
        blocks = sorted((min(rk.get(str(by_id[u].get("kind", "")), 4) for u in cp), min(d_ord[u] for u in cp), sorted(cp, key=tpos.__getitem__)) for cp in comps)
        used_r, nr = {int(it["row"]) for it in ci if it.get("row") is not None}, 0
        for _, _, oc in blocks:
            for u in oc:
                while nr in used_r:
                    nr += 1
                by_id[u]["row"] = nr
                if by_id[u].get("col") is None:
                    by_id[u]["col"] = 0
                used_r.add(nr); nr += 1

    def _optimize_vertical_layout(
        self,
        by_container: Dict[str, List[Dict[str, Any]]],
        work_receptors: List[Dict[str, Any]],
        orgs_by_band: Dict[str, List[Dict[str, Any]]],
        cell_rows: Optional[List[List[int]]] = None,
        cleft_items_map: Optional[Dict[int, List[Dict[str, Any]]]] = None,
    ) -> None:
        """Global multi-band Sugiyama warm-start + deterministic 2D grid swap (auto items only!)."""
        is_mc = (self.layout == "multi_cell" and bool(self._cells))
        out_e: Dict[str, List[Tuple[str, str]]] = {}
        in_e: Dict[str, List[Tuple[str, str]]] = {}
        undir_e: Dict[str, set[str]] = {}
        edge_pairs: List[Tuple[str, str, str]] = []
        for ed in self._edges:
            s, d, pol = ed["src"], ed["dst"], str(ed.get("polarity") or "activation")
            if s == d:
                continue
            out_e.setdefault(s, []).append((d, pol))
            in_e.setdefault(d, []).append((s, pol))
            undir_e.setdefault(s, set()).add(d)
            undir_e.setdefault(d, set()).add(s)
            edge_pairs.append((s, d, pol))

        # Container geometry metadata & vertical tier rank for every entity
        ent_rank: Dict[str, float] = {}
        ent_cont: Dict[str, str] = {}
        ent_is_org: set[str] = set()
        cont_meta: Dict[str, Dict[str, Any]] = {}
        pinned_pos: Dict[str, Tuple[float, float]] = {}

        if is_mc and cell_rows:
            row_clefts_o = [[rc[j] for j in range(len(rc) - 1)] for rc in cell_rows]
            for r_i, rc in enumerate(cell_rows):
                yb = r_i * 10.0
                for loc_j, idx in enumerate(rc):
                    cell = self._cells[idx]
                    cid = cell["id"]
                    cont_meta[cid] = {"max_cols": 2, "x_base": loc_j * 2.0, "x_span": 1.0, "y_base": yb, "y_span": 3.2, "is_org": False, "has_nuc": bool(cell["has_nucleus"]), "nuc_id": f"{cid}_nucleus"}
                    for it in by_container.get(cid, []):
                        ent_rank[it["id"]] = yb + 1.0
                        ent_cont[it["id"]] = cid
                    if cell["has_nucleus"]:
                        nid_c = f"{cid}_nucleus"
                        cont_meta[nid_c] = {"max_cols": 2, "x_base": loc_j * 2.0, "x_span": 1.0, "y_base": yb + 4.4, "y_span": 2.8, "is_org": False, "has_nuc": False, "nuc_id": ""}
                        for it in by_container.get(nid_c, []):
                            ent_rank[it["id"]] = yb + 5.0
                            ent_cont[it["id"]] = nid_c
                    for sr in self._synapse_receptors:
                        if sr["cell_id"] == cid:
                            sx_p = loc_j * 2.0 + (-0.18 if sr["side"] == "left" else 1.18)
                            sy_p = yb + (int(sr["row"]) if sr.get("row") is not None else 0) * 0.9
                            pinned_pos[sr["id"]] = (sx_p, sy_p)
                            ent_rank[sr["id"]] = yb
                            ent_cont[sr["id"]] = f"__syn_{cid}"
                for loc_j, c_idx in enumerate(row_clefts_o[r_i]):
                    for k_c, it in enumerate((cleft_items_map or {}).get(c_idx, [])):
                        pinned_pos[it["id"]] = (loc_j * 2.0 + 1.5, yb + 1.2 + k_c * 0.75)
                        ent_rank[it["id"]] = yb + 1.2
                        ent_cont[it["id"]] = f"__cleft_{c_idx}"
        else:
            mem_after = {m["after_band"]: m["id"] for m in self._membranes}
            by_mem_r: Dict[str, List[Dict[str, Any]]] = {}
            for r in work_receptors:
                by_mem_r.setdefault(r["on"], []).append(r)
            for bi, b in enumerate(self._bands):
                bid = b["id"]
                b_orgs = orgs_by_band.get(bid, [])
                b_its = by_container.get(bid, [])
                mc_b = 4 if (not b_orgs or len(b_its) >= 11) else 3
                yb = bi * 4.0
                cont_meta[bid] = {"max_cols": mc_b, "x_base": 0.0, "x_span": 1.0, "y_base": yb, "y_span": 3.0, "is_org": False, "band_idx": bi}
                for it in b_its:
                    ent_rank[it["id"]] = float(bi)
                    ent_cont[it["id"]] = bid
                for org in b_orgs:
                    oid = org["id"]
                    cont_meta[oid] = {"max_cols": 2, "x_base": 1.25, "x_span": 0.25, "y_base": yb, "y_span": 3.0, "is_org": True, "band_idx": bi, "parent_band": bid}
                    for it in by_container.get(oid, []):
                        ent_rank[it["id"]] = float(bi)
                        ent_cont[it["id"]] = oid
                        ent_is_org.add(it["id"])
                mid = mem_after.get(bid)
                if mid:
                    rlist = by_mem_r.get(mid, [])
                    nr = max(1, len(rlist))
                    for ri, rec in enumerate(rlist):
                        c_r = int(rec["col"]) if rec.get("col") is not None else ri
                        pinned_pos[rec["id"]] = ((c_r + 0.5) / nr, yb + 3.45)
                        ent_rank[rec["id"]] = bi + 0.5
                        ent_cont[rec["id"]] = f"__mem_{mid}"

        # Per-container slot state for auto-placed items
        cont_slots: Dict[str, Dict[str, Tuple[int, int]]] = {}
        cont_auto: Dict[str, List[str]] = {}
        cont_dims: Dict[str, Tuple[int, int]] = {}
        cont_dna_ids: Dict[str, set[str]] = {}
        cont_roles: Dict[str, Dict[str, set[str]]] = {}

        for cid, meta in cont_meta.items():
            items = by_container.get(cid, [])
            if not items:
                continue
            auto_items = [it for it in items if it.get("col") is None and it.get("row") is None]
            if not auto_items:
                # Preserve explicit items in virtual coords
                _, _, sm_ex = self._assign_grid_items(items, max_cols=meta["max_cols"])
                cont_slots[cid] = sm_ex
                cont_auto[cid] = []
                cont_dims[cid] = (max((p[0] + 1 for p in sm_ex.values()), default=1), max((p[1] + 1 for p in sm_ex.values()), default=1))
                cont_dna_ids[cid] = {it["id"] for it in items if it.get("_is_dna")}
                cont_roles[cid] = {"dn_hub": set(), "up_fb": set(), "cat": set(), "nuc_fed": set()}
                continue

            max_cols = meta["max_cols"]
            decl_order = {it["id"]: i for i, it in enumerate(items)}
            occupied: set[Tuple[int, int]] = set()
            slots: Dict[str, Tuple[int, int]] = {}
            for it in items:
                if it.get("col") is not None or it.get("row") is not None:
                    c0 = max(0, int(it["col"]) if it.get("col") is not None else 0)
                    r0 = max(0, int(it["row"]) if it.get("row") is not None else 0)
                    while (c0, r0) in occupied:
                        c0 += 1
                    occupied.add((c0, r0))
                    slots[it["id"]] = (c0, r0)

            auto_ids = [it["id"] for it in auto_items]
            auto_set = set(auto_ids)
            dna_set = {it["id"] for it in auto_items if it.get("_is_dna")}
            non_dna = [u for u in auto_ids if u not in dna_set]
            dna_list = [u for u in auto_ids if u in dna_set]

            # Classify biological row-tier roles
            dn_hubs: set[str] = set()
            up_fbs: set[str] = set()
            pure_cats: set[str] = set()
            nuc_feds: set[str] = set()
            up_feds: set[str] = set()
            b_rank = ent_rank.get(auto_ids[0], 0.0)

            if not is_mc and not meta.get("is_org"):
                for u in non_dna:
                    outs = out_e.get(u, [])
                    ins = in_e.get(u, [])
                    low_t = [v for v, _ in outs if ent_rank.get(v, b_rank) > b_rank + 0.1]
                    up_t = [v for v, _ in outs if ent_rank.get(v, b_rank) < b_rank - 0.1]
                    same_out = [(v, p) for v, p in outs if v in auto_set]
                    same_in = [v for v, _ in ins if v in auto_set]
                    if any(ent_rank.get(v, b_rank) < b_rank - 0.1 for v, _ in ins):
                        up_feds.add(u)
                    if len(low_t) >= 2 or (len(low_t) >= 1 and not same_out and not up_t):
                        dn_hubs.add(u)
                    if any(p == "inhibition" and ent_rank.get(v, b_rank) < b_rank - 0.1 for v, p in outs):
                        up_fbs.add(u)
                    if same_out and all(p == "catalysis" for _, p in same_out) and not same_in:
                        pure_cats.add(u)
            elif is_mc and meta.get("has_nuc"):
                nuc_c = meta["nuc_id"]
                direct_nf = {u for u in non_dna if any(ent_cont.get(v) == nuc_c for v, _ in in_e.get(u, []))}
                nuc_feds.update(direct_nf)
                for u in non_dna:
                    if u in nuc_feds:
                        continue
                    has_syn_in = any(ent_cont.get(v, "").startswith("__syn_") for v, _ in in_e.get(u, []))
                    if (not has_syn_in) and any(v in direct_nf for v, _ in in_e.get(u, [])):
                        nuc_feds.add(u)

            # Topological depth inside non_dna (ignoring feedback edges from up_fbs or to up_feds)
            nd_set = set(non_dna)
            topo, adj_in, _, _ = self._graph_topo_comps(nd_set, decl_order)
            tpos = {u: i for i, u in enumerate(topo)}
            depth: Dict[str, int] = {}
            for u in topo:
                ps = [p for p in adj_in[u] if tpos[p] < tpos[u] and p not in dn_hubs]
                depth[u] = (max(depth[p] for p in ps) + 1) if ps else 0

            # Pull pure catalysts toward their catalytic targets' depth
            eff_d: Dict[str, float] = {u: float(depth.get(u, 0)) for u in non_dna}
            for u in pure_cats:
                tgts = [eff_d[v] for v, p in out_e.get(u, []) if v in eff_d]
                if tgts:
                    eff_d[u] = sum(tgts) / len(tgts) - 0.05

            base_r = (max((cr[1] for cr in occupied), default=-1) + 1) if occupied else 0
            row_buckets: List[List[str]] = []
            if non_dna:
                nrows_nd = max(1, math.ceil(len(non_dna) / max_cols))
                max_d = max(depth.values(), default=0)
                if nrows_nd == 1 and (dn_hubs or nuc_feds) and len(non_dna) > max_cols:
                    nrows_nd = 2
                if max_d >= 1 and nrows_nd == 1 and len(non_dna) >= 2 and (dn_hubs or nuc_feds) and (len(non_dna) - len(dn_hubs | nuc_feds)) >= 1:
                    nrows_nd = 2
                # Sort non_dna into biological tier order
                def _tier_key(u: str) -> Tuple[int, float, int]:
                    if u in nuc_feds:
                        return (3, eff_d[u], decl_order[u])
                    if u in dn_hubs:
                        return (2, eff_d[u], decl_order[u])
                    if u in up_fbs:
                        return (0, min(0.5, eff_d[u]), decl_order[u])
                    if u in up_feds and eff_d[u] <= 0.5:
                        return (0, -0.2, decl_order[u])
                    return (1, eff_d[u], decl_order[u])
                ordered_nd = sorted(non_dna, key=_tier_key)
                if nrows_nd == 1:
                    row_buckets.append(ordered_nd)
                else:
                    # Place bottom-pinned hubs on the bottom row, up_fbs out of bottom row, others by depth
                    bot_nodes = [u for u in ordered_nd if u in dn_hubs or u in nuc_feds]
                    rest_nodes = [u for u in ordered_nd if u not in dn_hubs and u not in nuc_feds]
                    n_top_rows = max(1, nrows_nd - (1 if bot_nodes else 0))
                    while math.ceil(len(rest_nodes) / max_cols) > n_top_rows:
                        n_top_rows += 1
                    top_bkts: List[List[str]] = [[] for _ in range(n_top_rows)]
                    if rest_nodes:
                        for idx_r, u in enumerate(rest_nodes):
                            b_i = min(n_top_rows - 1, (idx_r * n_top_rows) // len(rest_nodes))
                            if len(top_bkts[b_i]) >= max_cols:
                                for alt_b in range(n_top_rows):
                                    if len(top_bkts[alt_b]) < max_cols:
                                        b_i = alt_b
                                        break
                            top_bkts[b_i].append(u)
                    row_buckets.extend(bkt for bkt in top_bkts if bkt)
                    for k in range(0, len(bot_nodes), max_cols):
                        row_buckets.append(bot_nodes[k : k + max_cols])
            if dna_list:
                dna_list.sort(key=lambda u: decl_order[u])
                for k in range(0, len(dna_list), max_cols):
                    row_buckets.append(dna_list[k : k + max_cols])

            for ro, bkt in enumerate(row_buckets):
                r_i = base_r + ro
                for ci, u in enumerate(bkt):
                    c_i = ci
                    while (c_i, r_i) in occupied:
                        c_i += 1
                    occupied.add((c_i, r_i))
                    slots[u] = (c_i, r_i)

            cont_slots[cid] = slots
            cont_auto[cid] = auto_ids
            cont_dims[cid] = (max(max_cols if len(items) >= max_cols else max((p[0] + 1 for p in slots.values()), default=1), max((p[0] + 1 for p in slots.values()), default=1)), max((p[1] + 1 for p in slots.values()), default=1))
            cont_dna_ids[cid] = dna_set
            cont_roles[cid] = {"dn_hub": dn_hubs, "up_fb": up_fbs, "cat": pure_cats, "nuc_fed": nuc_feds}

        # Active edges where both endpoints have coordinates
        all_known = set(pinned_pos) | {u for sm in cont_slots.values() for u in sm}
        active_edges = [(s, d, pol) for s, d, pol in edge_pairs if s in all_known and d in all_known]
        if not active_edges:
            return

        def _compute_vpos() -> Dict[str, Tuple[float, float]]:
            vp = dict(pinned_pos)
            for cid, sm in cont_slots.items():
                meta = cont_meta[cid]
                nc, nr = cont_dims[cid]
                xb, xs, yb, ys = meta["x_base"], meta["x_span"], meta["y_base"], meta["y_span"]
                for u, (c, r) in sm.items():
                    vx = xb + xs * ((c + 0.5) / max(1, nc))
                    vy = yb + ys * ((r + 0.5) / max(1, nr))
                    vp[u] = (vx, vy)
            return vp

        def _order_organelles(vp: Dict[str, Tuple[float, float]]) -> None:
            for cid, meta in cont_meta.items():
                if not meta.get("is_org") or len(cont_auto.get(cid, [])) < 2:
                    continue
                a_ids = cont_auto[cid]
                sm = cont_slots[cid]
                slots_used = sorted([sm[u] for u in a_ids], key=lambda cr: (cr[1], cr[0]))
                def _org_y(u: str) -> Tuple[float, int]:
                    nbs_y = [vp[v][1] for v in undir_e.get(u, ()) if v in vp and v not in sm]
                    return (sum(nbs_y) / len(nbs_y) if nbs_y else vp[u][1], a_ids.index(u))
                a_sorted = sorted(a_ids, key=_org_y)
                for u, cr in zip(a_sorted, slots_used):
                    sm[u] = cr

        # Step 1: 6 alternating top-down / bottom-up exact-permutation Sugiyama sweeps (<=4! = 24 perms/row)
        sweep_rows: List[Tuple[float, str, int]] = []
        for cid, a_ids in cont_auto.items():
            if not a_ids or cont_meta[cid].get("is_org"):
                continue
            sm = cont_slots[cid]
            yb = cont_meta[cid]["y_base"]
            rows_present = sorted({sm[u][1] for u in a_ids})
            for r_i in rows_present:
                sweep_rows.append((yb + r_i * 0.5, cid, r_i))
        sweep_rows.sort()

        for sw in range(6):
            order_rows = sweep_rows if (sw % 2 == 0) else list(reversed(sweep_rows))
            vp = _compute_vpos()
            for _, cid, r_i in order_rows:
                sm = cont_slots[cid]
                a_set = set(cont_auto[cid])
                row_u = [u for u in cont_auto[cid] if sm[u][1] == r_i]
                if len(row_u) < 2 or len(row_u) > 4:
                    continue
                cols_u = sorted(sm[u][0] for u in row_u)
                meta = cont_meta[cid]
                nc, nr = cont_dims[cid]
                xb, xs = meta["x_base"], meta["x_span"]
                inc_edges = [(s, d) for s, d, _ in active_edges if (s in row_u or d in row_u) and not (s in row_u and d in row_u)]
                if not inc_edges:
                    continue
                best_perm = tuple(row_u)
                best_sc = (10**9, 1e9)
                for perm in itertools.permutations(row_u):
                    for u, c_i in zip(perm, cols_u):
                        vp[u] = (xb + xs * ((c_i + 0.5) / max(1, nc)), vp[u][1])
                    cr_cnt = 0
                    for i1 in range(len(inc_edges)):
                        a1, b1 = inc_edges[i1]
                        p1, p2 = vp[a1], vp[b1]
                        for i2 in range(i1 + 1, len(inc_edges)):
                            a2, b2 = inc_edges[i2]
                            if a1 in (a2, b2) or b1 in (a2, b2):
                                continue
                            if _seg_strict_cross(p1, p2, vp[a2], vp[b2]):
                                cr_cnt += 1
                    dx_sum = sum(abs(vp[s][0] - vp[d][0]) for s, d in inc_edges)
                    sc_p = (cr_cnt, round(dx_sum, 5))
                    if sc_p < best_sc:
                        best_sc = sc_p
                        best_perm = perm
                for u, c_i in zip(best_perm, cols_u):
                    sm[u] = (c_i, r_i)
                    vp[u] = (xb + xs * ((c_i + 0.5) / max(1, nc)), vp[u][1])
            # Also align auto receptors on membranes
            if not is_mc:
                by_mem_a: Dict[str, List[Dict[str, Any]]] = {}
                for rec in work_receptors:
                    by_mem_a.setdefault(rec["on"], []).append(rec)
                for mid, rlist in by_mem_a.items():
                    if len(rlist) >= 2 and all(r.get("col") is None for r in rlist):
                        y_m = pinned_pos[rlist[0]["id"]][1]
                        rlist.sort(key=lambda r: (sum(nbs) / len(nbs) if (nbs := [vp[v][0] for v in undir_e.get(r["id"], ()) if v in vp]) else 0.5))
                        nr_m = len(rlist)
                        for ri, rec in enumerate(rlist):
                            pinned_pos[rec["id"]] = ((ri + 0.5) / nr_m, y_m)
            _order_organelles(_compute_vpos())

        # Step 2: Deterministic 2D coordinate-descent slot swaps (up to 5 passes across all containers jointly)
        all_nodes_list = list(all_known)

        def _global_energy() -> float:
            vp = _compute_vpos()
            cross_n = 0
            pass_n = 0
            wire_l = 0.0
            hier_pen = 0.0
            n_ed = len(active_edges)
            for i1 in range(n_ed):
                s1, d1, pol1 = active_edges[i1]
                p1, p2 = vp[s1], vp[d1]
                dx1, dy1 = p2[0] - p1[0], p2[1] - p1[1]
                seg_l = math.hypot(dx1, dy1)
                wire_l += math.hypot(dx1 * 1.4, dy1)
                if ent_cont.get(s1) == ent_cont.get(d1) and pol1 != "inhibition":
                    if p1[1] > p2[1] + 0.05:
                        hier_pen += 1.8
                for i2 in range(i1 + 1, n_ed):
                    s2, d2, _ = active_edges[i2]
                    if s1 in (s2, d2) or d1 in (s2, d2):
                        continue
                    if _seg_strict_cross(p1, p2, vp[s2], vp[d2]):
                        cross_n += 1
                if seg_l > 0.12:
                    ux, uy = dx1 / seg_l, dy1 / seg_l
                    xlo, xhi = min(p1[0], p2[0]) - 0.08, max(p1[0], p2[0]) + 0.08
                    ylo, yhi = min(p1[1], p2[1]) - 0.08, max(p1[1], p2[1]) + 0.08
                    for w in all_nodes_list:
                        if w == s1 or w == d1:
                            continue
                        pw = vp[w]
                        if not (xlo <= pw[0] <= xhi and ylo <= pw[1] <= yhi):
                            continue
                        proj = (pw[0] - p1[0]) * ux + (pw[1] - p1[1]) * uy
                        if 0.08 < proj < seg_l - 0.08:
                            perp = abs((pw[0] - p1[0]) * (-uy) + (pw[1] - p1[1]) * ux)
                            if perp < 0.09:
                                pass_n += 1
            for cid, roles in cont_roles.items():
                sm = cont_slots.get(cid)
                if not sm:
                    continue
                dna_s = cont_dna_ids.get(cid, set())
                non_dna_rows = [sm[u][1] for u in sm if u not in dna_s]
                max_nd_r = max(non_dna_rows, default=0)
                if max_nd_r >= 1:
                    for u in roles["dn_hub"] | roles["nuc_fed"]:
                        if u in sm and sm[u][1] < max_nd_r:
                            hier_pen += 2.5 * (max_nd_r - sm[u][1])
                    for u in roles["up_fb"]:
                        if u in sm and sm[u][1] >= max_nd_r:
                            hier_pen += 2.0
                for u in roles["cat"]:
                    if u in sm:
                        t_rs = [sm[v][1] for v, _ in out_e.get(u, []) if v in sm]
                        if t_rs:
                            hier_pen += 0.6 * abs(sm[u][1] - (sum(t_rs) / len(t_rs)))
            return 4.0 * cross_n + 2.5 * pass_n + hier_pen + 0.35 * wire_l

        cur_e = _global_energy()
        for _pass in range(5):
            improved = False
            for cid, a_ids in cont_auto.items():
                if len(a_ids) < 2 or cont_meta[cid].get("is_org"):
                    continue
                sm = cont_slots[cid]
                dna_s = cont_dna_ids.get(cid, set())
                nc, nr = cont_dims[cid]
                # 2a. Pairwise swaps among auto items (respecting dna_tss strict tier!)
                for i in range(len(a_ids)):
                    u = a_ids[i]
                    u_dna = u in dna_s
                    for j in range(i + 1, len(a_ids)):
                        v = a_ids[j]
                        if u_dna != (v in dna_s):
                            continue
                        pu, pv = sm[u], sm[v]
                        sm[u], sm[v] = pv, pu
                        ne = _global_energy()
                        if ne < cur_e - 1e-6:
                            cur_e = ne
                            improved = True
                        else:
                            sm[u], sm[v] = pu, pv
                # 2b. Shift auto items into empty slots in same grid (never emptying a row or crossing dna tier!)
                occ_now = set(sm.values())
                row_counts: Dict[int, int] = {}
                for _, rr in sm.values():
                    row_counts[rr] = row_counts.get(rr, 0) + 1
                max_nd_r = max((sm[x][1] for x in sm if x not in dna_s), default=-1)
                min_dna_r = min((sm[x][1] for x in sm if x in dna_s), default=10**6)
                empty_slots = [(c, r) for r in range(nr) for c in range(nc) if (c, r) not in occ_now]
                if empty_slots:
                    for u in a_ids:
                        pu = sm[u]
                        u_dna = u in dna_s
                        best_slot = None
                        for sl in empty_slots:
                            if sl[1] != pu[1] and row_counts.get(pu[1], 0) <= 1:
                                continue
                            if u_dna and sl[1] <= max_nd_r:
                                continue
                            if (not u_dna) and sl[1] >= min_dna_r:
                                continue
                            sm[u] = sl
                            ne = _global_energy()
                            if ne < cur_e - 1e-6:
                                cur_e = ne
                                best_slot = sl
                                improved = True
                        if best_slot is not None:
                            sm[u] = best_slot
                            occ_now.remove(pu)
                            occ_now.add(best_slot)
                            row_counts[pu[1]] = row_counts.get(pu[1], 1) - 1
                            row_counts[best_slot[1]] = row_counts.get(best_slot[1], 0) + 1
                            empty_slots = [(c, r) for r in range(nr) for c in range(nc) if (c, r) not in occ_now]
                        else:
                            sm[u] = pu
            if not improved:
                break

        _order_organelles(_compute_vpos())

        # Commit optimized (col, row) ONLY onto auto-placed working item copies
        for cid, a_ids in cont_auto.items():
            if not a_ids:
                continue
            sm = cont_slots[cid]
            a_set = set(a_ids)
            for it in by_container.get(cid, []):
                if it["id"] in a_set and it["id"] in sm:
                    it["col"], it["row"] = sm[it["id"]]

    def build_canvas(self) -> Canvas:
        # Pillar 0: Auto-promote / remap any node accidentally placed in_ == <membrane_id> (zero silent drops!)
        work_receptors: List[Dict[str, Any]] = [dict(r) for r in self._receptors]
        mem_ids = {m["id"]: m for m in self._membranes}
        band_ids = [b["id"] for b in self._bands]
        first_cyto = next((b["id"] for b in self._bands if b.get("kind") == "cytosol"), band_ids[0] if band_ids else "main")
        below_band: Dict[str, str] = {}
        for m in self._membranes:
            ab = m.get("after_band")
            if ab in band_ids and band_ids.index(ab) + 1 < len(band_ids):
                below_band[m["id"]] = band_ids[band_ids.index(ab) + 1]
            else:
                below_band[m["id"]] = first_cyto
        _mem_promote_kinds = frozenset(("protein", "receptor", "kinase", "rtk", "gpcr", "channel", "enzyme", "complex", "peripheral", "inner_leaflet"))
        kept_nodes: List[Dict[str, Any]] = []
        for n_raw in self._nodes:
            n = dict(n_raw)
            if n.get("in_") in mem_ids:
                mid = n["in_"]
                nk = str(n.get("kind") or "protein").lower()
                if nk in _mem_promote_kinds:
                    is_il = Canvas._is_inner_leaflet(nk, n.get("label", ""), n.get("sublabel"))
                    rk = "peripheral" if is_il else (nk if nk in ("rtk", "gpcr", "channel", "tcr_mhc") else "rtk")
                    rec_p: Dict[str, Any] = {
                        "id": n["id"], "label": n["label"], "on": mid, "kind": rk,
                        "col": n.get("col"), "log2fc": n.get("log2fc"), "is_na": n.get("is_na", False),
                        "sublabel": n.get("sublabel"), "lof": n.get("lof", False),
                        "aliases": n.get("aliases"), "source_ref": n.get("source_ref", ""),
                    }
                    if n.get("fill") is not None:
                        rec_p["fill"] = n["fill"]
                    if n.get("stroke") is not None:
                        rec_p["stroke"] = n["stroke"]
                    work_receptors.append(rec_p)
                else:
                    n["in_"] = below_band[mid]
                    kept_nodes.append(n)
            else:
                kept_nodes.append(n)

        has_log2fc = any(
            it.get("log2fc") is not None
            for it in (kept_nodes + work_receptors + self._synapse_receptors + self._dna_loci)
        )
        self._neutral_unmapped = has_log2fc
        all_items = kept_nodes + [dict(d, _is_dna=True) for d in self._dna_loci]
        cell_pos_by_id = {c["id"]: i for i, c in enumerate(self._cells)}
        by_container: Dict[str, List[Dict[str, Any]]] = {}
        for it in all_items:
            cname = it["in_"]
            btw = it.get("between")
            if self.layout == "multi_cell" and isinstance(btw, (tuple, list)) and len(btw) == 2:
                ia, ib = cell_pos_by_id.get(btw[0]), cell_pos_by_id.get(btw[1])
                if ia is not None and ib is not None and abs(ia - ib) == 1:
                    cname = f"cleft_{min(ia, ib)}"
            by_container.setdefault(cname, []).append(it)

        margin = 44.0 if self.layout == "multi_cell" else 36.0
        right_specs: List[Tuple[str, Dict[str, Any]]] = list(self._right_panels)
        if not right_specs:
            right_specs = [("barh", bp) for bp in self._right_barh_panels]
            if self._right_panel:
                right_specs.append(("mpl", self._right_panel))
        has_right_panel = bool(right_specs)
        right_panel_w = max((float(spec["width_px"]) for _, spec in right_specs), default=0.0)
        right_w = (right_panel_w + 22.0) if has_right_panel else 0.0

        def _px_est(pt: float, w_est: float) -> float:
            return math.ceil(max(pt * 2.15, pt * w_est / 510.24) * 10.0) / 10.0

        band_heights, band_org_widths, band_left_widths = {}, {}, {}
        arch_edge_row: Dict[int, int] = {}
        row_arch_corridor_h: List[float] = [0.0]
        row_arch_step: List[float] = [16.0]
        row_gap = 40.0
        syn_top_off, syn_stride = 82.0, 92.0
        pl_cell, pr_cell = {}, {}
        cell_rows: List[List[int]] = []
        row_clefts: List[List[int]] = []
        cleft_items_map: Dict[int, List[Dict[str, Any]]] = {}
        cleft_widths: Dict[int, float] = {}
        cleft_tops_rel: Dict[int, float] = {}
        row_body_h: List[float] = []
        cell_nuc_hs: List[float] = []
        row_gap_mc = 44.0
        row_gap_v = 48.0
        mc_max_box_w = 230.0
        mc_rec_max_w = 205.0
        canvas_w = 0.0
        if self.layout == "multi_cell" and self._cells:
            n_cells = len(self._cells)
            if n_cells >= 5:
                half = (n_cells // 2) if (n_cells % 2 == 0) else ((n_cells + 1) // 2)
                r_bnd = {sr["id"] for sr in self._synapse_receptors if sr["cell_id"] == self._cells[half - 1]["id"] and sr["side"] == "right"}
                l_bnd = {sr["id"] for sr in self._synapse_receptors if sr["cell_id"] == self._cells[half]["id"] and sr["side"] == "left"}
                has_bnd_link = bool(by_container.get(f"cleft_{half - 1}")) or any(
                    (ed["src"] in r_bnd and ed["dst"] in l_bnd) or (ed["dst"] in r_bnd and ed["src"] in l_bnd)
                    for ed in self._edges
                )
                cell_rows = [list(range(n_cells))] if has_bnd_link else [list(range(0, half)), list(range(half, n_cells))]
            else:
                cell_rows = [list(range(n_cells))]
            row_clefts = [[rc[j] for j in range(len(rc) - 1)] for rc in cell_rows]

            cell_row_map: Dict[str, int] = {}
            cell_col_map: Dict[str, float] = {}
            intracell_pos: Dict[str, Tuple[int, int]] = {}
            for r_i, rc in enumerate(cell_rows):
                for loc_j, idx in enumerate(rc):
                    cid = self._cells[idx]["id"]
                    for it in by_container.get(cid, []) + by_container.get(f"{cid}_nucleus", []):
                        cell_row_map[it["id"]], cell_col_map[it["id"]] = r_i, float(loc_j)
                        intracell_pos[it["id"]] = (r_i, loc_j)
                    for sr in self._synapse_receptors:
                        if sr["cell_id"] == cid:
                            cell_row_map[sr["id"]] = r_i
                            cell_col_map[sr["id"]] = (loc_j - 0.35) if sr["side"] == "left" else (loc_j + 0.35)
                for loc_j, c_idx in enumerate(row_clefts[r_i]):
                    extra_cl = (list(by_container.get("extracellular", [])) + list(by_container.get("synapse", []))) if c_idx == 0 else []
                    ci = [dict(it) for it in list(by_container.get(f"cleft_{c_idx}", [])) + extra_cl]
                    self._order_cleft_items(ci)
                    cleft_items_map[c_idx] = ci
                    for it in ci:
                        cell_row_map[it["id"]], cell_col_map[it["id"]] = r_i, loc_j + 0.5

            arch_edge_row = {}
            for i, ed in enumerate(self._edges):
                s_id, d_id = ed["src"], ed["dst"]
                if s_id in cell_row_map and d_id in cell_row_map and cell_row_map[s_id] == cell_row_map[d_id]:
                    r_e = cell_row_map[s_id]
                    c_s, c_d = cell_col_map[s_id], cell_col_map[d_id]
                    lo_c, hi_c = min(c_s, c_d), max(c_s, c_d)
                    spans_intervening = any(
                        lo_c < float(k) < hi_c
                        and intracell_pos.get(s_id) != (r_e, k)
                        and intracell_pos.get(d_id) != (r_e, k)
                        for k in range(len(cell_rows[r_e]))
                    )
                    if abs(c_s - c_d) >= 1.35 or spans_intervening:
                        arch_edge_row[i] = r_e

            syn_by_id = {sr["id"]: sr for sr in self._synapse_receptors}
            used_side_rows: Dict[Tuple[str, str], set[int]] = {}
            for sr in self._synapse_receptors:
                if sr.get("row") is not None:
                    used_side_rows.setdefault((sr["cell_id"], sr["side"]), set()).add(int(sr["row"]))
            for sr in self._synapse_receptors:
                if sr.get("row") is not None:
                    continue
                taken, paired_r = used_side_rows.setdefault((sr["cell_id"], sr["side"]), set()), None
                for ed in self._edges:
                    other = ed["dst"] if ed["src"] == sr["id"] else (ed["src"] if ed["dst"] == sr["id"] else None)
                    if other in syn_by_id and syn_by_id[other].get("row") is not None and int(syn_by_id[other]["row"]) not in taken:
                        paired_r = int(syn_by_id[other]["row"])
                        break
                if paired_r is None:
                    paired_r = 0
                    while paired_r in taken:
                        paired_r += 1
                sr["row"] = paired_r
                taken.add(paired_r)

            self._optimize_vertical_layout(by_container, work_receptors, {}, cell_rows=cell_rows, cleft_items_map=cleft_items_map)

            active_cleft_idxs = [c_idx for rcs in row_clefts for c_idx in rcs]
            cleft_srs_map = {
                c_idx: [
                    sr for sr in self._synapse_receptors
                    if (sr["cell_id"] == self._cells[c_idx]["id"] and sr["side"] == "right")
                    or (sr["cell_id"] == self._cells[c_idx + 1]["id"] and sr["side"] == "left")
                ]
                for c_idx in active_cleft_idxs
            }
            max_row_cells = max(len(rc) for rc in cell_rows)
            total_w = max(1360.0, 2 * margin + max_row_cells * 420.0 + max(0, max_row_cells - 1) * 230.0 + right_w)
            canvas_w = total_w
            cell_widths: List[float] = []
            main_w = 1200.0
            for _pass in range(24):
                n_fs = _px_est(6.2, total_w)
                sub_fs = _px_est(6.0, total_w)
                r_fs, r_sub_fs, c_fs = _px_est(6.2, total_w), _px_est(6.0, total_w), _px_est(6.4, total_w)
                mc_max_box_w = min(230.0, max(145.0, round(n_fs * 9.5, 1)))
                mc_rec_max_w = min(205.0, max(130.0, round(r_fs * 8.5, 1)))
                row_gap_mc = max(44.0, round(n_fs * 2.35, 1))
                rec_dims = {sr["id"]: self._measure_synapse_receptor(sr, r_fs, r_sub_fs, max_w=mc_rec_max_w) for sr in self._synapse_receptors}
                max_rec_h = max((d[1] for d in rec_dims.values()), default=42.0)
                syn_top_off = round(max(82.0, _px_est(6.2, total_w) + 18.0 + max_rec_h * 0.5 + 16.0), 1)
                syn_stride = round(max(92.0, max_rec_h + 26.0), 1)

                cell_widths, pl_cell, pr_cell = [], {}, {}
                cell_cyto_hs, cell_nuc_hs, cell_syn_hs = [], [], []
                for cell in self._cells:
                    cid = cell["id"]
                    lsrs = [sr for sr in self._synapse_receptors if sr["cell_id"] == cid and sr["side"] == "left"]
                    rsrs = [sr for sr in self._synapse_receptors if sr["cell_id"] == cid and sr["side"] == "right"]
                    pl = round(max(72.0, max(rec_dims[sr["id"]][0] * 0.5 for sr in lsrs) + 14.0), 1) if lsrs else 26.0
                    pr = round(max(72.0, max(rec_dims[sr["id"]][0] * 0.5 for sr in rsrs) + 14.0), 1) if rsrs else 26.0
                    pl_cell[cid], pr_cell[cid] = pl, pr
                    c_items = by_container.get(cid, [])
                    _, _, c_smap, cws, rhs = self._measure_container_grid(c_items, 2, n_fs, sub_fs, mc_max_box_w, row_gap=row_gap_mc)
                    c_lofs = self._col_lof_margins(c_items, c_smap, len(cws))
                    cw_need = max(320.0, self._grid_w(cws, c_lofs, 32.0) + pl + pr + 36.0, _estimate_text_px(cell["label"], c_fs) * 1.10 + 56.0)
                    cyto_h_need = 46.0 + sum(rhs) + len(rhs) * row_gap_mc + 24.0
                    nuc_h_need = 0.0
                    if cell["has_nucleus"]:
                        n_items = by_container.get(f"{cid}_nucleus", [])
                        if n_items:
                            _, _, n_smap, ncws, nrhs = self._measure_container_grid(n_items, 2, n_fs, sub_fs, mc_max_box_w, row_gap=row_gap_mc)
                            n_lofs = self._col_lof_margins(n_items, n_smap, len(ncws))
                            cw_need = max(cw_need, self._grid_w(ncws, n_lofs, 32.0) + 104.0)
                            nuc_h_need = max(150.0, (_px_est(6.0, total_w) + 56.0) + sum(nrhs) + max(1, len(nrhs)) * max(32.0, round(n_fs * 1.6, 1)) + 20.0)
                        else:
                            nuc_h_need = round(max(92.0, _px_est(6.0, total_w) + 56.0), 1)
                        if lsrs or rsrs:
                            sr_bot = max(syn_top_off + int(sr["row"]) * syn_stride + rec_dims[sr["id"]][1] * 0.5 for sr in lsrs + rsrs)
                            cyto_h_need = max(cyto_h_need, sr_bot + 16.0)
                    s_rows_c = max((int(sr["row"]) + 1 for sr in lsrs + rsrs), default=1)
                    cell_widths.append(round(cw_need, 1))
                    cell_cyto_hs.append(cyto_h_need)
                    cell_nuc_hs.append(nuc_h_need)
                    cell_syn_hs.append(syn_top_off + max(0, s_rows_c - 1) * syn_stride + max_rec_h * 0.5 + 32.0)

                cleft_widths, cleft_tops_rel = {}, {}
                cleft_hs: Dict[int, float] = {}
                for c_idx in active_cleft_idxs:
                    c_srs, c_its = cleft_srs_map[c_idx], cleft_items_map[c_idx]
                    l_hw = max((rec_dims[sr["id"]][0] * 0.5 for sr in c_srs if sr["side"] == "right"), default=0.0)
                    r_hw = max((rec_dims[sr["id"]][0] * 0.5 for sr in c_srs if sr["side"] == "left"), default=0.0)
                    rec_cl = (max(0.0, l_hw - 6.0) + max(0.0, r_hw - 6.0) + 52.0) if (l_hw > 0 or r_hw > 0) else 0.0
                    if c_its:
                        _, _, cl_sm, cl_cws, cl_rhs = self._measure_container_grid(c_its, 1, n_fs, sub_fs, mc_max_box_w, row_gap=row_gap_mc)
                        cl_lofs = self._col_lof_margins(c_its, cl_sm, len(cl_cws))
                        it_cl = max(cl_cws) + max(cl_lofs) + 48.0
                    else:
                        cl_rhs, it_cl = [], 0.0
                    base_cl = 220.0 if (c_its or c_srs) else 140.0
                    cleft_widths[c_idx] = round(max(base_cl, rec_cl, it_cl), 1)
                    if c_srs:
                        max_sr_bot = max(syn_top_off + int(sr["row"]) * syn_stride + rec_dims[sr["id"]][1] * 0.5 for sr in c_srs)
                        cl_top = round(max_sr_bot + 38.0, 1)
                    else:
                        cl_top = 24.0
                    cleft_tops_rel[c_idx] = cl_top
                    cl_rg = max(36.0, round(n_fs * 2.0, 1))
                    cleft_hs[c_idx] = (cl_top + 14.0 + sum(cl_rhs) + max(0, len(cl_rhs) - 1) * cl_rg + 30.0) if c_its else 0.0

                if len(cell_rows) == 2 and len(cell_rows[0]) == len(cell_rows[1]):
                    for j in range(len(cell_rows[0])):
                        mcw = max(cell_widths[cell_rows[0][j]], cell_widths[cell_rows[1][j]])
                        cell_widths[cell_rows[0][j]] = cell_widths[cell_rows[1][j]] = mcw
                    for j in range(len(row_clefts[0])):
                        mcl = max(cleft_widths[row_clefts[0][j]], cleft_widths[row_clefts[1][j]])
                        cleft_widths[row_clefts[0][j]] = cleft_widths[row_clefts[1][j]] = mcl

                row_body_h, row_ws = [], []
                for r_i, rc in enumerate(cell_rows):
                    r_syn = max([0.0] + [cell_syn_hs[i] for i in rc])
                    r_clh = max([0.0] + [cleft_hs[c_idx] for c_idx in row_clefts[r_i]])
                    r_each = [cell_cyto_hs[i] + (cell_nuc_hs[i] + 18.0 if cell_nuc_hs[i] > 0 else 28.0) for i in rc]
                    row_body_h.append(round(max([460.0, r_syn, r_clh] + r_each), 1))
                    row_ws.append(sum(cell_widths[i] for i in rc) + sum(cleft_widths[c_idx] for c_idx in row_clefts[r_i]))
                main_w = round(max(row_ws), 1)
                if right_specs:
                    cur_tw = max(1240.0, 2 * margin + main_w + right_w)
                    for rkind, spec in right_specs:
                        if rkind == "barh":
                            right_panel_w = max(right_panel_w, self._estimate_barh_min_w(spec, cur_tw))
                    right_w = right_panel_w + 22.0
                new_w = max(1240.0, round(2 * margin + main_w + right_w, 1))
                if abs(new_w - total_w) < 1.5:
                    total_w = new_w
                    canvas_w = new_w
                    break
                if new_w >= 5200.0:
                    canvas_w = new_w
                    break
                total_w = new_w
                canvas_w = new_w

            row_arch_corridor_h, row_arch_step = [], []
            arch_badge_h = round(_px_est(6.1, total_w) * 1.62, 1)
            for r_i in range(len(cell_rows)):
                n_ra = sum(1 for rv in arch_edge_row.values() if rv == r_i)
                a_step = 16.0 if n_ra <= 2 else 22.0
                row_arch_step.append(a_step)
                row_arch_corridor_h.append(round(max(64.0, 24.0 + a_step * (n_ra - 1) + arch_badge_h + 24.0), 1) if n_ra else 0.0)
        else:
            if not self._bands:
                self.band("main", "Pathway", kind="cytosol")
            orgs_by_band: Dict[str, List[Dict[str, Any]]] = {}
            for org in self._organelles:
                orgs_by_band.setdefault(org["in_band"], []).append(org)

            self._optimize_vertical_layout(by_container, work_receptors, orgs_by_band)

            mem_map_v = {m["after_band"]: m for m in self._membranes}
            inner_mems = {
                r["on"] for r in work_receptors
                if Canvas._is_inner_leaflet(r.get("kind", ""), r.get("label", ""), r.get("sublabel"))
            }
            inner_below_bands: set[str] = set()
            for bi, b_obj in enumerate(self._bands):
                prev_m = mem_map_v.get(self._bands[bi - 1]["id"] if bi > 0 else None)
                if prev_m and prev_m["id"] in inner_mems:
                    inner_below_bands.add(b_obj["id"])

            # 3-pass exact width & band-height convergence using real wrapped box sizes + LOF badge margins!
            est_cols = 3
            has_4col_org = False
            for b in self._bands:
                b_orgs_e = orgs_by_band.get(b["id"], [])
                b_its_e = by_container.get(b["id"], [])
                mc_e = 4 if (not b_orgs_e or len(b_its_e) >= 11) else 3
                if b_orgs_e and len(b_its_e) >= 11:
                    has_4col_org = True
                nc, _, _ = self._assign_grid_items(b_its_e, max_cols=mc_e)
                est_cols = max(est_cols, nc + (1 if b_orgs_e else 0))
            est_main_w = max(860.0 if has_right_panel else 1160.0, min(1240.0 if has_right_panel else 1420.0, est_cols * 255.0))
            main_w = est_main_w
            total_w = 2 * margin + main_w + right_w
            col_gap_v = 40.0
            v_max_box_w = 260.0
            for _pass in range(6):
                n_fs = _px_est(7.15, total_w)
                sub_fs = max(_px_est(6.1, total_w), round(n_fs * 0.86, 1))
                v_max_box_w = min(304.0, max(224.0, round(n_fs * 12.2, 1)))
                row_gap_v = max(48.0, round(n_fs * 2.55, 1))
                col_gap_v = max(40.0, round(n_fs * 2.1, 1))
                o_fs = _px_est(6.0, total_w)
                needed_main_w = est_main_w
                band_heights, band_org_widths, band_left_widths = {}, {}, {}
                for b in self._bands:
                    bid = b["id"]
                    band_orgs = orgs_by_band.get(bid, [])
                    b_items = by_container.get(bid, [])
                    mc_b = 4 if (not band_orgs or len(b_items) >= 11) else 3
                    _, _, b_smap, cws, rhs = self._measure_container_grid(b_items, mc_b, n_fs, sub_fs, v_max_box_w, row_gap=row_gap_v)
                    b_lofs = self._col_lof_margins(b_items, b_smap, len(cws))
                    left_w_need = self._grid_w(cws, b_lofs, col_gap_v) + 68.0
                    org_w_need, org_h_total = 0.0, 0.0
                    for org in band_orgs:
                        o_items = by_container.get(org["id"], [])
                        _, _, o_smap, ocws, orhs = self._measure_container_grid(o_items, 2, n_fs, sub_fs, v_max_box_w, row_gap=row_gap_v)
                        o_lofs = self._col_lof_margins(o_items, o_smap, len(ocws))
                        ow_i = max(265.0, self._grid_w(ocws, o_lofs, 34.0) + 56.0, _estimate_text_px(org["label"], o_fs) * 1.08 + 38.0)
                        org_w_need = max(org_w_need, ow_i)
                        org_h_total += max(116.0, (o_fs + 26.0) + sum(orhs) + len(orhs) * max(40.0, round(n_fs * 2.1, 1)) + 18.0)
                    inner_extra = 44.0 if bid in inner_below_bands else 0.0
                    if band_orgs:
                        band_org_widths[bid] = org_w_need
                        band_left_widths[bid] = self._grid_w(cws, b_lofs, 32.0) + 56.0
                        org_h_total += 10.0 * (len(band_orgs) - 1) + 46.0 + inner_extra
                        needed_main_w = max(needed_main_w, left_w_need + org_w_need + 26.0)
                    else:
                        needed_main_w = max(needed_main_w, left_w_need)
                    hdr_pad = ((o_fs + 56.0) if b["kind"] == "nucleus" else (_px_est(6.2, total_w) + 38.0)) + inner_extra
                    band_heights[bid] = max(116.0 + inner_extra, hdr_pad + sum(rhs) + len(rhs) * row_gap_v + 20.0, org_h_total)
                cap_main_w = (1440.0 if has_4col_org else 1320.0) if has_right_panel else (1600.0 if has_4col_org else 1520.0)
                main_w = max(920.0 if has_right_panel else 1160.0, min(cap_main_w, needed_main_w + (16.0 if has_right_panel else 0.0)))
                if right_specs:
                    cur_tw = 2 * margin + main_w + right_w
                    for rkind, spec in right_specs:
                        if rkind == "barh":
                            right_panel_w = max(right_panel_w, self._estimate_barh_min_w(spec, cur_tw))
                    right_w = right_panel_w + 22.0
                new_tw = 2 * margin + main_w + right_w
                if abs(new_tw - total_w) < 1.5 and _pass >= 1:
                    total_w = new_tw
                    break
                total_w = new_tw

        # Exact pre-measured header_h, right-panel minimum height, state_h, and generous legend_h
        probe_canvas = Canvas(width=total_w, height=800.0, title=self.title, subtitle=self.subtitle, case_id=self.case_id)
        header_h = probe_canvas.header_bottom_y

        min_right_h = 0.0
        if right_specs:
            min_hs_r = [
                (self._estimate_barh_min_h(spec, right_panel_w, total_w) if rkind == "barh" else 360.0)
                for rkind, spec in right_specs
            ]
            min_right_h = sum(min_hs_r) + 14.0 * max(0, len(min_hs_r) - 1)

        state_h = 0.0
        sc_gap = 22.0
        sc_wrapped: List[Tuple[Dict[str, Any], List[str]]] = []
        if self._state_cards:
            n_sc = len(self._state_cards)
            sc_w = (total_w - 2 * margin - 18.0 * (n_sc - 1)) / n_sc
            sc_t_fs = probe_canvas._px(6.5)
            sc_b_fs = probe_canvas._px(6.1)
            sc_gap = max(22.0, round(sc_t_fs * 0.52, 1))
            max_lines = 1
            for sc in self._state_cards:
                lines_all: List[str] = []
                for bul in sc["bullets"][:4]:
                    wls = _wrap_plain_lines(f"• {bul}", sc_b_fs, max(80.0, (sc_w - 40.0) / 1.06))
                    lines_all.extend(wls)
                max_lines = max(max_lines, len(lines_all))
                sc_wrapped.append((sc, lines_all))
            state_h = round(sc_t_fs + 12.0 + sc_gap + max_lines * (sc_b_fs * 1.45) + 14.0, 1)

        leg_row_h = max(28.0, round(probe_canvas._px(6.1) * 1.95, 1))
        legend_reserve_h = round(28.0 + 2.0 * leg_row_h, 1)

        if self.layout == "multi_cell" and self._cells:
            rows_total_h = sum(row_arch_corridor_h[r_i] + row_body_h[r_i] for r_i in range(len(cell_rows))) + row_gap * max(0, len(cell_rows) - 1)
            main_body_h = max(rows_total_h, min_right_h)
            total_h = header_h + main_body_h + (state_h + 20.0 if state_h else 0.0) + legend_reserve_h + 36.0
        else:
            canvas_w = total_w
            mem_map = {m["after_band"]: m for m in self._membranes}
            has_tall_rec = any(r.get("sublabel") or r.get("log2fc") is not None or r.get("is_na") for r in work_receptors)
            mem_gap = max(46.0 if has_tall_rec else 36.0, probe_canvas._px(5.6) + (32.0 if has_tall_rec else 24.0))
            panel_a_hdr_h = round(max(26.0, probe_canvas._px(6.5) + 22.0), 1) if has_right_panel else 0.0
            total_bands_h = panel_a_hdr_h + sum(band_heights.values()) + len(self._membranes) * mem_gap + max(0, len(self._bands) - 1) * 16.0 + (12.0 if has_right_panel else 0.0)
            total_h = header_h + max(total_bands_h, min_right_h) + (state_h + 20.0 if state_h else 0.0) + legend_reserve_h + 36.0

        canvas = Canvas(width=total_w, height=total_h, title=self.title, subtitle=self.subtitle, case_id=self.case_id, source_refs=self.source_refs, quant_vlim=self.quant_vlim)
        canvas._has_log2fc_context = has_log2fc
        if self.layout == "multi_cell":
            canvas._is_multi_cell = True
        if has_right_panel:
            setattr(canvas, "_panel_a_right", round(margin + main_w, 1))
        header_h = canvas.header_bottom_y
        top_hdr_comp = canvas._px(6.2) + 18.0
        panel_a_bottom_y = header_h + 360.0
        row_cells_top_y: List[float] = []

        if self.layout == "multi_cell" and self._cells:
            cell_rects: Dict[str, Tuple[float, float, float, float]] = {}
            cur_row_y = header_h
            for r_i, rc in enumerate(cell_rows):
                if r_i > 0:
                    div_y = cur_row_y + row_gap * 0.5
                    canvas.raw(
                        "layer-compartments",
                        f'<line id="multi-cell-row-divider-{r_i}" x1="{margin:.1f}" y1="{div_y:.1f}" x2="{margin + main_w:.1f}" y2="{div_y:.1f}" stroke="#CBD5E1" stroke-width="1.8" stroke-dasharray="10,6"/>',
                    )
                    cur_row_y += row_gap
                r_top = cur_row_y + row_arch_corridor_h[r_i]
                row_cells_top_y.append(r_top)
                r_bh = row_body_h[r_i]
                cur_x = margin
                for loc_j, idx in enumerate(rc):
                    cell = self._cells[idx]
                    cid = cell["id"]
                    cw = cell_widths[idx]
                    outer_x = cur_x
                    inner = canvas.add_cell(cid, cell["label"], outer_x, r_top, cw, r_bh, kind=cell["kind"])
                    cell_rects[cid] = (outer_x, r_top, cw, r_bh)
                    pl, pr = pl_cell[cid], pr_cell[cid]
                    if cell["has_nucleus"]:
                        nuc_h = cell_nuc_hs[idx] if idx < len(cell_nuc_hs) and cell_nuc_hs[idx] > 0 else 92.0
                        cyto_zone = (inner[0], inner[1], inner[2], inner[3] - nuc_h - 14.0)
                        nuc_id = f"{cid}_nucleus"
                        nuc_zone = canvas.add_organelle(nuc_id, cell["nucleus_label"], inner[0] + 8, inner[1] + inner[3] - nuc_h, inner[2] - 16, nuc_h - 4, kind="nucleus")
                        self._place_container_items(canvas, cyto_zone, by_container.get(cid, []), max_cols=2, pad_left=pl, pad_right=pr, top_hdr=top_hdr_comp, row_gap=row_gap_mc, node_pt=6.2, max_box_w=mc_max_box_w)
                        self._place_container_items(canvas, nuc_zone, by_container.get(nuc_id, []), max_cols=2, pad_left=20.0, pad_right=20.0, top_hdr=12.0, row_gap=row_gap_mc, node_pt=6.2, max_box_w=mc_max_box_w)
                    else:
                        self._place_container_items(canvas, inner, by_container.get(cid, []), max_cols=2, pad_left=pl, pad_right=pr, top_hdr=top_hdr_comp, row_gap=row_gap_mc, node_pt=6.2, max_box_w=mc_max_box_w)
                    if loc_j < len(rc) - 1:
                        c_idx = row_clefts[r_i][loc_j]
                        cl_w = cleft_widths[c_idx]
                        cl_top = cleft_tops_rel[c_idx]
                        cleft_zone = (outer_x + cw + 4.0, r_top + cl_top, cl_w - 8.0, max(64.0, r_bh - cl_top - 12.0))
                        self._place_container_items(canvas, cleft_zone, cleft_items_map[c_idx], max_cols=1, pad_left=8.0, pad_right=8.0, top_hdr=14.0, row_gap=row_gap_mc, node_pt=6.2, max_box_w=mc_max_box_w)
                        cur_x += cw + cl_w
                    else:
                        cur_x += cw
                cur_row_y = r_top + r_bh

            # Place vertical-membrane straddling synapse receptors!
            for sr in self._synapse_receptors:
                cr = cell_rects.get(sr["cell_id"])
                if not cr:
                    continue
                ox, oy, ow, oh = cr
                rx = (ox + ow - 6.0) if sr["side"] == "right" else (ox + 6.0)
                ry = oy + syn_top_off + int(sr["row"]) * syn_stride
                srf, srs = None, None
                if has_log2fc and sr.get("log2fc") is None and not sr.get("is_na") and not sr.get("fill") and sr.get("kind") in _NEUTRAL_KINDS:
                    srf, srs = "#F1F5F9", "#64748B"
                    canvas._used_unmeasured = True
                canvas.add_receptor(
                    sr["id"], sr["label"], rx, ry, kind=sr["kind"], orientation="horizontal", w=96.0, h=42.0,
                    fill=srf, stroke=srs, log2fc=sr.get("log2fc"), is_na=sr.get("is_na", False), sublabel=sr.get("sublabel"),
                    lof=sr.get("lof", False), aliases=sr.get("aliases"), source_ref=sr["source_ref"], max_w=mc_rec_max_w,
                )

            panel_a_bottom_y = cur_row_y
            cur_y = cur_row_y + 18.0
            if canvas_w > canvas.width + 0.5:
                canvas.width = round(canvas_w, 1)
                canvas._layers["layer-bg"][0] = f'<rect id="bg-canvas" x="0" y="0" width="{canvas.width:.1f}" height="{canvas.height:.1f}" fill="#FFFFFF"/>'
        else:
            cur_y = header_h
            band_x = (margin + 8.0) if has_right_panel else margin
            band_w = (main_w - 16.0) if has_right_panel else main_w
            if has_right_panel:
                pa_fs = canvas._px(6.5)
                pa_title = "Panel A: 机制通路" if _is_zh_figure(canvas) else "Panel A: Pathway Mechanism"
                canvas.raw(
                    "layer-panels",
                    f'<text id="lbl-panel-a" x="{margin + 14.0:.1f}" y="{header_h + pa_fs + 9.0:.1f}" font-size="{pa_fs:.1f}" font-weight="700" fill="#0F172A">{_format_bio_svg_text(pa_title, pa_fs)}</text>',
                )
                canvas._placed_badges.append((margin + 10.0, header_h + 5.0, _estimate_text_px(pa_title, pa_fs) * 1.12 + 12.0, pa_fs * 1.45))
                cur_y = header_h + round(max(26.0, pa_fs + 22.0), 1)
            mem_y_map: Dict[str, Tuple[float, float, float, str]] = {}
            has_tall_rec_r = any(r.get("sublabel") or r.get("log2fc") is not None or r.get("is_na") for r in work_receptors)
            mem_gap = max(46.0 if has_tall_rec_r else 36.0, canvas._px(5.6) + (32.0 if has_tall_rec_r else 24.0))

            o_fs_v = canvas._px(6.0)
            top_pad_n = o_fs_v + 16.0
            for b in self._bands:
                bid = b["id"]
                bh = band_heights[bid]
                inner_extra = 44.0 if bid in inner_below_bands else 0.0
                if b["kind"] == "nucleus":
                    th_in, z_eff = 12.0 + inner_extra, (band_x + 10.0, cur_y + top_pad_n, max(20.0, band_w - 20.0), max(20.0, bh - top_pad_n - 8.0))
                else:
                    th_in, z_eff = top_hdr_comp + inner_extra, (band_x, cur_y, band_w, bh)

                band_orgs = orgs_by_band.get(bid, [])
                b_items = by_container.get(bid, [])
                mc_b = 4 if (not band_orgs or len(b_items) >= 11) else 3
                if band_orgs:
                    org_w_need = max(265.0, band_org_widths.get(bid, 265.0))
                    left_min_w = band_left_widths.get(bid, 180.0)
                    org_w = min(max(org_w_need, band_w - left_min_w - 20.0), max(org_w_need, band_w * 0.31), max(265.0, band_w - 180.0))
                    left_zone = (z_eff[0], z_eff[1], z_eff[2] - org_w - 18.0, z_eff[3])
                    band_eids = self._place_container_items(canvas, left_zone, b_items, max_cols=mc_b, top_hdr=th_in, row_gap=row_gap_v, min_col_gap=max(32.0, round(col_gap_v * 0.85, 1)), node_pt=7.15, max_box_w=v_max_box_w)
                    ox = band_x + band_w - org_w - 10.0
                    oh_each = (bh - (top_hdr_comp + inner_extra) - 14.0 - 10.0 * (len(band_orgs) - 1)) / len(band_orgs)
                    oy = cur_y + top_hdr_comp + inner_extra + 4.0
                    for org in band_orgs:
                        oh_i = max(104.0, oh_each)
                        oz = (ox + 10.0, oy + top_pad_n, max(20.0, org_w - 20.0), max(20.0, oh_i - top_pad_n - 8.0))
                        oeids = self._place_container_items(canvas, oz, by_container.get(org["id"], []), max_cols=2, pad_left=16.0, pad_right=16.0, top_hdr=10.0, row_gap=row_gap_v, min_col_gap=34.0, node_pt=7.15, max_box_w=v_max_box_w)
                        max_ob = max((canvas.entities[e]["bbox"][1] + canvas.entities[e]["bbox"][3] for e in oeids if e in canvas.entities), default=0.0)
                        if max_ob > oy + oh_i - 16.0:
                            oh_i = round(max_ob - oy + 16.0, 1)
                        canvas.add_organelle(org["id"], org["label"], ox, oy, org_w, oh_i, kind=org["kind"])
                        band_eids.extend(oeids)
                        oy += oh_i + 10.0
                    bh = max(bh, round((oy - 10.0) - cur_y + 14.0, 1))
                else:
                    band_eids = self._place_container_items(canvas, z_eff, b_items, max_cols=mc_b, top_hdr=th_in, row_gap=row_gap_v, min_col_gap=max(32.0, round(col_gap_v * 0.85, 1)), node_pt=7.15, max_box_w=v_max_box_w)

                max_eb = max((canvas.entities[e]["bbox"][1] + canvas.entities[e]["bbox"][3] for e in band_eids if e in canvas.entities), default=0.0)
                if max_eb > cur_y + bh - 20.0:
                    bh = round(max_eb - cur_y + 20.0, 1)
                if b["kind"] == "nucleus":
                    canvas.add_organelle(bid, b["label"], band_x, cur_y, band_w, bh, kind="nucleus")
                else:
                    canvas.add_compartment(bid, b["label"], band_x, cur_y, band_w, bh, kind=b["kind"], dashed=b["dashed"])

                panel_a_bottom_y = cur_y + bh
                cur_y += bh + 8.0
                if bid in mem_map:
                    mm = mem_map[bid]
                    my = cur_y + mem_gap * 0.45
                    canvas.add_membrane(mm["id"], band_x, my, band_x + band_w, my, thickness=20.0, label=None)
                    mem_y_map[mm["id"]] = (band_x, band_w, my, mm["label"])
                    cur_y += mem_gap
                else:
                    cur_y += 8.0

            if has_right_panel:
                pa_h = round(max(min_right_h, (panel_a_bottom_y - header_h) + 10.0), 1)
                canvas.raw(
                    "layer-bg",
                    f'<g id="panel-frame-a"><rect id="rect-panel-a" x="{margin:.1f}" y="{header_h:.1f}" width="{main_w:.1f}" height="{pa_h:.1f}" rx="10" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.4"/></g>',
                )
                panel_a_bottom_y = header_h + pa_h
                cur_y = max(cur_y, panel_a_bottom_y + 12.0)

            by_mem: Dict[str, List[Dict[str, Any]]] = {}
            for r in work_receptors:
                by_mem.setdefault(r["on"], []).append(r)
            for mid, (mx, mw, my, mlabel) in mem_y_map.items():
                rlist = by_mem.get(mid, [])
                if rlist and all(r.get("col") is None for r in rlist):
                    def _rec_x(rec_obj: Dict[str, Any]) -> float:
                        rid0 = rec_obj["id"]
                        xs = [canvas.entities[nb]["center"][0] for ed in self._edges for nb in ([ed["dst"]] if ed["src"] == rid0 else ([ed["src"]] if ed["dst"] == rid0 else [])) if nb in canvas.entities]
                        return sum(xs) / len(xs) if xs else mx + mw / 2.0
                    rlist = sorted(rlist, key=_rec_x)
                n_r, rec_spans = len(rlist), []
                for idx, rec in enumerate(rlist):
                    c_idx = rec["col"] if rec.get("col") is not None else idx
                    denom = max(n_r, max((x["col"] for x in rlist if x.get("col") is not None), default=0) + 1)
                    rcx = mx + 64.0 + max(60.0, mw - 128.0) * ((c_idx + 0.5) / max(1, denom))
                    rf, rs = rec.get("fill"), rec.get("stroke")
                    if has_log2fc and rec.get("log2fc") is None and not rec.get("is_na") and not rf and rec.get("kind") in _NEUTRAL_KINDS:
                        rf, rs = "#F1F5F9", "#64748B"
                        canvas._used_unmeasured = True
                    rid = canvas.add_receptor(rec["id"], rec["label"], rcx, my, kind=rec["kind"], orientation="vertical", fill=rf, stroke=rs, log2fc=rec.get("log2fc"), is_na=rec.get("is_na", False), sublabel=rec.get("sublabel"), lof=rec.get("lof", False), aliases=rec.get("aliases"), source_ref=rec["source_ref"])
                    rb = canvas.entities[rid]["bbox"]
                    rec_spans.append((rb[0] - 8.0, rb[0] + rb[2] + 8.0))
                if mlabel:
                    m_fs = canvas._px(6.1)
                    lw_m, ly_m = _estimate_text_px(mlabel, m_fs) * 1.12 + 10.0, my - 15.0
                    cands = [(mx + 12.0, mx + 12.0 + lw_m, mx + 12.0, "start"), (mx + mw - 12.0 - lw_m, mx + mw - 12.0, mx + mw - 12.0, "end")]
                    pts_x = sorted([mx + 8.0] + [v for sp in rec_spans for v in sp] + [mx + mw - 8.0])
                    for gi in range(0, len(pts_x) - 1, 2):
                        if pts_x[gi + 1] - pts_x[gi] >= lw_m + 6.0:
                            gc = (pts_x[gi] + pts_x[gi + 1]) / 2.0
                            cands.append((gc - lw_m / 2.0, gc + lw_m / 2.0, gc, "middle"))
                    for x0_c, x1_c, tx_c, anch in cands:
                        crect = (x0_c, ly_m - m_fs, x1_c - x0_c, m_fs * 1.35)
                        if not any(not (x1_c <= rs[0] or x0_c >= rs[1]) for rs in rec_spans) and not any(_rect_intersects(crect, tuple(e["bbox"]), pad=4.0) for e in canvas.entities.values()):
                            canvas.raw("layer-membrane", f'<text id="lbl-membrane-{mid}" x="{tx_c:.1f}" y="{ly_m:.1f}" text-anchor="{anch}" font-size="{m_fs:.1f}" font-weight="600" fill="#92400E">{_format_bio_svg_text(mlabel, m_fs)}</text>')
                            canvas._placed_badges.append(crect)
                            canvas._mem_hdrs = getattr(canvas, "_mem_hdrs", []) + [crect]
                            break

        if right_specs:
            px, avail_ph = margin + main_w + 20.0, max(min_right_h, panel_a_bottom_y - header_h)
            if len(right_specs) == 1:
                heights_r = [round(avail_ph, 1)]
            else:
                base_hs = [(self._estimate_barh_min_h(spec, right_panel_w, total_w) if rkind == "barh" else 360.0) for rkind, spec in right_specs]
                extra_ph = max(0.0, avail_ph - sum(base_hs) - 14.0 * (len(base_hs) - 1))
                heights_r = [bh_r + extra_ph / len(base_hs) for bh_r in base_hs]
            py_cur = header_h
            for (rkind, spec), ph_i in zip(right_specs, heights_r):
                p_title = self._norm_panel_b_title(spec["title"])
                frame_pid = f"right-{spec['pid']}" if str(spec["pid"]).lower() == "a" else spec["pid"]
                inner_p = canvas.add_panel_frame(frame_pid, p_title, px, py_cur, right_panel_w, ph_i)
                if rkind == "barh":
                    self._render_barh_panel(canvas, spec, (px, py_cur, right_panel_w, ph_i), inner_p)
                else:
                    canvas.embed_matplotlib_panel(spec["pid"], spec["fig"], inner_p[0], inner_p[1], inner_p[2], inner_p[3], data_records=spec["data_records"], source_ref=spec["source_ref"])
                py_cur += ph_i + 14.0
            cur_y = max(cur_y, py_cur + 2.0)

        if sc_wrapped:
            n_sc = len(sc_wrapped)
            sc_w, sc_t_fs, sc_b_fs, sx = (total_w - 2 * margin - 18.0 * (n_sc - 1)) / n_sc, canvas._px(6.5), canvas._px(6.1), margin
            sc_gap_r = max(22.0, round(sc_t_fs * 0.52, 1))
            for idx, (sc, lines_all) in enumerate(sc_wrapped):
                is_tr = sc["kind"] != "untreated"
                fill, stroke, tcol = ("#ECFDF5", "#047857", "#065F46") if is_tr else ("#FEF2F2", "#B91C1C", "#991B1B")
                t_y = cur_y + sc_t_fs + 12.0
                lines_xml = [
                    f'<rect x="{sx:.1f}" y="{cur_y:.1f}" width="{sc_w:.1f}" height="{state_h:.1f}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>',
                    f'<text x="{sx + 14:.1f}" y="{t_y:.1f}" font-size="{sc_t_fs:.1f}" font-weight="700" fill="{tcol}">{_format_bio_svg_text(sc["title"], sc_t_fs)}</text>',
                ]
                by = t_y + sc_gap_r + sc_b_fs * 0.85
                for bln in lines_all:
                    lines_xml.append(f'<text x="{sx + 16:.1f}" y="{by:.1f}" font-size="{sc_b_fs:.1f}" fill="#1E293B">{_format_bio_svg_text(bln, sc_b_fs)}</text>')
                    by += sc_b_fs * 1.45
                canvas.raw("layer-panels", f'<g id="state-card-{idx}">{"".join(lines_xml)}</g>')
                canvas._placed_badges.append((sx, cur_y, sc_w, state_h))
                sx += sc_w + 18.0
            cur_y += state_h + 18.0

        for cf in self._cofactors:
            ent = canvas.entities.get(cf["near_node"])
            if ent:
                ex, ey, ew, eh = ent["bbox"]
                cf_fs = canvas._px(6.1)
                bot_dy = cf_fs * 0.78 + 8.0
                req_side = cf["side"] if cf["side"] in ("right", "left", "bottom") else "right"
                other_h = "left" if req_side == "right" else "right"
                side_order = (req_side, other_h, "bottom") if req_side != "bottom" else ("bottom", "right", "left")
                cf_cands: List[Tuple[float, float, str]] = []
                for sd in side_order:
                    if sd == "right":
                        cf_cands.append((ex + ew + 18.0, ey + eh * 0.5, "right"))
                    elif sd == "left":
                        cf_cands.append((ex - 18.0, ey + eh * 0.5, "left"))
                    else:
                        cf_cands.append((ex + ew * 0.5, ey + eh + bot_dy, "bottom"))
                best_cf = min(
                    enumerate(cf_cands),
                    key=lambda pr: (
                        canvas._score_cofactor_cand(pr[1][0], pr[1][1], cf["from_label"], cf["to_label"], pr[1][2], 22.0, orig_cy=ey + eh * 0.5),
                        pr[0],
                    ),
                )[1]
                canvas.add_cofactor_arc(cf["id"], best_cf[0], best_cf[1], cf["from_label"], cf["to_label"], side=best_cf[2], radius=22.0)

        # Route arch edges first, then non-arch edges sorted short-forward-first (upward feedback last!)
        row_arch_slots: Dict[int, int] = {}
        non_arch_edges: List[Tuple[int, Dict[str, Any]]] = []
        for ed_i, ed in enumerate(self._edges):
            if ed["src"] in canvas.entities and ed["dst"] in canvas.entities:
                if ed_i in arch_edge_row:
                    r_a = arch_edge_row[ed_i]
                    a_slot = row_arch_slots.get(r_a, 0)
                    row_arch_slots[r_a] = a_slot + 1
                    canvas.add_arch_edge(
                        ed["src"], ed["dst"],
                        arch_y=row_cells_top_y[r_a] - 24.0 - row_arch_step[r_a] * a_slot,
                        polarity=ed["polarity"], ptm=ed["ptm"], directness=ed["directness"],
                        label=ed["label"], source_ref=ed["source_ref"],
                    )
                else:
                    non_arch_edges.append((ed_i, ed))

        def _edge_route_key(pr: Tuple[int, Dict[str, Any]]) -> Tuple[int, float, int]:
            ed_idx, ed = pr
            sc_e = canvas.entities[ed["src"]]["center"]
            dc_e = canvas.entities[ed["dst"]]["center"]
            span_e = round(math.hypot(dc_e[0] - sc_e[0], dc_e[1] - sc_e[1]), 1)
            is_up_fb = 1 if (sc_e[1] > dc_e[1] + 20.0 and span_e > 220.0) else 0
            return (is_up_fb, span_e, ed_idx)

        for _, ed in sorted(non_arch_edges, key=_edge_route_key):
            canvas.add_edge(ed["src"], ed["dst"], polarity=ed["polarity"], ptm=ed["ptm"], directness=ed["directness"], label=ed["label"], curve=ed["curve"], source_ref=ed["source_ref"])

        leg_y = cur_y + 10.0
        leg_h = canvas.add_legend(y=leg_y, extra_items=self._extra_legend)
        all_bboxes = [c["bbox"] for c in canvas.compartments.values()] + [e["bbox"] for e in canvas.entities.values()] + [p["bbox"] for p in canvas.panels]
        max_bx = max((b[0] + b[2] for b in all_bboxes), default=0.0)
        max_by = max((b[1] + b[3] for b in all_bboxes), default=0.0)
        final_w = max(canvas.width, round(max_bx + margin, 1)) if self.layout == "multi_cell" else canvas.width
        final_h = round(max(leg_y + leg_h + 22.0, max_by + 22.0), 1)
        if abs(final_h - canvas.height) > 2.0 or abs(final_w - canvas.width) > 0.5:
            canvas.width = final_w
            canvas.height = final_h
            canvas._layers["layer-bg"][0] = f'<rect id="bg-canvas" x="0" y="0" width="{canvas.width:.1f}" height="{canvas.height:.1f}" fill="#FFFFFF"/>'
        return canvas

    def save(self, svg_path: str | Path, manifest_path: Optional[str | Path] = None) -> Tuple[Path, Optional[Path]]:
        canvas = self.build_canvas()
        return canvas.save(svg_path, manifest_path)
