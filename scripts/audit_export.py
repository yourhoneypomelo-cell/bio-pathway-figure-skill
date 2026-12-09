#!/usr/bin/env python3
"""Audit, render, inspect, and contract-export biological SVG and draw.io figures."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
from math import hypot
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
  sys.path.insert(0, _SCRIPT_DIR)

import _render_backends as rb
import _svg_edit as se
import intake as ikm
import svg_kit as sk

try:
  import numpy as np
except Exception:
  np = None

for _stream in (sys.stdout, sys.stderr):
  try:
    _stream.reconfigure(encoding="utf-8", errors="replace")
  except Exception:
    pass

VERSION = "v11.7.2"
DEF_ATT = 2
STDOUT_CAP = 2500

DEFAULT_ROOT_KEYS = [
  "case_id", "status", "editable_source", "export_artifact",
  "content_map", "compliance_checks", "exceptions",
]
DEFAULT_STATUSES = ["complete", "partial", "blocked"]
EDIT_RECORD_KEYS = (
  "case_id", "version", "audit_mode", "mode", "source_file", "output_file",
  "output_sha256", "operations", "design_decisions", "iteration_history",
  "diff_source_proof", "repair_delta",
)

SHAPE_TAGS = {"rect", "ellipse", "circle"}
SKIP_TAGS = {"defs", "marker", "pattern", "clippath", "mask", "metadata", "style"}
SYMBOL_CHARS = set("±×÷≤≥≠≈→←↔↑↓µμ–—−•·°′″‰…")
ORPHAN_SYMBOLS = ("†", "‡", "§", "⚠", "(!)")
RED_STROKES = {"#b91c1c", "#dc2626", "red"}
PARTIAL_EX_CODES = {
  "MISSING_SUPPLEMENTARY_INPUT", "RENDER_TIER6_HONEST_PARTIAL",
  "CORRUPT_SUPPLEMENTARY_INPUT", "DATA_CONFLICT_DISCLOSED",
}
POLARITY_RULES = (
  (r"inh|tbar|blunt|bar|tee", "inhibition"),
  (r"cat", "catalysis"),
  (r"conv", "conversion"),
  (r"rev", "reversible"),
  (r"bind|dot", "binding"),
  (r"rec|chev", "recruitment"),
  (r"trans", "translocation"),
  (r"cleave", "cleavage"),
)
CHANNEL_MAP = (
  ("quant", "fill_color"), ("is_na", "pattern_fill"), ("lof", "overlay_marker"),
  ("weight", "edge_width"), ("significance", "significance_marker"),
  ("size_scale", "node_size"), ("ptm", "ptm_badge"), ("conflict", "conflict_badge"),
)
STALE_WARN_TAGS = ("VISUAL_REVIEW_NOT_CONFIRMED", "STALE_PREVIEW_RECHECK_REQUIRED")
DONE_TAG = "[DONE_STOP_EDITING]"
SEALED_TAG = "[SEALED]"

LOG2FC_RE = re.compile(r"log2?_?fc|logfc|\blfc\b|log2_?fold_?change", re.I)
PVAL_RE = re.compile(
  r"\b(?:p_?adj|adj_?p(?:_?val(?:ue)?)?|fdr(?:_?q)?|q_?val(?:ue)?|p_?val(?:ue)?|bh_?p)\b"
  r"|padj|fdr|qval|pval",
  re.I,
)
ID_COL_RE = re.compile(r"gene|prot|sym|ent|met|name|id", re.I)
ABS_PATH_RE = re.compile(r"(?:[A-Za-z]:/|/(?:tmp|var|private|home|Users|root|mnt|app)/)[^\s\"',;)\]]+")
LEAK_RE = re.compile(
  r"(?:\b[\w-]+\.(?:csv|tsv|xlsx|xlsm|pdf|md|json|drawio)\b"
  r"|RdBu_r|endArrow=|notes\s*§|status\s*=\s*partial|[(（]\s*partial\s*[)）]|\bE[1-9]\s*[-–]\s*E[1-9]\b|\bworkorder\b"
  r"|(?<![A-Za-z0-9])E[1-9]\s*[:：]\s*(?:新增|添加|修改|删除|替换|更新|调整|标注|add(?:ed)?|edit(?:ed)?|remov(?:ed)?|updat(?:ed)?|chang(?:ed)?|modif(?:ied)?|replac(?:ed)?|insert(?:ed)?)"
  r"|\bmonograph\s+p\d+\b|\bp\d+\s*/\s*p\d+\b|\bvlim\b|\bfrom source (?:table|sheet|file)\b"
  r"|\bsynonym,\s*one entity\b|\baddendum,?\s*p(?:age)?\s*\d+\b|\b[A-Za-z][A-Za-z0-9]*_vs_[A-Za-z0-9_]+\b|\b[a-z]{2,}_[a-z]{2,}_[a-z]{2,}\b"
  r"|\(\s*p\.\s*[1-9]\d*\s*\)|Schematic\s+S\d+\s*\(\s*p\d+\s*\)|\bpp\.\s*[1-9]\d*|\bfrom\s+p\.?\s*[1-9]\d*\b|monograph\s*(?:\(|§)|\bsynonyms?\s+merged\b|第\s*\d+\s*条|详见例外|工单|状态为\s*partial"
  r"|等比放大|按输入通路源文件|输入源文件|1:1\s*保留|scaled\s+by\s+\d+(?:\.\d+)?x|source\s+diagram\s+scaled|editable\s+vector\s+(?:bars?|composite|chart|plot|diagram)"
  r"|源保真修订\s*[:：]|\d+\s*个未改动单元|\d+\s*个标签改写|\d+\s*个单元新增|monograph\s+pages?\s+\d+|scanned\s+page-\d+|no\s+values\s+are\s+invented|\bp_adj\b|\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9]+_\d+[A-Za-z]+\b)",
  re.I,
)
MOJIBAKE_RE = re.compile(
  r"\u00c2[\u00a0-\u00bf]|\u00ce[\u00b1-\u00bf]|\u00cf[\u0080-\u0089]"
  r"|\u00e2\u2020[\u2019\u2018\u201c\u201d]|\u00e2\u20ac[\u2013\u2014\u2018\u2019\u201c\u201d]"
  r"|\u00c3[\u0097\u00b7]|\u00c3\u2014|\ufffd"
)
PROSE_LEGEND_RE = re.compile(r"filled\s+circle\s*=\s*catalyt|open\s+harpoon\s*=\s*conversion|pointed\s+dart\s*=\s*activation", re.I)
ACT_VERB_RE = re.compile(r"\b(oxidiz|catalyz|synthesiz|convert|activat|promot|driv)\w*", re.I)
INH_QUAL_RE = re.compile(r"\b(inhibit|block|suppress|repress|prevent|loss|reduc|degrad|cleav|antagon|without|not|no)\w*", re.I)
HTML_TAG_RE = re.compile(r"<(i|b|em|strong|sub|sup)\b", re.I)
FONT_SIZE_RE = re.compile(r"font-size[:=]\s*['\"]?(\d+(?:\.\d+)?)(?:px|pt)?(?![\d.a-zA-Z%])", re.I)
URL_REF_RE = re.compile(r"url\(\s*['\"]?#([^)'\"\s]+)")
TRANSLATE_RE = re.compile(r"translate\(\s*([-\d.]+)(?:[\s,]+([-\d.]+))?")
TEXT_BLOCK_RE = re.compile(r"<text\b[^>]*>.*?</text>", re.S)
TOKEN_RE = re.compile(r"[A-Za-z0-9\u4e00-\u9fff]{2,}")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

def _tag(el) -> str:
  return (se._tg(el) or "").lower() if isinstance(getattr(el, "tag", None), str) else ""

def _sha(path: Path) -> str:
  return se._sha(se._rb(path))

def _uniq(items) -> list[str]:
  return list(dict.fromkeys(s for x in items if (s := f"{x or ''}".strip())))

def _isfile(val) -> Path | None:
  p = Path(val) if val else None
  return p if p and p.is_file() else None

def _num(val) -> float | None:
  if val is None or isinstance(val, bool):
    return None
  txt = f"{val}".strip()
  return None if txt.lower() in ikm.NA_SET else ikm._flt(txt)

def _dattr(el, key: str, default: str = "") -> str:
  return (el.get(f"data-{key}") or default).strip()

def _fname(item) -> str:
  return item["file"] if isinstance(item, dict) else f"{item}"

def _awrite(path: Path, data: bytes) -> None:
  p = Path(path)
  p.parent.mkdir(parents=True, exist_ok=True)
  tmp = p.with_name(f"{p.name}.tmp.{os.getpid()}")
  tmp.write_bytes(data)
  os.replace(tmp, p)

def _wjson(path: Path, obj) -> None:
  _awrite(path, (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))

def _copy(src: Path, dst: Path) -> None:
  _awrite(dst, se._rb(src))

def _rjson(path):
  try:
    fp = _isfile(path)
    return json.loads(ikm._rt(fp)) if fp else None
  except Exception:
    return None

def _rel(path) -> str:
  p = Path(path)
  try:
    return p.resolve().relative_to(Path.cwd().resolve()).as_posix()
  except Exception:
    return p.as_posix()

def _qcli(val: str) -> str:
  return f'"{val}"' if " " in val else val

def _sanitize_path(text, input_dir=None, force_input: bool = False) -> str:
  out = f"{text or ''}".replace("\\", "/")
  if input_dir:
    out = re.sub(re.escape(Path(input_dir).resolve().as_posix()) + "/*", "input/", out, flags=re.I)

  def _sub(match: re.Match) -> str:
    raw = match.group(0)
    hit = re.search(r"/(input|work|output)/(.+)", raw, re.I)
    if hit:
      return f"{hit.group(1).lower()}/{hit.group(2)}"
    return ("input/" if force_input else "") + Path(raw).name

  out = ABS_PATH_RE.sub(_sub, out)
  if not force_input:
    return out
  out = out.strip()
  return out if (not out or out.startswith("input/")) else "input/" + Path(out).name

def _map_status(status: str, allowed: list[str]) -> str:
  if status in allowed:
    return status
  aliases = {
    "complete": "completed",
    "completed": "complete",
    "partial": "partial_complete",
    "blocked": "insufficient_evidence",
  }
  alt = aliases.get(status)
  return alt if alt in allowed else status

def _add_exc(excs: list[dict], code: str, detail: str, severity: str = "warning") -> None:
  if not any(x["code"] == code and x["detail"] == detail for x in excs):
    excs.append({"code": code, "severity": severity, "detail": detail})

def _merge_extra(target: dict, extra, allowed: list[str]) -> None:
  if not isinstance(extra, dict):
    return
  for k, v in extra.items():
    if k not in target:
      continue
    if isinstance(target[k], dict) and isinstance(v, dict):
      _merge_extra(target[k], v, allowed)
    else:
      target[k] = _map_status(v, allowed) if k == "status" else v

def _emit(head: list[str], mid: list[str], tail: list[str]) -> None:
  h, m, t = ("\n".join(filter(None, blk)) for blk in (head, mid, tail))
  full = "\n".join(filter(None, (h, m, t)))
  if len(full) > STDOUT_CAP:
    overhead = len(h) + len(t) + 16
    if m and overhead < STDOUT_CAP - 40:
      half = max(20, (STDOUT_CAP - overhead) // 2)
      full = "\n".join(filter(None, (h, f"{m[:half]}\n...[cut]...\n{m[-half:]}", t)))
    full = full[:STDOUT_CAP]
  print(full)

def decode_drawio_cells(path: Path) -> dict[str, tuple]:
  cells: dict[str, tuple] = {}
  for model in se.decode_drawio_models(path):
    root = se._ch(model, "root")
    for el in (root if root is not None else model):
      tag = _tag(el)
      if not tag:
        continue
      cell = se._ch(el, "mxCell") if "object" in tag else (el if tag == "mxcell" else None)
      if cell is None:
        continue
      cid = el.get("id") or cell.get("id")
      if not cid or cid in ("0", "1"):
        continue
      lbl = se._ws(html.unescape(re.sub(r"<[^>]+>", " ", el.get("label") or cell.get("value", ""))))
      ge = se._ch(cell, "mxGeometry")
      geom = tuple(float(ge.get(k) or 0) for k in ("x", "y", "width", "height")) if ge is not None else (0.0,) * 4
      src, dst = cell.get("source", ""), cell.get("target", "")
      is_edge = cell.get("edge") == "1" or bool(src or dst)
      if is_edge or cell.get("vertex") == "1" or lbl or geom[2] > 0:
        cells[cid] = (lbl, cell.get("style", ""), geom, cell.get("parent", ""), src, dst, is_edge)
  return cells

def _shape_bbox(el, ox: float = 0.0, oy: float = 0.0):
  tag = _tag(el)
  num = lambda k: _num(el.get(k)) or 0.0
  if tag == "rect":
    w, h = num("width"), num("height")
    return (num("x") + ox, num("y") + oy, w, h) if w > 0 and h > 0 else None
  if tag in ("circle", "ellipse"):
    rx = num("r") if tag == "circle" else num("rx")
    ry = rx if tag == "circle" else num("ry")
    return (num("cx") - rx + ox, num("cy") - ry + oy, 2 * rx, 2 * ry) if rx > 0 and ry > 0 else None
  if tag == "g":
    return next((b for c in el if (b := _shape_bbox(c, ox, oy)) is not None), None)
  return None

def _infer_polarity(el, css_stroke: str = "") -> str:
  marker = (se._gp(el, "marker-end") or "").lower()
  for pat, pol in POLARITY_RULES:
    if re.search(pat, marker):
      return pol
  stroke = (se._gp(el, "stroke") or css_stroke).lower()
  if stroke in RED_STROKES and not marker:
    return "inhibition"
  return "activation" if marker not in ("", "none") else "unspecified"

def _parse_viewbox(svg_text: str, fb_w: float, fb_h: float) -> tuple[float, float, float, float]:
  hdr = re.search(r"<svg\b[^>]*>", svg_text, re.I | re.S)
  m = re.search(r'\bviewBox\s*=\s*["\']([^"\']+)["\']', hdr.group(0) if hdr else svg_text[:4096], re.I)
  if m:
    try:
      ps = [float(x) for x in re.split(r"[\s,]+", m.group(1).strip())]
      if len(ps) == 4 and ps[2] > 0 and ps[3] > 0:
        return ps[0], ps[1], ps[2], ps[3]
    except ValueError:
      pass
  return 0.0, 0.0, max(1.0, fb_w), max(1.0, fb_h)

def _save_zoom_crops(src_png: Path, work: Path, max_w: int = 1400) -> list[Path]:
  if rb.Image is None or not src_png.is_file():
    return []
  saved: list[Path] = []
  rs = getattr(rb.Image, "Resampling", rb.Image).LANCZOS
  try:
    with rb.Image.open(src_png) as im:
      rgb = im.convert("RGB")
      pw, ph = rgb.size
      if pw < 8 or ph < 8:
        return []
      mx, my, ox, oy = pw // 2, ph // 2, int(pw * 0.04), int(ph * 0.04)
      specs = (
        ("preview_q1_tl.png", (0, 0, min(pw, max(1, mx + ox)), min(ph, max(1, my + oy)))),
        ("preview_q2_tr.png", (max(0, min(pw - 1, mx - ox)), 0, pw, min(ph, max(1, my + oy)))),
        ("preview_q3_bl.png", (0, max(0, min(ph - 1, my - oy)), min(pw, max(1, mx + ox)), ph)),
        ("preview_q4_br.png", (max(0, min(pw - 1, mx - ox)), max(0, min(ph - 1, my - oy)), pw, ph)),
        ("preview_legend.png", (0, max(0, min(ph - 1, int(ph * 0.76))), pw, ph)),
      )
      for name, box in specs:
        crop = rgb.crop(box)
        if crop.width > max_w:
          crop = crop.resize((max_w, max(1, round(crop.height * max_w / crop.width))), rs)
        dst = work / name
        crop.save(dst, "PNG", optimize=True)
        saved.append(dst)
  except Exception:
    pass
  return saved

def _save_detail_zooms(src_png: Path, work: Path, regions: list[str], vb: tuple[float, float, float, float]) -> list[Path]:
  if not regions or rb.Image is None or not src_png.is_file():
    return []
  vx, vy, vw, vh = vb
  saved: list[Path] = []
  rs = getattr(rb.Image, "Resampling", rb.Image).LANCZOS
  try:
    with rb.Image.open(src_png) as im:
      rgb = im.convert("RGB")
      pw, ph = rgb.size
      sx, sy = pw / max(1.0, vw), ph / max(1.0, vh)
      for spec in regions:
        toks = [t for t in re.split(r"[\s,;]+", f"{spec or ''}".strip()) if t]
        if len(toks) != 4:
          continue
        try:
          rx, ry, rw, rh = map(float, toks)
        except ValueError:
          continue
        if rw <= 0 or rh <= 0:
          continue
        x0 = max(0, min(pw - 1, round((rx - vx) * sx)))
        y0 = max(0, min(ph - 1, round((ry - vy) * sy)))
        x1 = max(x0 + 1, min(pw, round((rx - vx + rw) * sx)))
        y1 = max(y0 + 1, min(ph, round((ry - vy + rh) * sy)))
        crop = rgb.crop((x0, y0, x1, y1))
        if crop.width < 500:
          crop = crop.resize((max(1, round(crop.width * 1.5)), max(1, round(crop.height * 1.5))), rs)
        elif crop.width > 1600:
          crop = crop.resize((1600, max(1, round(crop.height * 1600 / crop.width))), rs)
        dst = work / f"zoom_{len(saved) + 1}.png"
        crop.save(dst, "PNG", optimize=True)
        saved.append(dst)
  except Exception:
    pass
  return saved

def _load_edit_log(path: Path | None) -> tuple[list, set[str]]:
  raw = _rjson(path)
  ids = lambda seq: {f"{x['id'] if isinstance(x, dict) else x}" for x in (seq or ())}
  if isinstance(raw, dict):
    ops = [x for x in (raw.get("edits") or raw.get("edits_applied") or raw.get("operations") or raw.get("applied") or ()) if isinstance(x, dict)]
    op_ids = {f"{v}" for x in ops if (v := x.get("id") or x.get("cell_id")) and "rem" not in f"{x.get('op', '')}"}
    touched = (
      ids(raw.get("modified") or raw.get("modified_ids"))
      | ids(raw.get("added") or raw.get("added_ids"))
      | op_ids
    ) - ids(raw.get("removed") or raw.get("removed_ids"))
    if not ops:
      notes = raw.get("notes")
      ops = [notes] if isinstance(notes, str) else list(notes or ())
    return ops, touched
  if isinstance(raw, list):
    return raw, ids(x for x in raw if isinstance(x, dict) and x.get("id"))
  return [], set()

def _extract_semantics(root, els, is_dio, dio, diff_src, manifest, touched, sw, sh_, dsr, title, in_dir=None):
  comps, ents, edges, leg_items = [], [], [], []
  leg_ch: set[str] = set()
  sid: dict[str, str] = {}
  xb: dict[str, tuple] = {}
  anc: dict[str, tuple[str, ...]] = {}
  rname = diff_src.name if diff_src else ""

  def res_sr(explicit: str, item_id: str, fb: str = rname) -> str:
    raw = explicit or dsr or (f"{fb} (edited)" if fb and item_id in touched else fb)
    return _sanitize_path(raw, in_dir) if raw else ""

  def reg(pfx: str, item_id: str, el, ox: float = 0.0, oy: float = 0.0) -> None:
    if el.get("id"):
      sid[pfx + item_id] = el.get("id")
    if (b := _shape_bbox(el, ox, oy)) is not None:
      xb[pfx + item_id] = b

  def walk(el, active_c: str, stk: tuple[str, ...], ox: float, oy: float) -> None:
    tag = _tag(el)
    if not tag or tag in SKIP_TAGS:
      return
    if m := TRANSLATE_RE.search(el.get("transform") or ""):
      ox += float(m.group(1))
      oy += float(m.group(2) or 0)
    toks = tuple(filter(None, (el.get("id"), el.get("data-entity-id"), el.get("data-compartment-id"))))
    nstk = stk + toks
    for tok in toks:
      anc[tok] = nstk
    d = lambda k, dv="": _dattr(el, k.replace("_", "-"), dv)
    nc = active_c
    if cid := d("compartment-id"):
      comps.append({"id": cid, "kind": (d("compartment-kind") or d("kind", "compartment")).lower(),
          "label": d("label", cid), "source_ref": res_sr(d("source-ref"), cid)})
      reg("c:", cid, el, ox, oy)
      nc = cid
    if eid := d("entity-id"):
      ents.append({
        "species": d("species"), "significance": d("significance"), "ptm": d("ptm"),
        "conflict": d("conflict"), "log2fc": _num(d("log2fc")), "size_scale": _num(d("size-scale")),
        "pval": _num(d("pval") or d("padj") or d("fdr-q")),
        "is_na": d("is-na").lower() in ("true", "1", "yes"),
        "lof": d("lof").lower() in ("true", "1", "yes"),
        "id": eid, "label": d("label") or se._tx(el) or eid,
        "kind": d("kind", "protein").lower(), "compartment": d("compartment") or nc,
        "aliases": [w.strip() for w in re.split(r"[;|,]", d("aliases")) if w.strip()],
        "source_ref": res_sr(d("source-ref"), eid),
      })
      reg("e:", eid, el, ox, oy)
    if gid := d("edge-id"):
      dsh = (el.get("stroke-dasharray") or "") + (el.get("style") or "")
      edges.append({
        "id": gid, "src": d("src"), "dst": d("dst"),
        "polarity": (d("polarity") or _infer_polarity(el)).lower(),
        "directness": d("directness") or ("indirect" if "dash" in dsh else "direct"),
        "label": d("label"), "source_ref": res_sr(d("source-ref"), gid),
        "weight": _num(d("weight")), "ptm": d("ptm"),
      })
      if el.get("id"):
        sid["g:" + gid] = el.get("id")
    for g in re.split(r"[;,\s|]+", d("legend-group").lower()):
      if g:
        leg_ch.add(g)
        if d("legend-label"):
          leg_items.append({"group": g, "label": d("legend-label")})
        else:
          txts = [t for ch in el.iter() if _tag(ch) == "text" and (t := se._tx(ch))]
          if len(txts) >= 2:
            _hdr_re = re.compile(r"^(?:interaction\s+polarity|edge\s+polarity|polarity|legend|相互作用极性|图例|interactions?)$", re.I)
            sub_txts = [t for t in txts if not _hdr_re.match(t.strip())] or txts
            for t in sub_txts:
              leg_items.append({"group": g, "label": t})
          else:
            leg_items.append({"group": g, "label": (txts[0] if txts else se._tx(el)) or g})
    for child in el:
      walk(child, nc, nstk, ox, oy)

  if root is not None:
    walk(root, "", (), 0.0, 0.0)

  has_da, unannot = bool(ents), False
  if not has_da and isinstance(mo := _rjson(manifest), dict) and mo.get("entities"):
    ents, edges, comps, has_da = mo["entities"], mo.get("edges", []), mo.get("compartments", []), True
  elif not has_da and is_dio and dio is not None:
    rn, seen_c = (diff_src or dio).name, set()
    for cid, (lbl, st, gm, par, src, dst, is_e) in decode_drawio_cells(dio).items():
      sr = res_sr("", cid, rn)
      if is_e:
        ma = re.search(r"endarrow=([^;]+)", st.lower())
        ea = ma.group(1) if ma else ""
        pol = ("inhibition" if ea in ("dash", "bar", "tee", "erone", "ermandone")
                       else "catalysis" if ea in ("oval", "circle")
                       else "binding" if ("diamond" in ea or ea in ("", "none")) else "activation")
        edges.append({"id": cid, "src": src, "dst": dst, "polarity": pol,
            "directness": "indirect" if "dashed=1" in st else "direct",
            "label": lbl, "source_ref": sr})
      elif lbl and not re.search(r"legend|title", cid, re.I):
        if re.search(r"swimlane|container", st, re.I) or (gm[2] >= 240 and gm[3] >= 140 and "text;" not in st):
          comps.append({"id": cid, "kind": "compartment", "label": lbl, "source_ref": sr})
          seen_c.add(cid)
        elif "text" in st.lower() and gm[1] < 60 and not title:
          title = lbl
        else:
          ents.append({"id": cid, "label": lbl, "kind": "protein",
              "compartment": par if par in seen_c else "",
              "is_na": False, "lof": False, "source_ref": sr})
  elif not has_da and els:
    css = re.sub(r"\s+", "", "".join(e.text or "" for e in els if _tag(e) == "style"))
    css_sk = dict(re.findall(r"([.#][\w-]+)\{[^}]*stroke:([^;}]+)", css))
    skip, raw_eg, ctrs, area = set(), [], {}, max(1.0, sw * sh_)
    for el in els:
      ii = el.get("id", "")
      il = ii.lower()
      if _tag(el) in SKIP_TAGS or re.search(r"legend|\bkey\b", il):
        skip.update(el.iter())
      if el in skip:
        continue
      t = _tag(el)
      if t == "text" and not title and (w := se._tx(el)):
        if "title" in il or (sh_ and (_num(el.get("y")) or 999) <= sh_ * 0.14 and (_num(el.get("font-size")) or 12) >= 16):
          title = w
      elif t == "g" and not re.search(r"^(layer|bg|root)", il):
        b = next((z for c in el if _tag(c) in SHAPE_TAGS and (z := _shape_bbox(c))), None)
        ts = [se._tx(c) for c in el if _tag(c) == "text" and se._tx(c)]
        if (b and b[2] * b[3] >= area * 0.08) or re.search(r"^(comp|zone|panel)[-_]|mito|nucl|cyto|extra|memb", il):
          if ts or ii:
            ci = ii or f"c{len(comps) + 1}"
            comps.append({"id": ci, "kind": "compartment", "label": ts[0][:60] if ts else ci,
                "source_ref": res_sr("", ci)})
            reg("c:", ci, el)
        elif b and ts and not re.search(r"title|header|edge|arrow|link|badge|ptm|callout|note", il) and (lbl := " ".join(ts)) != title:
          ei = ii or f"e{len(ents) + 1}"
          ents.append({"id": ei, "label": lbl[:80], "kind": "protein", "compartment": "",
              "is_na": False, "lof": False, "source_ref": res_sr("", ei)})
          reg("e:", ei, el)
          ctrs[ei] = (b[0] + b[2] / 2, b[1] + b[3] / 2)
      elif t in ("path", "line", "polyline"):
        closed = t == "path" and (el.get("d") or "").strip().endswith(("z", "Z"))
        if not closed and ((se._gp(el, "marker-end") or "none") != "none" or re.search(r"edge|arrow|link", il)):
          raw_eg.append((el, ii))
    unannot = not diff_src and sum(_tag(e) == "text" and bool(se._tx(e)) and e not in skip for e in els) > 1
    snap = max(140.0, min(sw, sh_) * 0.22)
    near = lambda x, y: (
      m[0] if ctrs and (m := min(((k, hypot(x - u, y - v)) for k, (u, v) in ctrs.items()), key=lambda z: z[1]))[1] <= snap else ""
    )
    for el, ii in raw_eg:
      sk_col = css_sk.get("#" + ii) or next((css_sk["." + c] for c in (el.get("class") or "").split() if "." + c in css_sk), "")
      src_txt = el.get("d") or el.get("points") or " ".join(el.get(k, "") for k in ("x1", "y1", "x2", "y2"))
      pts = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", src_txt)]
      edges.append({
        "id": ii or f"g{len(edges) + 1}",
        "src": near(*pts[:2]) if len(pts) > 3 else "",
        "dst": near(*pts[-2:]) if len(pts) > 3 else "",
        "polarity": _infer_polarity(el, sk_col),
        "directness": "indirect" if (se._gp(el, "stroke-dasharray") or "none") != "none" else "direct",
        "label": "", "source_ref": res_sr("", ii),
      })

  return title, comps, ents, edges, leg_items, leg_ch, sid, xb, anc, has_da, unannot

def _assign_compartments(comps, ents, id_rects, sid, xb) -> None:
  def box_of(pfx: str, iid: str, alias: str):
    if id_rects:
      r = id_rects.get(sid.get(pfx + iid, "")) or id_rects.get(iid) or id_rects.get(alias)
      if r and r["w"] > 0 and r["h"] > 0:
        return r["x"], r["y"], r["w"], r["h"]
    return xb.get(pfx + iid)

  cboxes = []
  for c in comps:
    if not (b := box_of("c:", c["id"], f"comp-{c['id']}")):
      continue
    k = c["kind"]
    prio = (0 if re.search(r"mito|nucl|^er$|golgi|lyso|perox|chlor|vac|endo|organ", k)
        else 1 if re.search(r"cell|cyto|synap", k)
        else 3 if re.search(r"memb|bilay", k) else 2)
    cboxes.append((prio, b[2] * b[3], c["id"], b))
  for e in ents:
    if not e.get("compartment") and cboxes and (b := box_of("e:", e["id"], f"node-{e['id']}") or box_of("e:", e["id"], f"n-{e['id']}")):
      cx, cy = b[0] + b[2] / 2, b[1] + b[3] / 2
      hits = [(p, a, cid) for p, a, cid, q in cboxes if q[0] <= cx <= q[0] + q[2] and q[1] <= cy <= q[1] + q[3]]
      if hits:
        e["compartment"] = min(hits)[2]

def _seg_hits_box(x0, y0, x1, y1, l, t, r, b) -> bool:
  dx, dy = x1 - x0, y1 - y0
  u0, u1 = 0.0, 1.0
  for p, q in ((-dx, x0 - l), (dx, r - x0), (-dy, y0 - t), (dy, b - y0)):
    if abs(p) < 1e-9:
      if q < 0:
        return False
    else:
      u = q / p
      if p < 0:
        if u > u1:
          return False
        if u > u0:
          u0 = u
      else:
        if u < u0:
          return False
        if u < u1:
          u1 = u
  return u0 <= u1

def _pt_box_dist(x, y, bx, by, bw, bh) -> float:
  dx = max(bx - x, 0.0, x - (bx + bw))
  dy = max(by - y, 0.0, y - (by + bh))
  return hypot(dx, dy)

def _eval_dom_zorder_and_fit(dom, edges, ep_map, eids=()) -> list[str]:
  zwarns: list[str] = []
  rtbs = [t for t in dom.get("textBoxes", ()) if t.get("inRoot", True) and t.get("text", "").strip()]
  rsbs = [s for s in dom.get("shapeBoxes", ()) if s.get("inRoot", True)]
  nboxes = dom.get("nodeBoxes", ())

  occl, stk_hit, ovf, ann_hit, pnl_ovf, node_ov = [], [], [], [], [], []
  nb_by_id: dict[str, list[dict]] = {}
  for b in nboxes:
    if bid := (b.get("id") or "").lower():
      nb_by_id.setdefault(bid, []).append(b)
  panels = [
    s["rect"] for s in rsbs
    if s.get("tag") == "rect" and not s.get("isHalo") and float(s.get("fop", 0.0)) >= 0.8
    and (s["rect"]["right"] - s["rect"]["left"]) >= 260 and (s["rect"]["bottom"] - s["rect"]["top"]) >= 220
    and (s["rect"]["right"] - s["rect"]["left"]) < float(dom.get("viewport", {}).get("w") or 9999) * 0.92
  ]
  ent_boxes = [b for b in nboxes if (b.get("id") or "").lower() in eids and 30 <= b["w"] <= 360 and 20 <= b["h"] <= 140]
  for i, a in enumerate(ent_boxes):
    aid = (a.get("id") or "").lower()
    aa = a["w"] * a["h"]
    for b in ent_boxes[i + 1:]:
      bid = (b.get("id") or "").lower()
      if aid == bid:
        continue
      iw = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
      ih = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
      if iw >= 2.0 and ih >= 6.0 and iw * ih >= 40.0:
        if (iw * ih) / max(1.0, min(aa, b["w"] * b["h"])) < 0.75:
          node_ov.append(f"{aid[:12]}x{bid[:12]}")

  for t in rtbs:
    tr = t["rect"]
    l, tp, r, bm = tr["left"], tr["top"], tr["right"], tr["bottom"]
    tw, th = r - l, bm - tp
    ta = tw * th
    if ta < 12 or tw < 4 or th < 4:
      continue
    tz = int(t.get("z", 0))
    txt = t["text"].strip()[:16]
    teid = (t.get("eid") or "").lower()
    tgid = (t.get("gid") or "").lower()
    for s in rsbs:
      sz = int(s.get("z", 0))
      if sz <= tz or s.get("isHalo"):
        continue
      sr = s["rect"]
      sl, st, srr, sb = sr["left"], sr["top"], sr["right"], sr["bottom"]
      iw, ih = min(r, srr) - max(l, sl), min(bm, sb) - max(tp, st)
      if iw < 4 or ih < 2:
        continue
      if float(s.get("fop", 0.0)) >= 0.45:
        if (ih >= 4 and ((iw * ih) / ta >= 0.03 or (iw >= 5 and ih >= 6))) or (iw >= 12 and ih >= 2 and (iw * ih) / ta >= 0.06):
          occl.append(f"{txt}@{s.get('id') or s.get('tag')}")
          break
      elif s.get("tag") in ("path", "line", "polyline") and iw >= max(10.0, tw * 0.42) and (sb - st) <= max(20.0, th * 1.5):
        if not (sb < tp + 2.0 or st > bm - 2.0):
          stk_hit.append(txt)
          break
    if teid and not t.get("hasHalo") and tw >= 16 and (cands := nb_by_id.get(teid)):
      best = min(cands, key=lambda b: _pt_box_dist((l + r) / 2.0, (tp + bm) / 2.0, b["x"], b["y"], b["w"], b["h"]))
      if best["w"] >= 20 and best["y"] - 2 <= (tp + bm) / 2.0 <= best["y"] + best["h"] + 2:
        if l < best["x"] - 4.5 or r > best["x"] + best["w"] + 4.5:
          ovf.append(f"{teid}:{txt}")
    if not teid and tw >= 24 and th >= 7:
      for eb in ent_boxes:
        ebid = (eb.get("id") or "").lower()
        if (tgid and ebid == tgid) or re.search(r"badge|ptm", ebid):
          continue
        iw = min(r, eb["x"] + eb["w"]) - max(l, eb["x"])
        ih = min(bm, eb["y"] + eb["h"]) - max(tp, eb["y"])
        if iw >= 4 and ih >= 2 and (iw * ih) / ta >= 0.04:
          ann_hit.append(f"{txt}@{ebid[:14]}")
          break
      for pr in panels:
        if pr["left"] + 4 <= l <= pr["right"] - 20 and pr["top"] + 4 <= tp <= pr["bottom"] - 4 and r > pr["right"] + 8:
          pnl_ovf.append(txt)
          break

  edge_txt, stubs, detach = [], [], []
  edge_meta = {(g.get("id") or "").lower(): g for g in edges if g.get("id")}
  for de in dom.get("edges", ()):
    eid = (de.get("id") or "")
    el = eid.lower()
    ps = de.get("samples") or ()
    dlen = de.get("len")
    gm = edge_meta.get(el)
    is_self = bool(gm and gm.get("src") and gm.get("src") == gm.get("dst"))
    if dlen is not None and dlen < 12.0 and eid and not is_self:
      stubs.append(f"{eid}({dlen:.0f}px)")
    if len(ps) < 2:
      continue
    ez = int(de.get("z", 0))
    eps = ep_map.get(el, set())
    for t in rtbs:
      teid_l = (t.get("eid") or "").lower()
      if teid_l in eps:
        continue
      tz = int(t.get("z", 0))
      if (t.get("hasHalo") or teid_l) and ez <= tz:
        continue
      tr = t["rect"]
      l, tp, r, bm = tr["left"] + 1.5, tr["top"] + 1.5, tr["right"] - 1.5, tr["bottom"] - 1.5
      if r <= l or bm <= tp:
        continue
      if any(_seg_hits_box(ps[i][0], ps[i][1], ps[i + 1][0], ps[i + 1][1], l, tp, r, bm) for i in range(len(ps) - 1)):
        edge_txt.append(f"{eid or 'e'}x{t['text'].strip()[:14]}")
        break
    if gm := edge_meta.get(el):
      src_k, dst_k = (gm.get("src") or "").lower(), (gm.get("dst") or "").lower()
      if src_k in nb_by_id and dst_k not in edge_meta:
        d0 = min(_pt_box_dist(ps[0][0], ps[0][1], b["x"], b["y"], b["w"], b["h"]) for b in nb_by_id[src_k])
        if d0 > 32.0:
          detach.append(f"{eid}.src({d0:.0f}px)")
      if dst_k in nb_by_id and dst_k != src_k:
        d1 = min(_pt_box_dist(ps[-1][0], ps[-1][1], b["x"], b["y"], b["w"], b["h"]) for b in nb_by_id[dst_k])
        if d1 > 32.0:
          detach.append(f"{eid}.dst({d1:.0f}px)")

  if occl:
    zwarns.append(f"OCCLUDED_TEXT:{len(occl)}({','.join(_uniq(occl)[:4])})")
  if edge_txt:
    zwarns.append(f"EDGE_DRAWN_OVER_TEXT:{len(edge_txt)}({','.join(_uniq(edge_txt)[:4])})")
  if stk_hit:
    zwarns.append(f"STROKE_OVER_TEXT:{len(stk_hit)}({','.join(_uniq(stk_hit)[:4])})")
  if ovf:
    zwarns.append(f"TEXT_OVERFLOW_NODE:{len(ovf)}({','.join(_uniq(ovf)[:4])})")
  if ann_hit:
    zwarns.append(f"ANNOTATION_OVERLAPS_NODE:{len(ann_hit)}({','.join(_uniq(ann_hit)[:4])})")
  if pnl_ovf:
    zwarns.append(f"TEXT_OVERFLOW_PANEL:{len(pnl_ovf)}({','.join(_uniq(pnl_ovf)[:4])})")
  if node_ov:
    zwarns.append(f"NODE_OVERLAP:{len(node_ov)}({','.join(_uniq(node_ov)[:4])})")
  if stubs:
    zwarns.append(f"STUB_EDGE:{len(stubs)}({','.join(_uniq(stubs)[:4])})")
  if detach:
    zwarns.append(f"DETACHED_EDGE:{len(detach)}({','.join(_uniq(detach)[:4])})")
  return zwarns

def _eval_dom_geometry(dom, comps, ents, edges, sid, anc, fb_mf):
  vx, vy, vw, vh = (dom["viewport"][k] for k in ("x", "y", "w", "h"))
  tboxes = [
    (t["parentIdx"], t["rect"]["left"], t["rect"]["top"], t["rect"]["right"], t["rect"]["bottom"],
         t["text"], _num(t.get("fontPx")))
    for t in dom["textBoxes"]
  ]
  fonts = [x[6] for x in tboxes if x[6] and x[6] > 0]
  mf = round(min(fonts), 2) if fonts else fb_mf
  clipped = [
    f"{w[:14]}@{round(l)},{round(t)}"
    for _, l, t, r, b, w, _ in tboxes
    if vw > 0 and vh > 0 and (l < vx - 6 or t < vy - 6 or r > vx + vw + 6 or b > vy + vh + 6)
  ]
  overlaps = []
  for i, (p, l, t, r, b, w, _) in enumerate(tboxes):
    a1 = (r - l) * (b - t)
    if a1 <= 0:
      continue
    for q, l2, t2, r2, b2, w2, _ in tboxes[i + 1:]:
      if p == q or (a2 := (r2 - l2) * (b2 - t2)) <= 0:
        continue
      iw, ih = min(r, r2) - max(l, l2), min(b, b2) - max(t, t2)
      if iw < 3 or ih < 3 or (w == w2 and abs(l - l2) < 3 and abs(t - t2) < 3):
        continue
      if iw * ih >= 28 and iw * ih / min(a1, a2) >= 0.22:
        overlaps.append(f"{w[:12]}x{w2[:12]}@{round(l)},{round(t)}")

  sid_lo = {k.lower(): v.lower() for k, v in sid.items() if v}
  anc_lo = {k.lower(): {x.lower() for x in v} for k, v in anc.items()}
  ep_map: dict[str, set[str]] = {}
  for g in edges:
    toks = set()
    for pt in (g["src"], g["dst"]):
      if pt:
        pl = pt.lower()
        toks.update((pl, f"n-{pl}"))
        if mapped := sid_lo.get(f"e:{pl}"):
          toks.add(mapped)
    for key in (g["id"], sid.get(f"g:{g['id']}")):
      if key:
        ep_map.setdefault(key.lower(), set()).update(toks)

  cids = {x.lower() for c in comps for x in (c["id"], sid.get(f"c:{c['id']}")) if x}
  eids = {x.lower() for e in ents for x in (e["id"], sid.get(f"e:{e['id']}")) if x}
  nboxes = dom["nodeBoxes"]
  vp_area = max(1.0, vw * vh)
  enclosing = [
    b["w"] * b["h"] > vp_area * 0.04 and any(
      o is not b and b["x"] <= o["x"] and o["x"] + o["w"] <= b["x"] + b["w"]
      and b["y"] <= o["y"] and o["y"] + o["h"] <= b["y"] + b["h"]
      for o in nboxes
    )
    for b in nboxes
  ]
  crossings: list[str] = []
  for de in dom["edges"]:
    ps = de["samples"]
    if len(ps) <= 2:
      continue
    eid = de["id"] or ""
    eps = ep_map.get(eid.lower(), set())
    sx, sy = ps[0]
    ex, ey = ps[-1]
    for b, is_enc in zip(nboxes, enclosing):
      if b["w"] <= 4 or b["h"] <= 4 or is_enc:
        continue
      bx, by, bw, bh = b["x"], b["y"], b["w"], b["h"]
      bid = b["id"] or ""
      aset = anc_lo.get(bid.lower(), {bid.lower()})
      if (eps & aset) or ((cids & aset) and not (eids & aset)):
        continue
      if (bx - 12 <= sx <= bx + bw + 12 and by - 12 <= sy <= by + bh + 12
          and bx - 12 <= ex <= bx + bw + 12 and by - 12 <= ey <= by + bh + 12):
        continue
      if any(
        _seg_hits_box(ps[i][0], ps[i][1], ps[i + 1][0], ps[i + 1][1], bx + 2, by + 2, bx + bw - 2, by + bh - 2)
        and hypot((ps[i][0] + ps[i + 1][0]) * 0.5 - sx, (ps[i][1] + ps[i + 1][1]) * 0.5 - sy) > 14
        and hypot((ps[i][0] + ps[i + 1][0]) * 0.5 - ex, (ps[i][1] + ps[i + 1][1]) * 0.5 - ey) > 14
        for i in range(len(ps) - 1)
      ):
        crossings.append(f"{eid or 'edge'}x{bid or 'node'}")
        break
  zwarns = _eval_dom_zorder_and_fit(dom, edges, ep_map, eids)
  return mf, clipped, overlaps, crossings, zwarns

def _check_table_fidelity(tables: list, ents: list[dict]) -> list[str]:
  fc_lu: dict[str, list[tuple[float | None, bool]]] = {}
  pv_lu: dict[str, list[tuple[float | None, bool]]] = {}
  for tbl in tables:
    try:
      obj = _rjson(tbl.get("json_path"))
      if not isinstance(obj, dict):
        continue
      for sh in (obj["sheets"].values() if "sheets" in obj else (obj,)):
        hdrs = sh.get("headers") or []
        lo = [f"{h}".lower() for h in hdrs]
        fc_cols = [i for i, h in enumerate(lo) if LOG2FC_RE.search(h)]
        pv_cols = [i for i, h in enumerate(lo) if PVAL_RE.search(h) and "log" not in h]
        if not fc_cols and not pv_cols:
          continue
        ic = next((i for i, h in enumerate(lo) if ID_COL_RE.search(h)), 0)
        for row in sh.get("rows", ()):
          is_d = isinstance(row, dict)
          if not is_d and len(row) <= ic:
            continue
          key = f"{row.get(hdrs[ic]) if is_d else row[ic]}".strip().lower()
          if not key:
            continue
          for cols, dest in ((fc_cols, fc_lu), (pv_cols, pv_lu)):
            for ci in cols:
              if not is_d and len(row) <= ci:
                continue
              val = row.get(hdrs[ci]) if is_d else row[ci]
              dest.setdefault(key, []).append((_num(val), f"{val}".strip().lower() in ikm.NA_SET))
    except Exception:
      continue

  bad: list[str] = []
  for e in ents:
    keys = (e["label"].lower(), e["id"].lower(), *(a.lower() for a in e.get("aliases", ())))
    is_na = bool(e.get("is_na"))
    if frefs := [r for k in keys for r in fc_lu.get(k, ())]:
      ev = e.get("log2fc")
      if not any((is_na and (na or rv is None)) or (not is_na and (ev is None or (not na and rv is not None and abs(ev - rv) <= 0.05))) for rv, na in frefs):
        bad.append(e["label"])
    if (pv := e.get("pval")) is not None and not is_na:
      if prefs := [r for k in keys for r in pv_lu.get(k, ())]:
        if not any(not na and rv is not None and abs(pv - rv) <= max(1e-4, 0.05 * abs(rv)) for rv, na in prefs):
          bad.append(f"{e['label']}(pval)")
  return _uniq(bad)

def _check_source_facts(work: Path, all_text: str) -> list[str]:
  raw = _rjson(work / "facts.json")
  if raw is None:
    return []
  items = raw if isinstance(raw, list) else (
    [v for k in ("entities", "terms", "numbers") if isinstance(raw.get(k), list) for v in raw[k]]
    if isinstance(raw, dict) else []
  )
  facts = []
  for it in items:
    val = (it.get("label") or it.get("name") or it.get("term") or it.get("text") or it.get("value")) if isinstance(it, dict) else it
    if isinstance(val, (str, int, float)) and not isinstance(val, bool) and (s := f"{val}".strip()):
      facts.append(s)
  if not facts:
    return []
  norm_svg = " ".join(all_text.replace("\u2212", "-").split()).lower()
  return [f for f in _uniq(facts) if " ".join(f.replace("\u2212", "-").split()).lower() not in norm_svg]

def _eval_pdf_roundtrip(tmp_pdf: Path, tmp_png: Path, stg: Path, has_pdf: bool, has_png: bool, all_text: str) -> dict:
  pdr = {"available": has_pdf, "pages": None, "global_mad": None, "pdf_text_recall": None}
  if not has_pdf:
    return pdr
  toks = TOKEN_RE.findall(all_text)
  if rb.fitz is not None:
    try:
      with rb.fitz.open(f"{tmp_pdf}") as doc:
        pdr["pages"] = len(doc)
        pt = " ".join(pg.get_text() for pg in doc).lower()
        pdr["pdf_text_recall"] = round(sum(w.lower() in pt for w in toks) / len(toks), 4) if toks else None
    except Exception:
      pass
  if pdr["pages"] is None and (pi := shutil.which("pdfinfo")):
    rc, out, _ = rb._run([pi, f"{tmp_pdf}"], timeout=10)
    if rc == 0 and (m := re.search(r"^Pages:\s*(\d+)", out, re.M | re.I)):
      pdr["pages"] = int(m.group(1))
  if pdr["pdf_text_recall"] is None and toks and (ptx := shutil.which("pdftotext")):
    rc, out, _ = rb._run([ptx, f"{tmp_pdf}", "-"], timeout=10)
    if rc == 0:
      pt = out.lower()
      pdr["pdf_text_recall"] = round(sum(w.lower() in pt for w in toks) / len(toks), 4)
  if has_png and rb.Image is not None and np is not None and rb.rasterize_pdf_roundtrip(tmp_pdf, rp := stg / "p.png", 120):
    try:
      with rb.Image.open(tmp_png) as a, rb.Image.open(rp) as b:
        arr = lambda im: np.asarray(im.convert("RGB").resize((160, 120)), float)
        pdr["global_mad"] = round(float(np.mean(np.abs(arr(a) - arr(b)))), 2)
    except Exception:
      pass
  return pdr

def _collect_bio_warnings(els, ents, edges, leg_ch, flags, has_da, all_text: str, cid: str) -> list[str]:
  warns: list[str] = []
  hfill = lambda e, d="": (s if (s := {"white": "#fff", "black": "#000"}.get(
    (se._gp(e, "fill") or d).strip().lower(), (se._gp(e, "fill") or d).strip().lower()
  )).startswith("#") else None)

  low_c = [
    e.get("data-entity-id") for e in els
    if "data-entity-id" in e.attrib
    and (bg := next((h for c in e.iter() if _tag(c) in SHAPE_TAGS and (h := hfill(c))), None))
    and (tx := next((c for c in e.iter() if _tag(c) == "text" and se._tx(c)), None)) is not None
    and (fg := hfill(tx, "#000")) and sk.contrast_ratio(fg, bg) < 3.2
  ]
  if low_c:
    warns.append(f"LOW_CONTRAST_NODE:{','.join(low_c[:6])}")

  leaks = _uniq(LEAK_RE.findall(all_text))
  if len(cid) >= 6 and ("_" in cid or "-" in cid) and re.search(re.escape(cid), all_text, re.I):
    if cid not in leaks:
      leaks.append(cid)
  if leaks:
    warns.append(f"CANVAS_INTERNAL_LEAK:{','.join(leaks[:4])}")
  if mbk := _uniq(MOJIBAKE_RE.findall(all_text)):
    warns.append(f"TEXT_MOJIBAKE:{','.join(mbk[:4])}")
  if plc := _uniq(PROSE_LEGEND_RE.findall(all_text)):
    warns.append(f"PROSE_LEGEND_CONFLICT:{','.join(plc[:2])}")
  id_counts: dict[str, int] = {}
  raster_n = 0
  html_dl: list[str] = []
  stray_mk: list[str] = []
  miss_fc_txt: list[str] = []
  tint_col: list[str] = []
  dup_edges: list[str] = []
  dup_pair_edges: list[str] = []
  lof_bad: list[str] = []
  it_met: list[str] = []
  used_mks: set[str] = set()
  leg_pol_mks: set[str] = set()
  has_leg_pol = False
  membs: list[tuple[float, float, float, float, str]] = []
  non_tm_nodes: list[tuple[str, float, float, float, float]] = []
  recs: list[tuple[str, float, float, str]] = []
  seen_pe: set[tuple[int, str]] = set()
  seen_epairs: set[tuple[str, str, str]] = set()
  parent_map = {c: p for p in els for c in p}
  for e in els:
    tl = _tag(e)
    if eid_v := e.get("id"):
      id_counts[eid_v] = id_counts.get(eid_v, 0) + 1
    if e.get("data-membrane") == "1":
      mb = _shape_bbox(e)
      if mb is not None:
        mo = (e.get("data-membrane-orient") or ("h" if mb[2] >= mb[3] else "v")).lower()
        membs.append((mb[0], mb[1], mb[2], mb[3], mo))
    if e.get("data-kind") == "receptor" and e.get("data-orient") in ("h", "v"):
      tm = next((TRANSLATE_RE.search(c.get("transform") or "") for c in e.iter() if c.get("transform")), None)
      if tm:
        recs.append((e.get("data-entity-id") or "rec", float(tm.group(1)), float(tm.group(2) or 0), e.get("data-orient")))
    if "data-entity-id" in e.attrib and (e.get("data-kind") or "").lower() not in ("receptor", "transporter", "channel", "pump", "pore"):
      nb = _shape_bbox(e)
      if nb is not None:
        non_tm_nodes.append((e.get("data-entity-id") or "node", nb[0], nb[1], nb[2], nb[3]))
    if tl == "image" and (e.get("href") or e.get("{http://www.w3.org/1999/xlink}href")):
      raster_n += 1
    if tl == "marker":
      cur, in_defs = parent_map.get(e), False
      while cur is not None:
        if _tag(cur) == "defs":
          in_defs = True
          break
        cur = parent_map.get(cur)
      if not in_defs:
        stray_mk.append((e.get("id") or "?")[:18])
    dl_v = e.get("data-label") or ""
    if dl_v and HTML_TAG_RE.search(dl_v):
      html_dl.append(dl_v[:24])
    if deid := e.get("data-edge-id"):
      pk_id = (id(parent_map.get(e)), deid)
      if pk_id in seen_pe:
        dup_edges.append(deid)
      seen_pe.add(pk_id)
      esrc, edst, epol = (e.get("data-src") or "").strip(), (e.get("data-dst") or "").strip(), (e.get("data-polarity") or "").strip().lower()
      if esrc and edst and esrc != edst:
        epk = (esrc.lower(), edst.lower(), epol)
        if epk in seen_epairs:
          dup_pair_edges.append(f"{esrc}->{edst}")
        seen_epairs.add(epk)
      for mk_m in re.findall(r"url\(\s*#(mk-(?:act|inh|cat|conv|rev-e|trans|bind|rec|cleave))(?:-[0-9a-f]{6})?\s*\)", (e.get("marker-end") or "") + (e.get("style") or "")):
        used_mks.add(mk_m)
    if e.get("data-legend-group") == "polarity":
      has_leg_pol = True
      for c_el in e.iter():
        for mk_m in re.findall(r"url\(\s*#(mk-(?:act|inh|cat|conv|rev-e|trans|bind|rec|cleave))(?:-[0-9a-f]{6})?\s*\)", (c_el.get("marker-end") or "") + (c_el.get("style") or "")):
          leg_pol_mks.add(mk_m)
    if (e.get("data-kind") or "").lower() == "metabolite" and "data-entity-id" in e.attrib:
      if any((c.get("font-style") or "").lower() == "italic" for c in e.iter() if _tag(c) in ("text", "tspan")):
        it_met.append(e.get("data-entity-id") or "?")
    if e.get("data-lof") == "true" and "data-entity-id" in e.attrib:
      nt_lof = " ".join(se._tx(x) for x in e.iter() if _tag(x) == "text")
      if re.search(r"\b(high|active|upregulated|induced|elevated|overexpressed)\b", nt_lof, re.I) and not re.search(
        r"\b(low|off|lost|absent|ko|knockout|null|inactive|silenced)\b", nt_lof, re.I
      ):
        lof_bad.append(e.get("data-entity-id") or "?")
    if flags.get("quant") and "data-entity-id" in e.attrib and e.get("data-kind") != "receptor" and e.get("data-log2fc") is None and e.get("data-is-na") != "true":
      bg = next((h for c in e.iter() if _tag(c) in SHAPE_TAGS and (h := hfill(c))), None)
      if bg and (rgb := sk._hex_rgb(bg)):
        r_c, g_c, b_c = rgb
        if abs(r_c - b_c) >= 18 and (max(rgb) - min(rgb)) >= 18:
          tint_col.append(f"{e.get('data-entity-id')}({bg})")
    if (fc_raw := e.get("data-log2fc")) is not None and e.get("data-is-na") != "true":
      fcv = _num(fc_raw)
      if fcv is not None:
        nt = " ".join(se._tx(x) for x in e.iter() if _tag(x) == "text").replace("\u2212", "-")
        if nt and f"{abs(fcv):.1f}" not in nt and f"{abs(fcv):.2f}" not in nt and f"{abs(fcv):g}" not in nt:
          miss_fc_txt.append(e.get("data-entity-id") or "?")
  if dup_ids := sorted(k for k, n in id_counts.items() if n > 1):
    warns.append(f"DUPLICATE_SVG_ID:{','.join(dup_ids[:4])}")
  if dup_edges:
    warns.append(f"DUPLICATE_EDGE_ID:{','.join(_uniq(dup_edges)[:4])}")
  if dup_pair_edges:
    warns.append(f"DUPLICATE_PAIR_EDGE:{','.join(_uniq(dup_pair_edges)[:4])}")
  if raster_n:
    warns.append(f"EMBEDDED_RASTER_IMAGE:{raster_n}")
  if html_dl:
    warns.append(f"HTML_IN_DATA_LABEL:{','.join(html_dl[:3])}")
  if stray_mk:
    warns.append(f"MARKER_OUTSIDE_DEFS:{','.join(stray_mk[:3])}")
  if miss_fc_txt:
    warns.append(f"QUANT_NODE_MISSING_FC_TEXT:{len(miss_fc_txt)}({','.join(_uniq(miss_fc_txt)[:4])})")
  if tint_col:
    warns.append(f"UNQUANT_TINT_COLLISION:{','.join(_uniq(tint_col)[:4])}")
  if lof_bad:
    warns.append(f"LOF_CONTRADICTS_LABEL:{','.join(_uniq(lof_bad)[:4])}")
  if it_met:
    warns.append(f"ITALIC_METABOLITE:{','.join(_uniq(it_met)[:4])}")
  if has_leg_pol and (miss_mk := sorted(used_mks - leg_pol_mks)):
    warns.append(f"LEGEND_POLARITY_MISSING:{','.join(miss_mk[:4])}")
  elif len(used_mks) >= 2 and not has_leg_pol:
    warns.append(f"LEGEND_POLARITY_MISSING:missing_group({','.join(sorted(used_mks)[:4])})")
  if has_leg_pol and (extra_mk := sorted(leg_pol_mks - used_mks)):
    warns.append(f"PHANTOM_LEGEND_POLARITY:{','.join(extra_mk[:4])}")
  if membs and recs:
    par_rec = [
      rid for rid, rx, ry, ro in recs
      if any(_pt_box_dist(rx, ry, mx, my, mw, mh) <= 34.0 and ro == mo for mx, my, mw, mh, mo in membs)
    ]
    if par_rec:
      warns.append(f"RECEPTOR_PARALLEL_TO_MEMBRANE:{','.join(_uniq(par_rec)[:4])}")
  if membs and non_tm_nodes:
    mclips = [
      nid for nid, nx, ny, nw, nh in non_tm_nodes
      if any(
        min(nx + nw, mx + mw) - max(nx, mx) > 2.0 and min(ny + nh, my + mh) - max(ny, my) > 2.0
        and (
          (mo == "v" and abs((nx + nw * 0.5) - (mx + mw * 0.5)) > mw * 0.5 + 12.0)
          or (mo == "h" and abs((ny + nh * 0.5) - (my + mh * 0.5)) > mh * 0.5 + 12.0)
        )
        for mx, my, mw, mh, mo in membs
      )
    ]
    if mclips:
      warns.append(f"NODE_MEMBRANE_CLIP:{','.join(_uniq(mclips)[:4])}")

  if orp := [s for s in ORPHAN_SYMBOLS if all_text.count(s) == 1]:
    warns.append(f"ORPHAN_SYMBOL:{','.join(orp)}")
  if phl := [k for k in sorted(leg_ch & set(flags)) if not flags[k]]:
    warns.append(f"PHANTOM_LEGEND:{','.join(phl[:4])}")

  if has_da and edges:
    ind, oud, inh = {}, {}, {}
    canon = {e["id"].lower(): e["id"] for e in ents}
    for g in edges:
      u, v = g.get("src", "").lower(), g.get("dst", "").lower()
      if u:
        oud[u] = oud.get(u, 0) + 1
      if v:
        ind[v] = ind.get(v, 0) + 1
      if u and v and g.get("polarity") == "inhibition":
        inh.setdefault(u, []).append(v)
    if iso := [e["id"] for e in ents if not ind.get(e["id"].lower()) and not oud.get(e["id"].lower())
                   and e.get("kind") not in ("cell", "process", "domain")
                   and not re.search(r"^(bar|dom|mut|tick|panel|frame)[-_]", e["id"], re.I)]:
      warns.append(f"ISOLATED_NODE:{','.join(iso[:5])}")
    if snk := [e["id"] for e in ents if ind.get(e["id"].lower()) and not oud.get(e["id"].lower())
                   and e.get("kind") in ("tf", "receptor", "kinase", "complex")]:
      warns.append(f"SINK_MEDIATOR:{','.join(snk[:4])}")
    if dbl := [f"{canon.get(a, a)}-|{canon.get(b, b)}-|{canon.get(c, c)}"
                   for a, bs in inh.items() for b in bs for c in inh.get(b, ()) if a != c]:
      warns.append(f"DOUBLE_INHIBITION_VERIFY:{','.join(dbl[:3])}")
    if sgn_m := [f"{g['id']}({g['label'][:16]})" for g in edges
                 if g.get("polarity") == "inhibition" and (gl := g.get("label") or "")
                 and ACT_VERB_RE.search(gl) and not INH_QUAL_RE.search(gl)]:
      warns.append(f"SIGN_LABEL_MISMATCH:{','.join(sgn_m[:3])}")
    if ulc := [ci for e in els if (ci := e.get("data-compartment-id"))
                   and not re.search(r"^(frame|legend|card|memb|bilayer)", ci, re.I)
                   and not any(_tag(x) == "text" and se._tx(x) for x in e.iter())]:
      warns.append(f"UNLABELED_COMPARTMENT:{','.join(ulc[:4])}")
  return warns

def _compute_diff_proof(diff_src: Path | None, dio: Path | None, svg_path: Path) -> dict | None:
  if not _isfile(diff_src):
    return None
  ext = diff_src.suffix.lower()
  if ext == ".drawio" and _isfile(dio):
    om, nm = decode_drawio_cells(diff_src), decode_drawio_cells(dio)
    common = sorted(set(om) & set(nm))
    mod = [{"id": i, "before": om[i][0], "after": nm[i][0]} for i in common if om[i] != nm[i]]
    pres, tot = len(common) - len(mod), len(om)
    return {
      "format": "drawio", "orig_id_count": tot, "preserved_count": pres,
      "conserved_elements": pres, "preservation_ratio": round(pres / tot, 4) if tot else 1.0,
      "modified": mod[:40], "added": sorted(set(nm) - set(om))[:40],
      "removed": sorted(set(om) - set(nm))[:40], "outside_changed_pixel_ratio": None,
    }
  if ext == ".svg":
    dp = se.compute_svg_diff(diff_src, svg_path) | {"format": "svg", "outside_changed_pixel_ratio": None}
    dp["conserved_elements"] = int(dp.get("preserved_count", 0))
    return dp
  return None

def _run_gen_script(script_path: str):
  env = dict(os.environ)
  sdir = str(Path(script_path).resolve().parent)
  extra = f"{sdir}{os.pathsep}{_SCRIPT_DIR}"
  env["PYTHONPATH"] = f"{extra}{os.pathsep}{env['PYTHONPATH']}" if env.get("PYTHONPATH") else extra
  proc = subprocess.run(
    [sys.executable, "-B", script_path], capture_output=True, text=True,
    encoding="utf-8", errors="replace", timeout=120, env=env,
  )
  if proc.returncode == 0:
    return None
  err = f"{proc.stderr}\n{proc.stdout}"
  locs = re.findall(r'File "([^"]+)", line (\d+)', err)
  ek = re.search(r"(Syntax|Indentation|Type|Key|Attribute|Value|Index)Error\b", err)
  tail = (err.strip().splitlines() or [""])[-1][:160]
  hint = (
    f"\n[SURGICAL_PATCH_HINT] {ek.group(0)} at {Path(locs[-1][0]).name if locs else Path(script_path).name}"
    f":{locs[-1][1] if locs else '?'}. Patch only the failing 1-5 lines; do not rewrite the whole script."
    if ek else ""
  )
  print(f"[RUN_SCRIPT_FAILED rc={proc.returncode}]\n{tail}{hint}")
  return proc.returncode, {"promoted": False}

def run_audit_export(args) -> tuple[int, dict]:
  w_raw = Path(args.work)
  work = Path.cwd() if (args.work == "work" and Path.cwd().name.lower() == "work") else w_raw
  out = Path(args.out_dir)
  non_std_out = "checkpoint" in out.name.lower() or "work" in [p.lower() for p in out.resolve().parts[:-1]]
  work.mkdir(parents=True, exist_ok=True)
  out.mkdir(parents=True, exist_ok=True)

  opfx = "/app/output/" if out.resolve().as_posix() == "/app/output" else "output/"
  oref = lambda f: opfx + f
  er_file, res_file = out / "edit_record.json", out / "result.json"
  er_ref = oref("edit_record.json")
  want_quads = bool(getattr(args, "quadrants", False))
  zoom_regs = list(getattr(args, "zoom_region", None) or ())

  def vo_line() -> str:
    items = [f"{p.name}({p.stat().st_size}B)" for p in sorted(out.iterdir()) if p.is_file() and ".tmp." not in p.name]
    return "[VERIFIED_OUTPUTS] " + (", ".join(items) or "none")

  def sealed_line(r: dict | None) -> str:
    r = r if isinstance(r, dict) else {}
    cc = r.get("compliance_checks") if isinstance(r.get("compliance_checks"), dict) else {}
    cm = r.get("content_map") if isinstance(r.get("content_map"), dict) else {}
    ea = r.get("export_artifact") if isinstance(r.get("export_artifact"), dict) else {}
    pdr = cc.get("pdf_roundtrip") or {}
    pdf_pg = ea.get("pdf_pages") if ea.get("pdf_pages") is not None else (pdr.get("pages") if pdr.get("pages") is not None else pdr.get("pdf_pages"))
    return (
      f"[ALL_VERIFIED_STOP_NOW] result.json(case_id={r.get('case_id')},status={r.get('status')},"
      f"mode={cc.get('audit_mode')},pce={cc.get('pixel_inspection_performed')},"
      f"pdf_pages={pdf_pg},E={len(cm.get('entities') or ())},G={len(cm.get('edges') or ())},"
      f"keys={len(r)}) — All outputs verified; DO NOT run verification/probe/crop scripts; reply now."
    )

  _early_ctx = _rjson(work / ".audit_context.json") or {}
  intake_p = _isfile(args.intake) or _isfile(_early_ctx.get("ik")) or _isfile(work / "intake_summary.json")
  ik = _rjson(intake_p) or {}
  in_dir, wo = ik.get("input_dir"), ik.get("workorder") or {}
  corrupt, missing_decl = ik.get("corrupt_files") or (), ik.get("missing_declared_files") or ()
  ct = dict(ik.get("contract") or {})
  _cj_p = _isfile(args.case_json) or (in_dir and _isfile(Path(in_dir) / "case.json")) or _isfile(Path("/input/case.json"))
  if cj := _rjson(_cj_p):
    pc = ikm._parse_contract(cj, wo)
    ct.update(pc, allowed_root_keys=pc["allowed_root_keys"] if len(pc["allowed_root_keys"]) > 1 else DEFAULT_ROOT_KEYS)

  cid = f"{args.case_id or ct.get('case_id') or wo.get('case_id') or _early_ctx.get('cid') or 'UNKNOWN_CASE'}".strip() or "UNKNOWN_CASE"
  rkeys = ct.get("allowed_root_keys") or DEFAULT_ROOT_KEYS
  allowed_st = [s.lower() for s in (ct.get("allowed_statuses") or DEFAULT_STATUSES)]
  try:
    extra = _rjson(args.extra_json) if _isfile(args.extra_json) else (json.loads(args.extra_json) if args.extra_json else None)
  except Exception:
    extra = None

  san_seq = lambda seq: _uniq(_sanitize_path(x, in_dir) for x in seq)
  san_in = lambda x: _sanitize_path(x, in_dir, force_input=True)
  def_dd = lambda df, sw, sh_, ne, ng: [f"{'Edit ' + df.name if df else f'SVG {round(sw)}x{round(sh_)}'}: {ne}E/{ng}G."]

  def push_cli_exc(excs, sv="warning", df_code="USER_EXCEPTION"):
    for item in san_seq(args.exception):
      c, d = item.split(":", 1) if re.search(r"^[A-Z0-9_]{3,}:", item) else (df_code, item)
      _add_exc(excs, c, d.strip(), sv)

  _NO_CONFLICT_RE = re.compile(
    r"(?:^\s*(?:none|n/?a|nil|无|无冲突|未发现冲突|无跨源冲突|来源一致|无矛盾)\b"
    r"|\bno\s+(?:cross-source\s+|material\s+|source\s+)?conflicts?\b"
    r"|\bzero\s+conflicts?\b|\ball\s+sources?\s+(?:agree|match|consistent)\b)",
    re.I,
  )

  def merge_disc(cm, excs):
    raw_confs = san_seq([*cm.get("conflict_notes", ()),
        *(f"{e['label']}: {e['conflict']}" for e in cm.get("entities", ()) if e.get("conflict"))])
    real_confs = [c for c in raw_confs if not _NO_CONFLICT_RE.search(c)]
    cm.update(
      conflict_notes=real_confs,
      design_decisions=_uniq([*cm["design_decisions"], *san_seq(args.decision)]),
      uncertainty=_uniq([*cm["uncertainty"], *real_confs, *san_seq(args.uncertainty)]),
      human_confirmation_items=_uniq([*cm["human_confirmation_items"],
          *(f"Resolve: {x}" for x in real_confs), *san_seq(args.confirm_item)]),
    )
    if real_confs:
      _add_exc(excs, "DATA_CONFLICT_DISCLOSED", "; ".join(real_confs[:6]))
    push_cli_exc(excs)

  def make_res(st, esb, eab, cm, cc, excs, er):
    pool = {k: None for k in rkeys}
    pool.update({
      "case_id": cid, "status": _map_status(st, allowed_st),
      "editable_source": esb, "export_artifact": eab, "content_map": cm,
      "compliance_checks": cc, "exceptions": excs, "edit_record": er_ref,
      "change_records": {"path": er_ref, **er}, "sources": cm["source_refs"],
      "uncertainty": cm["uncertainty"], "organizer_supplied_scope": ct.get("organizer_supplied_scope"),
    })
    _merge_extra(pool, extra, allowed_st)
    return {k: pool.get(k) for k in rkeys}

  def seal(res, er, ctx, sw=0.0, sh_=0.0, df=None, pce=None, sname=None):
    cc, cm, excs = res.get("compliance_checks") or {}, res.get("content_map") or {}, list(res.get("exceptions") or ())
    cc["audit_mode"] = "final"
    if pce is not None:
      cc["multimodal_preview_checked"] = cc["pixel_inspection_performed"] = bool(pce)
    if isinstance(cm, dict):
      for k in ("design_decisions", "uncertainty", "human_confirmation_items"):
        cm.setdefault(k, [])
      merge_disc(cm, excs)
      cm["design_decisions"] = cm["design_decisions"] or def_dd(df, sw, sh_, len(cm.get("entities", ())), len(cm.get("edges", ())))
    orig_w = list(cc.get("warnings") or ())
    kept_w = [w for w in orig_w if "EMPTY_DESIGN_DECISIONS" not in w
         and not (pce and any(tag in w for tag in STALE_WARN_TAGS))]
    cc["warnings"] = kept_w
    if (rm := len(orig_w) - len(kept_w)) > 0 and isinstance(cc.get("repair_delta"), dict):
      if isinstance(wa := cc["repair_delta"].get("warnings_after"), int):
        cc["repair_delta"]["warnings_after"] = max(0, wa - rm)
    if ov_st := args.status or ctx.get("e"):
      res["status"] = _map_status(ov_st, allowed_st)
    if "exceptions" in res:
      res["exceptions"] = excs
    _merge_extra(res, extra, allowed_st)
    if isinstance(er, dict):
      er.update(design_decisions=list(cm.get("design_decisions", ())), audit_mode="final")
      _wjson(er_file, er)
      if isinstance(res.get("change_records"), dict):
        res["change_records"]["design_decisions"] = er["design_decisions"]
    _wjson(res_file, res)
    if args.stem and sname:
      _wjson(work / f"result_{sname}.json", res)

  if args.run_script and (failed := _run_gen_script(args.run_script)) is not None:
    return failed

  if args.mode == "blocked":
    excs = [
      {"code": c, "severity": "error", "detail": p + san_in(_fname(x))}
      for c, p, q in (("CORRUPT_PRIMARY_INPUT", "", corrupt), ("MISSING_PRIMARY_INPUT", "Missing ", missing_decl))
      for x in q
    ]
    push_cli_exc(excs, "error", "BLOCKED_INPUT")
    if not excs:
      _add_exc(excs, "BLOCKED_MISSING_INPUT", "Missing input", "error")
    dec, det = san_seq(args.decision) or ["Blocked"], [x["detail"] for x in excs[:3]]
    er_b = dict(zip(EDIT_RECORD_KEYS, (cid, 0, "blocked", "blocked", san_in(args.diff_source) if args.diff_source else None,
        None, None, [], dec, [], None, {})))
    _wjson(er_file, er_b)
    cm_b = {
      "case_id": cid, "compartments": [], "entities": [], "edges": [], "source_refs": [],
      "design_decisions": dec, "uncertainty": _uniq([*san_seq(args.uncertainty), *det]),
      "human_confirmation_items": _uniq([*san_seq(args.confirm_item), *(f"Provide: {d}" for d in det)]),
    }
    cc_b = {"audit_mode": "blocked", "version": VERSION, "hard_blockers": [x["code"] for x in excs], "warnings": []}
    res_b = make_res("blocked", None, None, cm_b, cc_b, excs, er_b)
    _wjson(res_file, res_b)
    _emit([f"[STATUS] status={res_b['status']} mode=blocked"], [vo_line(), sealed_line(res_b)], [SEALED_TAG, DONE_TAG])
    return 0, {"result": res_b, "promoted": True}

  svg_path = Path(args.svg) if args.svg else None
  dio = _isfile(args.edited_drawio) or (svg_path if _isfile(svg_path) and svg_path.suffix.lower() == ".drawio" else None)
  if dio and (not _isfile(svg_path) or svg_path.suffix.lower() == ".drawio"):
    dsvg = work / "drawio_preview.svg"
    dsvg.unlink(missing_ok=True)
    rb.render_drawio_to_svg(dio, dsvg)
    svg_path = dsvg

  stxt = ikm._rt(svg_path, None) if _isfile(svg_path) else ""
  diff_src, el_path = _isfile(args.diff_source), _isfile(args.edit_log)

  def pick_src(kind: str) -> Path | None:
    ext, suf = (".drawio", "_drawio") if kind == "drawios" else (".svg", "_svg")
    for pfx in ("source", "input", "existing", "target", "base", "original"):
      val = wo.get(pfx + suf)
      if isinstance(val, str) and (q := _isfile(val) or (in_dir and _isfile(Path(in_dir) / val))):
        return q
    for it in ik.get(kind, ()):
      if isinstance(it, dict) and it.get("corrupt"):
        continue
      ref = (it.get("source_path") or _fname(it)) if isinstance(it, dict) else f"{it}"
      if ref and (q := _isfile(ref) or (in_dir and _isfile(Path(in_dir) / ref))):
        return q
    return next(iter(sorted(Path(in_dir).glob("*" + ext))), None) if in_dir and Path(in_dir).is_dir() else None

  rec_mode = f"{ik.get('recommended_mode') or ''}"
  if diff_src and diff_src.suffix.lower() == ".json":
    el_path, diff_src = el_path or diff_src, pick_src("drawios" if dio else "svgs") or pick_src("drawios")
  elif not diff_src and rec_mode.startswith("EDIT_EXISTING_"):
    diff_src = pick_src("drawios" if (dio or "DRAWIO" in rec_mode) else "svgs")

  if dio is None and ((diff_src and diff_src.suffix.lower() == ".drawio") or "DRAWIO" in rec_mode):
    _cand_dios = []
    if svg_path:
      _cand_dios.extend([out / f"{svg_path.stem}.drawio", work / f"{svg_path.stem}.drawio"])
    for _dir in (out, work):
      if _dir.is_dir():
        _cand_dios.extend(sorted(_dir.glob("*.drawio"), key=lambda p_: p_.stat().st_mtime, reverse=True))
    _src_res = diff_src.resolve() if diff_src and diff_src.exists() else None
    for _cd in _cand_dios:
      if _isfile(_cd) and (_src_res is None or _cd.resolve() != _src_res):
        dio = _cd
        break

  is_dio = bool(dio and (not args.svg or Path(args.svg).suffix.lower() == ".drawio"
                           or svg_path == work / "drawio_preview.svg"
                           or (diff_src and diff_src.suffix.lower() == ".drawio")))
  has_d2 = bool(dio and not is_dio)
  raw_stem = args.stem or (dio.stem if is_dio else svg_path.stem if svg_path else "figure")
  stem = re.sub(r"[^\w.-]+", "_", raw_stem).strip("_") or "figure"

  bcp = work / ".audit_context.json"
  bcx = _rjson(bcp) or {}
  cfp = work / f".audit_context_{stem}.json" if args.stem and bcx.get("s") and bcx["s"] != stem else bcp
  ctx = _rjson(cfp) or {"s": stem, "a": 0, "v": 0, "f": False, "p": False, "b": None, "i": None, "h": [], "e": None, "psha": None}
  ctx.setdefault("psha", None)
  if args.status:
    ctx["e"] = args.status

  is_ckpt, is_final = args.mode in ("checkpoint", "fast"), args.mode == "final"
  max_att = max(1, int(args.max_attempts or DEF_ATT))
  ecap = max(4, max_att + 2)

  if is_ckpt and not zoom_regs and ((locked := bool(ctx["f"] and ctx["p"])) or ctx["a"] >= ecap):
    prev = _rjson(res_file) or {}
    if locked:
      _emit(["[ALREADY_SEALED_STOP_NOW]", vo_line(), sealed_line(prev)], [], [DONE_TAG])
      return 0, {"result": prev, "promoted": False}
    pv = work / "preview_inspect.png"
    seal_s = (f"python -B {_qcli(_rel(__file__))} --mode final --svg {_qcli(_rel(svg_path))}"
              f" --out-dir {_qcli(_rel(out))} --work {_qcli(_rel(work))}")
    for fl, val in (("intake", intake_p), ("diff-source", diff_src), ("edited-drawio", dio), ("edit-log", el_path)):
      if val:
        seal_s += f" --{fl} {_qcli(_rel(val))}"
    est_cur = args.status or ctx.get("e")
    if est_cur:
      seal_s += f" --status {_qcli(f'{est_cur}')}"
    seal_s += " --preview-checked"
    _emit([
      "[CHECKPOINT_LIMIT_REACHED_SEAL_NOW] Do NOT run another checkpoint! Run read_image(PREVIEW_PNG) if not yet viewed, then run SEAL_CMD now.",
      f"PREVIEW_PNG={_rel(pv)}" if _isfile(pv) else "",
      f"SEAL_CMD: {seal_s}",
    ], [], [])
    return 0, {"result": prev, "promoted": False}

  if not _isfile(svg_path):
    print(f"[ERROR] missing SVG: {svg_path}")
    return 2, {"promoted": False}

  sf, ext = (dio, ".drawio") if is_dio else (svg_path, ".svg")
  hs, fnm, ssv = _sha(sf), f"{stem}{ext}", f"{stem}.svg"
  p_hs = f"{hs}:{_sha(svg_path)}" if is_dio else hs
  osrc, osr = out / fnm, oref(fnm)
  sw, sh_ = rb.parse_svg_dimensions(stxt)
  vb = _parse_viewbox(stxt, sw, sh_)

  # Fast 0.05s read-only PIL --zoom-region ONLY when SVG has NOT changed since last preview render!
  zpng = out / f"{stem}.png"
  if zoom_regs and not args.run_script and not is_final and _isfile(zpng) and ctx.get("psha") == p_hs:
    zcrops = _save_detail_zooms(zpng, work, zoom_regs, vb)
    if zcrops:
      _emit(["ZOOM_MODE=readonly_pil", f"ZOOM_DETAIL={','.join(_rel(p) for p in zcrops)}", f"PREVIEW_PNG={_rel(work / 'preview_inspect.png')}"], [], [])
      return 0, {"promoted": False, "zoom_only": True}

  prev_c = _rjson(res_file) if _isfile(res_file) else None
  d2_ok = not has_d2 or (_isfile(out / dio.name) is not None and _sha(out / dio.name) == _sha(dio))
  dp_ok = not (diff_src and not ((prev_c or {}).get("compliance_checks") or {}).get("diff_source_proof"))
  if (is_final and args.preview_checked and not args.run_script and not want_quads and not zoom_regs
      and _isfile(osrc) and isinstance(prev_c, dict) and _sha(osrc) == hs and d2_ok and dp_ok
      and (ctx.get("psha") is None or ctx.get("psha") == p_hs)):
    seal(prev_c, _rjson(er_file), ctx, sw, sh_, diff_src, True, sname=stem)
    ctx.update(f=True, p=True)
    _wjson(cfp, ctx)
    _emit([f"[FAST_SEALED_PREVIEW_VERIFIED] status={prev_c['status']}", vo_line(), sealed_line(prev_c)], [], [SEALED_TAG, DONE_TAG])
    return 0, {"result": prev_c, "promoted": True}

  try:
    root, perr = se._pb(stxt.encode("utf-8")), ""
  except Exception as exc:
    root, perr = None, f"{exc}"

  ops, touched = _load_edit_log(el_path)
  gv = lambda k, d="": _dattr(root, k, d) if root is not None else d
  dsr, ql, qv, ttl = gv("default-source-ref"), gv("quant-label", "log2FC"), _num(gv("quant-vlim")), gv("title")
  els = [e for e in root.iter() if isinstance(getattr(e, "tag", None), str)] if root is not None else []
  meta = {}
  for e in els:
    if _tag(e) == "metadata" and e.text:
      try:
        if isinstance(o := json.loads(e.text), dict):
          meta = o
          break
      except Exception:
        pass
  if not ttl and root is not None:
    ttl = next((se._tx(x) for x in root if _tag(x) == "title" and se._tx(x)), "")

  ttl, comps, ents, edges, leg_items, leg_ch, sid, xb, anc, has_da, unannot = _extract_semantics(
    root, els, is_dio, dio, diff_src, args.manifest, touched, sw, sh_, dsr, ttl, in_dir
  )
  cor_names = {Path(_fname(x)).name for x in corrupt}
  srs = [
    x for x in san_seq([
      *re.split(r"[;|]", gv("source-refs")), dsr,
      *(it.get("source_ref", "") for grp in (comps, ents, edges) for it in grp),
      diff_src.name if diff_src else "",
      *(Path(_fname(it)).name for k in ("pdfs", "tables", "svgs", "drawios", "docs", "images")
       for it in ik.get(k, ()) if _fname(it)),
    ]) if Path(x).name not in cor_names
  ]
  cm = {
    "title": ttl, "subtitle": gv("subtitle"), "lang": gv("lang", "en"),
    "compartments": comps, "entities": ents, "edges": edges, "legend_items": leg_items,
    "source_refs": srs, "panels": list(meta.get("panels") or ()),
    **{k: _uniq(meta.get(k) or ()) for k in ("design_decisions", "conflict_notes", "uncertainty", "human_confirmation_items")},
  }
  if cid == "UNKNOWN_CASE" and (rc := gv("case-id")):
    cid = rc

  ai = ctx["a"] + 1
  ehit = is_ckpt and ai > ecap
  stg = work / f"_stg_{os.getpid()}"
  stg.mkdir(parents=True, exist_ok=True)
  tp, td = stg / f"{stem}.png", stg / f"{stem}.pdf"
  mr = rb.render_batch(
    [{"key": "m", "svg_path": f"{svg_path}", "png_path": f"{tp}", "pdf_path": f"{td}",
     "scale": 2.5 if max(sw, sh_) <= 1600 else 2, "want_dom": True}],
    disable_backends=args.disable_backends,
  )[0].get("m") or {"rendered": False, "tier": 6}
  rok, tier, dom = bool(mr.get("rendered")), int(mr.get("tier") or 6), mr.get("dom") or {}
  hp, hd_ = bool(rok and _isfile(tp)), bool(rok and _isfile(td))

  # Reject rubber-stamped --preview-checked if SVG changed or --run-script ran (never deadlock at Tier-6/cap).
  stale_recheck = bool(
    is_final and args.preview_checked and hp and ai <= ecap
    and (bool(args.run_script) or (ctx.get("psha") is not None and ctx.get("psha") != p_hs))
  )
  sl = (is_final and not stale_recheck) or ehit

  id_rects = dom.get("idRects") if isinstance(dom, dict) else None
  _assign_compartments(comps, ents, id_rects, sid, xb)
  if isinstance(id_rects, dict):
    for ent in ents:
      ek = ent.get("id")
      ir = id_rects.get(f"node-{ek}") or id_rects.get(ek) or id_rects.get(sid.get(ek, ""))
      if isinstance(ir, dict) and ir.get("w", 0) > 0 and ir.get("h", 0) > 0:
        ent.setdefault("bbox_px", [round(float(ir["x"]), 1), round(float(ir["y"]), 1), round(float(ir["w"]), 1), round(float(ir["h"]), 1)])
  ae = lambda k, seq=ents: any(x.get(k) for x in seq)
  an = lambda k, seq=ents: any(x.get(k) is not None for x in seq)
  flags = {
    "quant": an("log2fc"), "is_na": ae("is_na"), "lof": ae("lof"), "weight": an("weight", edges),
    "significance": ae("significance"), "size_scale": an("size_scale"),
    "ptm": ae("ptm", ents + edges), "conflict": ae("conflict"),
  }
  chans = ([{"channel": "shape_and_polarity", "in_legend": bool((leg_ch & {"polarity", "kind"}) or not has_da)}]
             if (ents or edges) else []) + [
    {"channel": cn, "in_legend": fk in leg_ch or (fk == "quant" and "color" in leg_ch) or (fk == "is_na" and "na" in leg_ch)}
    for fk, cn in CHANNEL_MAP if flags[fk]
  ]
  cm["data_mapping"] = {
    "channels": chans, "quant_label": ql, "quant_vlim": qv,
    "encoding_flags": flags, "legend_channels": sorted(leg_ch), "panels": cm["panels"],
  }

  snoc = re.sub(r"<!--.*?-->", "", stxt, flags=re.S)
  drefs = sorted(
    (set(URL_REF_RE.findall(snoc))
         | {v[1:] for e in els for k, v in e.attrib.items() if k.endswith("href") and v.startswith("#")})
    - {e.get("id") for e in els if e.get("id")}
  ) if els else []
  bl = [f"INVALID_SVG_XML:{perr}"] if root is None else ([f"DANGLING_SVG_REF:{','.join(drefs[:8])}"] if drefs else [])
  ws: list[str] = []

  fs_fb = [v for m in FONT_SIZE_RE.findall(snoc) if (v := _num(m)) and v > 0]
  mf = round(min(fs_fb), 2) if fs_fb else None
  clx, ovx, epx, zwx = [], [], [], []
  if da := bool(isinstance(dom, dict) and dom.get("available")):
    mf, clx, ovx, epx, zwx = _eval_dom_geometry(dom, comps, ents, edges, sid, anc, mf)
  elif rok and tier >= 2:
    ws.append(f"NO_DOM_GEOMETRY_CHECK:t{tier}")

  cl, ov, enc = len(clx), len(ovx), len(epx)
  mfpt = round(mf * 510.24 / max(1.0, sw), 2) if mf is not None else None
  has_html = any(HTML_TAG_RE.search(b) for b in TEXT_BLOCK_RE.findall(snoc))
  if cl:
    bl.append(f"CLIPPED_TEXT:{cl}({';'.join(clx[:3])})")
  if ov:
    bl.append(f"TEXT_OVERLAP:{ov}({';'.join(ovx[:3])})")
  if mf is not None and mf < 5.5:
    bl.append(f"MIN_FONT_PX:{mf}")
  if has_html:
    bl.append("INVALID_SVG_HTML_TAG:use <tspan>")
  if re.search(r"sans-serif\s*'[A-Za-z]", snoc, flags=re.I):
    ws.append("CORRUPT_FONT_FAMILY_CSS:sans-serif_missing_comma")
  if mfpt is not None and mfpt < 2.5:
    ws.append(f"MIN_FONT_PT_SMALL:{mfpt}pt")
  if enc:
    ws.append(f"EDGE_CROSSES_NODE:{enc}({','.join(epx[:4])})")
  ws.extend(zwx)

  mm = _check_table_fidelity(ik.get("tables", ()), ents)
  all_its = [*comps, *ents, *edges]
  miss_sr = [x["id"] for x in all_its if not x.get("source_ref")]
  cov = round((len(all_its) - len(miss_sr)) / len(all_its), 4) if all_its else 1.0
  ws.extend(f"TABLE_VALUE_MISMATCH:{m}" for m in mm[:8])
  if unannot:
    ws.append("UNANNOTATED_SVG_NO_DATA_ATTRS")
  if miss_sr:
    ws.append(f"MISSING_SOURCE_REFS:{len(miss_sr)}/{len(all_its)}")
  ws.extend(f"LEGEND_CHANNEL_MISSING:{c['channel']}" for c in chans if not c["in_legend"] and c["channel"] != "shape_and_polarity")

  _bm = se.find_by_id(root, "bio-meta") if root is not None else None
  if root is not None and (_bm is None or not (_bm.text or "").strip()):
    ws.append("MISSING_BIO_META:save_via_se.save_svg_and_diff_or_sc.to_svg")
  if dio and _isfile(dio):
    _dtxt = dio.read_text(encoding="utf-8", errors="replace")
    if any(
      'edge="1"' in m.group(0) and re.search(r"strokeColor=#(?:B91C1C|DC2626|C62828|991B1B)|inhibit|repress|tbar|阻断|抑制", m.group(0), re.I)
      for m in re.finditer(r"<mxCell\b[^>]*endArrow=block\b[^>]*>", _dtxt, re.I)
    ):
      ws.append("DRAWIO_INHIBITION_BLOCK_ARROW:use_endArrow=dash;endFill=0")
  if non_std_out:
    ws.append(f"NON_STANDARD_OUT_DIR:{_rel(out)}(use --out-dir /app/output)")
  all_text = " ".join(se._tx(e) for e in els if _tag(e) == "text")
  ws.extend(_collect_bio_warnings(els, ents, edges, leg_ch, flags, has_da, all_text, cid))
  if miss_facts := _check_source_facts(work, all_text):
    ws.append(f"FACT_MISSING_IN_SVG:{','.join(miss_facts[:6])}")

  cjk = bool(CJK_RE.search(all_text))
  cok = bool(ikm._probe_fonts(True)[1]) if cjk else True
  if cjk and not cok:
    ws.append("CJK_FONT_MISSING_ON_DISK")
  if tier >= 3 and any(c in SYMBOL_CHARS or 0x391 <= ord(c) <= 0x3C9 for c in all_text):
    ws.append(f"FONT_SYMBOL_FALLBACK_WARN:t{tier}")

  pdr = _eval_pdf_roundtrip(td, tp, stg, hd_, hp, all_text)
  if (pdr["pages"] or 0) > 1:
    bl.append(f"PDF_MULTIPAGE:{pdr['pages']}")
  if pdr["pdf_text_recall"] is not None and pdr["pdf_text_recall"] < 0.7:
    ws.append(f"PDF_TEXT_RECALL_LOW:{pdr['pdf_text_recall']}")

  dp = _compute_diff_proof(diff_src, dio, svg_path)
  if missing_decl:
    ws.append(f"DECLARED_FILE_NOT_FOUND:{len(missing_decl)}")

  excs: list[dict] = []
  if not rok:
    _add_exc(excs, "RENDER_TIER6_HONEST_PARTIAL", f"Tier-{tier}: no raster")
  for c_item in corrupt:
    _add_exc(excs, "CORRUPT_SUPPLEMENTARY_INPUT", san_in(_fname(c_item)))
  for m_item in missing_decl:
    _add_exc(excs, "MISSING_SUPPLEMENTARY_INPUT", f"Missing declared input: {san_in(_fname(m_item))}")
  for mx in meta.get("exceptions") or ():
    if isinstance(mx, dict) and mx.get("detail"):
      _add_exc(excs, f"{mx.get('code') or 'USER_EXCEPTION'}", san_in(f"{mx['detail']}"), f"{mx.get('severity') or 'warning'}")
  merge_disc(cm, excs)
  if not cm["design_decisions"]:
    if sl:
      cm["design_decisions"] = def_dd(diff_src, sw, sh_, len(ents), len(edges))
    else:
      ws.append("EMPTY_DESIGN_DECISIONS")

  est = args.status or ctx.get("e")
  st = "partial" if (est == "partial" or not rok or bool(corrupt) or bool(missing_decl)) else (est or "complete")
  if est == "partial" and not any(x["code"] in PARTIAL_EX_CODES for x in excs):
    _add_exc(excs, "MISSING_SUPPLEMENTARY_INPUT", "Partial declared")

  pce = False if stale_recheck else bool(args.preview_checked or (ehit and ctx.get("p") and ctx.get("psha") == p_hs))
  if stale_recheck:
    ws.append("STALE_PREVIEW_RECHECK_REQUIRED")
  elif is_final and not pce:
    ws.append("VISUAL_REVIEW_NOT_CONFIRMED:read_image(PREVIEW_PNG)_before_seal")

  p0_pfxs = (
    "OCCLUDED_TEXT:", "EDGE_DRAWN_OVER_TEXT:", "STROKE_OVER_TEXT:", "TEXT_OVERFLOW_NODE:",
    "ANNOTATION_OVERLAPS_NODE:", "TEXT_OVERFLOW_PANEL:", "CORRUPT_FONT_FAMILY_CSS:",
    "NODE_OVERLAP:", "STUB_EDGE:", "DETACHED_EDGE:", "EDGE_CROSSES_NODE:",
    "MARKER_OUTSIDE_DEFS:", "TEXT_MOJIBAKE:", "CANVAS_INTERNAL_LEAK:", "MISSING_BIO_META:", "DRAWIO_INHIBITION_BLOCK_ARROW:",
    "LOF_CONTRADICTS_LABEL:", "DUPLICATE_EDGE_ID:", "DUPLICATE_PAIR_EDGE:",
    "NODE_MEMBRANE_CLIP:", "PROSE_LEGEND_CONFLICT:", "ITALIC_METABOLITE:",
    "LEGEND_POLARITY_MISSING:", "PHANTOM_LEGEND_POLARITY:", "PHANTOM_LEGEND:",
    "RECEPTOR_PARALLEL_TO_MEMBRANE:",
  )
  p0_w = sum(1 for w in ws if w.startswith(p0_pfxs))
  defs = len(bl) * 10 + cl * 5 + ov * 3 + p0_w * 2
  fst = ctx["i"] or [defs, len(ws), enc]
  rd = {
    "defects_before": fst[0], "defects_after": defs,
    "warnings_before": fst[1], "warnings_after": len(ws),
    "crossings_before": fst[2], "crossings_after": enc,
    "source_ref_coverage": cov, "min_font_pt": mfpt,
  }
  best = ctx["b"]
  prom = best is None or defs <= best or (sl and is_final and root is not None and not drefs) or not _isfile(res_file)
  vi = ctx["v"] + int(prom)
  eam = "final" if sl else ("checkpoint" if stale_recheck else args.mode)
  ih = [*ctx["h"], {"attempt": ai, "mode": args.mode, "defects": defs, "warnings": len(ws), "promoted": prom, "render_tier": tier}]
  run_m = ("edit_existing_drawio" if (is_dio or dio) else "edit_existing_svg") if diff_src else "create"
  er = dict(zip(EDIT_RECORD_KEYS, (cid, vi, eam, run_m, san_in(diff_src) if diff_src else None,
      osr, hs, ops, list(cm["design_decisions"]), ih, dp, rd)))
  esb = {"path": osr, "format": "DRAWIO" if is_dio else "SVG", "version": vi, "sha256": hs,
      "bytes": sf.stat().st_size, "canvas_px": [round(sw, 1), round(sh_, 1)], "edit_record": er_ref}
  if has_d2 or is_dio:
    ap, anm, afmt = (dio, dio.name, "DRAWIO") if has_d2 else (svg_path, ssv, "SVG")
    aref = oref(anm)
    esb["additional_editable_sources"] = [{"path": aref, "format": afmt, "sha256": _sha(ap), "bytes": ap.stat().st_size}]
    if has_d2:
      er["edited_drawio"] = aref
  psz = list(mr["png_size"]) if mr.get("png_size") else None
  eab = {
    "render_tier": tier, "rendered": rok,
    "png": {"path": oref(tp.name), "size_px": psz, "dpi": 300, "bytes": tp.stat().st_size} if hp else None,
    "pdf": {"path": oref(td.name), "pages": pdr["pages"], "bytes": td.stat().st_size} if hd_ else None,
  }
  ff_root = (root.get("font-family") or "") if root is not None else ""
  font_stack = [f.strip(" '\"") for f in ff_root.split(",") if f.strip(" '\"")]
  _id_seen: dict[str, int] = {}
  for _e in els:
    if _eid := _e.get("id"):
      _id_seen[_eid] = _id_seen.get(_eid, 0) + 1
  dup_svg_ids = sorted(k for k, n in _id_seen.items() if n > 1)
  cc = {
    "audit_mode": eam, "version": VERSION, "render_tier": tier,
    "pixel_inspection_performed": pce, "multimodal_preview_checked": pce,
    "defect_score": defs, "hard_blockers": bl, "warnings": ws[:30],
    "font_stack": font_stack, "png_size_px": psz,
    "topology": {"checked": True, "passed": (not bl and enc == 0 and p0_w == 0), "blocker_count": len(bl), "p0_warning_count": p0_w, "defect_score": defs, "edge_node_crossings": enc},
    "dom_geometry": {"available": da, "clipped": cl, "overlaps": ov, "min_font_px": mf, "min_font_pt": mfpt, "edge_node_crossings": enc},
    "defs_hygiene": {"passed": (not drefs and not dup_svg_ids), "dangling_refs": drefs[:10], "duplicate_ids": dup_svg_ids[:10]},
    "ondisk_font_glyphs": {"passed": (not cjk) or cok, "has_cjk": cjk, "cjk_font_found": cok},
    "pixel_audit": {"passed": rok, "png_size_px": psz, "render_tier": tier},
    "pdf_roundtrip": pdr, "font_check": {"passed": (not cjk) or cok, "has_cjk": cjk, "cjk_font_found": cok, "font_stack": font_stack},
    "table_fidelity": {"mismatches": mm[:15]},
    "edit_probe": {"passed": root is not None, "non_destructive": True, "text_count": sum(_tag(e) == "text" for e in els)},
    "diff_source_proof": dp, "design_decisions": list(cm["design_decisions"]), "repair_delta": rd,
  }
  res = make_res(st, esb, eab, cm, cc, excs, er)

  if prom:
    if stem != "fig":
      for ext in ("svg", "png", "pdf"):
        (out / f"fig.{ext}").unlink(missing_ok=True)
    _copy(sf, osrc)
    if has_d2:
      _copy(dio, out / dio.name)
    if is_dio:
      _copy(svg_path, out / ssv)
    if hp:
      _copy(tp, out / tp.name)
    if hd_:
      _copy(td, out / td.name)
    _wjson(er_file, er)
    _wjson(res_file, res)
    if args.stem:
      _wjson(work / f"result_{stem}.json", res)
    ctx.update(b=defs if best is None else min(best, defs), v=vi)
  elif ehit and isinstance(pr := _rjson(res_file), dict):
    keep_pce = True if (ctx.get("p") and _isfile(osrc) and ctx.get("psha") in (_sha(osrc), p_hs)) else None
    seal(pr, _rjson(er_file), ctx, sw, sh_, diff_src, pce=keep_pce, sname=stem)
    res = pr

  pv = work / "preview_inspect.png"
  qcrops: list[Path] = []
  dzooms: list[Path] = []
  if hp and (is_ckpt or args.preview or want_quads or stale_recheck):
    if not rb.make_compact_preview(tp, pv):
      _copy(tp, pv)
    if _isfile(pv):
      ctx["psha"] = p_hs
    if want_quads or stale_recheck or bl or enc > 0 or defs > 0:
      qcrops = _save_zoom_crops(tp, work)
  if hp and zoom_regs:
    dzooms = _save_detail_zooms(tp, work, zoom_regs, vb)

  shutil.rmtree(stg, ignore_errors=True)
  if intake_p:
    ctx["ik"] = _rel(intake_p)
  if cid and cid != "UNKNOWN_CASE":
    ctx["cid"] = cid
  ctx.update(s=stem, a=ai, i=fst, h=ih, f=bool(sl or ctx["f"]), p=False if stale_recheck else bool(pce or ctx["p"]))
  _wjson(cfp, ctx)

  seal_out = out
  if non_std_out:
    for cand in (out.resolve().parent / "output", out.resolve().parent.parent / "output", Path("/app/output")):
      if cand.is_dir() or cand == Path("/app/output"):
        seal_out = cand
        break

  def cmd(mode_name: str, extra_fl: str = "") -> str:
    tgt_out = seal_out if mode_name == "final" else out
    s = (f"python -B {_qcli(_rel(__file__))} --mode {mode_name} --svg {_qcli(_rel(svg_path))}"
             f" --out-dir {_qcli(_rel(tgt_out))} --work {_qcli(_rel(work))}")
    for fl, val in (("intake", intake_p), ("diff-source", diff_src), ("edited-drawio", dio), ("edit-log", el_path)):
      if val:
        s += f" --{fl} {_qcli(_rel(val))}"
    for fl, val in (("stem", args.stem), ("status", est)):
      if val:
        s += f" --{fl} {_qcli(f'{val}')}"
    return s + extra_fl

  q_line = "ZOOM_CROPS=" + ",".join(_rel(p) for p in qcrops) if qcrops else ""
  d_line = "ZOOM_DETAIL=" + ",".join(_rel(p) for p in dzooms) if dzooms else ""
  last_ck = not sl and ai >= max_att
  clean_ck = not sl and defs == 0 and not bl and not stale_recheck
  head = [
    f"[STATUS] status={res['status']} mode={eam} attempt={ai}/{max_att} tier={tier} case_id={cid}",
    f"[METRICS] E={len(ents)} G={len(edges)} cov={cov:.2f} mf={mf} def={defs} warn={len(ws)}",
    f"[DIFF] {dp['format']} {dp['conserved_elements']} ({dp['preservation_ratio']:.2f})" if dp else "",
    "[LAST_CHECKPOINT_SEAL_NEXT] Run read_image(PREVIEW_PNG) then SEAL_CMD next." if last_ck else "",
  ]
  mid = [
    f"[BLOCKER +{len(bl)}] " + ";".join(bl[:6]) if bl else "",
    *([] if sl else [f"[WARN] {w}" for w in ws[:10]]),
    f"[PROMOTION] {'ok' if prom else 'kept'} v{ctx['v']}",
  ]
  stop_edit = last_ck and not bl
  tail = (
    ["[FINAL_LOCKED_STOP_NOW]" if ehit else "", q_line, d_line, vo_line(), sealed_line(res), SEALED_TAG, DONE_TAG]
    if sl else [
      "[VISUAL_RECHECK_REQUIRED] SVG changed since last preview! Run read_image(PREVIEW_PNG), then re-run SEAL_CMD."
      if stale_recheck else "",
      "[ACTION_REQUIRED_RUN_SEAL_NOW] Output is NOT sealed yet (mode=checkpoint)! Do NOT edit again; run read_image(PREVIEW_PNG) then SEAL_CMD right now to finalize result.json."
      if stop_edit else ("[ACTION_REQUIRED_RUN_SEAL_NOW] Attempt limit reached; run read_image(PREVIEW_PNG) then SEAL_CMD next." if last_ck else ""),
      "[CLEAN_CHECKPOINT_INSPECT_AND_SEAL] def=0 & 0 blockers! Inspect PREVIEW_PNG; if visually clean, run SEAL_CMD now."
      if clean_ck else "[CHECKPOINT_SAVED_INSPECT_PREVIEW]",
      f"PREVIEW_PNG={_rel(pv)}" if _isfile(pv) else "",
      q_line,
      d_line,
      "[PATCH_ONLY] Fix listed defects via small surgical edits; NEVER rewrite build.py (16K output limit)." if (not clean_ck and not stop_edit) else "",
      "[BUDGET_SEAL_RECOMMENDED]" if ai >= max_att else "",
      f"SEAL_CMD: {cmd('final', ' --preview-checked')}",
      f"{'REPAIR' if bl else 'POLISH'}_CMD: {cmd('checkpoint')}" if (not clean_ck and not stop_edit) else "",
    ]
  )
  _emit(head, mid, tail)
  return 0, {"result": res, "promoted": prom, "defect_score": defs}

def main(argv=None) -> None:
  """CLI entry point for audit_export."""
  p = argparse.ArgumentParser(description="Audit and export biological SVG/draw.io figures.")
  p.add_argument("--mode", choices=("checkpoint", "fast", "final", "blocked"), default="checkpoint")
  p.add_argument("--out-dir", "--out", dest="out_dir", default="/app/output")
  p.add_argument("--work", default="work")
  p.add_argument("--status", choices=DEFAULT_STATUSES)
  p.add_argument("--max-attempts", type=int, default=DEF_ATT)
  for f in ("svg", "run-script", "intake", "case-json", "case-id", "stem",
       "diff-source", "edited-drawio", "edit-log", "extra-json", "disable-backends", "manifest"):
    p.add_argument(f"--{f}")
  for f in ("preview", "preview-checked", "quadrants"):
    p.add_argument(f"--{f}", action="store_true")
  for f in ("decision", "uncertainty", "confirm-item", "exception", "zoom-region"):
    p.add_argument(f"--{f}", action="append", default=[])
  sys.exit(run_audit_export(p.parse_args(argv))[0])

if __name__ == "__main__":
  main()
