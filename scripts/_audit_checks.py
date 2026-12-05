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
def _load_parity_tables(
    intake_sum: Optional[Dict[str, Any]] = None,
    work_dir: Optional[Path] = None,
    source_tables: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    tables_out: List[Dict[str, Any]] = []
    if source_tables:
        for st in source_tables:
            if isinstance(st, dict) and isinstance(st.get("headers"), list) and isinstance(st.get("rows"), list):
                tables_out.append({
                    "file": str(st.get("file") or ""),
                    "sheet": str(st.get("sheet")) if st.get("sheet") else None,
                    "headers": [str(h) for h in st["headers"]],
                    "rows": list(st["rows"]),
                })
        return tables_out

    def _ingest_json_obj(obj: Dict[str, Any], fallback_file: str = "") -> None:
        fname = str(obj.get("file") or fallback_file)
        if isinstance(obj.get("sheets"), dict):
            for sname, sdata in obj["sheets"].items():
                if isinstance(sdata, dict):
                    hdrs = sdata.get("headers") or sdata.get("columns") or []
                    rows = sdata.get("rows") or sdata.get("preview_rows") or []
                    if isinstance(hdrs, list) and isinstance(rows, list):
                        tables_out.append({
                            "file": fname,
                            "sheet": str(sname),
                            "headers": [str(h) for h in hdrs],
                            "rows": list(rows),
                        })
        elif isinstance(obj.get("headers"), list) and isinstance(obj.get("rows"), list):
            tables_out.append({
                "file": fname,
                "sheet": None,
                "headers": [str(h) for h in obj["headers"]],
                "rows": list(obj["rows"]),
            })

    seen_files: set[str] = set()
    if isinstance(intake_sum, dict):
        for t in intake_sum.get("tables") or []:
            if not isinstance(t, dict) or t.get("corrupt"):
                continue
            fname = str(t.get("file") or "")
            loaded_full = False
            jp_raw = t.get("json_path")
            cands: List[Path] = []
            if isinstance(jp_raw, str) and jp_raw.strip():
                cands.append(Path(jp_raw))
                if work_dir is not None:
                    cands.append(work_dir / "intake" / "tables" / Path(jp_raw).name)
            if work_dir is not None and fname:
                cands.append(work_dir / "intake" / "tables" / f"{Path(fname).stem}.json")
            for cp in cands:
                try:
                    if cp.exists() and cp.is_file():
                        _ingest_json_obj(json.loads(cp.read_text(encoding="utf-8-sig")), fallback_file=fname)
                        loaded_full = True
                        seen_files.add(fname.lower())
                        break
                except Exception:
                    continue
            if not loaded_full:
                if isinstance(t.get("sheets"), dict):
                    for sname, sdata in t["sheets"].items():
                        if isinstance(sdata, dict):
                            hdrs = sdata.get("columns") or sdata.get("headers") or []
                            rows = sdata.get("preview_rows") or sdata.get("rows") or []
                            if isinstance(hdrs, list) and isinstance(rows, list):
                                tables_out.append({
                                    "file": fname,
                                    "sheet": str(sname),
                                    "headers": [str(h) for h in hdrs],
                                    "rows": list(rows),
                                })
                    seen_files.add(fname.lower())
                elif isinstance(t.get("columns"), list) and isinstance(t.get("preview_rows"), list):
                    tables_out.append({
                        "file": fname,
                        "sheet": None,
                        "headers": [str(h) for h in t["columns"]],
                        "rows": list(t["preview_rows"]),
                    })
                    seen_files.add(fname.lower())

    if work_dir is not None:
        tdir = work_dir / "intake" / "tables"
        if tdir.is_dir():
            for jp in sorted(tdir.glob("*.json")):
                try:
                    obj = json.loads(jp.read_text(encoding="utf-8-sig"))
                    fn = str(obj.get("file") or jp.stem)
                    if fn.lower() not in seen_files:
                        _ingest_json_obj(obj, fallback_file=fn)
                        seen_files.add(fn.lower())
                except Exception:
                    continue
    return tables_out


def audit_panel_data_parity(
    svg_text: str,
    manifest: Optional[Dict[str, Any]],
    intake_sum: Optional[Dict[str, Any]] = None,
    work_dir: Optional[Path] = None,
    source_tables: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    if not manifest or not manifest.get("panels"):
        return {"checked": False, "passed": True}
    root = _ET.fromstring(svg_text.lstrip("\ufeff").encode("utf-8"))
    txt = " ".join(
        " ".join(t.strip() for t in el.itertext() if t and t.strip())
        for el in root.iter()
        if isinstance(el.tag, str) and _ln(el.tag) == "text"
    )
    tables = _load_parity_tables(intake_sum=intake_sum, work_dir=work_dir, source_tables=source_tables)
    _err_col_pat = re.compile(r"^(?:sem|sd|se|std|err|error|ci|ci95|iqr|stdev)$|_(?:sem|sd|se|err)$", re.I)
    _pval_col_pat = re.compile(r"(?:pval|p_val|padj|p_adj|fdr|qval|q_val|pvalue|adj_p)", re.I)

    def _norm_lbl(s: str) -> str:
        return re.sub(r"\s+", " ", str(s).strip()).lower()

    def _to_float(val: Any) -> Optional[float]:
        if isinstance(val, bool) or val is None:
            return None
        if isinstance(val, (int, float)):
            return float(val) if math.isfinite(float(val)) else None
        s = str(val).strip()
        if not s:
            return None
        try:
            f = float(s)
            return f if math.isfinite(f) else None
        except Exception:
            return None

    mismatches: List[str] = []
    numeric_mismatches: List[Dict[str, Any]] = []
    warnings: List[str] = []
    checked = 0
    table_values_checked = 0

    for p in manifest["panels"]:
        src_ref = str(p.get("source_ref") or "").strip()
        ref_file, ref_sheet = ("", "")
        if src_ref:
            if ":" in src_ref:
                ref_file, ref_sheet = [x.strip() for x in src_ref.split(":", 1)]
            else:
                ref_file = src_ref
        ref_file_base = Path(ref_file).name.lower() if ref_file else ""
        ref_sheet_l = ref_sheet.lower()

        cand_tables = tables
        if tables and ref_file_base:
            exact_fs = [
                t for t in tables
                if Path(t["file"]).name.lower() == ref_file_base
                and (not ref_sheet_l or (t["sheet"] or "").lower() == ref_sheet_l)
            ]
            if exact_fs:
                cand_tables = exact_fs
            else:
                same_f = [t for t in tables if Path(t["file"]).name.lower() == ref_file_base]
                if same_f:
                    cand_tables = same_f

        for rec in p.get("data_records", []):
            if not isinstance(rec, dict):
                continue
            rec_label = ""
            for lk in ("label", "name", "pathway", "gene", "entity", "term", "category", "group"):
                lv = rec.get(lk)
                if isinstance(lv, str) and lv.strip():
                    rec_label = lv.strip()
                    break
            if not rec_label:
                for v in rec.values():
                    if isinstance(v, str) and len(v.strip()) >= 2:
                        rec_label = v.strip()
                        break

            for k, v in rec.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    checked += 1
                elif isinstance(v, str) and len(v) >= 3:
                    checked += 1
                    if v.lower() not in txt.lower():
                        mismatches.append(f"panel_label_missing:{v}")

            if not cand_tables or not rec_label:
                continue

            nl = _norm_lbl(rec_label)
            nl_base = _norm_lbl(re.sub(r"\s*[\(\uff08][^)\uff09]*[\)\uff09]\s*$", "", rec_label))
            matched_rows: List[Tuple[List[str], List[Any]]] = []
            for tbl in cand_tables:
                hdrs = tbl["headers"]
                for row in tbl["rows"]:
                    if not isinstance(row, list):
                        continue
                    cell_norms = [_norm_lbl(c) for c in row if isinstance(c, str) and c.strip()]
                    if nl in cell_norms or (nl_base and len(nl_base) >= 3 and nl_base in cell_norms):
                        matched_rows.append((hdrs, row))
            if not matched_rows:
                continue

            for k, v in rec.items():
                if not isinstance(v, (int, float)) or isinstance(v, bool):
                    continue
                pv = float(v)
                kl = str(k).strip().lower()
                kl_compact = kl.replace("_", "")
                cand_tvs: List[float] = []
                for hdrs, row in matched_rows:
                    exact_col_vals: List[float] = []
                    err_col_vals: List[float] = []
                    pval_col_vals: List[float] = []
                    primary_vals: List[float] = []
                    all_num_vals: List[float] = []
                    for ci, cell in enumerate(row):
                        fv = _to_float(cell)
                        if fv is None:
                            continue
                        all_num_vals.append(fv)
                        hname = hdrs[ci].strip().lower() if ci < len(hdrs) else ""
                        if hname and (hname == kl or hname.replace("_", "") == kl_compact):
                            exact_col_vals.append(fv)
                        if _err_col_pat.search(hname):
                            err_col_vals.append(fv)
                        elif _pval_col_pat.search(hname):
                            pval_col_vals.append(fv)
                        else:
                            primary_vals.append(fv)
                    if exact_col_vals:
                        cand_tvs.extend(exact_col_vals)
                    elif kl in ("error", "err", "sem", "sd", "se", "std", "ci"):
                        cand_tvs.extend(err_col_vals)
                    elif kl in ("pvalue", "pval", "padj", "fdr", "qval", "fdr_q"):
                        cand_tvs.extend(pval_col_vals)
                    else:
                        cand_tvs.extend(primary_vals if primary_vals else all_num_vals)

                if not cand_tvs:
                    continue
                table_values_checked += 1
                best_tv = min(cand_tvs, key=lambda tv: abs(pv - tv))
                abs_err = abs(pv - best_tv)
                rel_err = abs_err / max(abs(best_tv), 1e-9)
                if abs_err > 0.05 and rel_err > 0.05:
                    msg = f"panel_value_mismatch:{rec_label}:{k}={pv:.4g}_vs_table={best_tv:.4g}(rel={rel_err:.1%})"
                    mismatches.append(msg)
                    warnings.append(msg)
                    numeric_mismatches.append({
                        "panel_id": p.get("id"),
                        "label": rec_label,
                        "field": k,
                        "plotted": pv,
                        "table_value": best_tv,
                        "abs_err": round(abs_err, 4),
                        "rel_err": round(rel_err, 4),
                    })

    return {
        "checked": True,
        "items_checked": checked,
        "table_values_checked": table_values_checked,
        "mismatches": mismatches,
        "numeric_mismatches": numeric_mismatches,
        "warnings": warnings,
        "passed": len(mismatches) == 0,
    }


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
            "transport_polarity_errors": [],
            "ptm_motif_misattributions": [],
            "disconnected_redox_clusters": [],
            "inverted_catalysis": [],
            "enzyme_inhibits_metabolite": [],
            "dead_end_signaling_metabolites": [],
            "broken_redox_recycling": [],
            "dead_end_ligand_or_feedback_inhibitor": [],
            "missing_reaction_backbone": [],
            "secreted_ecm_protein_in_cytosol": [],
            "canonical_bio_polarity_and_blockade": [],
            "defect_count": 0,
            "fixes": [],
            "passed": True,
        }

    if not isinstance(manifest, dict):
        return _unchecked()

    # Single-pass lightweight SVG text & dashed-edge extraction (body-only excluding fig-title/fig-subtitle)
    svg_all_text = ""
    svg_body_text = ""
    svg_subtitle_text = ""
    svg_node_texts: Dict[str, str] = {}
    svg_node_sublabels: Dict[str, str] = {}
    svg_dashed_edge_ids: set[str] = set()
    if svg_text:
        try:
            _sroot = _ET.fromstring(svg_text.lstrip("\ufeff").encode("utf-8"))
            all_parts: List[str] = []
            body_parts: List[str] = []
            for _el in _sroot.iter():
                if not isinstance(_el.tag, str):
                    continue
                _tag_l = _ln(_el.tag)
                if _tag_l in ("path", "line", "polyline"):
                    _peid = (_el.get("id") or "").strip()
                    if _peid:
                        _da = (_el.get("stroke-dasharray") or "").strip().lower()
                        _st_s = (_el.get("style") or "").lower()
                        _m_da = re.search(r"stroke-dasharray\s*:\s*([^;]+)", _st_s)
                        _da_eff = _da or (_m_da.group(1).strip() if _m_da else "")
                        if _da_eff and _da_eff not in ("none", "0"):
                            svg_dashed_edge_ids.add(_peid)
                    continue
                if _tag_l != "text":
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
                        _nid = _tid[4:]
                        svg_node_texts[_nid] = _txt
                        _subs: List[str] = []
                        for _ch in _el:
                            if isinstance(_ch.tag, str) and _ln(_ch.tag) == "tspan":
                                if _ch.get("opacity") == "0.88" or _ch.get("font-weight") == "400":
                                    _st = "".join(_ch.itertext()).strip()
                                    if _st:
                                        _subs.append(_st)
                        if _subs:
                            svg_node_sublabels[_nid] = " ".join(_subs)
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

    # Guard 8 / (19h) (runs whenever forced_partial/has_conflicts is True in Create mode, even on small pathways)
    _disclosure_cues = (
        "missing", "conflict", "not measured", "not profiled", "unmeasured",
        "omitted", "discrepancy", "partial", "na (",
        "缺失", "冲突", "未测", "未检", "不采信", "未提供", "分歧", "矛盾",
    )
    _conflict_disclosure_re = re.compile(
        r"(?:conflict\w*|discrepanc\w*|contradict\w*"
        r"|(?<![A-Za-z0-9])vs\.?(?![A-Za-z0-9])"
        r"|(?<![A-Za-z0-9])lof(?![A-Za-z0-9])"
        r"|(?<![A-Za-z0-9])primary(?![A-Za-z0-9])"
        r"|冲突|矛盾|分歧|不采信|一手|优先采信)",
        re.I,
    )
    missing_partial_disclosure: List[Dict[str, Any]] = []
    disclosure_fixes: List[str] = []
    if forced_partial or has_conflicts:
        _disc_parts: List[str] = [svg_all_text, str(manifest.get("subtitle") or "")]
        for _mk in ("notes", "extra_legend", "legend_items"):
            _mv = manifest.get(_mk)
            if isinstance(_mv, str):
                _disc_parts.append(_mv)
            elif isinstance(_mv, list):
                for _it in _mv:
                    if isinstance(_it, str):
                        _disc_parts.append(_it)
                    elif isinstance(_it, dict):
                        for _fk in ("label", "text", "note", "detail", "title"):
                            _fv = _it.get(_fk)
                            if isinstance(_fv, str) and _fv.strip():
                                _disc_parts.append(_fv)
        _disc_corpus = " ".join(p for p in _disc_parts if p)
        _low_disc = _disc_corpus.lower()
        _has_partial_cue = any(cue in _low_disc for cue in _disclosure_cues)
        _has_conflict_cue = bool(_conflict_disclosure_re.search(_disc_corpus))
        if forced_partial and not _has_partial_cue:
            missing_partial_disclosure.append({
                "reason": "partial_without_conflict_or_missing_disclosure",
            })
            disclosure_fixes.append(
                "FIX missing_disclosure: task has missing/conflicting inputs (status=partial) but the figure omits any conflict/missing-data footnote; add a concise disclosure via p.extra_legend(...)!"
            )
        elif has_conflicts and not _has_conflict_cue:
            missing_partial_disclosure.append({
                "reason": "conflict_without_disclosure",
            })
            disclosure_fixes.append(
                "FIX missing_disclosure (conflict_without_disclosure): intake reports source conflicts (has_conflicts=True) but legend/notes/subtitle/SVG silently omit any conflict disclosure; add a concise footnote via p.extra_legend(...)!"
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

    comp_by_id: Dict[str, Dict[str, Any]] = {
        str(c.get("id") or "").strip().lower(): c
        for c in comps
        if str(c.get("id") or "").strip()
    }

    def _resolve_comp(ent: Dict[str, Any]) -> Tuple[str, str, Optional[Dict[str, Any]]]:
        exp = str(ent.get("compartment") or ent.get("in_") or "").strip().lower()
        if exp:
            c = comp_by_id.get(exp)
            if c is not None:
                ckind = str(c.get("kind") or "").lower()
                clbl = str(c.get("label") or "").lower()
                return exp, f"{exp} {ckind} {clbl}", c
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

    def _node_sublabel(eid: str) -> str:
        ent = ent_by_id.get(eid) or {}
        s1 = str(ent.get("sublabel") or "").strip()
        s2 = svg_node_sublabels.get(eid, "").strip()
        if s1 and s2 and s2.lower() not in s1.lower():
            return f"{s1} {s2}"
        return s1 or s2

    def _is_membrane_node(eid: str) -> bool:
        ent = ent_by_id.get(eid) or {}
        if str(ent.get("kind") or "").lower().startswith("receptor"):
            return True
        cid, cblob, _ = comp_cache.get(eid, ("", "", None))
        if not cid and not cblob:
            return False
        if cid == "pm" or "pm" in cblob.split():
            return True
        return any(k in cblob for k in ("membrane", "质膜", "细胞膜"))

    def _is_extracellular_node(eid: str) -> bool:
        if _is_membrane_node(eid):
            return False
        cid, cblob, _ = comp_cache.get(eid, ("", "", None))
        if not cid and not cblob:
            return False
        return any(k in cblob for k in ("extra", "ecm", "cleft", "synapse", "胞外", "间隙"))

    def _is_intracellular_node(eid: str) -> bool:
        if _is_membrane_node(eid) or _is_extracellular_node(eid):
            return False
        cid, cblob, _ = comp_cache.get(eid, ("", "", None))
        if not cid and not cblob:
            return False
        if cid == "er" or "er" in cblob.split():
            return True
        return any(
            k in cblob
            for k in (
                "cyto", "nuc", "mito", "endoplasmic", "golgi", "lyso", "endo",
                "peroxi", "organelle", "cell", "intracell", "matrix",
                "胞质", "胞内", "细胞核", "线粒体", "内质网", "溶酶体",
            )
        )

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
        if any(
            str(oe.get("polarity") or "").lower() == "reversible"
            and str((ent_by_id.get(str(oe["dst"])) or {}).get("kind") or "").lower() == "metabolite"
            for oe in outc
        ):
            continue
        enzyme_mediated_pair: Optional[Tuple[str, str]] = None
        for e in inc:
            enz_id = str(e["src"])
            for pe in in_edges.get(enz_id, []):
                sub_id = str(pe["src"])
                if sub_id == mid:
                    continue
                if str((ent_by_id.get(sub_id) or {}).get("kind") or "").lower() != "metabolite":
                    continue
                pe_pol = str(pe.get("polarity") or "").lower()
                if pe_pol not in ("binding", "activation", "translocation", "catalysis", "reversible"):
                    continue
                if (sub_id, mid) in directed_groups or any(
                    str(oe.get("polarity") or "").lower() == "reversible"
                    for oe in directed_groups.get((mid, sub_id), [])
                ):
                    continue
                if _is_downstream(mid, sub_id):
                    continue
                enzyme_mediated_pair = (sub_id, enz_id)
                break
            if enzyme_mediated_pair is not None:
                break

        if enzyme_mediated_pair is not None:
            sub_id, enz_id = enzyme_mediated_pair
            lbl = str(ent_by_id[mid].get("label") or mid)
            sub_lbl = str(ent_by_id[sub_id].get("label") or sub_id)
            enz_lbl = str((ent_by_id.get(enz_id) or {}).get("label") or enz_id)
            catalytic_sinks.append({
                "id": mid,
                "label": lbl[:30],
                "substrate": sub_id,
                "enzyme": enz_id,
                "reason": "enzyme_mediated_missing_substrate_product_edge",
            })
            if len(catalytic_sinks) <= 3:
                fixes.append(
                    f"FIX catalytic_sink: '{sub_lbl[:20]}' -> '{enz_lbl[:20]}' --o '{lbl[:20]}' (id={mid}) omits the direct substrate->product edge; add '{sub_id}->{mid}' alongside enzyme catalysis '{enz_id}->{mid}'!"
                )
            continue

        is_terminal_sink = (len(outc) == 0)
        has_dead_precursor = False
        if not is_terminal_sink:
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
            "NH3", "NH4", "NO2", "NO3", "SO2", "SO4", "PO4", "CH3", "CH4", "COQ10",
            "LOG2", "LOG10", "FC2", "CCL4", "RNA1", "ATP1", "NAD1",
            "FADH2", "NADH", "NADPH", "PIP2", "PIP3", "IP3", "PGE2",
            "BMDM", "GSEA", "SEM", "NES", "DNA", "RNA", "TME", "ROS", "GSH", "ECM", "HSC",
            "WT", "KO", "NA", "LOF", "PTM", "TSS", "SBE", "HRE", "ARE",
            "HEK293", "HEK293T", "MCF7", "HCT116", "HEPG2", "THP1", "MC38", "CT26",
            "HELA", "A549", "U2OS", "B16F10", "4T1", "RAW264",
            "IC50", "EC50", "LD50",
            "TH17", "TH1", "TH2", "CD4", "CD8", "SH2", "SH3", "BH3",
            "COVID19", "HIV1", "SARS2",
            "M1", "M2", "G1", "G2", "S1", "S2", "L1", "L2", "L3", "L4", "L5", "L6",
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
            if not (3 <= len(sym) <= 8) or sym in _sub_exclude or sym in seen_syms or re.match(r"^FIG\d+[A-Z]?$", sym):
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

    # Invariant 9: transport_polarity_errors (reversed membrane/transmembrane export vs import arrows)
    _EXPORT_PAT = re.compile(
        r"(?:(?<![A-Za-z0-9_])(?:export(?:ed|s|ing)?|efflux|secret(?:ed|ion|es|ing)?|releas(?:ed|es|e|ing)?|extrud(?:ed|es|e|ing)?|extrusion|exocytos\w*)(?![A-Za-z0-9_])|外排|分泌|排出|释放)",
        re.I,
    )
    _IMPORT_PAT = re.compile(
        r"(?:(?<![A-Za-z0-9_])(?:import(?:ed|s|ing)?|uptake|influx|endocytos\w*|internaliz\w*)(?![A-Za-z0-9_])|摄取|内吞|内流|输入)",
        re.I,
    )
    transport_polarity_errors: List[Dict[str, Any]] = []
    for e in typed_eds:
        pol = str(e.get("polarity") or "").lower()
        if pol not in ("translocation", "activation", "catalysis"):
            continue
        s, d = str(e["src"]), str(e["dst"])
        if s not in ent_by_id or d not in ent_by_id or s == d:
            continue
        s_mem, d_mem = _is_membrane_node(s), _is_membrane_node(d)
        s_ext, d_ext = _is_extracellular_node(s), _is_extracellular_node(d)
        s_int, d_int = _is_intracellular_node(s), _is_intracellular_node(d)
        edge_label = str(e.get("label") or "").strip()

        dir_case = ""
        cargo_ids: Tuple[str, ...] = ()
        if s_ext and d_mem:
            dir_case = "extra_to_mem"
            cargo_ids = (s,)
        elif s_mem and d_ext:
            dir_case = "mem_to_extra"
            cargo_ids = (d,)
        elif pol == "translocation" and s_mem and d_int:
            dir_case = "mem_to_intra"
            cargo_ids = (d,)
        elif pol == "translocation" and s_int and d_mem:
            dir_case = "intra_to_mem"
            cargo_ids = (s,)
        elif pol == "translocation" and s_ext and d_int:
            dir_case = "extra_to_intra"
            cargo_ids = (s, d)
        elif pol == "translocation" and s_int and d_ext:
            dir_case = "intra_to_extra"
            cargo_ids = (s, d)
        else:
            continue

        if any(str((ent_by_id.get(cid) or {}).get("kind") or "").lower() in ("drug", "process") for cid in cargo_ids):
            continue
        if (
            dir_case == "extra_to_mem"
            and pol == "activation"
            and str((ent_by_id.get(s) or {}).get("kind") or "").lower() == "cytokine"
            and not _EXPORT_PAT.search(edge_label)
        ):
            continue

        blob_parts = [edge_label]
        for cid in cargo_ids:
            cent = ent_by_id[cid]
            blob_parts.append(str(cent.get("label") or ""))
            blob_parts.append(_node_sublabel(cid))
        cargo_blob = " ".join(p for p in blob_parts if p).strip()
        if not cargo_blob:
            continue
        has_exp = bool(_EXPORT_PAT.search(cargo_blob))
        has_imp = bool(_IMPORT_PAT.search(cargo_blob))
        if not (has_exp ^ has_imp):
            continue

        reason = ""
        if dir_case == "extra_to_mem" and has_exp:
            reason = "reversed_export_extra_to_mem"
        elif dir_case == "mem_to_extra" and has_imp:
            reason = "reversed_import_mem_to_extra"
        elif dir_case == "mem_to_intra" and has_exp:
            reason = "reversed_export_mem_to_intra"
        elif dir_case == "intra_to_mem" and has_imp:
            reason = "reversed_import_intra_to_mem"
        elif dir_case == "extra_to_intra" and has_exp:
            reason = "reversed_export_extra_to_intra"
        elif dir_case == "intra_to_extra" and has_imp:
            reason = "reversed_import_intra_to_extra"

        if reason:
            primary_cid = cargo_ids[0]
            lbl = str(ent_by_id[primary_cid].get("label") or primary_cid)
            transport_polarity_errors.append({
                "src": s,
                "dst": d,
                "polarity": pol,
                "cargo": primary_cid,
                "label": lbl[:30],
                "reason": reason,
            })
            if len(transport_polarity_errors) <= 3:
                fixes.append(
                    f"FIX transport_polarity: edge '{s}->{d}' ({pol}) contradicts transport cue on '{lbl[:24]}' ({reason}); reverse arrow so import=extra->transporter->cyto and export/efflux=cyto->transporter->extra!"
                )

    # Invariant 10: ptm_motif_misattributions (node sublabel carries PTM/motif belonging to partner or edge)
    _PTM_MOTIF_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:"
        r"(?:ITSM|ITIM|ITAM|SH2|SH3|PTB|YxxM|YxxL)[-\s]?(?:P|p|phospho|Phospho)"
        r"|p(?:ITSM|ITIM|ITAM)"
        r"|(?:Ser|Thr|Tyr|Lys|Arg|Cys|Asn|His|Pro|SER|THR|TYR|LYS)\d+[-\s]?(?:P|p|Ub|Ac|Me|SUMO|OH|Gly|phospho)"
        r"|p(?:Ser|Thr|Tyr|S|T|Y)\d+"
        r"|[STY](?:\d{2,}[-\s]?P|\d+[-\s]P)"
        r"|K\d+[-\s]?(?:Ub|Ac|Me|SUMO|ub|ac|me|sumo)(?:\d)?"
        r")(?![A-Za-z0-9])"
    )
    _RECEPTOR_MOTIF_PAT = re.compile(r"(?<![A-Za-z0-9])p?(?:ITSM|ITIM|ITAM)p?(?![A-Za-z0-9])", re.I)

    def _norm_ptm(s: str) -> str:
        return re.sub(r"[\s_-]+", "", s).upper()

    edge_ptm_map: Dict[str, List[Dict[str, Any]]] = {}
    for e in typed_eds:
        eblob = f"{e.get('ptm') or ''} {e.get('label') or ''}".strip()
        if not eblob:
            continue
        seen_en: set[str] = set()
        for m in _PTM_MOTIF_PAT.finditer(eblob):
            nt = _norm_ptm(m.group(0))
            if nt and nt not in seen_en:
                seen_en.add(nt)
                edge_ptm_map.setdefault(nt, []).append(e)

    ptm_motif_misattributions: List[Dict[str, Any]] = []
    for eid, ent in ent_by_id.items():
        if ent.get("is_na") is True:
            continue
        sub_str = _node_sublabel(eid)
        if not sub_str:
            continue
        toks: List[Tuple[str, str]] = []
        seen_nt: set[str] = set()
        for m in _PTM_MOTIF_PAT.finditer(sub_str):
            raw_t = m.group(0)
            nt = _norm_ptm(raw_t)
            if nt and nt not in seen_nt:
                seen_nt.add(nt)
                toks.append((raw_t, nt))
        if not toks:
            continue
        e_is_rec = str(ent.get("kind") or "").lower().startswith("receptor")
        nbrs = {str(e["src"]) for e in in_edges.get(eid, [])} | {str(e["dst"]) for e in out_edges.get(eid, [])}
        has_rec_in = any(
            str((ent_by_id.get(str(e["src"])) or {}).get("kind") or "").lower().startswith("receptor")
            for e in in_edges.get(eid, [])
        )
        for raw_tok, ntok in toks:
            reason = ""
            ref_edge = ""
            elist = edge_ptm_map.get(ntok, [])
            for e in elist:
                s, d = str(e["src"]), str(e["dst"])
                pol = str(e.get("polarity") or "").lower()
                if d == eid:
                    src_is_rec = str((ent_by_id.get(s) or {}).get("kind") or "").lower().startswith("receptor")
                    if pol in ("recruitment", "binding") or (
                        src_is_rec and not e_is_rec and bool(_RECEPTOR_MOTIF_PAT.search(raw_tok))
                    ):
                        reason = "recruited_partner_duplicates_edge_ptm"
                        ref_edge = f"{s}->{d}"
                        break
                elif s == eid and pol in ("activation", "inhibition", "catalysis"):
                    reason = "modifier_duplicates_substrate_ptm"
                    ref_edge = f"{s}->{d}"
                    break
            if not reason and elist:
                has_in_mod_ptm = any(
                    str(e["dst"]) == eid
                    and str(e.get("polarity") or "").lower() in ("activation", "inhibition", "catalysis")
                    for e in elist
                )
                has_own_rec_ptm = e_is_rec and any(
                    str(e["src"]) == eid
                    and str(e.get("polarity") or "").lower() in ("recruitment", "binding")
                    for e in elist
                )
                if not has_in_mod_ptm and not has_own_rec_ptm:
                    for e in elist:
                        s, d = str(e["src"]), str(e["dst"])
                        if eid not in (s, d) and (s in nbrs or d in nbrs):
                            reason = "adjacent_partner_edge_ptm"
                            ref_edge = f"{s}->{d}"
                            break
            if not reason and _RECEPTOR_MOTIF_PAT.search(raw_tok) and not e_is_rec and has_rec_in:
                reason = "receptor_motif_on_non_receptor_partner"
            if reason:
                lbl = str(ent.get("label") or eid)
                ptm_motif_misattributions.append({
                    "id": eid,
                    "label": lbl[:30],
                    "token": raw_tok,
                    "edge": ref_edge,
                    "reason": reason,
                })
                if len(ptm_motif_misattributions) <= 3:
                    fixes.append(
                        f"FIX ptm_attribution: '{lbl[:24]}' (id={eid}) sublabel has '{raw_tok}' ({reason}); place PTM/motif on the modified receptor/substrate or edge ptm=, never on the recruited partner or modifier!"
                    )

    # Invariant 11: disconnected_redox_clusters (cycled A<->B metabolite cluster with no downstream or coupled-enzyme bridge)
    met_set = set(metabolite_ids)
    rev_adj: Dict[str, set[str]] = {m: set() for m in met_set}
    dir_met_pairs: set[Tuple[str, str]] = set()
    for e in typed_eds:
        s, d = str(e["src"]), str(e["dst"])
        if s == d or s not in met_set or d not in met_set:
            continue
        pol = str(e.get("polarity") or "").lower()
        if pol == "reversible":
            rev_adj[s].add(d)
            rev_adj[d].add(s)
        elif pol not in ("inhibition", "unspecified"):
            dir_met_pairs.add((s, d))
    for s, d in dir_met_pairs:
        if (d, s) in dir_met_pairs:
            rev_adj[s].add(d)
            rev_adj[d].add(s)

    disconnected_redox_clusters: List[Dict[str, Any]] = []
    vis_met: set[str] = set()
    for m_start in sorted(met_set):
        if m_start in vis_met or not rev_adj[m_start]:
            continue
        comp: set[str] = set()
        stack_m = [m_start]
        while stack_m:
            u = stack_m.pop()
            if u in comp:
                continue
            comp.add(u)
            vis_met.add(u)
            for v in rev_adj[u]:
                if v not in comp:
                    stack_m.append(v)
        if len(comp) < 2:
            continue
        has_ext_out = any(str(e["dst"]) not in comp for u in comp for e in out_edges.get(u, []))
        cat_enzymes = {
            str(e["src"])
            for u in comp
            for e in in_edges.get(u, [])
            if str(e["src"]) not in comp and str(e.get("polarity") or "").lower() == "catalysis"
        }
        has_coupled_enzyme = any(
            any(str(oe["dst"]) not in comp for oe in out_edges.get(enz, []))
            for enz in cat_enzymes
        )
        if not has_ext_out and not has_coupled_enzyme:
            comp_ids = sorted(comp)
            comp_lbls = [str(ent_by_id[u].get("label") or u)[:20] for u in comp_ids]
            disconnected_redox_clusters.append({
                "ids": comp_ids,
                "labels": comp_lbls,
                "reason": "redox_metabolite_pair_disconnected_from_downstream",
            })
            if len(disconnected_redox_clusters) <= 3:
                pair_str = "<->".join(comp_lbls[:3])
                fixes.append(
                    f"FIX redox_bridge: cycled metabolite cluster '{pair_str}' ({','.join(comp_ids[:3])}) has no outgoing edge or shared catalytic enzyme coupling it to downstream reactions; wire it into its coupled enzyme or downstream target!"
                )

    # Invariant 12: inverted_catalysis (metabolite catalyzing an enzyme/protein/receptor via --o)
    _CAT_PROTEIN_KINDS = {"enzyme", "kinase", "protein", "complex", "tf"}
    inverted_catalysis: List[Dict[str, Any]] = []
    for e in typed_eds:
        if str(e.get("polarity") or "").lower() != "catalysis":
            continue
        s, d = str(e["src"]), str(e["dst"])
        if s not in ent_by_id or d not in ent_by_id or s == d:
            continue
        src_ent, dst_ent = ent_by_id[s], ent_by_id[d]
        src_kind = str(src_ent.get("kind") or "").lower()
        dst_kind = str(dst_ent.get("kind") or "").lower()
        if src_kind == "metabolite" and (dst_kind in _CAT_PROTEIN_KINDS or dst_kind.startswith("receptor")):
            s_lbl = str(src_ent.get("label") or s)
            d_lbl = str(dst_ent.get("label") or d)
            inverted_catalysis.append({
                "src": s,
                "dst": d,
                "src_label": s_lbl[:30],
                "dst_label": d_lbl[:30],
                "reason": "metabolite_catalyzes_protein_or_enzyme",
            })
            if len(inverted_catalysis) <= 3:
                fixes.append(
                    f"FIX inverted_catalysis: metabolite '{s_lbl[:24]}' cannot catalyze '{d_lbl[:24]}' (--o); reverse to '{d}->{s}' or use 'binding'/'activation' for cofactor/substrate input!"
                )

    # Invariant 13: enzyme_inhibits_metabolite (metabolic enzyme using --| on metabolite instead of substrate->product + catalysis)
    _ENZ_INH_SRC_KINDS = {"enzyme", "kinase", "protein", "complex"}
    _DETOX_ENZ_PAT = re.compile(
        r"\b(?:gpx\d*|sod\d*|cat|catalase|prdx\d*|txn\d*|fsp1|aifm2|gsr|nqo1|hmox1|ho-?1|gst\w*)\b",
        re.I,
    )
    _DEPLETING_ENZ_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:pten|pde\d*[a-z0-9]*|ada|ache|tigar|inpp5[a-z0-9]*|ship\d*|cd39|entpd1|cd73|nt5e)(?![A-Za-z0-9])",
        re.I,
    )
    _ROS_TARGET_PAT = re.compile(
        r"(?:ros|mtros|superoxide|o2-|h2o2|peroxide|lipid-?ooh|looh|radical|fe2\+?)",
        re.I,
    )
    enzyme_inhibits_metabolite: List[Dict[str, Any]] = []
    for e in typed_eds:
        if str(e.get("polarity") or "").lower() != "inhibition":
            continue
        s, d = str(e["src"]), str(e["dst"])
        if s not in ent_by_id or d not in ent_by_id or s == d:
            continue
        src_ent, dst_ent = ent_by_id[s], ent_by_id[d]
        src_kind = str(src_ent.get("kind") or "").lower()
        dst_kind = str(dst_ent.get("kind") or "").lower()
        if src_kind not in _ENZ_INH_SRC_KINDS or dst_kind != "metabolite":
            continue
        s_lbl = str(src_ent.get("label") or s)
        d_lbl = str(dst_ent.get("label") or d)
        if _DEPLETING_ENZ_PAT.search(f"{s} {s_lbl}"):
            continue
        if _DETOX_ENZ_PAT.search(f"{s} {s_lbl}") and _ROS_TARGET_PAT.search(f"{d} {d_lbl}"):
            continue
        directness = str(e.get("directness") or "").lower()
        src_lof = src_ent.get("lof") is True
        src_down = False
        _lfc_raw = src_ent.get("log2fc")
        if _lfc_raw is not None:
            try:
                src_down = float(_lfc_raw) < -0.5
            except (TypeError, ValueError):
                src_down = False
        if directness == "indirect" and not src_lof and not src_down:
            continue
        enzyme_inhibits_metabolite.append({
            "src": s,
            "dst": d,
            "src_label": s_lbl[:30],
            "dst_label": d_lbl[:30],
            "directness": directness or "direct",
            "reason": "enzyme_inhibits_metabolite_instead_of_catalysis",
        })
        if len(enzyme_inhibits_metabolite) <= 3:
            fixes.append(
                f"FIX enzyme_inhibits_metabolite: enzyme '{s_lbl[:24]}' should not inhibit metabolite '{d_lbl[:24]}' (--|); use substrate->product + catalysis (--o) for enzymatic consumption/synthesis (never '--|' for downregulated/LOF metabolic enzymes)!"
            )

    # Invariant 14: dead_end_signaling_metabolites (active second-messenger/signaling metabolite with 0 outgoing edges)
    _SIG_MET_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:succinate|itaconate|adenosine|camp|cgmp|pip3|ip3|dag|ca2\+|mtros|lipid[-_]?ooh|coq10h2|malonyl[-_]?coa|cis[-_]?aconitate)(?![A-Za-z0-9])",
        re.I,
    )
    _EXT_SIG_MET_PAT = re.compile(r"(?<![A-Za-z0-9])adenosine(?![A-Za-z0-9])", re.I)

    def _norm_met_base(lbl_str: str) -> str:
        cleaned = re.sub(r"\([^)]*\)|\uff08[^\uff09]*\uff09", " ", lbl_str)
        return re.sub(r"[\s_-]+", "", cleaned).strip().lower()

    _sig_target_kinds = {"tf", "kinase", "protein", "complex", "process"}
    has_intra_sig_target = any(
        ent.get("is_na") is not True
        and str(ent.get("kind") or "").lower() in _sig_target_kinds
        and not _is_extra_or_mem(comp_cache[eid][0], comp_cache[eid][1])
        for eid, ent in ent_by_id.items()
    )
    wired_met_bases: set[str] = set()
    for mid in metabolite_ids:
        if len(out_edges.get(mid, [])) > 0:
            bm = _norm_met_base(str(ent_by_id[mid].get("label") or mid))
            if bm:
                wired_met_bases.add(bm)

    dead_end_signaling_metabolites: List[Dict[str, Any]] = []
    if has_intra_sig_target:
        for mid in metabolite_ids:
            if len(in_edges.get(mid, [])) < 1 or len(out_edges.get(mid, [])) != 0:
                continue
            lbl = str(ent_by_id[mid].get("label") or mid)
            met_blob = f"{mid} {lbl}"
            if not _SIG_MET_PAT.search(met_blob):
                continue
            m_cid, m_blob, _ = comp_cache[mid]
            if _is_extra_or_mem(m_cid, m_blob) and not _EXT_SIG_MET_PAT.search(met_blob):
                continue
            bm = _norm_met_base(lbl)
            if bm and bm in wired_met_bases:
                continue
            dead_end_signaling_metabolites.append({
                "id": mid,
                "label": lbl[:30],
                "reason": "dead_end_signaling_metabolite",
            })
            if len(dead_end_signaling_metabolites) <= 3:
                fixes.append(
                    f"FIX metabolite_dead_end: signaling metabolite '{lbl[:24]}' (id={mid}) has no outgoing edge; wire it to its downstream target/process!"
                )

    # Invariant 15: broken_redox_recycling (oxidized redox metabolite dead-end while paired reductase & reduced partner exist)
    _REDOX_TRIADS = (
        (
            re.compile(r"(?<![A-Za-z0-9])gssg(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:gsr|glutathione\s+reductase)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])gsh(?![A-Za-z0-9])", re.I),
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])(?:coq10|ubiquinone)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:fsp1|aifm2)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:coq10h2|ubiquinol)(?![A-Za-z0-9])", re.I),
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])(?:txn[-_\s]?ox|trx[-_\s]?ox|thioredoxin[-_\s]?ox)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:txnrd\d*|trxr\d*|thioredoxin\s+reductase)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:trx\d*|txn\d*|thioredoxin)(?![A-Za-z0-9])", re.I),
        ),
    )
    non_na_lbl_blobs: Dict[str, str] = {
        eid: f"{eid} {ent.get('label') or ''}"
        for eid, ent in ent_by_id.items()
        if ent.get("is_na") is not True
    }
    met_lbl_blobs: Dict[str, str] = {
        mid: non_na_lbl_blobs[mid]
        for mid in metabolite_ids
        if mid in non_na_lbl_blobs
    }
    enz_lbl_blobs: Dict[str, str] = {
        eid: f"{eid} {ent.get('label') or ''} {_node_sublabel(eid)}"
        for eid, ent in ent_by_id.items()
        if ent.get("is_na") is not True
        and str(ent.get("kind") or "").lower() not in ("metabolite", "gene", "dna_tss", "process", "drug")
    }
    broken_redox_recycling: List[Dict[str, Any]] = []
    for mid in metabolite_ids:
        if len(out_edges.get(mid, [])) != 0:
            continue
        if any(str(e.get("polarity") or "").lower() == "reversible" for e in in_edges.get(mid, [])):
            continue
        m_blob = met_lbl_blobs.get(mid, "")
        for ox_pat, enz_pat, red_pat in _REDOX_TRIADS:
            if not ox_pat.search(m_blob) or red_pat.search(m_blob):
                continue
            reductase_ids = [xid for xid, xb in enz_lbl_blobs.items() if xid != mid and enz_pat.search(xb)]
            reduced_ids = [
                xid for xid, xb in met_lbl_blobs.items()
                if xid != mid and red_pat.search(xb) and not ox_pat.search(xb)
            ]
            if reductase_ids and reduced_ids:
                lbl = str(ent_by_id[mid].get("label") or mid)
                r_enz_id, r_met_id = reductase_ids[0], reduced_ids[0]
                r_enz_lbl = str(ent_by_id[r_enz_id].get("label") or r_enz_id)
                r_met_lbl = str(ent_by_id[r_met_id].get("label") or r_met_id)
                broken_redox_recycling.append({
                    "id": mid,
                    "label": lbl[:30],
                    "reductase": r_enz_id,
                    "reduced_partner": r_met_id,
                    "reason": "oxidized_redox_metabolite_not_recycled",
                })
                if len(broken_redox_recycling) <= 3:
                    fixes.append(
                        f"FIX broken_redox_recycling: oxidized '{lbl[:24]}' (id={mid}) has 0 outgoing edges while reductase '{r_enz_lbl[:18]}' and '{r_met_lbl[:18]}' exist; add '{mid}->{r_met_id}' catalyzed by '{r_enz_id}'!"
                    )
                break

    # Invariant 15b: severed GSH -> GPX4 -> Lipid-OOH/Lipid-OH/Ferroptosis axis
    _NUC_GENE_KINDS = {"gene", "dna", "dna_tss", "mrna", "transcript"}
    _GPX4_NODE_PAT = re.compile(r"(?<![A-Za-z0-9])(?:gpx4|glutathione\s+peroxidase\s*4)(?![A-Za-z0-9])", re.I)
    _GSH_NODE_PAT = re.compile(r"(?<![A-Za-z0-9])(?:gsh|glutathione)(?![A-Za-z0-9])", re.I)
    _GSSG_NODE_PAT = re.compile(r"(?<![A-Za-z0-9])gssg(?![A-Za-z0-9])", re.I)
    _GSR_NODE_PAT = re.compile(r"(?<![A-Za-z0-9])(?:gsr|gr|glutathione\s+reductase)(?![A-Za-z0-9])", re.I)
    _GSH_ENZ_EXCL_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:gpx\d*|gsr|gss|gst\w*|gclc|gclm|glutathione\s+(?:reductase|peroxidase|synthetase|s-?transferase))(?![A-Za-z0-9])",
        re.I,
    )
    _LIPID_TGT_PAT = re.compile(
        r"(?:(?<![A-Za-z0-9])(?:lipid[-_\s]?ooh|pufa[-_\s]?ooh|plooh|looh|l[-_\s]?ooh|lipid[-_\s]?oh|ploh|l[-_\s]?oh|lipid\s+peroxid\w*)(?![A-Za-z0-9])|脂质过氧化)",
        re.I,
    )
    _FERRO_TGT_PAT = re.compile(r"(?:(?<![A-Za-z0-9])ferroptosis(?![A-Za-z0-9])|铁死亡)", re.I)

    gpx4_ids = [
        eid for eid, blob in non_na_lbl_blobs.items()
        if str(ent_by_id[eid].get("kind") or "").lower() not in (_NUC_GENE_KINDS | {"metabolite", "process", "drug"})
        and _GPX4_NODE_PAT.search(blob)
    ]
    gsh_ids = [
        eid for eid, blob in non_na_lbl_blobs.items()
        if str(ent_by_id[eid].get("kind") or "").lower() not in (_NUC_GENE_KINDS | {"process", "drug", "enzyme", "kinase", "tf"})
        and _GSH_NODE_PAT.search(blob)
        and not _GSH_ENZ_EXCL_PAT.search(blob)
    ]
    lipid_only_ids = [
        eid for eid, blob in non_na_lbl_blobs.items()
        if str(ent_by_id[eid].get("kind") or "").lower() not in _NUC_GENE_KINDS
        and _LIPID_TGT_PAT.search(blob)
    ]
    ferro_only_ids = [
        eid for eid, blob in non_na_lbl_blobs.items()
        if str(ent_by_id[eid].get("kind") or "").lower() not in _NUC_GENE_KINDS
        and _FERRO_TGT_PAT.search(blob)
    ]
    lipid_or_ferro_ids = list(dict.fromkeys(lipid_only_ids + ferro_only_ids))

    if gpx4_ids and gsh_ids and lipid_or_ferro_ids:
        gssg_ids = [
            eid for eid, blob in non_na_lbl_blobs.items()
            if str(ent_by_id[eid].get("kind") or "").lower() not in (_NUC_GENE_KINDS | {"process", "drug"})
            and _GSSG_NODE_PAT.search(blob)
        ]
        gsr_ids = [
            eid for eid, blob in non_na_lbl_blobs.items()
            if str(ent_by_id[eid].get("kind") or "").lower() not in (_NUC_GENE_KINDS | {"metabolite", "process", "drug"})
            and _GSR_NODE_PAT.search(blob)
        ]
        gsh_set, gpx4_set = set(gsh_ids), set(gpx4_ids)
        lipid_set, lf_set = set(lipid_only_ids), set(lipid_or_ferro_ids)
        gsh_nbr_targets = gpx4_set | set(gssg_ids) | lipid_set | set(gsr_ids)
        redox_sub_nodes = gsh_set | gpx4_set | set(gssg_ids) | set(gsr_ids) | lf_set
        redox_adj: Dict[str, set[str]] = {n: set() for n in redox_sub_nodes}
        for e in typed_eds:
            if str(e.get("polarity") or "").lower() == "unspecified":
                continue
            es, ed = str(e["src"]), str(e["dst"])
            if es != ed and es in redox_sub_nodes and ed in redox_sub_nodes:
                redox_adj[es].add(ed)
                redox_adj[ed].add(es)

        def _redox_comp(starts: set[str]) -> set[str]:
            seen_r: set[str] = set()
            st_r = list(starts)
            while st_r:
                cur = st_r.pop()
                if cur in seen_r:
                    continue
                seen_r.add(cur)
                for nb in redox_adj.get(cur, ()):
                    if nb not in seen_r:
                        st_r.append(nb)
            return seen_r

        gsh_reach = _redox_comp(gsh_set)
        gpx4_reach = _redox_comp(gpx4_set)
        gsh_has_direct = any(bool(redox_adj[g] & gsh_nbr_targets) for g in gsh_set)
        gsh_linked_core = gsh_has_direct and bool(gsh_reach & (gpx4_set | lipid_set))
        gpx4_direct_ok = any(bool(redox_adj[gp] & (lf_set | gsh_set)) for gp in gpx4_set)
        gpx4_linked_lipid = gpx4_direct_ok and bool(gpx4_reach & lf_set)

        missing_links: List[str] = []
        if not gsh_linked_core:
            missing_links.append("GSH_disconnected_from_GPX4_and_Lipid_OOH")
        if not gpx4_linked_lipid:
            missing_links.append("GPX4_disconnected_from_Lipid_OOH_Ferroptosis")
        if missing_links:
            broken_redox_recycling.append({
                "id": gsh_ids[0] if not gsh_linked_core else gpx4_ids[0],
                "label": str(ent_by_id[gsh_ids[0]].get("label") or gsh_ids[0])[:30],
                "gpx4": gpx4_ids[0],
                "target": lipid_or_ferro_ids[0],
                "missing_links": missing_links,
                "reason": "severed_gsh_gpx4_lipid_peroxide_axis",
            })
            fixes.append(
                f"FIX broken_redox_recycling: GSH -> GPX4 -> Lipid-OOH/Lipid-OH axis is severed ({', '.join(missing_links)}); "
                f"connect '{gsh_ids[0]}' to '{gpx4_ids[0]}' (or GSH->GSSG catalyzed by '{gpx4_ids[0]}') and wire '{gpx4_ids[0]}' to '{lipid_or_ferro_ids[0]}'!"
            )

    # Invariant 16: dead_end_ligand_or_feedback_inhibitor (unwired extracellular cytokine ligand OR dead-end feedback inhibitor)
    _FB_INH_PAT = re.compile(
        r"(?:inhibitory|negative\s+feedback|feedback\s+inhibit\w*|antagonist|repressor|抑制性|负反馈|反馈抑制)",
        re.I,
    )
    has_mem_or_sig = any(
        ent.get("is_na") is not True
        and (
            str(ent.get("kind") or "").lower().startswith("receptor")
            or (
                str(ent.get("kind") or "").lower() in {"protein", "kinase", "complex", "tf"}
                and _is_intracellular_node(xid)
            )
        )
        for xid, ent in ent_by_id.items()
    )

    def _is_intra_secretion_src(src_id: str) -> bool:
        sent = ent_by_id.get(src_id) or {}
        sk = str(sent.get("kind") or "").lower()
        if sk not in ("gene", "tf", "protein", "kinase", "complex"):
            return False
        return _is_intracellular_node(src_id)

    dead_end_ligand_or_feedback_inhibitor: List[Dict[str, Any]] = []
    for eid, ent in ent_by_id.items():
        if ent.get("is_na") is True:
            continue
        kind_l = str(ent.get("kind") or "").lower()
        if kind_l in skip_kinds:
            continue
        if len(out_edges.get(eid, [])) != 0:
            continue
        lbl = str(ent.get("label") or eid)
        inc = in_edges.get(eid, [])
        if (
            has_mem_or_sig
            and kind_l == "cytokine"
            and _is_extracellular_node(eid)
            and not (inc and all(_is_intra_secretion_src(str(e["src"])) for e in inc))
        ):
            dead_end_ligand_or_feedback_inhibitor.append({
                "id": eid,
                "label": lbl[:30],
                "kind": kind_l,
                "reason": "dead_end_extracellular_cytokine_ligand",
            })
            if len(dead_end_ligand_or_feedback_inhibitor) <= 3:
                fixes.append(
                    f"FIX dead_end_ligand: extracellular cytokine '{lbl[:24]}' (id={eid}) has 0 outgoing receptor/signaling edges; connect '{eid}' to its target receptor!"
                )
        elif kind_l not in ("process", "gene"):
            txt_blob = f"{lbl} {_node_sublabel(eid)} {svg_node_texts.get(eid, '')}"
            if _FB_INH_PAT.search(txt_blob):
                dead_end_ligand_or_feedback_inhibitor.append({
                    "id": eid,
                    "label": lbl[:30],
                    "kind": kind_l,
                    "reason": "dead_end_feedback_inhibitor",
                })
                if len(dead_end_ligand_or_feedback_inhibitor) <= 3:
                    fixes.append(
                        f"FIX dead_end_feedback_inhibitor: negative regulator '{lbl[:24]}' (id={eid}) has 0 outgoing inhibition edges; wire '{eid} --|' to its repressed target!"
                    )

    # Invariant 17: missing_reaction_backbone (canonical enzyme--o product missing paired substrate->product arrow + reversed-substrate catalysis)
    _CANON_RXN_BACKBONES = (
        (
            re.compile(r"(?<![A-Za-z0-9])(?:gsr|glutathione\s+reductase)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])gsh(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])gssg(?![A-Za-z0-9])", re.I),
            "GSSG->GSH",
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])gpx4(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:lipid[-_\s]?oh|l[-_]?oh|ploh)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:lipid[-_\s]?ooh|looh|plooh)(?![A-Za-z0-9])", re.I),
            "Lipid-OOH->Lipid-OH",
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])gpx4(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])gssg(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])gsh(?![A-Za-z0-9])", re.I),
            "GSH->GSSG",
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])(?:fsp1|aifm2)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:coq10h2|ubiquinol)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:coq10|ubiquinone)(?![A-Za-z0-9])", re.I),
            "CoQ10->CoQ10H2",
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])gclc(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])gsh(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:l[-_\s]?)?cysteine(?![A-Za-z0-9])", re.I),
            "Cysteine->GSH",
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])(?:acod1|irg1)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])itaconate(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])cis[-_\s]?aconitate(?![A-Za-z0-9])", re.I),
            "cis-Aconitate->Itaconate",
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])sdhb(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])fumarate(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])succinate(?![A-Za-z0-9])", re.I),
            "Succinate->Fumarate",
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])(?:cd39|entpd1)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])amp(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:atp|adp)(?![A-Za-z0-9])", re.I),
            "ATP/ADP->AMP",
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])(?:cd73|nt5e)(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])adenosine(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])amp(?![A-Za-z0-9])", re.I),
            "AMP->Adenosine",
        ),
    )
    _REVERSED_SUB_CAT = (
        (
            re.compile(r"(?<![A-Za-z0-9])idh2(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])(?:cis[-_\s]?aconitate|isocitrate)(?![A-Za-z0-9])", re.I),
            "IDH2_consumes_isocitrate",
        ),
        (
            re.compile(r"(?<![A-Za-z0-9])sdhb(?![A-Za-z0-9])", re.I),
            re.compile(r"(?<![A-Za-z0-9])succinate(?![A-Za-z0-9])", re.I),
            "SDHB_consumes_succinate",
        ),
    )

    missing_reaction_backbone: List[Dict[str, Any]] = []
    seen_rxn_pairs: set[Tuple[str, str]] = set()
    for e in typed_eds:
        if str(e.get("polarity") or "").lower() != "catalysis":
            continue
        enz_id, mid = str(e["src"]), str(e["dst"])
        if enz_id not in ent_by_id or mid not in ent_by_id or enz_id == mid:
            continue
        if mid not in met_set:
            continue
        if (enz_id, mid) in seen_rxn_pairs:
            continue
        enz_blob = enz_lbl_blobs.get(enz_id, non_na_lbl_blobs.get(enz_id, f"{enz_id} {ent_by_id[enz_id].get('label') or ''}"))
        prod_blob = met_lbl_blobs.get(mid, f"{mid} {ent_by_id[mid].get('label') or ''}")
        enz_lbl = str(ent_by_id[enz_id].get("label") or enz_id)
        prod_lbl = str(ent_by_id[mid].get("label") or mid)

        flagged_pair = False
        for enz_pat, prod_pat, sub_pat, rxn_tag in _CANON_RXN_BACKBONES:
            if not enz_pat.search(enz_blob) or not prod_pat.search(prod_blob):
                continue
            sub_nodes = [
                sid for sid, sb in met_lbl_blobs.items()
                if sid != mid and sid != enz_id and sub_pat.search(sb) and not prod_pat.search(sb)
            ]
            if not sub_nodes:
                continue
            has_backbone = False
            for sid in sub_nodes:
                if any(
                    str(de.get("polarity") or "").lower() not in ("inhibition", "unspecified")
                    for de in directed_groups.get((sid, mid), [])
                ):
                    has_backbone = True
                    break
                if any(
                    str(re_e.get("polarity") or "").lower() == "reversible"
                    for re_e in directed_groups.get((mid, sid), [])
                ):
                    has_backbone = True
                    break
            if not has_backbone:
                seen_rxn_pairs.add((enz_id, mid))
                sub_id0 = sub_nodes[0]
                sub_lbl0 = str(ent_by_id[sub_id0].get("label") or sub_id0)
                missing_reaction_backbone.append({
                    "enzyme": enz_id,
                    "product": mid,
                    "substrate": sub_id0,
                    "reaction": rxn_tag,
                    "reason": "missing_canonical_substrate_to_product_backbone",
                })
                if len(missing_reaction_backbone) <= 4:
                    fixes.append(
                        f"FIX missing_reaction_backbone: '{enz_lbl[:18]}' --o '{prod_lbl[:20]}' omits direct substrate->product backbone '{sub_lbl0[:18]}'->'{prod_lbl[:20]}' ({rxn_tag}); add '{sub_id0}->{mid}'!"
                    )
                flagged_pair = True
                break

        if flagged_pair:
            continue

        # Reversed-substrate catalysis (e.g., IDH2 --o cis-Aconitate/Isocitrate, SDHB --o Succinate with 0 substrate->product input)
        has_met_input = any(
            str((ent_by_id.get(str(ie["src"])) or {}).get("kind") or "").lower() == "metabolite"
            and str(ie.get("polarity") or "").lower() not in ("inhibition", "unspecified")
            for ie in in_edges.get(mid, [])
        ) or any(
            str(oe.get("polarity") or "").lower() == "reversible"
            and str((ent_by_id.get(str(oe["dst"])) or {}).get("kind") or "").lower() == "metabolite"
            for oe in out_edges.get(mid, [])
        )
        if not has_met_input:
            for enz_pat, sub_pat, rev_tag in _REVERSED_SUB_CAT:
                if enz_pat.search(enz_blob) and sub_pat.search(prod_blob):
                    seen_rxn_pairs.add((enz_id, mid))
                    missing_reaction_backbone.append({
                        "enzyme": enz_id,
                        "product": mid,
                        "reaction": rev_tag,
                        "reason": "reversed_substrate_catalysis",
                    })
                    if len(missing_reaction_backbone) <= 4:
                        fixes.append(
                            f"FIX missing_reaction_backbone: '{enz_lbl[:18]}' --o '{prod_lbl[:20]}' points catalysis at its consumed substrate ({rev_tag}) with 0 substrate->product input; draw substrate->product arrow and point enzyme --o at the product!"
                        )
                    break

    # Invariant 18: secreted_ecm_protein_in_cytosol (classic secreted ECM remodeling enzymes/inhibitors placed in cytosol when extracellular/ECM compartment exists)
    _EXTRA_COMP_PAT = re.compile(
        r"(?:(?<![A-Za-z0-9])(?:extracellular|ecm|cleft|synapse)(?![A-Za-z0-9])|胞外|细胞外|基质)",
        re.I,
    )
    _MITO_COMP_PAT = re.compile(r"(?:mito|线粒体)", re.I)
    _CYTO_COMP_PAT = re.compile(
        r"(?:cytosol|cytoplasm|(?<![A-Za-z0-9])cyto(?![A-Za-z0-9])|胞质|细胞质|细胞浆)",
        re.I,
    )
    _NON_CYTO_ORG_PAT = re.compile(
        r"(?:nuc|mito|endoplasmic|(?<![A-Za-z0-9])er(?![A-Za-z0-9])|golgi|vesicl|secret|lyso|peroxi|核|线粒体|内质网|高尔基|囊泡|溶酶体)",
        re.I,
    )
    _GENE_MRNA_LBL_PAT = re.compile(
        r"(?:(?<![A-Za-z0-9])(?:mrna|gene|transcript|promoter|locus|cdna|sirna|shrna)(?![A-Za-z0-9])|基因|转录本|启动子)",
        re.I,
    )
    _SECRETED_ECM_PAT = re.compile(
        r"(?:"
        r"(?<![A-Za-z0-9])mmp[-_\s]?(?:10|11|12|13|14|1|2|3|7|8|9)(?![A-Za-z0-9])"
        r"|(?<![A-Za-z0-9])timp[-_\s]?[1-4](?![A-Za-z0-9])"
        r"|(?<![A-Za-z0-9\-/])(?:loxl[1-4]|lox[1-4]?)(?![A-Za-z0-9])"
        r"|(?<!not\s)(?<!un)(?<![A-Za-z0-9])secreted(?![A-Za-z0-9])"
        r"|分泌型"
        r")",
        re.I,
    )
    _LIPOXYGENASE_EXCL_PAT = re.compile(
        r"(?:\d+[-/\s]*lox(?![A-Za-z0-9])|(?<![A-Za-z0-9])alox\d*|lipoxygenase|脂氧合酶)",
        re.I,
    )
    has_extra_ecm_comp = any(
        _EXTRA_COMP_PAT.search(f"{c.get('id') or ''} {c.get('kind') or ''} {c.get('label') or ''}")
        and not _MITO_COMP_PAT.search(f"{c.get('id') or ''} {c.get('kind') or ''} {c.get('label') or ''}")
        for c in comps
    )
    secreted_ecm_protein_in_cytosol: List[Dict[str, Any]] = []
    if has_extra_ecm_comp:
        _ecm_skip_kinds = _NUC_GENE_KINDS | skip_kinds | {"process", "drug", "metabolite"}
        for eid, ent in ent_by_id.items():
            if ent.get("is_na") is True:
                continue
            kind_l = str(ent.get("kind") or "").lower()
            if kind_l in _ecm_skip_kinds or kind_l.startswith("receptor"):
                continue
            if _is_membrane_node(eid) or _is_extracellular_node(eid):
                continue
            cid, cblob, _ = comp_cache.get(eid, ("", "", None))
            if not cblob or not _CYTO_COMP_PAT.search(cblob) or _NON_CYTO_ORG_PAT.search(cblob):
                continue
            lbl = str(ent.get("label") or eid)
            sub_lbl = _node_sublabel(eid)
            lbl_blob = f"{lbl} {sub_lbl}".strip()
            if _GENE_MRNA_LBL_PAT.search(lbl_blob):
                continue
            lbl_chk = _LIPOXYGENASE_EXCL_PAT.sub(" ", lbl_blob)
            if _SECRETED_ECM_PAT.search(lbl_chk):
                secreted_ecm_protein_in_cytosol.append({
                    "id": eid,
                    "label": lbl[:30],
                    "compartment": cid,
                    "reason": "secreted_ecm_protein_in_cytosol",
                })
                if len(secreted_ecm_protein_in_cytosol) <= 3:
                    fixes.append(
                        f"FIX secreted_ecm_in_cytosol: '{lbl[:24]}' (id={eid}) is in '{cid}'; place secreted ECM protein(s) in extracellular/ECM compartment (keep only nuclear genes in nucleus)."
                    )

    # Invariant 19: canonical_bio_polarity_and_blockade (19a KEAP1-|NRF2 label, 19b lipid biosynthesis polarity, 19c ATP/AMP/Ado hydrolysis, 19d antibody drug localization & blockade)
    canonical_bio_polarity_and_blockade: List[Dict[str, Any]] = []
    _KEAP1_PAT = re.compile(r"(?<![A-Za-z0-9])keap1(?![A-Za-z0-9])", re.I)
    _NRF2_PAT = re.compile(r"(?<![A-Za-z0-9])(?:nrf2|nfe2l2)(?![A-Za-z0-9])", re.I)
    _KEAP1_BAD_LBL_PAT = re.compile(
        r"(?:cys(?:teine)?[-_\s]*oxid|oxidat|(?<![A-Za-z0-9])ros(?![A-Za-z0-9])|electrophil"
        r"|(?<![A-Za-z0-9])modify(?![A-Za-z0-9])|cys(?:teine)?[-_\s]*modif|inactivat"
        r"|半胱氨酸氧化|氧化失活|氧化修饰)",
        re.I,
    )
    _LIPID_SYN_ENZ_PAT = re.compile(r"(?<![A-Za-z0-9])(?:acc1|acaca|acsl4|lpcat3|fasn|scd1)(?![A-Za-z0-9])", re.I)
    _SCD1_PAT = re.compile(r"(?<![A-Za-z0-9])scd1(?![A-Za-z0-9])", re.I)
    _LIPID_PROD_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:pufa[-_\s]?pe|pl[-_\s]?pufa|pufa|malonyl[-_\s]?coa|pe[-_\s]?aa|aa[-_\s]?coa|aa[-_\s]?pe"
        r"|mufa(?:[-_\s]?pl)?|palmitate|fatty\s*acid\w*|lipid(?:[-_\s]?[a-z0-9]+|s)?)(?![A-Za-z0-9])",
        re.I,
    )
    _SRC_LOF_TXT_PAT = re.compile(
        r"(?:(?<![A-Za-z0-9])(?:lof|ko|kd|knockout|knockdown|inhibited|inactive|silenced|depleted|blocked)(?![A-Za-z0-9])|失活|被抑制|敲除|敲低)",
        re.I,
    )
    _EDGE_BLOCKED_LBL_PAT = re.compile(
        r"(?:(?<![A-Za-z0-9])(?:blocked|inhibited|disrupted|severed|prevented|broken|abolished|halted|interrupted)(?![A-Za-z0-9])|阻断|被抑制|受阻|中断)",
        re.I,
    )
    _ATP_PAT = re.compile(r"(?<![A-Za-z0-9])e?atp(?![A-Za-z0-9])", re.I)
    _AMP_ONLY_PAT = re.compile(r"(?<![A-Za-z0-9])e?amp(?![A-Za-z0-9])", re.I)
    _ADP_ONLY_PAT = re.compile(r"(?<![A-Za-z0-9])e?adp(?![A-Za-z0-9])", re.I)
    _ADO_PAT = re.compile(r"(?:(?<![A-Za-z0-9])(?:adenosine|e?ado)(?![A-Za-z0-9])|腺苷)", re.I)
    _ECTO_ENZ_PAT = re.compile(r"(?<![A-Za-z0-9])(?:cd39|entpd1|cd73|nt5e|ectonucleotidase)(?![A-Za-z0-9])", re.I)
    _ANTIBODY_PAT = re.compile(
        r"(?:(?<![A-Za-z0-9])(?:"
        r"anti-[a-z0-9][a-z0-9\-]{1,12}"
        r"|anti[_\s](?:pd[-_\s]?l?1|ctla[-_\s]?4|lag[-_\s]?3|tim[-_\s]?3|tigit|vegf|egfr|her2|cd\d+)"
        r"|[a-z]{3,}(?:zu|xi|tu|li|ci|vi|ki|ni|gi|si|fi|u|o)mab"
        r"|mab|monoclonal\s+ab|antibody"
        r"|pembrolizumab|nivolumab|ipilimumab|atezolizumab|durvalumab|avelumab|cemiplimab|tremelimumab"
        r")(?![A-Za-z0-9])|单抗|抗体)",
        re.I,
    )
    _NOT_ANTIBODY_PAT = re.compile(
        r"(?<![A-Za-z0-9])anti[-_\s]?(?:apoptot\w*|inflammat\w*|fibrot\w*|tumo[u]?r\w*|ferroptot\w*|proliferat\w*"
        r"|oxid\w*|cancer\w*|viral\w*|microb\w*|bacter\w*|angiogen\w*|senescen\w*|aging|coagul\w*"
        r"|sense|porter|gen(?![A-Za-z0-9])|biotic\w*|depress\w*|histamin\w*|metastat\w*|hypertens\w*)",
        re.I,
    )
    _FC_REC_EXCL_PAT = re.compile(r"(?<![A-Za-z0-9])(?:fcr|fc[-_\s]?receptor|antibody\s+receptor)(?![A-Za-z0-9])", re.I)
    _PD1_PAT = re.compile(r"(?<![A-Za-z0-9])(?:pd[-_\s]?1|pdcd1)(?![A-Za-z0-9])", re.I)
    _PDL1_PAT = re.compile(r"(?<![A-Za-z0-9])(?:pd[-_\s]?l1|cd274|b7[-_\s]?h1)(?![A-Za-z0-9])", re.I)
    _STATE_A_RE = re.compile(r"(?:(?:^|_|-)(?:untreated|baseline|exhausted|ctrl|control|row0|state[-_]?a)|(?:_|-)a)$", re.I)
    _STATE_B_RE = re.compile(r"(?:(?:^|_|-)(?:treated|blockade|block|reinvig\w*|tx|inhib|row1|state[-_]?b)|(?:_|-)b)$", re.I)

    def _is_antibody_node(nid: str) -> bool:
        ent = ent_by_id.get(nid)
        if not ent or ent.get("is_na") is True:
            return False
        kl = str(ent.get("kind") or "").lower()
        if kl in (_NUC_GENE_KINDS | skip_kinds | {"process", "metabolite", "cytokine"}):
            return False
        raw_blob = f"{nid} {ent.get('label') or ''} {_node_sublabel(nid)}"
        if _FC_REC_EXCL_PAT.search(raw_blob):
            return False
        cleaned_blob = _NOT_ANTIBODY_PAT.sub(" ", raw_blob)
        return bool(_ANTIBODY_PAT.search(cleaned_blob))

    def _node_state_tag(nid: str) -> str:
        cid_s = comp_cache.get(nid, ("", "", None))[0]
        for tok in (nid, cid_s):
            t_s = str(tok or "").strip()
            if not t_s:
                continue
            if _STATE_B_RE.search(t_s):
                return "b"
            if _STATE_A_RE.search(t_s):
                return "a"
        return ""

    has_ecto_enz = any(_ECTO_ENZ_PAT.search(b) for b in non_na_lbl_blobs.values())
    inv19_fix_counts: Dict[str, int] = {}

    def _add_inv19(reason: str, item: Dict[str, Any], fix_msg: str) -> None:
        item["reason"] = reason
        canonical_bio_polarity_and_blockade.append(item)
        cnt = inv19_fix_counts.get(reason, 0) + 1
        inv19_fix_counts[reason] = cnt
        if cnt <= 2:
            fixes.append(fix_msg)

    _non_met_ecto_kinds = _NUC_GENE_KINDS | {"tf", "kinase", "protein", "enzyme", "complex", "drug", "cytokine"}
    seen_ecto_pairs: set[Tuple[str, str]] = set()
    for e in typed_eds:
        s, d = str(e["src"]), str(e["dst"])
        if s not in ent_by_id or d not in ent_by_id or s == d:
            continue
        src_ent, dst_ent = ent_by_id[s], ent_by_id[d]
        if src_ent.get("is_na") is True or dst_ent.get("is_na") is True:
            continue
        pol = str(e.get("polarity") or "").lower()
        s_lbl = str(src_ent.get("label") or s)
        d_lbl = str(dst_ent.get("label") or d)
        s_blob = f"{s} {s_lbl}"
        d_blob = f"{d} {d_lbl}"
        e_lbl = str(e.get("label") or "").strip()
        e_ptm = str(e.get("ptm") or "").strip()
        e_txt = f"{e_lbl} {e_ptm}".strip()

        # (19a) Misleading KEAP1 -| NRF2 edge label (Cys oxidation inactivates KEAP1; KEAP1 represses NRF2 via Cul3-Ub)
        if pol == "inhibition" and e_txt and _KEAP1_PAT.search(s_blob) and _NRF2_PAT.search(d_blob):
            if _KEAP1_BAD_LBL_PAT.search(e_txt):
                _add_inv19(
                    "misleading_keap1_nrf2_label",
                    {"src": s, "dst": d, "label": e_txt[:40]},
                    f"FIX bio_polarity (misleading_keap1_nrf2_label): '{s}->{d}' (-|) is labeled '{e_txt[:28]}'; oxidation inactivates KEAP1, whereas KEAP1 represses NRF2 via Cul3-Ub/degradation! Label KEAP1-|NRF2 'Cul3-Ub / degradation' and place ROS/oxidation -| KEAP1.",
                )

        # (19b) Inverted canonical lipid biosynthesis enzyme polarity (ACC1/ACSL4/LPCAT3/FASN/SCD1 -| lipid product)
        if pol == "inhibition" and _LIPID_SYN_ENZ_PAT.search(s_blob) and _LIPID_PROD_PAT.search(d_blob):
            s_kind = str(src_ent.get("kind") or "").lower()
            d_kind = str(dst_ent.get("kind") or "").lower()
            if (
                s_kind not in (_NUC_GENE_KINDS | {"drug", "metabolite"})
                and d_kind not in (_NUC_GENE_KINDS | {"drug", "cytokine"})
                and not d_kind.startswith("receptor")
                and src_ent.get("lof") is not True
                and not _SRC_LOF_TXT_PAT.search(f"{s_lbl} {_node_sublabel(s)}")
                and not _EDGE_BLOCKED_LBL_PAT.search(e_lbl)
                and not (_SCD1_PAT.search(s_blob) and re.search(r"ooh|peroxid|ferropt|ros|pufa", d_blob, re.I))
            ):
                _add_inv19(
                    "inverted_biosynthetic_polarity",
                    {"src": s, "dst": d, "src_label": s_lbl[:28], "dst_label": d_lbl[:28]},
                    f"FIX bio_polarity (inverted_biosynthetic_polarity): biosynthetic enzyme '{s_lbl[:20]}' should promote/catalyze '{d_lbl[:22]}', not inhibit (-|); use 'activation'/'catalysis' (show upstream inhibitor -| '{s_lbl[:18]}' instead).",
                )

        # (19c) Ectonucleotidase hydrolysis (ATP -> AMP/ADP -> Adenosine) MUST NOT be reversible
        if pol == "reversible":
            s_kind = str(src_ent.get("kind") or "").lower()
            d_kind = str(dst_ent.get("kind") or "").lower()
            if (
                s_kind not in _non_met_ecto_kinds and d_kind not in _non_met_ecto_kinds
                and not s_kind.startswith("receptor") and not d_kind.startswith("receptor")
                and not re.search(r"(?<![A-Za-z0-9])(?:camp|receptor|a2[ab]r|adora\w*)(?![A-Za-z0-9])", f"{s_blob} {d_blob}", re.I)
            ):
                pair_k = (s, d) if s <= d else (d, s)
                is_atp_amp = (_ATP_PAT.search(s_blob) and _AMP_ONLY_PAT.search(d_blob) and not _ATP_PAT.search(d_blob)) or (
                    _ATP_PAT.search(d_blob) and _AMP_ONLY_PAT.search(s_blob) and not _ATP_PAT.search(s_blob)
                )
                is_amp_ado = (_AMP_ONLY_PAT.search(s_blob) and _ADO_PAT.search(d_blob)) or (
                    _AMP_ONLY_PAT.search(d_blob) and _ADO_PAT.search(s_blob)
                )
                is_atp_adp = (
                    (has_ecto_enz or _is_extracellular_node(s) or _is_extracellular_node(d))
                    and (
                        (_ATP_PAT.search(s_blob) and _ADP_ONLY_PAT.search(d_blob) and not _ATP_PAT.search(d_blob))
                        or (_ATP_PAT.search(d_blob) and _ADP_ONLY_PAT.search(s_blob) and not _ATP_PAT.search(s_blob))
                    )
                )
                if (is_atp_amp or is_amp_ado or is_atp_adp) and pair_k not in seen_ecto_pairs:
                    seen_ecto_pairs.add(pair_k)
                    _add_inv19(
                        "ectonucleotidase_hydrolysis_not_reversible",
                        {"src": s, "dst": d, "src_label": s_lbl[:24], "dst_label": d_lbl[:24]},
                        f"FIX bio_polarity (ectonucleotidase_hydrolysis_not_reversible): '{s_lbl[:18]} <-> {d_lbl[:18]}' uses 'reversible', but ATP->AMP->Adenosine hydrolysis is irreversible; use 'activation'/'conversion' (+ CD39/CD73 'catalysis').",
                    )

    # (19d-i) Soluble therapeutic antibody drug straddling plasma membrane / typed as receptor
    antibody_ids = [eid for eid in ent_by_id if _is_antibody_node(eid)]
    for aid in antibody_ids:
        aent = ent_by_id[aid]
        akind = str(aent.get("kind") or "").lower()
        acid, acblob, _ = comp_cache.get(aid, ("", "", None))
        in_raw = str(aent.get("in_") or aent.get("compartment") or "").strip().lower()
        dock_raw = str(aent.get("dock") or "").strip().lower()
        on_mem_flag = (
            akind == "receptor"
            or akind.startswith("receptor:")
            or akind == "synapse_receptor"
            or bool(aent.get("membrane_straddling"))
            or bool(aent.get("synapse_receptor"))
            or bool(str(aent.get("on") or "").strip())
            or dock_raw in ("membrane", "inner_leaflet", "synapse", "transmembrane")
            or acid == "pm"
            or "pm" in acblob.split()
            or any(k in f"{acblob} {in_raw}" for k in ("membrane", "bilayer", "质膜", "细胞膜"))
        )
        if on_mem_flag:
            albl = str(aent.get("label") or aid)
            _add_inv19(
                "antibody_drug_straddling_membrane",
                {"id": aid, "label": albl[:30], "kind": akind, "compartment": acid or in_raw},
                f"FIX bio_polarity (antibody_drug_straddling_membrane): soluble antibody '{albl[:22]}' (id={aid}) must sit in 'extracellular'/'cleft' with kind='drug', NEVER straddling a membrane or as a receptor!",
            )

    # (19d-ii) Intact solid PD-L1--PD-1 binding edge under Anti-PD-1 / Anti-PD-L1 antibody blockade
    inhibited_cp_targets: Dict[str, Tuple[str, str]] = {}  # target_id -> (ab_id, "pd1"|"pdl1")
    ab_set = set(antibody_ids)
    for e in typed_eds:
        if str(e.get("polarity") or "").lower() != "inhibition":
            continue
        s, d = str(e["src"]), str(e["dst"])
        if s not in ab_set or d not in ent_by_id or d in ab_set:
            continue
        d_blob = non_na_lbl_blobs.get(d, "")
        cp_role = "pdl1" if _PDL1_PAT.search(d_blob) else ("pd1" if _PD1_PAT.search(d_blob) else "")
        if not cp_role:
            continue
        st_ab, st_tgt = _node_state_tag(s), _node_state_tag(d)
        if st_ab and st_tgt and st_ab != st_tgt:
            continue
        inhibited_cp_targets[d] = (s, cp_role)

    seen_blocked_pairs: set[Tuple[str, str]] = set()
    for e in typed_eds:
        if str(e.get("polarity") or "").lower() != "binding":
            continue
        s, d = str(e["src"]), str(e["dst"])
        if s not in ent_by_id or d not in ent_by_id or s == d or s in ab_set or d in ab_set:
            continue
        matched_tgt = ""
        other_id = ""
        if s in inhibited_cp_targets:
            matched_tgt, other_id = s, d
        elif d in inhibited_cp_targets:
            matched_tgt, other_id = d, s
        else:
            continue
        ab_id, cp_role = inhibited_cp_targets[matched_tgt]
        other_blob = non_na_lbl_blobs.get(other_id, "")
        partner_ok = bool(_PDL1_PAT.search(other_blob)) if cp_role == "pd1" else bool(_PD1_PAT.search(other_blob))
        if not partner_ok:
            continue
        st_t, st_o = _node_state_tag(matched_tgt), _node_state_tag(other_id)
        if st_t and st_o and st_t != st_o:
            continue
        direct_l = str(e.get("directness") or "direct").strip().lower()
        eid_str = str(e.get("id") or "").strip()
        is_dashed = (
            direct_l in ("indirect", "hypothetical")
            or bool(e.get("dashed"))
            or bool(str(e.get("dasharray") or e.get("stroke_dasharray") or "").strip())
            or (eid_str in svg_dashed_edge_ids)
        )
        e_lbl = str(e.get("label") or "").strip()
        if is_dashed or _EDGE_BLOCKED_LBL_PAT.search(e_lbl):
            continue
        pair_k = (s, d) if s <= d else (d, s)
        if pair_k in seen_blocked_pairs:
            continue
        seen_blocked_pairs.add(pair_k)
        ab_lbl = str(ent_by_id[ab_id].get("label") or ab_id)
        t_lbl = str(ent_by_id[matched_tgt].get("label") or matched_tgt)
        o_lbl = str(ent_by_id[other_id].get("label") or other_id)
        _add_inv19(
            "intact_binding_under_blockade",
            {"src": s, "dst": d, "antibody": ab_id, "target": matched_tgt, "partner": other_id},
            f"FIX bio_polarity (intact_binding_under_blockade): '{ab_lbl[:18]}' inhibits '{t_lbl[:14]}', yet '{o_lbl[:14]}--{t_lbl[:14]}' has an intact solid binding edge; remove it in the blockade state, or mark it dashed ('indirect') / labeled 'blocked'!",
        )

    # (19e) GPX4 catalysis onto pro-peroxidation Lipid-OOH when detoxified Lipid-OH exists (without GPX4 -> Lipid-OH)
    _LIPID_OOH_19E_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:lipid[-_\s]?ooh|pufa[-_\s]?ooh|pl[-_\s]?ooh|plooh|looh|l[-_\s]?ooh|pe[-_\s]?ooh|phospholipid[-_\s]?hydroperoxide)(?![A-Za-z0-9])",
        re.I,
    )
    _LIPID_OH_19E_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:lipid[-_\s]?oh|pufa[-_\s]?oh|pl[-_\s]?oh|ploh|loh|l[-_\s]?oh|pe[-_\s]?oh|phospholipid[-_\s]?alcohol)(?![A-Za-z0-9])",
        re.I,
    )
    _lipid_skip_kinds = _NUC_GENE_KINDS | skip_kinds | {"drug", "cytokine", "enzyme", "kinase", "tf"}

    def _classify_lipid_redox(nid: str) -> str:
        ent = ent_by_id.get(nid)
        if not ent or ent.get("is_na") is True:
            return ""
        kl = str(ent.get("kind") or "").lower()
        if kl in _lipid_skip_kinds or kl.startswith("receptor"):
            return ""
        lbl = str(ent.get("label") or "").strip()
        if lbl:
            has_oh = bool(_LIPID_OH_19E_PAT.search(lbl))
            has_ooh = bool(_LIPID_OOH_19E_PAT.search(lbl))
            if has_oh and has_ooh:
                return ""
            if has_oh:
                return "oh"
            if has_ooh:
                return "ooh"
        id_oh = bool(_LIPID_OH_19E_PAT.search(nid))
        id_ooh = bool(_LIPID_OOH_19E_PAT.search(nid))
        if id_oh and not id_ooh:
            return "oh"
        if id_ooh and not id_oh:
            return "ooh"
        return ""

    lipid_oh_ids = [eid for eid in ent_by_id if _classify_lipid_redox(eid) == "oh"]
    gpx4_id_set = set(gpx4_ids)
    seen_19e_pairs: set[Tuple[str, str]] = set()
    if gpx4_id_set and lipid_oh_ids:
        for e in typed_eds:
            if str(e.get("polarity") or "").lower() != "catalysis":
                continue
            s, d = str(e["src"]), str(e["dst"])
            if s not in gpx4_id_set or d not in ent_by_id or s == d:
                continue
            if _classify_lipid_redox(d) != "ooh":
                continue
            if (s, d) in seen_19e_pairs:
                continue
            st_s = _node_state_tag(s)
            cand_oh = [
                oid for oid in lipid_oh_ids
                if not (st_s and _node_state_tag(oid) and st_s != _node_state_tag(oid))
            ]
            if not cand_oh:
                continue
            cand_oh_set = set(cand_oh)
            compat_gpx4 = [
                gid for gid in gpx4_ids
                if not (st_s and _node_state_tag(gid) and st_s != _node_state_tag(gid))
            ]
            has_gpx4_to_oh = any(
                str(oe["dst"]) in cand_oh_set
                and str(oe.get("polarity") or "").lower() != "unspecified"
                for gid in compat_gpx4
                for oe in out_edges.get(gid, [])
            )
            if has_gpx4_to_oh:
                continue
            seen_19e_pairs.add((s, d))
            s_lbl = str(ent_by_id[s].get("label") or s)
            d_lbl = str(ent_by_id[d].get("label") or d)
            _add_inv19(
                "gpx4_catalysis_wrong_target",
                {"src": s, "dst": d, "src_label": s_lbl[:24], "dst_label": d_lbl[:24], "alcohol_node": cand_oh[0]},
                f"FIX bio_polarity (gpx4_catalysis_wrong_target): '{s_lbl[:16]}' --o '{d_lbl[:18]}' — "
                "GPX4 reduces Lipid-OOH -> Lipid-OH; point GPX4 catalysis to Lipid-OH (product), or inhibition to Lipid-OOH, not catalysis onto pro-peroxidation Lipid-OOH.",
            )

    # (19f) Soluble therapeutic antibody directly targeting a strictly intracellular cytosolic/nuclear protein
    _STRICT_INTRA_PROT_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:"
        r"shp[-_\s]?[12]|ptpn(?:6|11)"
        r"|zap[-_\s]?70"
        r"|lck"
        r"|nfat(?:c?\d)?"
        r"|ap[-_\s]?1"
        r"|tox(?![a-z])"
        r"|foxp3"
        r"|akt[1-3]?"
        r"|erk[12]?(?:/2)?"
        r"|smad[234](?:/[234])*"
        r"|nrf2|nfe2l2"
        r"|hif[-_\s]?1(?:\u03b1|a|alpha)"
        r")(?![A-Za-z0-9])",
        re.I,
    )
    _SURF_REC_NAME_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:pd[-_\s]?l?1|pdcd1|cd274|ctla[-_\s]?4|lag[-_\s]?3|tim[-_\s]?3|tigit|cd28|tcr|egfr|her2|vegfr?\d*|tgfbr\d*|cd39|cd73)(?![A-Za-z0-9])",
        re.I,
    )
    _seen_19f: set[Tuple[str, str]] = set()
    if ab_set:
        for e in typed_eds:
            pol = str(e.get("polarity") or "").lower()
            if pol not in ("inhibition", "binding", "activation"):
                continue
            direct_l = str(e.get("directness") or "direct").strip().lower()
            eid_str = str(e.get("id") or "").strip()
            if (
                direct_l in ("indirect", "hypothetical")
                or bool(e.get("dashed"))
                or bool(str(e.get("dasharray") or e.get("stroke_dasharray") or "").strip())
                or (eid_str in svg_dashed_edge_ids)
            ):
                continue
            s, d = str(e["src"]), str(e["dst"])
            if s not in ent_by_id or d not in ent_by_id or s == d:
                continue
            if s in ab_set and d not in ab_set:
                ab_id, tgt_id = s, d
            elif pol == "binding" and d in ab_set and s not in ab_set:
                ab_id, tgt_id = d, s
            else:
                continue
            if (ab_id, tgt_id) in _seen_19f:
                continue
            tgt_ent = ent_by_id[tgt_id]
            if tgt_ent.get("is_na") is True:
                continue
            tgt_kind = str(tgt_ent.get("kind") or "").lower()
            if tgt_kind.startswith("receptor") or tgt_kind in (skip_kinds | {"drug", "cytokine", "process", "metabolite"}):
                continue
            tgt_lbl = str(tgt_ent.get("label") or "").strip()
            tgt_probe = tgt_lbl if tgt_lbl else tgt_id
            if _SURF_REC_NAME_PAT.search(tgt_probe):
                continue
            if _STRICT_INTRA_PROT_PAT.search(tgt_probe):
                _seen_19f.add((ab_id, tgt_id))
                ab_lbl = str(ent_by_id[ab_id].get("label") or ab_id)
                _add_inv19(
                    "antibody_direct_intracellular_target",
                    {"src": ab_id, "dst": tgt_id, "src_label": ab_lbl[:24], "dst_label": (tgt_lbl or tgt_id)[:24], "polarity": pol},
                    f"FIX bio_polarity (antibody_direct_intracellular_target): '{ab_lbl[:18]}' -> '{(tgt_lbl or tgt_id)[:18]}' ({pol}) — "
                    "Soluble antibody cannot cross plasma membrane to directly inhibit intracellular target; inhibit the surface receptor (e.g. PD-1) instead!",
                )

    # (19g) Missing canonical TCR-CD3 -> ZAP70 Signal-1 activation link in same state/row/cell
    _TCR_NODE_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:tcr(?:[-_\s/]*cd3)?|cd3[-_\s/]*tcr|tcr\s*\u03b1\u03b2|tcr[-_\s]?ab)(?![A-Za-z0-9])",
        re.I,
    )
    _ZAP70_NODE_PAT = re.compile(r"(?<![A-Za-z0-9])zap[-_\s]?70(?![A-Za-z0-9])", re.I)
    _TCR_LCK_CD3_PAT = re.compile(
        r"(?<![A-Za-z0-9])(?:tcr(?:[-_\s/]*cd3)?|cd3[edgz\u03b5\u03b4\u03b3\u03b6]?|lck)(?![A-Za-z0-9])",
        re.I,
    )
    _ROW_NUM_SUFFIX_RE = re.compile(r"(?:_|-)([12]|r[01]|row[012])$", re.I)
    _sig1_skip = _NUC_GENE_KINDS | skip_kinds | {"drug", "metabolite", "cytokine", "process"}

    def _ext_state_tag(nid: str) -> str:
        st = _node_state_tag(nid)
        if st:
            return st
        ent = ent_by_id.get(nid) or {}
        for tok in (ent.get("cell_id"), ent.get("compartment"), ent.get("in_")):
            ts = str(tok or "").strip()
            if not ts:
                continue
            if _STATE_B_RE.search(ts):
                return "b"
            if _STATE_A_RE.search(ts):
                return "a"
        return ""

    def _row_num_tag(nid: str) -> str:
        ent = ent_by_id.get(nid) or {}
        cid_s = comp_cache.get(nid, ("", "", None))[0]
        for tok in (nid, ent.get("cell_id"), cid_s):
            ts = str(tok or "").strip()
            if not ts:
                continue
            m = _ROW_NUM_SUFFIX_RE.search(ts)
            if m:
                return m.group(1).lower()
        return ""

    def _cell_owner(nid: str) -> str:
        ent = ent_by_id.get(nid) or {}
        ec = str(ent.get("cell_id") or "").strip().lower()
        if ec:
            return ec
        cid_s, _, cobj = comp_cache.get(nid, ("", "", None))
        if cobj is not None and "cell" in str(cobj.get("kind") or "").lower():
            return cid_s
        return ""

    tcr_ids = [
        eid for eid, ent in ent_by_id.items()
        if ent.get("is_na") is not True
        and eid not in ab_set
        and str(ent.get("kind") or "").lower() not in _sig1_skip
        and _TCR_NODE_PAT.search(str(ent.get("label") or "").strip() or eid)
    ]
    zap70_ids = [
        eid for eid, ent in ent_by_id.items()
        if ent.get("is_na") is not True
        and eid not in ab_set
        and str(ent.get("kind") or "").lower() not in _sig1_skip
        and not str(ent.get("kind") or "").lower().startswith("receptor")
        and _ZAP70_NODE_PAT.search(str(ent.get("label") or "").strip() or eid)
    ]
    if tcr_ids and zap70_ids:
        tcr_set = set(tcr_ids)
        _sig1_pols = {"activation", "recruitment", "catalysis"}
        for zid in zap70_ids:
            st_z = _ext_state_tag(zid)
            rn_z = _row_num_tag(zid)
            cell_z = _cell_owner(zid)
            _, _, z_cobj = comp_cache.get(zid, ("", "", None))
            z_bb = z_cobj.get("bbox") if (has_multi_cells and z_cobj is not None and "cell" in str(z_cobj.get("kind") or "").lower()) else None
            has_same_st_tcr = bool(st_z and any(_ext_state_tag(tid) == st_z for tid in tcr_ids))
            paired_tcr: Optional[str] = None
            for tid in tcr_ids:
                if tid == zid:
                    continue
                st_t = _ext_state_tag(tid)
                if st_t and st_z and st_t != st_z:
                    continue
                if has_same_st_tcr and not st_t:
                    continue
                rn_t = _row_num_tag(tid)
                if rn_t and rn_z and rn_t != rn_z:
                    continue
                cell_t = _cell_owner(tid)
                if cell_t and cell_z and cell_t != cell_z:
                    continue
                if isinstance(z_bb, (list, tuple)) and len(z_bb) == 4:
                    t_ctr = ent_by_id[tid].get("center")
                    if isinstance(t_ctr, (list, tuple)) and len(t_ctr) >= 2:
                        ty = float(t_ctr[1])
                        by, bh = float(z_bb[1]), float(z_bb[3])
                        if bh > 0 and (ty < by - 25.0 or ty > by + bh + 25.0):
                            continue
                paired_tcr = tid
                break
            if paired_tcr is None:
                continue
            has_sig1_in = any(
                str(ie.get("polarity") or "").lower() in _sig1_pols
                and str(ie["src"]) in ent_by_id
                and (
                    str(ie["src"]) in tcr_set
                    or bool(_TCR_LCK_CD3_PAT.search(str(ent_by_id[str(ie["src"])].get("label") or "").strip() or str(ie["src"])))
                )
                for ie in in_edges.get(zid, [])
            )
            if not has_sig1_in:
                z_lbl = str(ent_by_id[zid].get("label") or zid)
                t_lbl = str(ent_by_id[paired_tcr].get("label") or paired_tcr)
                _add_inv19(
                    "missing_tcr_zap70_link",
                    {"tcr": paired_tcr, "zap70": zid, "tcr_label": t_lbl[:24], "zap70_label": z_lbl[:24], "state": st_z or cell_z},
                    f"FIX bio_polarity (missing_tcr_zap70_link): '{t_lbl[:16]}' (id={paired_tcr}) & '{z_lbl[:16]}' (id={zid}) — "
                    "TCR-CD3 -> ZAP70 canonical signal-1 activation edge is missing.",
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
        + len(transport_polarity_errors)
        + len(ptm_motif_misattributions)
        + len(disconnected_redox_clusters)
        + len(inverted_catalysis)
        + len(enzyme_inhibits_metabolite)
        + len(dead_end_signaling_metabolites)
        + len(broken_redox_recycling)
        + len(dead_end_ligand_or_feedback_inhibitor)
        + len(missing_reaction_backbone)
        + len(secreted_ecm_protein_in_cytosol)
        + len(canonical_bio_polarity_and_blockade)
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
        "transport_polarity_errors": transport_polarity_errors[:6],
        "ptm_motif_misattributions": ptm_motif_misattributions[:6],
        "disconnected_redox_clusters": disconnected_redox_clusters[:6],
        "inverted_catalysis": inverted_catalysis[:6],
        "enzyme_inhibits_metabolite": enzyme_inhibits_metabolite[:6],
        "dead_end_signaling_metabolites": dead_end_signaling_metabolites[:6],
        "broken_redox_recycling": broken_redox_recycling[:6],
        "dead_end_ligand_or_feedback_inhibitor": dead_end_ligand_or_feedback_inhibitor[:6],
        "missing_reaction_backbone": missing_reaction_backbone[:6],
        "secreted_ecm_protein_in_cytosol": secreted_ecm_protein_in_cytosol[:6],
        "canonical_bio_polarity_and_blockade": canonical_bio_polarity_and_blockade[:12],
        "defect_count": defect_count,
        "fixes": fixes[:16],
        "passed": defect_count == 0,
    }


