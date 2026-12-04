#!/usr/bin/env python3
"""Internal multi-format parsers for intake.py (PDF/OCR, tables, drawio, docx/pptx, json, svg, image).

Offline stdlib-fallback safe. Never imports network or LLM modules.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import html
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None  # type: ignore

try:
    import openpyxl
except ImportError:
    openpyxl = None  # type: ignore

try:
    from lxml import etree as _LXML
except ImportError:
    _LXML = None  # type: ignore

try:
    import yaml as _YAML
except ImportError:
    _YAML = None  # type: ignore

TIME_BUDGET_S = 24.0
DRAWINGS_ELAPSED_CAP_S = 8.0
DRAWINGS_SINGLE_PAGE_CAP_S = 0.8
KEY_SECTIONS_BUDGET_CHARS = 36_000
MAX_RENDER_CANDIDATES = 8

BIO_DOMAIN_CUES = re.compile(
    r"\b(protein|gene|pathway|kinase|receptor|membrane|cytosol|nucleus|mitochondri|phospho|"
    r"ubiquitin|apoptosis|ferroptosis|macrophage|fibrosis|synapse|cytokine|smad|tgf|gpx4|hif|nf-?kb|tcr|pd-?1|pd-?l1|"
    r"ctla-?4|treg|adenosine|cd39|cd73|a2ar|il-?10|ifng|gzmb|mhc|shp2|zap70|cd28|nfat|tox|blockade|exhaust|"
    r"inhibits?|activates?|translocat|promoter|atp|nadph|gsh|collagen|timp|mmp|itaconate|succinate|glycolysis)\b",
    re.I,
)
MECH_HEADING_CUES = re.compile(
    r"\b(mechanism|pathway|synapse|axis|cascade|regulation|suppression|blockade|critical|summary|"
    r"conclusion|reinvigorat|exhaust|signaling|metabolism|results|model|discussion|schematic)\b",
    re.I,
)
FIG_REF_RE = re.compile(
    r"(?:"
    r"\b(?:Extended\s+Data\s+Fig(?:ure)?\.?|Supplementary\s+Fig(?:ure)?\.?|Supp\.?\s+Fig(?:ure)?\.?|"
    r"Fig(?:ure)?\.?|Scheme|Model|Schematic)\s*(S?\d+[A-Za-z]?)"
    r"|图\s*(\d+[A-Za-z]?)"
    r")",
    re.I,
)
CAPTION_START_RE = re.compile(
    r"^\s*(?:"
    r"(?:Extended\s+Data\s+|Supplementary\s+|Supp\.?\s+)?(?:Fig(?:ure)?\.?|Scheme|Model|Schematic)\s*S?\d+[A-Za-z]?"
    r"(?:\s*[.:—\-|]|\s+[A-Z])"
    r"|图\s*\d+[A-Za-z]?\s*[.:：—\-|\s]"
    r")",
    re.I,
)
CAPTION_INLINE_RE = re.compile(
    r"\b(?:Extended\s+Data\s+Fig(?:ure)?\.?|Supplementary\s+Fig(?:ure)?\.?|"
    r"Fig(?:ure)?\.?|Scheme|Model|Schematic)\s*S?\d+[A-Za-z]?\s*[.:—\-|]"
    r"|图\s*\d+[A-Za-z]?\s*[.:：—\-|]",
    re.I,
)
MECH_VISUAL_CUES_RE = re.compile(
    r"\b(model|mechanism|pathway|schematic|signaling|working\s+model|proposed\s+model|graphical\s+abstract|cascade|synapse)\b"
    r"|机制|通路|模式图|示意图",
    re.I,
)
DISCUSSION_CUES_RE = re.compile(
    r"\b(discussion|conclusions?|summary|concluding\s+remarks|working\s+model|proposed\s+model)\b|讨论|结论|总结",
    re.I,
)
RESULTS_HEADING_RE = re.compile(r"(?:^|\n)\s*(?:\d+\.?\s*)?(?:results|findings|mechanism|signaling|结果)\b", re.I)
REF_HEADING_RE = re.compile(r"(?:^|\n)\s*(?:references|bibliography|acknowledg?ements?|author\s+contributions?|参考文献)\b", re.I)
METHODS_HEADING_RE = re.compile(r"(?:^|\n)\s*(?:star\s+methods|materials?\s+and\s+methods|experimental\s+procedures?|methods)\b", re.I)
REL_ACTION_RE = re.compile(
    r"(->|→|inhibits?|activates?|blocks?|binds?|recruits?|phosphorylates?|suppresses?|promotes?|induces?|translocates?|catalyzes?)",
    re.I,
)
NA_STRINGS = {"", "na", "n/a", "nan", "null", "none", "missing", "-"}


def _sha8(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        h.update(f.read(65536))
    return h.hexdigest()[:8]


def _read_text_multi(path: Path, max_bytes: int = 2_000_000) -> str:
    raw = path.read_bytes()[:max_bytes]
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def _parse_yaml_subset(text: str) -> Any:
    """Pure-stdlib YAML subset parser fallback (handles nested maps, lists, scalars)."""
    if _YAML is not None:
        try:
            return _YAML.safe_load(text)
        except Exception:
            pass
    root: Dict[str, Any] = {}
    cur_list: Optional[List[Any]] = None
    cur_key: Optional[str] = None
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        stripped = line.lstrip()
        if stripped.startswith("- "):
            val = stripped[2:].strip().strip('"').strip("'")
            if cur_key is not None:
                if not isinstance(root.get(cur_key), list):
                    root[cur_key] = []
                root[cur_key].append(val)
            else:
                if cur_list is None:
                    cur_list = []
                    root["_items"] = cur_list
                cur_list.append(val)
        elif ":" in stripped:
            k, v = stripped.split(":", 1)
            k = k.strip().strip('"').strip("'")
            v = v.strip().strip('"').strip("'")
            if v == "":
                cur_key = k
                root[k] = []
            else:
                cur_key = None
                root[k] = v
    return root


def _extract_figure_refs(text: str) -> Dict[str, Any]:
    """Extract page hints (page N / p. N) and figure/scheme/model refs (Fig/Extended Data/Supp/Scheme/Model/CJK)."""
    pages: List[int] = []
    for m in re.finditer(r"\b(?:page|p\.?|pg\.?)\s*(\d{1,3})\b", text, re.I):
        n = int(m.group(1))
        if 1 <= n <= 500 and n not in pages:
            pages.append(n)

    fig_refs: List[str] = []
    fig_tokens: List[str] = []
    for m in FIG_REF_RE.finditer(text):
        full = re.sub(r"\s+", " ", m.group(0)).strip()
        num = (m.group(1) or m.group(2) or "").strip()
        if full and full not in fig_refs:
            fig_refs.append(full)
        if num:
            norm_tok = re.sub(r"\s+", " ", full.lower()).replace(".", "")
            if norm_tok not in fig_tokens:
                fig_tokens.append(norm_tok)
    return {"pages": pages, "fig_refs": fig_refs[:20], "fig_tokens": fig_tokens[:20]}


def _run_tesseract(img_path: Path, timeout_s: float = 6.0) -> str:
    tess = shutil.which("tesseract")
    if not tess:
        return ""
    try:
        p = subprocess.run(
            [tess, str(img_path), "stdout", "--psm", "6"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_s,
        )
        if p.returncode == 0:
            return p.stdout.strip()
    except Exception:
        pass
    return ""


def _extract_page_captions(txt: str) -> List[str]:
    """Extract figure/scheme/model caption paragraphs from a page's text."""
    lines = txt.splitlines()
    captions: List[str] = []
    seen: set[str] = set()
    i = 0
    while i < len(lines):
        ln = lines[i].strip()
        if ln and (CAPTION_START_RE.match(ln) or CAPTION_INLINE_RE.search(ln[:90])):
            buf = [ln]
            j = i + 1
            while j < len(lines) and len(buf) < 9:
                nxt = lines[j].strip()
                if not nxt:
                    break
                if CAPTION_START_RE.match(nxt) or REF_HEADING_RE.match(nxt) or RESULTS_HEADING_RE.match(nxt):
                    break
                buf.append(nxt)
                j += 1
            cap = re.sub(r"\s+", " ", " ".join(buf)).strip()[:650]
            key = cap[:80].lower()
            if len(cap) >= 14 and key not in seen:
                seen.add(key)
                captions.append(cap)
            i = j
        else:
            i += 1
    return captions


