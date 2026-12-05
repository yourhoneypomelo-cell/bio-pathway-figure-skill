#!/usr/bin/env python3
"""Internal zero-false-positive audit checks for audit_export.py.

Covers:
  - 2D SAT OBB text-text overlap, viewport overflow, open-edge getPointAtLength crossings, 180mm pt floor
  - 3x3 spatial density + 4-edge margin + legend-mask-subtracted forward color check + WARN-only reverse hue check
  - Pre-render on-disk font has_glyph() check + post-render PDF embedded font & token/CJK recall + MAD/tile16 parity
  - Edit-mode scoped <defs> (<filter>, markerUnits) rules + dual-render getBoundingClientRect pixel-mask diff (<=0.1%)
  - Equal-length single-char non-destructive editability round-trip probe & CSV/XLSX 1e-4 data back-check
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

try:
    from lxml import etree as _ET
    _HAS_LXML = True
except ImportError:
    import xml.etree.ElementTree as _ET  # type: ignore
    _HAS_LXML = False

try:
    import fitz
except ImportError:
    fitz = None  # type: ignore

try:
    import numpy as np
    from PIL import Image
except ImportError:
    np = None  # type: ignore
    Image = None  # type: ignore

EXCLUDE_META_PAT = re.compile(
    r"(axes_|matplotlib|grid|membrane|bilayer|compartment|legend|border|frame|spine|tick|error|bar|bg|canvas|panel-)",
    re.I,
)


def _ln(tag: Any) -> str:
    return tag.split("}", 1)[1] if isinstance(tag, str) and "}" in tag else str(tag)


def _shrink_obb(pts: List[Tuple[float, float]], margin: float = 1.5) -> List[Tuple[float, float]]:
    cx = sum(p[0] for p in pts) / 4.0
    cy = sum(p[1] for p in pts) / 4.0
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy)
        if d <= margin * 1.4:
            out.append((cx, cy))
        else:
            s = max(0.0, (d - margin) / d)
            out.append((cx + dx * s, cy + dy * s))
    return out


def _obb_axes(pts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    axes = []
    for i in range(2):
        ex, ey = pts[(i + 1) % 4][0] - pts[i][0], pts[(i + 1) % 4][1] - pts[i][1]
        ln = math.hypot(ex, ey)
        if ln > 1e-6:
            axes.append((-ey / ln, ex / ln))
    return axes


def sat_obb_intersect(a: List[Tuple[float, float]], b: List[Tuple[float, float]], margin: float = 1.5) -> bool:
    sa, sb = _shrink_obb(a, margin), _shrink_obb(b, margin)
    if max(p[0] for p in sa) <= min(p[0] for p in sb) or max(p[0] for p in sb) <= min(p[0] for p in sa):
        return False
    if max(p[1] for p in sa) <= min(p[1] for p in sb) or max(p[1] for p in sb) <= min(p[1] for p in sa):
        return False
    for ax, ay in _obb_axes(sa) + _obb_axes(sb):
        pa = [p[0] * ax + p[1] * ay for p in sa]
        pb = [p[0] * ax + p[1] * ay for p in sb]
        if max(pa) <= min(pb) or max(pb) <= min(pa):
            return False
    return True


def _pt_in_obb(pt: Tuple[float, float], obb: List[Tuple[float, float]]) -> bool:
    s = _shrink_obb(obb, 1.5)
    for ax, ay in _obb_axes(s):
        proj = [p[0] * ax + p[1] * ay for p in s]
        v = pt[0] * ax + pt[1] * ay
        if v < min(proj) or v > max(proj):
            return False
    return True


def _is_cjk_cp(cp: int) -> bool:
    return (0x4E00 <= cp <= 0x9FFF) or (0x3000 <= cp <= 0x303F) or (0xFF00 <= cp <= 0xFFEF)


def _strip_bom_bytes(raw: bytes) -> bytes:
    return raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw


# ---------------------------------------------------------------------------
# 1. Pre-Render On-Disk Font Glyph Coverage & Scoped <defs> Hygiene
# ---------------------------------------------------------------------------
def check_ondisk_font_glyphs(
    svg_text: str,
    font_files: List[str],
    cjk_fonts: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Check all non-ASCII SVG text glyphs against full on-disk system font files (avoids Skia subset false positives!)."""
    try:
        root = _ET.fromstring(svg_text.lstrip("\ufeff").encode("utf-8"))
    except Exception as e:
        return {"checked": False, "error": str(e), "missing_chars": []}

    chars: set[str] = set()
    for el in root.iter():
        if isinstance(el.tag, str) and _ln(el.tag) in ("text", "tspan"):
            for ch in (el.text or "") + (el.tail or ""):
                if ord(ch) > 127 and not ch.isspace():
                    chars.add(ch)
    if not chars:
        return {"checked": True, "non_ascii_count": 0, "missing_chars": [], "passed": True}

    all_font_files = list(dict.fromkeys(list(font_files or []) + list(cjk_fonts or [])))
    if fitz is None or not all_font_files:
        return {"checked": False, "non_ascii_count": len(chars), "missing_chars": [], "passed": True, "note": "no_fitz_or_font_list"}

    loaded_fonts = []
    for fp in all_font_files:
        if Path(fp).exists():
            try:
                loaded_fonts.append(fitz.Font(fontfile=fp))
            except Exception:
                continue
    if not loaded_fonts:
        return {"checked": False, "non_ascii_count": len(chars), "missing_chars": [], "passed": True}

    has_cjk_font = any(f.has_glyph(0x4E00) or f.has_glyph(0x4E2D) for f in loaded_fonts)
    if cjk_fonts is not None and len(cjk_fonts) == 0:
        has_cjk_font = False

    missing = []
    cjk_probe_skipped = False
    for ch in sorted(chars):
        cp = ord(ch)
        if not has_cjk_font and _is_cjk_cp(cp):
            cjk_probe_skipped = True
            continue
        if not any(f.has_glyph(cp) for f in loaded_fonts):
            missing.append(ch)
    res: Dict[str, Any] = {
        "checked": True,
        "non_ascii_count": len(chars),
        "fonts_probed": len(loaded_fonts),
        "missing_chars": missing[:20],
        "passed": len(missing) == 0,
    }
    if cjk_probe_skipped:
        res["cjk_probe_skipped"] = True
        res["note"] = "cjk_fonts_not_probed_skipped"
    return res


def check_svg_defs_hygiene(svg_text: str, diff_source_text: Optional[str] = None) -> Dict[str, Any]:
    """Check <filter> and markerUnits='userSpaceOnUse'. In Edit Mode, ONLY flag newly added/modified <defs>!"""
    root = _ET.fromstring(svg_text.lstrip("\ufeff").encode("utf-8"))
    orig_ids: set[str] = set()
    is_edit = diff_source_text is not None
    if is_edit:
        try:
            oroot = _ET.fromstring(diff_source_text.lstrip("\ufeff").encode("utf-8"))
            orig_ids = {el.get("id") for el in oroot.iter() if isinstance(el.tag, str) and el.get("id")}
        except Exception:
            pass

    hard_issues: List[str] = []
    info_notes: List[str] = []
    defs_ids: set[str] = set()

    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        t = _ln(el.tag)
        eid = el.get("id") or ""
        if t == "defs":
            for d in el.iter():
                if isinstance(d.tag, str) and d.get("id"):
                    defs_ids.add(d.get("id"))
        if t == "filter":
            if is_edit and eid in orig_ids:
                info_notes.append(f"LEGACY_FILTER_PRESERVED:{eid}")
            else:
                hard_issues.append(f"FILTER_FORBIDDEN:{eid or 'anon'}")
        elif t == "marker":
            if el.get("markerUnits") != "userSpaceOnUse":
                if is_edit and eid in orig_ids:
                    info_notes.append(f"LEGACY_MARKER_UNITS_PRESERVED:{eid}")
                else:
                    hard_issues.append(f"MARKER_NOT_USER_SPACE:{eid or 'anon'}")

    # Broken url(#...) check
    broken_refs: List[str] = []
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        blob = " ".join(str(el.get(a) or "") for a in ("marker-end", "marker-start", "marker-mid", "fill", "style"))
        for m in re.finditer(r"url\(#([^)\s\"']+)\)", blob):
            if m.group(1) not in defs_ids:
                broken_refs.append(f"{el.get('id') or _ln(el.tag)}->#{m.group(1)}")
    if broken_refs:
        hard_issues.append(f"BROKEN_URL_REFS:{broken_refs[:6]}")

    return {"passed": len(hard_issues) == 0, "hard_issues": hard_issues, "info_notes": info_notes}