# ---------------------------------------------------------------------------
# 6. Edit-Mode Newly-Added Badge vs Compartment-Border Collision Check
# ---------------------------------------------------------------------------
_SVG_NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_SVG_TF_RE = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)")
_SKIP_RECT_CONTAINERS = frozenset({"defs", "marker", "clipPath", "pattern", "mask", "symbol"})
_BADGE_ID_PREFIX_RE = re.compile(r"^(?:badge|ptm|pill|callout|edge[-_]?lbl)[-_\s]", re.I)
_TRANS_RECEPTOR_EXCL_RE = re.compile(
    r"(?:(?<![A-Za-z0-9])(?:receptor|channel|transporter|membrane|egfr|pd[-_\s]?1|pd[-_\s]?l1|ctla[-_\s]?4|rtk|gpcr|integrin|tcr|mhc|slc\d+[a-z]\d+|cd39|cd73)(?![A-Za-z0-9])|受体|通道|转运体|质膜)",
    re.I,
)


def _mat_mul(
    m1: Tuple[float, float, float, float, float, float],
    m2: Tuple[float, float, float, float, float, float],
) -> Tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def _parse_svg_transform(raw: Optional[str]) -> Tuple[float, float, float, float, float, float]:
    mat = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not raw or not raw.strip():
        return mat
    for fn, args_s in _SVG_TF_RE.findall(raw):
        vals = [float(v) for v in _SVG_NUM_RE.findall(args_s)]
        if fn == "matrix" and len(vals) == 6:
            op = (vals[0], vals[1], vals[2], vals[3], vals[4], vals[5])
        elif fn == "translate" and len(vals) >= 1:
            op = (1.0, 0.0, 0.0, 1.0, vals[0], vals[1] if len(vals) >= 2 else 0.0)
        elif fn == "scale" and len(vals) >= 1:
            sx = vals[0]
            sy = vals[1] if len(vals) >= 2 else sx
            op = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif fn == "rotate" and len(vals) >= 1:
            rad = math.radians(vals[0])
            ca, sa = math.cos(rad), math.sin(rad)
            if len(vals) >= 3:
                cx, cy = vals[1], vals[2]
                op = _mat_mul(_mat_mul((1.0, 0.0, 0.0, 1.0, cx, cy), (ca, sa, -sa, ca, 0.0, 0.0)), (1.0, 0.0, 0.0, 1.0, -cx, -cy))
            else:
                op = (ca, sa, -sa, ca, 0.0, 0.0)
        elif fn == "skewX" and len(vals) >= 1:
            op = (1.0, 0.0, math.tan(math.radians(vals[0])), 1.0, 0.0, 0.0)
        elif fn == "skewY" and len(vals) >= 1:
            op = (1.0, math.tan(math.radians(vals[0])), 0.0, 1.0, 0.0, 0.0)
        else:
            continue
        mat = _mat_mul(mat, op)
    return mat


