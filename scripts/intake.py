#!/usr/bin/env python3
"""Entrypoint 1: Multi-format intake, provenance, PDF/OCR triage, table profiling & font probe.

Hard budgets: <= 24s runtime cap, stdout strictly <= 2,500 chars, offline stdlib-fallback safe.
Usage: python -B <SKILL_DIR>/scripts/intake.py <input_dir> <work_dir> [--ocr 1,4]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from _intake_parsers import (  # noqa: E402
    BIO_DOMAIN_CUES,
    MECH_HEADING_CUES,
    NA_STRINGS,
    TIME_BUDGET_S,
    _extract_figure_refs,
    _fmt_page_ranges,
    _inspect_svg,
    _parse_csv_tsv,
    _parse_docx_pptx_stdlib,
    _parse_drawio,
    _parse_json_data,
    _parse_pdf,
    _parse_pdf_fallback,
    _parse_xlsx,
    _parse_xlsx_stdlib,
    _parse_yaml_subset,
    _probe_image_dims,
    _profile_rows,
    _read_text_multi,
    _run_tesseract,
    _sha8,
    _unique_table_json_path,
)

SKILL_DIR = Path(__file__).resolve().parent.parent
STD_STDOUT_LIMIT = 2480

_EDIT_WO_MODE_TOKENS = ("edit", "revise", "modify", "update", "patch", "fix")
_EDIT_WO_SVG_KEYS = ("source_svg", "input_svg", "existing_svg", "target_svg", "base_svg", "original_svg")
_EDIT_WO_ACTIONS = ("edit", "revise", "modify", "update")
_EDIT_TASK_RE = re.compile(
    r"\b(edit|revise|modify|update|patch)\s+(the\s+)?(existing|provided|source|original|attached)\s+(svg|figure|diagram|pathway)\b"
    r"|source[- ]preserving\s+edit|修改现有|编辑现有|保留原图",
    re.I,
)
_OTHER_SCI_EXTS = {
    ".sbml", ".sbgn", ".gpml", ".sif", ".xml", ".xls", ".html", ".htm",
    ".graphml", ".xgmml", ".gml", ".pdb", ".cif", ".fasta", ".fa", ".mol", ".sdf", ".rtf", ".ods", ".odt",
}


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


def _find_workorder_path(input_dir: Path, discovered_files: List[Path]) -> Optional[Path]:
    """Locate figure workorder JSON across standard and alternate paths."""
    for cand in (
        input_dir / "artifacts" / "figure-workorder.json",
        input_dir / "figure-workorder.json",
        input_dir / "artifacts" / "workorder.json",
    ):
        if cand.exists() and cand.is_file():
            return cand
    matches = [
        p for p in discovered_files
        if p.suffix.lower() == ".json" and "workorder" in p.name.lower()
    ]
    if matches:
        matches.sort(key=lambda p: (len(p.relative_to(input_dir).parts), str(p)))
        return matches[0]
    return None


def _parse_contract(case_obj: Dict[str, Any], workorder: Dict[str, Any]) -> Dict[str, Any]:
    """Unified full output_contract parser matching audit_export.py (list, JSON Schema, key-map dicts)."""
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
        matched_keys = False
        for k in ("required_fields", "required_keys", "required", "fields", "root_keys", "keys"):
            if isinstance(oc.get(k), list) and oc[k]:
                allowed_keys = [str(x) for x in oc[k]]
                matched_keys = True
                break
        if not matched_keys:
            if isinstance(oc.get("properties"), dict) and oc["properties"]:
                allowed_keys = [str(x) for x in oc["properties"].keys()]
            elif "case_id" in oc or "status" in oc:
                allowed_keys = [str(x) for x in oc.keys()]

        matched_status = False
        for k in ("allowed_statuses", "status_enum", "statuses"):
            if isinstance(oc.get(k), list) and oc[k]:
                allowed_statuses = [str(x) for x in oc[k]]
                matched_status = True
                break
        if not matched_status:
            props = oc.get("properties") if isinstance(oc.get("properties"), dict) else None
            props_status = props.get("status") if isinstance(props, dict) else None
            if isinstance(props_status, dict) and isinstance(props_status.get("enum"), list) and props_status["enum"]:
                allowed_statuses = [str(x) for x in props_status["enum"]]
                matched_status = True
            elif isinstance(oc.get("status"), list) and oc["status"]:
                allowed_statuses = [str(x) for x in oc["status"]]
                matched_status = True
            else:
                # Inspect only dedicated status field strings (never prose descriptions of other keys!)
                status_str_src = ""
                if isinstance(oc.get("status"), str):
                    status_str_src = oc["status"]
                elif isinstance(props_status, dict) and isinstance(props_status.get("pattern"), str):
                    status_str_src = props_status["pattern"]
                if status_str_src:
                    found = re.findall(
                        r"\b(completed|complete|answered|partial_complete|partial|blocked|insufficient_evidence|input_error)\b",
                        status_str_src,
                        re.I,
                    )
                    if found:
                        uniq = list(dict.fromkeys(x.lower() for x in found))
                        if "completed" in uniq and "complete" in uniq:
                            enum_parts = [p.strip().strip("\"'`").lower() for p in re.split(r"[|/,]", status_str_src)]
                            if "completed" in enum_parts and "complete" not in enum_parts:
                                uniq = [x for x in uniq if x != "complete"]
                        allowed_statuses = uniq

    scope = case_obj.get("organizer_supplied_scope") or workorder.get("organizer_supplied_scope")
    return {
        "case_id": str(case_obj.get("case_id") or "UNKNOWN_CASE"),
        "allowed_root_keys": allowed_keys,
        "allowed_statuses": allowed_statuses,
        "output_contract_type": type(oc).__name__,
        "organizer_supplied_scope": scope,
        "legacy_domain": case_obj.get("domain"),
    }


def _explicitly_create_from_scratch(text: str) -> bool:
    for m in re.finditer(r"\b(?:create|build|draw|redraw|generate)\b[^.\n]{0,40}\bfrom\s+scratch\b", text, re.I):
        prefix = text[max(0, m.start() - 20): m.start()].lower()
        if not re.search(r"\b(?:do\s+not|don't|never|not|avoid)\s*$", prefix):
            return True
    if re.search(r"(?<!不)(?<!勿)(?:从头绘制|从零绘制|重新绘制)", text):
        return True
    return False


def _is_edit_svg_mode(svgs: List[Dict[str, Any]], workorder: Dict[str, Any], task_text: str) -> bool:
    usable_svgs = [s for s in svgs if not s.get("corrupt")]
    if not usable_svgs:
        return False
    wo_mode = str(workorder.get("mode") or "").lower()
    if any(tok in wo_mode for tok in _EDIT_WO_MODE_TOKENS):
        return True
    if any(bool(workorder.get(k)) for k in _EDIT_WO_SVG_KEYS):
        return True
    wo_action = str(workorder.get("action") or "").strip().lower()
    if wo_action in _EDIT_WO_ACTIONS:
        return True
    if _EDIT_TASK_RE.search(task_text or "") and not _explicitly_create_from_scratch(task_text or ""):
        return True
    return False


def _probe_fonts() -> Tuple[List[str], List[str]]:
    latin_fonts: List[str] = []
    cjk_primary_hits: List[str] = []
    cjk_broad_hits: List[str] = []
    seen_latin: set[str] = set()
    seen_cjk: set[str] = set()
    latin_pats = (
        "arial.ttf", "liberationsans-regular.ttf", "dejavusans.ttf", "helvetica", "calibri.ttf",
        "notosans-regular", "freesans", "carlito", "ubuntu-r", "roboto-regular", "nimbus",
    )
    cjk_primary_pats = (
        "wqy-zenhei", "wqy-microhei", "notosanssc", "notosanscjk", "droidsansfallback", "sourcehansans",
        "notoserifcjk", "wqy", "uming", "ukai", "msyh", "simhei", "simsun", "pingfang", "hiragino",
    )
    cjk_broad_pats = ("ipa", "cjk", "han")
    cjk_false_pos = ("hand", "chancery")
    valid_exts = (".ttf", ".otf", ".ttc")

    def _consider(p: Path) -> None:
        if p.suffix.lower() not in valid_exts:
            return
        sp = str(p)
        nl = p.name.lower()
        nl_compact = re.sub(r"[\s_-]+", "", nl)
        if len(latin_fonts) < 4 and sp not in seen_latin and any(lp in nl for lp in latin_pats):
            seen_latin.add(sp)
            latin_fonts.append(sp)
        if sp not in seen_cjk:
            if len(cjk_primary_hits) < 4 and any(cp in nl or (cp.isalnum() and cp in nl_compact) for cp in cjk_primary_pats):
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
    renderers: Dict[str, Any] = {
        "playwright_chromium": False,
        "system_browser": None,
        "inkscape": None,
        "rsvg_convert": None,
        "cairosvg": False,
    }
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

    discovered_files = _walk_files(input_dir)
    corrupt_files: List[Dict[str, Any]] = []

    case_obj: Dict[str, Any] = {}
    if (input_dir / "case.json").exists():
        try:
            case_obj = json.loads(_read_text_multi(input_dir / "case.json"))
        except Exception as e:
            corrupt_files.append({"file": "case.json", "error": f"Invalid case.json: {e}"})
    task_md = _read_text_multi(input_dir / "task.md") if (input_dir / "task.md").exists() else ""

    workorder: Dict[str, Any] = {}
    wo_path = _find_workorder_path(input_dir, discovered_files)
    wo_rel: Optional[str] = None
    if wo_path is not None:
        try:
            wo_rel = str(wo_path.relative_to(input_dir)).replace("\\", "/")
            workorder = json.loads(_read_text_multi(wo_path))
        except Exception as e:
            corrupt_files.append({"file": wo_rel or wo_path.name, "error": f"Invalid workorder JSON: {e}"})

    contract = _parse_contract(case_obj, workorder)
    provenance = _scan_provenance_mounts(input_dir, work_dir)
    hint_refs = _extract_figure_refs(task_md + "\n" + json.dumps(workorder, ensure_ascii=False))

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
    for skey in _EDIT_WO_SVG_KEYS:
        sval = workorder.get(skey)
        if isinstance(sval, str) and sval.strip() and sval not in declared:
            declared.append(sval)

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
    json_files: List[Dict[str, Any]] = []
    images: List[Dict[str, Any]] = []
    other_files: List[Dict[str, Any]] = []
    all_bio_corpus: List[str] = [task_md, json.dumps(workorder, ensure_ascii=False)]

    skip_rels = {"case.json", "task.md"}
    if wo_rel:
        skip_rels.add(wo_rel)

    for p in discovered_files:
        rel = str(p.relative_to(input_dir)).replace("\\", "/")
        if rel in skip_rels:
            continue
        nl = p.name.lower()
        if nl in ("resources.yaml", "resources.yml") or nl.startswith("scientific-tools-provenance"):
            continue
        ext = p.suffix.lower()
        if ext == ".pdf":
            info = _parse_pdf(p, work_dir, hint_refs, explicit_ocr or [], t0, rel=rel)
            pdfs.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
            else:
                all_bio_corpus.append(info.get("sample_text", ""))
        elif ext in (".csv", ".tsv"):
            info = _parse_csv_tsv(p, work_dir, rel=rel)
            tables.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
        elif ext == ".xlsx":
            info = _parse_xlsx(p, work_dir, rel=rel)
            tables.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
        elif ext in (".docx", ".pptx"):
            info = _parse_docx_pptx_stdlib(p, work_dir, rel=rel, t_start=t0)
            docs.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
            else:
                all_bio_corpus.append(info.get("preview", ""))
        elif ext == ".drawio":
            info = _parse_drawio(p, work_dir, rel=rel)
            docs.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
            else:
                all_bio_corpus.append(" ".join(info.get("sample_labels") or []))
        elif ext == ".svg":
            info = _inspect_svg(p, rel=rel)
            svgs.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
        elif ext == ".json":
            info = _parse_json_data(p, work_dir, rel=rel)
            json_files.append(info)
            if info.get("corrupt"):
                corrupt_files.append({"file": rel, "error": info.get("error")})
            else:
                all_bio_corpus.append(info.get("sample_text", ""))
        elif ext in (".md", ".txt", ".tex"):
            txt = _read_text_multi(p, 500_000)
            docs.append({"file": rel, "chars": len(txt), "preview": txt[:300]})
            all_bio_corpus.append(txt[:4000])
        elif ext in (".png", ".jpg", ".jpeg"):
            images.append(_probe_image_dims(p, rel=rel))
        elif ext in _OTHER_SCI_EXTS or (ext and not p.name.startswith(".")):
            try:
                sz = p.stat().st_size
            except Exception:
                sz = 0
            other_files.append({"file": rel, "ext": ext, "bytes": sz})

    # Detect wrong legacy domain label (e.g. non-biology domain on a biology paper)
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
        + sum(1 for x in docs if not x.get("corrupt"))
        + sum(1 for x in tables if not x.get("corrupt"))
        + sum(1 for x in json_files if not x.get("corrupt"))
        + len(images)
    )
    if usable_sources == 0 and (corrupt_files or missing_declared):
        rec_mode = "BLOCKED"
    elif _is_edit_svg_mode(svgs, workorder, task_md):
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
        "workorder_path": wo_rel,
        "workorder": workorder,
        "domain_label_mismatch": domain_mismatch,
        "recommended_mode": rec_mode,
        "missing_declared_files": missing_declared,
        "corrupt_files": corrupt_files,
        "pdfs": [{k: v for k, v in p.items() if k != "sample_text"} for p in pdfs],
        "tables": tables,
        "svgs": svgs,
        "docs": docs,
        "json_files": [{k: v for k, v in jf.items() if k != "sample_text"} for jf in json_files],
        "images": images,
        "other_files": other_files,
        "provenance": provenance,
        "environment": env_info,
    }
    summary_path = work_dir / "intake" / "intake_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    summary["summary_path"] = str(summary_path)
    return summary


def build_plan_guide(summary: Dict[str, Any]) -> str:
    """Opt-in pre-draw topology & visual checklist for CREATE/PARTIAL_CREATE (not emitted by default)."""
    if summary.get("recommended_mode") not in ("CREATE", "PARTIAL_CREATE"):
        return ""
    return (
        "PLAN_GUIDE (check in plan.txt):\n"
        "1) Transport: import=extra->transporter->cyto; export/efflux=cyto->transporter->extra.\n"
        "2) PTM/motif: keep ITSM-P/ITIM-P/pTyr on receptor or edge ptm=, never on recruited cytosolic partner sublabel.\n"
        "3) Redox/Enzyme: bridge cycled A<->B pairs into downstream target/enzyme; for every enzymatic step draw BOTH A->B AND E->B catalysis.\n"
        "4) Quant color: when any node uses log2fc, keep non-gene/cell/process nodes neutral gray (kind='process' or is_na=True), never pale blue.\n"
        "5) Membrane: place transmembrane receptors, ligands/checkpoints, channels & ectoenzymes via receptor()/synapse_receptor(), never cytosolic node()."
    )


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
            continue
        ks_path = p.get("key_sections_path")
        kp_str = _fmt_page_ranges(p.get("key_section_pages") or [])
        dp = p.get("dropped_pages") or []
        has_vis = bool(p.get("scan_pages") or p.get("rendered_pages"))
        if ks_path:
            if dp:
                dp_str = _fmt_page_ranges(dp)
                ks_lbl = f"READ_KEY_SECTIONS(p[{kp_str}] ; omitted_p=[{dp_str}] -> full_text.txt available)={ks_path}"
                if not has_vis:
                    lines.append(f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c | {ks_lbl}")
                else:
                    lines.append(
                        f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c | scans={p['scan_pages']} "
                        f"| rendered={p['rendered_pages']} | ocr={p['ocr_pages_done']} | {ks_lbl} | dir={p['text_dir']}"
                    )
            elif not has_vis:
                lines.append(
                    f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c | READ_KEY_SECTIONS_ONLY(p[{kp_str}])={ks_path}"
                )
            else:
                lines.append(
                    f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c | scans={p['scan_pages']} "
                    f"| rendered={p['rendered_pages']} | ocr={p['ocr_pages_done']} "
                    f"| key_sections(p[{kp_str}])={ks_path} | dir={p['text_dir']}"
                )
        else:
            lines.append(
                f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c | scans={p['scan_pages']} "
                f"| rendered={p['rendered_pages']} | ocr={p['ocr_pages_done']} | dir={p['text_dir']}"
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
        doc_parts: List[str] = []
        for d in summary["docs"]:
            if d.get("corrupt"):
                doc_parts.append(f"{d['file']}(CORRUPT)")
                continue
            cnt = d.get("chars", d.get("cell_labels_count", 0))
            out_ref = d.get("json_path") or d.get("text_path") or ""
            extra_bits: List[str] = []
            if d.get("edges_count"):
                extra_bits.append(f"e={d['edges_count']}")
            if d.get("media_files"):
                extra_bits.append(f"media={len(d['media_files'])}")
            if d.get("slide_pngs"):
                extra_bits.append(f"slides_png={len(d['slide_pngs'])}")
            meta_s = f"{cnt},{','.join(extra_bits)}" if extra_bits else str(cnt)
            doc_parts.append(f"{d['file']}({meta_s})->{out_ref}" if out_ref else f"{d['file']}({meta_s})")
        lines.append("DOCS=" + ", ".join(doc_parts))
    if summary.get("json_files"):
        j_parts: List[str] = []
        for jf in summary["json_files"]:
            if jf.get("corrupt"):
                j_parts.append(f"{jf['file']}(CORRUPT)")
            else:
                k_desc = ",".join(jf.get("top_level_keys", [])[:5])
                p_ref = f"->{jf['preview_path']}" if jf.get("preview_path") else ""
                j_parts.append(f"{jf['file']}({jf['root_type']}:{jf['record_count']};keys=[{k_desc}]){p_ref}")
        lines.append("JSON=" + ", ".join(j_parts))
    if summary.get("images"):
        lines.append(
            "IMAGES=" + ", ".join(f"{im['file']}({im.get('width')}x{im.get('height')})" for im in summary["images"])
        )
    if summary.get("other_files"):
        lines.append(
            "OTHER_FILES=" + ", ".join(f"{o['file']}({o['bytes']}B)" for o in summary["other_files"][:10])
        )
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
        lines.append(
            f"NEXT_STEP: Turn A: 12-18L /app/work/plan.txt; Turn B: /app/work/build_figure.py "
            f"(1 bc.AutoPathway; 2-state >=3-cell: 1 layout='multi_cell' with 6 cells (3 Untreated+3 Treated -> auto 2-row), never 2 SVGs) "
            f"& audit_export.py --run-script /app/work/build_figure.py --mode checkpoint{st_flag} --preview; "
            f"inspect preview_inspect.png once (read_image) before --mode final --preview-checked (no scripts/*.py reads)."
        )
    lines.append(f"SUMMARY_JSON={summary['summary_path']}")
    out = "\n".join(lines)
    if len(out) > STD_STDOUT_LIMIT:
        out = out[: STD_STDOUT_LIMIT - 25] + "\n...[TRUNCATED<=2500c]"
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Multi-format biological intake & environment probe (<=24s, <=2500c).")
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