def _is_references_page(txt: str, pno: int, n_pages: int) -> bool:
    """Detect bibliography/reference pages so citations do not crowd out Results/Model/Discussion."""
    if not txt.strip():
        return False
    lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
    if not lines:
        return False
    head = "\n".join(lines[:6])
    has_ref_hdr = bool(REF_HEADING_RE.search(head))
    # Count citation-like lines (e.g. "1. Smith et al. (2021)" or "Author, A. B. ... 2020; ...")
    cite_lines = sum(
        1 for ln in lines
        if re.search(r"(?:et\s+al\.|\(\d{4}\)|;\s*\d+:\s*\d+|doi:|10\.\d{4}/|^\[\d+\]|^\d+\.\s+[A-Z][a-z]+,?\s+[A-Z])", ln)
    )
    ratio = cite_lines / max(1, len(lines))
    if has_ref_hdr and ratio >= 0.25:
        return True
    if pno > max(3, n_pages // 2) and len(lines) >= 8 and ratio >= 0.45:
        return True
    return False


def _matches_hint_figure(txt: str, hint_tokens: List[str]) -> bool:
    if not hint_tokens or not txt:
        return False
    norm_txt = re.sub(r"\s+", " ", txt.lower()).replace(".", "")
    for tok in hint_tokens:
        if tok and tok in norm_txt:
            return True
        # Also match base figure number without panel letter (e.g. "fig 3a" -> "fig 3" / "figure 3")
        m = re.match(r"^(extended data fig(?:ure)?|supplementary fig(?:ure)?|supp fig(?:ure)?|fig(?:ure)?|scheme|model|schematic|图)\s*(s?\d+)", tok)
        if m:
            kind, num = m.group(1), m.group(2)
            if kind.startswith("fig"):
                if re.search(rf"\bfig(?:ure)?\s*{re.escape(num)}\b", norm_txt):
                    return True
            elif f"{kind} {num}" in norm_txt or f"{kind}{num}" in norm_txt:
                return True
    return False


def _fmt_page_ranges(pages: List[int]) -> str:
    """Format sorted page numbers into compact ranges (e.g. [1,2,3,5,7,8,9] -> '1-3,5,7-9')."""
    if not pages:
        return ""
    sp = sorted(set(pages))
    ranges: List[str] = []
    start = prev = sp[0]
    for p in sp[1:]:
        if p == prev + 1:
            prev = p
        else:
            ranges.append(f"{start}-{prev}" if prev > start else str(start))
            start = prev = p
    ranges.append(f"{start}-{prev}" if prev > start else str(start))
    return ",".join(ranges)


def _parse_pdf(
    pdf_path: Path,
    work_dir: Path,
    hint_refs: Any,
    explicit_ocr_pages: List[int],
    t_start: float,
    rel: Optional[str] = None,
) -> Dict[str, Any]:
    file_label = rel or pdf_path.name
    size = pdf_path.stat().st_size
    slug = f"{pdf_path.stem}_{_sha8(pdf_path)}"
    out_dir = work_dir / "intake" / "pdf" / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    # Support both legacy List[int] and upgraded Dict from _extract_figure_refs
    if isinstance(hint_refs, dict):
        hint_pages = [int(x) for x in (hint_refs.get("pages") or [])]
        hint_tokens = [str(x) for x in (hint_refs.get("fig_tokens") or [])]
    else:
        hint_pages = [int(x) for x in (hint_refs or [])]
        hint_tokens = []
    hint_pages_set = set(hint_pages)

    if size < 100 or not pdf_path.read_bytes()[:8].startswith(b"%PDF"):
        return {
            "file": file_label,
            "slug": slug,
            "corrupt": True,
            "error": f"Truncated or invalid PDF header ({size} bytes)",
            "pages": 0,
        }

    if fitz is None:
        return _parse_pdf_fallback(pdf_path, out_dir, slug, size, file_label)

    try:
        doc = fitz.open(str(pdf_path))
    except Exception as e:
        return {"file": file_label, "slug": slug, "corrupt": True, "error": f"PyMuPDF open failed: {e}", "pages": 0}

    try:
        n_pages = len(doc)
        if n_pages == 0:
            return {"file": file_label, "slug": slug, "corrupt": True, "error": "PDF has 0 pages", "pages": 0}

        pages_meta: List[Dict[str, Any]] = []
        full_chunks: List[str] = []
        render_candidates: List[Tuple[int, int, str]] = []  # (priority, page_1idx, reason)
        scan_pages: List[int] = []
        skip_drawings = False

        for idx in range(n_pages):
            pno = idx + 1
            pg = doc[idx]
            txt = pg.get_text("text") or ""
            imgs = pg.get_images(full=True)
            n_imgs = len(imgs)

            # Strict per-page time guard around pg.get_drawings() so vector-heavy PDFs NEVER starve rendering/OCR
            n_draw = 0
            if n_imgs == 0 and not skip_drawings:
                if (time.monotonic() - t_start) > DRAWINGS_ELAPSED_CAP_S:
                    skip_drawings = True
                else:
                    t_d0 = time.monotonic()
                    try:
                        n_draw = len(pg.get_drawings())
                    except Exception:
                        n_draw = 0
                    if (time.monotonic() - t_d0) > DRAWINGS_SINGLE_PAGE_CAP_S:
                        skip_drawings = True

            is_scan = len(txt.strip()) < 400
            if is_scan:
                scan_pages.append(pno)

            captions = _extract_page_captions(txt)
            has_cap = len(captions) > 0
            has_mech_cap = has_cap and any(MECH_VISUAL_CUES_RE.search(c) for c in captions)
            matches_hint_fig = has_cap and _matches_hint_figure("\n".join(captions), hint_tokens)
            if not matches_hint_fig and hint_tokens and (n_imgs > 0 or n_draw >= 25):
                matches_hint_fig = _matches_hint_figure(txt, hint_tokens)

            # Candidate figure page prioritization across ENTIRE PDF (not just first 6 pages!)
            if pno in hint_pages_set:
                render_candidates.append((0, pno, "workorder_hint"))
            elif matches_hint_fig:
                render_candidates.append((0, pno, "hint_fig_caption"))
            elif has_mech_cap:
                render_candidates.append((1, pno, f"mech_fig_caption_imgs={n_imgs}"))
            elif has_cap and (n_imgs > 0 or n_draw >= 25 or skip_drawings):
                render_candidates.append((2, pno, f"fig_caption_imgs={n_imgs}"))
            elif has_cap:
                render_candidates.append((2, pno, "fig_caption"))
            elif is_scan:
                render_candidates.append((3, pno, "suspected_scan"))
            elif n_imgs > 0 or n_draw >= 25:
                render_candidates.append((4, pno, f"visual_imgs={n_imgs}_draw={n_draw}"))

            first_line = next((ln.strip() for ln in txt.splitlines() if ln.strip()), "")[:110]
            bio_hits = sorted(set(m.group(0) for m in BIO_DOMAIN_CUES.finditer(txt)))[:8]
            pages_meta.append({
                "page": pno,
                "chars": len(txt),
                "images": n_imgs,
                "drawings": n_draw,
                "suspected_scan": is_scan,
                "heading": first_line,
                "bio_hits": bio_hits,
                "captions": captions,
                "matches_hint_fig": matches_hint_fig,
                "text": txt,
                "ocr_text": "",
                "rendered_png": None,
                "extracted_images": [],
            })
            full_chunks.append(f"=== PAGE {pno} (chars={len(txt)}, imgs={n_imgs}, draw={n_draw}) ===\n{txt}")

        # Render up to 8 priority pages + extract embedded images within 24s hard budget
        render_candidates.sort(key=lambda x: (x[0], x[1]))
        chosen: List[Tuple[int, str]] = []
        seen_p: set[int] = set()
        for pno in explicit_ocr_pages:
            if 1 <= pno <= n_pages and pno not in seen_p:
                chosen.append((pno, "explicit_ocr"))
                seen_p.add(pno)
        for _prio, pno, reason in render_candidates:
            if len(chosen) >= MAX_RENDER_CANDIDATES:
                break
            if pno not in seen_p:
                chosen.append((pno, reason))
                seen_p.add(pno)

        ocr_done = 0
        rendered_summary: List[str] = []
        for pno, reason in chosen:
            if time.monotonic() - t_start > TIME_BUDGET_S:
                break
            pg = doc[pno - 1]
            dpi = 180 if (pno in scan_pages or pno in explicit_ocr_pages) else 150
            png_path = out_dir / f"page_{pno}.png"
            pg.get_pixmap(dpi=dpi, alpha=False).save(str(png_path))
            pm = pages_meta[pno - 1]
            pm["rendered_png"] = str(png_path)
            rendered_summary.append(f"p{pno}({reason})")

            for img_i, img_info in enumerate(pg.get_images(full=True)[:3]):
                try:
                    xref = img_info[0]
                    base_img = doc.extract_image(xref)
                    if base_img and base_img.get("image"):
                        ext = base_img.get("ext", "png")
                        ip = out_dir / f"p{pno}_img{img_i}.{ext}"
                        ip.write_bytes(base_img["image"])
                        pm["extracted_images"].append(str(ip))
                except Exception:
                    pass

            if (pno in scan_pages or pno in explicit_ocr_pages) and ocr_done < 3:
                rem = TIME_BUDGET_S - (time.monotonic() - t_start)
                if rem > 2.5:
                    ocr_txt = _run_tesseract(png_path, timeout_s=min(6.0, rem - 1.0))
                    if ocr_txt:
                        ocr_done += 1
                        pm["ocr_text"] = ocr_txt
                        (out_dir / f"ocr_page_{pno}.txt").write_text(ocr_txt + "\n", encoding="utf-8", newline="\n")
                        full_chunks.append(f"=== PAGE {pno} OCR ===\n{ocr_txt}")
                        # Also capture any captions discovered inside OCR text
                        ocr_caps = _extract_page_captions(ocr_txt)
                        if ocr_caps:
                            pm["captions"] = list(dict.fromkeys(pm["captions"] + ocr_caps))

        (out_dir / "pages_text.json").write_text(
            json.dumps(pages_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n",
        )
        full_text_str = "\n\n".join(full_chunks)
        (out_dir / "full_text.txt").write_text(full_text_str + "\n", encoding="utf-8", newline="\n")

        # Score-ranked, section-balanced digest (36,000-char budget) for multi-page PDFs (>4 pages)
        key_sections_path: Optional[str] = None
        key_section_pages: List[int] = []
        dropped_pages: List[int] = []
        if n_pages > 4:
            key_sections_path, key_section_pages, dropped_pages = _build_key_sections_digest(
                pdf_path=pdf_path,
                out_dir=out_dir,
                pages_meta=pages_meta,
                n_pages=n_pages,
                seen_p=seen_p,
                hint_pages_set=hint_pages_set,
            )

        key_pages = [
            {
                "p": pm["page"],
                "chars": pm["chars"],
                "imgs": pm["images"],
                "scan": pm["suspected_scan"],
                "ocr_chars": len(pm["ocr_text"]),
                "captions": len(pm["captions"]),
                "head": pm["heading"][:70],
            }
            for pm in pages_meta
            if pm["images"] > 0 or pm["suspected_scan"] or pm["page"] in seen_p or pm["page"] in key_section_pages or pm["page"] <= 2
        ]
        return {
            "file": file_label,
            "slug": slug,
            "corrupt": False,
            "pages": n_pages,
            "total_chars": sum(pm["chars"] for pm in pages_meta),
            "scan_pages": scan_pages,
            "rendered_pages": rendered_summary,
            "ocr_pages_done": ocr_done,
            "drawings_guard_triggered": skip_drawings,
            "key_pages": key_pages[:12],
            "key_sections_path": key_sections_path,
            "key_section_pages": key_section_pages,
            "dropped_pages": dropped_pages,
            "text_dir": str(out_dir),
            "sample_text": full_text_str[:6000],
        }
    finally:
        doc.close()


def _build_key_sections_digest(
    pdf_path: Path,
    out_dir: Path,
    pages_meta: List[Dict[str, Any]],
    n_pages: int,
    seen_p: set[int],
    hint_pages_set: set[int],
) -> Tuple[str, List[int], List[int]]:
    """Build score-ranked, section-balanced key_sections.txt (budget=36,000 chars) sorted in reading order."""
    budget_chars = KEY_SECTIONS_BUDGET_CHARS

    def _page_block(pm: Dict[str, Any], max_chars: Optional[int] = None) -> str:
        hdr = f"=== PAGE {pm['page']} (imgs={pm['images']}, bio_hits={len(pm['bio_hits'])}) ==="
        body = pm["text"].strip()
        ocr = f"\n--- PAGE {pm['page']} OCR ---\n{pm['ocr_text'].strip()}" if pm["ocr_text"] else ""
        full = f"{hdr}\n{body}{ocr}"
        if max_chars is not None and len(full) > max_chars:
            keep_ocr = ocr[: min(len(ocr), max(400, max_chars // 3))] if ocr else ""
            body_cap = max(500, max_chars - len(hdr) - len(keep_ocr) - 24)
            full = f"{hdr}\n{body[:body_cap]}\n...[TRIMMED]{keep_ocr}"
        return full

    # Short <= 6p PDFs (e.g. 5-6p manuscripts): include ALL pages if they fit inside 36K (zero omitted pages!)
    if n_pages <= 6:
        all_blocks = [_page_block(pm) for pm in pages_meta]
        hdr_short = f"# Key Mechanistic & Visual Pages Digest ({pdf_path.name}, {n_pages}/{n_pages} pages selected)\n"
        if len(hdr_short) + sum(len(b) + 2 for b in all_blocks) <= budget_chars:
            ks_file = out_dir / "key_sections.txt"
            ks_file.write_text("\n\n".join([hdr_short] + all_blocks) + "\n", encoding="utf-8", newline="\n")
            return str(ks_file), [pm["page"] for pm in pages_meta], []

    # Collect ALL figure captions/legends across ALL pages first so late legends are NEVER dropped
    all_caption_lines: List[str] = []
    for pm in pages_meta:
        for cap in pm.get("captions") or []:
            all_caption_lines.append(f"[p.{pm['page']}] {cap}")
    captions_block = ""
    if all_caption_lines:
        cap_hdr = "=== EXTRACTED FIGURE CAPTIONS / LEGENDS (ALL PAGES) ==="
        cap_buf = [cap_hdr]
        cap_used = len(cap_hdr)
        for cl in all_caption_lines:
            if cap_used + len(cl) + 1 > 7_000:
                cap_buf.append("...[MORE CAPTIONS IN full_text.txt]")
                break
            cap_buf.append(cl)
            cap_used += len(cl) + 1
        captions_block = "\n".join(cap_buf)

    # Score every page with section awareness (Title/Abstract, Results/Mechanism/Model, Legends, Discussion vs Refs)
    scored: List[Tuple[float, int, Dict[str, Any], Dict[str, bool]]] = []
    for pm in pages_meta:
        pno = pm["page"]
        txt = pm["text"]
        txt_low = txt.lower()
        uniq_bio = len(set(m.group(0).lower() for m in BIO_DOMAIN_CUES.finditer(txt)))
        mech_hits = len(set(m.group(0).lower() for m in MECH_HEADING_CUES.finditer(txt[:500])))
        has_rel = len(REL_ACTION_RE.findall(txt))
        has_cap = bool(pm.get("captions"))
        has_mech_cap = has_cap and any(MECH_VISUAL_CUES_RE.search(c) for c in pm["captions"])
        is_ref = _is_references_page(txt, pno, n_pages)
        is_disc = (not is_ref) and bool(DISCUSSION_CUES_RE.search(txt[:900]))
        is_res = (not is_ref) and bool(RESULTS_HEADING_RE.search(txt[:900]))
        is_meth_only = (not is_ref) and (not is_res) and (not is_disc) and (not has_cap) and bool(METHODS_HEADING_RE.search(txt[:500]))
        score = (
            (18.0 if pm.get("matches_hint_fig") else 0.0)
            + (12.0 if pno in hint_pages_set or bool(pm["ocr_text"]) else 0.0)
            + (8.0 if pno in seen_p or pm["images"] > 0 else 0.0)
            + (9.0 if has_mech_cap else (6.0 if has_cap else 0.0))
            + (8.0 if "critical" in txt_low else 0.0)
            + (5.0 if is_res else 0.0)
            + (5.0 if is_disc else 0.0)
            + uniq_bio * 1.6
            + mech_hits * 2.5
            + min(10.0, has_rel * 1.4)
            + (4.0 if pno == 1 else 0.0)
            - (14.0 if is_ref else 0.0)
            - (6.0 if is_meth_only else 0.0)
        )
        flags = {
            "is_ref": is_ref,
            "is_disc": is_disc,
            "is_res": is_res,
            "has_cap": has_cap,
            "is_mech_dense": (not is_meth_only) and (has_rel >= 3 and uniq_bio >= 4),
            "is_visual": bool(pm["ocr_text"]) or (
                pno in seen_p and not is_meth_only and (has_cap or pno in hint_pages_set or bool(pm.get("matches_hint_fig")) or uniq_bio >= 4)
            ),
        }
        scored.append((score, pno, pm, flags))

    scores_only = sorted(s for s, _, _, _ in scored)
    med_score = scores_only[len(scores_only) // 2] if scores_only else 0.0

    # Tier 1: Mandatory balanced anchors (Page 1 Title/Abstract + Hinted/OCR + Best Discussion/Summary)
    ordered_candidates: List[Tuple[float, Dict[str, Any]]] = []
    chosen_ids: set[int] = set()

    def _add_cand(sc: float, pm: Dict[str, Any]) -> None:
        if pm["page"] not in chosen_ids:
            chosen_ids.add(pm["page"])
            ordered_candidates.append((sc, pm))

    # Page 1 anchor
    for s, pno, pm, _fl in scored:
        if pno == 1:
            _add_cand(s, pm)
            break
    # Hinted / OCR / matched-figure anchors
    for s, pno, pm, _fl in sorted(scored, key=lambda x: (-x[0], x[1])):
        if pno in hint_pages_set or pm.get("matches_hint_fig") or bool(pm["ocr_text"]):
            _add_cand(s, pm)
    # Highest-scoring Discussion / Summary page anchor
    disc_cands = [(s, pno, pm) for s, pno, pm, fl in scored if fl["is_disc"] and pno not in chosen_ids]
    if disc_cands:
        disc_cands.sort(key=lambda x: (-x[0], x[1]))
        _add_cand(disc_cands[0][0], disc_cands[0][2])

    # Tier 2: Score-ranked Results / Mechanism / Pathway / Model / Figure pages (descending score!)
    for s, pno, pm, fl in sorted(scored, key=lambda x: (-x[0], x[1])):
        if pno in chosen_ids or fl["is_ref"]:
            continue
        if fl["is_visual"] or fl["has_cap"] or fl["is_res"] or fl["is_disc"] or fl["is_mech_dense"] or s >= max(7.0, med_score + 4.5):
            _add_cand(s, pm)

    if len(ordered_candidates) < 2:
        for s, pno, pm, _fl in sorted(scored, key=lambda x: (-x[0], x[1]))[:6]:
            _add_cand(s, pm)

    # Budgeted selection in priority/score order (never ascending page truncation!)
    cap_cost = (len(captions_block) + 4) if captions_block else 0
    page_budget = max(8_000, budget_chars - cap_cost - 240)
    raw_total = sum(len(_page_block(pm)) + 2 for _, pm in ordered_candidates)
    per_page_cap: Optional[int] = None
    if raw_total > page_budget:
        target_pages = max(4, min(len(ordered_candidates), 10))
        per_page_cap = max(2400, min(6200, page_budget // target_pages))

    selected_blocks: List[Tuple[int, str]] = []
    used = 0
    for _sc, pm in ordered_candidates:
        rem = page_budget - used
        if rem < 650 and selected_blocks:
            break
        cap_for_this = min(per_page_cap, rem) if per_page_cap is not None else (rem if used + len(_page_block(pm)) > page_budget else None)
        blk = _page_block(pm, max_chars=cap_for_this)
        selected_blocks.append((pm["page"], blk))
        used += len(blk) + 2

    # Sort selected pages back into ascending reading order!
    selected_blocks.sort(key=lambda x: x[0])
    key_section_pages = [p for p, _ in selected_blocks]
    key_set = set(key_section_pages)
    dropped_pages = [p for p in range(1, n_pages + 1) if p not in key_set]

    omitted_note = f"; omitted_p=[{_fmt_page_ranges(dropped_pages)}] (see full_text.txt)" if dropped_pages else ""
    header = (
        f"# Key Mechanistic, Results, Legend & Discussion Digest "
        f"({pdf_path.name}, {len(key_section_pages)}/{n_pages} pages selected{omitted_note})\n"
    )
    ks_parts = [header] + [blk for _, blk in selected_blocks]
    if captions_block:
        ks_parts.append(captions_block)

    ks_file = out_dir / "key_sections.txt"
    ks_file.write_text("\n\n".join(ks_parts) + "\n", encoding="utf-8", newline="\n")
    return str(ks_file), key_section_pages, dropped_pages


def _parse_pdf_fallback(
    pdf_path: Path,
    out_dir: Path,
    slug: str,
    size: int,
    file_label: Optional[str] = None,
) -> Dict[str, Any]:
    label = file_label or pdf_path.name
    txt = ""
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        try:
            p = subprocess.run(
                [pdftotext, str(pdf_path), "-"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            )
            if p.returncode == 0:
                txt = p.stdout
        except Exception:
            txt = ""
    if not txt:
        return {"file": label, "slug": slug, "corrupt": True, "error": "No PDF parser succeeded", "pages": 0}
    (out_dir / "full_text.txt").write_text(txt, encoding="utf-8", newline="\n")
    return {
        "file": label, "slug": slug, "corrupt": False, "pages": max(1, txt.count("\f") + 1),
        "total_chars": len(txt), "scan_pages": [], "rendered_pages": [], "ocr_pages_done": 0,
        "dropped_pages": [], "text_dir": str(out_dir), "sample_text": txt[:6000],
    }


def _profile_rows(headers: List[str], rows: List[List[Any]]) -> Dict[str, Any]:
    na_rows: List[str] = []
    num_stats: Dict[str, Dict[str, Any]] = {}
    for ci, h in enumerate(headers):
        vals: List[float] = []
        na_cnt = 0
        for r in rows:
            cell = r[ci] if ci < len(r) else ""
            s = "" if cell is None else str(cell).strip()
            if s.lower() in NA_STRINGS:
                na_cnt += 1
                if r and str(r[0]).strip():
                    na_rows.append(f"{r[0]}:{h}=NA")
                continue
            try:
                vals.append(float(s))
            except Exception:
                pass
        if vals:
            num_stats[h] = {"min": round(min(vals), 4), "max": round(max(vals), 4), "n": len(vals), "na": na_cnt}
    return {
        "columns": headers,
        "row_count": len(rows),
        "numeric_columns": num_stats,
        "na_cells": na_rows[:12],
        "preview_rows": rows[:8],
    }


def _unique_output_path(base_dir: Path, filename: str, source_path: Path) -> Path:
    base_dir.mkdir(parents=True, exist_ok=True)
    cand = base_dir / filename
    src_id = os.path.abspath(str(source_path))
    if not cand.exists():
        return cand
    try:
        if cand.suffix == ".json":
            existing = json.loads(cand.read_text(encoding="utf-8", errors="replace"))
            if isinstance(existing, dict) and existing.get("source_path") == src_id:
                return cand
    except Exception:
        pass
    h = hashlib.sha1(src_id.encode("utf-8", errors="replace")).hexdigest()[:8]
    return base_dir / f"{cand.stem}_{h}{cand.suffix}"


def _unique_table_json_path(path: Path, work_dir: Path) -> Path:
    return _unique_output_path(work_dir / "intake" / "tables", f"{path.stem}.json", path)


def _parse_csv_tsv(path: Path, work_dir: Path, rel: Optional[str] = None) -> Dict[str, Any]:
    label = rel or path.name
    txt = _read_text_multi(path)
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    reader = list(csv.reader(txt.splitlines(), delimiter=delim))
    if not reader:
        return {"file": label, "corrupt": True, "error": "Empty table"}
    headers = [c.strip() for c in reader[0]]
    rows = reader[1:]
    prof = _profile_rows(headers, rows)
    out_p = _unique_table_json_path(path, work_dir)
    out_p.write_text(
        json.dumps(
            {"file": label, "source_path": os.path.abspath(str(path)), "headers": headers, "rows": rows},
            ensure_ascii=False, indent=2,
        ) + "\n",
        encoding="utf-8", newline="\n",
    )
    prof["file"] = label
    prof["json_path"] = str(out_p)
    return prof


def _parse_xlsx_stdlib(path: Path) -> Dict[str, Tuple[List[str], List[List[Any]]]]:
    """Pure-stdlib zipfile + XML fallback parser for .xlsx (zero third-party dependency)."""
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    sheets_out: Dict[str, Tuple[List[str], List[List[Any]]]] = {}
    with zipfile.ZipFile(path, "r") as zf:
        shared: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sr = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sr.findall(".//s:si", ns):
                shared.append("".join(t.text or "" for t in si.findall(".//s:t", ns)))
        sheet_names: List[str] = []
        if "xl/workbook.xml" in zf.namelist():
            wb_r = ET.fromstring(zf.read("xl/workbook.xml"))
            for sh in wb_r.findall(".//s:sheet", ns):
                sheet_names.append(sh.get("name") or f"Sheet{len(sheet_names) + 1}")

        def _sheet_sort_key(name: str) -> Tuple[int, str]:
            m = re.search(r"(\d+)", Path(name).stem)
            return (int(m.group(1)) if m else 10**9, name)

        sheet_files = sorted(
            (n for n in zf.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)),
            key=_sheet_sort_key,
        )
        for idx, sf in enumerate(sheet_files):
            sname = sheet_names[idx] if idx < len(sheet_names) else Path(sf).stem
            root = ET.fromstring(zf.read(sf))
            all_rows: List[List[Any]] = []
            for row_el in root.findall(".//s:sheetData/s:row", ns):
                row_vals: List[Any] = []
                for c_el in row_el.findall("s:c", ns):
                    t_attr = c_el.get("t", "")
                    v_el = c_el.find("s:v", ns)
                    is_el = c_el.find("s:is", ns)
                    if t_attr == "s" and v_el is not None and v_el.text is not None:
                        val: Any = shared[int(v_el.text)] if int(v_el.text) < len(shared) else v_el.text
                    elif t_attr == "inlineStr" and is_el is not None:
                        val = "".join(t.text or "" for t in is_el.findall(".//s:t", ns))
                    elif v_el is not None and v_el.text is not None:
                        val = v_el.text
                    else:
                        val = ""
                    row_vals.append(val)
                if any(str(x).strip() for x in row_vals):
                    all_rows.append(row_vals)
            headers = [str(x).strip() for x in all_rows[0]] if all_rows else []
            sheets_out[sname] = (headers, all_rows[1:] if len(all_rows) > 1 else [])
    return sheets_out


def _parse_xlsx(path: Path, work_dir: Path, force_stdlib: bool = False, rel: Optional[str] = None) -> Dict[str, Any]:
    label = rel or path.name
    sheets_data: Dict[str, Tuple[List[str], List[List[Any]]]] = {}
    backend = "stdlib_zip_xml"
    if openpyxl is not None and not force_stdlib:
        wb = None
        try:
            wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
            for sname in wb.sheetnames:
                ws = wb[sname]
                raw_rows = [list(r) for r in ws.iter_rows(values_only=True) if any(x is not None and str(x).strip() for x in r)]
                headers = [str(x or "").strip() for x in raw_rows[0]] if raw_rows else []
                sheets_data[sname] = (headers, raw_rows[1:] if len(raw_rows) > 1 else [])
            backend = "openpyxl"
        except Exception:
            try:
                sheets_data = _parse_xlsx_stdlib(path)
            except Exception as e:
                return {"file": label, "corrupt": True, "error": f"xlsx parse error: {e}"}
        finally:
            if wb is not None:
                try:
                    wb.close()
                except Exception:
                    pass
    else:
        try:
            sheets_data = _parse_xlsx_stdlib(path)
        except Exception as e:
            return {"file": label, "corrupt": True, "error": f"xlsx parse error: {e}"}

    profiles: Dict[str, Any] = {}
    full_dump: Dict[str, Any] = {}
    for sname, (headers, rows) in sheets_data.items():
        profiles[sname] = _profile_rows(headers, rows)
        full_dump[sname] = {"headers": headers, "rows": rows}
    out_p = _unique_table_json_path(path, work_dir)
    out_p.write_text(
        json.dumps(
            {"file": label, "source_path": os.path.abspath(str(path)), "backend": backend, "sheets": full_dump},
            ensure_ascii=False, indent=2,
        ) + "\n",
        encoding="utf-8", newline="\n",
    )
    return {"file": label, "backend": backend, "sheets": profiles, "json_path": str(out_p)}


def _local_tag(tag: Any) -> str:
    return tag.split("}", 1)[1] if isinstance(tag, str) and "}" in tag else str(tag)


def _extract_docx_lines(root: ET.Element) -> List[str]:
    """Extract paragraphs and ' | '-separated table rows in reading order from word/document.xml."""
    lines: List[str] = []

    def _para_text(p_el: ET.Element) -> str:
        parts: List[str] = []
        for el in p_el.iter():
            lt = _local_tag(el.tag)
            if lt == "t" and el.text:
                parts.append(el.text)
            elif lt == "tab":
                parts.append("\t")
            elif lt in ("br", "cr"):
                parts.append(" ")
        return re.sub(r"\s+", " ", "".join(parts)).strip()

    body = None
    for el in root.iter():
        if _local_tag(el.tag) == "body":
            body = el
            break
    if body is None:
        chunks = [el.text.strip() for el in root.iter() if el.text and el.text.strip()]
        return [" ".join(chunks)] if chunks else []

    for child in list(body):
        lt = _local_tag(child.tag)
        if lt == "p":
            txt = _para_text(child)
            if txt:
                lines.append(txt)
        elif lt == "tbl":
            for tr in child.iter():
                if _local_tag(tr.tag) != "tr":
                    continue
                row_cells: List[str] = []
                for tc in list(tr):
                    if _local_tag(tc.tag) != "tc":
                        continue
                    cell_paras = [_para_text(p) for p in tc.iter() if _local_tag(p.tag) == "p"]
                    cell_txt = "; ".join(cp for cp in cell_paras if cp)
                    row_cells.append(cell_txt)
                if any(row_cells):
                    lines.append(" | ".join(row_cells))
    if not lines:
        chunks = [el.text.strip() for el in root.iter() if el.text and el.text.strip()]
        if chunks:
            lines.append(" ".join(chunks))
    return lines


def _extract_pptx_slide_lines(root: ET.Element) -> List[str]:
    """Extract structured paragraphs, ' | '-separated table rows, and bare <a:t> fallback from a slide XML."""
    lines: List[str] = []
    visited_t: set[int] = set()

    for tbl in root.iter():
        if _local_tag(tbl.tag) != "tbl":
            continue
        for tr in list(tbl):
            if _local_tag(tr.tag) != "tr":
                continue
            cells: List[str] = []
            for tc in list(tr):
                if _local_tag(tc.tag) != "tc":
                    continue
                t_parts: List[str] = []
                for t_el in tc.iter():
                    if _local_tag(t_el.tag) == "t" and t_el.text:
                        visited_t.add(id(t_el))
                        t_parts.append(t_el.text.strip())
                cells.append(" ".join(p for p in t_parts if p))
            if any(cells):
                lines.append(" | ".join(cells))

    for p_el in root.iter():
        if _local_tag(p_el.tag) != "p":
            continue
        t_parts = []
        for t_el in p_el.iter():
            if _local_tag(t_el.tag) == "t" and t_el.text and id(t_el) not in visited_t:
                visited_t.add(id(t_el))
                t_parts.append(t_el.text)
        txt = re.sub(r"\s+", " ", "".join(t_parts)).strip()
        if txt:
            lines.append(txt)

    # Capture any bare <a:t> not wrapped inside <a:p>/<a:tbl> (e.g. minimal slides)
    extra_parts: List[str] = []
    for el in root.iter():
        if _local_tag(el.tag) == "t" and el.text and el.text.strip() and id(el) not in visited_t:
            extra_parts.append(el.text.strip())
    if extra_parts:
        lines.append(" ".join(extra_parts))

    if not lines:
        chunks = [el.text.strip() for el in root.iter() if el.text and el.text.strip()]
        if chunks:
            lines.append(" ".join(chunks))
    return lines


def _parse_docx_pptx_stdlib(
    path: Path,
    work_dir: Path,
    rel: Optional[str] = None,
    t_start: Optional[float] = None,
) -> Dict[str, Any]:
    label = rel or path.name
    ext = path.suffix.lower()
    texts: List[str] = []
    media_files: List[str] = []
    slide_pngs: List[str] = []
    slides_count = 0

    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
            if ext == ".docx":
                if "word/document.xml" in names:
                    root = ET.fromstring(zf.read("word/document.xml"))
                    doc_lines = _extract_docx_lines(root)
                    if doc_lines:
                        texts.append("\n".join(doc_lines))
            elif ext == ".pptx":
                slide_entries: List[Tuple[int, str]] = []
                for n in names:
                    m = re.match(r"ppt/slides/slide(\d+)\.xml$", n)
                    if m:
                        slide_entries.append((int(m.group(1)), n))
                slide_entries.sort(key=lambda x: x[0])
                slides_count = len(slide_entries)
                for snum, sname in slide_entries:
                    root = ET.fromstring(zf.read(sname))
                    slines = _extract_pptx_slide_lines(root)
                    note_name = f"ppt/notesSlides/notesSlide{snum}.xml"
                    if note_name in names:
                        try:
                            nlines = _extract_pptx_slide_lines(ET.fromstring(zf.read(note_name)))
                            if nlines:
                                slines.append("[Notes] " + " ".join(nlines))
                        except Exception:
                            pass
                    body = "\n".join(slines) if slines else "(no text)"
                    texts.append(f"=== Slide {snum} ===\n{body}")

                # Extract embedded ppt/media/*.png|jpg|jpeg|svg into work/intake/pptx_media/
                media_dir = work_dir / "intake" / "pptx_media"
                total_media_bytes = 0
                for mname in sorted(names):
                    if not mname.startswith("ppt/media/"):
                        continue
                    mext = Path(mname).suffix.lower()
                    if mext not in (".png", ".jpg", ".jpeg", ".svg"):
                        continue
                    if len(media_files) >= 24 or total_media_bytes >= 20_000_000:
                        break
                    try:
                        blob = zf.read(mname)
                        total_media_bytes += len(blob)
                        media_dir.mkdir(parents=True, exist_ok=True)
                        mp = media_dir / f"{path.stem}_{Path(mname).name}"
                        mp.write_bytes(blob)
                        media_files.append(str(mp))
                    except Exception:
                        pass
    except Exception as e:
        return {"file": label, "corrupt": True, "error": str(e)}

    # Optional headless LibreOffice/soffice conversion for .pptx -> PDF + slide PNGs (15s timeout)
    if ext == ".pptx":
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        rem_ok = t_start is None or (time.monotonic() - t_start) < (TIME_BUDGET_S - 6.0)
        if soffice and rem_ok:
            conv_dir = work_dir / "intake" / "pptx_slides" / path.stem
            conv_dir.mkdir(parents=True, exist_ok=True)
            try:
                proc = subprocess.run(
                    [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(conv_dir), str(path)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
                )
                pdf_conv = conv_dir / f"{path.stem}.pdf"
                if proc.returncode == 0 and pdf_conv.exists() and fitz is not None:
                    sdoc = fitz.open(str(pdf_conv))
                    try:
                        for si in range(min(len(sdoc), 8)):
                            if t_start is not None and (time.monotonic() - t_start) > TIME_BUDGET_S:
                                break
                            spng = conv_dir / f"slide_{si + 1}.png"
                            sdoc[si].get_pixmap(dpi=150, alpha=False).save(str(spng))
                            slide_pngs.append(str(spng))
                    finally:
                        sdoc.close()
            except Exception:
                pass

    joined = "\n\n".join(texts)
    out_p = _unique_output_path(work_dir / "intake" / "docs", f"{path.stem}.txt", path)
    out_p.write_text(joined + "\n", encoding="utf-8", newline="\n")
    res: Dict[str, Any] = {"file": label, "chars": len(joined), "text_path": str(out_p), "preview": joined[:300]}
    if ext == ".pptx":
        res["slides_count"] = slides_count
        if media_files:
            res["media_files"] = media_files
        if slide_pngs:
            res["slide_pngs"] = slide_pngs
    return res


def _clean_drawio_label(raw_val: str) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", raw_val or ""))
    return re.sub(r"\s+", " ", txt).strip()


def _infer_drawio_polarity(style: str, label: str) -> Tuple[str, str, str, bool]:
    kv: Dict[str, str] = {}
    for part in (style or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            kv[k.strip().lower()] = v.strip()
    end_arrow = kv.get("endarrow", "classic")
    start_arrow = kv.get("startarrow", "none")
    dashed = kv.get("dashed", "0") == "1"
    ea_l = end_arrow.lower()
    sa_l = start_arrow.lower()
    end_fill = kv.get("endfill", "1")
    lbl_l = (label or "").lower()

    if ea_l in ("dash", "basedash", "tee", "tbar", "ermandone", "erone") or "-|" in lbl_l or "inhibit" in lbl_l:
        pol = "inhibition"
    elif ea_l in ("oval", "circle", "diamond", "diamondthin"):
        pol = "catalysis" if end_fill == "0" else "binding"
    elif sa_l not in ("", "none") and ea_l not in ("", "none"):
        pol = "reversible"
    elif ea_l == "none":
        pol = "association"
    else:
        pol = "activation"
    return pol, end_arrow, start_arrow, dashed


def _parse_drawio(path: Path, work_dir: Path, rel: Optional[str] = None) -> Dict[str, Any]:
    label = rel or path.name
    raw = _read_text_multi(path)
    labels: List[str] = []
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    pages_info: List[Dict[str, Any]] = []

    try:
        root = ET.fromstring(raw.encode("utf-8"))
        diagrams = root.findall(".//diagram")
        model_roots: List[Tuple[str, ET.Element]] = []
        if diagrams:
            for di, diag in enumerate(diagrams):
                dname = diag.get("name") or diag.get("id") or f"Page-{di + 1}"
                inner_xml = ""
                if len(diag) > 0:
                    inner_xml = ET.tostring(diag[0], encoding="unicode")
                elif (diag.text or "").strip():
                    txt_d = diag.text.strip()
                    try:
                        b64 = base64.b64decode(txt_d)
                        raw_inf = zlib.decompress(b64, -15)
                        inner_xml = urllib.parse.unquote(raw_inf.decode("utf-8", errors="replace"))
                    except Exception:
                        inner_xml = urllib.parse.unquote(txt_d)
                if inner_xml:
                    model_roots.append((dname, ET.fromstring(inner_xml.encode("utf-8"))))
        elif _local_tag(root.tag) == "mxGraphModel":
            model_roots.append(("Page-1", root))

        for dname, mroot in model_roots:
            graph_root = mroot.find("root")
            if graph_root is None:
                graph_root = mroot
            page_nodes = 0
            page_edges = 0
            for child in list(graph_root):
                ctag = _local_tag(child.tag)
                if ctag in ("object", "UserObject"):
                    cell = child.find("mxCell")
                    cid = child.get("id") or (cell.get("id") if cell is not None else "") or ""
                    raw_lbl = child.get("label") or (cell.get("value") if cell is not None else "") or ""
                    style = (cell.get("style") if cell is not None else "") or ""
                    parent = (cell.get("parent") if cell is not None else "") or ""
                    is_edge = (cell is not None and (cell.get("edge") == "1" or bool(cell.get("source")) or bool(cell.get("target"))))
                    is_vertex = (cell is not None and cell.get("vertex") == "1")
                    src = (cell.get("source") if cell is not None else "") or ""
                    tgt = (cell.get("target") if cell is not None else "") or ""
                    extra = {k: v for k, v in child.attrib.items() if k not in ("id", "label")}
                    wrapper_tag = ctag
                elif ctag == "mxCell":
                    cid = child.get("id") or ""
                    raw_lbl = child.get("value") or ""
                    style = child.get("style") or ""
                    parent = child.get("parent") or ""
                    is_edge = child.get("edge") == "1" or bool(child.get("source")) or bool(child.get("target"))
                    is_vertex = child.get("vertex") == "1"
                    src = child.get("source") or ""
                    tgt = child.get("target") or ""
                    extra = {}
                    wrapper_tag = "mxCell"
                else:
                    continue

                clean_lbl = _clean_drawio_label(raw_lbl)
                if clean_lbl:
                    labels.append(clean_lbl)

                if is_edge:
                    pol, ea, sa, dashed = _infer_drawio_polarity(style, clean_lbl)
                    edges.append({
                        "page": dname,
                        "id": cid,
                        "source": src,
                        "target": tgt,
                        "label": clean_lbl,
                        "parent": parent,
                        "style": style[:240],
                        "end_arrow": ea,
                        "start_arrow": sa,
                        "dashed": dashed,
                        "inferred_polarity": pol,
                    })
                    page_edges += 1
                elif is_vertex or (cid not in ("0", "1") and (clean_lbl or parent)):
                    is_cont = ("swimlane" in style.lower()) or ("container=1" in style.lower())
                    rec: Dict[str, Any] = {
                        "page": dname,
                        "id": cid,
                        "label": clean_lbl,
                        "parent": parent,
                        "wrapper": wrapper_tag,
                        "is_container": is_cont,
                        "style": style[:200],
                    }
                    if extra:
                        rec["attrs"] = extra
                    nodes.append(rec)
                    page_nodes += 1
            pages_info.append({"name": dname, "nodes": page_nodes, "edges": page_edges})
    except Exception as e:
        return {"file": label, "corrupt": True, "error": str(e)}

    # Build container hierarchy & resolve source/target labels on edges
    id_to_label = {n["id"]: n["label"] for n in nodes if n.get("id")}
    hierarchy: Dict[str, List[str]] = {}
    for n in nodes:
        par = n.get("parent") or ""
        if par and par not in ("0", "1"):
            hierarchy.setdefault(par, []).append(n["id"])
    container_ids = set(hierarchy.keys())
    for n in nodes:
        if n["id"] in container_ids:
            n["is_container"] = True
    for e in edges:
        if e["source"] in id_to_label:
            e["source_label"] = id_to_label[e["source"]]
        if e["target"] in id_to_label:
            e["target_label"] = id_to_label[e["target"]]

    containers = [n["id"] for n in nodes if n.get("is_container")]
    out_p = _unique_output_path(work_dir / "intake", f"drawio_{path.stem}.json", path)
    payload = {
        "file": label,
        "source_path": os.path.abspath(str(path)),
        "pages": pages_info,
        "labels": labels,
        "nodes": nodes,
        "edges": edges,
        "hierarchy": hierarchy,
    }
    out_p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {
        "file": label,
        "cell_labels_count": len(labels),
        "nodes_count": len(nodes),
        "edges_count": len(edges),
        "containers_count": len(containers),
        "sample_labels": labels[:12],
        "json_path": str(out_p),
    }


def _parse_json_data(path: Path, work_dir: Path, rel: Optional[str] = None) -> Dict[str, Any]:
    """Profile standalone .json data/spec files (excluding case.json & loaded workorder)."""
    label = rel or path.name
    raw_txt = _read_text_multi(path, 2_000_000)
    try:
        data = json.loads(raw_txt)
    except Exception as e:
        return {"file": label, "corrupt": True, "error": f"Invalid JSON: {e}"}

    root_type = type(data).__name__
    top_keys: List[str] = []
    list_fields: Dict[str, int] = {}
    if isinstance(data, dict):
        top_keys = [str(k) for k in list(data.keys())[:20]]
        record_count = len(data)
        for k, v in data.items():
            if isinstance(v, list):
                list_fields[str(k)] = len(v)
    elif isinstance(data, list):
        record_count = len(data)
        if data and isinstance(data[0], dict):
            top_keys = [str(k) for k in list(data[0].keys())[:20]]
    else:
        record_count = 1

    preview_path: Optional[str] = None
    if len(raw_txt) > 1200:
        out_p = _unique_output_path(work_dir / "intake", f"json_{path.stem}.txt", path)
        pretty = json.dumps(data, ensure_ascii=False, indent=2)
        digest = (
            f"# JSON Data Profile: {label}\n"
            f"root_type={root_type} | record_count={record_count} | top_keys={top_keys} | list_fields={list_fields}\n\n"
            + pretty[:8000]
            + ("\n...[TRUNCATED; read source JSON directly for remaining records]" if len(pretty) > 8000 else "")
            + "\n"
        )
        out_p.write_text(digest, encoding="utf-8", newline="\n")
        preview_path = str(out_p)

    info: Dict[str, Any] = {
        "file": label,
        "root_type": root_type,
        "top_level_keys": top_keys,
        "record_count": record_count,
        "chars": len(raw_txt),
        "preview": raw_txt[:300],
        "sample_text": raw_txt[:4000],
    }
    if list_fields:
        info["list_fields"] = list_fields
    if preview_path:
        info["preview_path"] = preview_path
    return info


def _inspect_svg(path: Path, rel: Optional[str] = None) -> Dict[str, Any]:
    label = rel or path.name
    raw = _read_text_multi(path)
    try:
        if _LXML is not None:
            root = _LXML.fromstring(raw.encode("utf-8"), _LXML.XMLParser(remove_comments=False, strip_cdata=False))
        else:
            root = ET.fromstring(raw.encode("utf-8"))
    except Exception as e:
        return {"file": label, "corrupt": True, "error": str(e)}

    defs_ids: set[str] = set()
    layer_ids: List[str] = []
    elem_ids: List[str] = []
    matrix_groups: List[str] = []
    broken_refs: List[Dict[str, str]] = []

    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        t = _local_tag(el.tag)
        eid = el.get("id")
        if eid:
            elem_ids.append(eid)
        if t == "defs":
            for d in el.iter():
                if isinstance(d.tag, str) and d.get("id"):
                    defs_ids.add(d.get("id"))
        if t == "g" and eid and el in list(root):
            layer_ids.append(eid)
        tr = el.get("transform") or ""
        if "matrix(" in tr:
            matrix_groups.append(f"{eid or t}:{tr}")

    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        eid = el.get("id") or _local_tag(el.tag)
        blob = " ".join(
            str(el.get(a) or "") for a in ("marker-end", "marker-start", "marker-mid", "filter", "fill", "clip-path", "style")
        )
        for m in re.finditer(r"url\(#([^)\s\"']+)\)", blob):
            ref_id = m.group(1)
            if ref_id not in defs_ids:
                broken_refs.append({"element_id": eid, "missing_ref": ref_id})

    return {
        "file": label,
        "viewBox": root.get("viewBox"),
        "width": root.get("width"),
        "height": root.get("height"),
        "layers": layer_ids,
        "id_count": len(elem_ids),
        "has_comments": "<!--" in raw,
        "has_cdata_style": "<![CDATA[" in raw,
        "matrix_transforms": matrix_groups[:6],
        "broken_url_refs": broken_refs,
    }


def _probe_image_dims(path: Path, rel: Optional[str] = None) -> Dict[str, Any]:
    label = rel or path.name
    raw = path.read_bytes()[:64]
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        w, h = struct.unpack(">II", raw[16:24])
        return {"file": label, "format": "PNG", "width": w, "height": h}
    try:
        from PIL import Image
        with Image.open(path) as im:
            return {"file": label, "format": im.format, "width": im.width, "height": im.height}
    except Exception:
        return {"file": label, "format": path.suffix.lstrip(".").upper(), "width": None, "height": None}