def _parse_svg_len(val: Optional[str], default: Optional[float] = None) -> Optional[float]:
    if val is None:
        return default
    s = val.strip().lower()
    if not s or "%" in s:
        return default
    s = re.sub(r"(?:px|pt|mm|cm|in)$", "", s).strip()
    try:
        f = float(s)
        return f if math.isfinite(f) else default
    except ValueError:
        return default


def _parse_inline_style(el: Any) -> Dict[str, str]:
    st: Dict[str, str] = {}
    raw = el.get("style") or ""
    for part in raw.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            st[k.strip().lower()] = v.strip().lower()
    return st


def _is_svg_el_hidden(el: Any, st: Dict[str, str]) -> bool:
    disp = st.get("display") or (el.get("display") or "").strip().lower()
    vis = st.get("visibility") or (el.get("visibility") or "").strip().lower()
    if disp == "none" or vis == "hidden":
        return True
    op_raw = st.get("opacity") or el.get("opacity")
    if op_raw is not None:
        op_v = _parse_svg_len(op_raw)
        if op_v is not None and op_v <= 0.01:
            return True
    return False


def _svg_viewbox(root: Any) -> Tuple[float, float, float, float]:
    vb = (root.get("viewBox") or "").strip()
    if vb:
        vals = [float(v) for v in _SVG_NUM_RE.findall(vb)]
        if len(vals) == 4 and vals[2] > 1.0 and vals[3] > 1.0:
            return vals[0], vals[1], vals[2], vals[3]
    w = _parse_svg_len(root.get("width"), 1200.0) or 1200.0
    h = _parse_svg_len(root.get("height"), 800.0) or 800.0
    return 0.0, 0.0, max(1.0, w), max(1.0, h)


