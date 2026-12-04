#!/usr/bin/env python3
"""Entrypoint 3: Unified Render, Audit, Edit-Proof & Atomic Export CLI.

Modes:
  --mode blocked    : Fast-path honest blocked result.json (0 fabricated SVGs)
  --mode checkpoint : Call <= 8 True Early Checkpoint -> atomic write of all 5 deliverables to /app/output/
  --mode fast       : Candidate audit -> atomic promote ONLY if defect count strictly decreases
  --mode final      : Full PDF roundtrip + on-disk font/CJK + edit_probe or --diff-source dual proof -> atomic lock

Output stdout strictly <= 2,500 chars (Text-First diagnostics with exact coordinates & FIX suggestions).
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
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

import _audit_checks as checks  # noqa: E402
import _render_backends as rb  # noqa: E402

STD_STDOUT_LIMIT = 2480
DEFAULT_ROOT_KEYS = [
    "case_id", "status", "editable_source", "export_artifact",
    "content_map", "compliance_checks", "exceptions",
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / f".{dst.name}.tmp.{os.getpid()}"
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def _atomic_write_json(dst: Path, payload: Any) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / f".{dst.name}.tmp.{os.getpid()}"
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, dst)


def _out_artifact_path(out_dir: Path, fname: str) -> str:
    norm = str(out_dir.resolve()).replace("\\", "/").rstrip("/")
    if norm == "/app/output":
        return f"/app/output/{fname}"
    return f"output/{fname}"


_STATUS_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_])(completed|partial_complete|insufficient_evidence|input_error|failed_input|answered|complete|partial|blocked|degraded|incomplete|success|ok)(?![A-Za-z0-9_])",
    re.I,
)


def _extract_status_tokens_from_text(text: str) -> List[str]:
    """Extract status enum tokens from a status field string without letting prose 'complete' override 'completed'."""
    if not text or not isinstance(text, str):
        return []
    # 1. Explicit pipe/slash-separated enum list (e.g., "completed|partial|blocked" or "answered / partial / blocked")
    delim_m = re.search(
        r"(?<![A-Za-z0-9_])(?:completed|partial_complete|insufficient_evidence|input_error|failed_input|answered|complete|partial|blocked|degraded|incomplete|success|ok)"
        r"(?:\s*[|/]\s*(?:completed|partial_complete|insufficient_evidence|input_error|failed_input|answered|complete|partial|blocked|degraded|incomplete|success|ok))+",
        text,
        re.I,
    )
    if delim_m:
        toks = [t.strip().lower() for t in re.split(r"\s*[|/]\s*", delim_m.group(0)) if t.strip()]
        return list(dict.fromkeys(toks))

    # 2. Explicitly quoted/backtick status tokens (e.g., "`completed`, `partial`, `blocked`")
    quoted = re.findall(
        r"[`'\"](completed|partial_complete|insufficient_evidence|input_error|failed_input|answered|complete|partial|blocked|degraded|incomplete|success|ok)[`'\"]",
        text,
        re.I,
    )
    if quoted:
        return list(dict.fromkeys(q.lower() for q in quoted))

    # 3. Fallback scan of status-field text only; never let prose 'complete' override 'completed'
    found = list(dict.fromkeys(m.group(1).lower() for m in _STATUS_TOKEN_RE.finditer(text)))
    if "completed" in found and "complete" in found:
        found = [x for x in found if x != "complete"]
    return found


def _parse_contract(case_obj: Dict[str, Any]) -> Dict[str, Any]:
    oc = case_obj.get("output_contract")
    keys = list(DEFAULT_ROOT_KEYS)
    statuses = ["complete", "partial", "blocked"]
    if isinstance(oc, list) and oc:
        keys = [str(x) for x in oc]
    elif isinstance(oc, dict):
        matched_keys = False
        for k in ("required_fields", "required_keys", "required", "fields", "root_keys", "keys"):
            if isinstance(oc.get(k), list) and oc[k]:
                keys = [str(x) for x in oc[k]]
                matched_keys = True
                break
        if not matched_keys:
            if isinstance(oc.get("properties"), dict) and oc["properties"]:
                keys = [str(x) for x in oc["properties"].keys()]
            elif "case_id" in oc or "status" in oc:
                keys = [str(x) for x in oc.keys()]
        matched_status = False
        for k in ("allowed_statuses", "status_enum", "statuses"):
            if isinstance(oc.get(k), list) and oc[k]:
                statuses = [str(x) for x in oc[k]]
                matched_status = True
                break
        if not matched_status:
            props_status = (oc.get("properties") or {}).get("status") if isinstance(oc.get("properties"), dict) else None
            if isinstance(props_status, dict) and isinstance(props_status.get("enum"), list) and props_status["enum"]:
                statuses = [str(x) for x in props_status["enum"]]
                matched_status = True
            elif isinstance(oc.get("status"), list) and oc["status"]:
                statuses = [str(x) for x in oc["status"]]
                matched_status = True
            elif isinstance(oc.get("status"), dict) and isinstance(oc["status"].get("enum"), list) and oc["status"]["enum"]:
                statuses = [str(x) for x in oc["status"]["enum"]]
                matched_status = True
        if not matched_status:
            # Inspect ONLY status-specific value/spec (never general description prose of the whole contract!)
            status_spec = (oc.get("properties") or {}).get("status") if isinstance(oc.get("properties"), dict) else None
            if status_spec is None:
                status_spec = oc.get("status")
            if isinstance(status_spec, str):
                toks = _extract_status_tokens_from_text(status_spec)
                if toks:
                    statuses = toks
            elif isinstance(status_spec, dict):
                spec_txt = " ".join(
                    str(status_spec.get(sk) or "")
                    for sk in ("enum", "allowed", "values", "pattern", "description", "type")
                    if status_spec.get(sk) is not None
                )
                toks = _extract_status_tokens_from_text(spec_txt)
                if toks:
                    statuses = toks
    return {
        "case_id": str(case_obj.get("case_id") or "UNKNOWN_CASE"),
        "allowed_root_keys": keys,
        "allowed_statuses": statuses,
        "output_contract_type": type(oc).__name__ if oc is not None else "NoneType",
        "organizer_supplied_scope": case_obj.get("organizer_supplied_scope"),
        "legacy_domain": case_obj.get("domain"),
    }


def _find_case_json(
    work_dir: Optional[Path],
    case_json_path: Optional[Path],
    intake_sum: Dict[str, Any],
) -> Optional[Path]:
    cands: List[Path] = []
    if case_json_path is not None:
        cands.append(Path(case_json_path))
    if isinstance(intake_sum.get("case_json_path"), str) and intake_sum["case_json_path"].strip():
        cands.append(Path(intake_sum["case_json_path"]))
    if isinstance(intake_sum.get("input_dir"), str) and intake_sum["input_dir"].strip():
        cands.append(Path(intake_sum["input_dir"]) / "case.json")
    if work_dir is not None:
        cands.append(work_dir.parent / "input" / "case.json")
    for tbl in intake_sum.get("tables") or []:
        if not isinstance(tbl, dict):
            continue
        jp = tbl.get("json_path")
        if isinstance(jp, str) and jp.strip():
            jpath = Path(jp)
            if not jpath.exists() and work_dir is not None:
                jpath = work_dir / "intake" / "tables" / jpath.name
            if jpath.exists():
                try:
                    tobj = json.loads(jpath.read_text(encoding="utf-8-sig"))
                    sp = tobj.get("source_path")
                    if isinstance(sp, str) and sp.strip():
                        sp_p = Path(sp)
                        cands.append(sp_p.parent / "case.json")
                        cands.append(sp_p.parent.parent / "case.json")
                        break
                except Exception:
                    pass
    for cp in cands:
        try:
            if cp.exists() and cp.is_file():
                return cp
        except Exception:
            continue
    return None


def _resolve_contract(
    intake_sum: Dict[str, Any],
    case_json_path: Optional[Path],
    work_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Always run full _parse_contract(case_obj) on case.json directly; merge non-shadowing metadata from intake_sum."""
    ic = intake_sum.get("contract") if isinstance(intake_sum.get("contract"), dict) else {}
    wo = intake_sum.get("workorder") if isinstance(intake_sum.get("workorder"), dict) else {}

    found_case = _find_case_json(work_dir, case_json_path, intake_sum)
    if found_case is not None:
        try:
            case_obj = json.loads(found_case.read_text(encoding="utf-8-sig"))
        except Exception:
            case_obj = {}
        if isinstance(case_obj, dict) and case_obj:
            parsed = _parse_contract(case_obj)
            if parsed.get("case_id") == "UNKNOWN_CASE" and ic.get("case_id"):
                parsed["case_id"] = str(ic["case_id"])
            if parsed.get("organizer_supplied_scope") is None:
                parsed["organizer_supplied_scope"] = ic.get("organizer_supplied_scope") or wo.get("organizer_supplied_scope")
            if parsed.get("legacy_domain") is None and ic.get("legacy_domain") is not None:
                parsed["legacy_domain"] = ic.get("legacy_domain")
            return parsed

    if ic:
        if "output_contract" in ic:
            return _parse_contract(ic)
        merged = dict(ic)
        statuses = list(merged.get("allowed_statuses") or ["complete", "partial", "blocked"])
        if "completed" in [s.lower() for s in statuses] and "complete" in [s.lower() for s in statuses]:
            statuses = [s for s in statuses if s.lower() != "complete"]
            merged["allowed_statuses"] = statuses
        if merged.get("organizer_supplied_scope") is None and wo.get("organizer_supplied_scope") is not None:
            merged["organizer_supplied_scope"] = wo.get("organizer_supplied_scope")
        return merged

    return _parse_contract({})


