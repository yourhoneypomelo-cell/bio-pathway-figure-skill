#!/usr/bin/env python3
"""Entrypoint 1: Multi-format intake, provenance, PDF/OCR triage, table profiling & font probe.

Hard budgets: <= 20s runtime cap, stdout strictly <= 2,500 chars, offline stdlib-fallback safe.
Usage: python -B <SKILL_DIR>/scripts/intake.py <input_dir> <work_dir> [--ocr 1,4]
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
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
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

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

SKILL_DIR = Path(__file__).resolve().parent.parent
STD_STDOUT_LIMIT = 2480
TIME_BUDGET_S = 19.0

BIO_DOMAIN_CUES = re.compile(
    r"\b(protein|gene|pathway|kinase|receptor|membrane|cytosol|nucleus|mitochondri|phospho|"
    r"ubiquitin|apoptosis|ferroptosis|macrophage|fibrosis|synapse|cytokine|smad|tgf|gpx4|hif|nf-?kb|tcr|pd-?1|pd-?l1|"
    r"ctla-?4|treg|adenosine|cd39|cd73|a2ar|il-?10|ifng|gzmb|mhc|shp2|zap70|cd28|nfat|tox|blockade|exhaust|"
    r"inhibits?|activates?|translocat|promoter|atp|nadph|gsh|collagen|timp|mmp|itaconate|succinate|glycolysis)\b",
    re.I,
)
MECH_HEADING_CUES = re.compile(
    r"\b(mechanism|pathway|synapse|axis|cascade|regulation|suppression|blockade|critical|summary|conclusion|reinvigorat|exhaust|signaling|metabolism)\b",
    re.I,
)
NA_STRINGS = {"", "na", "n/a", "nan", "null", "none", "missing", "-"}


def _sha8(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        h.update(f.read(65536))
    return h.hexdigest()[:8]


def _walk_files(root: Path) -> List[Path]:
    """Walk all files under root following symlinks with realpath cycle guard."""
    files: List[Path] = []
    if not root.exists():
        return files
    visited_dirs: set[str] = set()
    try:
        visited_dirs.add(os.path.realpath(str(root)))
    except Exception:
        pass
    for dirpath, dirnames, filenames in os.walk(str(root), followlinks=True):
        dirnames.sort()
        kept_dirs: List[str] = []
        for d in dirnames:
            full_d = os.path.join(dirpath, d)
            try:
                real_d = os.path.realpath(full_d)
            except Exception:
                continue
            if real_d in visited_dirs:
                continue
            visited_dirs.add(real_d)
            kept_dirs.append(d)
        dirnames[:] = kept_dirs
        for fn in sorted(filenames):
            fp = Path(dirpath) / fn
            try:
                if fp.is_file():
                    files.append(fp)
            except Exception:
                continue
    return sorted(files, key=lambda p: str(p))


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


def _scan_provenance_mounts(input_dir: Path, work_dir: Path) -> Dict[str, Any]:
    """Scan 7 candidate mount locations for resources.yaml and scientific-tools-provenance*."""
    mounts = [
        Path("/app/environment"),
        Path("/input/environment"),
        input_dir,
        Path("/environment"),
        SKILL_DIR,
        input_dir.parent,
        work_dir.parent,
    ]
    found_resources: List[Dict[str, Any]] = []
    found_provenance: List[str] = []
    seen: set[str] = set()
    for base in mounts:
        try:
            if not base.exists():
                continue
            for cand in [base / "resources.yaml", base / "resources.yml", base / "environment" / "resources.yaml"]:
                if cand.exists() and str(cand.resolve()) not in seen:
                    seen.add(str(cand.resolve()))
                    parsed = _parse_yaml_subset(_read_text_multi(cand, 200_000))
                    found_resources.append({"path": str(cand), "summary": str(parsed)[:400]})
            for p in base.glob("scientific-tools-provenance*"):
                rp = str(p.resolve())
                if rp not in seen:
                    seen.add(rp)
                    found_provenance.append(str(p))
        except Exception:
            continue
    return {"resources_files": found_resources, "provenance_files": found_provenance}


def _parse_contract(case_obj: Dict[str, Any], workorder: Dict[str, Any]) -> Dict[str, Any]:
    oc = case_obj.get("output_contract")
    default_keys = [
        "case_id", "status", "editable_source", "export_artifact",
        "content_map", "compliance_checks", "exceptions",
    ]
    allowed_keys = list(default_keys)
    allowed_statuses: List[str] = ["complete", "partial", "blocked"]

    if isinstance(oc, list) and all(isinstance(x, str) for x in oc) and oc:
        allowed_keys = list(oc)
    elif isinstance(oc, dict):
        for k in ("required_fields", "required_keys", "fields", "root_keys"):
            if isinstance(oc.get(k), list) and oc[k]:
                allowed_keys = [str(x) for x in oc[k]]
                break
        for k in ("allowed_statuses", "status_enum", "statuses"):
            if isinstance(oc.get(k), list) and oc[k]:
                allowed_statuses = [str(x) for x in oc[k]]
                break
        else:
            found = re.findall(r"\b(complete|completed|answered|partial|blocked|insufficient_evidence|input_error)\b", json.dumps(oc), re.I)
            if found:
                allowed_statuses = list(dict.fromkeys(x.lower() for x in found))

    scope = case_obj.get("organizer_supplied_scope") or workorder.get("organizer_supplied_scope")
    return {
        "case_id": str(case_obj.get("case_id") or "UNKNOWN_CASE"),
        "allowed_root_keys": allowed_keys,
        "allowed_statuses": allowed_statuses,
        "output_contract_type": type(oc).__name__,
        "organizer_supplied_scope": scope,
        "legacy_domain": case_obj.get("domain"),
    }


def _extract_figure_refs(text: str) -> List[int]:
    pages: List[int] = []
    for m in re.finditer(r"\b(?:page|p\.?|pg\.?)\s*(\d{1,3})\b", text, re.I):
        n = int(m.group(1))
        if 1 <= n <= 500 and n not in pages:
            pages.append(n)
    return pages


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


def _parse_pdf(
    pdf_path: Path,
    work_dir: Path,
    hint_pages: List[int],
    explicit_ocr_pages: List[int],
    t_start: float,
) -> Dict[str, Any]:
    size = pdf_path.stat().st_size
    slug = f"{pdf_path.stem}_{_sha8(pdf_path)}"
    out_dir = work_dir / "intake" / "pdf" / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    if size < 100 or not pdf_path.read_bytes()[:8].startswith(b"%PDF"):
        return {
            "file": pdf_path.name,
            "slug": slug,
            "corrupt": True,
            "error": f"Truncated or invalid PDF header ({size} bytes)",
            "pages": 0,
        }

    if fitz is None:
        return _parse_pdf_fallback(pdf_path, out_dir, slug, size)

    try:
        doc = fitz.open(str(pdf_path))
    except Exception as e:
        return {"file": pdf_path.name, "slug": slug, "corrupt": True, "error": f"PyMuPDF open failed: {e}", "pages": 0}

    try:
        n_pages = len(doc)
        if n_pages == 0:
            return {"file": pdf_path.name, "slug": slug, "corrupt": True, "error": "PDF has 0 pages", "pages": 0}

        pages_meta: List[Dict[str, Any]] = []
        full_chunks: List[str] = []
        render_candidates: List[Tuple[int, int, str]] = []  # (priority, page_1idx, reason)
        scan_pages: List[int] = []

        for idx in range(n_pages):
            pno = idx + 1
            pg = doc[idx]
            txt = pg.get_text("text") or ""
            imgs = pg.get_images(full=True)
            drawings = pg.get_drawings()
            n_imgs = len(imgs)
            n_draw = len(drawings)
            is_scan = len(txt.strip()) < 400
            if is_scan:
                scan_pages.append(pno)

            # Priority: 1=hinted, 2=images or drawings>=25 (INCLUDING high-text pages!), 3=scan
            if pno in hint_pages:
                render_candidates.append((1, pno, "workorder_hint"))
            elif n_imgs > 0 or n_draw >= 25:
                render_candidates.append((2, pno, f"visual_imgs={n_imgs}_draw={n_draw}"))
            elif is_scan:
                render_candidates.append((3, pno, "suspected_scan"))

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
                "text": txt,
                "ocr_text": "",
                "rendered_png": None,
                "extracted_images": [],
            })
            full_chunks.append(f"=== PAGE {pno} (chars={len(txt)}, imgs={n_imgs}, draw={n_draw}) ===\n{txt}")

        # Render up to 6 priority pages + extract embedded images within 20s hard budget
        render_candidates.sort(key=lambda x: (x[0], x[1]))
        chosen: List[Tuple[int, str]] = []
        seen_p: set[int] = set()
        for pno in explicit_ocr_pages:
            if 1 <= pno <= n_pages and pno not in seen_p:
                chosen.append((pno, "explicit_ocr"))
                seen_p.add(pno)
        for _prio, pno, reason in render_candidates:
            if len(chosen) >= 6:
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

            # Extract embedded raster images on high-text / visual pages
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

            # Lazy OCR on up to 3 suspected scan pages (or explicit --ocr)
            if (pno in scan_pages or pno in explicit_ocr_pages) and ocr_done < 3:
                rem = TIME_BUDGET_S - (time.monotonic() - t_start)
                if rem > 2.5:
                    ocr_txt = _run_tesseract(png_path, timeout_s=min(6.0, rem - 1.0))
                    if ocr_txt:
                        ocr_done += 1
                        pm["ocr_text"] = ocr_txt
                        (out_dir / f"ocr_page_{pno}.txt").write_text(ocr_txt + "\n", encoding="utf-8")
                        full_chunks.append(f"=== PAGE {pno} OCR ===\n{ocr_txt}")

        (out_dir / "pages_text.json").write_text(
            json.dumps(pages_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        full_text_str = "\n\n".join(full_chunks)
        (out_dir / "full_text.txt").write_text(full_text_str + "\n", encoding="utf-8")

        # For multi-page PDFs (>4 pages), generate a single-read key_sections.txt covering ALL mechanistic/visual/OCR pages
        key_sections_path: Optional[str] = None
        key_section_pages: List[int] = []
        if n_pages > 4:
            scored_pages: List[Tuple[float, int, Dict[str, Any]]] = []
            for pm in pages_meta:
                txt = pm["text"]
                # Count unique biological mechanism tokens & mechanistic heading hits (filters out boilerplate pages)
                uniq_bio = len(set(m.group(0).lower() for m in BIO_DOMAIN_CUES.finditer(txt)))
                mech_hits = len(set(m.group(0).lower() for m in MECH_HEADING_CUES.finditer(txt[:400])))
                has_rel = len(re.findall(r"(->|→|inhibits|activates|blocks|binds|recruits|phosphorylates|suppresses|promotes|induces|translocates)", txt, re.I))
                score = (
                    (12.0 if pm["page"] in seen_p or pm["images"] > 0 or bool(pm["ocr_text"]) else 0.0)
                    + (8.0 if "critical" in txt.lower() else 0.0)
                    + uniq_bio * 1.6
                    + mech_hits * 2.5
                    + min(10.0, has_rel * 1.4)
                    + (3.0 if pm["page"] == 1 else 0.0)
                )
                scored_pages.append((score, pm["page"], pm))
            scores_only = sorted(s for s, _, _ in scored_pages)
            med_score = scores_only[len(scores_only) // 2] if scores_only else 0.0
            picked = [
                pm for s, _p, pm in scored_pages
                if pm["page"] in seen_p
                or pm["images"] > 0
                or bool(pm["ocr_text"])
                or s >= max(7.0, med_score + 4.5)
            ]
            if not picked:
                picked = [pm for _, _, pm in sorted(scored_pages, key=lambda x: -x[0])[:6]]
            picked.sort(key=lambda pm: pm["page"])
            ks_blocks: List[str] = [
                f"# Key Mechanistic & Visual Pages Digest ({pdf_path.name}, {len(picked)}/{n_pages} pages selected)\n"
            ]
            budget_chars = 15000
            used_chars = len(ks_blocks[0])
            for pm in picked:
                blk = f"=== PAGE {pm['page']} (imgs={pm['images']}, bio_hits={len(pm['bio_hits'])}) ===\n{pm['text'].strip()}"
                if pm["ocr_text"]:
                    blk += f"\n--- PAGE {pm['page']} OCR ---\n{pm['ocr_text'].strip()}"
                if used_chars + len(blk) > budget_chars and key_section_pages:
                    blk = blk[: max(600, budget_chars - used_chars)] + "\n...[TRIMMED]"
                ks_blocks.append(blk)
                key_section_pages.append(pm["page"])
                used_chars += len(blk)
                if used_chars >= budget_chars:
                    break
            ks_file = out_dir / "key_sections.txt"
            ks_file.write_text("\n\n".join(ks_blocks) + "\n", encoding="utf-8")
            key_sections_path = str(ks_file)

        # Compact page index for quick LLM navigation (avoids dumping 38K chars!)
        key_pages = [
            {
                "p": pm["page"],
                "chars": pm["chars"],
                "imgs": pm["images"],
                "scan": pm["suspected_scan"],
                "ocr_chars": len(pm["ocr_text"]),
                "head": pm["heading"][:70],
            }
            for pm in pages_meta
            if pm["images"] > 0 or pm["suspected_scan"] or pm["page"] in seen_p or pm["page"] in key_section_pages or pm["page"] <= 2
        ]
        return {
            "file": pdf_path.name,
            "slug": slug,
            "corrupt": False,
            "pages": n_pages,
            "total_chars": sum(pm["chars"] for pm in pages_meta),
            "scan_pages": scan_pages,
            "rendered_pages": rendered_summary,
            "ocr_pages_done": ocr_done,
            "key_pages": key_pages[:12],
            "key_sections_path": key_sections_path,
            "key_section_pages": key_section_pages,
            "text_dir": str(out_dir),
            "sample_text": full_text_str[:6000],
        }
    finally:
        doc.close()


def _parse_pdf_fallback(pdf_path: Path, out_dir: Path, slug: str, size: int) -> Dict[str, Any]:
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
        return {"file": pdf_path.name, "slug": slug, "corrupt": True, "error": "No PDF parser succeeded", "pages": 0}
    (out_dir / "full_text.txt").write_text(txt, encoding="utf-8")
    return {
        "file": pdf_path.name, "slug": slug, "corrupt": False, "pages": max(1, txt.count("\f") + 1),
        "total_chars": len(txt), "scan_pages": [], "rendered_pages": [], "ocr_pages_done": 0,
        "text_dir": str(out_dir), "sample_text": txt[:6000],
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


def _unique_table_json_path(path: Path, work_dir: Path) -> Path:
    tables_dir = work_dir / "intake" / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    cand = tables_dir / f"{path.stem}.json"
    src_id = os.path.abspath(str(path))
    if not cand.exists():
        return cand
    try:
        existing = json.loads(cand.read_text(encoding="utf-8", errors="replace"))
        if isinstance(existing, dict) and existing.get("source_path") == src_id:
            return cand
    except Exception:
        pass
    h = hashlib.sha1(src_id.encode("utf-8", errors="replace")).hexdigest()[:8]
    return tables_dir / f"{path.stem}_{h}.json"


def _parse_csv_tsv(path: Path, work_dir: Path) -> Dict[str, Any]:
    txt = _read_text_multi(path)
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    reader = list(csv.reader(txt.splitlines(), delimiter=delim))
    if not reader:
        return {"file": path.name, "corrupt": True, "error": "Empty table"}
    headers = [c.strip() for c in reader[0]]
    rows = reader[1:]
    prof = _profile_rows(headers, rows)
    out_p = _unique_table_json_path(path, work_dir)
    out_p.write_text(
        json.dumps(
            {"file": path.name, "source_path": os.path.abspath(str(path)), "headers": headers, "rows": rows},
            ensure_ascii=False, indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    prof["file"] = path.name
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


def _parse_xlsx(path: Path, work_dir: Path, force_stdlib: bool = False) -> Dict[str, Any]:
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
                return {"file": path.name, "corrupt": True, "error": f"xlsx parse error: {e}"}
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
            return {"file": path.name, "corrupt": True, "error": f"xlsx parse error: {e}"}

    profiles: Dict[str, Any] = {}
    full_dump: Dict[str, Any] = {}
    for sname, (headers, rows) in sheets_data.items():
        profiles[sname] = _profile_rows(headers, rows)
        full_dump[sname] = {"headers": headers, "rows": rows}
    out_p = _unique_table_json_path(path, work_dir)
    out_p.write_text(
        json.dumps(
            {"file": path.name, "source_path": os.path.abspath(str(path)), "backend": backend, "sheets": full_dump},
            ensure_ascii=False, indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    return {"file": path.name, "backend": backend, "sheets": profiles, "json_path": str(out_p)}


def _parse_docx_pptx_stdlib(path: Path, work_dir: Path) -> Dict[str, Any]:
    texts: List[str] = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            targets = [
                n for n in sorted(zf.namelist())
                if n == "word/document.xml" or re.match(r"ppt/slides/slide\d+\.xml$", n)
            ]
            for name in targets:
                root = ET.fromstring(zf.read(name))
                chunks = [el.text.strip() for el in root.iter() if el.text and el.text.strip()]
                if chunks:
                    texts.append(f"[{name}] " + " ".join(chunks))
    except Exception as e:
        return {"file": path.name, "corrupt": True, "error": str(e)}
    joined = "\n".join(texts)
    out_p = work_dir / "intake" / "docs" / f"{path.stem}.txt"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(joined + "\n", encoding="utf-8")
    return {"file": path.name, "chars": len(joined), "text_path": str(out_p), "preview": joined[:300]}


def _parse_drawio(path: Path, work_dir: Path) -> Dict[str, Any]:
    import zlib
    raw = _read_text_multi(path)
    labels: List[str] = []
    try:
        root = ET.fromstring(raw.encode("utf-8"))
        for diag in root.findall(".//diagram"):
            inner_xml = ""
            if len(diag) > 0:
                inner_xml = ET.tostring(diag[0], encoding="unicode")
            elif (diag.text or "").strip():
                b64 = base64.b64decode(diag.text.strip())
                raw_inf = zlib.decompress(b64, -15)
                inner_xml = urllib.parse.unquote(raw_inf.decode("utf-8", errors="replace"))
            if inner_xml:
                mroot = ET.fromstring(inner_xml.encode("utf-8"))
                for cell in mroot.iter("mxCell"):
                    v = (cell.get("value") or "").strip()
                    if v:
                        labels.append(re.sub(r"<[^>]+>", " ", v).strip())
    except Exception as e:
        return {"file": path.name, "corrupt": True, "error": str(e)}
    out_p = work_dir / "intake" / "docs" / f"{path.stem}_drawio.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({"file": path.name, "labels": labels}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"file": path.name, "cell_labels_count": len(labels), "sample_labels": labels[:12], "json_path": str(out_p)}


def _inspect_svg(path: Path) -> Dict[str, Any]:
    raw = _read_text_multi(path)
    try:
        if _LXML is not None:
            root = _LXML.fromstring(raw.encode("utf-8"), _LXML.XMLParser(remove_comments=False, strip_cdata=False))
        else:
            root = ET.fromstring(raw.encode("utf-8"))
    except Exception as e:
        return {"file": path.name, "corrupt": True, "error": str(e)}

    def _ln(tag: Any) -> str:
        return tag.split("}", 1)[1] if isinstance(tag, str) and "}" in tag else str(tag)

    defs_ids: set[str] = set()
    layer_ids: List[str] = []
    elem_ids: List[str] = []
    matrix_groups: List[str] = []
    broken_refs: List[Dict[str, str]] = []

    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        t = _ln(el.tag)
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
        eid = el.get("id") or _ln(el.tag)
        blob = " ".join(
            str(el.get(a) or "") for a in ("marker-end", "marker-start", "marker-mid", "filter", "fill", "clip-path", "style")
        )
        for m in re.finditer(r"url\(#([^)\s\"']+)\)", blob):
            ref_id = m.group(1)
            if ref_id not in defs_ids:
                broken_refs.append({"element_id": eid, "missing_ref": ref_id})

    return {
        "file": path.name,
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


def _probe_image_dims(path: Path) -> Dict[str, Any]:
    raw = path.read_bytes()[:64]
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        w, h = struct.unpack(">II", raw[16:24])
        return {"file": path.name, "format": "PNG", "width": w, "height": h}
    try:
        from PIL import Image
        with Image.open(path) as im:
            return {"file": path.name, "format": im.format, "width": im.width, "height": im.height}
    except Exception:
        return {"file": path.name, "format": path.suffix.lstrip(".").upper(), "width": None, "height": None}


def _probe_fonts() -> Tuple[List[str], List[str]]:
    latin_fonts: List[str] = []
    cjk_primary_hits: List[str] = []
    cjk_broad_hits: List[str] = []
    seen_latin: set[str] = set()
    seen_cjk: set[str] = set()
    latin_pats = ("arial.ttf", "liberationsans-regular.ttf", "dejavusans.ttf", "helvetica", "calibri.ttf")
    cjk_primary_pats = (
        "notosanscjk", "notosanssc", "notoserifcjk", "sourcehansans",
        "wqy", "uming", "ukai", "msyh", "simhei", "simsun", "pingfang", "hiragino", "droidsansfallback",
    )
    cjk_broad_pats = ("ipa", "cjk", "han")
    cjk_false_pos = ("hand", "chancery")
    valid_exts = (".ttf", ".otf", ".ttc")

    def _consider(p: Path) -> None:
        if p.suffix.lower() not in valid_exts:
            return
        sp = str(p)
        nl = p.name.lower()
        if len(latin_fonts) < 4 and sp not in seen_latin and any(lp in nl for lp in latin_pats):
            seen_latin.add(sp)
            latin_fonts.append(sp)
        if sp not in seen_cjk:
            if len(cjk_primary_hits) < 4 and any(cp in nl for cp in cjk_primary_pats):
                seen_cjk.add(sp)
                cjk_primary_hits.append(sp)
            elif len(cjk_broad_hits) < 4 and not any(fp in nl for fp in cjk_false_pos) and any(cp in nl for cp in cjk_broad_pats):
                seen_cjk.add(sp)
                cjk_broad_hits.append(sp)

    if os.name == "posix":
        fc_list = shutil.which("fc-list")
        if fc_list:
            try:
                proc = subprocess.run(
                    [fc_list, ":", "file"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
                )
                if proc.returncode == 0:
                    for line in proc.stdout.splitlines():
                        raw_p = line.rsplit(":", 1)[0].strip() if ":" in line else line.strip()
                        if not raw_p:
                            continue
                        fp = Path(raw_p)
                        try:
                            if fp.is_file():
                                _consider(fp)
                        except Exception:
                            continue
            except Exception:
                pass

    if len(latin_fonts) < 4 or len(cjk_primary_hits) < 4:
        font_dirs = [
            Path(r"C:\Windows\Fonts"),
            Path("/usr/share/fonts"),
            Path("/usr/local/share/fonts"),
            Path.home() / ".local" / "share" / "fonts",
            Path.home() / ".fonts",
        ]
        for fd in font_dirs:
            if not fd.exists():
                continue
            try:
                for p in _walk_files(fd):
                    _consider(p)
                    if len(latin_fonts) >= 4 and len(cjk_primary_hits) >= 4:
                        break
            except Exception:
                continue

    cjk_fonts = (cjk_primary_hits + cjk_broad_hits)[:4]
    return latin_fonts, cjk_fonts


def _probe_environment() -> Dict[str, Any]:
    renderers: Dict[str, Any] = {"playwright_chromium": False, "system_browser": None, "inkscape": None, "rsvg_convert": None, "cairosvg": False}
    try:
        import playwright  # noqa: F401
        renderers["playwright_chromium"] = True
    except Exception:
        pass
    for b in (
        shutil.which("chromium"), shutil.which("chromium-browser"), shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"), shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ):
        if b and os.path.exists(b):
            renderers["system_browser"] = b
            break
    renderers["inkscape"] = shutil.which("inkscape")
    renderers["rsvg_convert"] = shutil.which("rsvg-convert")
    try:
        import cairosvg  # noqa: F401
        renderers["cairosvg"] = True
    except Exception:
        pass

    latin_fonts, cjk_fonts = _probe_fonts()

    return {
        "renderers": renderers,
        "tesseract": shutil.which("tesseract"),
        "latin_font_files": latin_fonts,
        "cjk_font_files": cjk_fonts,
    }


def run_intake(input_dir: Path, work_dir: Path, explicit_ocr: Optional[List[int]] = None) -> Dict[str, Any]:
    t0 = time.monotonic()
    input_dir = Path(input_dir)
    work_dir = Path(work_dir)
    (work_dir / "intake").mkdir(parents=True, exist_ok=True)

    case_obj: Dict[str, Any] = {}
    if (input_dir / "case.json").exists():
        case_obj = json.loads(_read_text_multi(input_dir / "case.json"))
    task_md = _read_text_multi(input_dir / "task.md") if (input_dir / "task.md").exists() else ""
    workorder: Dict[str, Any] = {}
    wo_path = input_dir / "artifacts" / "figure-workorder.json"
    if wo_path.exists():
        workorder = json.loads(_read_text_multi(wo_path))

    contract = _parse_contract(case_obj, workorder)
    provenance = _scan_provenance_mounts(input_dir, work_dir)
    hint_pages = _extract_figure_refs(task_md + "\n" + json.dumps(workorder))

    # Check declared files for missing items
    declared: List[str] = []
    for src_list in (
        case_obj.get("runtime_files"),
        workorder.get("required_sources"),
        workorder.get("required_tables"),
    ):
        if isinstance(src_list, list):
            for item in src_list:
                if isinstance(item, str) and item not in declared:
                    declared.append(item)
    if isinstance(workorder.get("source_svg"), str):
        declared.append(workorder["source_svg"])

    discovered_files = _walk_files(input_dir)
    discovered_rels: set[str] = set()
    discovered_names: set[str] = set()
    for p in discovered_files:
        try:
            rel_norm = str(p.relative_to(input_dir)).replace("\\", "/")
            discovered_rels.add(rel_norm)
            discovered_rels.add(rel_norm.lstrip("./"))
        except Exception:
            pass
        discovered_names.add(p.name)

    missing_declared: List[str] = []
    for rel in declared:
        rel_norm = rel.replace("\\", "/").lstrip("./")
        base_name = Path(rel_norm).name
        if (
            rel_norm not in discovered_rels
            and base_name not in discovered_names
            and not (input_dir / rel).exists()
            and not (input_dir / base_name).exists()
        ):
            missing_declared.append(rel)

    pdfs: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    svgs: List[Dict[str, Any]] = []
    docs: List[Dict[str, Any]] = []
    images: List[Dict[str, Any]] = []
    corrupt_files: List[Dict[str, Any]] = []
    all_bio_corpus: List[str] = [task_md, json.dumps(workorder)]

    for p in discovered_files:
        rel = str(p.relative_to(input_dir)).replace("\\", "/")
        if rel in ("case.json", "task.md", "artifacts/figure-workorder.json"):
            continue
        ext = p.suffix.lower()
        if ext == ".pdf":
            info = _parse_pdf(p, work_dir, hint_pages, explicit_ocr or [], t0)
            pdfs.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
            else:
                all_bio_corpus.append(info.get("sample_text", ""))
        elif ext in (".csv", ".tsv"):
            info = _parse_csv_tsv(p, work_dir)
            tables.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
        elif ext == ".xlsx":
            info = _parse_xlsx(p, work_dir)
            tables.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
        elif ext in (".docx", ".pptx"):
            info = _parse_docx_pptx_stdlib(p, work_dir)
            docs.append(info)
            all_bio_corpus.append(info.get("preview", ""))
        elif ext == ".drawio":
            info = _parse_drawio(p, work_dir)
            docs.append(info)
        elif ext == ".svg":
            info = _inspect_svg(p)
            svgs.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
        elif ext in (".md", ".txt", ".tex"):
            txt = _read_text_multi(p, 500_000)
            docs.append({"file": rel, "chars": len(txt), "preview": txt[:300]})
            all_bio_corpus.append(txt[:4000])
        elif ext in (".png", ".jpg", ".jpeg"):
            images.append(_probe_image_dims(p))

    # Detect wrong legacy domain label (e.g. photovoltaic_perovskite on a biology paper!)
    corpus_str = "\n".join(all_bio_corpus)
    bio_hits_total = len(BIO_DOMAIN_CUES.findall(corpus_str))
    leg_dom = str(contract.get("legacy_domain") or "").strip()
    domain_mismatch = False
    if leg_dom and not re.search(r"bio|med|cell|path|gene|immun|onco|mol|life|physio|neuro", leg_dom, re.I) and bio_hits_total >= 4:
        domain_mismatch = True

    # Auto-triage recommended mode
    usable_sources = (
        sum(1 for x in pdfs if not x.get("corrupt"))
        + sum(1 for x in svgs if not x.get("corrupt"))
        + len(docs)
        + sum(1 for x in tables if not x.get("corrupt"))
    )
    wo_mode = str(workorder.get("mode") or "").lower()
    if usable_sources == 0 and (corrupt_files or missing_declared):
        rec_mode = "BLOCKED"
    elif svgs and ("edit" in wo_mode or workorder.get("source_svg")):
        rec_mode = "EDIT_EXISTING_SVG"
    elif missing_declared or corrupt_files:
        rec_mode = "PARTIAL_CREATE"
    else:
        rec_mode = "CREATE"

    env_info = _probe_environment()
    elapsed_s = round(time.monotonic() - t0, 2)

    summary = {
        "skill_dir": str(SKILL_DIR),
        "python_exe": sys.executable,
        "elapsed_s": elapsed_s,
        "contract": contract,
        "workorder": workorder,
        "domain_label_mismatch": domain_mismatch,
        "recommended_mode": rec_mode,
        "missing_declared_files": missing_declared,
        "corrupt_files": corrupt_files,
        "pdfs": [{k: v for k, v in p.items() if k != "sample_text"} for p in pdfs],
        "tables": tables,
        "svgs": svgs,
        "docs": docs,
        "images": images,
        "provenance": provenance,
        "environment": env_info,
    }
    summary_path = work_dir / "intake" / "intake_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    summary["summary_path"] = str(summary_path)
    return summary


def format_compact_stdout(summary: Dict[str, Any]) -> str:
    c = summary["contract"]
    lines: List[str] = [
        f"SKILL_DIR={summary['skill_dir']} | PYTHON_EXE={summary['python_exe']} | ELAPSED={summary['elapsed_s']}s",
        f"CASE_ID={c['case_id']} | MODE={summary['recommended_mode']} | CONTRACT_KEYS={','.join(c['allowed_root_keys'])}",
        f"STATUS_ENUM={','.join(c['allowed_statuses'])} | CONTRACT_TYPE={c['output_contract_type']}",
    ]
    if summary.get("domain_label_mismatch"):
        lines.append(f"ALERT_DOMAIN_MISMATCH: ignore case.json domain={c['legacy_domain']!r}; trust primary files only!")
    if summary["recommended_mode"] == "BLOCKED":
        lines.append("BLOCKED_ACTION: run audit_export.py --mode blocked immediately; DO NOT draw placeholder SVGs!")
    if summary["missing_declared_files"]:
        lines.append(f"MISSING_FILES={summary['missing_declared_files']}")
    if summary["corrupt_files"]:
        lines.append(f"CORRUPT_FILES={summary['corrupt_files']}")
    for p in summary["pdfs"]:
        if p.get("corrupt"):
            lines.append(f"PDF {p['file']}: CORRUPT ({p.get('error')})")
        else:
            if p.get("key_sections_path") and not p.get("scan_pages") and not p.get("rendered_pages"):
                lines.append(
                    f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c | READ_KEY_SECTIONS_ONLY(p{p['key_section_pages']})={p['key_sections_path']}"
                )
            else:
                ks_note = f" | key_sections(p{p['key_section_pages']})={p['key_sections_path']}" if p.get("key_sections_path") else ""
                lines.append(
                    f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c | scans={p['scan_pages']} "
                    f"| rendered={p['rendered_pages']} | ocr={p['ocr_pages_done']}{ks_note} | dir={p['text_dir']}"
                )
    for t in summary["tables"]:
        if t.get("corrupt"):
            lines.append(f"TABLE {t['file']}: CORRUPT ({t.get('error')})")
        elif "sheets" in t:
            s_desc = ", ".join(f"{sn}({sp['row_count']}r)" for sn, sp in t["sheets"].items())
            lines.append(f"XLSX {t['file']} [{t['backend']}]: {s_desc} -> {t['json_path']}")
        else:
            lines.append(f"TABLE {t['file']}: {t.get('row_count')}r cols={t.get('columns')} NA={t.get('na_cells')} -> {t.get('json_path')}")
    for s in summary["svgs"]:
        lines.append(
            f"SVG {s['file']}: vb={s.get('viewBox')} layers={s.get('layers')} ids={s.get('id_count')} "
            f"comments={s.get('has_comments')} cdata={s.get('has_cdata_style')} broken_refs={s.get('broken_url_refs')}"
        )
    if summary["docs"]:
        lines.append("DOCS=" + ", ".join(f"{d['file']}({d.get('chars', d.get('cell_labels_count', 0))})" for d in summary["docs"]))
    env = summary["environment"]
    rend = [k for k, v in env["renderers"].items() if v]
    cjk_names = [Path(f).stem for f in env.get("cjk_font_files") or []][:2]
    lines.append(
        f"ENV: renderers={rend} | latin_fonts={len(env['latin_font_files'])} | cjk_fonts={len(env['cjk_font_files'])}({cjk_names}) "
        f"| tesseract={bool(env['tesseract'])}"
    )
    sk = summary["skill_dir"]
    mode = summary["recommended_mode"]
    if mode == "BLOCKED":
        lines.append(f"NEXT_CMD: python -B \"{sk}/scripts/audit_export.py\" --mode blocked --work <work> --out <out>")
    elif mode == "EDIT_EXISTING_SVG":
        lines.append("NEXT_STEP: Write apply_edit.py (bc.load_svg/edit_text/set_edge_polarity/save_svg) & run audit_export.py --mode checkpoint --diff-source <orig> --edit-log <log> by Step 6 (DO NOT inspect scripts/*.py!).")
    else:
        st_flag = " --status partial --exception \"...\"" if mode == "PARTIAL_CREATE" else ""
        lines.append(f"NEXT_STEP: MANDATORY 2-TURN SPLIT (prevents 16K length crash!) -> Turn A: write ONLY a 12-18 line /app/work/plan.txt (ZERO Python code!); Turn B: translate plan.txt 1-to-1 into /app/work/build_figure.py (bc.AutoPathway) & run audit_export.py --run-script /app/work/build_figure.py --mode checkpoint{st_flag} --preview (DO NOT inspect scripts/*.py!).")
    lines.append(f"SUMMARY_JSON={summary['summary_path']}")
    out = "\n".join(lines)
    if len(out) > STD_STDOUT_LIMIT:
        out = out[: STD_STDOUT_LIMIT - 25] + "\n...[TRUNCATED<=2500c]"
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Multi-format biological intake & environment probe (<=20s, <=2500c).")
    ap.add_argument("input_dir", type=Path)
    ap.add_argument("work_dir", type=Path)
    ap.add_argument("--ocr", type=str, default="", help="Comma-separated 1-based PDF page numbers for extra OCR.")
    args = ap.parse_args()
    ocr_pages = [int(x) for x in args.ocr.split(",") if x.strip().isdigit()]
    summary = run_intake(args.input_dir, args.work_dir, explicit_ocr=ocr_pages)
    print(format_compact_stdout(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