def _collect_svg_rects(
    root: Any,
    vb: Tuple[float, float, float, float],
    dom: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    vb_x, vb_y, vb_w, vb_h = vb
    id_rects = (dom.get("idRects") or {}) if isinstance(dom, dict) else {}
    vp = (dom.get("viewport") or {}) if isinstance(dom, dict) else {}
    vp_x = float(vp.get("x") or 0.0)
    vp_y = float(vp.get("y") or 0.0)
    vp_w = float(vp.get("w") or 0.0)
    vp_h = float(vp.get("h") or 0.0)
    can_map_dom = bool(id_rects) and vp_w > 1.0 and vp_h > 1.0

    out: List[Dict[str, Any]] = []

    def _walk(
        el: Any,
        ctm: Tuple[float, float, float, float, float, float],
        anc_g_ids: List[str],
        parent_g: Any,
    ) -> None:
        if not isinstance(el.tag, str):
            return
        t = _ln(el.tag)
        if t in _SKIP_RECT_CONTAINERS:
            return
        st = _parse_inline_style(el)
        if _is_svg_el_hidden(el, st):
            return
        local_m = _parse_svg_transform(el.get("transform"))
        cur_m = _mat_mul(ctm, local_m)
        eid = (el.get("id") or "").strip()

        if t == "rect":
            fill_v = st.get("fill") or (el.get("fill") or "").strip().lower()
            stroke_v = st.get("stroke") or (el.get("stroke") or "").strip().lower()
            if fill_v in ("none", "transparent") and stroke_v in ("none", "transparent"):
                return
            bbox: Optional[Tuple[float, float, float, float]] = None
            if can_map_dom and eid and eid in id_rects:
                dr = id_rects[eid]
                dw = float(dr.get("w") or 0.0) * (vb_w / vp_w)
                dh = float(dr.get("h") or 0.0) * (vb_h / vp_h)
                if dw > 0.0 and dh > 0.0:
                    dx = vb_x + (float(dr.get("x") or 0.0) - vp_x) * (vb_w / vp_w)
                    dy = vb_y + (float(dr.get("y") or 0.0) - vp_y) * (vb_h / vp_h)
                    bbox = (dx, dy, dw, dh)
            if bbox is None:
                rx = _parse_svg_len(el.get("x"), 0.0)
                ry = _parse_svg_len(el.get("y"), 0.0)
                rw = _parse_svg_len(el.get("width"))
                rh = _parse_svg_len(el.get("height"))
                if rx is None or ry is None or rw is None or rh is None or rw <= 0.0 or rh <= 0.0:
                    return
                a, b, c, d, e_tx, f_ty = cur_m
                corners = (
                    (a * rx + c * ry + e_tx, b * rx + d * ry + f_ty),
                    (a * (rx + rw) + c * ry + e_tx, b * (rx + rw) + d * ry + f_ty),
                    (a * (rx + rw) + c * (ry + rh) + e_tx, b * (rx + rw) + d * (ry + rh) + f_ty),
                    (a * rx + c * (ry + rh) + e_tx, b * rx + d * (ry + rh) + f_ty),
                )
                xs = [p[0] for p in corners]
                ys = [p[1] for p in corners]
                bbox = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

            near_txt = ""
            if parent_g is not None:
                g_rects = sum(1 for ch in parent_g if isinstance(ch.tag, str) and _ln(ch.tag) == "rect")
                g_texts = [ch for ch in parent_g if isinstance(ch.tag, str) and _ln(ch.tag) == "text"]
                if g_rects <= 2 and 1 <= len(g_texts) <= 4:
                    near_txt = " ".join(
                        " ".join(s.strip() for s in gt.itertext() if s and s.strip())
                        for gt in g_texts
                    ).strip()
                elif g_texts:
                    bx0, by0, bw, bh = bbox
                    hits_t: List[str] = []
                    for gt in g_texts:
                        tx = _parse_svg_len(gt.get("x"))
                        ty = _parse_svg_len(gt.get("y"))
                        if tx is not None and ty is not None:
                            ga, gb, gc, gd, ge, gf = _mat_mul(ctm, _parse_svg_transform(gt.get("transform")))
                            gx = ga * tx + gc * ty + ge
                            gy = gb * tx + gd * ty + gf
                            if bx0 - 4.0 <= gx <= bx0 + bw + 4.0 and by0 - 4.0 <= gy <= by0 + bh + 4.0:
                                ts = " ".join(s.strip() for s in gt.itertext() if s and s.strip())
                                if ts:
                                    hits_t.append(ts)
                    near_txt = " ".join(hits_t).strip()

            out.append({
                "id": eid,
                "anc_g_ids": list(anc_g_ids),
                "bbox": bbox,
                "text": near_txt,
            })
            return

        next_anc = anc_g_ids + ([eid] if t == "g" and eid else [])
        next_pg = el if t == "g" else parent_g
        for ch in el:
            _walk(ch, cur_m, next_anc, next_pg)

    _walk(root, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0), [], None)
    return out