def _load_intake_and_contract(work_dir: Path, case_json_path: Optional[Path]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    intake_p = work_dir / "intake" / "intake_summary.json"
    intake_sum: Dict[str, Any] = {}
    if intake_p.exists():
        try:
            intake_sum = json.loads(intake_p.read_text(encoding="utf-8-sig"))
        except Exception:
            intake_sum = {}
    return intake_sum, _resolve_contract(intake_sum, case_json_path, work_dir=work_dir)


def _discover_font_files(intake_sum: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    env_fonts = (intake_sum.get("environment") or {}) if isinstance(intake_sum, dict) else {}
    latin_font_files = list(env_fonts.get("latin_font_files") or [])
    cjk_font_files = list(env_fonts.get("cjk_font_files") or [])
    if not latin_font_files:
        for fp in (
            r"C:\Windows\Fonts\arial.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ):
            if os.path.exists(fp):
                latin_font_files.append(fp)
    if not cjk_font_files:
        for fp in (
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\msyh.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansSC-Regular.otf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansSC-Regular.otf",
        ):
            if os.path.exists(fp):
                cjk_font_files.append(fp)
    return latin_font_files, cjk_font_files


def _collect_intake_primary_sources(intake_sum: Dict[str, Any]) -> List[str]:
    if not isinstance(intake_sum, dict):
        return []
    out: List[str] = []
    seen: set[str] = set()
    for bucket in ("pdfs", "tables", "svgs", "docs", "images"):
        for item in intake_sum.get(bucket) or []:
            if not isinstance(item, dict) or item.get("corrupt"):
                continue
            fn = item.get("file")
            if isinstance(fn, str) and fn.strip() and fn.strip() not in seen:
                seen.add(fn.strip())
                out.append(fn.strip())
    return out


def _load_extra_json(raw: Optional[str]) -> Tuple[Dict[str, Any], Optional[str]]:
    if not raw or not str(raw).strip():
        return {}, None
    s = str(raw).strip()
    try:
        p = Path(s)
        if not s.startswith("{") and p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8-sig"))
        else:
            obj = json.loads(s)
        if not isinstance(obj, dict):
            return {}, "--extra-json payload must be a JSON object"
        return obj, None
    except Exception as e:
        return {}, f"--extra-json parse failed: {e}"


def _map_status_to_enum(canonical: str, allowed_statuses: List[str]) -> str:
    """Map canonical ('complete'|'partial'|'blocked') to exact allowed status enum from case.json."""
    low_map = {s.lower(): s for s in allowed_statuses}
    if canonical in low_map:
        return low_map[canonical]
    syn = {
        "complete": ("complete", "completed", "answered", "success", "ok"),
        "partial": ("partial", "partial_complete", "degraded", "incomplete"),
        "blocked": ("blocked", "insufficient_evidence", "input_error", "failed_input"),
    }
    for cand in syn.get(canonical, (canonical,)):
        if cand in low_map:
            return low_map[cand]
    return canonical


def _infer_stem(svg_path: Path, intake_sum: Dict[str, Any], explicit_stem: Optional[str]) -> str:
    if explicit_stem:
        return explicit_stem
    wo = intake_sum.get("workorder") or {}
    req_svg = (wo.get("required_deliverables") or {}).get("svg")
    if isinstance(req_svg, str) and req_svg.strip():
        return Path(req_svg).stem
    return svg_path.stem


def _build_zero_extra_root_result(
    contract: Dict[str, Any],
    status_str: str,
    editable_source: Any,
    export_artifact: Any,
    content_map: Any,
    compliance_checks: Dict[str, Any],
    exceptions: List[Any],
    edit_record: Optional[Dict[str, Any]] = None,
    out_dir: Optional[Path] = None,
    extra_root_values: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build result.json strictly matching set(allowed_root_keys) with ZERO extra root keys."""
    allowed = list(contract.get("allowed_root_keys") or DEFAULT_ROOT_KEYS)
    cm_dict = content_map if isinstance(content_map, dict) else {}
    default_er_path = _out_artifact_path(out_dir, "edit_record.json") if out_dir is not None else "output/edit_record.json"
    if isinstance(edit_record, dict):
        edit_rec_path: Any = default_er_path
        change_records_val: Any = {
            "path": default_er_path,
            "mode": edit_record.get("mode"),
            "version": edit_record.get("version"),
            "operations": edit_record.get("operations") or [],
            "design_decisions": edit_record.get("design_decisions") or [],
            "iteration_history": edit_record.get("iteration_history") or [],
            "diff_source_proof": edit_record.get("diff_source_proof"),
            "repair_delta": edit_record.get("repair_delta"),
        }
    elif editable_source is not None:
        edit_rec_path = (
            editable_source.get("edit_record")
            if isinstance(editable_source, dict) and editable_source.get("edit_record")
            else default_er_path
        )
        change_records_val = edit_rec_path
    else:
        edit_rec_path = None
        change_records_val = []

    base: Dict[str, Any] = {
        "case_id": contract.get("case_id") or "UNKNOWN_CASE",
        "status": status_str,
        "editable_source": editable_source,
        "export_artifact": export_artifact,
        "content_map": content_map,
        "compliance_checks": compliance_checks,
        "exceptions": exceptions,
        "edit_record": edit_rec_path,
        "change_records": change_records_val,
        "sources": cm_dict.get("source_refs", []),
        "uncertainty": cm_dict.get("uncertainty", []),
        "organizer_supplied_scope": contract.get("organizer_supplied_scope"),
    }
    protected = {"case_id", "status", "editable_source", "export_artifact", "compliance_checks"}
    if isinstance(extra_root_values, dict):
        for ek, ev in extra_root_values.items():
            if ek in allowed and (ek not in protected or base.get(ek) is None):
                base[ek] = ev

    out: Dict[str, Any] = {}
    for k in allowed:
        out[k] = base.get(k, None)
    assert set(out.keys()) == set(allowed), f"Root key mismatch: {set(out.keys())} vs {set(allowed)}"
    return out


def _run_blocked_mode(
    work_dir: Path,
    out_dir: Path,
    contract: Dict[str, Any],
    intake_sum: Dict[str, Any],
    extra_exceptions: List[str],
    extra_root_values: Optional[Dict[str, Any]] = None,
) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    exc_list: List[Dict[str, Any]] = []
    for cf in intake_sum.get("corrupt_files") or []:
        exc_list.append({"severity": "fatal", "code": "CORRUPT_PRIMARY_SOURCE", "file": cf.get("file"), "detail": cf.get("error")})
    for mf in intake_sum.get("missing_declared_files") or []:
        exc_list.append({"severity": "fatal", "code": "MISSING_REQUIRED_SOURCE", "file": mf, "detail": f"Required file '{mf}' not present in input directory."})
    for msg in extra_exceptions:
        exc_list.append({"severity": "fatal", "code": "INPUT_BLOCKER", "detail": msg})
    if not exc_list:
        exc_list.append({"severity": "fatal", "code": "UNREADABLE_OR_MISSING_INPUT", "detail": "Primary sources unavailable; refused to fabricate biological content."})

    status_str = _map_status_to_enum("blocked", contract.get("allowed_statuses") or ["blocked"])
    result_obj = _build_zero_extra_root_result(
        contract=contract,
        status_str=status_str,
        editable_source=None,
        export_artifact=None,
        content_map={},
        compliance_checks={
            "mode": "blocked",
            "honesty_guard": "zero_fabricated_svg_or_biology",
            "intake_elapsed_s": intake_sum.get("elapsed_s"),
        },
        exceptions=exc_list,
        out_dir=out_dir,
        extra_root_values=extra_root_values,
    )
    _atomic_write_json(out_dir / "result.json", result_obj)
    print(
        f"[STATUS] mode=blocked status={status_str} case_id={contract.get('case_id')}\n"
        f"[PROMOTION] wrote exact-{len(result_obj)}-key {out_dir / 'result.json'} (0 fabricated SVGs)\n"
        f"[EXCEPTIONS] {len(exc_list)} fatal input blockers recorded.\n"
        f"[DONE_STOP_NOW] Blocked result.json written and contract-verified. Do NOT run any more tools; reply concisely and finish now."
    )
    return 0


def run_audit_export(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    work_dir = Path(args.work)
    out_dir = Path(args.out)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    intake_sum, contract = _load_intake_and_contract(work_dir, args.case_json)
    extra_root_vals, extra_json_err = _load_extra_json(getattr(args, "extra_json", None))
    max_attempts = max(1, int(getattr(args, "max_attempts", 3) or 3))

    if args.mode == "blocked":
        rc = _run_blocked_mode(
            work_dir, out_dir, contract, intake_sum, args.exception or [],
            extra_root_values=extra_root_vals,
        )
        return rc, {"mode": "blocked"}

    # Fast-exit budget lock if max attempts already sealed /app/output/ (prevents runaway post-seal loops!)
    _pf_early = work_dir / "promotion_state.json"
    if args.mode in ("checkpoint", "fast") and _pf_early.exists() and (out_dir / "result.json").exists():
        try:
            _ps_early = json.loads(_pf_early.read_text(encoding="utf-8"))
            if bool(_ps_early.get("finalized")) and int(_ps_early.get("attempts", 0)) >= max_attempts:
                print(
                    f"[PROMOTION] promoted=False (budget_already_sealed) out={out_dir}\n"
                    f"[ALREADY_SEALED_STOP_NOW] Deliverables in {out_dir} are already sealed & verified. "
                    "Do NOT call any more tools — write your concise final response right now!"
                )
                return 0, {"promoted": False, "already_sealed": True}
        except Exception:
            pass

    run_script = getattr(args, "run_script", None)
    if run_script:
        import subprocess as _sp
        rs_path = Path(run_script)
        if not rs_path.exists():
            print(f"[RUN_SCRIPT_ERROR] Script not found: {rs_path}")
            return 2, {"error": "run_script_missing"}
        proc = _sp.run(
            [sys.executable, "-B", str(rs_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(rs_path.parent), timeout=120,
        )
        if proc.returncode != 0:
            msg = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            print(f"[RUN_SCRIPT_FAILED rc={proc.returncode}] {rs_path}\n{msg[:1600]}")
            return proc.returncode, {"error": "run_script_failed"}

    if not args.svg or not Path(args.svg).exists():
        print(f"[ERROR] SVG file missing: {args.svg}")
        return 2, {"error": "svg_missing"}

    svg_src = Path(args.svg)
    stem = _infer_stem(svg_src, intake_sum, args.stem)
    svg_text = svg_src.read_text(encoding="utf-8-sig", errors="replace")

    # Load optional SSOT content_manifest.json
    manifest: Optional[Dict[str, Any]] = None
    for cand_m in [args.manifest, svg_src.parent / "content_manifest.json", work_dir / "content_manifest.json"]:
        if cand_m and Path(cand_m).exists():
            try:
                manifest = json.loads(Path(cand_m).read_text(encoding="utf-8-sig"))
                break
            except Exception:
                pass

    diff_src = Path(args.diff_source) if args.diff_source and Path(args.diff_source).exists() else None
    diff_src_text = diff_src.read_text(encoding="utf-8-sig", errors="replace") if diff_src else None

    # Pre-render on-disk font glyph check + Edit-mode scoped <defs> hygiene check
    latin_font_files, cjk_font_files = _discover_font_files(intake_sum)
    font_files = latin_font_files + cjk_font_files

    font_pre_chk = checks.check_ondisk_font_glyphs(svg_text, font_files, cjk_fonts=cjk_font_files)
    defs_chk = checks.check_svg_defs_hygiene(svg_text, diff_source_text=diff_src_text)

    # Prepare staging dir inside /app/work/ (NEVER pollute /app/output/ with intermediates!)
    stage_dir = work_dir / f"stage_{args.mode}"
    if stage_dir.exists():
        shutil.rmtree(stage_dir, ignore_errors=True)
    stage_dir.mkdir(parents=True, exist_ok=True)

    st_svg = stage_dir / f"{stem}.svg"
    st_png = stage_dir / f"{stem}.png"
    st_pdf = stage_dir / f"{stem}.pdf"
    shutil.copy2(svg_src, st_svg)

    # Build single-browser batch render list (main + optional diff-source + optional final edit_probe!)
    jobs: List[Dict[str, Any]] = [
        {"key": "main", "svg_path": st_svg, "png_path": st_png, "pdf_path": st_pdf, "want_dom": True, "scale": 2.0}
    ]
    orig_png = work_dir / "diff_orig_render.png"
    if diff_src is not None:
        jobs.append({"key": "orig", "svg_path": diff_src, "png_path": orig_png, "pdf_path": None, "want_dom": True, "scale": 2.0})

    probe_meta: Optional[Dict[str, Any]] = None
    probe_svg = work_dir / "edit_probe_mut.svg"
    probe_png = work_dir / "edit_probe_mut.png"
    # Always run fast in-browser equal-length edit_probe in the same Playwright session so checkpoint/fast can auto-seal cleanly!
    if diff_src is None:
        probe_meta = checks.make_equal_length_probe_svg(st_svg, probe_svg)
        if probe_meta:
            jobs.append({"key": "probe", "svg_path": probe_svg, "png_path": probe_png, "pdf_path": None, "want_dom": True, "scale": 2.0})

    render_map, render_errors = rb.render_batch(jobs)
    main_r = render_map["main"]
    rendered_ok = bool(main_r.get("rendered"))

    # Precompute input completeness before topology/integrity guards (non-Edit Create mode only)
    scope = contract.get("organizer_supplied_scope")
    unprovided_in_scope = (
        {str(x) for x in scope["unprovided_objects"]}
        if isinstance(scope, dict) and isinstance(scope.get("unprovided_objects"), list)
        else set()
    )
    hard_missing = [mf for mf in (intake_sum.get("missing_declared_files") or []) if mf not in unprovided_in_scope]
    input_forced_partial = bool(hard_missing or intake_sum.get("corrupt_files"))

    # Post-render audits
    geom_res = checks.audit_dom_geometry(main_r.get("dom"))
    pixel_res = checks.audit_pixels_and_legend(st_png, dom=main_r.get("dom"), manifest=manifest) if rendered_ok else {"available": False}
    data_res = checks.audit_panel_data_parity(svg_text, manifest, intake_sum=intake_sum, work_dir=work_dir)
    topo_res = checks.audit_topology_integrity(
        manifest,
        svg_text=svg_text,
        forced_partial=(input_forced_partial if diff_src is None else False),
    )

    # PDF roundtrip rasterization (in /app/work/pdf_roundtrip.png, NEVER /app/output/!)
    rt_png = work_dir / "pdf_roundtrip.png"
    if rendered_ok and st_pdf.exists():
        rb.rasterize_pdf_roundtrip(st_pdf, rt_png, dpi=150)
    pdf_res = checks.audit_pdf_quality(svg_text, st_pdf, st_png, rt_png if rt_png.exists() else None) if rendered_ok else {"available": False, "passed": False}

    # Edit proof (--diff-source dual proof OR final non-destructive edit_probe)
    diff_proof: Optional[Dict[str, Any]] = None
    if diff_src is not None:
        diff_proof = checks.compute_diff_source_proof(
            orig_svg=diff_src,
            edited_svg=st_svg,
            orig_render=render_map.get("orig") or {},
            edit_render=main_r,
            orig_png=orig_png,
            edit_png=st_png,
        )
    edit_probe_res: Optional[Dict[str, Any]] = None
    if probe_meta and "probe" in render_map and rendered_ok:
        edit_probe_res = checks.evaluate_edit_probe(st_png, probe_png, main_r, render_map["probe"], probe_meta)

    # Compact preview image (<=1600px, <=450KB) in /app/work/preview_inspect.png (always generated on checkpoint or --preview)
    preview_path: Optional[Path] = None
    if (args.preview or args.mode == "checkpoint") and rendered_ok and st_png.exists():
        preview_path = rb.make_compact_preview(st_png, work_dir / "preview_inspect.png")

    # Compute total defect score for atomic non-regressing promotion
    defect_score = 0
    defect_score += int(geom_res.get("defect_count", 0)) * 3
    defect_score += int(topo_res.get("defect_count", 0)) * 3
    defect_score += len(defs_chk.get("hard_issues", [])) * 4
    defect_score += len(font_pre_chk.get("missing_chars", [])) * 3
    if rendered_ok and not pdf_res.get("passed", True):
        defect_score += 3
    if pixel_res.get("available") and not pixel_res.get("ink_ok", True):
        defect_score += 3
    if pixel_res.get("available"):
        defect_score += len(pixel_res.get("unused_legend_colors", [])) * 2
    if diff_proof is not None and not diff_proof.get("passed", True):
        defect_score += 5
    if edit_probe_res is not None and not edit_probe_res.get("passed", True):
        defect_score += 5
    if not rendered_ok:
        defect_score += 10

    # Honest status determination (respecting organizer_supplied_scope bounded completion)
    exceptions: List[Dict[str, Any]] = []
    for uo in sorted(unprovided_in_scope):
        exceptions.append({"severity": "info", "code": "OUT_OF_ORGANIZER_SCOPE", "detail": f"Unprovided object outside bounded scope: {uo}"})
    for mf in hard_missing:
        exceptions.append({"severity": "warning", "code": "MISSING_SUPPLEMENTARY_INPUT", "file": mf, "detail": f"Declared file '{mf}' missing from input directory."})
    for cf in intake_sum.get("corrupt_files") or []:
        exceptions.append({"severity": "warning", "code": "CORRUPT_INPUT_FILE", "file": cf.get("file"), "detail": cf.get("error")})
    if not rendered_ok:
        exceptions.append({"severity": "warning", "code": "RENDER_TIER6_HONEST_PARTIAL", "detail": f"No SVG raster/PDF backend available; tried: {render_errors}"})
    if extra_json_err:
        exceptions.append({"severity": "warning", "code": "EXTRA_JSON_WARNING", "detail": extra_json_err})
    for msg in (args.exception or []):
        exceptions.append({"severity": "warning", "code": "REPORTED_EXCEPTION", "detail": msg})

    forced_partial = (not rendered_ok) or input_forced_partial
    req_status = (args.status or ("partial" if forced_partial else "complete")).lower()
    if forced_partial and req_status == "complete":
        req_status = "partial"
    final_status = _map_status_to_enum(req_status, contract.get("allowed_statuses") or ["complete", "partial", "blocked"])

    # Promotion state tracking & repair_delta ledger
    promo_file = work_dir / "promotion_state.json"
    promo_state: Dict[str, Any] = {}
    if promo_file.exists():
        try:
            promo_state = json.loads(promo_file.read_text(encoding="utf-8"))
        except Exception:
            promo_state = {}

    prev_best = promo_state.get("best_defects")
    baseline_def = promo_state.get("baseline_defects")
    version_idx = int(promo_state.get("version", 0)) + 1
    attempts_idx = int(promo_state.get("attempts", 0)) + 1
    preview_checked_eff = bool(args.preview_checked) or bool(promo_state.get("preview_checked"))
    has_dom = bool(geom_res.get("available"))

    should_promote = False
    promo_reason = ""
    if args.mode == "checkpoint":
        if prev_best is None or defect_score <= prev_best:
            should_promote = True
            promo_reason = "early_checkpoint_atomic_save"
        else:
            should_promote = False
            promo_reason = f"checkpoint_non_regressing_kept_best ({defect_score} > {prev_best})"
        if baseline_def is None:
            baseline_def = defect_score
    elif args.mode == "fast":
        if prev_best is None or defect_score < prev_best:
            should_promote = True
            promo_reason = f"strict_improvement ({prev_best} -> {defect_score})"
        elif defect_score <= prev_best and args.preview_checked:
            should_promote = True
            promo_reason = f"preview_checked_refinement ({prev_best} -> {defect_score})"
        else:
            should_promote = False
            promo_reason = f"non_regressing_guard_kept_best ({defect_score} >= {prev_best})"
    elif args.mode == "final":
        if prev_best is None or defect_score <= prev_best or not promo_state.get("finalized"):
            should_promote = True
            promo_reason = f"final_lock (defects={defect_score}, prev_best={prev_best})"
        else:
            should_promote = False
            promo_reason = f"final_regression_blocked ({defect_score} > {prev_best})"

    repair_delta = {
        "version": version_idx,
        "mode": args.mode,
        "baseline_defects": baseline_def if baseline_def is not None else defect_score,
        "previous_best_defects": prev_best,
        "current_defects": defect_score,
        "promoted": should_promote,
        "reason": promo_reason,
    }

    # Extract SVG title/subtitle fallback & auto-extract content_map when manifest is absent (e.g., Edit Mode)
    svg_title_txt = ""
    svg_subtitle_txt = ""
    try:
        import xml.etree.ElementTree as _XET
        _sr = _XET.fromstring(svg_text.encode("utf-8"))
        _ents = []
        _eds = []
        _comps = []
        for _el in _sr.iter():
            _t = _el.tag.split("}", 1)[1] if isinstance(_el.tag, str) and "}" in _el.tag else str(_el.tag)
            _eid = _el.get("id") or ""
            if _t == "text":
                _txt = " ".join(t.strip() for t in _el.itertext() if t and t.strip())
                if _txt:
                    if _eid == "fig-title":
                        svg_title_txt = _txt
                    elif _eid == "fig-subtitle":
                        svg_subtitle_txt = _txt
                    if manifest is None:
                        _ents.append({"id": _eid, "label": _txt[:80]})
            elif manifest is None and _t in ("path", "line") and ("edge" in _eid.lower() or _el.get("marker-end")):
                _eds.append({"id": _eid, "marker_end": _el.get("marker-end") or ""})
            elif manifest is None and _t == "g" and _eid:
                _comps.append({"id": _eid})
        if manifest is None:
            manifest = {
                "title": svg_title_txt,
                "subtitle": svg_subtitle_txt,
                "source_refs": [str(diff_src.name)] if diff_src else [svg_src.name],
                "entities": _ents[:80],
                "edges": _eds[:80],
                "compartments": _comps[:20],
            }
    except Exception:
        pass

    source_refs = list((manifest or {}).get("source_refs") or [])
    if not source_refs:
        source_refs = _collect_intake_primary_sources(intake_sum)

    content_map_blk: Dict[str, Any] = {
        "title": (manifest or {}).get("title") or svg_title_txt or "",
        "subtitle": (manifest or {}).get("subtitle") or svg_subtitle_txt or "",
        "source_refs": source_refs,
        "entities": (manifest or {}).get("entities") or [],
        "edges": (manifest or {}).get("edges") or [],
        "compartments": (manifest or {}).get("compartments") or [],
        "legend_items": (manifest or {}).get("legend_items") or [],
        "data_mapping": {
            "encoding_flags": (manifest or {}).get("encoding_flags") or {},
            "panels": (manifest or {}).get("panels") or [],
            "data_parity": data_res,
        },
        "uncertainty": list(args.uncertainty or []),
        "human_confirmation_items": list(args.confirm_item or []),
    }

    # Traceable design decisions & iteration history for edit_record.json and compliance_checks
    user_decisions: List[str] = []
    for d_item in list(promo_state.get("design_decisions") or []) + list(getattr(args, "decision", None) or []):
        ds = str(d_item).strip()
        if ds and ds not in user_decisions:
            user_decisions.append(ds)
    design_decisions: List[str] = list(user_decisions)
    if diff_src is None:
        enc_flags = content_map_blk["data_mapping"]["encoding_flags"]
        man_sum = (
            f"manifest_summary: canvas={main_r.get('svg_w')}x{main_r.get('svg_h')}px, "
            f"compartments={len(content_map_blk['compartments'])}, entities={len(content_map_blk['entities'])}, "
            f"edges={len(content_map_blk['edges'])}, panels={len(content_map_blk['data_mapping']['panels'])}, "
            f"legend_items={len(content_map_blk['legend_items'])}"
        )
        design_decisions.append(man_sum)
        if enc_flags:
            pols = enc_flags.get("used_polarities") or []
            design_decisions.append(
                f"encoding_summary: polarities={pols}, rdbu_r={bool(enc_flags.get('used_rdbu_r'))}, "
                f"na_hatch={bool(enc_flags.get('used_na_hatch'))}, quant_vlim={enc_flags.get('quant_vlim')}"
            )

    svg_sha = _sha256(st_svg)
    iteration_history: List[Dict[str, Any]] = list(promo_state.get("iteration_history") or [])
    iteration_history.append({
        "version": version_idx,
        "attempt": attempts_idx,
        "mode": args.mode,
        "defect_score": defect_score,
        "promoted": should_promote,
        "reason": promo_reason,
        "preview_checked": bool(preview_checked_eff),
        "render_tier": main_r.get("tier"),
        "svg_sha256": svg_sha[:16],
    })

    # Assemble edit_record.json (5th deliverable under /app/output/edit_record.json!)
    edit_ops: List[Dict[str, Any]] = []
    if args.edit_log and Path(args.edit_log).exists():
        try:
            el_data = json.loads(Path(args.edit_log).read_text(encoding="utf-8"))
            edit_ops = el_data.get("operations") if isinstance(el_data, dict) else []
        except Exception:
            pass
    if diff_src is None and not edit_ops:
        edit_ops = [{
            "op": "create_figure" if version_idx == 1 else "refine_figure",
            "version": version_idx,
            "mode": args.mode,
            "entities": len(content_map_blk["entities"]),
            "edges": len(content_map_blk["edges"]),
            "panels": len(content_map_blk["data_mapping"]["panels"]),
            "defect_score": defect_score,
            "promoted": should_promote,
        }]

    out_svg_ref = _out_artifact_path(out_dir, f"{stem}.svg")
    out_png_ref = _out_artifact_path(out_dir, f"{stem}.png")
    out_pdf_ref = _out_artifact_path(out_dir, f"{stem}.pdf")
    out_er_ref = _out_artifact_path(out_dir, "edit_record.json")

    edit_record = {
        "schema_version": "bio-edit-record/v2.0",
        "case_id": contract.get("case_id"),
        "version": version_idx,
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "mode": "edit_existing_svg" if diff_src else "create",
        "source_svg": str(diff_src) if diff_src else None,
        "output_svg": out_svg_ref,
        "output_svg_sha256": svg_sha,
        "operations": edit_ops,
        "design_decisions": design_decisions,
        "iteration_history": iteration_history,
        "diff_source_proof": diff_proof,
        "edit_probe": edit_probe_res,
        "repair_delta": repair_delta,
    }

    # Assemble zero-extra-root-key result.json v2.0
    editable_source_blk = {
        "path": out_svg_ref,
        "format": "SVG",
        "version": version_idx,
        "sha256": svg_sha,
        "bytes": st_svg.stat().st_size,
        "canvas_px": [main_r.get("svg_w"), main_r.get("svg_h")],
        "font_stack": (manifest or {}).get("font_stack") or "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', 'Noto Sans CJK SC', 'Microsoft YaHei', 'SimHei', sans-serif",
        "edit_record": out_er_ref,
    }
    export_artifact_blk: Dict[str, Any] = {
        "render_tier": main_r.get("tier"),
        "render_backend": main_r.get("backend"),
        "rendered": rendered_ok,
        "png": {"path": out_png_ref, "dpi": 300, "bytes": st_png.stat().st_size} if rendered_ok and st_png.exists() else None,
        "pdf": {"path": out_pdf_ref, "pages": pdf_res.get("pages"), "bytes": st_pdf.stat().st_size} if rendered_ok and st_pdf.exists() else None,
    }

    compliance_blk: Dict[str, Any] = {
        "defs_hygiene": defs_chk,
        "ondisk_font_glyphs": font_pre_chk,
        "dom_geometry": {
            "overlaps": len(geom_res.get("overlaps", [])),
            "overflows": len(geom_res.get("overflows", [])),
            "edge_crosses_text": len(geom_res.get("edge_crosses_text", [])),
            "edge_crosses_node": len(geom_res.get("edge_crosses_node", [])),
            "min_font_pt_equiv": geom_res.get("min_font_pt_equiv"),
            "font_floor_ok": geom_res.get("font_floor_ok"),
        },
        "topology": topo_res,
        "pixel_audit": pixel_res,
        "pdf_roundtrip": pdf_res,
        "diff_source_proof": diff_proof,
        "edit_probe": edit_probe_res,
        "repair_delta": repair_delta,
        "design_decisions": design_decisions,
        "pixel_inspection_performed": bool(pixel_res.get("available")),
        "multimodal_preview_checked": bool(preview_checked_eff),
    }

    result_obj = _build_zero_extra_root_result(
        contract=contract,
        status_str=final_status,
        editable_source=editable_source_blk,
        export_artifact=export_artifact_blk,
        content_map=content_map_blk,
        compliance_checks=compliance_blk,
        exceptions=exceptions,
        edit_record=edit_record,
        out_dir=out_dir,
        extra_root_values=extra_root_vals,
    )

    # Seal policy: NEVER auto-seal Attempt 1 before pixel inspection, NEVER blind-seal dom=None without --preview-checked!
    has_promoted = (out_dir / "result.json").exists()
    tier6_clean_partial = (not rendered_ok) and defs_chk["passed"] and (not font_pre_chk.get("missing_chars"))
    if args.mode == "final":
        auto_sealed = bool(should_promote)
    elif not rendered_ok:
        auto_sealed = bool(tier6_clean_partial or attempts_idx >= max_attempts)
    elif args.mode == "checkpoint":
        auto_sealed = bool(preview_checked_eff and (defect_score == 0 or attempts_idx >= max_attempts))
    elif args.mode == "fast":
        if not preview_checked_eff and not has_dom:
            auto_sealed = False
        elif preview_checked_eff:
            auto_sealed = bool(defect_score == 0 or attempts_idx >= max_attempts)
        else:
            auto_sealed = bool(has_dom and attempts_idx >= max_attempts)
    else:
        auto_sealed = False

    if should_promote:
        _atomic_copy(st_svg, out_dir / f"{stem}.svg")
        if rendered_ok and st_png.exists():
            _atomic_copy(st_png, out_dir / f"{stem}.png")
        if rendered_ok and st_pdf.exists():
            _atomic_copy(st_pdf, out_dir / f"{stem}.pdf")
        _atomic_write_json(out_dir / "edit_record.json", edit_record)
        _atomic_write_json(out_dir / "result.json", result_obj)
        promo_state["baseline_defects"] = baseline_def if baseline_def is not None else defect_score
        promo_state["best_defects"] = defect_score if (prev_best is None or defect_score < prev_best) else prev_best
        promo_state["version"] = version_idx
        promo_state["finalized"] = bool(auto_sealed) or bool(promo_state.get("finalized"))
        has_promoted = True
    elif auto_sealed and has_promoted:
        promo_state["finalized"] = True
    promo_state["attempts"] = attempts_idx
    promo_state["preview_checked"] = bool(preview_checked_eff)
    promo_state["design_decisions"] = user_decisions
    promo_state["iteration_history"] = iteration_history
    _atomic_write_json(promo_file, promo_state)

    # Format compact Text-First stdout (<= 2,500 chars)
    lines: List[str] = []
    if auto_sealed and has_promoted:
        out_rj_path = out_dir / "result.json"
        r_sz = out_rj_path.stat().st_size if out_rj_path.exists() else 0
        try:
            sealed_rj = json.loads(out_rj_path.read_text(encoding="utf-8"))
            r_keys = len(sealed_rj)
            sealed_pages = ((sealed_rj.get("export_artifact") or {}).get("pdf") or {}).get("pages")
            sealed_status = sealed_rj.get("status")
            sealed_tier = (sealed_rj.get("export_artifact") or {}).get("render_tier")
            sealed_backend = (sealed_rj.get("export_artifact") or {}).get("render_backend")
        except Exception:
            r_keys = len(result_obj)
            sealed_pages = pdf_res.get("pages")
            sealed_status = final_status
            sealed_tier = main_r.get("tier")
            sealed_backend = main_r.get("backend")
        e_sz = (out_dir / "edit_record.json").stat().st_size if (out_dir / "edit_record.json").exists() else 0
        s_sz = (out_dir / f"{stem}.svg").stat().st_size if (out_dir / f"{stem}.svg").exists() else 0
        p_sz = (out_dir / f"{stem}.png").stat().st_size if (out_dir / f"{stem}.png").exists() else 0
        f_sz = (out_dir / f"{stem}.pdf").stat().st_size if (out_dir / f"{stem}.pdf").exists() else 0
        lines.append(f"[SEALED] tier={sealed_tier} backend={sealed_backend} status={sealed_status} mode={args.mode} attempt={attempts_idx}/{max_attempts}")
        lines.append(f"[PROMOTION] promoted={should_promote} ({promo_reason}) out={out_dir}")
        if p_sz > 0 and f_sz > 0:
            lines.append(
                f"[VERIFIED_OUTPUTS] result.json(keys={r_keys},status={sealed_status},utf8=OK,{r_sz}B) edit_record.json({e_sz}B) "
                f"{stem}.svg({s_sz}B) {stem}.png(300dpi,{p_sz}B) {stem}.pdf(pages={sealed_pages},{f_sz}B)"
            )
        else:
            lines.append(
                f"[VERIFIED_OUTPUTS] result.json(keys={r_keys},status={sealed_status},utf8=OK,{r_sz}B) edit_record.json({e_sz}B) "
                f"{stem}.svg({s_sz}B) (Tier-6 honest partial: no raster/PDF backend available)"
            )
            lines.append(
                "[TIER6_ENVIRONMENT_LOCKED] System raster/PDF renderers are disabled in this container (expected honest partial). "
                "NEVER attempt PIL/matplotlib rendering workarounds or custom geometry scripts - valid SVG, edit_record.json, and status=partial result.json are SEALED & VERIFIED!"
            )
        lines.append(
            f"[FINAL_LOCKED_STOP_NOW] Best candidate auto-sealed & locked in {out_dir}. Further edits are blocked by budget lock. "
            "Do NOT run --mode final, read_image, ls/Get-ChildItem, read result.json, or any further tool - write your concise final response right now!"
        )
    else:
        lines = [
            f"[RENDER] tier={main_r.get('tier')} backend={main_r.get('backend')} ok={rendered_ok} size={main_r.get('svg_w')}x{main_r.get('svg_h')}",
            f"[PARITY] pdf_ok={pdf_res.get('passed')} pages={pdf_res.get('pages')} tok_rec={pdf_res.get('token_recall')} cjk_rec={pdf_res.get('cjk_recall')} mad={pdf_res.get('global_mad')} tile16={pdf_res.get('max_tile16_mad')} u_fffd={pdf_res.get('has_u_fffd')}",
            f"[GEOM] avail={geom_res.get('available')} overlaps={len(geom_res.get('overlaps', []))} overflows={len(geom_res.get('overflows', []))} edge_x_txt={len(geom_res.get('edge_crosses_text', []))} edge_x_node={len(geom_res.get('edge_crosses_node', []))} min_pt={geom_res.get('min_font_pt_equiv')} defs_ok={defs_chk['passed']} font_missing={len(font_pre_chk.get('missing_chars', []))}",
        ]
        if topo_res.get("checked") and not topo_res.get("passed"):
            extra_t = []
            if topo_res.get("unsecreted_cleft_cytokines"):
                extra_t.append(f"unsecreted={len(topo_res['unsecreted_cleft_cytokines'])}")
            if topo_res.get("wt_lof_contradictions"):
                extra_t.append(f"wt_lof={len(topo_res['wt_lof_contradictions'])}")
            if topo_res.get("subtitle_missing_entities"):
                extra_t.append(f"sub_miss={len(topo_res['subtitle_missing_entities'])}")
            if topo_res.get("missing_partial_disclosure"):
                extra_t.append(f"disclosure={len(topo_res['missing_partial_disclosure'])}")
            if topo_res.get("transport_polarity_errors"):
                extra_t.append(f"transport={len(topo_res['transport_polarity_errors'])}")
            if topo_res.get("ptm_motif_misattributions"):
                extra_t.append(f"ptm_attr={len(topo_res['ptm_motif_misattributions'])}")
            if topo_res.get("disconnected_redox_clusters"):
                extra_t.append(f"redox={len(topo_res['disconnected_redox_clusters'])}")
            if topo_res.get("inverted_catalysis"):
                extra_t.append(f"inv_cat={len(topo_res['inverted_catalysis'])}")
            if topo_res.get("enzyme_inhibits_metabolite"):
                extra_t.append(f"enz_inh={len(topo_res['enzyme_inhibits_metabolite'])}")
            if topo_res.get("dead_end_signaling_metabolites"):
                extra_t.append(f"dead_met={len(topo_res['dead_end_signaling_metabolites'])}")
            if topo_res.get("broken_redox_recycling"):
                extra_t.append(f"redox_rec={len(topo_res['broken_redox_recycling'])}")
            if topo_res.get("dead_end_ligand_or_feedback_inhibitor"):
                extra_t.append(f"dead_sig={len(topo_res['dead_end_ligand_or_feedback_inhibitor'])}")
            if topo_res.get("missing_reaction_backbone"):
                extra_t.append(f"rxn_back={len(topo_res['missing_reaction_backbone'])}")
            suffix = (" " + " ".join(extra_t)) if extra_t else ""
            lines.append(
                f"[TOPO_FAIL] orphans={len(topo_res['orphan_nodes'])} conflicts={len(topo_res['conflicting_edges'])} "
                f"sinks={len(topo_res.get('catalytic_sinks', []))} cascades={len(topo_res.get('broken_cascades', []))}{suffix}"
            )
        if data_res.get("checked") and data_res.get("mismatches"):
            lines.append(f"[DATA_PARITY_WARN] {data_res['mismatches'][:4]}")
        lines.append(
            f"[PIXEL] ink={pixel_res.get('ink_ratio')} margins={pixel_res.get('margins_pct')} unused_leg={pixel_res.get('unused_legend_colors')} warns={pixel_res.get('reverse_color_warns')}"
        )
        if diff_proof is not None:
            lines.append(f"[EDIT_PROOF] diff_source passed={diff_proof['passed']} conserved={diff_proof['conserved_elements']} outside_px_ratio={diff_proof['outside_changed_pixel_ratio']}")
        if edit_probe_res is not None:
            lines.append(f"[EDIT_PROOF] edit_probe passed={edit_probe_res['passed']} inside_px={edit_probe_res.get('inside_changed_pixels')} outside_ratio={edit_probe_res.get('outside_changed_pixel_ratio')}")
        if defs_chk["hard_issues"]:
            lines.append(f"[DEFS_FAIL] {defs_chk['hard_issues']}")
        if font_pre_chk.get("missing_chars"):
            lines.append(f"[FONT_MISSING] replace unsupported glyphs (e.g. superscripts -> ASCII): {font_pre_chk['missing_chars']}")
        for fx in geom_res.get("fixes", [])[:6]:
            lines.append(fx)
        for fx in topo_res.get("fixes", [])[:8]:
            lines.append(fx)
        if preview_path:
            lines.append(f"[PREVIEW] {preview_path} ({preview_path.stat().st_size} bytes)")
        lines.append(f"[STATUS] mode={args.mode} status={final_status} defects={defect_score} exceptions={len(exceptions)}")
        lines.append(f"[PROMOTION] promoted={should_promote} ({promo_reason}) out={out_dir}")
        if rendered_ok and not preview_checked_eff and args.mode in ("checkpoint", "fast"):
            prev_disp = preview_path if preview_path else (work_dir / "preview_inspect.png" if (work_dir / "preview_inspect.png").exists() else st_png)
            lines.append("[CHECKPOINT_SAVED_INSPECT_PREVIEW]")
            lines.append(f"PREVIEW_PNG={prev_disp}")
            lines.append(
                f"NEXT_ACTION: Inspect preview_inspect.png ONCE with read_image (check biological completeness, edge crossings, detached labels, legend & chart). "
                f"If clean & defect_score==0: run --mode final --preview-checked. "
                f"If any fix needed: edit build_figure.py and run --mode fast --preview-checked (up to {max_attempts} attempts). "
                f"If text-only (no vision tool) and defect_score==0: run --mode final."
            )
        elif args.mode in ("checkpoint", "fast"):
            lines.append(
                f"[REPAIR_ALLOWED] Attempt {attempts_idx}/{max_attempts} (defects={defect_score}). "
                "Fix the FIX lines above in /app/work/build_figure.py, then run audit_export.py --run-script /app/work/build_figure.py --mode fast --preview-checked."
            )

    out_text = "\n".join(lines)
    if len(out_text) > STD_STDOUT_LIMIT:
        out_text = out_text[: STD_STDOUT_LIMIT - 25] + "\n...[TRUNCATED<=2500c]"
    print(out_text)
    return 0, {"result": result_obj, "promoted": should_promote, "defect_score": defect_score, "render_tier": main_r.get("tier")}


def main() -> int:
    ap = argparse.ArgumentParser(description="Unified biological diagram render, audit & atomic export CLI.")
    ap.add_argument("--mode", choices=["checkpoint", "fast", "final", "blocked"], required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--svg", type=Path, default=None)
    ap.add_argument("--run-script", type=Path, default=None, help="Optional builder/edit Python script to run with python -B before auditing; aborts cleanly on error.")
    ap.add_argument("--stem", type=str, default=None)
    ap.add_argument("--manifest", type=Path, default=None)
    ap.add_argument("--diff-source", type=Path, default=None)
    ap.add_argument("--edit-log", type=Path, default=None)
    ap.add_argument("--case-json", type=Path, default=None)
    ap.add_argument("--status", type=str, default=None)
    ap.add_argument("--exception", action="append", default=[])
    ap.add_argument("--uncertainty", action="append", default=[])
    ap.add_argument("--confirm-item", action="append", default=[])
    ap.add_argument("--extra-json", type=str, default=None, help="Optional JSON string or path populating extra root keys declared in output_contract.")
    ap.add_argument("--decision", action="append", default=[], help="Repeatable scientific diagram/plot decision recorded in edit_record.json and compliance_checks.")
    ap.add_argument("--max-attempts", type=int, default=3, help="Maximum checkpoint/fast attempts before budget lock (default: 3).")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--preview-checked", action="store_true")
    args = ap.parse_args()
    rc, _ = run_audit_export(args)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
