#!/usr/bin/env python3
"""Multimodal input intake and contract discovery for bio-pathway figures."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import importlib
import io
import itertools
import json
import math
import os
import re
import shutil
import struct
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from os import path as os_path
from pathlib import Path

sys.dont_write_bytecode = True
for _st in (sys.stdout, sys.stderr):
  if hasattr(_st, "reconfigure"):
    _st.reconfigure(encoding="utf-8", errors="replace")

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
  sys.path.insert(0, _SCRIPT_DIR)

from _render_backends import Image as PILImage, _run, fitz, probe_backends
from _svg_edit import decode_drawio_models, decode_drawio_pages

SKILL_DIR = Path(_SCRIPT_DIR).parent
STDOUT_CAP = 3200
PAPER_INDEX_CAP = 7400
BUDGET_S = 28.0
PDF_BUDGET_S = 22.0
PDF_TABLE_BUDGET_S = 4.0
DEFAULT_MAX_PAGES = 12
CSV_READ_CAP = 20_000_000
XLSX_MAX_ROWS = 10_000
XLSX_FORMULA_ROWS = 500
XLSX_SCAN_CAP = 50_000
SMALL_TABLE_MAX_ROWS = 25
OOXML_MEDIA_MAX_FILES = 12
OOXML_MEDIA_MAX_BYTES = 4 * 1024 * 1024
OOXML_MEDIA_EXTS = frozenset({".png", ".jpg", ".jpeg"})
DRAW_SLOW_S = 0.8
DENSE_DRAW_COUNT = 99
STREAM_DENSE_BYTES = 12_000

SCAFFOLD_FILES = frozenset({"example-input.json", "output-contract.md"})
NA_SET = frozenset({"", "na", "n/a", "nan", "null", "none", "missing", "-", "#n/a", "nd", "n.d."})
DEFAULT_ROOT_KEYS = (
  "case_id", "status", "editable_source", "export_artifact",
  "content_map", "compliance_checks", "exceptions",
)
DEFAULT_STATUSES = ("complete", "partial", "blocked")
LATIN_FONTS = (
  "dejavusans", "liberationsans", "notosans", "arial", "helvetica",
  "freesans", "carlito", "calibri", "roboto", "ubuntu",
)
PREF_LATIN = ("dejavusans.ttf", "liberationsans-regular", "notosans-regular", "arial.ttf", "helvetica")
CJK_FONTS = (
  "notosanscjk", "notosanssc", "sourcehansans", "wqy", "droidsansfallback",
  "notoserifcjk", "uming", "ukai", "msyh", "simhei", "simsun", "pingfang",
)
_SS_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_SVG_URL_ATTRS = ("marker-end", "marker-start", "marker-mid", "filter", "fill", "stroke", "clip-path", "mask", "style")

def _opt(name):
  try:
    return importlib.import_module(name)
  except Exception:
    return None

openpyxl, yaml_mod, lxml_etree = _opt("openpyxl"), _opt("yaml"), _opt("lxml.etree")

# Regex grammar for captions, citations, subpanel ranges, PLOS labels, and negations.
_DASH = r"[\-\u2012\u2013\u2014\u2212]"
_PREF = r"(?:Extended\s+Data\s+|Supplementary\s+|Supp\.?\s+)?"
_FWORD = r"(?:Fig(?:ure)?\.?|Scheme|Model|Schematic)"
_LTR = r"[A-Za-z](?![A-Za-z0-9])"
_PSUB = rf"\(\s*{_LTR}(?:\s*(?:{_DASH}|,)\s*{_LTR})*\s*\)"
_ASUB = rf"{_LTR}(?:\s*{_DASH}\s*{_LTR}|(?:\s*,\s*{_LTR})+(?:,?\s+and\s+{_LTR})?)?"
_FNUM = rf"S?\d+(?:{_ASUB}|\s*{_PSUB})?"
_CSTOP = (
  r"we|they|it|which|that|where|showing|indicating|suggesting|"
  r"shows?|indicates?|demonstrates?|reveals?|as|but|however|there|this|these|those"
)
_CDELIM = rf"(?:\s*[.:：|\-\u2012\u2013\u2014\u2212]|,(?!\s+(?:{_CSTOP})\b)|\s+(?-i:[A-Z\u4e00-\u9fff])|$)"
_PLOSSUB = rf"(?:\.?\s*{_PSUB}|\.?\s+{_LTR}(?:\s*{_DASH}\s*{_LTR})*(?=\s*[.:：|\-\u2012\u2013\u2014\u2212,]|$))?"

FIG_RE = re.compile(
  rf"(?:\b{_PREF}{_FWORD}[\s_]*({_FNUM})|\b(S\d+)\s+Fig(?:ure)?\.?(?:\s*{_PSUB})?"
  rf"|\b(Graphical\s+Abstract)\b|(?:补充|附)?图\s*({_FNUM})|(图文摘要))",
  re.I,
)
CAP_RE = re.compile(
  rf"^\s*(?:{_PREF}{_FWORD}\s*{_FNUM}{_CDELIM}|S\d+\s+Fig(?:ure)?{_PLOSSUB}{_CDELIM}"
  rf"|Graphical\s+Abstract(?:\s*[.:：|\-\u2012\u2013\u2014\u2212]|\s+(?-i:[A-Z\u4e00-\u9fff])|$)"
  rf"|(?:补充|附)?图\s*{_FNUM}(?:\s*[.:：|\-\u2012\u2013\u2014\u2212,\s]|$)"
  rf"|图文摘要(?:\s*[.:：|\-\u2012\u2013\u2014\u2212\s]|$))",
  re.I,
)
TAB_RE = re.compile(
  rf"^\s*(?:{_PREF}Table\s*{_FNUM}{_CDELIM}|S\d+\s+Table{_PLOSSUB}{_CDELIM}"
  rf"|(?:补充|附)?表\s*{_FNUM}(?:\s*[.:：|\-\u2012\u2013\u2014\u2212,\s]|$))",
  re.I,
)
_BARE_CAP_RE = re.compile(
  rf"^(?:{_PREF}{_FWORD}\s*{_FNUM}|S\d+\s+Fig(?:ure)?\.?|Graphical\s+Abstract"
  rf"|(?:补充|附)?图\s*{_FNUM}|图文摘要)\s*[.:：|\-\u2012\u2013\u2014\u2212]?$",
  re.I,
)
VIS_RE = re.compile(
  r"\b(model|mechanism|pathway|schematic|signaling|working\s+model|"
  r"graphical\s+abstract|cascade|workflow|overview)\b|机制|通路|模式图|示意图",
  re.I,
)
REF_RE = re.compile(r"(?:^|\n)\s*(?:references|bibliography|acknowledg?ements?|参考文献)\b", re.I)
_LEGEND_RE = re.compile(
  r"(?:^|\n)\s*(?:figure\s+legends?|extended\s+data|supplementary\s+(?:figures?|information|tables?|materials?)"
  r"|appendix|methods|star\s+methods|图注|附图说明)\b",
  re.I,
)
_NEG_RE = re.compile(
  r"(?:\b(?:not|unlike|rather\s+than|instead\s+of|without|except(?:\s+for)?|"
  r"exclude|excluding|excluded|omit|omitting|ignore|ignoring|skip|skipping|avoid|avoiding|"
  r"contrast(?:ed|ing)?\s+with|(?:do\s+not|don't|never)\s+(?:use|draw|redraw|include|copy|recreate|match))\s+"
  r"(?:the\s+|e\.g\.?\s+)?|(?:而非|不是|不要|别画|勿画|排除|忽略|跳过|不同于|非)\s*)$",
  re.I,
)
_NEG_CHAIN_RE = re.compile(r"^\s*(?:,\s*(?:or|and|nor)|,|/|or|and|nor|或|和|及|、)\s*$", re.I)
_EV = r"\b(edit|revise|modify|update|patch)\s+(the\s+)?"
_ADJ = r"(?:existing|provided|source|original|attached)"
_EDIT_SVG_RE = re.compile(
  rf"{_EV}(?:{_ADJ}\s+(?:svg|vector|figure|diagram|pathway)|\.?svg\b)|source[- ]preserving\s+edit|修改现有|编辑现有|保留原图",
  re.I,
)
_EDIT_DIO_RE = re.compile(rf"{_EV}{_ADJ}?\s*(\.?drawio|mxfile|flowchart|diagram)\b|修改.*drawio|编辑.*drawio", re.I)
_PROSE_LEAD_RE = re.compile(
  r"^(?:see|from|use|using|plus|refer|optional|e\.g\.|i\.e\.|actual|omit|include|note|when|if|or|and)\b[\s:,]",
  re.I,
)
_GLOB_RE = re.compile(r"\[[^\]/\\]+\]|\{[^}/\\]+,[^}/\\]+\}")

_TESS_CACHE = None
_FONT_CACHE = None

def _ltag(tag):
  return tag.split("}", 1)[-1] if isinstance(tag, str) else str(tag)

def _ncell(val):
  return "" if val is None or (isinstance(val, float) and math.isnan(val)) else val

def _uniq(items):
  return list(dict.fromkeys(items))

def _jdump(obj):
  return json.dumps(obj, ensure_ascii=False, default=str)

def _wjson(path, obj):
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(_jdump(obj) + "\n", encoding="utf-8", newline="\n")

def _bad(rel, err, ftype=None):
  return {"file": rel, **({"type": ftype} if ftype else {}), "corrupt": True, "error": str(err)}

def _rt(path, cap=2_000_000):
  with Path(path).open("rb") as fh:
    raw = fh.read() if cap is None else fh.read(cap)
  for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
    try:
      return raw.decode(enc)
    except Exception:
      continue
  return raw.decode("utf-8", errors="replace")

def _flt(s):
  try:
    v = float(s.replace(",", "").rstrip("%"))
    return v if math.isfinite(v) else None
  except (ValueError, TypeError, AttributeError):
    return None

def _unique_out(base, name, src):
  base.mkdir(parents=True, exist_ok=True)
  cand, ab = base / name, os_path.abspath(src)
  try:
    if not cand.exists():
      return cand
    if cand.suffix == ".json" and json.loads(cand.read_text("utf-8", errors="replace")).get("source_path") == ab:
      return cand
  except Exception:
    pass
  return base / f"{cand.stem}_{hashlib.sha1(ab.encode('utf-8', 'replace')).hexdigest()[:8]}{cand.suffix}"

def _walk(root):
  if not root.exists():
    return []
  out, seen = [], {os_path.realpath(root)}
  for dp, ds, fs in os.walk(root, followlinks=True):
    ds[:] = [d for d in sorted(ds) if (rp := os_path.realpath(os_path.join(dp, d))) not in seen and not seen.add(rp)]
    out.extend(p for f in sorted(fs) if (p := Path(dp) / f).is_file())
  return sorted(out, key=str)

def _parse_yaml(text):
  if yaml_mod is not None:
    try:
      return yaml_mod.safe_load(text)
    except Exception:
      pass
  res, cur = {}, None
  for line in text.splitlines():
    s = line.split("#", 1)[0].strip()
    if not s:
      continue
    if s.startswith("- "):
      res.setdefault(cur or "_items", []).append(s[2:].strip(" \"'"))
    elif ":" in s:
      k, v = (x.strip(" \"'") for x in s.split(":", 1))
      cur, res[k] = (k, []) if not v else (None, v)
  return res

def _tess_lang():
  global _TESS_CACHE
  if _TESS_CACHE is None:
    tess = shutil.which("tesseract")
    if not tess:
      _TESS_CACHE = []
    else:
      rc, out, _ = _run([tess, "--list-langs"], 5)
      _TESS_CACHE = [l.strip() for l in out.splitlines() if l.strip() and not l.lower().startswith("list of")] if rc == 0 else ["eng"]
  if "chi_sim" in _TESS_CACHE:
    return "chi_sim+eng" if ("eng" in _TESS_CACHE or not _TESS_CACHE) else "chi_sim"
  return "eng"

def _ocr_image(img_path, timeout_s=7.0):
  tess = shutil.which("tesseract")
  if not tess or not img_path.is_file():
    return "", ""
  pref = _tess_lang()
  for lang in _uniq((pref, "eng")):
    rc, out, _ = _run([tess, str(img_path), "stdout", "-l", lang, "--psm", "6"], timeout_s)
    if rc == 0 and out.strip():
      return out.strip(), lang
  return "", pref

def _parse_contract(case_obj, workorder_obj):
  cs = case_obj if isinstance(case_obj, dict) else {}
  wo = workorder_obj if isinstance(workorder_obj, dict) else {}
  oc, keys, stats = cs.get("output_contract"), list(DEFAULT_ROOT_KEYS), list(DEFAULT_STATUSES)
  if isinstance(oc, list) and oc and all(isinstance(x, str) for x in oc):
    keys = [str(x) for x in oc]
  elif isinstance(oc, dict):
    props = oc.get("properties") if isinstance(oc.get("properties"), dict) else {}
    s_val = oc.get("status")
    p_stat = props.get("status") if isinstance(props.get("status"), dict) else {}
    keys = next(
      ([str(x) for x in oc[k]] for k in ("required_fields", "required_keys", "required", "fields", "root_keys", "keys")
             if isinstance(oc.get(k), list) and oc.get(k)),
      [str(x) for x in (props or (oc if "case_id" in oc or "status" in oc else keys))],
    )
    enum_v = next(
      ([str(x) for x in v] for v in (oc.get("allowed_statuses"), oc.get("status_enum"),
          oc.get("statuses"), p_stat.get("enum"), s_val) if isinstance(v, list) and v),
      None,
    )
    if enum_v:
      stats = enum_v
    elif isinstance(ss := s_val if isinstance(s_val, str) else p_stat.get("pattern"), str):
      hits = re.findall(r"\b(completed|complete|answered|partial_complete|partial|blocked|insufficient_evidence|input_error)\b", ss, re.I)
      if hits:
        u = _uniq(h.lower() for h in hits)
        parts = [p.strip(" \"'`").lower() for p in re.split(r"[|/,]", ss)]
        if "completed" in u and "complete" in u and "completed" in parts and "complete" not in parts:
          u.remove("complete")
        stats = u
  sk = "organizer_supplied_scope"
  return {
    "case_id": str(cs.get("case_id") or wo.get("case_id") or "UNKNOWN_CASE"),
    "allowed_root_keys": keys,
    "allowed_statuses": stats,
    sk: wo.get(sk) if cs.get(sk) is None else cs[sk],
  }

def _split_hdr(rows, row_indices=None):
  if not rows:
    return [], [], 0, []
  def non_empty(row):
    return [s for x in row if (s := str(x).strip())]

  def text_labels(vals):
    return [v.lower() for v in vals if len(v) < 65 and v.lower() not in NA_SET and _flt(v) is None]

  def is_group_hdr(upper, lower):
    return (
      2 <= len(upper) < len(lower)
      and len(lower) > len({v.lower() for v in lower})
      and all(len(x) < 49 and _flt(x) is None for x in upper)
    )

  max_cols = max((len(non_empty(r)) for r in rows[:5]), default=0)
  best_idx = 0
  for i in range(min(4, len(rows) - 1)):
    cur_vals, nxt_vals = non_empty(rows[i]), non_empty(rows[i + 1])
    has_gap = any(not str(rows[i][c]).strip() for c in range(min(len(rows[i]), len(rows[i + 1]) - 1)))
    merged = is_group_hdr(cur_vals, nxt_vals) and len(text_labels(nxt_vals)) > 1 and (len(cur_vals) < 0.5 * max_cols or has_gap)
    banner = len(cur_vals) < 2 and max_cols > 1
    sparse = len(cur_vals) < 0.5 * max_cols and any(
      len(set(text_labels(non_empty(r)))) >= len(set(text_labels(cur_vals))) + 2
      for r in rows[i + 1 : i + 4]
    )
    if merged or banner or sparse:
      best_idx = i + 1
    else:
      break
  hdr = [str(x).strip() for x in rows[best_idx]]
  pre = [
    cr[: max(j for j, x in enumerate(cr) if x) + 1]
    for r in rows[: min(best_idx, 3)]
    if any(cr := [str(x).strip() for x in r])
  ]
  if best_idx and is_group_hdr(non_empty(prev := [str(x).strip() for x in rows[best_idx - 1]]), non_empty(hdr)):
    cur_group, flat = "", []
    for i, sub in enumerate(hdr):
      if i < len(prev) and prev[i]:
        cur_group = prev[i]
      flat.append(f"{cur_group}:{sub}" if cur_group and sub and cur_group.lower() != sub.lower() else (cur_group or sub))
    hdr = flat
  return hdr, rows[best_idx + 1 :], (row_indices[best_idx] if row_indices else best_idx), pre

def _cap_sheet(kept, r_idx, extra):
  if not kept:
    return ([], [], 0, []), 0
  hdr, body, hi, pre = _split_hdr(kept, r_idx)
  ov = max(0, len(body) - XLSX_MAX_ROWS)
  return (hdr, body[:XLSX_MAX_ROWS], hi, pre), ov + extra

def _parse_xlsx_stdlib(path, trunc_out=None):
  out, uc, lim = {}, {}, XLSX_MAX_ROWS + 6
  rt, dt, sit, vt, ft, ist, tt = (_SS_NS + n for n in ("row", "dimension", "si", "v", "f", "is", "t"))
  with zipfile.ZipFile(path) as zf:
    zn = set(zf.namelist())
    shared = []
    if "xl/sharedStrings.xml" in zn:
      with zf.open("xl/sharedStrings.xml") as fh:
        for _, el in ET.iterparse(fh, events=("end",)):
          if el.tag == sit:
            shared.append("".join(t.text or "" for t in el.iter(tt)))
            el.clear()
    rels = "xl/_rels/workbook.xml.rels"
    rmap = {
      r.get("Id"): os_path.normpath("xl/" + (r.get("Target") or "").lstrip("/").removeprefix("xl/")).replace("\\", "/")
      for r in (ET.fromstring(zf.read(rels)) if rels in zn else ()) if r.get("Id")
    }
    sheets = [
      (s.get("name") or f"S{i + 1}", tgt)
      for i, s in enumerate(ET.fromstring(zf.read("xl/workbook.xml")).iter(_SS_NS + "sheet") if "xl/workbook.xml" in zn else ())
      if (tgt := rmap.get(next((v for k, v in s.attrib.items() if _ltag(k) == "id"), ""), "")) in zn
    ] or [(Path(n).stem, n) for n in sorted((n for n in zn if re.match(r"xl/worksheets/sheet\d+\.xml$", n)), key=lambda n: int(re.search(r"\d+", n).group(0)))]

    for sn, sp in sheets:
      kept, r_idx, mc, u_cnt, extra, dim_r, seen = [], [], -1, 0, 0, 0, 0
      with zf.open(sp) as fh:
        for _, el in ET.iterparse(fh, events=("end",)):
          if el.tag == dt:
            if dm := re.search(r":\$?[A-Z]+\$?(\d+)$", (el.get("ref") or "").upper()):
              dim_r = max(dim_r, int(dm.group(1)))
            continue
          if el.tag != rt:
            continue
          rnum = int(ra) if (ra := el.get("r") or "").isdigit() else seen + 1
          if len(kept) < lim:
            row, nxt = {}, 0
            for c in el:
              if cm := re.match(r"\$?([A-Z]+)", (c.get("r") or "").upper()):
                ci = sum((ord(ch) - 64) * 26 ** j for j, ch in enumerate(cm.group(1)[::-1])) - 1
              else:
                ci = nxt
              nxt = ci + 1
              ct, ve, ie = c.get("t"), c.find(vt), c.find(ist)
              v_s = (ve.text or "") if ve is not None else ""
              vs = v_s.strip()
              if seen < XLSX_FORMULA_ROWS and c.find(ft) is not None and not vs:
                u_cnt += 1
              val = (
                shared[int(vs)] if ct == "s" and vs.isdigit() and int(vs) < len(shared)
                else "".join(t.text or "" for t in ie.iter(tt)) if ct == "inlineStr" and ie is not None
                else ("TRUE" if vs == "1" else "FALSE") if ct == "b" and vs else v_s
              )
              if val != "":
                row[ci] = val
                mc = max(mc, ci)
            if any(str(v).strip() for v in row.values()):
              kept.append(row)
              r_idx.append(rnum - 1)
          elif any(((ve := c.find(vt)) is not None and (ve.text or "").strip())
                             or ((ie := c.find(ist)) is not None and any((t.text or "").strip() for t in ie.iter(tt))) for c in el):
            extra += 1
          seen += 1
          el.clear()
          if seen >= XLSX_SCAN_CAP:
            if dim_r > rnum:
              extra += dim_r - rnum
            break
      mat = [[r.get(i, "") for i in range(mc + 1)] for r in kept] if kept else []
      out[sn], tr = _cap_sheet(mat, r_idx, extra)
      if trunc_out is not None and tr > 0:
        trunc_out[sn] = tr
      if u_cnt:
        uc[sn] = u_cnt
  return out, uc

def _profile_table(hdr, rows):
  nc = max(len(hdr), max((len(r) for r in rows), default=0))
  cols = [hdr[i] if i < len(hdr) and str(hdr[i]).strip() else f"col_{i + 1}" for i in range(nc)]
  rg, tna = {}, 0
  for i, col in enumerate(cols):
    cs = [str(_ncell(r[i])).strip() if i < len(r) else "" for r in rows]
    na = sum(s.lower() in NA_SET for s in cs)
    tna += na
    if vs := [v for s in cs if s.lower() not in NA_SET and not s.endswith("%") and (v := _flt(s)) is not None]:
      rg[col] = {"min": round(min(vs), 4), "max": round(max(vs), 4), "n": len(vs), "na": na}
  return {"columns": cols, "row_count": len(rows), "numeric_ranges": rg, "total_na": tna}

def _parse_table(path, wd, rel, force_stdlib=False):
  ex, tdir, ab = path.suffix.lower(), wd / "intake/tables", os_path.abspath(path)
  if ex in (".csv", ".tsv"):
    try:
      fsize, raw = path.stat().st_size, _rt(path, CSV_READ_CAP)
      tb = max(0, fsize - CSV_READ_CAP)
      if tb and "\n" in raw:
        raw = raw.rsplit("\n", 1)[0]
      rows = [r for r in csv.reader(io.StringIO(raw, newline=""), delimiter="\t" if ex == ".tsv" else ",") if any(c.strip() for c in r)]
    except Exception as exc:
      return _bad(rel, exc)
    if not rows:
      return _bad(rel, "Empty")
    hdr, body, hi, pre = _split_hdr(rows)
    hdr = [str(c).strip() for c in hdr]
    op = _unique_out(tdir, f"{path.stem}.json", path)
    tm = {"truncated_bytes": tb, "warning": f"Truncated beyond 20MB cap ({tb}B omitted)."} if tb else {}
    hdr_meta = {"header_row_idx": hi, **({"pre_header_rows": pre} if pre else {})}
    _wjson(op, {"file": rel, "source_path": ab, "header_row_idx": hi, "pre_header_rows": pre, "headers": hdr, "rows": body, **tm})
    return {"file": rel, "corrupt": False, "backend": "stdlib_csv", "json_path": str(op), **_profile_table(hdr, body), **hdr_meta, **tm}

  extra_meta = {}
  if ex == ".xls":
    size = path.stat().st_size
    if size < 8:
      return _bad(rel, f"Empty or truncated .xls ({size}B)")
    with path.open("rb") as fh:
      hd = fh.read(16)
    if hd.startswith(b"PK\x03\x04"):
      extra_meta["warning"] = "Misnamed OOXML workbook with .xls extension; parsed as .xlsx."
    else:
      is_ole = hd.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
      msg = "Legacy binary .xls (OLE2) requires xlrd or conversion to .xlsx/.csv." if is_ole else "Unrecognized .xls format; convert to .xlsx/.csv."
      return {"file": rel, "corrupt": False, "backend": "legacy_xls_unsupported",
          "unsupported_format": True, "bytes": size, "sheets": {}, "json_path": None, "warning": msg}

  data, uc, trunc, be = {}, {}, {}, ""
  if openpyxl is not None and not force_stdlib:
    wb_v = wb_f = None
    try:
      wb_v = openpyxl.load_workbook(path, data_only=True, read_only=True)
      head_cache, lim = {}, XLSX_MAX_ROWS + 6
      for sn in wb_v.sheetnames:
        ws = wb_v[sn]
        ws_max = ws.max_row or 0
        hd_r, kept, r_idx, ex_n = [], [], [], 0
        for ri, rw in enumerate(ws.iter_rows(values_only=True)):
          if ri < XLSX_FORMULA_ROWS:
            hd_r.append(rw)
          if len(kept) < lim:
            cl = [_ncell(x) for x in rw]
            if any(str(x).strip() for x in cl):
              kept.append(cl)
              r_idx.append(ri)
          else:
            if any(str(_ncell(x)).strip() for x in rw):
              ex_n += 1
            if ri + 1 >= XLSX_SCAN_CAP:
              if ws_max > ri + 1:
                ex_n += ws_max - (ri + 1)
              break
        head_cache[sn] = hd_r
        data[sn], tr = _cap_sheet(kept, r_idx, ex_n)
        if tr > 0:
          trunc[sn] = tr
      be = "openpyxl"
      wb_f = openpyxl.load_workbook(path, data_only=False, read_only=True)
      for sn in wb_f.sheetnames:
        cr = head_cache.get(sn, ())
        u = sum(
          1 for ri, fr in enumerate(itertools.islice(wb_f[sn].iter_rows(values_only=True), XLSX_FORMULA_ROWS))
          for ci, v in enumerate(fr)
          if isinstance(v, str) and v.startswith("=") and (ri >= len(cr) or ci >= len(cr[ri]) or cr[ri][ci] is None)
        )
        if u:
          uc[sn] = u
    except Exception:
      if not be:
        data, uc, trunc = {}, {}, {}
    finally:
      for wb in (wb_v, wb_f):
        if wb is not None:
          try:
            wb.close()
          except Exception:
            pass
  if not be:
    try:
      data, uc = _parse_xlsx_stdlib(path, trunc_out=trunc)
      be = "stdlib_zip_xml"
    except Exception as exc:
      return _bad(rel, exc)

  if ex == ".xlsm":
    extra_meta.update(macros_ignored=True, warning="Macro-enabled .xlsm parsed read-only; VBA macros ignored.")
  if (u_tot := sum(uc.values())) > 2:
    extra_meta["uncached_formulas"] = u_tot
  if (t_tot := sum(trunc.values())) > 0:
    extra_meta["truncated_rows"] = t_tot

  op, sh_dump, sh_prof = _unique_out(tdir, f"{path.stem}.json", path), {}, {}
  for sn, (hdr, body, hi, pre) in data.items():
    st = trunc.get(sn, 0)
    tm = {"truncated_rows": st, "total_row_count": len(body) + st} if st else {}
    sh_dump[sn] = {"header_row_idx": hi, "pre_header_rows": pre, "headers": hdr, "rows": body, **tm}
    sh_prof[sn] = {
      **_profile_table(hdr, body), "header_row_idx": hi,
      **({"pre_header_rows": pre} if pre else {}),
      **({"uncached_formulas": uc[sn]} if uc.get(sn, 0) > 2 else {}), **tm,
    }
  _wjson(op, {"file": rel, "source_path": ab, "backend": be, **extra_meta, "sheets": sh_dump})
  return {"file": rel, "corrupt": False, "backend": be, "sheets": sh_prof, "json_path": str(op), **extra_meta}

def _extract_fig_hints(text):
  pages = _uniq(int(m.group(1)) for m in re.finditer(r"\b(?:page|p\.?|pg\.?)\s*(\d{1,3})\b", text, re.I) if 0 < int(m.group(1)) < 501)
  refs, neg_end = [], None
  for m in FIG_RE.finditer(text):
    is_neg = bool(_NEG_RE.search(text[max(0, m.start() - 56) : m.start()]))
    if not is_neg and neg_end is not None and m.start() - neg_end <= 16 and _NEG_CHAIN_RE.match(text[neg_end : m.start()]):
      is_neg = True
    if is_neg:
      neg_end = m.end()
      continue
    neg_end = None
    refs.append(" ".join(m.group(0).split()))
  return {"pages": pages, "fig_tokens": _uniq(r.lower().replace(".", "").strip() for r in _uniq(refs)[:20])}

def _match_fig(text, tokens, skip_negated=False):
  if not (tokens and text):
    return False
  def norm_text(s):
    return " ".join(re.sub(r"[._]+", " ", s.lower()).split())

  nt, fg, sx = norm_text(text), r"fig(?:ure)?", r"(?:supplementary|supp|extended data)"

  def has_hit(pattern):
    for match in re.finditer(pattern, nt):
      if skip_negated and _NEG_RE.search(nt[max(0, match.start() - 48) : match.start()]):
        continue
      return True
    return False

  for tok in tokens:
    tl = norm_text(str(tok))
    if not tl:
      continue
    if pm := re.match(rf"^s\s*0*(\d+)\s+{fg}\b", tl):
      d = pm.group(1)
      if has_hit(rf"\b(?:{sx}\s+{fg}\s*(?:s\s*)?|{fg}(?:\s+s\s*|s))0*{d}(?!\d)|\bs\s*0*{d}\s+{fg}\b"):
        return True
    elif sm := re.match(rf"^((?:{sx}\s+)?{fg}|scheme|model|schematic|(?:补充|附)?图)\s*(s?\d+)", tl):
      kind, num = sm.group(1), sm.group(2)
      d = re.sub(r"^s?0*(?=\d)", "", num)
      if kind.startswith(("supp", "ext")) or (kind[:3] == "fig" and num[0] == "s"):
        pat = rf"\b(?:{sx}\s+{fg}\s*(?:s\s*)?|{fg}(?:\s+s\s*|s))0*{d}(?!\d)|\bs\s*0*{d}\s+{fg}\b"
      elif kind[:3] == "fig":
        pat = rf"(?<!supplementary )(?<!supp )(?<!extended data )\b{fg}\s*0*{d}(?!\d)"
      elif kind.endswith("图"):
        pat = (
          rf"(?:(?:补充|附)图\s*(?:s\s*)?|图\s*s\s*)0*{d}(?!\d)"
          if (kind != "图" or num[0] == "s")
          else rf"(?<!补充)(?<!附)图\s*0*{d}(?!\d)"
        )
      else:
        pat = rf"\b{re.escape(kind)}\s*{'s' if num[0] == 's' else ''}0*{d}(?!\d)"
      if has_hit(pat):
        return True
    elif has_hit(rf"(?<![a-z0-9]){re.escape(tl)}(?!\d)" if tl[-1].isdigit() else re.escape(tl)):
      return True
  return False

def _caps(text, hint_tokens=None, regex=CAP_RE, max_lines=10, max_chars=720):
  lines, out, seen, i = text.splitlines(), [], set(), 0
  while i < len(lines):
    ln = lines[i].strip()
    if not regex.match(ln):
      i += 1
      continue
    buf, j = [ln], i + 1
    if j + 1 < len(lines) and not lines[j].strip() and len(ln) <= 32 and _BARE_CAP_RE.match(ln):
      nxt = lines[j + 1].strip()
      if nxt and not (CAP_RE.match(nxt) or TAB_RE.match(nxt) or REF_RE.match(nxt)):
        j += 1
    while j < len(lines) and len(buf) < max_lines:
      s = lines[j].strip()
      if not s or CAP_RE.match(s) or TAB_RE.match(s) or REF_RE.match(s):
        break
      buf.append(s)
      j += 1
    cap = " ".join(" ".join(buf).split())[:max_chars]
    key = cap[:64].lower()
    if (len(cap) > 11 or (len(cap) >= 2 and hint_tokens and _match_fig(cap, hint_tokens))) and key not in seen:
      seen.add(key)
      out.append(cap)
    i = j
  return out

def _build_paper_index(rel, fp, full_text, texts, chunks, ocr_map, page_caps, hint_tokens, hit_set):
  lim = PAPER_INDEX_CAP - 1
  hdr = f"# Paper Index: {rel} ({len(texts)}p, {full_text.count(chr(10)) + 1}L)\nfull_text: {fp}"
  rows, cur, in_ref = [], 1, False
  for i, txt in enumerate(texts):
    ck, ocr = chunks[i], ocr_map[i]
    a, b = cur, cur + ck.rstrip("\n").count("\n")
    cur += ck.count("\n") + 2
    src = txt + (f"\n{ocr}" if ocr else "")
    cs = _uniq([*page_caps[i], *(_caps(ocr, hint_tokens) if ocr else ()), *_caps(src, None, TAB_RE)])
    if cs or _LEGEND_RE.search(src):
      in_ref = is_ref = False
    elif REF_RE.search(src):
      in_ref = is_ref = True
    elif in_ref and (re.search(r"(?:^|\n)\s*(?:\[\d+\]|\d+\.\s+[A-Z])", src) or len(re.findall(r"\b(?:19|20)\d{2}\b", src)) >= 4):
      is_ref = True
    else:
      in_ref = is_ref = False
    ls = [s for l in src.splitlines() if len(s := " ".join(l.split())) > 3 and any(c.isalpha() for c in s)]
    nc = [s for s in ls if not (CAP_RE.match(s) or TAB_RE.match(s))]
    rows.append((i + 1, a, b, " — ".join((nc or ls)[:2])[:90] if ls else "(no text)", cs, is_ref, (i + 1) in hit_set))

  def fmt_row(row, snip_len, cap_len):
    if row[0] == "ref":
      span = f"p{row[1]}" if row[1] == row[2] else f"p{row[1]}-p{row[2]}"
      return f"- {span} (lines {row[3]}-{row[4]}): [References omitted]"
    tag = " [FIG-HIT]" if row[6] else ""
    bullets = "".join(f"\n  * {c if cap_len is None else c[:cap_len]}" for c in row[4])
    return f"- p{row[0]} (lines {row[1]}-{row[2]}){tag}: {row[3][:snip_len]}{bullets}"

  if len(t1 := "\n".join([hdr, *(fmt_row(r, 90, None) for r in rows)])) <= lim:
    return t1

  coll = []
  for r in rows:
    if r[5] and not r[4]:
      if coll and coll[-1][0] == "ref":
        coll[-1] = ("ref", coll[-1][1], r[0], coll[-1][3], r[2])
      else:
        coll.append(("ref", r[0], r[0], r[1], r[2]))
    else:
      coll.append(r)
  for sl in (84, 56, 34):
    if len(t2 := "\n".join([hdr, *(fmt_row(r, sl, None) for r in coll)])) <= lim:
      return t2

  # Captions-first mode: keep 100% full figure legends & table headers before page map.
  cap_rows = [r for r in rows if r[4]]

  def fmt_cap(row, cap_len=None):
    tag = " [FIG-HIT]" if row[6] else ""
    bullets = "".join(f"\n  * {c if cap_len is None else c[:cap_len]}" for c in row[4])
    return f"- p{row[0]} (lines {row[1]}-{row[2]}){tag}:{bullets}"

  cap_sec = "\n".join([hdr, *(("## Captions & Tables",) if cap_rows else ()), *(fmt_cap(r) for r in cap_rows)])
  if len(cap_sec) <= lim:
    rest = [r for r in coll if r[0] == "ref" or not r[4]]
    for sl in (64, 42, 24):
      suffix = "\n## Other Pages\n" + "\n".join(fmt_row(r, sl, None) for r in rest) if rest else ""
      if len(comb := cap_sec + suffix) <= lim:
        return comb
    out, used = [cap_sec, "## Other Pages (compact)"], len(cap_sec) + 26
    for r in (x for x in rest if x[0] != "ref"):
      ln = f"- p{r[0]} ({r[1]}-{r[2]}): {r[3][:32]}"
      if used + 1 + len(ln) > lim - 48:
        out.append("- ...[remaining body pages in full_text.txt]")
        break
      out.append(ln)
      used += 1 + len(ln)
    refs = [x for x in rest if x[0] == "ref"]
    if refs:
      ref_list = ", ".join(f"p{x[1]}" if x[1] == x[2] else f"p{x[1]}-p{x[2]}" for x in refs)
      note = f"- References omitted: {ref_list}"
      if len("\n".join(out)) + 1 + len(note) <= lim:
        out.append(note)
    return "\n".join(out)[:lim]

  ordered = sorted(cap_rows, key=lambda r: (not r[6], r[0]))
  for cl in (420, 280, 180, 110, 70, 44):
    cand = "\n".join([hdr, "## Captions & Tables (trimmed)", *(fmt_cap(r, None if r[6] else cl) for r in ordered)])
    if len(cand) <= lim:
      return cand
  mk = f"\n...[TRUNC<={PAPER_INDEX_CAP}]"
  return cand[: lim - len(mk)] + mk

def _extract_pdf_tables(fdoc, rel, texts, budget_s=PDF_TABLE_BUDGET_S):
  """Extract embedded PDF tables via PyMuPDF find_tables() within a strict time budget."""
  if fdoc is None or len(fdoc) == 0 or not hasattr(fdoc[0], "find_tables"):
    return []
  t_start = time.monotonic()
  tab_pages = [i for i, txt in enumerate(texts) if any(TAB_RE.match(ln.strip()) for ln in txt.splitlines())]
  other_pages = [i for i in range(len(texts)) if i not in set(tab_pages)]
  ordered_pages = tab_pages + other_pages
  extracted = []
  try:
    for idx in ordered_pages:
      if time.monotonic() - t_start >= budget_s:
        break
      try:
        finder = fdoc[idx].find_tables()
        tables = getattr(finder, "tables", None) or ()
      except Exception:
        continue
      for tidx, tbl in enumerate(tables):
        if time.monotonic() - t_start >= budget_s:
          break
        try:
          raw_rows = tbl.extract() or []
        except Exception:
          continue
        clean_rows = []
        for row in raw_rows[:506]:
          cleaned = [" ".join(str(cell or "").split()) for cell in (row or ())]
          if any(cleaned):
            clean_rows.append(cleaned)
        if len(clean_rows) < 2 or max((len([c for c in r if c]) for r in clean_rows), default=0) < 2:
          continue
        hdr, body, hi, pre = _split_hdr(clean_rows)
        body = body[:500]
        if not body:
          continue
        extracted.append({
          "file": rel,
          "page": idx + 1,
          "table_index": tidx + 1,
          "header_row_idx": hi,
          **({"pre_header_rows": pre} if pre else {}),
          "headers": hdr,
          "rows": body,
          **_profile_table(hdr, body),
        })
  except Exception:
    return extracted
  return extracted


def _write_small_tables_preview(tables, wd):
  """Write compact exact TSV previews for small tables/sheets (<= 25 rows)."""
  sections = []
  max_chars = 65_536
  used = 48

  def _fmt_tsv(hdr, rows, pre):
    lines = []
    for pre_row in pre or ():
      joined = " ".join(str(c).replace("\t", " ").replace("\r", " ").replace("\n", " ").strip() for c in pre_row if str(c).strip())
      if joined:
        lines.append(f"# pre-header: {joined}")
    if hdr:
      lines.append("\t".join(str(c).replace("\t", " ").replace("\r", " ").replace("\n", " ").strip() for c in hdr))
    for row in rows:
      lines.append("\t".join(str(_ncell(c)).replace("\t", " ").replace("\r", " ").replace("\n", " ").strip() for c in row))
    return "\n".join(lines)

  for tbl in tables:
    if tbl.get("corrupt") or tbl.get("unsupported_format") or not tbl.get("json_path"):
      continue
    jp = Path(tbl["json_path"])
    if not jp.is_file():
      continue
    try:
      data = json.loads(_rt(jp))
    except Exception:
      continue
    if "sheets" in data and isinstance(data["sheets"], dict):
      items = [
        (f"{tbl['file']} :: {sname}", sdata.get("headers") or [], sdata.get("rows") or [], sdata.get("pre_header_rows") or [])
        for sname, sdata in data["sheets"].items()
        if isinstance(sdata, dict)
      ]
    else:
      items = [(tbl["file"], data.get("headers") or [], data.get("rows") or [], data.get("pre_header_rows") or [])]
    for title, hdr, rows, pre in items:
      if not (1 <= len(rows) <= SMALL_TABLE_MAX_ROWS):
        continue
      block = f"## {title} ({len(rows)} rows)\n```tsv\n{_fmt_tsv(hdr, rows, pre)}\n```\n"
      if used + len(block) > max_chars:
        break
      sections.append(block)
      used += len(block)

  if not sections:
    return None
  out_md = wd / "intake/tables_preview.md"
  out_md.parent.mkdir(parents=True, exist_ok=True)
  out_md.write_text("# Small Tables Exact Preview (<= 25 rows)\n\n" + "\n".join(sections), encoding="utf-8", newline="\n")
  return out_md


def _parse_pdf(path, wd, rdir, hints, explicit_ocr, max_pages, t0, budget_s, rel, pdf_tables_out=None):
  with path.open("rb") as fh:
    head = fh.read(65_536)
  size = path.stat().st_size
  slug = f"{path.stem}_{hashlib.sha256(head).hexdigest()[:8]}"
  od = wd / "intake/pdf" / slug
  od.mkdir(parents=True, exist_ok=True)
  def el():
    return time.monotonic() - t0

  def perr(msg):
    return {**_bad(rel, msg), "is_scanned": False, "pages": 0}
  if size < 64 or b"%PDF-" not in head[:1024]:
    return perr(f"Invalid PDF ({size}B)")

  fdoc, be, ferr, texts, imgs, draws, slow = None, "", "", [], [], [], False
  if fitz is not None:
    try:
      fdoc, be = fitz.open(path), "pymupdf"
      for pg in fdoc:
        texts.append(pg.get_text("text") or "")
        ni = len(pg.get_images(full=True))
        imgs.append(ni)
        nd = 0
        if ni == 0:
          if not slow and el() < min(8.0, budget_s * 0.35):
            td = time.monotonic()
            try:
              nd = len(pg.get_drawings())
            except Exception:
              nd = 0
            if time.monotonic() - td > DRAW_SLOW_S:
              nd, slow = DENSE_DRAW_COUNT, True
          else:
            try:
              if len(pg.read_contents() or b"") > STREAM_DENSE_BYTES:
                nd = DENSE_DRAW_COUNT
            except Exception:
              pass
        draws.append(nd)
    except Exception as exc:
      if fdoc is not None:
        fdoc.close()
      fdoc, be, texts, imgs, draws, ferr = None, "", [], [], [], f"{exc}; "

  if not be:
    f2 = ""
    if pypdf := _opt("pypdf"):
      try:
        be, texts = "pypdf", [pg.extract_text() or "" for pg in pypdf.PdfReader(str(path)).pages]
      except Exception as exc:
        f2 = str(exc)
    if not be:
      pi, pt = shutil.which("pdfinfo"), shutil.which("pdftotext")
      ni = int(m.group(1)) if pi and (r := _run([pi, str(path)], 6))[0] == 0 and (m := re.search(r"^Pages:\s*(\d+)", r[1], re.M)) else 0
      if pt:
        r = _run([pt, str(path), "-"], 12)
        if r[0] == 0:
          ps = r[1].split("\f")
          ps = ps[:-1] if len(ps) > 1 and not ps[-1] else ps
          be, texts = "pdftotext", (ps + [""] * max(0, ni - len(ps))) or [""] * (ni or 1)
        else:
          f2 = r[2].strip()[:50] or "pdftotext"
      if not be and ni:
        be, texts = "pdfinfo_only", [""] * ni
    if not be:
      with path.open("rb") as fh:
        fh.seek(max(0, size - 2048))
        has_eof = b"%%EOF" in fh.read(2048)
      return {"file": rel, "corrupt": False, "backend": "unavailable", "is_scanned": False, "pages": 0, "total_chars": 0} if not (ferr or f2) and has_eof else perr(ferr + (f2 or "No PDF parser"))
    imgs = draws = [0] * len(texts)

  try:
    if not (np := len(texts)):
      return perr("0 pages")
    hp, ht = set(hints.get("pages") or ()), list(hints.get("fig_tokens") or ())
    pcaps, ocm, chunks, cands, scans, chits, acaps = [], [""] * np, [], [], [], [], []
    for i, txt in enumerate(texts):
      pn, ni, nd, sl = i + 1, imgs[i], draws[i], len(txt.strip())
      isc = sl < 160 or (sl < 360 and ni > 0)
      if isc:
        scans.append(pn)
      cp = _caps(txt, ht)
      pcaps.append(cp)
      if cp:
        acaps.append(pn)
      cap_hit = bool(cp and ht and _match_fig("\n".join(cp), ht))
      if cap_hit:
        chits.append(pn)
      in_txt = bool(not cap_hit and ht and (ni or nd > 24 or cp) and _match_fig(txt, ht, skip_negated=True))
      rk = (0 if pn in hp or cap_hit else 1 if in_txt else 2 if any(VIS_RE.search(c) for c in cp)
         else 3 if cp else 4 if isc else 5 if ni or nd > 24 else 6 if pn == 1 and np < 3 else 9)
      if rk < 9:
        cands.append((rk, pn))
      chunks.append(f"=== PAGE {pn} ===\n{txt}")

    is_scanned = sum(len(t.strip()) for t in texts) < max(80, np * 40) or len(scans) == np
    chosen = (_uniq([n for n in explicit_ocr if 0 < n <= np] + [p for _, p in sorted(cands)]) or [1])[:max_pages]
    if np < 3 and 1 not in chosen and max_pages:
      chosen = [*chosen, 1] if len(chosen) < max_pages else [*chosen[:-1], 1]

    rdir.mkdir(parents=True, exist_ok=True)
    on, ol, rp, rpn, ppm = 0, "", [], [], shutil.which("pdftoppm")
    scan_s, ocr_s, chit_s = set(scans), set(explicit_ocr), set(chits)
    for pn in chosen:
      if el() > budget_s:
        break
      dpi = 220 if pn in chit_s else (180 if pn in scan_s or pn in ocr_s else 150)
      pp, ok = rdir / f"{slug}_p{pn}.png", False
      if fdoc is not None:
        try:
          fdoc[pn - 1].get_pixmap(dpi=dpi, alpha=False).save(pp)
          ok = pp.is_file() and pp.stat().st_size > 64
        except Exception:
          pass
      if not ok and ppm:
        rc, _, _ = _run([ppm, "-png", "-r", str(dpi), "-f", str(pn), "-l", str(pn), "-singlefile", str(path), str(pp.with_suffix(""))], min(10.0, max(3.0, budget_s - el())))
        ok = rc == 0 and pp.is_file() and pp.stat().st_size > 64
      if not ok:
        continue
      rp.append(str(pp))
      rpn.append(f"p{pn}")
      if (pn in scan_s or pn in ocr_s or is_scanned) and on < min(8, max_pages) and budget_s - el() > 2.0:
        ot, lg = _ocr_image(pp, min(6.0, budget_s - el() - 0.5))
        ol = lg or ol
        if ot:
          on += 1
          ocm[pn - 1] = ot
          chunks.append(f"=== PAGE {pn} OCR ({lg}) ===\n{ot}")

    pdf_tables = []
    if fdoc is not None and el() < budget_s:
      tbl_budget = min(PDF_TABLE_BUDGET_S, max(0.5, budget_s - el()))
      pdf_tables = _extract_pdf_tables(fdoc, rel, texts, budget_s=tbl_budget)
    pdf_tables_path = None
    if pdf_tables:
      if pdf_tables_out is not None:
        pdf_tables_out.extend(pdf_tables)
        pdf_tables_path = str(wd / "intake/pdf_tables.json")
      else:
        pt_file = wd / "intake/pdf_tables.json"
        _wjson(pt_file, {"count": len(pdf_tables), "tables": pdf_tables})
        pdf_tables_path = str(pt_file)

    ft = "\n\n".join(chunks)
    fp = od / "full_text.txt"
    fp.write_text(ft + "\n", encoding="utf-8", newline="\n")
    ip_str = None
    if np >= 3:
      ip = od / "paper_index.md"
      ip.write_text(_build_paper_index(rel, fp, ft, texts, chunks, ocm, pcaps, ht, set(chits)) + "\n", encoding="utf-8", newline="\n")
      ip_str = str(ip)
    return {
      "file": rel, "corrupt": False, "backend": be, "pages": np, "total_chars": sum(map(len, texts)),
      "is_scanned": is_scanned, "scan_pages": scans, "caption_hit_pages": chits, "caption_pages": acaps,
      "rendered_pages": rpn, "rendered_png_paths": rp, "ocr_pages_done": on,
      "ocr_lang_used": ol or None, "full_text_path": str(fp), "paper_index": ip_str,
      "pdf_tables_count": len(pdf_tables),
      **({"pdf_tables_path": pdf_tables_path} if pdf_tables_path else {}),
    }
  finally:
    if fdoc is not None:
      fdoc.close()

def _ooxml_lines(root):
  out, seen = [], set()
  def tx(e):
    return " ".join("".join(
      c.text if _ltag(c.tag) == "t" and c.text and id(c) not in seen and not seen.add(id(c))
      else (" " if _ltag(c.tag) in ("p", "tab", "br", "cr") else "") for c in e.iter()
    ).split())
  for e in root.iter():
    t = _ltag(e.tag)
    if t in ("footnote", "endnote") and next((v for k, v in e.attrib.items() if _ltag(k) == "id"), "") in ("-1", "0"):
      seen.update(id(c) for c in e.iter() if _ltag(c.tag) == "t")
    elif t == "tbl":
      out.extend(" | ".join(cs) for tr in e if _ltag(tr.tag) == "tr" and any(cs := [tx(tc) for tc in tr if _ltag(tc.tag) == "tc"]))
    elif t == "p" and (s := tx(e)):
      out.append(s)
    elif t == "t" and id(e) not in seen and e.text and e.text.strip():
      seen.add(id(e))
      out.append(e.text.strip())
  return out

def _parse_ooxml(path, wd, rel, is_pptx=False):
  tp, n_slides = ("pptx" if is_pptx else "docx"), 0
  try:
    with zipfile.ZipFile(path) as zf:
      ns = sorted(zf.namelist())
      nset = set(ns)
      if is_pptx:
        se = sorted((int(m.group(1)), n) for n in ns if (m := re.match(r"ppt/slides/slide(\d+)\.xml$", n)))
        n_slides = len(se)
        secs = [
          f"=== Slide {k} ===\n" + ("\n".join(_ooxml_lines(ET.fromstring(zf.read(nm))) + (
            ["[Notes] " + " ".join(nl)] if (nn := f"ppt/notesSlides/notesSlide{k}.xml") in nset and (nl := _ooxml_lines(ET.fromstring(zf.read(nn)))) else []
          )) or "(no text)") for k, nm in se
        ]
      else:
        pts = ([(n, Path(n).name) for n in ns if re.match(r"word/header\d*\.xml$", n)]
                       + [(f"word/{p}.xml", p) for p in ("document", "footnotes", "endnotes") if f"word/{p}.xml" in nset]
                       + [(n, Path(n).name) for n in ns if re.match(r"word/footer\d*\.xml$", n)])
        secs = [f"=== {lbl} ===\n" + "\n".join(ls) for n, lbl in pts if (ls := _ooxml_lines(ET.fromstring(zf.read(n))))]
      media = [n for n in ns if n.startswith("ppt/media/" if is_pptx else "word/media/") and not n.endswith("/")]
      extracted_media = []
      media_dir = wd / "intake/media"
      safe_stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", path.stem).strip("_") or tp
      abs_src = os_path.abspath(path)
      for member in media:
        if len(extracted_media) >= OOXML_MEDIA_MAX_FILES:
          break
        m_ext = Path(member).suffix.lower()
        if m_ext not in OOXML_MEDIA_EXTS:
          continue
        try:
          info = zf.getinfo(member)
          if info.file_size <= 0 or info.file_size > OOXML_MEDIA_MAX_BYTES:
            continue
          raw_img = zf.read(member)
          if not raw_img or len(raw_img) > OOXML_MEDIA_MAX_BYTES:
            continue
          out_img = _unique_out(media_dir, f"{safe_stem}_{Path(member).name}", f"{abs_src}::{member}")
          out_img.write_bytes(raw_img)
          extracted_media.append(str(out_img))
        except Exception:
          continue
  except Exception as exc:
    return _bad(rel, exc, tp)
  txt = "\n\n".join(secs)
  op = _unique_out(wd / "intake/docs", f"{path.stem}.txt", path)
  op.write_text(txt + "\n", encoding="utf-8", newline="\n")
  return {
    "file": rel, "corrupt": False, "type": tp, "chars": len(txt),
    **({"slides_count": n_slides} if is_pptx else {}),
    "media": media, "extracted_media": extracted_media, "text_path": str(op),
  }

def _parse_docx(path, wd, rel):
  return _parse_ooxml(path, wd, rel, False)

def _parse_pptx(path, wd, rel):
  return _parse_ooxml(path, wd, rel, True)

def _parse_drawio(path, wd, rel):
  nodes, edges, pages = [], [], []
  try:
    raw = _rt(path)
    ms = decode_drawio_pages(raw.encode("utf-8"))
    if not ms and re.search(r"<diagram\b[^>]*>\s*\S", raw):
      raise ValueError("Corrupt diagram")
    for i, m in enumerate(ms):
      dn, mr = m if isinstance(m, tuple) else (f"Page-{i + 1}", m)
      gr = r if (r := mr.find("root")) is not None else mr
      pn = pe = 0
      for ch in gr:
        ct = _ltag(ch.tag) if isinstance(ch.tag, str) else ""
        c = ch.find("mxCell") if ct in ("object", "UserObject") else (ch if ct == "mxCell" else None)
        if c is None:
          continue
        cid = ch.get("id") or c.get("id") or ""
        rl = (c is not ch and ch.get("label") or "") or c.get("value") or ""
        src, tgt, ge = c.get("source") or "", c.get("target") or "", c.find("mxGeometry")
        gm = ({k: float(v) for k in ("x", "y", "width", "height") if (v := ge.get(k)) and re.match(r"^-?\d+(\.\d+)?$", v)} or None) if ge is not None else None
        cl = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", rl)).split())
        cell_style = c.get("style") or ""
        base = {
          "id": cid, "label": cl, "style": cell_style, "geometry": gm,
          **({"page": dn} if len(ms) > 1 else {}),
        }
        if c.get("edge") == "1" or src or tgt:
          edges.append({**base, "source": src, "target": tgt})
          pe += 1
        elif c.get("vertex") == "1" or (cid not in ("0", "1") and (cl or gm)):
          nodes.append({**base, "parent": c.get("parent") or ""})
          pn += 1
      pages.append({"name": dn, "nodes": pn, "edges": pe})
  except Exception as exc:
    return _bad(rel, exc, "drawio")
  op = _unique_out(wd / "intake", f"drawio_{path.stem}.json", path)
  _wjson(op, {"file": rel, "source_path": os_path.abspath(path), "pages": pages, "nodes": nodes, "edges": edges})
  prev = [f"{x['id']}->{x['label'][:28]}" for x in (*nodes, *edges) if x["label"]][:16]
  return {"file": rel, "corrupt": False, "type": "drawio", "pages": pages, "nodes_count": len(nodes), "edges_count": len(edges), "cells_preview": prev, "json_path": str(op)}

def _inspect_svg(path, rel):
  b = _rt(path).encode("utf-8")
  try:
    rt = lxml_etree.fromstring(b, lxml_etree.XMLParser(resolve_entities=False)) if lxml_etree else ET.fromstring(b)
  except Exception as exc:
    return _bad(rel, exc)
  ids, layers, refs, ec, tc, top = set(), [], [], 0, 0, set(rt)
  for e in rt.iter():
    if not isinstance(e.tag, str):
      continue
    ec += 1
    t, eid = _ltag(e.tag), e.get("id")
    tc += t == "text"
    if eid:
      ids.add(eid)
      if t == "g" and e in top:
        layers.append(eid)
    refs.extend((eid or t, m.group(1)) for m in re.finditer(r"url\(\s*#([^)\s\"']+)\s*\)", " ".join(e.get(a) or "" for a in _SVG_URL_ATTRS)))
  return {"file": rel, "corrupt": False, "viewBox": rt.get("viewBox"), "layers": layers,
      "element_count": ec, "text_count": tc, "broken_url_refs": [f"{k}->{v}" for k, v in refs if v not in ids][:30]}

def _probe_img(path, rel):
  w, h, fmt = None, None, path.suffix[1:].upper()
  if PILImage is not None:
    try:
      with PILImage.open(path) as im:
        w, h, fmt = im.width, im.height, str(im.format or fmt)
    except Exception:
      pass
  if w is None:
    with path.open("rb") as fh:
      hd = fh.read(24)
    if len(hd) == 24 and hd[:8] == b"\x89PNG\r\n\x1a\n":
      w, h, fmt = (*struct.unpack(">II", hd[16:]), "PNG")
  return {"file": rel, "format": fmt, "width": w, "height": h, "bytes": path.stat().st_size}

def _probe_fonts(need_cjk=True, refresh=False):
  global _FONT_CACHE
  if not refresh and _FONT_CACHE is not None and (_FONT_CACHE[2] or not need_cjk):
    return list(_FONT_CACHE[0]), list(_FONT_CACHE[1])
  lf, cf, tr = [], [], {45: "", 95: "", 32: ""}
  def add(p, zh=False):
    n = p.name.lower()
    if not n.endswith((".ttf", ".otf", ".ttc")):
      return
    s, k = str(p), n.translate(tr)
    if zh or any(x in k for x in CJK_FONTS):
      if s not in cf and len(cf) < 8:
        cf.append(s)
    elif "mono" not in n and s not in lf and any(x in k for x in LATIN_FONTS):
      lf.append(s)
  if os.name == "posix" and (fc := shutil.which("fc-list")):
    for pt, zh in (((":lang=zh", True), (":", False)) if need_cjk else ((":", False),)):
      rc, out, _ = _run([fc, pt, "file"], 5)
      if rc == 0:
        for ln in out.splitlines():
          if (rp := ln.rsplit(":", 1)[0].strip()) and os_path.isfile(rp):
            add(Path(rp), zh)
  if not lf or (need_cjk and not cf):
    for d in ("/usr/share/fonts", "/usr/local/share/fonts", "~/.local/share/fonts", "~/.fonts", r"C:\Windows\Fonts"):
      q = Path(os_path.expanduser(d))
      if q.is_dir():
        for f in ([Path(e.path) for e in os.scandir(q) if e.is_file()] if os.name == "nt" else _walk(q)):
          add(f)
  lf.sort(key=lambda x: (not any(t in Path(x).name.lower() for t in PREF_LATIN), x))
  _FONT_CACHE = (lf[:8], cf[:8], need_cjk)
  return list(_FONT_CACHE[0]), list(_FONT_CACHE[1])

def _probe_res(inp=None):
  ip = Path(inp) if inp else None
  bases = _uniq(([ip, ip.parent, ip.resolve().parent] if ip else []) + [Path("/app"), Path("/input")])
  cands = [b / "environment" / f"resources.{e}" for b in bases for e in ("yaml", "yml")]
  if ip is not None:
    cands.extend([ip / "resources.yaml", ip / "resources.yml", ip / "artifacts/resources.yaml", ip / "artifacts/resources.yml"])
  if not (p := next((c for c in cands if c.is_file()), None)):
    return None
  raw, y, it = _rt(p, 99_999), None, []
  y = _parse_yaml(raw)
  for k, v in (list(y.items())[:12] if isinstance(y, dict) else ()):
    if isinstance(v, list):
      s = ",".join(str(next((x[f] for f in ("name", "tool", "id", "package", "command", "path") if x.get(f)), next(iter(x.values()), "")) if isinstance(x, dict) else x).strip() for x in v[:10] if x not in (None, ""))
      if s:
        it.append(f"{k}=[{s}]")
    elif isinstance(v, dict):
      s = ",".join(f"{a}" if isinstance(b, (dict, list)) else f"{a}:{b}" for a, b in list(v.items())[:8] if b not in (None, "", [], {}))
      if s:
        it.append(f"{k}={{{s}}}")
    elif v not in (None, ""):
      it.append(f"{k}={v}")
  return {"path": str(p), "summary": "; ".join(it)[:260] or " ".join(raw.split())[:200]}

def _probe_env(inp=None, need_cjk=True):
  pb, ts = probe_backends(), shutil.which("tesseract")
  lf, cf = _probe_fonts(need_cjk=need_cjk)
  tools = {**{k: pb.get(k) or shutil.which(k) for k in ("pdftoppm", "pdffonts", "pdftotext", "pdfinfo")},
      "tesseract": ts, "tesseract_default_lang": _tess_lang() if ts else None}
  return {"renderers": pb, "tools": tools, "latin_font_files": lf, "cjk_font_files": cf, "resources_yaml": _probe_res(inp)}

def _fvals(x, inp=None):
  if isinstance(x, str):
    s = x.strip()
    if (not s or len(s) > 180 or "://" in s or s[-1] in "/\\" or re.search(r"[*?\r\n;]", s)
        or _GLOB_RE.search(s) or _PROSE_LEAD_RE.match(s)
        or not re.search(r"[^/\\\s]\.[A-Za-z][A-Za-z0-9]{1,5}$", s)):
      return []
    if not re.search(r"\s", s):
      return [s]
    try:
      return [s] if isinstance(inp, (str, os.PathLike)) and not Path(s).is_absolute() and (Path(inp) / s).is_file() else []
    except OSError:
      return []
  if isinstance(x, list):
    return [v for i in x for v in _fvals(i, inp)]
  if isinstance(x, dict):
    out = []
    for k, v in x.items():
      if isinstance(v, (str, list)):
        out.extend(_fvals(v, inp))
      elif isinstance(v, dict):
        out.extend([y for f in ("path", "file", "filename", "src") for y in _fvals(v.get(f), inp)] or _fvals(k, inp))
      elif isinstance(k, str) and v is not False:
        out.extend(_fvals(k, inp))
    return out
  return []

def _strip_excl(obj):
  if isinstance(obj, dict):
    return {k: _strip_excl(v) for k, v in obj.items() if not re.match(r"^(?:exclude|excluded|ignore|ignored|omit|skip)", str(k), re.I)}
  return [_strip_excl(v) for v in obj] if isinstance(obj, list) else obj

def run_intake(input_dir, out_path, render_pages_dir=None, max_pages=DEFAULT_MAX_PAGES,
    explicit_ocr=None, time_budget_s=BUDGET_S, force_stdlib_xlsx=False, pdf_budget_s=PDF_BUDGET_S):
  t0, inp, out_p = time.monotonic(), Path(input_dir), Path(out_path)
  work_dir = out_p.parent
  rdir = Path(render_pages_dir or work_dir / "pdf_pages")
  (work_dir / "intake").mkdir(parents=True, exist_ok=True)
  all_files, corrupt_files, case_json_p = _walk(inp), [], inp / "case.json"

  def read_json(path, rel_name):
    try:
      obj = json.loads(_rt(path))
      return obj if isinstance(obj, dict) else {}
    except Exception as exc:
      corrupt_files.append({"file": rel_name, "error": str(exc)})
      return {}

  case_obj = read_json(case_json_p, "case.json") if case_json_p.is_file() else {}
  task_text = _rt(inp / "task.md") if (inp / "task.md").is_file() else ""
  wo_path = next(
    (
      inp / f"{prefix}{name}"
      for name in ("figure-workorder.json", "workorder.json")
      for prefix in ("artifacts/", "")
      if (inp / f"{prefix}{name}").is_file()
    ),
    None,
  ) or min(
    (p for p in all_files if p.suffix.lower() == ".json" and "workorder" in p.name.lower()),
    key=lambda p: (len(p.parts), str(p)),
    default=None,
  )
  wo_rel = wo_path.relative_to(inp).as_posix() if wo_path else None
  workorder = read_json(wo_path, wo_rel) if (wo_path and wo_rel) else {}
  contract = _parse_contract(case_obj, workorder)
  hints = _extract_fig_hints(task_text + "\n" + _jdump(_strip_excl(workorder)))
  full_blob = task_text + "\n" + _jdump(workorder)

  key_prefixes = ("source", "input", "existing", "target", "base", "original")
  svg_keys = [f"{prefix}_svg" for prefix in key_prefixes]
  drawio_keys = [f"{prefix}_drawio" for prefix in key_prefixes]
  wo_items = [workorder] + [
    item
    for key in ("outputs", "figures")
    for item in (workorder.get(key) if isinstance(workorder.get(key), list) else ())
    if isinstance(item, dict)
  ]
  rel_set = {p.relative_to(inp).as_posix().lstrip("./") for p in all_files}
  name_set = {p.name for p in all_files}
  wo_declared = [
    val
    for item in wo_items
    for key in ("required_sources", "required_tables", *svg_keys, *drawio_keys)
    for val in _fvals(item.get(key), inp)
  ]
  missing_declared = [
    decl
    for decl in _uniq(_fvals(case_obj.get("runtime_files"), inp) + wo_declared)
    if decl.replace("\\", "/").lstrip("./") not in rel_set
    and Path(decl).name not in name_set
    and not (inp / decl).exists()
  ]
  wo_refs = {d.replace("\\", "/").lstrip("./").lower() for d in wo_declared}

  pdfs, tables, svgs, drawios, docs, json_files, images, other_files, skipped = (
    [], [], [], [], [], [], [], [], []
  )
  skip_rels = {"case.json", "task.md", wo_rel}

  def record(bucket, entry):
    bucket.append(entry)
    if entry["corrupt"]:
      corrupt_files.append({"file": entry["file"], "error": entry["error"]})

  pdf_queue, rest_queue = [], []
  for path in all_files:
    rel = path.relative_to(inp).as_posix()
    ext, name_low = path.suffix.lower()[1:], path.name.lower()
    if rel in skip_rels or name_low in ("resources.yaml", "resources.yml") or name_low.startswith("scientific-tools-provenance"):
      continue
    if name_low in SCAFFOLD_FILES and ("/" not in rel or rel.lower() not in wo_refs):
      skipped.append(rel)
      continue
    if ext == "pdf":
      pdf_queue.append((path, rel))
    else:
      rest_queue.append((path, rel, ext))

  # Process PDFs first with their own independent 22s render budget.
  pdf_t0 = time.monotonic()
  eff_pdf_bud = max(5.0, min(pdf_budget_s, time_budget_s) if time_budget_s < pdf_budget_s else pdf_budget_s)
  all_pdf_tables = []
  for path, rel in pdf_queue:
    record(
      pdfs,
      _parse_pdf(
        path, work_dir, rdir, hints, list(explicit_ocr or ()), max_pages,
        pdf_t0, eff_pdf_bud, rel, pdf_tables_out=all_pdf_tables,
      ),
    )
  pdf_tables_path = None
  if all_pdf_tables:
    pt_file = work_dir / "intake/pdf_tables.json"
    _wjson(pt_file, {"count": len(all_pdf_tables), "tables": all_pdf_tables})
    pdf_tables_path = str(pt_file)

  for path, rel, ext in rest_queue:
    if ext in ("csv", "tsv", "xlsx", "xlsm", "xls"):
      record(tables, _parse_table(path, work_dir, rel, force_stdlib=force_stdlib_xlsx))
    elif ext in ("docx", "pptx"):
      record(docs, _parse_ooxml(path, work_dir, rel, ext == "pptx"))
    elif ext == "drawio":
      record(drawios, _parse_drawio(path, work_dir, rel))
    elif ext == "svg":
      record(svgs, _inspect_svg(path, rel))
    elif ext in ("png", "jpg", "jpeg", "tif", "tiff", "webp"):
      images.append(_probe_img(path, rel))
    elif ext == "xml":
      try:
        is_drawio = _ltag(ET.fromstring(_rt(path).encode("utf-8")).tag) in ("mxfile", "mxGraphModel")
        if is_drawio:
          record(drawios, _parse_drawio(path, work_dir, rel))
        else:
          record(docs, {"file": rel, "corrupt": False, "type": "xml", "bytes": path.stat().st_size})
      except Exception as exc:
        record(docs, _bad(rel, exc, "xml"))
    elif ext == "json":
      raw_s = _rt(path)
      try:
        json.loads(raw_s)
        json_files.append({"file": rel, "corrupt": False, "chars": len(raw_s)})
      except Exception as exc:
        record(json_files, _bad(rel, exc))
    elif ext in ("yaml", "yml", "txt", "md", "tex", "rst"):
      docs.append({"file": rel, "corrupt": False, "type": ext, "chars": len(_rt(path, 500_000))})
    else:
      other_files.append({"file": rel, "bytes": path.stat().st_size})

  usable_total = (
    sum(
      not x["corrupt"] and not x.get("unsupported_format")
      for group in (pdfs, tables, svgs, drawios, docs, json_files)
      for x in group
    )
    + len(images)
  )
  wo_modes = " ".join(str(i.get("mode") or "").lower() for i in wo_items)
  wo_actions = {str(i.get("action") or "").strip().lower() for i in wo_items}
  edit_words = ("edit", "revise", "modify", "update", "patch")
  wo_edit = any(t in wo_modes for t in (*edit_words, "fix")) or bool(wo_actions & set(edit_words))
  wo_create = not wo_edit and (
    any(t in wo_modes for t in ("create", "new", "generate", "scratch"))
    or bool(wo_actions & {"create", "new", "generate"})
  )
  has_svg_key = any(i.get(k) for i in wo_items for k in svg_keys)
  has_dio_key = any(i.get(k) for i in wo_items for k in drawio_keys)
  from_scratch = any(
    not re.search(r"\b(?:do\s+not|don't|never|not|avoid)\s*$", task_text[max(0, m.start() - 20) : m.start()].lower())
    for m in re.finditer(r"\b(?:create|build|draw|redraw|generate)\b[^.\n]{0,40}\bfrom\s+scratch\b", task_text, re.I)
  ) or bool(re.search(r"(?<!不)(?<!勿)(?:从头绘制|从零绘制|重新绘制)", task_text))

  usable_svgs = [x for x in svgs if not x["corrupt"]]
  usable_dios = [x for x in drawios if not x["corrupt"]]
  usable_pdfs = [x for x in pdfs if not x["corrupt"]]
  blob_low = full_blob.lower()

  def is_referenced(items):
    return any(Path(x["file"]).name.lower() in blob_low or x["file"].lower() in blob_low for x in items)

  svg_ref, dio_ref = is_referenced(usable_svgs), is_referenced(usable_dios)
  edit_svg_intent = bool(_EDIT_SVG_RE.search(task_text))
  edit_dio_intent = bool(_EDIT_DIO_RE.search(task_text))

  if not usable_total and (
    has_svg_key or has_dio_key or corrupt_files or missing_declared or not (task_text.strip() or workorder)
  ):
    mode = "BLOCKED_MISSING_INPUT"
  elif (
    usable_dios
    and not (from_scratch or wo_create)
    and (
      has_dio_key
      or dio_ref
      or "drawio" in wo_modes
      or ((not usable_pdfs or wo_edit or edit_dio_intent or edit_svg_intent) and not usable_svgs)
      or (edit_dio_intent and not (usable_svgs and (has_svg_key or svg_ref)))
    )
  ):
    mode = "EDIT_EXISTING_DRAWIO"
  elif (
    usable_svgs
    and not (from_scratch or wo_create)
    and (not usable_pdfs or svg_ref or has_svg_key or wo_edit or edit_svg_intent)
  ):
    mode = "EDIT_EXISTING_SVG"
  else:
    mode = "CREATE_FROM_SOURCE"

  tables_preview_p = _write_small_tables_preview(tables, work_dir)
  env = _probe_env(inp, bool(pdfs or re.search(r"[\u4e00-\u9fff]", full_blob)))
  summary = {
    "input_dir": str(inp),
    "case_json_path": str(case_json_p) if case_json_p.is_file() else None,
    "summary_path": str(out_p),
    "elapsed_s": round(time.monotonic() - t0, 2),
    "recommended_mode": mode,
    "contract": contract,
    "workorder": workorder,
    "missing_declared_files": missing_declared,
    "corrupt_files": corrupt_files,
    "material_counts": {
      "pdfs": len(pdfs), "tables": len(tables), "svgs": len(svgs), "drawios": len(drawios),
      "docs": len(docs), "json": len(json_files), "images": len(images),
      "other": len(other_files), "usable_total": usable_total,
    },
    "pdfs": pdfs, "tables": tables, "svgs": svgs, "drawios": drawios,
    "docs": docs, "json_files": json_files, "images": images,
    "other_files": other_files, "skipped_scaffold_files": skipped,
    "tables_preview_path": str(tables_preview_p) if tables_preview_p else None,
    "pdf_tables_path": pdf_tables_path,
    "fonts": {"latin": env["latin_font_files"], "cjk": env["cjk_font_files"]},
    "render_backends": env["renderers"],
    "environment": env,
  }
  _wjson(out_p, summary)
  return summary

def format_stdout(s):
  c, wo = s["contract"], s.get("workorder") or {}
  ls = [
    f"CASE_ID={c['case_id']} | MODE={s['recommended_mode']} | ELAPSED={s['elapsed_s']}s",
    f"CONTRACT_KEYS={','.join(c['allowed_root_keys'])} | STATUS_ENUM={','.join(c['allowed_statuses'])}",
  ]
  if (sc := c.get("organizer_supplied_scope")) is not None:
    ls.append("SCOPE=" + (_jdump(sc) if isinstance(sc, (dict, list)) else str(sc))[:220])
  if wo:
    wk = ("title", "mode", "action", "figure_type", "language", "source_svg", "source_drawio", "outputs", "figures", "panels")
    ls.append("WORKORDER: " + _jdump({k: wo[k] for k in wk if wo.get(k) not in (None, "", [])} or {k: wo[k] for k in list(wo)[:5]})[:340])
  if s.get("missing_declared_files"):
    ls.append(f"MISSING={s['missing_declared_files']}")
  if s.get("corrupt_files"):
    ls.append(f"CORRUPT={s['corrupt_files'][:4]}")
  def quote_arg(val):
    text = str(val)
    return f'"{text}"' if " " in text else text

  def fmt_cols(cols):
    return "|".join(str(x)[:16] for x in (cols or ())[:5])

  if s["recommended_mode"] == "BLOCKED_MISSING_INPUT":
    sd = str(s.get("skill_dir") or SKILL_DIR).rstrip("/\\")
    od = (
      "/app/output"
      if str(s["input_dir"]).replace("\\", "/").startswith("/input")
      or (os.name != "nt" and Path("/app").is_dir())
      else "output"
    )
    ls.append(
      f"BLOCKED_CMD: python -B {quote_arg(sd + '/scripts/audit_export.py')} "
      f"--mode blocked --out-dir {od} --intake {quote_arg(s['summary_path'])}"
    )

  for p in s["pdfs"]:
    if p["corrupt"]:
      ls.append(f"PDF {p['file']}: CORRUPT")
      continue
    ch, ac = p.get("caption_hit_pages") or [], p.get("caption_pages") or []
    ht = (" cap_hits=" + ",".join(f"p{n}" for n in ch)) if ch else ""
    ct = (" caps=" + ",".join(f"p{n}" for n in ac)) if ac and ac != ch else ""
    scan_tag = " SCANNED" if p["is_scanned"] else ""
    ls.append(
      f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c{scan_tag} "
      f"ren={len(p.get('rendered_pages', ()))} "
      f"ocr={p.get('ocr_pages_done', 0)}({p.get('ocr_lang_used') or '-'}){ht}{ct}"
    )
    for k, tag in (("full_text_path", "FULL_TEXT"), ("paper_index", "PAPER_INDEX")):
      if p.get(k):
        ls.append(f"{tag}={p[k]}")
    if p.get("rendered_png_paths"):
      ls.append("PDF_PAGES=" + ",".join(p["rendered_png_paths"][:DEFAULT_MAX_PAGES]))
  if s.get("pdf_tables_path"):
    ls.append(f"PDF_TABLES={s['pdf_tables_path']}")

  def fmt_table(t):
    if t.get("corrupt"):
      return f"{t['file']}:CORRUPT"
    if t.get("unsupported_format"):
      return f"{t['file']}[{t.get('backend', 'unsupported')}:{t.get('bytes', 0)}B;!convert_to_xlsx]"
    if "sheets" in t:
      parts = []
      for name, prof in list(t["sheets"].items())[:12]:
        tr = f"+{prof['truncated_rows']}t" if prof.get("truncated_rows") else ""
        parts.append(f"{name}({prof['row_count']}r{tr}:[{fmt_cols(prof['columns'])}])")
      flags = (
        (f"!uncached={t['uncached_formulas']}" if t.get("uncached_formulas") else "")
        + ("!macros_ignored" if t.get("macros_ignored") else "")
      )
      return f"{t['file']}[{t['backend']}]:{','.join(parts)}{flags}->{t['json_path']}"
    tb_tag = f"+{t['truncated_bytes']}B_trunc" if t.get("truncated_bytes") else ""
    return f"{t['file']}({t['row_count']}r,NA={t['total_na']}{tb_tag}:[{fmt_cols(t['columns'])}])-> {t['json_path']}"

  if s["tables"]:
    ls.append("TABLES=" + " ; ".join(map(fmt_table, s["tables"])))
  if s.get("tables_preview_path"):
    ls.append(f"TABLES_PREVIEW={s['tables_preview_path']}")
  for x in s["svgs"]:
    ls.append(f"SVG {x['file']}: CORRUPT" if x["corrupt"] else f"SVG {x['file']}: vb={x['viewBox']} el={x['element_count']} broken={len(x['broken_url_refs'])}")
  for d in s["drawios"]:
    ls.append(f"DRAWIO {d['file']}: CORRUPT" if d["corrupt"] else f"DRAWIO {d['file']}: n={d['nodes_count']} e={d['edges_count']} -> {d['json_path']}")
    if not d["corrupt"] and d.get("cells_preview"):
      ls.append("DRAWIO_CELLS=" + ", ".join(d["cells_preview"][:14]))
  if s["docs"]:
    ls.append("DOCS=" + ",".join(f"{d['file']}({d.get('chars', d.get('bytes', 0))})" + (f"->{d['text_path']}" if d.get("text_path") else "") for d in s["docs"][:6]))
    doc_media = [m for d in s["docs"] for m in (d.get("extracted_media") or ())]
    if doc_media:
      ls.append("DOC_MEDIA=" + ",".join(doc_media[:OOXML_MEDIA_MAX_FILES]))
  if s["images"]:
    ls.append("IMAGES=" + ",".join(f"{i['file']}({i['width']}x{i['height']})" for i in s["images"][:8]))

  e = s["environment"]
  ti, rn = e["tools"], e["renderers"]
  rk = [k for k in ("playwright_pkg", "playwright_browser", "browser_cli", "inkscape", "rsvg_convert", "cairosvg") if rn.get(k)]
  tl = [f"ENV: rend={rk} lat={len(e['latin_font_files'])} cjk={len(e['cjk_font_files'])} ppm={bool(ti['pdftoppm'])} pf={bool(ti['pdffonts'])} tess={ti['tesseract_default_lang'] or 0}"]
  if e.get("resources_yaml"):
    tl.append(f"ENV_RESOURCES={e['resources_yaml']['summary'][:220]}")
  tl.append(f"SUMMARY_JSON={s['summary_path']}")
  bd, ta, mk = "\n".join(ls), "\n".join(tl), f"\n...[TRUNC<={STDOUT_CAP}]\n"
  if len(bd) + len(ta) + 1 <= STDOUT_CAP:
    return f"{bd}\n{ta}"
  av = STDOUT_CAP - len(ta) - len(mk)
  return bd[:av] + mk + ta if av >= 200 else bd[: max(0, STDOUT_CAP - len(tl[-1]) - len(mk))] + mk + tl[-1]

def main(argv=None):
  ap = argparse.ArgumentParser(description="Multimodal input intake for bio-pathway figures.")
  ap.add_argument("--input-dir", type=Path, required=True)
  ap.add_argument("--out", type=Path, required=True)
  ap.add_argument("--render-pages-dir", type=Path, default=None)
  ap.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
  ap.add_argument("--ocr", type=str, default="")
  ap.add_argument("--time-budget", "--budget-s", dest="time_budget", type=float, default=BUDGET_S)
  ap.add_argument("--pdf-budget-s", type=float, default=PDF_BUDGET_S)
  ap.add_argument("--force-stdlib-xlsx", action="store_true", default=False)
  a = ap.parse_args(argv)
  sm = run_intake(
    a.input_dir, a.out, a.render_pages_dir, max(1, a.max_pages),
    [int(x) for x in a.ocr.split(",") if x.strip().isdigit()],
    max(5.0, a.time_budget), a.force_stdlib_xlsx, max(5.0, a.pdf_budget_s),
  )
  print(format_stdout(sm))
  return 0

if __name__ == "__main__":
  raise SystemExit(main())