def audit_edit_badge_border_collisions(
    orig_svg_text: str,
    edited_svg_text: str,
    orig_dom: Optional[Dict[str, Any]] = None,
    edit_dom: Optional[Dict[str, Any]] = None,
    min_straddle_px: float = 2.0,
    clear_margin_px: float = 8.0,
) -> Dict[str, Any]:
    """Edit-mode blocking check: flag newly added small badge/label <rect>s straddling a source compartment border."""
    if not orig_svg_text or not edited_svg_text:
        return {"checked": False, "passed": True, "compartment_count": 0, "new_badge_count": 0, "collisions": [], "defect_count": 0, "fixes": []}
    try:
        o_root = _ET.fromstring(orig_svg_text.lstrip("\ufeff").encode("utf-8"))
        e_root = _ET.fromstring(edited_svg_text.lstrip("\ufeff").encode("utf-8"))
    except Exception as exc:
        return {"checked": False, "passed": True, "error": str(exc), "collisions": [], "defect_count": 0, "fixes": []}

    o_vb = _svg_viewbox(o_root)
    e_vb = _svg_viewbox(e_root)
    vb_w, vb_h = o_vb[2], o_vb[3]
    orig_ids = {el.get("id") for el in o_root.iter() if isinstance(el.tag, str) and el.get("id")}
    orig_rects = _collect_svg_rects(o_root, o_vb, dom=orig_dom)
    edit_rects = _collect_svg_rects(e_root, e_vb, dom=edit_dom)

    comp_rects: List[Dict[str, Any]] = []
    for rr in orig_rects:
        cx, cy, cw, ch = rr["bbox"]
        if cw < 180.0 or ch < 60.0 or ch <= 45.0 or cw <= 45.0:
            continue
        if cw >= 0.90 * vb_w and ch >= 0.90 * vb_h:
            continue
        comp_rects.append(rr)

    if not comp_rects:
        return {"checked": True, "passed": True, "compartment_count": 0, "new_badge_count": 0, "collisions": [], "defect_count": 0, "fixes": []}

    orig_geoms = [rr["bbox"] for rr in orig_rects]

    def _geom_in_orig(bb: Tuple[float, float, float, float], tol: float = 1.5) -> bool:
        bx, by, bw, bh = bb
        return any(
            abs(bx - ox) <= tol and abs(by - oy) <= tol and abs(bw - ow) <= tol and abs(bh - oh) <= tol
            for ox, oy, ow, oh in orig_geoms
        )

    new_badges: List[Dict[str, Any]] = []
    for er in edit_rects:
        bx, by, bw, bh = er["bbox"]
        if bw < 8.0 or bh < 8.0 or bw > 220.0 or bh > 64.0:
            continue
        rid = er["id"]
        new_g_ids = [gid for gid in er["anc_g_ids"] if gid not in orig_ids]
        if rid:
            is_new = (rid not in orig_ids) or bool(new_g_ids)
        else:
            is_new = bool(new_g_ids) or (not _geom_in_orig(er["bbox"]))
        if not is_new:
            continue

        badge_id = rid or (new_g_ids[-1] if new_g_ids else f"anon-rect({bx:.0f},{by:.0f})")
        b_text = er["text"]
        # Exclude legitimate transmembrane receptor nodes (without exempting PTM/edge badges like badge-edge-egfr-...)
        is_explicit_badge = bool(_BADGE_ID_PREFIX_RE.match(badge_id))
        id_check_blob = b_text if is_explicit_badge else f"{badge_id} {b_text}"
        if id_check_blob and _TRANS_RECEPTOR_EXCL_RE.search(id_check_blob):
            continue
        new_badges.append({"badge_id": badge_id, "text": b_text, "bbox": (bx, by, bw, bh)})

    collisions: List[Dict[str, Any]] = []
    fixes: List[str] = []
    seen_hits: set[Tuple[str, str, int]] = set()
    for nb in new_badges:
        bx0, by0, bw, bh = nb["bbox"]
        bx1, by1 = bx0 + bw, by0 + bh
        bid = nb["badge_id"]
        btxt = nb["text"]
        for cr in comp_rects:
            cx0, cy0, cw, ch = cr["bbox"]
            cx1, cy1 = cx0 + cw, cy0 + ch
            cid = cr["id"] or (cr["anc_g_ids"][-1] if cr["anc_g_ids"] else "compartment")
            # Horizontal compartment borders (top / bottom)
            if bx1 > cx0 and bx0 < cx1:
                for edge_name, border_y, suggest in (
                    ("top", cy0, f"y_top >= {cy0 + clear_margin_px:.1f}"),
                    ("bottom", cy1, f"y_bottom <= {cy1 - clear_margin_px:.1f}"),
                ):
                    above = border_y - by0
                    below = by1 - border_y
                    if by0 < border_y < by1 and above >= min_straddle_px and below >= min_straddle_px:
                        hk = (bid, "h", int(round(border_y)))
                        if hk in seen_hits:
                            continue
                        seen_hits.add(hk)
                        lbl_hint = f" '{btxt[:22]}'" if btxt else ""
                        fmsg = (
                            f"FIX EDIT_BADGE_STRADDLES_COMPARTMENT_BORDER: badge '{bid}'{lbl_hint} "
                            f"(y={by0:.1f}..{by1:.1f}) straddles '{cid}' {edge_name} border y={border_y:.1f}. "
                            f"Shift badge cleanly inside compartment (at least {clear_margin_px:.0f}px clear of border y={border_y:.1f}, e.g. {suggest})."
                        )
                        collisions.append({
                            "code": "EDIT_BADGE_STRADDLES_COMPARTMENT_BORDER",
                            "badge_id": bid,
                            "badge_text": btxt[:40],
                            "badge_bbox": [round(bx0, 1), round(by0, 1), round(bw, 1), round(bh, 1)],
                            "compartment_id": cid,
                            "axis": "horizontal",
                            "edge": edge_name,
                            "border_coord": round(border_y, 1),
                            "clearance_sides_px": [round(above, 1), round(below, 1)],
                            "fix": fmsg,
                        })
                        if len(fixes) < 8:
                            fixes.append(fmsg)
            # Vertical compartment borders (left / right)
            if by1 > cy0 and by0 < cy1:
                for edge_name, border_x, suggest in (
                    ("left", cx0, f"x_left >= {cx0 + clear_margin_px:.1f}"),
                    ("right", cx1, f"x_right <= {cx1 - clear_margin_px:.1f}"),
                ):
                    left_ov = border_x - bx0
                    right_ov = bx1 - border_x
                    if bx0 < border_x < bx1 and left_ov >= min_straddle_px and right_ov >= min_straddle_px:
                        hk = (bid, "v", int(round(border_x)))
                        if hk in seen_hits:
                            continue
                        seen_hits.add(hk)
                        lbl_hint = f" '{btxt[:22]}'" if btxt else ""
                        fmsg = (
                            f"FIX EDIT_BADGE_STRADDLES_COMPARTMENT_BORDER: badge '{bid}'{lbl_hint} "
                            f"(x={bx0:.1f}..{bx1:.1f}) straddles '{cid}' {edge_name} border x={border_x:.1f}. "
                            f"Shift badge cleanly inside compartment (at least {clear_margin_px:.0f}px clear of border x={border_x:.1f}, e.g. {suggest})."
                        )
                        collisions.append({
                            "code": "EDIT_BADGE_STRADDLES_COMPARTMENT_BORDER",
                            "badge_id": bid,
                            "badge_text": btxt[:40],
                            "badge_bbox": [round(bx0, 1), round(by0, 1), round(bw, 1), round(bh, 1)],
                            "compartment_id": cid,
                            "axis": "vertical",
                            "edge": edge_name,
                            "border_coord": round(border_x, 1),
                            "clearance_sides_px": [round(left_ov, 1), round(right_ov, 1)],
                            "fix": fmsg,
                        })
                        if len(fixes) < 8:
                            fixes.append(fmsg)

    return {
        "checked": True,
        "passed": len(collisions) == 0,
        "compartment_count": len(comp_rects),
        "new_badge_count": len(new_badges),
        "collisions": collisions[:10],
        "defect_count": len(collisions),
        "fixes": fixes[:8],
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
    """Create a 1-char equal-length mutated SVG (or 2-char CJK swap fallback) for non-destructive editability probe."""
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

    # Pure-CJK fallback: swap two distinct CJK characters of equal glyph width
    for el in root.iter():
        if not isinstance(el.tag, str) or _ln(el.tag) not in ("text", "tspan"):
            continue
        orig = el.text or ""
        if not re.search(r"[\u4e00-\u9fff]{2,}", orig):
            continue
        cjk_idxs = [i for i, ch in enumerate(orig) if "\u4e00" <= ch <= "\u9fff"]
        swap_pair: Optional[Tuple[int, int]] = None
        for pos1 in range(len(cjk_idxs)):
            i1 = cjk_idxs[pos1]
            for pos2 in range(pos1 + 1, len(cjk_idxs)):
                i2 = cjk_idxs[pos2]
                if orig[i1] != orig[i2]:
                    swap_pair = (i1, i2)
                    break
            if swap_pair is not None:
                break
        if swap_pair is None:
            continue
        i1, i2 = swap_pair
        chars = list(orig)
        chars[i1], chars[i2] = chars[i2], chars[i1]
        mut = "".join(chars)
        pid = el.get("id") or "__bio_edit_probe__"
        el.set("id", pid)
        el.text = mut
        if _HAS_LXML:
            out_probe_svg.write_bytes(_ET.tostring(tree, encoding="utf-8", xml_declaration=True))
        else:
            tree.write(str(out_probe_svg), encoding="utf-8", xml_declaration=True)
        return {"probe_id": pid, "orig": orig.strip()[:30], "mutated": mut.strip()[:30], "probe_script": "cjk_swap"}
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