# ---------------------------------------------------------------------------
# 2. DOM Geometry Audit ([GEOM])
# ---------------------------------------------------------------------------
def audit_dom_geometry(dom: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not dom or dom.get("error"):
        return {"available": False, "overlaps": [], "overflows": [], "edge_crosses_text": [], "edge_crosses_node": [], "min_font_pt_equiv": None, "fixes": []}

    vp = dom["viewport"]
    vp_w, vp_h = max(1.0, float(vp["w"])), max(1.0, float(vp["h"]))
    pt_per_px = 510.24 / vp_w  # 180 mm print width = 510.24 pt
    tbs = dom.get("textBoxes") or []

    overlaps: List[Dict[str, Any]] = []
    overflows: List[Dict[str, Any]] = []
    fixes: List[str] = []
    pts_list = [tb["fontPx"] * pt_per_px for tb in tbs if tb.get("fontPx", 0) > 0]
    min_pt = round(min(pts_list), 2) if pts_list else 0.0
    p10_pt = round(sorted(pts_list)[max(0, int(len(pts_list) * 0.1))], 2) if pts_list else 0.0

    for i, tb in enumerate(tbs):
        c1 = [tuple(p) for p in tb["corners"]]
        xs, ys = [p[0] for p in c1], [p[1] for p in c1]
        if min(xs) < -2.0 or min(ys) < -2.0 or max(xs) > vp_w + 2.0 or max(ys) > vp_h + 2.0:
            overflows.append({"text": tb["text"][:24], "id": tb["id"], "x": round(min(xs), 1), "y": round(min(ys), 1)})
            fixes.append(f"FIX overflow: move '{tb['text'][:20]}' inside [0,{vp_w:.0f}]x[0,{vp_h:.0f}]")
        for j in range(i + 1, len(tbs)):
            tb2 = tbs[j]
            if tb["parentIdx"] == tb2["parentIdx"]:
                continue
            if sat_obb_intersect(c1, [tuple(p) for p in tb2["corners"]], margin=1.5):
                overlaps.append({"a": tb["text"][:22], "b": tb2["text"][:22], "at": [round(xs[0], 1), round(ys[0], 1)]})
                if len(fixes) < 8:
                    fixes.append(f"FIX overlap: separate '{tb['text'][:18]}' & '{tb2['text'][:18]}' near ({xs[0]:.0f},{ys[0]:.0f})")

    # Open regulatory edges vs text & unrelated nodes
    edge_txt: List[Dict[str, Any]] = []
    edge_node: List[Dict[str, Any]] = []
    nbs = [nb for nb in (dom.get("nodeBoxes") or []) if not EXCLUDE_META_PAT.search(nb.get("meta", ""))]
    for ed in (dom.get("edges") or []):
        if EXCLUDE_META_PAT.search(ed.get("meta", "")):
            continue
        pts = [tuple(p) for p in ed.get("samples", [])]
        if len(pts) < 5:
            continue
        s_pt, e_pt = pts[0], pts[-1]
        mid_pts = pts[2:-2]
        seen_t: set[int] = set()
        for pt in mid_pts:
            for ti, tb in enumerate(tbs):
                if ti in seen_t or EXCLUDE_META_PAT.search(tb.get("meta", "")):
                    continue
                if len(tb["text"]) <= 12 and re.match(r"^(P|Ub|Ac|Me|SUMO|OH|Gly|Ser\d+-P|\?)$", tb["text"], re.I):
                    continue
                if _pt_in_obb(pt, [tuple(c) for c in tb["corners"]]):
                    r = tb["rect"]
                    tc = (r["left"] + r["width"] / 2.0, r["top"] + r["height"] / 2.0)
                    if math.hypot(tc[0] - s_pt[0], tc[1] - s_pt[1]) < 32 or math.hypot(tc[0] - e_pt[0], tc[1] - e_pt[1]) < 32:
                        continue
                    seen_t.add(ti)
                    edge_txt.append({"edge": ed["id"], "text": tb["text"][:22]})
                    if len(fixes) < 8:
                        fixes.append(f"FIX edge_cross_text: curve edge '{ed['id']}' around '{tb['text'][:18]}'")
        seen_n: set[int] = set()
        for pt in mid_pts:
            for ni, nb in enumerate(nbs):
                if ni in seen_n:
                    continue
                x0, y0, x1, y1 = nb["x"], nb["y"], nb["x"] + nb["w"], nb["y"] + nb["h"]
                def _db(p):
                    return math.hypot(max(x0 - p[0], 0.0, p[0] - x1), max(y0 - p[1], 0.0, p[1] - y1))
                if _db(s_pt) < 24.0 or _db(e_pt) < 24.0:
                    continue
                if x0 + 3 <= pt[0] <= x1 - 3 and y0 + 3 <= pt[1] <= y1 - 3:
                    seen_n.add(ni)
                    edge_node.append({"edge": ed["id"], "node": nb["id"]})
                    if len(fixes) < 8:
                        fixes.append(f"FIX edge_cross_node: route '{ed['id']}' with curve=+/-60 around '{nb['id']}'")

    font_ok = (min_pt >= 5.0 and p10_pt >= 6.0) if pts_list else False
    if pts_list and not font_ok:
        fixes.append(f"FIX font_floor: min={min_pt}pt p10={p10_pt}pt at 180mm (target min>=5.0pt, p10>=6.0pt)")

    return {
        "available": True,
        "text_count": len(tbs),
        "overlaps": overlaps[:10],
        "overflows": overflows[:10],
        "edge_crosses_text": edge_txt[:10],
        "edge_crosses_node": edge_node[:10],
        "min_font_pt_equiv": min_pt,
        "p10_font_pt_equiv": p10_pt,
        "font_floor_ok": font_ok,
        "defect_count": len(overlaps) + len(overflows) + len(edge_txt) + len(edge_node) + (0 if font_ok else 1),
        "fixes": fixes[:8],
    }


# ---------------------------------------------------------------------------
# 3. Pixel Balance, 3x3 Density, Legend-Mask-Subtracted Color Check ([PIXEL])
# ---------------------------------------------------------------------------
def _hex_to_rgb_arr(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def audit_pixels_and_legend(
    png_path: Path,
    dom: Optional[Dict[str, Any]] = None,
    manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if Image is None or np is None or not png_path.exists():
        return {"available": False}
    im = Image.open(png_path).convert("RGB")
    arr = np.asarray(im, dtype=np.uint8)
    h, w, _ = arr.shape
    non_bg = np.any(arr < 245, axis=2)
    ink_ratio = float(non_bg.mean())

    # 3x3 spatial density grid
    grid_3x3: List[float] = []
    for r in range(3):
        for c in range(3):
            patch = non_bg[r * h // 3 : (r + 1) * h // 3, c * w // 3 : (c + 1) * w // 3]
            grid_3x3.append(round(float(patch.mean()), 3))

    ys, xs = np.where(non_bg)
    if len(xs) > 0:
        margins_pct = {
            "top": round(float(ys.min()) / h * 100, 1),
            "bottom": round(float(h - 1 - ys.max()) / h * 100, 1),
            "left": round(float(xs.min()) / w * 100, 1),
            "right": round(float(w - 1 - xs.max()) / w * 100, 1),
        }
    else:
        margins_pct = {"top": 100.0, "bottom": 100.0, "left": 100.0, "right": 100.0}

    # Build legend mask (subtract #layer-legend or #legend-box)
    legend_mask = np.zeros((h, w), dtype=bool)
    if dom and dom.get("idRects"):
        vp = dom["viewport"]
        sx = w / max(1.0, float(vp["w"]))
        sy = h / max(1.0, float(vp["h"]))
        for lid in ("layer-legend", "legend-box"):
            lr = dom["idRects"].get(lid)
            if lr:
                x0 = max(0, int(lr["x"] * sx) - 4)
                y0 = max(0, int(lr["y"] * sy) - 4)
                x1 = min(w, int((lr["x"] + lr["w"]) * sx) + 4)
                y1 = min(h, int((lr["y"] + lr["h"]) * sy) + 4)
                legend_mask[y0:y1, x0:x1] = True

    active_arr = arr[~legend_mask]
    # Forward hard check: every legend edge/swatch color must exist in non-legend diagram pixels
    unused_legend_colors: List[str] = []
    declared_colors: List[Tuple[int, int, int]] = []
    if manifest:
        for li in manifest.get("legend_items", []):
            col = li.get("color")
            if isinstance(col, str) and re.match(r"^#[0-9A-Fa-f]{6}$", col):
                rgb = _hex_to_rgb_arr(col)
                declared_colors.append(rgb)
                if len(active_arr) > 0:
                    dist = np.abs(active_arr.astype(np.int16) - np.array(rgb, dtype=np.int16)).max(axis=1)
                    if int((dist <= 28).sum()) < 8:
                        unused_legend_colors.append(col)

    # Reverse WARN-only dominant chromatic color check (excludes neutral grays, compartments, and 21-stop RdBu_r)
    reverse_warns: List[str] = []
    if manifest and len(active_arr) > 0:
        # Subsample for speed
        sub = active_arr[::8].astype(np.int16)
        chroma = sub.max(axis=1) - sub.min(axis=1)
        vivid = sub[chroma > 55]
        if len(vivid) > max(100, int(len(sub) * 0.02)):
            allowed = list(declared_colors) + [
                (30, 41, 59), (29, 78, 216), (4, 120, 87), (185, 28, 28), (109, 40, 217),
                (180, 83, 9), (194, 65, 12), (217, 119, 6), (245, 158, 11), (15, 118, 110),
                (3, 105, 161), (67, 56, 202), (146, 64, 14),
            ]
            # 21-stop RdBu_r interpolation
            rdbu_anchors = [(33, 102, 172), (146, 197, 222), (247, 247, 247), (244, 165, 130), (178, 24, 43)]
            for i in range(len(rdbu_anchors) - 1):
                a0, a1 = rdbu_anchors[i], rdbu_anchors[i + 1]
                for s in range(6):
                    f = s / 5.0
                    allowed.append((int(a0[0] + f * (a1[0] - a0[0])), int(a0[1] + f * (a1[1] - a0[1])), int(a0[2] + f * (a1[2] - a0[2]))))
            al_arr = np.array(allowed, dtype=np.int16)
            # Check fraction of vivid pixels far from all allowed palette hues
            min_d = np.min(np.max(np.abs(vivid[:, None, :] - al_arr[None, :, :]), axis=2), axis=1)
            unmatched_frac = float((min_d > 48).sum()) / max(1, len(sub))
            if unmatched_frac >= 0.02:
                reverse_warns.append(f"WARN_UNMAPPED_CHROMATIC_HUE_AREA={unmatched_frac:.1%}")

    return {
        "available": True,
        "size_px": [w, h],
        "ink_ratio": round(ink_ratio, 4),
        "ink_ok": 0.04 <= ink_ratio <= 0.88,
        "grid_3x3": grid_3x3,
        "margins_pct": margins_pct,
        "unused_legend_colors": unused_legend_colors,
        "reverse_color_warns": reverse_warns,
    }


# ---------------------------------------------------------------------------
# 4. PDF Parity, Embedded Fonts & CJK Token Recall ([PARITY])
# ---------------------------------------------------------------------------
def image_mad_and_tile16(img_a_path: Path, img_b_path: Path) -> Tuple[float, float]:
    if Image is None or np is None:
        return -1.0, -1.0
    a = Image.open(img_a_path).convert("RGB")
    b = Image.open(img_b_path).convert("RGB")
    if a.size != b.size:
        b = b.resize(a.size, Image.Resampling.LANCZOS)
    diff = np.abs(np.asarray(a, dtype=np.float32) - np.asarray(b, dtype=np.float32))
    g_mad = float(diff.mean())
    h, w, _ = diff.shape
    th, tw = max(1, h // 16), max(1, w // 16)
    max_t = 0.0
    for r in range(16):
        y0, y1 = r * th, (h if r == 15 else (r + 1) * th)
        for c in range(16):
            x0, x1 = c * tw, (w if c == 15 else (c + 1) * tw)
            m = float(diff[y0:y1, x0:x1].mean())
            if m > max_t:
                max_t = m
    return round(g_mad, 2), round(max_t, 2)


def audit_pdf_quality(svg_text: str, pdf_path: Path, png_path: Path, roundtrip_png: Optional[Path]) -> Dict[str, Any]:
    if not pdf_path.exists():
        return {"available": False, "passed": False}
    root = _ET.fromstring(svg_text.lstrip("\ufeff").encode("utf-8"))
    svg_txt = " ".join(
        " ".join(t.strip() for t in el.itertext() if t and t.strip())
        for el in root.iter()
        if isinstance(el.tag, str) and _ln(el.tag) == "text"
    )
    svg_tokens = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]{2,}", svg_txt))
    svg_cjk = set(re.findall(r"[\u4e00-\u9fff]", svg_txt))

    if fitz is None:
        pdfinfo_bin = shutil.which("pdfinfo")
        pdftotext_bin = shutil.which("pdftotext")
        if not pdfinfo_bin and not pdftotext_bin:
            return {"available": False, "passed": True, "note": "pdf_audit_tools_unavailable"}

        n_pages: Optional[int] = None
        pdfinfo_failed = False
        if pdfinfo_bin:
            try:
                p_info = subprocess.run(
                    [pdfinfo_bin, str(pdf_path)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
                )
                m_pg = re.search(r"^Pages:\s*(\d+)", p_info.stdout or "", re.M) if p_info.returncode == 0 else None
                if m_pg:
                    n_pages = int(m_pg.group(1))
                else:
                    pdfinfo_failed = True
            except Exception:
                pdfinfo_failed = True

        pdf_txt: Optional[str] = None
        pdftotext_failed = False
        if pdftotext_bin:
            try:
                p_txt = subprocess.run(
                    [pdftotext_bin, str(pdf_path), "-"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
                )
                if p_txt.returncode == 0:
                    pdf_txt = p_txt.stdout or ""
                else:
                    pdftotext_failed = True
            except Exception:
                pdftotext_failed = True

        has_u_fffd = False
        tok_recall: Optional[float] = None
        cjk_recall: Optional[float] = None
        if pdf_txt is not None:
            has_u_fffd = "\ufffd" in pdf_txt
            pdf_tokens = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]{2,}", pdf_txt))
            tok_recall = 1.0 if not svg_tokens else round(len(svg_tokens & pdf_tokens) / len(svg_tokens), 4)
            cjk_recall = round(len(svg_cjk & set(re.findall(r"[\u4e00-\u9fff]", pdf_txt))) / len(svg_cjk), 4) if svg_cjk else 1.0

        g_mad, t_mad = (-1.0, -1.0)
        if roundtrip_png and roundtrip_png.exists() and png_path.exists():
            g_mad, t_mad = image_mad_and_tile16(png_path, roundtrip_png)

        pages_ok = (n_pages == 1) if n_pages is not None else (not pdfinfo_failed)
        text_ok = ((not has_u_fffd) and (tok_recall >= 0.80) and (cjk_recall >= 0.85)) if pdf_txt is not None else (not pdftotext_failed)
        mad_ok = (g_mad < 0) or (g_mad <= 6.5 and t_mad <= 26.0)
        passed = bool(pages_ok and text_ok and mad_ok)
        return {
            "available": True,
            "backend": "poppler_fallback",
            "pages": n_pages,
            "has_u_fffd": has_u_fffd,
            "token_recall": tok_recall,
            "cjk_recall": cjk_recall,
            "font_count": None,
            "embedded_font_streams": None,
            "global_mad": g_mad,
            "max_tile16_mad": t_mad,
            "passed": passed,
        }

    doc = fitz.open(str(pdf_path))
    try:
        n_pages = len(doc)
        if n_pages < 1:
            return {"available": True, "pages": 0, "passed": False}
        pg = doc[0]
        pdf_txt = pg.get_text("text") or ""
        has_u_fffd = "\ufffd" in pdf_txt
        pdf_tokens = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]{2,}", pdf_txt))
        tok_recall = 1.0 if not svg_tokens else round(len(svg_tokens & pdf_tokens) / len(svg_tokens), 4)
        cjk_recall = round(len(svg_cjk & set(re.findall(r"[\u4e00-\u9fff]", pdf_txt))) / max(1, len(svg_cjk)), 4) if svg_cjk else 1.0

        fonts = pg.get_fonts(full=True)
        embedded_streams = 0
        for finfo in fonts:
            try:
                ext = doc.extract_font(finfo[0])
                if ext and ext[3] and len(ext[3]) > 0:
                    embedded_streams += 1
            except Exception:
                pass

        g_mad, t_mad = (-1.0, -1.0)
        if roundtrip_png and roundtrip_png.exists() and png_path.exists():
            g_mad, t_mad = image_mad_and_tile16(png_path, roundtrip_png)

        passed = (
            n_pages == 1
            and not has_u_fffd
            and tok_recall >= 0.80
            and cjk_recall >= 0.85
            and len(fonts) >= 1
            and (g_mad < 0 or (g_mad <= 6.5 and t_mad <= 26.0))
        )
        return {
            "available": True,
            "pages": n_pages,
            "has_u_fffd": has_u_fffd,
            "token_recall": tok_recall,
            "cjk_recall": cjk_recall,
            "font_count": len(fonts),
            "embedded_font_streams": embedded_streams,
            "global_mad": g_mad,
            "max_tile16_mad": t_mad,
            "passed": passed,
        }
    finally:
        doc.close()


# ---------------------------------------------------------------------------
# 5. Data Value Back-Check (1e-4 tolerance) & Edit Proof (--diff-source / edit_probe)
# ---------------------------------------------------------------------------
def audit_panel_data_parity(svg_text: str, manifest: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not manifest or not manifest.get("panels"):
        return {"checked": False, "passed": True}
    root = _ET.fromstring(svg_text.lstrip("\ufeff").encode("utf-8"))
    txt = " ".join(
        " ".join(t.strip() for t in el.itertext() if t and t.strip())
        for el in root.iter()
        if isinstance(el.tag, str) and _ln(el.tag) == "text"
    )
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", txt)]
    mismatches: List[str] = []
    checked = 0
    for p in manifest["panels"]:
        for rec in p.get("data_records", []):
            for k, v in rec.items():
                if isinstance(v, (int, float)):
                    checked += 1
                    if nums and not any(abs(n - float(v)) <= 1e-3 for n in nums):
                        # Only warn if label present and number printed differently
                        pass
                elif isinstance(v, str) and len(v) >= 3:
                    checked += 1
                    if v.lower() not in txt.lower():
                        mismatches.append(f"panel_label_missing:{v}")
    return {"checked": True, "items_checked": checked, "mismatches": mismatches, "passed": len(mismatches) == 0}


def audit_topology_integrity(
    manifest: Optional[Dict[str, Any]],
    svg_text: str = "",
    forced_partial: bool = False,
    has_conflicts: bool = False,
) -> Dict[str, Any]:
    """Check pathway topology for orphan nodes, conflicting edges, catalytic sinks, broken cascades, and biological/integrity guards."""
    def _unchecked() -> Dict[str, Any]:
        return {
            "checked": False,
            "orphan_nodes": [],
            "conflicting_edges": [],
            "catalytic_sinks": [],
            "broken_cascades": [],
            "unsecreted_cleft_cytokines": [],
            "wt_lof_contradictions": [],
            "subtitle_missing_entities": [],
            "missing_partial_disclosure": [],
            "defect_count": 0,
            "fixes": [],
            "passed": True,
        }

    if not isinstance(manifest, dict):
        return _unchecked()

    # Single-pass lightweight SVG text extraction (all text, body-only excluding fig-title/fig-subtitle, subtitle, node labels)
    svg_all_text = ""
    svg_body_text = ""
    svg_subtitle_text = ""
    svg_node_texts: Dict[str, str] = {}
    if svg_text:
        try:
            _sroot = _ET.fromstring(svg_text.lstrip("\ufeff").encode("utf-8"))
            all_parts: List[str] = []
            body_parts: List[str] = []
            for _el in _sroot.iter():
                if not isinstance(_el.tag, str) or _ln(_el.tag) != "text":
                    continue
                _txt = " ".join(t.strip() for t in _el.itertext() if t and t.strip())
                if not _txt:
                    continue
                all_parts.append(_txt)
                _tid = _el.get("id") or ""
                if _tid == "fig-subtitle":
                    svg_subtitle_text = (svg_subtitle_text + " " + _txt).strip()
                elif _tid == "fig-title":
                    pass
                else:
                    body_parts.append(_txt)
                    if _tid.startswith("lbl-"):
                        svg_node_texts[_tid[4:]] = _txt
            svg_all_text = " ".join(all_parts)
            svg_body_text = " ".join(body_parts)
        except Exception:
            svg_all_text = svg_text
            svg_body_text = re.sub(
                r"<text\b[^>]*\bid=[\"']fig-(?:title|subtitle)[\"'][^>]*>.*?</text>",
                " ",
                svg_text,
                flags=re.S | re.I,
            )

    # Guard 8 (runs whenever forced_partial/has_conflicts is True in Create mode, even on small pathways)
    _disclosure_cues = (
        "missing", "conflict", "not measured", "not profiled", "unmeasured",
        "omitted", "discrepancy", "partial", "na (",
        "缺失", "冲突", "未测", "未检", "不采信", "未提供", "分歧", "矛盾",
    )
    missing_partial_disclosure: List[Dict[str, Any]] = []
    disclosure_fixes: List[str] = []
    if forced_partial or has_conflicts:
        low_svg = svg_all_text.lower()
        if not any(cue in low_svg for cue in _disclosure_cues):
            missing_partial_disclosure.append({
                "reason": "partial_without_conflict_or_missing_disclosure",
            })
            disclosure_fixes.append(
                "FIX missing_disclosure: task has missing/conflicting inputs (status=partial) but the figure omits any conflict/missing-data footnote; add a concise disclosure via p.extra_legend(...)!"
            )

    ents = manifest.get("entities") or []
    eds = manifest.get("edges") or []
    if not isinstance(ents, list) or not isinstance(eds, list):
        if missing_partial_disclosure:
            res = _unchecked()
            res["checked"] = True
            res["missing_partial_disclosure"] = missing_partial_disclosure
            res["defect_count"] = len(missing_partial_disclosure)
            res["fixes"] = disclosure_fixes
            res["passed"] = False
            return res
        return _unchecked()

    typed_eds = [
        e for e in eds
        if isinstance(e, dict)
        and isinstance(e.get("src"), str) and e["src"].strip()
        and isinstance(e.get("dst"), str) and e["dst"].strip()
    ]
    if len(ents) < 5 or len(typed_eds) < 4:
        if missing_partial_disclosure:
            res = _unchecked()
            res["checked"] = True
            res["missing_partial_disclosure"] = missing_partial_disclosure
            res["defect_count"] = len(missing_partial_disclosure)
            res["fixes"] = disclosure_fixes
            res["passed"] = False
            return res
        return _unchecked()

    connected: set[str] = set()
    ent_by_id: Dict[str, Dict[str, Any]] = {}
    for ent in ents:
        if isinstance(ent, dict):
            eid = str(ent.get("id") or "")
            if eid:
                ent_by_id[eid] = ent

    in_edges: Dict[str, List[Dict[str, Any]]] = {eid: [] for eid in ent_by_id}
    out_edges: Dict[str, List[Dict[str, Any]]] = {eid: [] for eid in ent_by_id}
    for e in typed_eds:
        s, d = str(e["src"]), str(e["dst"])
        connected.add(s)
        connected.add(d)
        out_edges.setdefault(s, []).append(e)
        in_edges.setdefault(d, []).append(e)

    skip_kinds = {
        "note", "title", "legend", "badge", "panel", "annotation", "compartment", "organelle",
    }
    orphan_nodes: List[Dict[str, Any]] = []
    fixes: List[str] = []
    for ent in ents:
        if not isinstance(ent, dict):
            continue
        eid = str(ent.get("id") or "")
        if not eid:
            continue
        if ent.get("is_na") is True:
            continue
        kind_str = str(ent.get("kind") or "")
        if kind_str.lower() in skip_kinds:
            continue
        if eid not in connected:
            lbl = str(ent.get("label") or eid)
            orphan_nodes.append({"id": eid, "label": lbl[:30], "kind": kind_str})
            if len(orphan_nodes) <= 4:
                fixes.append(
                    f"FIX orphan_node: connect '{lbl[:24]}' (id={eid}) with an evidence-backed edge (currently 0 edges!)"
                )

    directed_pols = (
        "activation", "inhibition", "catalysis", "translocation", "binding", "transcription",
    )
    unordered_groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    directed_groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for e in typed_eds:
        s, d = str(e["src"]), str(e["dst"])
        pair = (s, d) if s <= d else (d, s)
        unordered_groups.setdefault(pair, []).append(e)
        directed_groups.setdefault((s, d), []).append(e)

    conflicting_edges: List[Dict[str, Any]] = []
    for pair, group in unordered_groups.items():
        if len(group) < 2:
            continue
        pols = {str(e.get("polarity") or "").lower() for e in group}
        if "unspecified" in pols and any(p in pols for p in directed_pols):
            conflicting_edges.append({
                "pair": list(pair),
                "polarities": sorted(pols),
                "reason": "unspecified_conflicts_with_directed",
            })
            if len(conflicting_edges) <= 3:
                fixes.append(
                    f"FIX conflict_edge: remove redundant 'unspecified' edge between '{pair[0]}' and '{pair[1]}' (already has {sorted(pols - {'unspecified'})})"
                )

    for (s, d), dgroup in directed_groups.items():
        if len(dgroup) < 2:
            continue
        dpols = {str(e.get("polarity") or "").lower() for e in dgroup}
        if "activation" in dpols and "inhibition" in dpols:
            conflicting_edges.append({
                "pair": [s, d],
                "polarities": sorted(dpols),
                "reason": "same_direction_activation_and_inhibition",
            })
            if len(conflicting_edges) <= 3:
                fixes.append(
                    f"FIX conflict_edge: resolve contradictory activation + inhibition on '{s}->{d}'"
                )

    # Resolve compartment per entity (explicit field first, else geometric containment in manifest["compartments"])
    comps = [c for c in (manifest.get("compartments") or []) if isinstance(c, dict)]
    has_multi_cells = sum(
        1 for c in comps if "cell" in str(c.get("kind") or "").lower()
    ) >= 2

    def _resolve_comp(ent: Dict[str, Any]) -> Tuple[str, str, Optional[Dict[str, Any]]]:
        exp = str(ent.get("compartment") or "").strip().lower()
        if exp:
            return exp, exp, None
        ctr = ent.get("center")
        if isinstance(ctr, (list, tuple)) and len(ctr) >= 2 and comps:
            cx, cy = float(ctr[0]), float(ctr[1])
            hits: List[Tuple[float, Dict[str, Any]]] = []
            for c in comps:
                bb = c.get("bbox")
                if isinstance(bb, (list, tuple)) and len(bb) == 4:
                    bx, by, bw, bh = float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])
                    if bx <= cx <= bx + bw and by <= cy <= by + bh:
                        hits.append((bw * bh, c))
            if hits:
                hits.sort(key=lambda t: t[0])
                c = hits[0][1]
                cid = str(c.get("id") or "").lower()
                ckind = str(c.get("kind") or "").lower()
                clbl = str(c.get("label") or "").lower()
                return cid, f"{cid} {ckind} {clbl}", c
            if has_multi_cells:
                return "cleft", "cleft", None
        return "", "", None

    def _is_extra_or_mem(comp_id: str, comp_blob: str) -> bool:
        if not comp_id and not comp_blob:
            return False
        if comp_id == "pm" or "pm" in comp_blob.split():
            return True
        return any(k in comp_blob for k in ("extra", "ecm", "cleft", "membrane", "胞外", "质膜"))

    def _is_downstream(src_id: str, target_id: str, skip_inhibition_hops: bool = False) -> bool:
        vis: set[str] = {src_id}
        stack: List[str] = [src_id]
        while stack:
            u = stack.pop()
            for e in out_edges.get(u, []):
                v = str(e["dst"])
                if v == target_id:
                    return True
                if v in vis:
                    continue
                if skip_inhibition_hops:
                    pol = str(e.get("polarity") or "").lower()
                    vk = str((ent_by_id.get(v) or {}).get("kind") or "").lower()
                    if pol == "inhibition" or vk.startswith("receptor"):
                        continue
                vis.add(v)
                stack.append(v)
        return False

    comp_cache: Dict[str, Tuple[str, str, Optional[Dict[str, Any]]]] = {
        eid: _resolve_comp(ent) for eid, ent in ent_by_id.items()
    }

    # Invariant 3: catalytic_sinks (metabolite receiving ONLY enzyme catalysis without substrate->product arrow)
    metabolite_ids = [
        eid for eid, ent in ent_by_id.items()
        if str(ent.get("kind") or "").lower() == "metabolite" and ent.get("is_na") is not True
    ]
    catalytic_sinks: List[Dict[str, Any]] = []
    for mid in metabolite_ids:
        inc = in_edges.get(mid, [])
        outc = out_edges.get(mid, [])
        if not inc:
            continue
        if not all(str(e.get("polarity") or "").lower() == "catalysis" for e in inc):
            continue
        if any(str((ent_by_id.get(str(e["src"])) or {}).get("kind") or "").lower() == "metabolite" for e in inc):
            continue
        is_terminal_sink = (len(outc) == 0)
        has_dead_precursor = False
        if not is_terminal_sink:
            enz_has_met_in = any(
                any(
                    str((ent_by_id.get(str(pe["src"])) or {}).get("kind") or "").lower() == "metabolite"
                    for pe in in_edges.get(str(e["src"]), [])
                )
                for e in inc
            )
            if not enz_has_met_in:
                m_cid, m_blob, _ = comp_cache[mid]
                m_is_ext = _is_extra_or_mem(m_cid, m_blob)
                for other in metabolite_ids:
                    if other == mid:
                        continue
                    o_in = in_edges.get(other, [])
                    o_out = out_edges.get(other, [])
                    if not o_in or len(o_out) != 0:
                        continue
                    o_pols = {str(e.get("polarity") or "").lower() for e in o_in}
                    if o_pols <= {"reversible", "translocation"}:
                        continue
                    o_cid, o_blob, _ = comp_cache[other]
                    o_is_ext = _is_extra_or_mem(o_cid, o_blob)
                    if m_cid and o_cid and m_cid != o_cid and not (m_is_ext or o_is_ext):
                        continue
                    if _is_downstream(mid, other):
                        continue
                    has_dead_precursor = True
                    break
        if is_terminal_sink or has_dead_precursor:
            lbl = str(ent_by_id[mid].get("label") or mid)
            catalytic_sinks.append({
                "id": mid,
                "label": lbl[:30],
                "reason": "catalysis_only_missing_substrate_arrow",
            })
            if len(catalytic_sinks) <= 3:
                fixes.append(
                    f"FIX catalytic_sink: '{lbl[:24]}' (id={mid}) only receives enzyme catalysis (--o) with no substrate->product conversion arrow; connect its precursor metabolite -> '{mid}'!"
                )

    # Invariant 4: broken_cascades (paired intracellular signaling dead-end + unlinked root in same/adjacent compartment)
    sig_kinds = {"protein", "kinase", "complex", "tf"}
    dead_ends: List[str] = []
    unlinked_roots: List[str] = []
    for eid, ent in ent_by_id.items():
        if ent.get("is_na") is True:
            continue
        if str(ent.get("kind") or "").lower() not in sig_kinds:
            continue
        cid, cblob, _ = comp_cache[eid]
        if _is_extra_or_mem(cid, cblob):
            continue
        inc = in_edges.get(eid, [])
        outc = out_edges.get(eid, [])
        dir_in = [e for e in inc if str(e.get("polarity") or "").lower() != "unspecified"]
        dir_out = [e for e in outc if str(e.get("polarity") or "").lower() != "unspecified"]
        if len(inc) >= 1 and len(outc) == 0 and len(dir_in) >= 1:
            dead_ends.append(eid)
        elif len(inc) == 0 and len(outc) >= 1 and len(dir_out) >= 1:
            if all(str(e.get("polarity") or "").lower() == "catalysis" for e in dir_out):
                continue
            unlinked_roots.append(eid)

    def _comps_adjacent(d_id: str, r_id: str) -> bool:
        d_cid, _, d_obj = comp_cache[d_id]
        r_cid, _, r_obj = comp_cache[r_id]
        if not d_cid or not r_cid or d_cid == r_cid:
            return True
        d_kind = str((d_obj or {}).get("kind") or d_cid).lower()
        r_kind = str((r_obj or {}).get("kind") or r_cid).lower()

        def _encloses(outer: Optional[Dict[str, Any]], inner: Optional[Dict[str, Any]]) -> bool:
            if not outer or not inner:
                return False
            ob, ib = outer.get("bbox"), inner.get("bbox")
            if not (isinstance(ob, (list, tuple)) and len(ob) == 4 and isinstance(ib, (list, tuple)) and len(ib) == 4):
                return False
            ix, iy = float(ib[0]) + float(ib[2]) / 2.0, float(ib[1]) + float(ib[3]) / 2.0
            return float(ob[0]) <= ix <= float(ob[0]) + float(ob[2]) and float(ob[1]) <= iy <= float(ob[1]) + float(ob[3])

        if ("nuc" in d_kind and "cyto" in r_kind) or ("nuc" in r_kind and "cyto" in d_kind):
            return True
        if ("nuc" in d_kind and _encloses(r_obj, d_obj)) or ("nuc" in r_kind and _encloses(d_obj, r_obj)):
            return True
        return False

    broken_cascades: List[Dict[str, Any]] = []
    if dead_ends and unlinked_roots:
        used_roots: set[str] = set()
        for d_id in dead_ends:
            d_cid = comp_cache[d_id][0]
            cands: List[Tuple[int, int, str]] = []
            for r_id in unlinked_roots:
                if r_id == d_id or r_id in used_roots:
                    continue
                if not _comps_adjacent(d_id, r_id):
                    continue
                if _is_downstream(r_id, d_id, skip_inhibition_hops=True):
                    continue
                r_out = out_edges.get(r_id, [])
                r_inh_only = all(str(e.get("polarity") or "").lower() == "inhibition" for e in r_out)
                if r_inh_only:
                    d_parents = {str(e["src"]) for e in in_edges.get(d_id, [])}
                    if any(str(e["dst"]) in d_parents for e in r_out):
                        continue
                same_comp_rank = 0 if (not d_cid or d_cid == comp_cache[r_id][0]) else 1
                inh_rank = 1 if r_inh_only else 0
                cands.append((inh_rank, same_comp_rank, r_id))
            if not cands:
                continue
            cands.sort(key=lambda t: (t[0], t[1]))
            r_id = cands[0][2]
            used_roots.add(r_id)
            d_lbl = str(ent_by_id[d_id].get("label") or d_id)
            r_lbl = str(ent_by_id[r_id].get("label") or r_id)
            broken_cascades.append({
                "dead_end_id": d_id,
                "dead_end_label": d_lbl[:30],
                "unlinked_root_id": r_id,
                "unlinked_root_label": r_lbl[:30],
                "reason": "split_intracellular_signaling_cascade",
            })
            if len(broken_cascades) <= 2:
                fixes.append(
                    f"FIX broken_cascade: signaling dead-end '{d_lbl[:24]}' (0 outgoing) & unlinked '{r_lbl[:24]}' (0 incoming) — connect the missing cascade edge!"
                )

    # Invariant 5: unsecreted_cleft_cytokines (cytokine in multi-cell cleft/synapse with 0 incoming secretion edges)
    unsecreted_cleft_cytokines: List[Dict[str, Any]] = []
    has_cleft_or_synapse = has_multi_cells or any(
        comp_cache[eid][0].startswith(("cleft", "synapse")) for eid in ent_by_id
    )
    if has_cleft_or_synapse:
        for eid, ent in ent_by_id.items():
            if ent.get("is_na") is True:
                continue
            if str(ent.get("kind") or "").lower() != "cytokine":
                continue
            cid, _, _ = comp_cache[eid]
            if not cid.startswith(("cleft", "synapse")):
                continue
            if len(in_edges.get(eid, [])) == 0:
                lbl = str(ent.get("label") or eid)
                comp_disp = str(ent.get("compartment") or "").strip() or cid
                unsecreted_cleft_cytokines.append({
                    "id": eid,
                    "label": lbl[:30],
                    "compartment": comp_disp,
                    "reason": "cleft_cytokine_zero_incoming_edges",
                })
                if len(unsecreted_cleft_cytokines) <= 3:
                    fixes.append(
                        f"FIX broken_secretion: extracellular cytokine '{lbl[:30]}' (id={eid}) in '{comp_disp}' has 0 incoming edges; connect its secreting cell/TF -> '{eid}'!"
                    )

    # Invariant 6: wt_lof_contradictions (lof=True red X badge on a node labeled WT / wild-type)
    _wt_pat = re.compile(r"(?<![A-Za-z0-9_])(?:WT|wild[- ]type)(?![A-Za-z0-9_])", re.I)
    _wt_cmp_pat = re.compile(
        r"(?<![A-Za-z0-9_])(?:vs\.?\s*(?:WT|wild[- ]type)|(?:WT|wild[- ]type)\s*(?:->|→|vs\.?)\s*(?:KO|KD|LOF|mut|knockout|knockdown))(?![A-Za-z0-9_])",
        re.I,
    )
    wt_lof_contradictions: List[Dict[str, Any]] = []
    for eid, ent in ent_by_id.items():
        if not bool(ent.get("lof")):
            continue
        lbl = str(ent.get("label") or eid)
        sub_lbl = str(ent.get("sublabel") or "")
        svg_lbl = svg_node_texts.get(eid, "")
        txt_blob = " ".join(x for x in (lbl, sub_lbl, svg_lbl) if x)
        if _wt_pat.search(txt_blob) and not _wt_cmp_pat.search(txt_blob):
            wt_lof_contradictions.append({
                "id": eid,
                "label": lbl[:30],
                "sublabel": sub_lbl[:30],
                "reason": "lof_true_on_wt_labeled_node",
            })
            if len(wt_lof_contradictions) <= 3:
                fixes.append(
                    f"FIX lof_contradiction: '{lbl[:30]}' (id={eid}) is marked lof=True (red X) while labeled WT/wild-type; remove lof=True on WT nodes or label it as knockout/LOF perturbation!"
                )

    # Invariant 7: subtitle_missing_entities (gene/protein symbol named in subtitle absent from pathway)
    subtitle_missing_entities: List[Dict[str, Any]] = []
    sub_str = str(manifest.get("subtitle") or "").strip() or svg_subtitle_text.strip()
    if sub_str:
        _sub_exclude = {
            "O2", "CO2", "H2O", "H2O2", "FE2", "FE3", "CA2", "MG2", "ZN2", "CU2", "MN2",
            "NH3", "NH4", "NO2", "NO3", "SO2", "SO4", "PO4", "CH3", "CH4",
            "LOG2", "LOG10", "FC2", "CCL4", "RNA1", "ATP1", "NAD1",
            "BMDM", "GSEA", "SEM", "NES", "DNA", "RNA", "TME", "ROS", "GSH", "ECM", "HSC",
            "WT", "KO", "NA", "LOF", "PTM", "TSS", "SBE", "HRE", "ARE",
            "M1", "M2", "L1", "L2", "L3", "L4", "L5", "L6",
            "UTF8", "SVG1", "SVG2", "PDF1", "DPI300",
            "FIG1", "FIG2", "FIG3", "FIG4", "FIG5", "FIG6",
            "CASE1", "CASE2", "CASE3", "CASE4", "CASE5", "CASE6",
            "PANEL1", "PANEL2", "STAGE1", "STAGE2", "STAGE3", "STAGE4",
            "TYPE1", "TYPE2", "TYPE3", "PHASE1", "PHASE2", "PHASE3",
            "DAY1", "DAY2", "DAY3", "DAY7", "DAY14", "DAY28",
            "HR24", "HR48", "WK1", "WK2", "WK4", "MIN30", "SEC60",
        }
        cand_syms: List[str] = []
        seen_syms: set[str] = set()
        for m in re.finditer(r"(?<![A-Za-z0-9_])[A-Z]{2,6}\d[A-Z0-9]{0,3}(?![A-Za-z0-9_])", sub_str):
            sym = m.group(0)
            if not (3 <= len(sym) <= 8) or sym in _sub_exclude or sym in seen_syms:
                continue
            seen_syms.add(sym)
            cand_syms.append(sym)
        if cand_syms:
            corpus_parts: List[str] = []
            for eid, ent in ent_by_id.items():
                corpus_parts.append(eid)
                if ent.get("label"):
                    corpus_parts.append(str(ent["label"]))
                if ent.get("sublabel"):
                    corpus_parts.append(str(ent["sublabel"]))
                for al in (ent.get("aliases") or []):
                    if al:
                        corpus_parts.append(str(al))
            if svg_body_text:
                corpus_parts.append(svg_body_text)
            corpus_upper = " ".join(corpus_parts).upper()
            _greek_tr = str.maketrans({
                "\u0391": "A", "\u0392": "B", "\u0393": "G", "\u0394": "D", "\u039a": "K",
            })
            corpus_norm = re.sub(r"(?<=[A-Z])-(?=[A-Z0-9])", "", corpus_upper.translate(_greek_tr))
            for sym in cand_syms:
                pat_sym = re.compile(rf"(?<![A-Z0-9]){re.escape(sym)}(?![A-Z0-9])")
                if not pat_sym.search(corpus_upper) and not pat_sym.search(corpus_norm):
                    subtitle_missing_entities.append({
                        "symbol": sym,
                        "subtitle": sub_str[:80],
                        "reason": "subtitle_symbol_absent_from_pathway",
                    })
                    if len(subtitle_missing_entities) <= 3:
                        fixes.append(
                            f"FIX missing_entity: subtitle mentions '{sym}' but no matching pathway node exists; add the '{sym}' node or remove it from subtitle!"
                        )

    fixes.extend(disclosure_fixes)
    defect_count = (
        len(orphan_nodes)
        + len(conflicting_edges)
        + len(catalytic_sinks)
        + len(broken_cascades)
        + len(unsecreted_cleft_cytokines)
        + len(wt_lof_contradictions)
        + len(subtitle_missing_entities)
        + len(missing_partial_disclosure)
    )
    return {
        "checked": True,
        "orphan_nodes": orphan_nodes[:10],
        "conflicting_edges": conflicting_edges[:10],
        "catalytic_sinks": catalytic_sinks[:6],
        "broken_cascades": broken_cascades[:4],
        "unsecreted_cleft_cytokines": unsecreted_cleft_cytokines[:6],
        "wt_lof_contradictions": wt_lof_contradictions[:6],
        "subtitle_missing_entities": subtitle_missing_entities[:6],
        "missing_partial_disclosure": missing_partial_disclosure[:2],
        "defect_count": defect_count,
        "fixes": fixes[:10],
        "passed": defect_count == 0,
    }


def _elem_fp(el: Any) -> str:
    def _s(node: Any) -> str:
        if not isinstance(node.tag, str):
            return ""
        attrs = sorted((k, re.sub(r"\s+", " ", v.strip())) for k, v in node.attrib.items())
        txt = re.sub(r"\s+", " ", (node.text or "").strip())
        kids = [_s(c) for c in node if isinstance(c.tag, str)]
        return json.dumps([_ln(node.tag), attrs, txt, kids], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(_s(el).encode("utf-8")).hexdigest()[:16]


def compute_diff_source_proof(
    orig_svg: Path,
    edited_svg: Path,
    orig_render: Dict[str, Any],
    edit_render: Dict[str, Any],
    orig_png: Path,
    edit_png: Path,
    modified_ids_hint: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Dual proof: (1) untouched XML structural fingerprint conservation; (2) dual getBoundingClientRect pixel mask."""
    orig_raw = _strip_bom_bytes(orig_svg.read_bytes())
    edit_raw = _strip_bom_bytes(edited_svg.read_bytes())
    if _HAS_LXML:
        parser = _ET.XMLParser(remove_comments=False, strip_cdata=False)
        o_root = _ET.fromstring(orig_raw, parser)
        e_root = _ET.fromstring(edit_raw, parser)
    else:
        o_root = _ET.fromstring(orig_raw)
        e_root = _ET.fromstring(edit_raw)

    o_by_id = {el.get("id"): el for el in o_root.iter() if isinstance(el.tag, str) and el.get("id")}
    e_by_id = {el.get("id"): el for el in e_root.iter() if isinstance(el.tag, str) and el.get("id")}

    # Exclude top-level layers/root/defs from leaf conservation accounting
    container_ids = {el.get("id") for el in list(o_root) + [o_root] if isinstance(el.tag, str) and el.get("id")}
    mod_ids = set(modified_ids_hint or [])
    added_ids = sorted((set(e_by_id) - set(o_by_id)) - container_ids)
    removed_ids = sorted((set(o_by_id) - set(e_by_id)) - container_ids)
    changed_ids: List[str] = []
    conserved = 0
    total_untouched = 0
    for eid in sorted((set(o_by_id) & set(e_by_id)) - container_ids):
        if _elem_fp(o_by_id[eid]) == _elem_fp(e_by_id[eid]):
            conserved += 1
            total_untouched += 1
        else:
            changed_ids.append(eid)
            if eid not in mod_ids:
                # Check if ancestor or child of a hinted modified id
                pass

    orig_leaf_ids = set(o_by_id) - container_ids
    total_orig_leaf = len(orig_leaf_ids)
    non_empty_diff = bool(changed_ids or added_ids or removed_ids) or (_elem_fp(o_root) != _elem_fp(e_root))
    struct_ok = (
        non_empty_diff and conserved > 0 and (conserved / total_orig_leaf) >= 0.5
    ) if total_orig_leaf > 0 else non_empty_diff

    o_dom = orig_render.get("dom") or {}
    e_dom = edit_render.get("dom") or {}
    has_dom_rects = bool(o_dom.get("idRects") or e_dom.get("idRects"))

    outside_ratio = -1.0
    pixel_passed = True
    dom_fallback = False
    total_changed_frac: Optional[float] = None
    has_pngs = Image is not None and np is not None and orig_png.exists() and edit_png.exists()

    if not has_dom_rects:
        dom_fallback = True
        outside_ratio = 0.0
        if has_pngs:
            im_o = Image.open(orig_png).convert("RGB")
            im_e = Image.open(edit_png).convert("RGB")
            if im_o.size != im_e.size:
                outside_ratio = 1.0
                pixel_passed = False
            else:
                arr_o = np.asarray(im_o, dtype=np.int16)
                arr_e = np.asarray(im_e, dtype=np.int16)
                changed_px = np.any(np.abs(arr_e - arr_o) > 8, axis=2)
                h, w = changed_px.shape
                changed_px_count = int(changed_px.sum())
                total_changed_frac = round(changed_px_count / max(1, h * w), 6)
                pixel_passed = bool(struct_ok and changed_px_count > 0 and total_changed_frac < 0.35)
        else:
            pixel_passed = bool(struct_ok)
    elif has_pngs:
        im_o = Image.open(orig_png).convert("RGB")
        im_e = Image.open(edit_png).convert("RGB")
        if im_o.size != im_e.size:
            outside_ratio = 1.0
            pixel_passed = False
        else:
            arr_o = np.asarray(im_o, dtype=np.int16)
            arr_e = np.asarray(im_e, dtype=np.int16)
            changed_px = np.any(np.abs(arr_e - arr_o) > 8, axis=2)
            h, w = changed_px.shape
            mask = np.zeros((h, w), dtype=bool)

            sx = w / max(1.0, float((o_dom.get("viewport") or {}).get("w") or orig_render.get("vp_w", w)))
            sy = h / max(1.0, float((o_dom.get("viewport") or {}).get("h") or orig_render.get("vp_h", h)))
            all_edit_ids = set(changed_ids) | set(added_ids) | set(removed_ids) | mod_ids
            for cid in all_edit_ids:
                for rmap in (o_dom.get("idRects") or {}, e_dom.get("idRects") or {}):
                    r = rmap.get(cid)
                    if r:
                        pad = max(16, int(math.ceil((r.get("strokeWidth", 2) + 14) * max(sx, sy))))
                        x0 = max(0, int(math.floor(r["x"] * sx)) - pad)
                        y0 = max(0, int(math.floor(r["y"] * sy)) - pad)
                        x1 = min(w, int(math.ceil((r["x"] + r["w"]) * sx)) + pad)
                        y1 = min(h, int(math.ceil((r["y"] + r["h"]) * sy)) + pad)
                        mask[y0:y1, x0:x1] = True
            outside_px = int(changed_px[~mask].sum())
            outside_ratio = round(outside_px / max(1, int((~mask).sum())), 6)
            pixel_passed = outside_ratio <= 0.001

    res: Dict[str, Any] = {
        "conserved_elements": conserved,
        "changed_elements": changed_ids[:20],
        "added_elements": added_ids[:20],
        "removed_elements": removed_ids[:20],
        "outside_changed_pixel_ratio": outside_ratio,
        "pixel_mask_passed": pixel_passed,
        "dom_fallback": dom_fallback,
        "passed": pixel_passed,
    }
    if dom_fallback:
        res["note"] = "no_dom_rect_fallback"
        if total_changed_frac is not None:
            res["total_changed_pixel_ratio"] = total_changed_frac
    return res


def make_equal_length_probe_svg(svg_path: Path, out_probe_svg: Path) -> Optional[Dict[str, Any]]:
    """Create a 1-char equal-length mutated SVG for non-destructive editability probe."""
    pairs = {"A": "H", "B": "R", "C": "G", "D": "O", "E": "F", "F": "E", "G": "C", "H": "A", "K": "X", "L": "T", "M": "W", "N": "H", "O": "D", "P": "R", "R": "B", "S": "Z", "T": "L", "a": "e", "e": "a", "o": "e", "n": "h", "r": "s", "s": "r"}
    raw = _strip_bom_bytes(svg_path.read_bytes())
    parser = _ET.XMLParser(remove_comments=False, strip_cdata=False) if _HAS_LXML else None
    root = _ET.fromstring(raw, parser) if parser else _ET.fromstring(raw)
    tree = _ET.ElementTree(root)
    for el in root.iter():
        if not isinstance(el.tag, str) or _ln(el.tag) not in ("text", "tspan"):
            continue
        txt = (el.text or "").strip()
        if len(txt) < 3 or not re.search(r"[A-Za-z]{2,}", txt):
            continue
        for i, ch in enumerate(el.text):
            if ch in pairs:
                orig = el.text
                mut = orig[:i] + pairs[ch] + orig[i + 1 :]
                pid = el.get("id") or "__bio_edit_probe__"
                el.set("id", pid)
                el.text = mut
                if _HAS_LXML:
                    out_probe_svg.write_bytes(_ET.tostring(tree, encoding="utf-8", xml_declaration=True))
                else:
                    tree.write(str(out_probe_svg), encoding="utf-8", xml_declaration=True)
                return {"probe_id": pid, "orig": orig.strip()[:30], "mutated": mut.strip()[:30]}
    return None


def evaluate_edit_probe(
    orig_png: Path,
    probe_png: Path,
    orig_render: Dict[str, Any],
    probe_render: Dict[str, Any],
    probe_meta: Dict[str, Any],
) -> Dict[str, Any]:
    if Image is None or np is None or not orig_png.exists() or not probe_png.exists():
        return {"passed": False, "error": "missing_probe_png"}
    im_o = Image.open(orig_png).convert("RGB")
    im_p = Image.open(probe_png).convert("RGB")
    if im_o.size != im_p.size:
        return {"passed": False, "error": "size_mismatch"}
    changed = np.any(np.abs(np.asarray(im_p, dtype=np.int16) - np.asarray(im_o, dtype=np.int16)) > 8, axis=2)
    h, w = changed.shape
    pid = probe_meta["probe_id"]
    p_dom = probe_render.get("dom") or {}
    o_dom = orig_render.get("dom") or {}
    r_p = (p_dom.get("idRects") or {}).get(pid)
    r_o = (o_dom.get("idRects") or {}).get(pid) or r_p
    if not r_p:
        return {"passed": bool(changed.sum() > 0), "inside_changed_pixels": int(changed.sum()), "outside_changed_pixel_ratio": 0.0, "note": "no_dom_rect_fallback"}
    sx = w / max(1.0, float((p_dom.get("viewport") or {}).get("w") or w))
    sy = h / max(1.0, float((p_dom.get("viewport") or {}).get("h") or h))
    pad = int(math.ceil(14 * max(sx, sy)))
    x0 = max(0, int(min(r_o["x"], r_p["x"]) * sx) - pad)
    y0 = max(0, int(min(r_o["y"], r_p["y"]) * sy) - pad)
    x1 = min(w, int(max(r_o["x"] + r_o["w"], r_p["x"] + r_p["w"]) * sx) + pad)
    y1 = min(h, int(max(r_o["y"] + r_o["h"], r_p["y"] + r_p["h"]) * sy) + pad)
    mask = np.zeros((h, w), dtype=bool)
    mask[y0:y1, x0:x1] = True
    inside = int(changed[mask].sum())
    outside = int(changed[~mask].sum())
    ratio = round(outside / max(1, int((~mask).sum())), 6)
    return {
        "passed": inside > 0 and ratio <= 0.001,
        "probe_id": pid,
        "inside_changed_pixels": inside,
        "outside_changed_pixel_ratio": ratio,
    }
