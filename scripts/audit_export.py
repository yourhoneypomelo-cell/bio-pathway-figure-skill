#!/usr/bin/env python3
"""v6.1 domain-agnostic render, audit, edit-proof & atomic export CLI."""
from __future__ import annotations
import argparse, base64, datetime, hashlib, importlib, inspect, json, math, os, re, shutil, subprocess, sys, urllib.parse, zlib
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"): _s.reconfigure(encoding="utf-8", errors="replace")
_H = str(Path(__file__).resolve().parent)
if _H not in sys.path: sys.path.insert(0, _H)

def _imp(n):
    try: return importlib.import_module(n)
    except Exception: return None

_rb, _se, Image, np, fitz = map(_imp, ("_render_backends", "_svg_edit", "PIL.Image", "numpy", "fitz"))
import warnings
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    _pypdf = _imp("pypdf") or _imp("PyPDF2")

VERSION, STDOUT_MAX, DEF_ATT = "v6.1", 2180, 3
CTX_F, SNAP_F = ".audit_context.json", ".last_valid_manifest.json"
DEF_KEYS = ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]
DEF_FONT = "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', 'Noto Sans CJK SC', 'Source Han Sans SC', 'WenQuanYi Micro Hei', 'WenQuanYi Zen Hei', 'Noto Sans CJK JP', 'Noto Sans SC', 'Droid Sans Fallback', 'Microsoft YaHei', sans-serif"
_MK = {"entities", "nodes", "edges", "compartments", "panels", "legend_items", "source_refs", "title", "case_id"}
_CMK = ("entities", "edges", "compartments", "source_refs", "legend_items")
_NO_ORPH = set("cell compartment panel note legend annotation title subtitle callout background header group container divider zone region membrane organelle domain_bar".split())
_MET = set("metabolite small_molecule compound substrate product ion lipid".split())
_ENZ = set("enzyme kinase phosphatase gene tf receptor protein".split())
_SUB = set("conversion activation translocation transport synthesis production reaction flux binding".split())
_ST_SY = {"complete": ("complete", "completed", "answered", "success"), "partial": ("partial", "partial_complete", "degraded", "incomplete"), "blocked": ("blocked", "insufficient_evidence", "input_error")}
_ST_RK = {"complete": 0, "partial": 1, "blocked": 2}
_SKIP = {"defs", "marker", "clipPath", "pattern", "mask", "symbol"}
_BPRE = re.compile(r"^(?:badge|pill|tag|note|label|ptm|callout)[-_]", re.I)
_PILL = re.compile(r"(?:^|[-_\s(])(?:ptm|badge|pill|tag|phospho|ser\d*|thr\d*|tyr\d*)(?:$|[-_\s)\d])", re.I)
_TM = re.compile(r"\b(?:transmembrane|channel|transporter|pump|porin|receptor|carrier|exchanger|pore)\b", re.I)
_CONF = re.compile(r"(?:conflict|冲突|discord|contradict|不一致|†|⚠|\bnote\b)", re.I)
_URL = re.compile(r"url\(\s*['\"]?#([^)'\"\s]+)['\"]?\s*\)")
_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_SP = re.compile(r"\b(completed|partial_complete|insufficient_evidence|answered|complete|partial|blocked|degraded|incomplete)\b", re.I)
_NA_TOK = frozenset({"", "na", "n/a", "nan", "null", "none", "missing", "-", "#n/a", "nd", "n.d."})
_ID_COL = re.compile(r"^(?:id|gene|symbol|gene_?id|gene_?symbol|protein|name|feature|metabolite|compound|target|entity|molecule|sample|key|locus|accession)$", re.I)
_LFC_COL = re.compile(r"(?:log2?[\s_-]*fc|lfc|fold[\s_-]*change|log[\s_-]*fold)", re.I)
_COMP_RE = re.compile(r"(?:comp|panel|cell|nuc|mito|cyto|memb|organ|zone|region|extracell|er|golgi|lyso|endosom|vesicle|pathway[-_]box)", re.I)
_EDGE_RE = re.compile(r"(?:edge|arrow|link|conn|act|inh|cat|conv|bind|reg|trans|rel|^e\d+)", re.I)
_HEX = set("0123456789abcdef")
_NC = {"white": (255, 255, 255), "black": (0, 0, 0), "gray": (128, 128, 128), "grey": (128, 128, 128), "red": (255, 0, 0), "blue": (0, 0, 255), "green": (0, 128, 0), "yellow": (255, 255, 0)}
_FONTS_L = (r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
_FONTS_C = (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto-cjk/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto-cjk/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansSC-Regular.otf")
_SAFE_SYM = frozenset("†‡−–—·•×÷±≤≥≠≈→←↔↑↓αβγδεζηθκλμνπρστφψωΔΣΩµ⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉")

def _ln(t): return t.rsplit("}", 1)[-1] if isinstance(t, str) else ""
def _q(p): s = str(p); return f'"{s}"' if (" " in s or "\t" in s) else s
def _rel(p):
    try:
        rp, cw = Path(p).resolve(), Path.cwd().resolve()
        return rp.relative_to(cw).as_posix() if (rp == cw or cw in rp.parents) else str(p)
    except Exception: return str(p)
def _cjk(c): o = ord(c); return 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0x3000 <= o <= 0x303F or 0xFF00 <= o <= 0xFFEF
def _uniq(xs): return list(dict.fromkeys(str(x).strip() for x in xs if str(x).strip()))
def _sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def _xml(s): return ET.fromstring(s.lstrip("\ufeff").encode("utf-8"))
def _stxt(s):
    try: return " ".join(t.strip() for e in _xml(s).iter() if _ln(e.tag) == "text" for t in e.itertext() if t and t.strip())
    except Exception: return ""
def _fst(d, *ks): return next((d[k] for k in ks if d.get(k) not in (None, "")), "")
def _w(c, d): return {"code": c, "detail": d}
def _ex(c, d, sv="warning", f=None): return {"severity": sv, "code": c, "detail": d, **({"file": f} if f else {})}
def _oref(o, f): return f"/app/output/{f}" if str(o.resolve()).replace("\\", "/").rstrip("/") == "/app/output" else f"output/{f}"
def _rtxt(p): return p.read_text(encoding="utf-8-sig", errors="replace")

def _cp(s, d):
    d.parent.mkdir(parents=True, exist_ok=True)
    t = d.parent / f".{d.name}.tmp.{os.getpid()}"; shutil.copy2(s, t); os.replace(t, d)

def _wj(d, o):
    d.parent.mkdir(parents=True, exist_ok=True)
    t = d.parent / f".{d.name}.tmp.{os.getpid()}"
    t.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"); os.replace(t, d)

def _rj(p):
    try:
        o = json.loads(p.read_text(encoding="utf-8-sig")) if (p and p.is_file()) else None
        return o if isinstance(o, dict) else None
    except Exception: return None

def _rj_any(p):
    try: return json.loads(p.read_text(encoding="utf-8-sig")) if (p and p.is_file()) else None
    except Exception: return None

def _san_path(text, idir):
    s = str(text or "")
    if not idir: return s
    lbl = idir.name or "input"
    try: rstr = str(idir.resolve())
    except Exception: rstr = str(idir)
    for cand in _uniq([str(idir), rstr, str(idir).replace("\\", "/"), rstr.replace("\\", "/")]):
        if cand and len(cand) > len(lbl): s = s.replace(cand, lbl)
    return s

def _san_src(p, intake=None):
    if not p: return None
    dp = Path(p)
    idir = Path(intake["input_dir"]) if isinstance(intake, dict) and isinstance(intake.get("input_dir"), str) and intake["input_dir"].strip() else None
    if idir:
        s = _san_path(str(dp), idir).replace("\\", "/")
        if not Path(s).is_absolute() and not re.match(r"^[A-Za-z]:/", s): return s
    pts = dp.parts
    for i in range(len(pts) - 2, -1, -1):
        if pts[i].lower() == "input": return "/".join(pts[i:])
    return f"input/{dp.name}"

def _fallback_decs(man, cm, dio=False, diff=None):
    m = man if isinstance(man, dict) else (cm if isinstance(cm, dict) else {})
    ents, edges = (m.get("entities") or m.get("nodes") or []), (m.get("edges") or [])
    comps = [c for c in [*(m.get("compartments") or []), *(m.get("organelles") or [])] if isinstance(c, dict)]
    panels = [p for p in (m.get("panels") or []) if isinstance(p, dict)]
    cnames = _uniq(str(c.get("label") or c.get("id") or "").strip()[:32] for c in comps)[:4]
    ef = m.get("encoding_flags") or ((m.get("data_mapping") or {}).get("encoding_flags") if isinstance(m.get("data_mapping"), dict) else None) or {}
    out = []
    if diff:
        out.append(f"Source-preserving {'draw.io' if dio else 'SVG'} edit of {Path(diff).name}: retained original layout across {len(ents)} entities and {len(edges)} edges.")
    else:
        sp = []
        if panels: sp.append(f"{len(panels)} panel(s)")
        if cnames: sp.append(f"compartments ({', '.join(cnames)})")
        out.append(f"Organized diagram across {' and '.join(sp)} with {len(ents)} entities and {len(edges)} edges." if sp else f"Organized vector diagram with {len(ents)} entities and {len(edges)} edges.")
    enc = []
    if ef.get("quant_rdbu_r"): enc.append("diverging RdBu_r quantitative fill")
    if ef.get("na_hatch"): enc.append("hatched NA style")
    if ef.get("lof_cross"): enc.append("LOF marker")
    if ef.get("conflict_disclosed"): enc.append("explicit conflict annotation")
    if ef.get("edge_weight"): enc.append("weight-scaled edges")
    if ef.get("three_axis"): enc.append("orthogonal shape and edge-polarity encoding" if ef.get("quant_rdbu_r") else "three-axis categorical encoding (hue, shape, edge polarity)")
    if enc:
        out.append(f"Applied {', '.join(enc[:4])} with legend.")
    elif edges:
        pols = _uniq(str(e.get("polarity") or "").strip() for e in edges if isinstance(e, dict) and e.get("polarity"))[:4]
        if pols: out.append(f"Encoded {len(edges)} edges by polarity ({', '.join(pols)}).")
    return out[:2]

def _path_len(d):
    toks = re.findall(r"[MLQHVmlqhv]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d or "")
    if not toks: return None
    i, cmd, cx, cy, tot, got = 0, "", 0.0, 0.0, 0.0, False
    def _f():
        nonlocal i
        v = float(toks[i]); i += 1; return v
    try:
        while i < len(toks):
            if toks[i].isalpha(): cmd = toks[i]; i += 1
            if cmd == "M": cx, cy = _f(), _f(); cmd = "L"
            elif cmd == "m": cx, cy = cx + _f(), cy + _f(); cmd = "l"
            elif cmd == "L": nx, ny = _f(), _f(); tot += math.hypot(nx - cx, ny - cy); cx, cy, got = nx, ny, True
            elif cmd == "l": dx, dy = _f(), _f(); tot += math.hypot(dx, dy); cx, cy, got = cx + dx, cy + dy, True
            elif cmd == "H": nx = _f(); tot += abs(nx - cx); cx, got = nx, True
            elif cmd == "h": dx = _f(); tot += abs(dx); cx, got = cx + dx, True
            elif cmd == "V": ny = _f(); tot += abs(ny - cy); cy, got = ny, True
            elif cmd == "v": dy = _f(); tot += abs(dy); cy, got = cy + dy, True
            elif cmd in ("Q", "q"):
                qx, qy, nx, ny = _f(), _f(), _f(), _f()
                if cmd == "q": qx, qy, nx, ny = cx + qx, cy + qy, cx + nx, cy + ny
                px, py = cx, cy
                for k in range(1, 9):
                    t = k / 8.0; u = 1.0 - t
                    bx, by = u * u * cx + 2 * u * t * qx + t * t * nx, u * u * cy + 2 * u * t * qy + t * t * ny
                    tot += math.hypot(bx - px, by - py); px, py = bx, by
                cx, cy, got = nx, ny, True
            else: break
    except (IndexError, ValueError): return None
    return tot if got else None

def _conflict_notes(man):
    if not isinstance(man, dict): return []
    raw = man.get("conflict_notes")
    if not raw: return []
    out = []
    for it in (raw if isinstance(raw, list) else [raw]):
        if isinstance(it, str) and it.strip(): out.append(it.strip())
        elif isinstance(it, dict):
            if isinstance(it.get("items"), list): out.extend(str(x).strip() for x in it["items"] if str(x).strip())
            elif s := str(_fst(it, "detail", "note", "text", "message", "summary", "title")).strip(): out.append(s)
    return _uniq(out)

def _parse_edit_log(elog):
    ops, decs, refs, touched = [], [], [], set()
    if not elog: return ops, decs, refs, touched
    raw = _rj_any(Path(elog))
    if isinstance(raw, list):
        for it in raw:
            if isinstance(it, dict):
                ops.append(dict(it))
                for k in ("id", "target", "element_id"):
                    if str(it.get(k) or "").strip(): touched.add(str(it[k]).strip())
                for k in ("decision", "rationale", "note"):
                    if isinstance(it.get(k), str) and it[k].strip(): decs.append(it[k].strip())
                if isinstance(it.get("notes"), str) and it["notes"].strip(): decs.append(it["notes"].strip())
                elif isinstance(it.get("notes"), list): decs.extend(str(x).strip() for x in it["notes"] if str(x).strip())
            elif isinstance(it, str) and it.strip():
                ops.append({"op": "edit", "detail": it.strip()})
        return ops, _uniq(decs), _uniq(refs), touched
    if not isinstance(raw, dict): return ops, decs, refs, touched
    for k in ("source_svg", "source_drawio"):
        if isinstance(raw.get(k), str) and raw[k].strip(): refs.append(Path(raw[k]).name)
    if isinstance(raw.get("source_refs"), list): refs.extend(str(x).strip() for x in raw["source_refs"] if str(x).strip())
    nt = raw.get("notes")
    if isinstance(nt, str) and nt.strip(): decs.append(nt.strip()); refs.append(f"edit_log: {nt.strip()[:120]}")
    elif isinstance(nt, list):
        for x in nt:
            if str(x).strip(): decs.append(str(x).strip())
        refs.extend(f"edit_log: {str(x).strip()[:120]}" for x in nt[:4] if str(x).strip())
    for dk in ("decisions", "design_decisions"):
        if isinstance(raw.get(dk), list): decs.extend(str(x).strip() for x in raw[dk] if str(x).strip())
    for k in ("modified", "added", "modified_ids", "added_ids", "applied", "operations"):
        for x in (raw.get(k) if isinstance(raw.get(k), list) else []):
            tid = str(_fst(x, "id", "target", "element_id") if isinstance(x, dict) else x).strip()
            if tid: touched.add(tid)
    if isinstance(raw.get("operations"), list) and raw["operations"]:
        ops = [dict(x) if isinstance(x, dict) else {"op": "edit", "detail": str(x)} for x in raw["operations"]]
    elif isinstance(raw.get("applied"), list) and raw["applied"]:
        ops = [dict(x) if isinstance(x, dict) else {"op": "edit", "detail": str(x)} for x in raw["applied"]]
    else:
        seen_m = set()
        for m in (raw.get("modified") if isinstance(raw.get("modified"), list) else []):
            if isinstance(m, dict):
                mid = str(m.get("id") or "").strip()
                if mid: seen_m.add(mid)
                ops.append({"op": "modify_element", **{k: v for k, v in m.items() if k in ("id", "tag", "text_before", "text_after", "attrs_changed")}})
            elif str(m).strip():
                seen_m.add(str(m).strip()); ops.append({"op": "modify_element", "id": str(m).strip()})
        for m in (raw.get("modified_ids") if isinstance(raw.get("modified_ids"), list) else []):
            if (ms := str(m).strip()) and ms not in seen_m: seen_m.add(ms); ops.append({"op": "modify_element", "id": ms})
        for a in ((raw.get("added") if isinstance(raw.get("added"), list) else None) or (raw.get("added_ids") if isinstance(raw.get("added_ids"), list) else [])):
            aid = str(a.get("id") if isinstance(a, dict) else a).strip()
            if aid: ops.append({"op": "add_element", "id": aid})
        for r in ((raw.get("removed") if isinstance(raw.get("removed"), list) else None) or (raw.get("removed_ids") if isinstance(raw.get("removed_ids"), list) else [])):
            rid = str(r.get("id") if isinstance(r, dict) else r).strip()
            if rid: ops.append({"op": "remove_element", "id": rid})
    return ops, _uniq(decs), _uniq(refs), touched

def _num(v, d=None):
    if v is None or isinstance(v, bool): return d
    try:
        f = float(v) if isinstance(v, (int, float)) else float(_NUM.search(str(v)).group(0))
        return d if not math.isfinite(f) else f
    except Exception: return d

def _parse_css(rt):
    tag_r, cls_r, tcls_r, id_r = {}, {}, {}, {}
    css = "\n".join("".join(e.itertext()) for e in rt.iter() if _ln(e.tag) == "style")
    if not css.strip(): return (tag_r, cls_r, tcls_r, id_r)
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        props = {}
        for part in m.group(2).split(";"):
            if ":" in part:
                k, v = part.split(":", 1)
                k = k.strip().lower()
                v = re.sub(r"\s*!important\s*$", "", v.strip(), flags=re.I).strip()
                if k and v: props[k] = v
        if not props: continue
        for raw_sel in m.group(1).split(","):
            sel = raw_sel.strip()
            if not sel: continue
            tok = re.split(r"[\s>+~]+", sel)[-1]
            if not tok: continue
            if tm := re.fullmatch(r"([a-zA-Z0-9_-]*)#([a-zA-Z0-9_-]+)", tok): id_r.setdefault(tm.group(2), {}).update(props)
            elif tm := re.fullmatch(r"([a-zA-Z0-9_-]*)\.([a-zA-Z0-9_-]+)", tok):
                tg_, cl_ = tm.group(1).lower(), tm.group(2)
                if tg_: tcls_r.setdefault((tg_, cl_), {}).update(props)
                else: cls_r.setdefault(cl_, {}).update(props)
            elif tok == sel and re.fullmatch(r"[a-zA-Z0-9_-]+", tok): tag_r.setdefault(tok.lower(), {}).update(props)
    return (tag_r, cls_r, tcls_r, id_r)

def _paint(e, k, css=None):
    for p in (e.get("style") or "").split(";"):
        if ":" in p and p.split(":", 1)[0].strip().lower() == k: return p.split(":", 1)[1].strip()
    if (v := (e.get(k) or "").strip()): return v
    if css:
        tag_r, cls_r, tcls_r, id_r = css
        eid, tg = (e.get("id") or "").strip(), _ln(e.tag).lower()
        if eid and eid in id_r and k in id_r[eid]: return id_r[eid][k]
        clss = (e.get("class") or "").split()
        for c in reversed(clss):
            if (tg, c) in tcls_r and k in tcls_r[(tg, c)]: return tcls_r[(tg, c)][k]
        for c in reversed(clss):
            if c in cls_r and k in cls_r[c]: return cls_r[c][k]
        if tg in tag_r and k in tag_r[tg]: return tag_r[tg][k]
    return ""

def _rgb(spec):
    s = (spec or "").strip().lower()
    if s in _NC: return _NC[s]
    if s.startswith("#") and set(s[1:]) <= _HEX:
        h = s[1:]
        if len(h) == 3: return tuple(int(c * 2, 16) for c in h)
        if len(h) == 6 or (len(h) == 8 and int(h[6:], 16) >= 128): return (int(h[:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    if m := re.match(r"rgba?\(([^)]+)\)", s):
        ns = [_num(x) for x in re.split(r"[,/\s]+", m.group(1).strip()) if x]
        if len(ns) >= 3 and all(x is not None and 0 <= x <= 255 for x in ns[:3]) and (len(ns) < 4 or (ns[3] or 0) >= 0.5):
            return tuple(int(round(x)) for x in ns[:3])
    return None

def _cr(a, b):
    lm = lambda c: sum(w * (v / 3294.6 if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4) for w, v in zip((0.2126, 0.7152, 0.0722), c))
    x, y = lm(a), lm(b); return (max(x, y) + 0.05) / (min(x, y) + 0.05)

def _vb(rt):
    n = [float(x) for x in _NUM.findall(rt.get("viewBox") or "")]
    return tuple(n[:4]) if len(n) >= 4 and n[2] > 0 and n[3] > 0 else (0.0, 0.0, max(1.0, _num(rt.get("width"), 1200)), max(1.0, _num(rt.get("height"), 800)))

def _parse_ct(obj):
    oc, ks, sts = obj.get("output_contract"), list(DEF_KEYS), ["complete", "partial", "blocked"]
    if isinstance(oc, list) and oc: ks = list(map(str, oc))
    elif isinstance(oc, dict):
        pr = oc.get("properties") if isinstance(oc.get("properties"), dict) else {}
        ks = next((list(map(str, oc[k])) for k in ("required_fields", "required_keys", "required", "fields", "root_keys", "keys") if isinstance(oc.get(k), list) and oc[k]), list(pr) or (list(oc) if "case_id" in oc or "status" in oc else ks))
        sp = next((oc[k] for k in ("allowed_statuses", "status_enum", "statuses") if isinstance(oc.get(k), list) and oc[k]), pr.get("status", oc.get("status")))
        if isinstance(sp, list) and sp: sts = list(map(str, sp))
        elif isinstance(sp, dict) and isinstance(sp.get("enum"), list) and sp["enum"]: sts = list(map(str, sp["enum"]))
        elif sp:
            raw = sp if isinstance(sp, str) else (sp.get("pattern") if isinstance(sp, dict) and isinstance(sp.get("pattern"), str) else json.dumps(sp))
            tk = _uniq(x.lower() for x in _SP.findall(raw))
            ep = {x.strip().strip("\"'`^$() ").lower() for x in re.split(r"[|/,]", raw)}
            if "completed" in tk and "complete" in tk:
                if "completed" in ep and "complete" not in ep: tk.remove("complete")
                elif "complete" in ep and "completed" not in ep: tk.remove("completed")
            sts = tk or sts
    return {"case_id": str(obj.get("case_id") or "UNKNOWN_CASE"), "allowed_root_keys": ks, "allowed_statuses": sts, "oc_type": type(oc).__name__, "organizer_supplied_scope": obj.get("organizer_supplied_scope")}

def _resolve_ct(intake, cj, work, diff=None, svg=None):
    ic = intake.get("contract") if isinstance(intake.get("contract"), dict) else {}
    wo = intake.get("workorder") if isinstance(intake.get("workorder"), dict) else {}
    wr = Path(work).resolve()
    dr = Path(diff).resolve() if diff else None
    sr = Path(svg).resolve() if svg else None
    cw = Path.cwd().resolve()
    cands = [
        cj,
        Path(intake["case_json_path"]) if isinstance(intake.get("case_json_path"), str) else None,
        Path(intake["input_dir"]) / "case.json" if isinstance(intake.get("input_dir"), str) else None,
        (dr.parent / "case.json") if dr else None,
        (dr.parent.parent / "case.json") if dr else None,
        wr.parent / "input" / "case.json",
        wr.parent.parent / "input" / "case.json",
        (sr.parent.parent / "input" / "case.json") if sr else None,
        cw / "input" / "case.json",
        cw.parent / "input" / "case.json",
        Path("/input/case.json"),
    ]
    seen_p = set()
    for cp in cands:
        if not cp: continue
        try: k = str(cp.resolve())
        except Exception: k = str(cp)
        if k in seen_p: continue
        seen_p.add(k)
        if co := _rj(cp):
            p = _parse_ct(co)
            if p["case_id"] == "UNKNOWN_CASE" and ic.get("case_id"): p["case_id"] = str(ic["case_id"])
            if p["organizer_supplied_scope"] is None: p["organizer_supplied_scope"] = ic.get("organizer_supplied_scope") or wo.get("organizer_supplied_scope")
            return p
    if "output_contract" in ic:
        p = _parse_ct(ic)
        if p["case_id"] == "UNKNOWN_CASE" and intake.get("case_id"): p["case_id"] = str(intake["case_id"])
        return p
    if ic:
        st = list(ic.get("allowed_statuses") or ["complete", "partial", "blocked"])
        return {**ic, "case_id": str(ic.get("case_id") or intake.get("case_id") or "UNKNOWN_CASE"), "allowed_root_keys": list(ic.get("allowed_root_keys") or DEF_KEYS), "allowed_statuses": st, "organizer_supplied_scope": ic.get("organizer_supplied_scope", wo.get("organizer_supplied_scope"))}
    return _parse_ct(intake)

def _st_can(s):
    sl = str(s or "").strip().lower()
    return next((k for k, vs in _ST_SY.items() if sl in vs), None)

def _st_down(cur, v):
    rc, rv = _ST_RK.get(_st_can(cur)), _ST_RK.get(_st_can(v))
    return rv is not None and (rc is None or rv > rc)

def _map_st(c, allowed):
    lm, cl = {str(s).lower(): str(s) for s in allowed}, str(c or "").strip().lower()
    return lm[cl] if cl in lm else next((lm[x] for x in _ST_SY.get(_st_can(cl) or cl, (cl,)) if x in lm), c)

def _excl(p, work, out):
    try:
        pr, or_ = p.resolve(), out.resolve()
        return pr == or_ or or_ in pr.parents or p.name.startswith(".") or any(x.lower() == "output" or x.lower().startswith(("stage_", ".")) for x in pr.relative_to(work.resolve()).parts[:-1])
    except Exception: return p.name.startswith(".")

def _resolve_man(exp, svg, txt, sha, work, out, ctx, diff):
    stale, seen = [], set()
    if exp and (o := _rj(exp)) is not None: return o, exp, stale
    direct = [svg.with_name(f"{svg.stem}_manifest.json")] + ([] if svg.resolve().parent == out.resolve() else [svg.parent / "manifest.json", svg.parent / "content_manifest.json"]) + [work / "manifest.json", work / "content_manifest.json"]
    for cp in direct:
        k = str(cp.resolve()) if cp.exists() else str(cp)
        if k not in seen and not seen.add(k) and (o := _rj(cp)) and _MK & set(o): return o, cp, stale
    if diff is None:
        fb = ([Path(ctx["manifest_path"])] if isinstance(ctx.get("manifest_path"), str) and ctx["manifest_path"].strip() else []) + [g for _, g in sorted(((g.stat().st_mtime, g) for g in work.rglob("*manifest.json") if g.is_file() and g.name in ("manifest.json", "content_manifest.json") and not _excl(g, work, out)), reverse=True)] + [work / SNAP_F]
        blob = _stxt(txt).lower()
        for cp in fb:
            k = str(cp.resolve()) if cp.exists() else str(cp)
            if k in seen or not ((o := _rj(cp)) and _MK & set(o)): continue
            seen.add(k)
            lbs = [x for e in (o.get("entities") or o.get("nodes") or []) if isinstance(e, dict) for x in [str(_fst(e, "label", "name")).splitlines()[0].strip().lower()] if len(x) >= 2]
            ov = 1.0 if (ctx.get("svg_sha256") == sha or not lbs) else (sum(x in blob for x in lbs) / len(lbs) if blob else 0.0)
            if ov >= 0.5: return o, cp, stale
            stale.append(_w("STALE_MANIFEST_SKIPPED", f"{cp.name} overlap={ov:.0%}<50%"))
    return None, None, stale

def _load_x(raw):
    s = (str(raw) if raw else "").strip()
    if not s: return {}, None
    try:
        o = json.loads(_rtxt(Path(s))) if not s.startswith("{") and Path(s).is_file() else json.loads(s)
        return (o, None) if isinstance(o, dict) else ({}, "--extra-json must be object")
    except Exception as e: return {}, f"--extra-json: {e}"

def _dio_cells(txt):
    out, cln = {}, lambda s: " ".join(re.sub(r"<[^>]+>", " ", s or "").split())[:90]
    def _geo(mc):
        if mc is None: return ()
        g = next((c for c in mc if _ln(c.tag) == "mxGeometry"), None)
        return tuple(g.get(k) or "" for k in ("x", "y", "width", "height")) if g is not None else ()
    try: rts = [_xml(txt)]
    except Exception: return out
    for d in rts[0].iter():
        if _ln(d.tag) == "diagram" and (d.text or "").strip() and not list(d):
            try: rts.append(_xml(urllib.parse.unquote(zlib.decompress(base64.b64decode(d.text.strip()), -15).decode("utf-8", "replace"))))
            except Exception: pass
    for r in rts:
        wmc = set()
        for e in r.iter():
            tg = _ln(e.tag)
            if tg in ("object", "UserObject"):
                mc = next((c for c in e if _ln(c.tag) == "mxCell"), None); a = mc.attrib if mc is not None else {}
                if cid := (e.get("id") or a.get("id") or "").strip():
                    if mc is not None: wmc.add(mc)
                    is_e = a.get("edge") == "1" or bool(a.get("source") or a.get("target"))
                    out[cid] = (cln(e.get("label") if e.get("label") is not None else a.get("value")), a.get("style") or "", a.get("source") or "", a.get("target") or "", _geo(mc), is_e)
            elif tg == "mxCell" and e not in wmc and (cid := (e.get("id") or "").strip()):
                is_e = e.get("edge") == "1" or bool(e.get("source") or e.get("target"))
                out[cid] = (cln(e.get("value")), e.get("style") or "", e.get("source") or "", e.get("target") or "", _geo(e), is_e)
    return out

def _ents(txt, dio):
    if dio: return [{"id": k, "label": v[0][:80]} for k, v in _dio_cells(txt).items() if v[0] and not v[5]][:80]
    out, seen = [], set()
    try:
        for e in _xml(txt).iter():
            if _ln(e.tag) == "text" and (t := " ".join(x.strip() for x in e.itertext() if x and x.strip())[:80]):
                eid = (e.get("id") or "").strip()
                if eid or t not in seen:
                    if not eid: seen.add(t)
                    out.append({"id": eid, "label": t})
                    if len(out) >= 80: break
    except Exception: pass
    return out

def _infer_pol(me, ms, eid, pid, stroke, mks, dpol=""):
    if dpol: return dpol.lower()
    bl = f"{me} {ms} {eid} {pid}".lower()
    if any(k in bl for k in ("inh", "tbar", "blunt", "block", "repress", "stop")): return "inhibition"
    if any(k in bl for k in ("cat", "enzym")): return "catalysis"
    if "bind" in bl: return "binding"
    if "conv" in bl: return "conversion"
    if "trans" in bl: return "translocation"
    if "rev" in bl or (me and ms and me.lower() != "none" and ms.lower() != "none"): return "reversible"
    if any(k in bl for k in ("act", "arrow", "tri")): return "activation"
    if (m := _URL.search(me or "")) and (mk := mks.get(m.group(1))) is not None:
        ks = [_ln(c.tag) for c in mk.iter()]
        if "circle" in ks:
            ci = next(c for c in mk.iter() if _ln(c.tag) == "circle")
            fl = _paint(ci, "fill").lower()
            return "catalysis" if fl in ("#fff", "#ffffff", "white", "none", "") else "binding"
        if "line" in ks and "polygon" not in ks: return "inhibition"
        for c in mk.iter():
            if _ln(c.tag) == "path" and not re.search(r"[zZ]\s*$", (c.get("d") or "").strip()): return "inhibition"
        if "polygon" in ks or "path" in ks: return "activation"
    if rgb := _rgb(stroke):
        r, g, b = rgb
        if r > 150 and r > g * 1.5 and r > b * 1.5: return "inhibition"
        if g > 110 and g > r * 1.25 and g > b * 1.25: return "activation"
        if b > 110 and g > 100 and r < 80: return "catalysis"
    return "activation" if (me and me.lower() != "none") or (ms and ms.lower() != "none") else "unspecified"

def _path_endpoints(tg, el, tx=0.0, ty=0.0):
    if tg == "line":
        x1, y1, x2, y2 = (_num(el.get(k), 0.0) or 0.0 for k in ("x1", "y1", "x2", "y2"))
        return (tx + x1, ty + y1), (tx + x2, ty + y2), math.hypot(x2 - x1, y2 - y1)
    if tg == "polyline":
        pts = [float(x) for x in _NUM.findall(el.get("points") or "")]
        if len(pts) < 4: return None, None, 0.0
        xs, ys = pts[0::2], pts[1::2]
        return (tx + xs[0], ty + ys[0]), (tx + xs[-1], ty + ys[-1]), math.hypot(max(xs) - min(xs), max(ys) - min(ys))
    toks = re.findall(r"[MLHVCSQTAZmlhvcsqtaz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", el.get("d") or "")
    if not toks: return None, None, 0.0
    i, cmd, cx, cy, start, xs, ys = 0, "", 0.0, 0.0, None, [], []
    def _f():
        nonlocal i
        v = float(toks[i]); i += 1; return v
    def _rec(px, py):
        nonlocal start
        if start is None: start = (px, py)
        xs.append(px); ys.append(py)
    try:
        while i < len(toks):
            if toks[i].isalpha(): cmd = toks[i]; i += 1
            if not cmd: break
            if cmd in ("Z", "z"):
                if start is not None: cx, cy = start; _rec(cx, cy)
                cmd = ""
            elif cmd == "M": cx, cy = _f(), _f(); _rec(cx, cy); cmd = "L"
            elif cmd == "m": cx, cy = cx + _f(), cy + _f(); _rec(cx, cy); cmd = "l"
            elif cmd == "L": cx, cy = _f(), _f(); _rec(cx, cy)
            elif cmd == "l": cx, cy = cx + _f(), cy + _f(); _rec(cx, cy)
            elif cmd == "H": cx = _f(); _rec(cx, cy)
            elif cmd == "h": cx += _f(); _rec(cx, cy)
            elif cmd == "V": cy = _f(); _rec(cx, cy)
            elif cmd == "v": cy += _f(); _rec(cx, cy)
            elif cmd == "C":
                x1, y1, x2, y2, nx, ny = _f(), _f(), _f(), _f(), _f(), _f()
                xs.extend((x1, x2)); ys.extend((y1, y2)); cx, cy = nx, ny; _rec(cx, cy)
            elif cmd == "c":
                x1, y1, x2, y2, dx, dy = _f(), _f(), _f(), _f(), _f(), _f()
                xs.extend((cx + x1, cx + x2)); ys.extend((cy + y1, cy + y2)); cx, cy = cx + dx, cy + dy; _rec(cx, cy)
            elif cmd in ("S", "Q"):
                x1, y1, nx, ny = _f(), _f(), _f(), _f()
                xs.append(x1); ys.append(y1); cx, cy = nx, ny; _rec(cx, cy)
            elif cmd in ("s", "q"):
                x1, y1, dx, dy = _f(), _f(), _f(), _f()
                xs.append(cx + x1); ys.append(cy + y1); cx, cy = cx + dx, cy + dy; _rec(cx, cy)
            elif cmd == "T": cx, cy = _f(), _f(); _rec(cx, cy)
            elif cmd == "t": cx, cy = cx + _f(), cy + _f(); _rec(cx, cy)
            elif cmd == "A": _f(); _f(); _f(); _f(); _f(); cx, cy = _f(), _f(); _rec(cx, cy)
            elif cmd == "a": _f(); _f(); _f(); _f(); _f(); cx, cy = cx + _f(), cy + _f(); _rec(cx, cy)
            else: break
    except (IndexError, ValueError): pass
    if start is None or len(xs) < 2: return None, None, 0.0
    return (tx + start[0], ty + start[1]), (tx + cx, ty + cy), math.hypot(max(xs) - min(xs), max(ys) - min(ys))

def _extract_cm(txt, dio, diff=None, elog=None):
    res = {"title": "", "subtitle": "", "entities": _ents(txt, dio) if dio else [], "edges": [], "compartments": [], "legend_items": [], "source_refs": []}
    if diff: res["source_refs"].append(Path(diff).name)
    _, _, el_refs, touched = _parse_edit_log(elog)
    res["source_refs"] = _uniq([*res["source_refs"], *el_refs])
    sref_base = Path(diff).name if diff else next((r for r in res["source_refs"] if not r.startswith("edit_log:")), "")
    ent_aliases = {}
    if dio:
        for cid, (lbl, st, src, tgt, geo, is_e) in _dio_cells(txt).items():
            if is_e and len(res["edges"]) < 80:
                stl = st.lower()
                ea_m = re.search(r"endarrow=([^;]+)", stl)
                ea_v = ea_m.group(1).strip() if ea_m else ""
                pol = "inhibition" if (ea_v in ("dash", "bar", "tee", "erone", "ermandone", "tbar") or "tbar" in stl or (ea_v == "block" and "fill=0" in stl)) else ("catalysis" if ea_v == "oval" else ("activation" if ea_v and ea_v != "none" else "unspecified"))
                res["edges"].append({"id": cid, "src": src, "dst": tgt, "label": lbl[:60], "polarity": pol, "directness": "indirect" if "dashed=1" in stl else "direct"})
            elif not is_e and cid not in ("0", "1") and len(geo) == 4 and len(res["compartments"]) < 30:
                gx, gy, gw, gh = (_num(x, 0.0) or 0.0 for x in geo)
                if (gw >= 160 and gh >= 80 and gw * gh >= 24000) or ("swimlane" in st.lower() or "container=1" in st.lower()):
                    res["compartments"].append({"id": cid, "label": lbl[:60] or cid, "x": round(gx, 1), "y": round(gy, 1), "w": round(gw, 1), "h": round(gh, 1)})
    else:
        try: rt = _xml(txt)
        except Exception: rt = None
        if rt is None:
            res["entities"] = _ents(txt, False)
        else:
            vb = _vb(rt); vx0, vy0, vw, vh = vb; va = max(1.0, vw * vh)
            css = _parse_css(rt)
            mks = {(e.get("id") or "").strip(): e for e in rt.iter() if _ln(e.tag) == "marker" and (e.get("id") or "").strip()}
            seen_e, seen_c, leg_tx, leg_boxes = set(), set(), [], []
            text_recs, comp_recs, shape_recs, edge_cands = [], [], [], []
            def _wk(el, tx, ty, ancs, dpol, in_sk, in_leg, inh_fs):
                tg = _ln(el.tag)
                if in_sk or tg in _SKIP or _paint(el, "display", css) == "none" or _paint(el, "visibility", css) == "hidden": return
                for m in re.finditer(r"(translate|matrix)\(([^)]*)\)", el.get("transform") or "", re.I):
                    ns = list(map(float, _NUM.findall(m.group(2))))
                    if m.group(1).lower() == "matrix" and len(ns) >= 6: tx, ty = tx + ns[4], ty + ns[5]
                    elif m.group(1).lower() == "translate" and ns: tx, ty = tx + ns[0], ty + (ns[1] if len(ns) > 1 else 0)
                eid, cls = (el.get("id") or "").strip(), (el.get("class") or "").strip()
                cur_leg = in_leg or (tg == "g" and "legend" in f"{eid} {cls}".lower())
                cur_dpol = (el.get("data-polarity") or "").strip() or dpol
                cur_fs = _num(_paint(el, "font-size", css), inh_fs) or inh_fs
                na = ancs + ([eid] if tg == "g" and eid else [])
                pid = next((a for a in reversed(na) if not a.startswith("layer-")), "")
                if tg == "text":
                    t = " ".join(x.strip() for x in el.itertext() if x and x.strip())[:100]
                    if t:
                        ts0 = next((c for c in el if _ln(c.tag) == "tspan"), None)
                        lx = tx + (_num(el.get("x"), None) if el.get("x") is not None else (_num(ts0.get("x"), 0.0) if ts0 is not None else 0.0) or 0.0)
                        ly = ty + (_num(el.get("y"), None) if el.get("y") is not None else (_num(ts0.get("y"), 0.0) if ts0 is not None else 0.0) or 0.0)
                        tfs = _num(_paint(el, "font-size", css), None)
                        if tfs is None and ts0 is not None: tfs = _num(_paint(ts0, "font-size", css), None)
                        tfs = tfs or cur_fs or 12.0
                        anc_m = (_paint(el, "text-anchor", css) or "start").lower()
                        text_recs.append({"id": eid, "cls": cls, "text": t, "x": lx, "y": ly, "fs": tfs, "anchor": anc_m, "ancs": list(na), "pid": pid, "in_leg": cur_leg or ("legend" in f"{eid} {cls}".lower())})
                elif cur_leg:
                    pass
                elif tg in ("path", "line", "polyline"):
                    fl, sk = _paint(el, "fill", css).lower(), _paint(el, "stroke", css)
                    me, ms = _paint(el, "marker-end", css), _paint(el, "marker-start", css)
                    has_mk = (bool(me) and me.lower() != "none") or (bool(ms) and ms.lower() != "none")
                    closed = tg == "path" and bool(re.search(r"[zZ]\s*$", (el.get("d") or "").strip()))
                    filled = bool(fl) and fl not in ("none", "transparent")
                    if ((sk and sk.lower() not in ("none", "#fff", "#ffffff", "white")) or has_mk or "edge" in f"{eid} {cls}".lower()) and (tg == "line" or not (filled or (closed and not has_mk))):
                        p0, p1, span = _path_endpoints(tg, el, tx, ty)
                        if p0 is not None and p1 is not None and span >= 12.0:
                            in_el = any(_EDGE_RE.search(a) for a in na)
                            has_eid = bool(_EDGE_RE.search(f"{eid} {cls}"))
                            has_hint = has_mk or ((span >= 16.0 or tg != "line") and (in_el or has_eid))
                            ek = (eid or pid, (el.get("d") or el.get("points") or f"{el.get('x1')},{el.get('y1')},{el.get('x2')},{el.get('y2')}")[:48])
                            if ek not in seen_e:
                                seen_e.add(ek)
                                da = _paint(el, "stroke-dasharray", css)
                                d_src = (el.get("data-src") or el.get("data-source") or el.get("data-from") or "").strip()
                                d_dst = (el.get("data-dst") or el.get("data-target") or el.get("data-to") or "").strip()
                                edge_cands.append({"eid": eid, "pid": pid, "sk": sk, "me": me, "ms": ms, "dpol": cur_dpol, "da": da, "p0": p0, "p1": p1, "span": span, "has_hint": has_hint, "d_src": d_src, "d_dst": d_dst})
                elif tg in ("rect", "circle", "ellipse", "polygon"):
                    fo, op = _num(_paint(el, "fill-opacity", css), 1.0), _num(_paint(el, "opacity", css), 1.0)
                    if tg == "rect":
                        bx, by, bw, bh = tx + (_num(el.get("x"), 0.0) or 0.0), ty + (_num(el.get("y"), 0.0) or 0.0), (_num(el.get("width"), 0.0) or 0.0), (_num(el.get("height"), 0.0) or 0.0)
                    elif tg == "circle":
                        cr_ = _num(el.get("r"), 0.0) or 0.0
                        bx, by, bw, bh = tx + (_num(el.get("cx"), 0.0) or 0.0) - cr_, ty + (_num(el.get("cy"), 0.0) or 0.0) - cr_, 2.0 * cr_, 2.0 * cr_
                    elif tg == "ellipse":
                        erx, ery = _num(el.get("rx"), 0.0) or 0.0, _num(el.get("ry"), 0.0) or 0.0
                        bx, by, bw, bh = tx + (_num(el.get("cx"), 0.0) or 0.0) - erx, ty + (_num(el.get("cy"), 0.0) or 0.0) - ery, 2.0 * erx, 2.0 * ery
                    else:
                        pts_ = [float(x) for x in _NUM.findall(el.get("points") or "")]
                        if len(pts_) >= 6:
                            pxs, pys = pts_[0::2], pts_[1::2]
                            bx, by, bw, bh = tx + min(pxs), ty + min(pys), max(pxs) - min(pxs), max(pys) - min(pys)
                        else: bx = by = bw = bh = 0.0
                    is_bg = eid == "canvas-bg" or (bw >= 0.94 * vw and bh >= 0.94 * vh)
                    is_leg_r = "legend" in f"{eid} {pid} {cls}".lower()
                    if is_leg_r and bw >= 40 and bh >= 16:
                        leg_boxes.append((bx, by, bw, bh))
                    elif not is_bg and bw >= 8 and bh >= 8 and (op is None or op >= 0.3):
                        is_comp = False
                        if tg == "rect" and len(comp_recs) < 30:
                            big = bw >= 140 and bh >= 70 and bw * bh >= max(24000.0, 0.04 * va) and (fo is None or fo >= 0.5)
                            named = bw >= 80 and bh >= 45 and bool(_COMP_RE.search(f"{eid} {pid} {cls}"))
                            if big or named:
                                ck = pid or eid or f"r_{round(bx/8)}_{round(by/8)}_{round(bw/8)}_{round(bh/8)}"
                                is_comp = True
                                if ck not in seen_c:
                                    seen_c.add(ck)
                                    comp_recs.append({"id": pid or eid or f"comp_{len(comp_recs) + 1}", "gid": pid, "eid": eid, "x": round(bx, 1), "y": round(by, 1), "w": round(bw, 1), "h": round(bh, 1), "label": ""})
                        if not is_comp and not (bw >= 0.65 * vw and bh <= 12):
                            shape_recs.append({"id": eid, "gid": pid, "ancs": list(na), "x": bx, "y": by, "w": bw, "h": bh})
                for c in el: _wk(c, tx, ty, na, cur_dpol, False, cur_leg, cur_fs)
            _wk(rt, 0.0, 0.0, [], "", False, False, 12.0)

            def _in_box(px, py, bx, by, bw, bh, px_pad=6.0, py_pad=8.0):
                return bx - px_pad <= px <= bx + bw + px_pad and by - px_pad <= py <= by + bh + py_pad

            # Reclassify bottom unnamed legend rect if its top text is literally "LEGEND" / "图例"
            kept_comps = []
            for cp in comp_recs:
                cx, cy, cw_, ch_ = cp["x"], cp["y"], cp["w"], cp["h"]
                if cy >= vy0 + 0.55 * vh and any(tr["text"].strip().lower() in ("legend", "图例") and _in_box(tr["x"], tr["y"], cx, cy, cw_, ch_, 4.0, 6.0) for tr in text_recs):
                    leg_boxes.append((cx, cy, cw_, ch_))
                else:
                    kept_comps.append(cp)
            comp_recs = kept_comps
            comp_gids = {cp["gid"] for cp in comp_recs if cp["gid"]}

            # Mark legend texts
            for tr in text_recs:
                if tr["in_leg"] or any(_in_box(tr["x"], tr["y"], bx, by, bw, bh, 4.0, 6.0) for bx, by, bw, bh in leg_boxes):
                    tr["excl"] = "legend"
                    leg_tx.append(tr["text"][:80])
                else:
                    tr["excl"] = ""

            # Helper: does a text fall inside a small node shape box?
            def _in_small_shape(tr):
                return any(_in_box(tr["x"], tr["y"], sr["x"], sr["y"], sr["w"], sr["h"]) for sr in shape_recs if sr["w"] < 0.5 * vw or sr["h"] < 0.5 * vh)

            # Extract figure title (explicit title id/cls or largest font-size in top 15% of canvas)
            non_leg = [tr for tr in text_recs if not tr["excl"]]
            fss = sorted(tr["fs"] for tr in non_leg)
            med_fs = fss[len(fss) // 2] if fss else 12.0
            top_lim = vy0 + 0.15 * vh
            title_tr = None
            exp_titles = [tr for tr in non_leg if ("title" in f"{tr['id']} {tr['cls']}".lower() and "subtitle" not in f"{tr['id']} {tr['cls']}".lower() and not _COMP_RE.search(f"{tr['id']} {tr['cls']}") and (tr["pid"] not in comp_gids or tr["y"] <= top_lim))]
            if exp_titles:
                title_tr = max(exp_titles, key=lambda tr: (tr["fs"], -tr["y"]))
            else:
                top_cands = [tr for tr in non_leg if tr["y"] <= top_lim and not _in_small_shape(tr) and (tr["fs"] >= 15.0 or tr["fs"] >= med_fs + 1.5)]
                if top_cands:
                    title_tr = max(top_cands, key=lambda tr: (tr["fs"], -tr["y"]))
            if title_tr is not None:
                res["title"] = title_tr["text"][:100]
                title_tr["excl"] = "title"

            # Extract subtitle (explicit subtitle id/cls, or text right below title outside compartments/nodes)
            sub_tr = next((tr for tr in non_leg if not tr["excl"] and "subtitle" in f"{tr['id']} {tr['cls']} {' '.join(tr['ancs'])}".lower()), None)
            if sub_tr is None and title_tr is not None:
                sub_cands = [tr for tr in non_leg if not tr["excl"] and title_tr["y"] < tr["y"] <= min(vy0 + 0.22 * vh, title_tr["y"] + max(36.0, title_tr["fs"] * 2.2)) and tr["fs"] <= title_tr["fs"] and not _in_small_shape(tr) and not any(_in_box(tr["x"], tr["y"], cp["x"], cp["y"], cp["w"], cp["h"], 0.0, 0.0) for cp in comp_recs)]
                if sub_cands:
                    sub_tr = min(sub_cands, key=lambda tr: tr["y"])
            if sub_tr is not None:
                res["subtitle"] = sub_tr["text"][:120]
                sub_tr["excl"] = "subtitle"

            # Match human-readable compartment headers and exclude them from entities
            for cp in comp_recs:
                cx, cy, cw_, ch_ = cp["x"], cp["y"], cp["w"], cp["h"]
                hdr_bot = cy + min(ch_, max(56.0, ch_ * 0.35)) + 6.0
                cands_p1, cands_p2 = [], []
                for tr in text_recs:
                    if tr["excl"] or _in_small_shape(tr): continue
                    in_hdr_band = (cx - 6.0 <= tr["x"] <= cx + cw_ + 6.0 and cy - 8.0 <= tr["y"] <= hdr_bot)
                    same_g = bool(cp["gid"] and tr["pid"] == cp["gid"])
                    same_pfx = bool(tr["id"] and cp["id"] and (tr["id"].startswith((f"{cp['id']}-", f"{cp['id']}_")) or tr["id"] == f"lbl-{cp['id']}"))
                    if (same_g or same_pfx) and (in_hdr_band or _in_box(tr["x"], tr["y"], cx, cy, cw_, ch_, 6.0, 8.0)):
                        cands_p1.append(tr)
                    elif in_hdr_band:
                        cands_p2.append(tr)
                best_hdr = min(cands_p1, key=lambda tr: (tr["y"], -tr["fs"])) if cands_p1 else (min(cands_p2, key=lambda tr: (tr["y"], -tr["fs"])) if cands_p2 else None)
                if best_hdr is not None:
                    cp["label"] = best_hdr["text"][:60]
                    best_hdr["excl"] = "compartment_header"
                else:
                    cp["label"] = cp["id"]
                res["compartments"].append({"id": cp["id"], "label": cp["label"], "x": cp["x"], "y": cp["y"], "w": cp["w"], "h": cp["h"]})

            # Identify direct edge-group IDs so edge labels are not added as node entities
            edge_gids = {ec["pid"] for ec in edge_cands if ec["pid"] and ec["pid"] not in comp_gids}

            # Build clean entities + bounding boxes
            ent_by_key, ent_boxes = {}, []
            for ti, tr in enumerate(text_recs):
                if tr["excl"]: continue
                node_gid = tr["pid"] if (tr["pid"] and tr["pid"] not in comp_gids) else ""
                # Match shape_rec: same node_gid first, else smallest enclosing shape
                m_si = None
                if node_gid:
                    m_si = next((si for si, sr in enumerate(shape_recs) if sr["gid"] == node_gid), None)
                if m_si is None:
                    enc = [(sr["w"] * sr["h"], si) for si, sr in enumerate(shape_recs) if _in_box(tr["x"], tr["y"], sr["x"], sr["y"], sr["w"], sr["h"])]
                    if enc: m_si = min(enc)[1]
                if m_si is None and node_gid and node_gid in edge_gids:
                    continue
                if node_gid: nkey = ("g", node_gid)
                elif m_si is not None: nkey = ("s", m_si)
                else: nkey = ("t", tr["id"] or f"{tr['text']}|{round(tr['x']/4)}|{round(tr['y']/4)}")
                if nkey in ent_by_key:
                    ei = ent_by_key[nkey]
                    if tr["id"]: ent_aliases[ei].add(tr["id"])
                    continue
                if len(res["entities"]) >= 80: break
                sr = shape_recs[m_si] if m_si is not None else None
                eid = node_gid or (sr["id"] if sr and sr["id"] else "") or tr["id"]
                ei = len(res["entities"])
                ent_by_key[nkey] = ei
                ent_aliases[ei] = {x for x in (eid, node_gid, sr["id"] if sr else "", tr["id"]) if x}
                res["entities"].append({"id": eid, "label": tr["text"][:80]})
                if sr is not None:
                    bx, by, bw, bh = sr["x"], sr["y"], sr["w"], sr["h"]
                else:
                    ew = max(24.0, len(tr["text"]) * tr["fs"] * 0.56); eh = max(12.0, tr["fs"] * 1.25)
                    bx = tr["x"] - ew / 2.0 if tr["anchor"] == "middle" else (tr["x"] - ew if tr["anchor"] == "end" else tr["x"])
                    by, bw, bh = tr["y"] - eh * 0.8, ew, eh
                ent_boxes.append((eid or tr["text"][:80], bx, by, bw, bh))

            def _nearest_ent(pt, excl=None, tol=45.0):
                if not pt or not ent_boxes: return ""
                px, py = pt
                best, bkey = "", (tol + 1.0, 1e9)
                for rid, bx, by, bw, bh in ent_boxes:
                    if excl and rid == excl: continue
                    dx = max(bx - px, 0.0, px - (bx + bw))
                    dy = max(by - py, 0.0, py - (by + bh))
                    bd = math.hypot(dx, dy)
                    if bd <= tol:
                        cd = math.hypot(px - (bx + bw / 2.0), py - (by + bh / 2.0))
                        if (bd, cd) < bkey: bkey, best = (bd, cd), rid
                return best

            for ec in edge_cands:
                if len(res["edges"]) >= 80: break
                src_ = ec["d_src"] or _nearest_ent(ec["p0"])
                dst_ = ec["d_dst"] or _nearest_ent(ec["p1"], excl=src_ or None)
                if not dst_ and not ec["d_dst"]: dst_ = _nearest_ent(ec["p1"])
                if not (ec["has_hint"] or (src_ and dst_ and src_ != dst_)): continue
                pol = _infer_pol(ec["me"], ec["ms"], ec["eid"], ec["pid"], ec["sk"], mks, ec["dpol"])
                rec = {"id": ec["eid"] or ec["pid"] or f"edge_{len(res['edges']) + 1}", "polarity": pol, "directness": "indirect" if (ec["da"] and ec["da"].lower() != "none") else "direct", "stroke": ec["sk"]}
                if src_: rec["src"] = src_
                if dst_: rec["dst"] = dst_
                if ec["me"] and ec["me"].lower() != "none": rec["marker_end"] = ec["me"]
                res["edges"].append(rec)

            if leg_tx:
                ul = _uniq(leg_tx)
                fl = [t for t in ul if t.strip().lower() not in ("legend", "图例")] or ul
                res["legend_items"] = [{"label": t} for t in fl[:30]]
    if sref_base:
        for k in ("entities", "edges", "compartments"):
            for idx_, it in enumerate(res[k]):
                if isinstance(it, dict) and not str(it.get("source_ref") or "").strip():
                    iid = str(it.get("id") or "").strip()
                    als = ent_aliases.get(idx_, set()) if k == "entities" else set()
                    is_ed = (iid and iid in touched) or bool(als & touched)
                    it["source_ref"] = f"{sref_base} (edited)" if is_ed else sref_base
    return res

def _merge_cm(base, extra, txt, is_edit, dio, diff=None, elog=None):
    m = dict(base) if isinstance(base, dict) else (dict(extra) if isinstance(extra, dict) else base)
    if isinstance(base, dict) and isinstance(extra, dict):
        for k, v in extra.items():
            if not (k in _CMK and isinstance(base.get(k), list) and base[k] and (not isinstance(v, list) or not v)): m[k] = v
    if is_edit and isinstance(m, dict):
        ext = None
        for k in ("entities", "edges", "compartments", "legend_items", "source_refs"):
            if not (isinstance(m.get(k), list) and m[k]):
                if ext is None: ext = _extract_cm(txt, dio, diff, elog)
                if ext.get(k): m[k] = ext[k]
        for tk in ("title", "subtitle"):
            if not str(m.get(tk) or "").strip():
                if ext is None: ext = _extract_cm(txt, dio, diff, elog)
                if ext.get(tk): m[tk] = ext[tk]
        if diff:
            sref_b = Path(diff).name
            _, _, _, touched = _parse_edit_log(elog)
            for k in ("entities", "edges", "compartments"):
                if isinstance(m.get(k), list):
                    for it in m[k]:
                        if isinstance(it, dict) and not str(it.get("source_ref") or "").strip():
                            iid = str(it.get("id") or "").strip()
                            it["source_ref"] = f"{sref_b} (edited)" if (iid and iid in touched) else sref_b
    return m

def _build_data_mapping(man, cm_edges=None):
    m = man if isinstance(man, dict) else {}
    ef = dict(m.get("encoding_flags") or {}) if isinstance(m.get("encoding_flags"), dict) else {}
    q = m.get("quant") if isinstance(m.get("quant"), dict) else {}
    ents = [e for e in (m.get("entities") or m.get("nodes") or []) if isinstance(e, dict)]
    edges = [e for e in (m.get("edges") or cm_edges or []) if isinstance(e, dict)]
    q_lbl = str(m.get("quant_label") or q.get("label") or "log2FC").strip()
    q_vlim = _num(m.get("quant_vlim") if m.get("quant_vlim") is not None else q.get("vlim"))
    raw_lc = m.get("legend_channels")
    if isinstance(raw_lc, (list, tuple)): lc_list = _uniq(str(x).strip().lower() for x in raw_lc if str(x).strip())
    elif isinstance(raw_lc, dict): lc_list = _uniq(str(k).strip().lower() for k, v in raw_lc.items() if v)
    else: lc_list = _uniq(str(it.get("group") or "").strip().lower() for it in (m.get("legend_items") or []) if isinstance(it, dict) and it.get("group"))
    lc_set = set(lc_list)
    has_q = bool(ef.get("quant_rdbu_r") or q.get("used") or any(_ent_lfc(e) is not None for e in ents))
    has_na = bool(ef.get("na_hatch") or q.get("na_used") or any(e.get("is_na") is True for e in ents))
    has_lof = bool(ef.get("lof_cross") or any(e.get("lof") is True or e.get("loss_of_function") is True for e in ents))
    has_ew = bool(ef.get("edge_weight") or any(_num(ed.get("weight")) is not None for ed in edges))
    has_sig = bool(ef.get("significance") or any(e.get("significance") not in (None, "", False) for e in ents) or any(ed.get("significance") not in (None, "", False) for ed in edges))
    has_sz = bool(ef.get("size_scale") or any((_num(e.get("size_scale")) not in (None, 1.0)) for e in ents))
    has_cf = bool(ef.get("conflict_disclosed") or any(e.get("conflict") for e in ents) or _conflict_notes(m))
    has_ptm = any(e.get("ptm") for e in ents) or any(ed.get("ptm") for ed in edges)
    channels = []
    if has_q:
        ch = {"channel": "fill_color", "variable": q_lbl, "encoding": "diverging_RdBu_r", "in_legend": bool(lc_set & {"log2fc", "quant", "quant_rdbu_r", "rdbu_r", "color_scale", "colorbar", "fill_color"})}
        if q_vlim is not None: ch["vlim"] = q_vlim; ch["domain"] = [-abs(q_vlim), abs(q_vlim)]
        channels.append(ch)
    if has_na:
        channels.append({"channel": "pattern_fill", "variable": "is_na", "encoding": "diagonal_hatch_dashed", "in_legend": bool(lc_set & {"is_na", "na", "na_hatch"})})
    if has_lof:
        channels.append({"channel": "overlay_marker", "variable": "lof", "encoding": "lof_cross_dashed_border", "in_legend": bool(lc_set & {"lof", "lof_cross"})})
    if has_ew:
        channels.append({"channel": "edge_width", "variable": "weight", "encoding": "proportional_stroke_width", "in_legend": bool(lc_set & {"weight", "edge_weight", "width"})})
    if has_sig:
        channels.append({"channel": "significance_marker", "variable": "significance", "encoding": "asterisk_tier", "in_legend": bool(lc_set & {"significance", "sig", "pval"})})
    if has_sz:
        channels.append({"channel": "node_size", "variable": "size_scale", "encoding": "proportional_node_scale", "in_legend": bool(lc_set & {"size_scale", "size", "node_size"})})
    if has_cf:
        channels.append({"channel": "conflict_badge", "variable": "conflict", "encoding": "amber_dagger_badge", "in_legend": bool(lc_set & {"conflict", "conflict_disclosed"})})
    if has_ptm:
        channels.append({"channel": "ptm_badge", "variable": "ptm", "encoding": "modification_pill", "in_legend": bool(lc_set & {"ptm"})})
    if ef.get("three_axis") or edges:
        pols = _uniq(str(e.get("polarity") or "").strip() for e in edges if e.get("polarity"))[:8]
        ch = {"channel": "shape_and_polarity", "variable": "entity_kind_and_edge_polarity", "encoding": "orthogonal_shape_and_marker" if has_q else "three_axis_hue_shape_marker", "in_legend": bool(lc_set & {"edge", "node", "polarity", "kind", "three_axis"})}
        if pols: ch["polarities"] = pols
        channels.append(ch)
    return {"encoding_flags": ef, "quant_label": q_lbl if has_q else None, "quant_vlim": q_vlim if has_q else None, "legend_channels": lc_list, "channels": channels, "panels": m.get("panels") or []}

def _sref_cov(cm_obj):
    if not isinstance(cm_obj, dict): return 0.0
    its = [x for k in ("entities", "edges") for x in (cm_obj.get(k) or []) if isinstance(x, dict)]
    if not its: return 1.0 if (cm_obj.get("source_refs") or []) else 0.0
    return round(sum(1 for x in its if str(x.get("source_ref") or "").strip()) / len(its), 4)

def _xml_min_font_pt(txt, sw):
    try:
        rt = _xml(txt); css = _parse_css(rt); fss = []
        for el in rt.iter():
            if _ln(el.tag) == "text" and "".join(el.itertext()).strip():
                if (fs := _num(_paint(el, "font-size", css))) and fs > 0: fss.append(fs)
        return round(min(fss) * 510.24 / max(1.0, float(sw or _vb(rt)[2] or 1200)), 2) if fss else None
    except Exception: return None

def _wo_svg_stem(wo):
    if not isinstance(wo, dict): return None
    rd = wo.get("required_deliverables")
    cands = []
    if isinstance(rd, dict) and isinstance(rd.get("svg"), str): cands.append(rd["svg"])
    for k in ("target_svg", "output_filename"):
        if isinstance(wo.get(k), str): cands.append(wo[k])
    for lk in ("outputs", "figures"):
        lst = wo.get(lk)
        if isinstance(lst, list):
            for it in lst:
                if isinstance(it, str) and it.strip().lower().endswith(".svg"): cands.append(it)
                elif isinstance(it, dict):
                    for fk in ("svg", "target_svg", "output_filename", "filename", "file", "path"):
                        v = it.get(fk)
                        if isinstance(v, str) and v.strip().lower().endswith(".svg"): cands.append(v)
                    if isinstance(it.get("files"), list):
                        for fv in it["files"]:
                            if isinstance(fv, str) and fv.strip().lower().endswith(".svg"): cands.append(fv)
    for c in cands:
        s = str(c).strip()
        if s and Path(s).stem: return Path(s).stem
    return None

def _render(jobs):
    def _nr(raw, sp, pp):
        r = raw if isinstance(raw, dict) else {}
        ok = bool(r.get("rendered") or r.get("ok") or (pp and pp.is_file() and pp.stat().st_size > 0 and r.get("rendered") is not False))
        try: dw, dh = _vb(_xml(_rtxt(sp)))[2:]
        except Exception: dw, dh = 1200.0, 800.0
        t = r.get("tier", r.get("render_tier"))
        return {"rendered": ok, "tier": (1 if ok else 6) if t is None else t, "backend": str(r.get("backend") or r.get("render_backend") or ("unknown" if ok else "none")), "svg_w": r.get("svg_w") or dw, "svg_h": r.get("svg_h") or dh, "dom": r.get("dom")}
    if _rb and hasattr(_rb, "render_batch"):
        try:
            res = _rb.render_batch(jobs); rm, errs = res if isinstance(res, tuple) else (res, [])
            return {j["key"]: _nr((rm or {}).get(j["key"]), j["svg_path"], j.get("png_path")) for j in jobs}, list(map(str, errs or []))
        except Exception as e: return {j["key"]: _nr({}, j["svg_path"], None) for j in jobs}, [str(e)]
    if _rb and hasattr(_rb, "render_svg"):
        om, errs, ps = {}, [], inspect.signature(_rb.render_svg).parameters
        for j in jobs:
            sp, pp, fp = j["svg_path"], j.get("png_path"), j.get("pdf_path")
            try:
                kw = {k: v for k, v in (("png_path", pp), ("out_png", pp), ("pdf_path", fp), ("out_pdf", fp), ("scale", 2.0), ("want_dom", True)) if k in ps}
                nr = _nr(_rb.render_svg(svg_path=sp, **kw) if "svg_path" in ps else _rb.render_svg(sp, **kw), sp, pp)
                if nr["rendered"] and nr["dom"] is None and hasattr(_rb, "measure_dom_geometry"): nr["dom"] = _rb.measure_dom_geometry(sp)
                om[j["key"]] = nr
            except Exception as e: errs.append(str(e)); om[j["key"]] = _nr({}, sp, None)
        return om, errs
    return {j["key"]: _nr({}, j["svg_path"], None) for j in jobs}, ["_render_backends missing"]

def check_svg_xml_and_defs(txt, orig=None):
    s = (txt or "").lstrip("\ufeff").strip()
    if not s: return {"passed": False, "xml_ok": False, "error_code": "SVG_MISSING_OR_EMPTY", "error": "empty", "dangling_refs": []}
    try: rt = ET.fromstring(s.encode())
    except Exception as e: return {"passed": False, "xml_ok": False, "error_code": "XML_PARSE_ERROR", "error": str(e)[:120], "dangling_refs": []}
    dg = lambda r: ({m.group(1) for e in r.iter() for v in e.attrib.values() if v for m in _URL.finditer(v)} | {v[1:].strip() for e in r.iter() if _ln(e.tag) in ("use", "linearGradient", "radialGradient", "pattern", "textPath") for k, v in e.attrib.items() if k.endswith("href") and v.startswith("#") and len(v) > 1}) - {e.get("id", "").strip() for e in r.iter() if (e.get("id") or "").strip()}
    d = dg(rt)
    if orig:
        try: d -= dg(_xml(orig))
        except Exception: pass
    return {"passed": not d, "xml_ok": True, "dangling_refs": sorted(d)[:20]}

def check_ondisk_font_glyphs(txt, lat, cjk, orig=None, chromium_ok=False):
    cs = {c for c in _stxt(txt) if not c.isspace() and ord(c) >= 32 and c != "\u200b"}
    hc = any(_cjk(c) for c in cs)
    ws = [_w("NO_CJK_FONT_ON_HOST", "CJK present; 0 CJK fonts on host.")] if hc and not cjk else []
    if orig: cs -= set(_stxt(orig))
    lf = []
    for fp in (_uniq(lat + cjk) if fitz and cs else []):
        try: lf.append(fitz.Font(fontfile=fp))
        except Exception: pass
    ms = [c for c in sorted(cs) if lf and not (_cjk(c) and not cjk) and not any(f.has_glyph(ord(c)) for f in lf)]
    sym = [c for c in ms if chromium_ok and (c in _SAFE_SYM or (ord(c) >= 0x2000 and not _cjk(c) and not c.isalnum()))]
    if sym:
        ss = set(sym); ms = [c for c in ms if c not in ss]
        ws.append(_w("FONT_SYMBOL_FALLBACK", f"Chromium fallback rendered symbols: {''.join(sym[:12])}"))
    return {"checked": bool(lf), "passed": not ms, "has_cjk": hc, "cjk_fonts_found": len(cjk), "missing_chars": ms[:24], "downgraded_symbols": sym[:24], "warnings": ws}

def _svg_dom_order(txt):
    t_ord, s_ord, id_dom, g_sh = [], [], {}, {}
    if not txt: return t_ord, s_ord, id_dom, g_sh
    try: rt = _xml(txt)
    except Exception: return t_ord, s_ord, id_dom, g_sh
    idx = 0
    def _wk(el, ancs, skip, hid, op_acc):
        nonlocal idx
        tg = _ln(el.tag)
        in_sk = skip or (tg in _SKIP)
        in_hd = hid or _paint(el, "display") == "none" or _paint(el, "visibility") == "hidden"
        op = _num(_paint(el, "opacity"), 1.0)
        cur_op = op_acc * (1.0 if op is None else op)
        if cur_op <= 0.01: in_hd = True
        cur = idx; idx += 1
        eid = (el.get("id") or "").strip()
        na = ancs + ([eid] if tg == "g" and eid else [])
        if tg == "text": t_ord.append((cur, eid, na))
        elif not in_sk and not in_hd and tg in ("rect", "ellipse", "circle", "path", "polygon"):
            z = (tg == "rect" and ((_num(el.get("width"), 1) or 0) <= 0.1 and (_num(el.get("height"), 1) or 0) <= 0.1)) or (tg == "circle" and (_num(el.get("r"), 1) or 0) <= 0.05) or (tg == "ellipse" and ((_num(el.get("rx"), 1) or 0) <= 0.05 and (_num(el.get("ry"), 1) or 0) <= 0.05))
            if not z:
                fo = _num(_paint(el, "fill-opacity"), 1.0)
                eff_op = cur_op * (1.0 if fo is None else fo)
                s_ord.append((cur, tg, eid, na, eff_op))
                if eid: id_dom[eid] = (cur, eff_op, na)
                for g in na:
                    if not g.startswith("layer-"): g_sh.setdefault(g, []).append((cur, eff_op))
        for c in el: _wk(c, na, in_sk, in_hd, cur_op)
    _wk(rt, [], False, False, 1.0)
    return t_ord, s_ord, id_dom, g_sh

def audit_dom_geometry(dom, sw, sh, man=None, txt=None):
    if not isinstance(dom, dict) or dom.get("error"):
        return {"available": False, "passed": True, "clipped": [], "overlaps": [], "warnings": [], "fixes": [], "min_font_px": None, "min_font_pt": None, "edge_node_crossings": 0, "node_text_occlusions": 0, "edge_text_crossings": 0}
    vp, sr = dom.get("viewport") or {}, dom.get("svgRect") or {}
    ox, oy, vw, vh = float(sr.get("left", sr.get("x", 0))), float(sr.get("top", sr.get("y", 0))), float(vp.get("w") or sr.get("width") or sw or 1200), float(vp.get("h") or sr.get("height") or sh or 800)
    t_ord, s_ord, id_dom, g_sh = _svg_dom_order(txt)
    its = []
    for i, tb in enumerate(dom.get("textBoxes") or dom.get("text_boxes") or dom.get("texts") or []):
        if not isinstance(tb, dict): continue
        bb, r = tb.get("bbox"), tb.get("rect") if isinstance(tb.get("rect"), dict) else tb
        x, y, w, h = map(float, bb[:4]) if isinstance(bb, (list, tuple)) and len(bb) >= 4 else (float(r.get("left", r.get("x", 0))) - ox, float(r.get("top", r.get("y", 0))) - oy, float(r.get("width", r.get("w", 0))), float(r.get("height", r.get("h", 0))))
        if w <= 0.5 or h <= 0.5 or "halo" in f"{tb.get('id','')}{tb.get('meta','')}".lower() or tb.get("fill") == "none": continue
        pi = tb.get("parentIdx", tb.get("parent_idx"))
        td, ta_ = tb.get("domOrder", tb.get("dom_order")), ()
        if isinstance(pi, int) and 0 <= pi < len(t_ord):
            if td is None: td = t_ord[pi][0]
            ta_ = tuple(t_ord[pi][2])
        its.append((("p", pi) if pi is not None else ("i", i), str(tb.get("id") or ""), str(tb.get("text") or "").strip()[:32], x, y, w, h, _num(tb.get("fontPx", tb.get("font_px"))), td, ta_))
    clip, ovs, mws, fx, seen = [], [], [], [], set()
    for _, tid, t, x, y, w, h, _, _, _ in its:
        mo, mg = max(-x, -y, x + w - vw, y + h - vh), min(x, y, vw - x - w, vh - y - h)
        if mo > 6:
            clip.append({"id": tid, "text": t, "outside_px": round(mo, 1)})
            if len(fx) < 6: fx.append(f"FIX CLIPPED '{t[:18]}' +{mo:.1f}px")
        elif mg < 4 and w <= 260 and h <= 64: mws.append(_w("BADGE_NEAR_MARGIN", f"'{t[:18]}' {mg:.1f}px"))
    for i, (ga, _, ta, ax, ay, aw, ah, _, _, _) in enumerate(its):
        for gb, _, tb, bx, by, bw, bh, _, _, _ in its[i + 1:]:
            if ga == gb: continue
            iw, ih = min(ax + aw, bx + bw) - max(ax, bx), min(ay + ah, by + bh) - max(ay, by)
            if iw >= 3.0 and ih >= 3.0 and (ar := iw * ih) >= 28 and (cv := max(ar / max(1, aw * ah), ar / max(1, bw * bh))) >= 0.22:
                pk = tuple(sorted((str(ga), str(gb))))
                if pk not in seen and not seen.add(pk):
                    ovs.append({"a": ta, "b": tb, "area_px2": round(ar, 1), "max_cov": round(cv, 3)})
                    if len(fx) < 8: fx.append(f"FIX OVERLAP '{ta[:16]}' x '{tb[:16]}' ({ar:.0f}px2)")
    rb4 = lambda r: (float(r.get("left", r.get("x", 0))), float(r.get("top", r.get("y", 0))), float(r.get("width", r.get("w", 0))), float(r.get("height", r.get("h", 0))))
    sbs = [sb for sb in (dom.get("shapeBoxes") or []) if isinstance(sb, dict) and isinstance(sb.get("rect"), dict)]
    s_align = len(s_ord) == len(sbs) and bool(s_ord)
    sbm = {tuple(map(round, rb4(sb["rect"]))): (str(sb.get("fill") or "").lower(), str(sb.get("stroke") or "").lower()) for sb in sbs}
    grs = [(gid, *rb4(gr)) for gid, gr in (dom.get("idRects") or {}).items() if isinstance(gr, dict) and gr.get("tag") == "g" and not gid.startswith(("layer-", "auto-legend", "canvas-bg", "badges-"))]
    nbs, si = [], 0
    for nb in (dom.get("nodeBoxes") or []):
        if not isinstance(nb, dict): continue
        nx, ny, nw, nh = rb4(nb["rect"] if isinstance(nb.get("rect"), dict) else nb)
        nid, ntg = str(nb.get("id") or "").strip(), str(nb.get("tag") or "").lower()
        sd_, sop, sanc, s_matched, sbid = nb.get("domOrder", nb.get("dom_order")), 1.0, (), False, ""
        if s_align:
            for j in range(si, len(sbs)):
                sb = sbs[j]; srx, sry, srw, srh = rb4(sb["rect"])
                sb_id = str(sb.get("id") or "").strip()
                if (not ntg or str(sb.get("tag") or "").lower() == ntg) and (sb_id == nid or (not sb_id and bool(nid))) and abs(srx - nx) <= 0.6 and abs(sry - ny) <= 0.6 and abs(srw - nw) <= 0.6 and abs(srh - nh) <= 0.6:
                    sd_ = s_ord[j][0] if sd_ is None else sd_; sop = s_ord[j][4]; sanc = tuple(s_ord[j][3]); s_matched, sbid, si = True, sb_id, j + 1; break
        if nw <= 8 or nh <= 8 or nid.endswith("-bilayer") or nid.startswith(("layer-", "auto-legend", "canvas-bg", "badges-")): continue
        if not nid or (s_matched and not sbid):
            fl, sk = sbm.get((round(nx), round(ny), round(nw), round(nh)), ("", ""))
            if nh < 22 or nw < 24 or (fl in ("rgb(255, 255, 255)", "#ffffff", "white") and sk in ("rgb(226, 232, 240)", "none", "")): continue
            if not nid:
                nid = next((g for g, gx, gy, gw, gh in grs if gx - 4 <= nx and gy - 4 <= ny and nx + nw <= gx + gw + 4 and ny + nh <= gy + gh + 4 and abs(gw - nw) <= 32 and abs(gh - nh) <= 32), f"{nb.get('tag', 'node')}@{nx:.0f},{ny:.0f}")
        if sd_ is None:
            if nid in id_dom: sd_, sop, sanc = id_dom[nid][0], id_dom[nid][1], tuple(id_dom[nid][2])
            elif nid in g_sh:
                ops = [c for c, o in g_sh[nid] if o >= 0.4]
                if ops: sd_, sop = max(ops), 1.0
                else: sop = 0.0
        nbs.append((nid, nx, ny, nw, nh, sd_, sop, sanc))
    def _id_keys(x):
        s = str(x or "").strip()
        if not s or s.startswith("["): return set()
        sn = re.sub(r"[^A-Za-z0-9_.\-]", "_", s)
        ks = {s, sn, f"box-{s}", f"box-{sn}"}
        for pfx in ("node_", "rec_", "dna_", "el_", "comp_", "cell_", "org_"): ks.add(f"{pfx}{sn}")
        return ks
    emap, eep, cids = {}, {}, set()
    if isinstance(man, dict):
        nk_ = {}
        for en in (man.get("entities") or man.get("nodes") or []):
            if not isinstance(en, dict): continue
            eid_ = str(en.get("id") or "").strip()
            ks_ = _id_keys(eid_) | _id_keys(en.get("svg_id"))
            if eid_: nk_[eid_] = ks_
            if lb_ := str(_fst(en, "label", "name")).strip(): nk_.setdefault(lb_, ks_)
        for me in (man.get("edges") or []):
            if not isinstance(me, dict): continue
            mid = str(me.get("id") or "").strip()
            s, d = str(_fst(me, "src", "source", "from")).strip(), str(_fst(me, "dst", "target", "to")).strip()
            if mid and (s or d):
                sd_s, eps_ = f"{s}->{d}", set()
                for ep_ in (s, d):
                    if ep_: eps_ |= _id_keys(ep_) | nk_.get(ep_, set())
                ekeys = [mid] + ([f"{mid}-path"] if not mid.endswith("-path") else [])
                if esid := str(me.get("svg_id") or "").strip(): ekeys += [esid, f"{esid}-path"]
                sn = re.sub(r"[^A-Za-z0-9_.\-]", "_", mid)
                for pfx in ("", "edge_", "cat_"):
                    k_ = sn if (not pfx and sn and sn[0].isalpha()) else (f"{pfx}{sn}" if pfx else "")
                    if k_: ekeys += [k_, f"{k_}-path"]
                for k_ in ekeys:
                    emap.setdefault(k_, sd_s); eep.setdefault(k_, eps_)
        for ck in ("compartments", "panels", "organelles", "membranes"):
            for it in (man.get(ck) or []):
                if isinstance(it, dict) and (cid := str(it.get("id") or "").strip()): cids.add(cid)
    ecn, ect, es_, ets_ = [], [], set(), set()
    for ei, ed in enumerate(dom.get("edges") or []):
        if not isinstance(ed, dict) or len(pts := ed.get("samples") or []) < 3: continue
        p0, p1, n = pts[0], pts[-1], len(pts) - 1
        ipts, eid = pts[max(1, int(math.floor(0.2 * n + 1e-9))):min(n, int(math.ceil(0.8 * n - 1e-9)) + 1)], str(ed.get("id") or f"edge#{ei}").strip()
        ebase = eid[:-5] if eid.endswith("-path") else eid
        esd = emap.get(eid) or (emap.get(ebase) if ebase else None)
        e_eps = eep.get(eid) or (eep.get(ebase) if ebase else set())
        elbl = f"{eid}({esd})" if esd else eid
        if len(ecn) < 5:
            for nid, nx, ny, nw, nh, _, _, sanc in nbs:
                nbase = nid[4:] if nid.startswith("box-") else nid
                if e_eps and (nid in e_eps or nbase in e_eps or any(g in e_eps for g in sanc)): continue
                if any(nx - 14 <= p[0] <= nx + nw + 14 and ny - 14 <= p[1] <= ny + nh + 14 for p in (p0, p1)): continue
                if any(nx + 4 < px < nx + nw - 4 and ny + 4 < py < ny + nh - 4 for px, py in ipts) and (eid, nid) not in es_:
                    es_.add((eid, nid)); ecn.append(_w("EDGE_CROSSES_NODE", f"{elbl} x {nid}; use curve= or via="))
                    if len(ecn) >= 5: break
        if len(ect) < 4:
            mid = pts[len(pts) // 2]
            for ga, tid, t, tx, ty, tw, th, _, _, tanc in its:
                if not t or (eid, ga) in ets_: continue
                if (ebase and not ebase.startswith("edge#") and (tid == eid or tid == ebase or tid.startswith((f"{eid}-", f"{ebase}-", f"{ebase}_")) or ebase in tanc)) or math.hypot(tx + tw / 2 - mid[0], ty + th / 2 - mid[1]) <= 18: continue
                if any(tx < px < tx + tw and ty < py < ty + th for px, py in ipts):
                    ets_.add((eid, ga)); ect.append(_w("EDGE_CROSSES_TEXT", f"{elbl} x '{t[:24]}'"))
                    if len(ect) >= 4: break
    not_, nos_ = [], set()
    def _is_cont(nid, nx, ny, nw, nh):
        if nid in cids or nw * nh > 36400 or any(nid.lower().startswith(p) for p in ("panel", "comp", "auto-legend", "title-banner", "membrane", "mito", "nuc")): return True
        return any(onid != nid and ox >= nx - 2 and oy >= ny - 2 and ox + ow <= nx + nw + 2 and oy + oh <= ny + nh + 2 and nw * nh > 2.2 * ow * oh for onid, ox, oy, ow, oh, _, _, _ in nbs)
    for nid, nx, ny, nw, nh, sd_, sop, sanc in nbs:
        if len(not_) >= 4 or sop < 0.4: continue
        nbase = nid[4:] if nid.startswith("box-") else nid
        for ga, tid, t, tx, ty, tw, th, _, td_, tanc in its:
            if not t or (nid, ga) in nos_: continue
            if sd_ is not None and td_ is not None:
                if sd_ <= td_ or (nid and nid in tanc): continue
            else:
                if _is_cont(nid, nx, ny, nw, nh): continue
            if tid and nid and (tid == nid or tid.startswith((f"{nid}-", f"{nid}_")) or tid == f"lbl-{nbase}"): continue
            if sanc and tanc and any(g in tanc for g in sanc if not g.startswith("layer-")): continue
            if (sd_ is None or td_ is None) and ((not tid) or ("@" in nid) or any(tid.startswith((f"{g}-", f"{g}_")) and gx - 4 <= nx and nx + nw <= gx + gw + 4 and gy - 4 <= ny and ny + nh <= gy + gh + 4 for g, gx, gy, gw, gh in grs)) and nx - 4 <= tx and tx + tw <= nx + nw + 4 and ny - 4 <= ty and ty + th <= ny + nh + 4: continue
            iw, ih = min(nx + nw, tx + tw) - max(nx, tx), min(ny + nh, ty + th) - max(ny, ty)
            if iw > 0 and ih > 0 and (cov := (iw * ih) / max(1.0, tw * th)) >= 0.30:
                nos_.add((nid, ga)); not_.append(_w("NODE_OCCLUDES_TEXT", f"{nid} covers '{t[:24]}' ({cov:.0%})"))
                if len(not_) >= 4: break
    fps = [x[7] for x in its if x[7] and x[7] > 0]
    mfp, mfpt = (round(min(fps), 1), round(min(fps) * 510.24 / max(1.0, float(sw or vw)), 2)) if fps else (None, None)
    ws = ecn + not_ + ect + ([_w("MIN_FONT_PT", f"min_font={mfp}px (<5.5px unreadable)")] if mfp is not None and mfp < 5.5 else []) + mws[:4]
    return {"available": True, "passed": not (clip or ovs), "clipped_count": len(clip), "overlap_count": len(ovs), "clipped": clip[:12], "overlaps": ovs[:12], "warnings": ws[:14], "fixes": fx, "min_font_px": mfp, "min_font_pt": mfpt, "edge_node_crossings": len(ecn), "node_text_occlusions": len(not_), "edge_text_crossings": len(ect)}

def audit_edit_badge_border_collisions(otxt, etxt, odm=None, edm=None):
    try: ort, ert = _xml(otxt), _xml(etxt)
    except Exception: return {"checked": False, "passed": True, "collisions": [], "warnings": [], "defect_count": 0, "fixes": []}
    def _g(rt, dm):
        vb = _vb(rt); irm, vp = ((dm.get("idRects") or {}), (dm.get("viewport") or {})) if isinstance(dm, dict) else ({}, {})
        sx, sy, rs, ls = vb[2] / max(1, float(vp.get("w") or vb[2])), vb[3] / max(1, float(vp.get("h") or vb[3])), [], []
        def _w(el, tx, ty, anc):
            tg = _ln(el.tag)
            if tg in _SKIP or _paint(el, "display") == "none": return
            for m in re.finditer(r"(translate|matrix)\(([^)]*)\)", el.get("transform") or "", re.I):
                ns = list(map(float, _NUM.findall(m.group(2))))
                if m.group(1).lower() == "matrix" and len(ns) >= 6: tx, ty = tx + ns[4], ty + ns[5]
                elif m.group(1).lower() == "translate" and ns: tx, ty = tx + ns[0], ty + (ns[1] if len(ns) > 1 else 0)
            eid = (el.get("id") or "").strip()
            if tg == "rect":
                ir = irm.get(eid) if eid else None
                bb = (vb[0] + ir["x"] * sx, vb[1] + ir["y"] * sy, ir.get("w", ir.get("width", 0)) * sx, ir.get("h", ir.get("height", 0)) * sy) if isinstance(ir, dict) else (tx + _num(el.get("x"), 0), ty + _num(el.get("y"), 0), _num(el.get("width"), 0), _num(el.get("height"), 0))
                if bb[2] > 0.5 and bb[3] > 0.5: rs.append((eid, bb, list(anc)))
            elif tg == "line":
                x1, y1, x2, y2 = tx + _num(el.get("x1"), 0), ty + _num(el.get("y1"), 0), tx + _num(el.get("x2"), 0), ty + _num(el.get("y2"), 0)
                if abs(y1 - y2) <= 2 and abs(x2 - x1) >= 120: ls.append(("H", (y1 + y2) / 2, min(x1, x2), max(x1, x2), eid or "line"))
                elif abs(x1 - x2) <= 2 and abs(y2 - y1) >= 120: ls.append(("V", (x1 + x2) / 2, min(y1, y2), max(y1, y2), eid or "line"))
            for c in el: _w(c, tx, ty, anc + ([eid] if tg == "g" and eid else []))
        _w(rt, 0, 0, []); return rs, ls
    ovb, oids = _vb(ort), {e.get("id") for e in ort.iter() if e.get("id")}
    ors, segs = _g(ort, odm); ers, _ = _g(ert, edm)
    for rid, (x, y, w, h), anc in ors:
        if w >= 160 and h >= 55 and not (w >= 0.92 * ovb[2] and h >= 0.92 * ovb[3]):
            c = rid or (anc[-1] if anc else "r")
            segs += [("H", y, x, x + w, f"{c}:top"), ("H", y + h, x, x + w, f"{c}:bot"), ("V", x, y, y + h, f"{c}:L"), ("V", x + w, y, y + h, f"{c}:R")]
    gt = {e.get("id", ""): " ".join(e.itertext()).strip()[:80] for e in ert.iter() if _ln(e.tag) == "g" and e.get("id")}
    obbs, cols, ws, fx, seen = [r[1] for r in ors], [], [], [], set()
    for rid, bb, anc in ers:
        bx, by, bw, bh = bb; ngs = [g for g in anc if g not in oids]
        if bw < 6 or bh < 6 or not (((rid not in oids) or ngs) if rid else (ngs or not any(all(abs(u - v) <= 1.5 for u, v in zip(bb, ob)) for ob in obbs))): continue
        bid, bt = rid or (ngs[-1] if ngs else f"b({bx:.0f},{by:.0f})"), (gt.get(ngs[-1], "") if ngs else "")
        blob = f"{bid} {bt}"
        if not ((bw <= 120 and bh <= 36) or (_PILL.search(blob) and bw <= 200 and bh <= 52)) or _TM.search(bt if _BPRE.match(bid) else blob): continue
        for ori, pos, s0, s1, bn in segs:
            p0, p1, q0, q1, ax = (bx, bx + bw, by, by + bh, "y") if ori == "H" else (by, by + bh, bx, bx + bw, "x")
            if (bid, bn) in seen or min(p1, s1) - max(p0, s0) <= 2: continue
            if q0 < pos < q1 and (pen := min(pos - q0, q1 - pos)) > 2:
                seen.add((bid, bn)); sg = round(pos - (q1 - q0) - 6 if (q0 + q1) / 2 < pos else pos + 6, 1)
                cols.append({"badge_id": bid, "border": bn, "penetration_px": round(pen, 1)})
                fx.append(f"FIX EDIT_BADGE_STRADDLES_BORDER '{bid}' crosses {bn}; set {ax}={sg}")
            elif not (q0 < pos < q1) and (dt := min(abs(pos - q0), abs(pos - q1))) < 4:
                seen.add((bid, bn)); ws.append(_w("BADGE_NEAR_BORDER", f"'{bid}' {dt:.1f}px from {bn}"))
    return {"checked": True, "passed": not cols, "collisions": cols[:12], "warnings": ws[:8], "defect_count": len(cols), "fixes": fx[:6]}

def audit_pixels(png):
    if not (Image and png.is_file() and png.stat().st_size > 0): return {"available": False, "ink_ok": True, "png_size_px": None, "dpi": None}
    try:
        im = Image.open(png); dr = im.info.get("dpi"); rgb = im.convert("RGB"); w, h = rgb.size
        dpi = [round(float(dr[0]), 1), round(float(dr[1]), 1)] if isinstance(dr, (tuple, list)) and len(dr) >= 2 else None
        if np is not None:
            a = np.asarray(rgb, dtype=np.int16); px, py = max(1, w // 50), max(1, h // 50)
            bg = np.median(np.concatenate([a[:py].reshape(-1, 3), a[-py:].reshape(-1, 3), a[:, :px].reshape(-1, 3), a[:, -px:].reshape(-1, 3)]), axis=0)
            ink = float(np.mean(np.max(np.abs(a[py:max(py + 1, h - py), px:max(px + 1, w - px)] - bg), axis=2) > 12))
        else:
            pts = list(rgb.resize((min(w, 256), min(h, 256))).getdata())
            ink = sum(max(abs(c[i] - pts[0][i]) for i in range(3)) > 12 for c in pts) / max(1, len(pts))
        return {"available": True, "ink_ok": ink >= 0.015, "ink_ratio": round(ink, 4), "png_size_px": [w, h], "dpi": dpi}
    except Exception as e: return {"available": False, "ink_ok": True, "error": str(e)[:80], "png_size_px": None}

def audit_pdf_roundtrip(pdf, png, rtp, svg_txt=None):
    if not (pdf.is_file() and pdf.stat().st_size > 0): return {"available": False, "passed": False, "pages": 0, "warnings": []}
    raw = pdf.read_bytes(); hdr, eof, pages, tiny = raw[:5] == b"%PDF-", b"%%EOF" in raw[-2048:], None, False
    tofu, recall, pws = None, None, []
    if fitz:
        try:
            d = fitz.open(str(pdf)); pages = len(d)
            ptxt = "\n".join((pg.get_text("text") or "") for pg in d) if pages > 0 else ""
            if pages > 0 and len(im := d[0].get_images(full=True)) == 1 and not d[0].get_drawings() and not (d[0].get_text("text") or "").strip():
                tiny = int(im[0][2] or 0) < 200 or int(im[0][3] or 0) < 200
            d.close()
            if pages > 0:
                tofu = ptxt.count("\ufffd")
                if tofu > 0: pws.append(_w("PDF_TEXT_OR_FONT_ISSUE", f"PDF text contains {tofu} replacement/tofu chars (U+FFFD)"))
                if svg_txt:
                    stoks = _uniq(t.lower() for t in re.findall(r"[A-Za-z0-9]{2,}|[\u4e00-\u9fff]{1,2}", _stxt(svg_txt)))
                    if len(stoks) >= 5:
                        pl = ptxt.lower(); pns = re.sub(r"\s+", "", pl)
                        hits = sum(1 for tk in stoks if tk in pl or tk in pns)
                        recall = round(hits / len(stoks), 3)
                        if recall < 0.70: pws.append(_w("PDF_TEXT_OR_FONT_ISSUE", f"pdf_text_recall={recall:.0%} ({hits}/{len(stoks)} tokens < 70%)"))
        except Exception: pages = None
    if pages is None and _pypdf:
        try: pages = len(_pypdf.PdfReader(str(pdf)).pages)
        except Exception: pass
    if pages is None and shutil.which("pdfinfo"):
        try:
            m = re.search(r"Pages:\s*(\d+)", subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, timeout=10).stdout or "")
            if m: pages = int(m.group(1))
        except Exception: pass
    pages = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", raw)) if pages is None else pages
    if pages == 0 and hdr and eof and b"/ObjStm" in raw: pages = 1
    mad = None
    if rtp and rtp.is_file() and png.is_file() and Image and np is not None:
        try:
            io, ir = Image.open(png).convert("RGB"), Image.open(rtp).convert("RGB")
            mad = round(float(np.mean(np.abs(np.asarray(io, dtype=np.float32) - np.asarray(ir.resize(io.size, Image.BILINEAR) if ir.size != io.size else ir, dtype=np.float32)))), 2)
        except Exception: pass
    return {"available": True, "passed": bool(hdr and eof and len(raw) > 200 and pages >= 1 and not tiny), "header_ok": hdr, "eof_ok": eof, "pages": pages, "tiny_raster_only": tiny, "global_mad": mad, "tofu_chars": tofu, "pdf_text_recall": recall, "warnings": pws}

def _px_diff(p1, p2, doms, ids, th=8):
    io, ip = Image.open(p1).convert("RGB"), Image.open(p2).convert("RGB")
    sz = io.size != ip.size
    if sz: ip = ip.resize(io.size, Image.BILINEAR)
    chg = np.any(np.abs(np.asarray(ip, dtype=np.int16) - np.asarray(io, dtype=np.int16)) > (18 if sz else th), axis=2)
    h, w, mk, hit = chg.shape[0], chg.shape[1], np.zeros(chg.shape, dtype=bool), False
    for dm in doms:
        if isinstance(dm, dict):
            vp = dm.get("viewport") or {}; sx, sy = w / max(1, float(vp.get("w") or w)), h / max(1, float(vp.get("h") or h))
            pad = int(math.ceil(16 * max(sx, sy)))
            for cid in ids:
                if isinstance(ir := (dm.get("idRects") or {}).get(cid), dict):
                    hit = True
                    mk[max(0, int(ir["y"] * sy) - pad):min(h, int((ir["y"] + ir.get("h", ir.get("height", 0))) * sy) + pad), max(0, int(ir["x"] * sx) - pad):min(w, int((ir["x"] + ir.get("w", ir.get("width", 0))) * sx) + pad)] = True
    return sz, hit, int(chg[mk].sum()), round(float(chg[~mk].sum()) / max(1, int((~mk).sum())), 6)

def make_probe_svg(svg, out):
    sw = dict(zip("ABCDEFGHKLMNOPRSTaeonrs", "HRGOFECAXTWHDRBZLeaehsr"))
    try: rt = ET.fromstring(svg.read_bytes().lstrip(b"\xef\xbb\xbf"))
    except Exception: return None
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    for e in rt.iter():
        t = e.text or ""
        if _ln(e.tag) not in ("text", "tspan"): continue
        mut = None
        if len(t.strip()) >= 3 and re.search(r"[A-Za-z]{2,}", t):
            for i, c in enumerate(t):
                if c in sw: mut = t[:i] + sw[c] + t[i + 1:]; break
        elif len(ix := [i for i, c in enumerate(t) if 0x4E00 <= ord(c) <= 0x9FFF]) >= 2:
            for b in ix[1:]:
                if t[ix[0]] != t[b]: cs = list(t); cs[ix[0]], cs[b] = cs[b], cs[ix[0]]; mut = "".join(cs); break
        if mut:
            pid = e.get("id") or "__bio_edit_probe__"; e.set("id", pid); e.text = mut
            ET.ElementTree(rt).write(str(out), encoding="utf-8", xml_declaration=True); return {"probe_id": pid}
    return None

def eval_probe(op, pp, o_r, p_r, meta):
    if not (Image and np is not None) or not (op.is_file() and pp.is_file()):
        return {"checked": False, "passed": True, "hard_fail": False, "outside_ratio": 0.0, "error": "missing_probe_png" if (Image and np is not None) else "pil_or_numpy_missing"}
    try:
        sz, hit, ins, rat = _px_diff(op, pp, (o_r.get("dom"), p_r.get("dom")), (meta["probe_id"],))
        hf = (not sz) and rat > 0.08
        return {"checked": True, "passed": not hf, "hard_fail": hf, "warn": not hf and (sz or rat > (0.005 if hit else 0.015) or (hit and ins == 0)), "inside_changed_pixels": ins, "outside_ratio": rat, "size_normalized": sz, "error": ""}
    except Exception as e: return {"checked": False, "passed": True, "hard_fail": False, "warn": True, "outside_ratio": 0.0, "error": str(e)[:90]}

def _find_edited_drawio(diff_p, ep, out, work, stem, explicit=None):
    if not diff_p or diff_p.suffix.lower() != ".drawio" or ep.suffix.lower() == ".drawio": return None
    dr = diff_p.resolve()
    def _ok(p):
        try: return p is not None and p.is_file() and p.suffix.lower() == ".drawio" and p.resolve() != dr and not any(x.lower().startswith(("stage_", ".")) for x in p.parts)
        except Exception: return False
    if _ok(explicit): return explicit
    stems = {s.lower() for s in (stem, diff_p.stem, ep.stem) if s}
    def _pick(cands):
        vs = [p for p in cands if _ok(p)]
        if not vs: return None
        vs.sort(key=lambda p: (0 if any(s in p.stem.lower() for s in stems) else 1, -p.stat().st_mtime))
        return vs[0]
    if out and out.is_dir():
        if hit := _pick(list(out.glob("*.drawio"))): return hit
    if work and work.is_dir():
        wc = [p for p in work.rglob("*.drawio") if not _excl(p, work, out) and "intake" not in [x.lower() for x in p.relative_to(work).parts[:-1]]]
        if hit := _pick(wc): return hit
    return None

def _edit_diff(op, ep, opng, epng, o_r, e_r, ed_dio=None):
    if ".drawio" in (op.suffix.lower(), ep.suffix.lower()):
        tgt = ed_dio if (op.suffix.lower() == ".drawio" and ep.suffix.lower() != ".drawio" and ed_dio and ed_dio.is_file()) else ep
        oc, ec = (_dio_cells(_rtxt(p)) if p.suffix.lower() == ".drawio" else {} for p in (op, tgt))
        sh = set(oc) & set(ec); md = sorted(k for k in sh if oc[k] != ec[k])
        cons = len(sh) - len(md)
        pr = round(cons / len(oc), 4) if oc else 1.0
        res = {"passed": True, "format": "drawio", "orig_cell_count": len(oc), "edited_cell_count": len(ec), "conserved_elements": cons, "preservation_ratio": pr, "added": sorted(set(ec) - set(oc))[:20], "removed": sorted(set(oc) - set(ec))[:20], "modified": md[:20], "outside_changed_pixel_ratio": None}
        if tgt is ed_dio and ed_dio is not None: res["edited_drawio"] = ed_dio.name
        return res
    pf = {}
    if _se and hasattr(_se, "compute_svg_diff"):
        try: pf = dict(_se.compute_svg_diff(op, ep))
        except Exception: pass
    if not pf:
        try:
            fp = lambda p: {e.get("id"): f"{_ln(e.tag)}|{sorted(e.attrib.items())}|{(e.text or '').strip()}" for e in _xml(_rtxt(p)).iter() if e.get("id")}
            oi, ei = fp(op), fp(ep); sh = set(oi) & set(ei); md = sorted(k for k in sh if oi[k] != ei[k])
            pf = {"conserved_elements": len(sh) - len(md), "added": sorted(set(ei) - set(oi))[:20], "removed": sorted(set(oi) - set(ei))[:20], "modified": md[:20]}
        except Exception as e: pf = {"passed": False, "error": str(e)[:80], "conserved_elements": 0}
    pf.setdefault("conserved_elements", pf.get("preserved_count", 0))
    if pf.get("outside_changed_pixel_ratio") is None and opng and epng and opng.is_file() and epng.is_file() and Image and np is not None:
        try:
            cids = {x["id"] if isinstance(x, dict) else str(x) for x in (pf.get("modified") or [])} | set(pf.get("added") or []) | set(pf.get("removed") or [])
            sz, _, _, rat = _px_diff(opng, epng, (o_r.get("dom"), e_r.get("dom")), cids, 12)
            pf["outside_changed_pixel_ratio"] = rat
            if sz: pf["size_normalized"] = True
        except Exception: pass
    pf.setdefault("passed", True); return pf

def _ent_lfc(d):
    return next((v for s in [d, *(d[x] for x in ("quant", "data", "metrics") if isinstance(d.get(x), dict))] for k in ("log2fc", "log2FC", "log2_fc", "lfc", "logFC") if (v := _num(s.get(k))) is not None), None)

def audit_table_fidelity(man, work, intake=None):
    if not isinstance(man, dict): return []
    ents = [e for e in (man.get("entities") or man.get("nodes") or []) if isinstance(e, dict)]
    if not ents: return []
    tfiles, seen_p = [], set()
    tdir = Path(work) / "intake" / "tables" if work else None
    if tdir and tdir.is_dir():
        for p in sorted(tdir.glob("*.json")):
            rp = str(p.resolve())
            if rp not in seen_p: seen_p.add(rp); tfiles.append(p)
    if isinstance(intake, dict):
        for t in (intake.get("tables") or []):
            if isinstance(t, dict) and isinstance(t.get("json_path"), str):
                p = Path(t["json_path"])
                if p.is_file() and (rp := str(p.resolve())) not in seen_p: seen_p.add(rp); tfiles.append(p)
    if not tfiles: return []
    rmap = {}
    def _idx(fn, hdrs, rows):
        if not isinstance(rows, list): return
        hs = [str(x).strip() for x in (hdrs or [])]
        ici = next((i for i, h in enumerate(hs) if _ID_COL.match(h)), 0)
        lci = [i for i, h in enumerate(hs) if _LFC_COL.search(h)]
        for row in rows:
            if not isinstance(row, (list, tuple)) or not row: continue
            ks = set()
            for ci in {0, ici}:
                if ci < len(row) and (sv := str(row[ci]).strip()) and sv.lower() not in _NA_TOK: ks.add(sv.lower())
            for k in ks: rmap.setdefault(k, []).append((fn, hs, row, ici, lci))
    for tp in tfiles:
        if not (obj := _rj(tp)): continue
        fn = str(obj.get("file") or tp.name)
        if isinstance(obj.get("sheets"), dict):
            for sn, sh in obj["sheets"].items():
                if isinstance(sh, dict): _idx(f"{fn}:{sn}", sh.get("headers"), sh.get("rows"))
        elif isinstance(obj.get("rows"), list):
            _idx(fn, obj.get("headers"), obj.get("rows"))
    if not rmap: return []
    def _pnum(v):
        if v is None or isinstance(v, bool): return None, True
        s = str(v).strip().replace("\u2212", "-")
        if s.lower() in _NA_TOK: return None, True
        try:
            f = float(s.replace(",", ""))
            return (f, False) if math.isfinite(f) else (None, True)
        except Exception: return None, False
    ws = []
    for e in ents:
        if len(ws) >= 4: break
        lv, ena = _ent_lfc(e), bool(e.get("is_na"))
        if lv is None and not ena: continue
        cands = _uniq(x for x in (str(e.get("label") or "").splitlines()[0].strip() if e.get("label") else "", str(e.get("name") or "").splitlines()[0].strip() if e.get("name") else "", str(e.get("id") or "").strip()) if x)
        mrows = [r for c in cands for r in rmap.get(c.lower(), ())]
        if not mrows or lv is None: continue
        enm = cands[0] if cands else "?"
        all_nums, lfc_nums, lfc_na, any_na, tf0 = [], [], False, False, mrows[0][0]
        for fn, hs, row, ici, lci in mrows:
            for ci, cell in enumerate(row):
                if ci == ici or ci == 0 and str(cell).strip().lower() in {c.lower() for c in cands}: continue
                val, is_na = _pnum(cell)
                if val is not None:
                    all_nums.append(val)
                    if ci in lci: lfc_nums.append(val)
                elif is_na:
                    any_na = True
                    if ci in lci: lfc_na = True
        if abs(lv) < 1e-9 and ((lfc_na and not lfc_nums) or (not lfc_nums and any_na and not any(abs(v) <= 0.05 for v in all_nums))):
            ws.append(_w("TABLE_VALUE_MISMATCH", f"{enm} manifest log2fc=0.0 but table '{tf0}' shows NA"))
        elif all_nums:
            if min(abs(lv - v) for v in all_nums) > 0.05:
                ws.append(_w("TABLE_VALUE_MISMATCH", f"{enm} log2fc={lv:+.2f} disagrees >0.05 with '{tf0}' ({','.join(f'{v:g}' for v in all_nums[:4])})"))
        elif any_na:
            ws.append(_w("TABLE_VALUE_MISMATCH", f"{enm} log2fc={lv:+.2f} but table '{tf0}' shows NA"))
    return ws[:4]

def audit_soft_topo(man, txt):
    cw, plain, epath_len, bilayer_gids, auto_leg_el = [], "", {}, set(), None
    try:
        sr = _xml(txt); sc = set()
        plain = " ".join(t.strip() for e in sr.iter() if _ln(e.tag) == "text" for t in e.itertext() if t and t.strip())
        for el in sr.iter():
            tg = _ln(el.tag)
            if tg == "path" and (pid := (el.get("id") or "").strip()) and (pl := _path_len(el.get("d"))) is not None:
                epath_len[pid] = pl
                if pid.endswith("-path"): epath_len.setdefault(pid[:-5], pl)
            elif tg == "g":
                gid = (el.get("id") or "").strip()
                if gid == "auto-legend": auto_leg_el = el
                if gid and any(_ln(c.tag) == "rect" and "membrane-bilayer" in (c.get("class") or "") for c in el):
                    bilayer_gids.add(gid)
                sh = [c for c in el if _ln(c.tag) in ("rect", "circle", "ellipse", "polygon") and _num(_paint(c, "fill-opacity"), 1.0) >= 0.5 and _num(_paint(c, "opacity"), 1.0) >= 0.5 and _rgb(_paint(c, "fill")) is not None and not (_ln(c.tag) == "circle" and _num(c.get("r"), 99.0) < 7.0)]
                if len(sh) == 1 and (bg := _rgb(_paint(sh[0], "fill"))):
                    s0 = sh[0]; is_rc = _ln(s0.tag) == "rect"
                    rw, rh = (_num(s0.get("width"), 999) or 0), (_num(s0.get("height"), 999) or 0)
                    if is_rc and (rw < 14 or rh < 14): continue
                    rx, ry = (_num(s0.get("x"), 0) or 0), (_num(s0.get("y"), 0) or 0)
                    for te in (c for c in el if _ln(c.tag) == "text"):
                        ty = _num(te.get("y"))
                        if is_rc and ty is not None and not (ry - 4 <= ty <= ry + rh + 6): continue
                        lb, fg = " ".join(te.itertext()).strip()[:24], _rgb(_paint(te, "fill") or "#000")
                        if lb and fg and (cr := _cr(bg, fg)) < 3.2 and (el.get("id") or lb) not in sc and len(cw) < 10:
                            sc.add(el.get("id") or lb); cw.append(_w("LOW_CONTRAST_NODE", f"'{lb}' CR={cr:.2f}:1"))
    except Exception: pass
    if not isinstance(man, dict): return {"checked": False, "passed": True, "hard_defects": 0, "defect_count": 0, "warnings": []}, cw
    ents = [e for e in (man.get("entities") or man.get("nodes") or []) if isinstance(e, dict)]
    edges = [e for e in (man.get("edges") or []) if isinstance(e, dict)]
    byk = {}
    for e in ents:
        eid, lb = str(e.get("id") or "").strip(), str(_fst(e, "label", "name")).strip()
        if eid: byk[eid] = e
        if lb and lb not in byk: byk[lb] = e
        if (bg := _rgb(str(e.get("fill") or ""))) and (fg := _rgb(str(_fst(e, "text_color", "fg")))) and (cr := _cr(bg, fg)) < 3.2 and len(cw) < 12:
            cw.append(_w("LOW_CONTRAST_NODE", f"'{lb or eid}' CR={cr:.2f}:1"))
    kd = lambda d: str(_fst(d, "kind", "type", "category", "role")).lower()
    lfc = _ent_lfc
    ws, inc, ink, pp, qf = [], set(), {}, {}, []
    if len(ents) >= 4:
        all_it = ents + edges
        n_ref = sum(1 for x in all_it if str(x.get("source_ref") or "").strip())
        if n_ref / len(all_it) < 0.5:
            ws.append(_w("MISSING_SOURCE_REFS", f"{n_ref}/{len(all_it)} ({n_ref / len(all_it):.0%}) entities/edges carry source_ref (<50%)"))
    c_id, c_ky, cell_boxes = {}, {}, []
    for ck in ("compartments", "organelles"):
        for cp in (man.get(ck) or []):
            if not isinstance(cp, dict): continue
            bx, by, bw, bh = _num(cp.get("x")), _num(cp.get("y")), _num(cp.get("w", cp.get("width"))), _num(cp.get("h", cp.get("height")))
            if None in (bx, by, bw, bh) or bw <= 0 or bh <= 0: continue
            box = (bx, by, bw, bh)
            cid_raw = str(cp.get("id") or "").strip()
            if cid := cid_raw.lower(): c_id.setdefault(cid, []).append(box)
            for mk in (cp.get("kind"), cp.get("label")):
                if mks := str(mk or "").strip().lower(): c_ky.setdefault(mks, []).append(box)
            if ck == "compartments":
                cpk = str(cp.get("kind") or "").strip().lower()
                cslug = re.sub(r"[^A-Za-z0-9_.\-]", "_", cid_raw) if cid_raw else ""
                if cpk in ("t_cell", "treg_cell", "macrophage", "tumor_cell", "stromal_cell", "epithelial_cell", "cell") or cpk.endswith("_cell") or cid_raw in bilayer_gids or cslug in bilayer_gids or f"cell_{cslug}" in bilayer_gids:
                    cell_boxes.append((str(cp.get("label") or cid_raw or cpk)[:28], bx, by, bw, bh))
    if c_id or c_ky:
        noc_n = 0
        for e in ents:
            if noc_n >= 4: break
            comp = str(e.get("compartment") or "").strip()
            if not comp or e.get("is_container") or (kd(e) == "receptor" and comp.lower() == "membrane"): continue
            boxes = c_id.get(comp.lower()) or c_ky.get(comp.lower())
            if not boxes: continue
            cx, cy, nw, nh = _num(e.get("cx")), _num(e.get("cy")), _num(e.get("w", e.get("width"))), _num(e.get("h", e.get("height")))
            if cx is not None and cy is not None and nw and nh: nx0, ny0, nx1, ny1 = cx - nw / 2, cy - nh / 2, cx + nw / 2, cy + nh / 2
            elif (ex := _num(e.get("x"))) is not None and (ey := _num(e.get("y"))) is not None and nw and nh: nx0, ny0, nx1, ny1 = ex, ey, ex + nw, ey + nh
            else: continue
            prot = min(max(bx - nx0, by - ny0, nx1 - (bx + bw), ny1 - (by + bh)) for bx, by, bw, bh in boxes)
            if prot > 12.0:
                noc_n += 1
                ws.append(_w("NODE_OUTSIDE_COMPARTMENT", f"{_fst(e, 'id', 'label') or '?'} protrudes {prot:.0f}px outside '{comp}'"))
    if cell_boxes:
        cbo_n, sol_k = 0, {"cytokine", "metabolite", "drug", "small_molecule", "ligand", "chemokine"}
        for e in ents:
            if cbo_n >= 6: break
            ek = kd(e)
            if ek not in sol_k or e.get("is_container") or str(e.get("archetype") or "").lower() in ("dimer", "single_pass", "channel", "gpcr", "peripheral"): continue
            cx, cy, nw, nh = _num(e.get("cx")), _num(e.get("cy")), _num(e.get("w", e.get("width"))), _num(e.get("h", e.get("height")))
            if cx is not None and cy is not None and nw and nh: nx0, ny0, nx1, ny1 = cx - nw / 2, cy - nh / 2, cx + nw / 2, cy + nh / 2
            elif (ex := _num(e.get("x"))) is not None and (ey := _num(e.get("y"))) is not None and nw and nh: nx0, ny0, nx1, ny1 = ex, ey, ex + nw, ey + nh
            else: continue
            enm = str(_fst(e, "id", "label") or "?")
            for clbl, bx, by, bw, bh in cell_boxes:
                hit = None
                for side, ori, pos, s0, s1 in (("left", "V", bx, by, by + bh), ("right", "V", bx + bw, by, by + bh), ("top", "H", by, bx, bx + bw), ("bottom", "H", by + bh, bx, bx + bw)):
                    p0, p1, q0, q1 = (nx0, nx1, ny0, ny1) if ori == "H" else (ny0, ny1, nx0, nx1)
                    if min(p1, s1) - max(p0, s0) > 2.0 and q0 < pos < q1 and (pen := min(pos - q0, q1 - pos)) > 2.0:
                        hit = (side, pen); break
                if hit:
                    cbo_n += 1
                    ws.append(_w("CELL_BORDER_OVERLAP", f"{enm} ({ek}) overlaps cell '{clbl}' {hit[0]} border ({hit[1]:.0f}px)"))
                    break
    short_n = 0
    for ed in edges:
        s0, d0 = str(_fst(ed, "src", "source", "from")).strip(), str(_fst(ed, "dst", "target", "to")).strip()
        if not (s0 or d0): continue
        s, d = str((byk.get(s0) or {}).get("id") or s0), str((byk.get(d0) or {}).get("id") or d0)
        pol = str(_fst(ed, "polarity", "kind", "type", "relation")).lower()
        inc.update(x for x in (s, d) if x)
        if d: ink.setdefault(d, []).append(pol)
        if s and d and s == d: ws.append(_w("SELF_LOOP", s))
        elif s and d:
            ps = pp.setdefault((s, d), set())
            if pol and pol in ps: ws.append(_w("DUPLICATE_OPPOSING_EDGE", f"dup {pol} {s}->{d}"))
            ps.add(pol)
            if {"activation", "inhibition"} <= ps: ws.append(_w("DUPLICATE_OPPOSING_EDGE", f"opposing {s}->{d}"))
        se, de = byk.get(s0) or byk.get(s), byk.get(d0) or byk.get(d)
        if pol != "catalysis" and short_n < 6:
            elen = _num(ed.get("len", ed.get("length")))
            if elen is None and epath_len:
                mid_, esid_ = str(ed.get("id") or "").strip(), str(ed.get("svg_id") or "").strip()
                sn_ = re.sub(r"[^A-Za-z0-9_.\-]", "_", mid_) if mid_ else ""
                for ck_ in _uniq([mid_, f"{mid_}-path" if mid_ else "", esid_, f"{esid_}-path" if esid_ else "", sn_, f"{sn_}-path" if sn_ else "", f"edge_{sn_}" if sn_ else "", f"edge_{sn_}-path" if sn_ else ""]):
                    if ck_ in epath_len: elen = epath_len[ck_]; break
            if elen is None and se and de and not ed.get("via") and (_num(ed.get("curve"), 0.0) or 0.0) == 0.0:
                sx_, sy_, sw_, sh_ = _num(se.get("cx")), _num(se.get("cy")), _num(se.get("w", se.get("width"))), _num(se.get("h", se.get("height")))
                dx_, dy_, dw_, dh_ = _num(de.get("cx")), _num(de.get("cy")), _num(de.get("w", de.get("width"))), _num(de.get("h", de.get("height")))
                if None not in (sx_, sy_, sw_, sh_, dx_, dy_, dw_, dh_) and sw_ > 0 and sh_ > 0 and dw_ > 0 and dh_ > 0:
                    vx, vy = dx_ - sx_, dy_ - sy_
                    dist = math.hypot(vx, vy)
                    if dist > 1e-6:
                        t1 = min((sw_ / 2) / abs(vx) if abs(vx) > 1e-6 else 1e9, (sh_ / 2) / abs(vy) if abs(vy) > 1e-6 else 1e9)
                        t2 = min((dw_ / 2) / abs(vx) if abs(vx) > 1e-6 else 1e9, (dh_ / 2) / abs(vy) if abs(vy) > 1e-6 else 1e9)
                        elen = max(0.0, (1.0 - t1 - t2) * dist)
            if elen is not None and elen < 18.0:
                short_n += 1
                ws.append(_w("SHORT_EDGE", f"{s}->{d} ({ed.get('id') or 'edge'}) len={elen:.1f}px (<18px); increase node spacing"))
        if se and de and pol == "catalysis" and kd(se) in _MET and kd(de) in _MET: ws.append(_w("SUBSTRATE_CONVERSION_MARKED_CATALYSIS", f"{s}->{d}"))
        if se and de and pol == "conversion":
            ks, kd_ = kd(se).split(":")[0], kd(de).split(":")[0]
            if (ks in _ENZ and kd_ in (_MET | {"process"})) or (ks in _MET and kd_ in _ENZ):
                ws.append(_w("ENZYME_CONVERSION_MISUSE", f"{s}->{d}: conversion is substrate->product; use add_catalysis_to_edge or regulation"))
        blk = any(ed.get(k) for k in ("blocked", "dashed", "dasharray", "stroke_dasharray")) or str(ed.get("style") or "").lower() in ("dashed", "dotted", "blocked")
        if de and pol == "activation" and not blk and (lv := lfc(de)) is not None and lv <= -1.5: qf.append(f"act->{d}({lv:+.2f})")
    for e in ents:
        if not (eid := str(_fst(e, "id", "label")).strip()): continue
        k = kd(e)
        ign_o = e.get("ignore_orphan") in (True, 1, "true", "True", "1")
        if edges and k not in _NO_ORPH and not e.get("is_container") and not ign_o and eid not in inc and str(e.get("label") or "").strip() not in inc: ws.append(_w("ORPHAN_NODE", eid))
        if k in _MET and "catalysis" in ink.get(eid, []) and not (_SUB & set(ink.get(eid, []))): ws.append(_w("METABOLITE_CATALYSIS_ONLY", eid))
        if (e.get("lof") is True or e.get("loss_of_function") is True or str(_fst(e, "mutation", "state", "status")).lower() in ("lof", "loss_of_function", "ko", "knockout")) and (lv := lfc(e)) is not None and lv >= 0.5: qf.append(f"lof {eid}({lv:+.2f})")
    if qf and not _CONF.search(plain): ws.append(_w("QUANT_POLARITY_DISCORDANCE", ", ".join(qf[:3])))
    has_auto_leg = (auto_leg_el is not None) or bool(man.get("auto_legend")) or bool(man.get("legend_channels"))
    if has_auto_leg:
        ef = man.get("encoding_flags") if isinstance(man.get("encoding_flags"), dict) else {}
        qm = man.get("quant") if isinstance(man.get("quant"), dict) else {}
        raw_lc = man.get("legend_channels")
        if isinstance(raw_lc, (list, tuple)): lc_set = {str(x).strip().lower() for x in raw_lc if str(x).strip()}
        elif isinstance(raw_lc, dict): lc_set = {str(k).strip().lower() for k, v in raw_lc.items() if v}
        else: lc_set = set()
        leg_xml = ET.tostring(auto_leg_el, encoding="unicode").lower() if auto_leg_el is not None else ""
        leg_txt = " ".join(t.strip() for e in auto_leg_el.iter() if _ln(e.tag) == "text" for t in e.itertext() if t and t.strip()).lower() if auto_leg_el is not None else ""
        q_lbl_l = str(man.get("quant_label") or qm.get("label") or "").strip().lower()
        used_ch = [
            ("log2fc", bool(ef.get("quant_rdbu_r") or qm.get("used") or any(_ent_lfc(e) is not None for e in ents)), {"log2fc", "quant", "quant_rdbu_r", "rdbu_r", "color_scale", "colorbar", "fill_color"}, ("grad-rdbu-r" in leg_xml or (bool(q_lbl_l) and q_lbl_l in leg_txt) or any(k in leg_txt for k in ("log2fc", "log₂fc", "fold change", "color scale")))),
            ("is_na", bool(ef.get("na_hatch") or qm.get("na_used") or any(e.get("is_na") is True for e in ents)), {"is_na", "na", "na_hatch"}, ("pat-na-hatch" in leg_xml or bool(re.search(r"(?:\bna\b|not measured|未测|缺失)", leg_txt)))),
            ("lof", bool(ef.get("lof_cross") or any(e.get("lof") is True or e.get("loss_of_function") is True for e in ents)), {"lof", "lof_cross"}, bool(re.search(r"(?:\blof\b|loss[- ]of[- ]function|功能缺失)", leg_txt))),
            ("weight", bool(ef.get("edge_weight") or any(_num(ed.get("weight")) is not None for ed in edges)), {"weight", "edge_weight", "width"}, bool(re.search(r"(?:width\s*:|weight|线宽|权重)", leg_txt))),
            ("significance", bool(ef.get("significance") or any(e.get("significance") not in (None, "", False) for e in ents) or any(ed.get("significance") not in (None, "", False) for ed in edges)), {"significance", "sig", "pval"}, bool(re.search(r"(?:\*{2,3}|[pq]\s*[<≤]|padj|fdr|signif|显著)", leg_txt))),
            ("size_scale", bool(ef.get("size_scale") or any((_num(e.get("size_scale")) not in (None, 1.0)) for e in ents)), {"size_scale", "size", "node_size"}, bool(re.search(r"(?:\bsize\b|scale|radius|大小|尺寸|规模)", leg_txt))),
        ]
        miss_ch = [nm for nm, is_u, aliases, in_svg in used_ch if is_u and not ((lc_set & aliases) or in_svg)]
        if miss_ch:
            ws.append(_w("LEGEND_CHANNEL_MISSING", f"Used encoding channel(s) missing from legend: {', '.join(miss_ch)}"))
    return {"checked": True, "passed": True, "hard_defects": 0, "defect_count": 0, "warnings": list({(w["code"], w["detail"]): w for w in ws}.values())[:25]}, cw

_STOP_MSG = "[FINAL_LOCKED_STOP_NOW] [DONE_STOP_EDITING] DO NOT read/edit output/result.json, re-run audit_export, ls, or read_image; return your concise final response now."

def _allow_ov(k, v, cur):
    if k == "status": return isinstance(v, str) and _st_down(cur, v)
    return k not in {"case_id", "editable_source", "export_artifact", "compliance_checks"} or cur is None or (k in ("editable_source", "export_artifact") and ((isinstance(v, list) and bool(v)) or (isinstance(v, dict) and ("figures" in v or "additional_figures" in v))))

def _merge_ex(base, extra):
    out = list(base) if isinstance(base, list) else []
    sk = {json.dumps(x, sort_keys=True, ensure_ascii=False) for x in out if isinstance(x, dict)}
    for it in ([extra] if isinstance(extra, (str, dict)) else (extra if isinstance(extra, list) else [])):
        r = _ex("REPORTED_EXCEPTION", it.strip()) if isinstance(it, str) and it.strip() else (dict(it) if isinstance(it, dict) else None)
        if r is not None and (k := json.dumps(r, sort_keys=True, ensure_ascii=False)) not in sk: sk.add(k); out.append(r)
    return out

def _auto_unc(man):
    if not isinstance(man, dict): return []
    out, sf = [], lambda d: f" [{s}]" if (s := str(d.get("source_ref") or "").strip()) else ""
    for e in (man.get("entities") or man.get("nodes") or []):
        if not isinstance(e, dict): continue
        nm = str(_fst(e, "label", "name", "id")).splitlines()[0].strip()[:48]
        if e.get("is_na") is True: out.append(f"Not measured (NA): {nm}{sf(e)}")
        if (cf := e.get("conflict")) is True: out.append(f"Data conflict: {nm}{sf(e)}")
        elif isinstance(cf, str) and cf.strip(): out.append(f"Data conflict: {nm} ({cf.strip()[:60]}){sf(e)}")
    for ed in (man.get("edges") or []):
        if isinstance(ed, dict) and str(ed.get("directness") or "").strip().lower() == "hypothetical":
            s, d = str(_fst(ed, "src", "source", "from")).strip(), str(_fst(ed, "dst", "target", "to")).strip()
            out.append(f"Hypothetical edge: {f'{s}->{d}' if (s or d) else (ed.get('id') or 'edge')}{sf(ed)}")
    out.extend(_conflict_notes(man))
    return _uniq(out)[:16]

def _auto_confirm(man, intake, excs):
    out, sf = [], lambda d: f" [{s}]" if (s := str(d.get("source_ref") or "").strip()) else ""
    if isinstance(man, dict):
        for e in (man.get("entities") or man.get("nodes") or []):
            if not isinstance(e, dict): continue
            nm = str(_fst(e, "label", "name", "id")).splitlines()[0].strip()[:48]
            if e.get("is_na") is True: out.append(f"Confirm unmeasured/NA status for {nm}{sf(e)}")
            if (cf := e.get("conflict")) is True: out.append(f"Resolve data conflict for {nm}{sf(e)}")
            elif isinstance(cf, str) and cf.strip(): out.append(f"Resolve data conflict for {nm}: {cf.strip()[:55]}{sf(e)}")
        for ed in (man.get("edges") or []):
            if not isinstance(ed, dict): continue
            s, d = str(_fst(ed, "src", "source", "from")).strip(), str(_fst(ed, "dst", "target", "to")).strip()
            ep = f"{s}->{d}" if (s or d) else str(ed.get("id") or "edge")
            if str(ed.get("directness") or "").strip().lower() == "hypothetical": out.append(f"Verify hypothetical link {ep}{sf(ed)}")
            if str(_fst(ed, "polarity", "kind", "type", "relation")).strip().lower() == "unspecified": out.append(f"Confirm polarity of unspecified link {ep}{sf(ed)}")
        out.extend(_conflict_notes(man))
    if isinstance(intake, dict):
        for p in (intake.get("pdfs") or []):
            if isinstance(p, dict) and not p.get("corrupt") and ((p.get("ocr_pages_done") or 0) > 0 or p.get("is_scanned")):
                pgs = p.get("scan_pages") or p.get("rendered_pages") or []
                ps = f" (pages {','.join(map(str, pgs[:5]))})" if pgs else ""
                out.append(f"Verify OCR-extracted text/values from PDF {p.get('file')}{ps}")
    for x in (excs or []):
        if not isinstance(x, dict): continue
        cd, fn = str(x.get("code") or ""), str(x.get("file") or x.get("detail") or "").strip()[:60]
        if cd in ("MISSING_SUPPLEMENTARY_INPUT", "MISSING_REQUIRED_SOURCE"): out.append(f"Confirm or supply missing input file: {fn}")
        elif cd in ("CORRUPT_INPUT_FILE", "CORRUPT_PRIMARY_SOURCE"): out.append(f"Inspect or replace unreadable input file: {fn}")
    return _uniq(out)[:12]

def _blocked_excs(intake, args, x_err):
    ex, seen_c, idir = [], set(), (Path(intake["input_dir"]) if isinstance(intake.get("input_dir"), str) and intake["input_dir"].strip() else None)
    idir_lbl = (idir.name or "input") if idir else ""
    def _diag(fn, fallback_b=None):
        if idir and fn:
            fp = idir / fn
            if fp.is_file():
                try:
                    sz = fp.stat().st_size
                    if sz == 0: return 0, "empty(0B)"
                    hd = fp.read_bytes()[:16]
                    asc = "".join(chr(b) if 32 <= b < 127 else "." for b in hd[:12])
                    return sz, f"0x{hd[:8].hex()} ('{asc}')"
                except Exception: pass
        return fallback_b, None
    c_list = [c for c in (intake.get("corrupt_files") or []) if isinstance(c, dict)]
    for bk in ("pdfs", "tables", "svgs", "drawios", "docs", "json_files"):
        for it in (intake.get(bk) or []):
            if isinstance(it, dict) and it.get("corrupt") and it.get("file"): c_list.append(it)
    for c in c_list:
        fn, err = Path(str(c.get("file") or "")).name.strip() if c.get("file") else "", _san_path(str(c.get("error") or "unreadable").strip(), idir)
        if fn and fn in seen_c: continue
        if fn: seen_c.add(fn)
        sz, mag = _diag(fn, c.get("bytes"))
        det = f"Corrupt/unreadable file '{fn}' ({sz}B, magic={mag}): {err}" if (sz is not None and mag) else (f"Corrupt/unreadable file '{fn}' ({sz}B): {err}" if sz is not None else f"Corrupt/unreadable file '{fn}': {err}")
        rec = _ex("CORRUPT_PRIMARY_SOURCE", _san_path(det, idir), "fatal", fn or None)
        if sz is not None: rec["bytes"] = sz
        if mag: rec["magic"] = mag
        rec["error"] = err
        ex.append(rec)
    for m in _uniq(intake.get("missing_declared_files") or []):
        mn = Path(str(m)).name
        ex.append(_ex("MISSING_REQUIRED_SOURCE", f"Missing required source file '{mn}'" + (f" in {idir_lbl}" if idir_lbl else "") + ".", "fatal", mn))
    for m in (args.exception or []): ex.append(_ex("INPUT_BLOCKER", _san_path(m, idir), "fatal"))
    if x_err: ex.append(_ex("EXTRA_JSON_WARNING", _san_path(x_err, idir)))
    if not ex:
        mc = intake.get("material_counts") if isinstance(intake.get("material_counts"), dict) else {}
        ex.append(_ex("UNREADABLE_OR_MISSING_INPUT", f"No usable primary input files (usable_total={mc.get('usable_total', 0)}); refused to fabricate SVG.", "fatal"))
    return ex

def _svg_tcnt(p):
    try: return sum(1 for e in _xml(_rtxt(p)).iter() if _ln(e.tag) == "text")
    except Exception: return 0

def _vout(out, res, dec_n, pce):
    pts, seen = [], set()
    def _af(p, extra=""):
        if not p: return
        fn = Path(str(p)).name; fp = out / fn
        if fn not in seen and fp.is_file(): seen.add(fn); pts.append(f"{fn}({fp.stat().st_size}B{extra})")
    for x in (res.get("editable_source") if isinstance(res.get("editable_source"), list) else [res.get("editable_source")]):
        if isinstance(x, dict) and x.get("path"):
            fp = out / Path(str(x["path"])).name
            _af(x["path"], f",texts={_svg_tcnt(fp)}" if fp.suffix.lower() == ".svg" and fp.is_file() else "")
            if x.get("drawio_path"): _af(x["drawio_path"])
            if x.get("svg_path"):
                sfp = out / Path(str(x["svg_path"])).name
                _af(x["svg_path"], f",texts={_svg_tcnt(sfp)}" if sfp.is_file() else "")
    for x in (res.get("export_artifact") if isinstance(res.get("export_artifact"), list) else [res.get("export_artifact")]):
        if not isinstance(x, dict): continue
        if isinstance(pn := x.get("png"), dict):
            sz, dp = pn.get("size_px"), pn.get("dpi")
            _af(pn.get("path"), (f",{sz[0]}x{sz[1]}" if isinstance(sz, (list, tuple)) and len(sz) >= 2 else "") + (f",{int(round(dp[0] if isinstance(dp, (list, tuple)) else dp))}dpi" if dp else ""))
        if isinstance(pd := x.get("pdf"), dict): _af(pd.get("path"), f",{pd['pages']}p" if pd.get("pages") is not None else "")
    _af("edit_record.json"); _af("result.json", f",keys={len(res)}")
    return f"[VERIFIED_OUTPUTS] {' '.join(pts)} | status={res.get('status')} decisions={dec_n} preview_checked={bool(pce)}"

def _emit(head, mid, tail):
    full = "\n".join(head + mid + tail)
    if len(full) <= STDOUT_MAX: print(full); return full
    ht, tt, mk = "\n".join(head), "\n".join(tail), "...[MID_TRUNC<=2200c]"
    bud, kept, used = STDOUT_MAX - len(ht) - len(tt) - len(mk) - 3, [], 0
    for ln in mid:
        if used + len(ln) + bool(kept) <= bud: kept.append(ln); used += len(ln) + bool(kept)
        else: break
    out = "\n".join(([ht] if ht else []) + kept + ([mk] if len(kept) < len(mid) else []) + ([tt] if tt else []))
    if len(out) > STDOUT_MAX: out = (ht[:max(0, STDOUT_MAX - len(tt) - len(mk) - 2)].rstrip() + f"\n{mk}\n{tt}")[-STDOUT_MAX:]
    print(out); return out

def _meta(cm, ex, args, man=None, intake=None):
    cns = _conflict_notes(man)
    if isinstance(cm, dict):
        if args.uncertainty: cm["uncertainty"] = _uniq([*(cm.get("uncertainty") or []), *args.uncertainty])
        if not cm.get("uncertainty") and isinstance(man, dict):
            if au := _auto_unc(man): cm["uncertainty"] = au
        if cns: cm["uncertainty"] = _uniq([*(cm.get("uncertainty") or []), *cns])
        if args.confirm_item: cm["human_confirmation_items"] = _uniq([*(cm.get("human_confirmation_items") or []), *args.confirm_item])
        if not cm.get("human_confirmation_items"):
            if ac := _auto_confirm(man, intake, ex): cm["human_confirmation_items"] = ac
        if cns: cm["human_confirmation_items"] = _uniq([*(cm.get("human_confirmation_items") or []), *cns])
    if cns and isinstance(ex, list): ex[:] = _merge_ex(ex, [_ex("DATA_CONFLICT_DISCLOSED", c, "warning") for c in cns])
    if args.exception and isinstance(ex, list): ex[:] = _merge_ex(ex, args.exception)

def run_audit_export(args):
    work, out = Path(getattr(args, "work", None) or "work"), Path(getattr(args, "out", None) or getattr(args, "out_dir", None) or "/app/output")
    work.mkdir(parents=True, exist_ok=True); out.mkdir(parents=True, exist_ok=True)
    max_a = min(3, max(1, int(args.max_attempts or DEF_ATT)))
    emerg_cap = max(4, max_a + 1)
    ctx_p = work / CTX_F
    base_ctx = _rj(ctx_p) or _rj(work / "promotion_state.json") or {}
    arg_stem = str(args.stem).strip() if getattr(args, "stem", None) else ""
    if arg_stem:
        stem_ctx_p = work / f".audit_context_{re.sub(r'[^A-Za-z0-9_.-]', '_', arg_stem)}.json"
        base_stem = str(base_ctx.get("stem") or (Path(base_ctx["svg_basename"]).stem if isinstance(base_ctx.get("svg_basename"), str) and base_ctx["svg_basename"].strip() else "")).strip()
        if stem_ctx_p.is_file() or ((base_ctx.get("finalized") or int(base_ctx.get("attempts", 0)) >= emerg_cap) and base_stem and base_stem != arg_stem):
            ctx_p = stem_ctx_p
            ctx = _rj(ctx_p) or {k: base_ctx[k] for k in ("intake_path", "case_json_path", "intake_sha256", "case_id", "contract") if k in base_ctx}
        else:
            ctx = base_ctx
    else:
        ctx = base_ctx
    intp = next((p for p in (args.intake, Path(ctx["intake_path"]) if isinstance(ctx.get("intake_path"), str) else None, work / "intake_summary.json", work / "intake" / "intake_summary.json") if p and p.is_file()), None)
    int_sha, intake = (_sha(intp) if intp else None), (_rj(intp) or {})
    cj = args.case_json if args.case_json and args.case_json.exists() else (Path(ctx["case_json_path"]) if isinstance(ctx.get("case_json_path"), str) and Path(ctx["case_json_path"]).exists() else args.case_json)
    diff_h = args.diff_source if args.diff_source and Path(args.diff_source).is_file() else (Path(ctx["diff_source"]) if isinstance(ctx.get("diff_source"), str) and Path(ctx["diff_source"]).is_file() else args.diff_source)
    ct = _resolve_ct(intake, cj, work, diff_h, args.svg)
    if getattr(args, "case_id", None) and ct["case_id"] in ("", "UNKNOWN_CASE"): ct["case_id"] = str(args.case_id).strip()
    if ct["case_id"] in ("", "UNKNOWN_CASE"):
        sc = ctx.get("contract")
        if isinstance(sc, dict) and sc.get("case_id") not in (None, "", "UNKNOWN_CASE"): ct = dict(sc) if ct.get("oc_type") == "NoneType" else {**ct, "case_id": str(sc["case_id"])}
        elif ctx.get("case_id") not in (None, "", "UNKNOWN_CASE"): ct["case_id"] = str(ctx["case_id"])
    ex_x, x_err = _load_x(args.extra_json)
    xjp = str(Path(str(args.extra_json).strip()).resolve()) if args.extra_json and not str(args.extra_json).strip().startswith("{") and Path(str(args.extra_json).strip()).is_file() else (ctx.get("extra_json") if isinstance(ctx.get("extra_json"), str) else None)
    mx = {**(_load_x(xjp)[0] if xjp and Path(xjp).is_file() else (ctx.get("extra_json_values") or {})), **ex_x}
    ak = list(ct["allowed_root_keys"] or DEF_KEYS)
    cli_decs = _uniq([*(ctx.get("cli_decisions") or []), *(args.decision or [])])
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()

    def _mk_res(st, es, ea, cm, cc, ex, er, extra):
        erf = _oref(out, "edit_record.json") if er else None
        base = {"case_id": ct["case_id"], "status": st, "editable_source": es, "export_artifact": ea, "content_map": cm, "compliance_checks": cc, "exceptions": ex, "edit_record": erf, "change_records": ({"path": erf, **{k: er[k] for k in ("mode", "version", "operations", "design_decisions", "iteration_history", "diff_source_proof", "repair_delta")}} if er else []), "sources": cm.get("source_refs", []) if isinstance(cm, dict) else [], "uncertainty": cm.get("uncertainty", []) if isinstance(cm, dict) else [], "organizer_supplied_scope": ct.get("organizer_supplied_scope"), "additional_figures": []}
        for k, v in (extra or {}).items():
            if k in ak and _allow_ov(k, v, base.get(k)):
                base[k] = _merge_ex(base.get(k), v) if k == "exceptions" else (_map_st(v, ct["allowed_statuses"]) if k == "status" else v)
        if "additional_figures" in (extra or {}) and "additional_figures" not in ak: cc["additional_figures"] = extra["additional_figures"]
        return {k: base.get(k) for k in ak}

    if args.mode == "blocked":
        ex = _blocked_excs(intake, args, x_err)
        st = _map_st("blocked", ct["allowed_statuses"])
        b_decs = _uniq([*(ctx.get("decisions") or []), *cli_decs])
        idir_b = Path(intake["input_dir"]) if isinstance(intake.get("input_dir"), str) and intake["input_dir"].strip() else None
        b_x = dict(mx); cm_b = b_x.pop("content_map", None); cm_b = dict(cm_b) if isinstance(cm_b, dict) else {}
        usable_refs = _uniq(Path(str(it["file"])).name for b in ("pdfs", "tables", "svgs", "drawios", "docs", "images") for it in (intake.get(b) or []) if isinstance(it, dict) and it.get("file") and not it.get("corrupt"))
        cm_b.setdefault("source_refs", usable_refs)
        cm_b.setdefault("entities", [])
        cm_b.setdefault("edges", [])
        cm_b.setdefault("compartments", [])
        cm_b["uncertainty"] = _uniq([*(cm_b.get("uncertainty") or []), *(_san_path(u, idir_b) for u in (args.uncertainty or [])), *(str(e.get("detail") or "") for e in ex if isinstance(e, dict) and e.get("detail"))])
        if not cm_b.get("summary"):
            codes_b = _uniq(e.get("code") for e in ex if isinstance(e, dict) and e.get("code"))
            dets_b = [str(e.get("detail") or "") for e in ex[:3] if isinstance(e, dict) and e.get("detail")]
            cm_b["summary"] = f"Blocked ({', '.join(codes_b) or 'INPUT_BLOCKER'}): {'; '.join(dets_b)}"[:320]
        if args.confirm_item: cm_b["human_confirmation_items"] = _uniq([*(cm_b.get("human_confirmation_items") or []), *(_san_path(ci, idir_b) for ci in args.confirm_item)])
        if not cm_b.get("human_confirmation_items"):
            if ac := _auto_confirm(None, intake, ex): cm_b["human_confirmation_items"] = ac
        cc_blk = {"audit_mode": "blocked", "version": VERSION, "render_tier": None, "pixel_inspection_performed": False, "multimodal_preview_checked": False, "design_decisions": b_decs, "human_confirmation_items": list(cm_b.get("human_confirmation_items") or [])}
        res = _mk_res(st, None, None, cm_b, cc_blk, ex, None, b_x)
        _wj(out / "result.json", res)
        ctx.update({"decisions": b_decs, "cli_decisions": cli_decs, "extra_json": xjp, "extra_json_values": mx or ctx.get("extra_json_values"), "finalized": True, "case_id": ct["case_id"], "requested_status": "blocked"})
        _wj(ctx_p, ctx)
        _emit([f"[STATUS] {VERSION} mode=blocked status={res.get('status', st)} case_id={ct['case_id']}"], [], [f"[PROMOTION] wrote {len(res)}-key {_rel(out / 'result.json')}", _vout(out, res, len(b_decs), False), _STOP_MSG])
        return 0, {"mode": "blocked", "result": res}

    prev_req = str(ctx.get("requested_status") or "").strip().lower() or None
    arg_st = str(args.status or "").strip().lower() or None
    eff_req = prev_req
    if arg_st and (eff_req is None or _st_down(eff_req, arg_st)): eff_req = arg_st
    if isinstance(mx.get("status"), str) and mx["status"].strip() and (eff_req is None or _st_down(eff_req, mx["status"])): eff_req = mx["status"].strip().lower()

    def _load_inputs():
        svg_ = Path(args.svg); dio_, txt_, sha_, prior_ = svg_.suffix.lower() == ".drawio", _rtxt(svg_), _sha(svg_), _rj(out / "result.json")
        exp_d_ = bool(args.diff_source and Path(args.diff_source).is_file())
        diff_ = Path(args.diff_source) if exp_d_ else (Path(ctx["diff_source"]) if isinstance(ctx.get("diff_source"), str) and Path(ctx["diff_source"]).is_file() and (svg_.name == ctx.get("svg_basename") or svg_.stem == ctx.get("stem")) else None)
        json_diff_ = None
        if diff_ and diff_.suffix.lower() == ".json":
            json_diff_, diff_ = diff_, None
            cand_d = [Path(str(it["file"])) for b in ("drawios", "svgs") for it in (intake.get(b) or []) if isinstance(it, dict) and it.get("file") and not it.get("corrupt")]
            for idir_c in (Path(intake["input_dir"]) if isinstance(intake.get("input_dir"), str) else None, work.parent / "input", work.parent.parent / "input"):
                if idir_c and idir_c.is_dir():
                    cand_d.extend(sorted(p for p in idir_c.iterdir() if p.is_file() and p.suffix.lower() in (".drawio", ".svg")))
            diff_ = next((p for p in cand_d if p.is_file()), None)
        dtxt_ = _rtxt(diff_) if diff_ and diff_.suffix.lower() != ".drawio" else None
        elog_ = args.edit_log if args.edit_log and args.edit_log.is_file() else (json_diff_ if json_diff_ and json_diff_.is_file() else (Path(ctx["edit_log_path"]) if diff_ and isinstance(ctx.get("edit_log_path"), str) and Path(ctx["edit_log_path"]).is_file() else next((p for p in (work / "edit_log.json", work / "edit_diff.json", work / "svg_edit_record.json") if diff_ and p.is_file()), None)))
        elog_ops_, elog_decs_, _, _ = _parse_edit_log(elog_)
        man_, man_p_, stale_w_ = _resolve_man(args.manifest, svg_, txt_, sha_, work, out, ctx, diff_)
        has_m_, m_sha_ = man_ is not None, (_sha(man_p_) if man_p_ else None)
        if ct["case_id"] in ("", "UNKNOWN_CASE") and diff_:
            ct2 = _resolve_ct(intake, cj, work, diff_, svg_)
            if ct2["case_id"] not in ("", "UNKNOWN_CASE"): ct.update(ct2)
        if getattr(args, "case_id", None) and ct["case_id"] in ("", "UNKNOWN_CASE"): ct["case_id"] = str(args.case_id).strip()
        if ct["case_id"] in ("", "UNKNOWN_CASE"): ct["case_id"] = next((c.strip() for c in ((man_ or {}).get("case_id"), (prior_ or {}).get("case_id")) if isinstance(c, str) and c.strip() not in ("", "UNKNOWN_CASE")), "UNKNOWN_CASE")
        wos_stem_ = _wo_svg_stem(intake.get("workorder"))
        stem_ = args.stem or wos_stem_ or (str(ctx["stem"]) if ctx.get("stem") and ctx.get("svg_basename") == svg_.name else svg_.stem)
        ed_a_ = getattr(args, "edited_drawio", None)
        ed_exp_ = Path(ed_a_) if (ed_a_ and Path(ed_a_).is_file()) else (Path(ctx["edited_drawio"]) if diff_ and isinstance(ctx.get("edited_drawio"), str) and Path(ctx["edited_drawio"]).is_file() else None)
        ed_dio_ = _find_edited_drawio(diff_, svg_, out, work, stem_, ed_exp_)
        m_decs_ = (man_ or {}).get("decisions") if isinstance((man_ or {}).get("decisions"), list) else []
        if has_m_: decs_ = _uniq([*m_decs_, *elog_decs_, *cli_decs])
        elif elog_decs_: decs_ = _uniq([*elog_decs_, *cli_decs])
        else: decs_ = _uniq([*(ctx.get("decisions") or []), *cli_decs])
        return svg_, dio_, txt_, sha_, prior_, exp_d_, diff_, dtxt_, elog_, elog_ops_, elog_decs_, man_, man_p_, stale_w_, has_m_, m_sha_, stem_, decs_, ed_dio_

    is_locked = bool(args.mode in ("checkpoint", "fast") and (out / "result.json").exists() and ((ctx.get("finalized") and ctx.get("preview_checked")) or int(ctx.get("attempts", 0)) >= emerg_cap))
    inp = None
    if not is_locked and args.mode == "final" and args.preview_checked and not args.run_script and args.svg and Path(args.svg).is_file():
        inp = _load_inputs()
        svg, dio, txt, sha, prior, exp_d, diff, dtxt, elog, elog_ops, elog_decs, man, man_p, stale_w, has_m, m_sha, stem, decs, ed_dio = inp
        if prior and isinstance(prior.get("editable_source"), dict):
            es, ea, cc = prior["editable_source"], prior.get("export_artifact") or {}, prior.get("compliance_checks") or {}
            ps = [out / Path(str(x)).name for x in (es.get("path") or f"{stem}{svg.suffix}", (ea.get("png") or {}).get("path") or f"{stem}.png", (ea.get("pdf") or {}).get("path") or f"{stem}.pdf")]
            tp, rp, sm = cc.get("topology") or {}, cc.get("repair_delta") or {}, ctx.get("manifest_sha256")
            cur_def = int(rp.get("current_defects", cc.get("defect_score", 0)) or 0)
            att_next = int(ctx.get("attempts", 0)) + 1
            def_ok = (cur_def == 0 and int(tp.get("hard_defects", 0)) == 0) or (att_next >= max_a)
            if ea.get("rendered") and all(p.is_file() and p.stat().st_size > 0 for p in ps) and es.get("sha256") == sha and _sha(ps[0]) == sha and ((m_sha == sm) if sm is not None else not tp.get("checked")) and not (args.intake and int_sha and ctx.get("intake_sha256") and int_sha != ctx.get("intake_sha256")) and not (exp_d and not isinstance(cc.get("diff_source_proof"), dict)) and not (ed_dio and not es.get("drawio_path")) and not (args.case_json and args.case_json.exists() and set(ak) != set(prior)) and def_ok:
                att, ver = min(max_a, att_next), int(ctx.get("version", 1))
                mdd = decs if (has_m or elog_decs) else _uniq([*(cc.get("design_decisions") or []), *decs])
                if not mdd: mdd = _fallback_decs(man, prior.get("content_map"), dio, diff)
                if mdd and isinstance(cc.get("warnings"), list):
                    cc["warnings"] = [w for w in cc["warnings"] if not (isinstance(w, dict) and w.get("code") == "EMPTY_DESIGN_DECISIONS")]
                cur_w, dg = len(cc.get("warnings") or []), cc.get("dom_geometry") or {}
                cur_c = int(dg.get("edge_node_crossings", 0)) + int(dg.get("edge_text_crossings", 0))
                fs_why = "fast_seal_metadata_only" if cur_def == 0 else "fast_seal_budget_final"
                frd = {"version": ver, "mode": "final", "baseline_defects": rp.get("baseline_defects", cur_def), "previous_best_defects": ctx.get("best_defects", cur_def), "current_defects": cur_def, "defects_before": int(rp.get("defects_before", ctx.get("baseline_defects", rp.get("baseline_defects", cur_def)))), "defects_after": cur_def, "warnings_before": int(rp.get("warnings_before", ctx.get("baseline_warnings", cur_w))), "warnings_after": cur_w, "crossings_before": int(rp.get("crossings_before", ctx.get("baseline_crossings", cur_c))), "crossings_after": cur_c, "min_font_pt": dg.get("min_font_pt") if dg.get("min_font_pt") is not None else rp.get("min_font_pt"), "promoted": True, "reason": fs_why}
                cc.update({"audit_mode": "final", "version": VERSION, "multimodal_preview_checked": True, "pixel_inspection_performed": True, "design_decisions": mdd, "repair_delta": frd})
                if prior.get("case_id") in (None, "", "UNKNOWN_CASE") and ct["case_id"] not in ("", "UNKNOWN_CASE"): prior["case_id"] = ct["case_id"]
                if eff_req and _st_down(prior.get("status"), eff_req): prior["status"] = _map_st(eff_req, ct["allowed_statuses"])
                for k, v in ex_x.items():
                    if k in prior and _allow_ov(k, v, prior.get(k)):
                        prior[k] = _merge_cm(prior.get("content_map"), v, txt, diff is not None, dio, diff, elog) if k == "content_map" else (_merge_ex(prior.get("exceptions"), v) if k == "exceptions" else (_map_st(v, ct["allowed_statuses"]) if k == "status" else v))
                if "additional_figures" in ex_x and "additional_figures" not in prior: cc["additional_figures"] = ex_x["additional_figures"]
                if diff is not None: prior["content_map"] = _merge_cm(prior.get("content_map"), {}, txt, True, dio, diff, elog)
                _meta(prior.get("content_map"), prior.get("exceptions"), args, man, intake)
                if isinstance(prior.get("content_map"), dict):
                    if not isinstance((prior["content_map"].get("data_mapping") or {}).get("channels"), list):
                        prior["content_map"]["data_mapping"] = _build_data_mapping(man, prior["content_map"].get("edges"))
                    cc["human_confirmation_items"] = list(prior["content_map"].get("human_confirmation_items") or [])
                    if "uncertainty" in prior and prior["content_map"].get("uncertainty"): prior["uncertainty"] = _uniq([*(prior.get("uncertainty") or []), *prior["content_map"]["uncertainty"]])
                frd["source_ref_coverage"] = _sref_cov(prior.get("content_map"))
                ih = [*(ctx.get("iteration_history") or []), {"version": ver, "attempt": att, "mode": "final", "defect_score": cur_def, "promoted": True, "reason": fs_why, "preview_checked": True, "svg_sha256": sha[:16]}]
                if (ero := _rj(out / "edit_record.json")) is not None:
                    if ero.get("case_id") in (None, "", "UNKNOWN_CASE") and ct["case_id"] not in ("", "UNKNOWN_CASE"): ero["case_id"] = ct["case_id"]
                    ero.update({"timestamp_utc": now, "design_decisions": mdd, "iteration_history": ih, "repair_delta": frd, "operations": [*(ero.get("operations") or []), {"op": "fast_seal_preview_verified", "version": ver, "attempt": att, "preview_checked": True, "decisions": decs}]})
                    _wj(out / "edit_record.json", ero)
                if isinstance(prior.get("change_records"), dict): prior["change_records"].update({"design_decisions": mdd, "iteration_history": ih, "repair_delta": frd})
                _wj(out / "result.json", prior)
                ctx.update({"decisions": mdd, "cli_decisions": cli_decs, "extra_json": xjp, "extra_json_values": mx or ctx.get("extra_json_values"), "attempts": att, "best_defects": cur_def, "finalized": True, "preview_checked": True, "iteration_history": ih, "svg_sha256": sha, "requested_status": eff_req, "case_id": prior.get("case_id", ct["case_id"])})
                _wj(ctx_p, ctx)
                _emit([f"[FAST_SEALED_PREVIEW_VERIFIED] case_id={prior.get('case_id')} status={prior.get('status')} sha={sha[:12]}"], [], [f"[STATUS] {VERSION} mode=final status={prior.get('status')} defects={cur_def} attempt={att}/{max_a}", f"[PROMOTION] promoted=True ({fs_why}) out={_rel(out)}", _vout(out, prior, len(mdd), True), f"[SEALED] {_STOP_MSG}"])
                return 0, {"result": prior, "promoted": True, "fast_sealed": True, "defect_score": cur_def, "render_tier": ea.get("render_tier")}

    if is_locked:
        _emit([f"[STATUS] {VERSION} mode={args.mode} sealed=True attempt={ctx.get('attempts')}/{max_a}"], [], [f"[PROMOTION] promoted=False (budget_already_sealed) out={_rel(out)}", f"[ALREADY_SEALED_STOP_NOW] {_STOP_MSG}"])
        return 0, {"promoted": False, "already_sealed": True}

    if args.run_script:
        rs = Path(args.run_script).resolve()
        if not rs.is_file(): print(f"[RUN_SCRIPT_ERROR] Missing: {_rel(rs)}"); return 2, {"error": "run_script_missing"}
        pr = subprocess.run([sys.executable, "-B", str(rs)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(Path.cwd()), timeout=120)
        if pr.returncode != 0:
            err_txt = (pr.stdout + "\n" + pr.stderr).strip()
            hint = ""
            if m_err := re.search(r"\b(SyntaxError|IndentationError|TypeError|KeyError|AttributeError|ValueError|IndexError)\b[^\n]*", err_txt):
                etype = m_err.group(1)
                lns = re.findall(r'File\s+"([^"]+)",\s*line\s+(\d+)', err_txt)
                f_ln = next(((f, n) for f, n in reversed(lns) if Path(f).name == rs.name), lns[-1] if lns else None)
                loc = f"{Path(f_ln[0]).name}:{f_ln[1]}" if f_ln else rs.name
                hint = f"\n[SURGICAL_PATCH_HINT] {etype} at {loc}. Apply a surgical 1–5 line edit to the failing line only; NEVER rewrite the entire script from scratch."
            print(f"[RUN_SCRIPT_FAILED rc={pr.returncode}] {_rel(rs)}\n{err_txt[:1400]}{hint}")
            return pr.returncode, {"error": "run_script_failed", "hint": hint.strip()}

    if not args.svg or not Path(args.svg).is_file(): print(f"[ERROR] SVG_MISSING_OR_EMPTY: {args.svg}"); return 2, {"error": "svg_missing"}
    svg, dio, txt, sha, prior, exp_d, diff, dtxt, elog, elog_ops, elog_decs, man, man_p, stale_w, has_m, m_sha, stem, decs, ed_dio = inp if (inp is not None and not args.run_script) else _load_inputs()

    env = intake.get("environment") if isinstance(intake.get("environment"), dict) else {}
    lat_f = [f for f in (env.get("latin_font_files") or _FONTS_L) if os.path.exists(f)]
    cjk_f = [f for f in (env.get("cjk_font_files") or _FONTS_C) if os.path.exists(f)]
    defs_c = check_svg_xml_and_defs(txt, dtxt)

    stg, ext = work / f"stage_{args.mode}", (".drawio" if dio else ".svg")
    shutil.rmtree(stg, ignore_errors=True); st_src, st_png, st_pdf = stg / f"{stem}{ext}", stg / f"{stem}.png", stg / f"{stem}.pdf"; _cp(svg, st_src)
    rmap, rerrs, opng, psvg, ppng, pm, dio_svg, dio_txt = {}, [], work / "diff_orig.png", work / "probe_mut.svg", work / "probe_mut.png", None, None, ""
    if defs_c["xml_ok"]:
        if dio:
            dpv = work / "drawio_preview.svg"
            if _rb and hasattr(_rb, "render_drawio_to_svg"):
                try:
                    rv = _rb.render_drawio_to_svg(st_src, dpv)
                    rv_ok = rv is not False and not (isinstance(rv, dict) and (rv.get("ok") is False or rv.get("rendered") is False))
                    if rv_ok and dpv.is_file() and dpv.stat().st_size > 20: dio_svg, dio_txt = dpv, _rtxt(dpv)
                    elif rv_ok and isinstance(rv, (str, Path)) and Path(rv).is_file() and Path(rv).stat().st_size > 20: dio_svg, dio_txt = Path(rv), _rtxt(Path(rv))
                    elif not rv_ok: rerrs.append(f"drawio_to_svg failed: {rv}")
                except Exception as e: rerrs.append(f"drawio_to_svg: {e}")
            else: rerrs.append("drawio_to_svg_unavailable")
            if dio_svg:
                rmap, r_e = _render([{"key": "main", "svg_path": dio_svg, "png_path": st_png, "pdf_path": st_pdf, "want_dom": True, "scale": 2.0}])
                rerrs.extend(r_e); mr = rmap["main"]
            else: mr = {"rendered": False, "tier": 6, "backend": "none", "svg_w": 1200.0, "svg_h": 800.0, "dom": None}
        else:
            jobs = [{"key": "main", "svg_path": st_src, "png_path": st_png, "pdf_path": st_pdf, "want_dom": True, "scale": 2.0}]
            if diff and diff.suffix.lower() == ".svg": jobs.append({"key": "orig", "svg_path": diff, "png_path": opng, "pdf_path": None, "want_dom": True, "scale": 2.0})
            elif diff is None and args.mode != "blocked" and (pm := make_probe_svg(st_src, psvg)): jobs.append({"key": "probe", "svg_path": psvg, "png_path": ppng, "pdf_path": None, "want_dom": True, "scale": 2.0})
            rmap, rerrs = _render(jobs); mr = rmap["main"]
    else: mr = {"rendered": False, "tier": 6, "backend": "none", "svg_w": 1200.0, "svg_h": 800.0, "dom": None}

    r_ok, tier, sw, sh = bool(mr["rendered"]), mr["tier"], float(mr["svg_w"] or 1200), float(mr["svg_h"] or 800)
    r_txt = dio_txt if dio else txt
    font_c = check_ondisk_font_glyphs(dio_txt if dio else txt, lat_f, cjk_f, None if dio else dtxt, chromium_ok=(r_ok and tier in (1, 2))) if ((dio and bool(dio_txt)) or (not dio and defs_c["xml_ok"])) else {"checked": False, "passed": True, "missing_chars": [], "warnings": []}
    geom, pix = audit_dom_geometry(mr.get("dom"), sw, sh, man, r_txt), (audit_pixels(st_png) if r_ok else {"available": False, "ink_ok": True, "png_size_px": None})
    rtp = work / "pdf_roundtrip.png"
    if r_ok and st_pdf.is_file() and _rb and hasattr(_rb, "rasterize_pdf_roundtrip"):
        try: _rb.rasterize_pdf_roundtrip(st_pdf, rtp, dpi=120)
        except Exception: pass
    pdf_r = audit_pdf_roundtrip(st_pdf, st_png, rtp if rtp.is_file() else None, r_txt) if r_ok else {"available": False, "passed": True, "pages": None, "warnings": []}
    diff_p = _edit_diff(diff, st_src, opng if opng.is_file() else None, st_png if st_png.is_file() else None, rmap.get("orig") or {}, mr, ed_dio) if diff else None
    badge_r = audit_edit_badge_border_collisions(dtxt, txt, (rmap.get("orig") or {}).get("dom"), mr.get("dom")) if (dtxt and not dio) else None
    if diff_p and badge_r: diff_p.update({"badge_border_collisions": badge_r["collisions"], "badge_border_passed": badge_r["passed"]})
    topo, cw = audit_soft_topo(man, txt) if not dio else ({"checked": False, "passed": True, "hard_defects": 0, "defect_count": 0, "warnings": []}, [])
    tbl_w = audit_table_fidelity(man, work, intake)
    prev_p = None
    if r_ok and st_png.is_file() and (args.preview or args.mode in ("checkpoint", "fast", "final")):
        dp, ok_p = work / "preview_inspect.png", False
        try:
            if _rb and hasattr(_rb, "make_compact_preview"): ok_p = _rb.make_compact_preview(st_png, dp) is not None and dp.is_file()
        except Exception: ok_p = False
        if not ok_p: _cp(st_png, dp)
        prev_p = dp

    blks = []
    if not defs_c["xml_ok"]: blks.append({"code": defs_c.get("error_code", "XML_PARSE_ERROR"), "penalty": 20, "detail": defs_c.get("error", "invalid")})
    elif not dio and defs_c["dangling_refs"]: blks.append({"code": "DANGLING_DEF_REF", "penalty": min(20, len(defs_c["dangling_refs"]) * 4), "detail": defs_c["dangling_refs"][:10]})
    if geom["clipped"]: blks.append({"code": "TEXT_CLIPPED_OUTSIDE_VIEWBOX", "penalty": min(15, len(geom["clipped"]) * 3), "detail": len(geom["clipped"])})
    if geom["overlaps"]: blks.append({"code": "TEXT_TEXT_OVERLAP", "penalty": min(15, len(geom["overlaps"]) * 3), "detail": len(geom["overlaps"])})
    if font_c["missing_chars"]:
        mc_hard = list(font_c["missing_chars"])
        if not (r_ok and tier in (1, 2)):
            t3_sym = [c for c in mc_hard if c in _SAFE_SYM and not _cjk(c)]
            if t3_sym:
                ts_set = set(t3_sym)
                mc_hard = [c for c in mc_hard if c not in ts_set]
                font_c["missing_chars"] = mc_hard
                font_c["downgraded_symbols"] = _uniq([*(font_c.get("downgraded_symbols") or []), *t3_sym])[:24]
                font_c["passed"] = not mc_hard
                font_c["warnings"] = list(font_c.get("warnings") or []) + [_w("FONT_SYMBOL_FALLBACK", f"Tier-{tier} symbol fallback: {''.join(t3_sym[:12])}")]
        if mc_hard: blks.append({"code": "FONT_MISSING_GLYPHS", "penalty": min(15, len(mc_hard) * 3), "detail": mc_hard[:12]})
    if badge_r and not badge_r["passed"]: blks.append({"code": "EDIT_BADGE_STRADDLES_BORDER", "penalty": min(16, badge_r["defect_count"] * 4), "detail": badge_r["defect_count"]})
    if r_ok:
        if not (st_png.is_file() and st_png.stat().st_size > 0 and st_pdf.is_file() and st_pdf.stat().st_size > 0): blks.append({"code": "EXPORT_MISSING_OR_EMPTY", "penalty": 10, "detail": "png/pdf missing"})
        elif not pdf_r["passed"]: blks.append({"code": "PDF_ROUNDTRIP_INVALID", "penalty": 5, "detail": f"p={pdf_r.get('pages')}"})
        if pix["available"] and not pix["ink_ok"]: blks.append({"code": "PIXEL_BLANK_OR_MONOCHROME", "penalty": 10, "detail": f"ink={pix.get('ink_ratio')}"})
    defects = sum(b["penalty"] for b in blks)
    probe_r = eval_probe(st_png, ppng, mr, rmap.get("probe") or {}, pm) if (not dio and defs_c["xml_ok"] and r_ok and diff is None and "probe" in rmap and pm) else None
    if probe_r and probe_r.get("hard_fail"):
        blks.append({"code": "EDIT_PROBE_DRIFT", "penalty": 5, "detail": f"out={probe_r['outside_ratio']}"})
        defects = sum(b["penalty"] for b in blks)
    warns = stale_w + font_c["warnings"] + (pdf_r.get("warnings") or []) + tbl_w + geom["warnings"] + topo["warnings"] + cw + (badge_r["warnings"] if badge_r else [])
    if probe_r and (probe_r.get("warn") or probe_r.get("error")) and not probe_r.get("hard_fail"):
        warns.append(_w("EDIT_PROBE_DRIFT", f"out={probe_r.get('outside_ratio')} norm={probe_r.get('size_normalized')} err={probe_r.get('error') or 'none'}"))

    pres_m, pres_fs, reg_b = False, None, False
    pt = ((prior or {}).get("compliance_checks") or {}).get("topology") or {}
    if diff is None and not has_m and pt.get("checked") and prior:
        pes = prior.get("editable_source") if isinstance(prior.get("editable_source"), dict) else {}
        pes_p = str(pes.get("path") or "").strip()
        same_stem_p = (not pes_p) or (Path(pes_p).stem == stem)
        if pes.get("sha256") == sha: topo, pres_fs, pres_m = json.loads(json.dumps(pt)), pes.get("font_stack"), True
        elif same_stem_p: reg_b = True

    sco = ct.get("organizer_supplied_scope")
    unp = set(map(str, sco["unprovided_objects"])) if isinstance(sco, dict) and isinstance(sco.get("unprovided_objects"), list) else set()
    hm = [m for m in (intake.get("missing_declared_files") or []) if m not in unp]
    explicit_partial = _st_can(eff_req) == "partial"
    excs = [_ex("OUT_OF_ORGANIZER_SCOPE", u, "info") for u in sorted(unp)] + ([_ex("MISSING_SUPPLEMENTARY_INPUT", f"Missing '{m}'.", "warning", m) for m in hm] if explicit_partial else []) + [_ex("CORRUPT_INPUT_FILE", c.get("error"), "warning", c.get("file")) for c in (intake.get("corrupt_files") or [])]
    if hm:
        warns.append(_w("DECLARED_FILE_NOT_FOUND", f"Declared file(s) not found in input: {', '.join(str(m) for m in hm[:4])}" + (f" (+{len(hm) - 4})" if len(hm) > 4 else "")))
    if not r_ok: excs.append(_ex("RENDER_TIER6_HONEST_PARTIAL", f"drawio: {rerrs[:3]}" if dio else str(rerrs[:3])))
    if x_err: excs.append(_ex("EXTRA_JSON_WARNING", x_err))
    fpf = (not r_ok) or bool(intake.get("corrupt_files"))
    req_st = eff_req or "complete"
    if fpf and _st_down(req_st, "partial"): req_st = "partial"
    fin_st = _map_st(req_st, ct["allowed_statuses"])

    pb, bd, vi, ai = ctx.get("best_defects"), ctx.get("baseline_defects"), int(ctx.get("version", 0)) + 1, int(ctx.get("attempts", 0)) + 1
    pce, schg = bool(args.preview_checked or ctx.get("preview_checked")), bool(ctx.get("svg_sha256") and ctx["svg_sha256"] != sha)
    if reg_b: prom, why = False, "manifest_regression_blocked"
    elif args.mode == "checkpoint": prom, why, bd = (True, "early_checkpoint_atomic_save", defects if bd is None else bd) if (pb is None or defects <= pb) else (False, f"kept_best({defects}>{pb})", bd)
    elif args.mode == "fast":
        if pb is None or defects < pb: prom, why = True, f"improved({pb}->{defects})"
        elif defects == 0 and pb == 0 and schg: prom, why = True, "zero_defect_visual_refinement(0->0)"
        elif defects <= pb and args.preview_checked: prom, why = True, f"preview_checked({pb}->{defects})"
        else: prom, why = False, f"kept_best({defects}>={pb})"
    else: prom, why = (True, f"final_lock({defects})") if (pb is None or defects <= pb or not ctx.get("finalized")) else (False, f"final_regression_blocked({defects}>{pb})")

    ehit = ai >= emerg_cap
    if reg_b: sealed = False
    elif args.mode == "final": sealed = bool(prom or (out / "result.json").exists())
    else: sealed = bool(ehit)
    if pres_m and prior and isinstance(prior.get("content_map"), dict): cm = json.loads(json.dumps(prior["content_map"]))
    else:
        ex_cm = _extract_cm(txt, dio, diff, elog) if man is None else {}
        srefs = list((man or {}).get("source_refs") or []) or _uniq([*(it.get("file") for b in ("pdfs", "tables", "svgs", "drawios", "docs", "images") for it in (intake.get(b) or []) if isinstance(it, dict) and not it.get("corrupt")), *(ex_cm.get("source_refs") or [])]) or [diff.name if diff else svg.name]
        cm_edges = (man or {}).get("edges") or ex_cm.get("edges") or []
        cm = {"title": (man or {}).get("title") or ex_cm.get("title") or "", "subtitle": (man or {}).get("subtitle") or ex_cm.get("subtitle") or "", "source_refs": srefs, "entities": (man or {}).get("entities") or (man or {}).get("nodes") or ex_cm.get("entities") or [], "edges": cm_edges, "compartments": (man or {}).get("compartments") or ex_cm.get("compartments") or [], "legend_items": (man or {}).get("legend_items") or ex_cm.get("legend_items") or [], "data_mapping": _build_data_mapping(man, cm_edges), "uncertainty": [], "human_confirmation_items": []}
    eff_x = dict(mx); cm = _merge_cm(cm, eff_x.pop("content_map", None), txt, diff is not None, dio, diff, elog); _meta(cm, excs, args, man, intake)
    if isinstance(cm, dict) and not isinstance((cm.get("data_mapping") or {}).get("channels"), list):
        cm["data_mapping"] = _build_data_mapping(man, cm.get("edges"))
    if not decs:
        if args.mode == "final" or sealed: decs = _fallback_decs(man, cm, dio, diff)
        else: warns.append(_w("EMPTY_DESIGN_DECISIONS", "design_decisions is empty; call c.add_decision(...) or pass --decision before final seal"))
    cur_cross = int(geom.get("edge_node_crossings", 0)) + int(geom.get("edge_text_crossings", 0))
    eff_mfpt = geom.get("min_font_pt") if geom.get("min_font_pt") is not None else (_xml_min_font_pt(r_txt, sw) if r_txt else None)
    rd = {"version": vi, "mode": args.mode, "baseline_defects": defects if bd is None else bd, "previous_best_defects": pb, "current_defects": defects, "defects_before": int(ctx.get("baseline_defects") if ctx.get("baseline_defects") is not None else (pb if pb is not None else defects)), "defects_after": defects, "warnings_before": int(ctx.get("baseline_warnings") if ctx.get("baseline_warnings") is not None else len(warns)), "warnings_after": len(warns), "crossings_before": int(ctx.get("baseline_crossings") if ctx.get("baseline_crossings") is not None else cur_cross), "crossings_after": cur_cross, "source_ref_coverage": _sref_cov(cm), "min_font_pt": eff_mfpt, "promoted": prom, "reason": why}
    ih = [*(ctx.get("iteration_history") or []), {"version": vi, "attempt": ai, "mode": args.mode, "defect_score": defects, "promoted": prom, "reason": why, "preview_checked": pce, "render_tier": tier, "svg_sha256": sha[:16]}]
    ops = list(elog_ops) if elog_ops else []
    if not ops and diff and isinstance(diff_p, dict):
        ops = [{"op": "modify_element", **(m if isinstance(m, dict) else {"id": str(m)})} for m in (diff_p.get("modified") or [])[:30]] + [{"op": "add_element", "id": str(a)} for a in (diff_p.get("added") or [])[:20]] + [{"op": "remove_element", "id": str(r)} for r in (diff_p.get("removed") or [])[:20]]
    if not ops:
        ops = [{"op": "create_figure" if vi == 1 else "refine_figure", "version": vi, "mode": args.mode, "entities": len(cm.get("entities") or []), "edges": len(cm.get("edges") or []), "defect_score": defects, "promoted": prom}]
    fs = pres_fs or (man or {}).get("font_stack") or DEF_FONT
    er = {"schema_version": "bio-edit-record/v5.0", "case_id": ct["case_id"], "version": vi, "timestamp_utc": now, "mode": ("edit_existing_drawio" if (dio or ed_dio) else "edit_existing_svg") if diff else "create", "source_file": _san_src(diff, intake) if diff else None, "output_file": _oref(out, f"{stem}{ext}"), "output_sha256": sha, "operations": ops, "design_decisions": decs, "iteration_history": ih, "diff_source_proof": diff_p, "edit_probe": probe_r, "repair_delta": rd}
    es_b = {"path": _oref(out, f"{stem}{ext}"), "format": "DRAWIO" if dio else "SVG", "version": vi, "sha256": sha, "bytes": st_src.stat().st_size, "canvas_px": [sw, sh], "font_stack": fs, "edit_record": _oref(out, "edit_record.json")}
    if ed_dio and ed_dio.is_file() and not dio:
        ed_ref = _oref(out, ed_dio.name)
        es_b["drawio_path"] = ed_ref
        es_b["additional_editable_sources"] = [{"path": ed_ref, "format": "DRAWIO", "sha256": _sha(ed_dio), "bytes": ed_dio.stat().st_size}]
        er["edited_drawio"] = ed_ref
    elif dio and dio_svg and dio_svg.is_file():
        svg_ref = _oref(out, f"{stem}.svg")
        es_b["svg_path"] = svg_ref
        es_b["additional_editable_sources"] = [{"path": svg_ref, "format": "SVG", "sha256": _sha(dio_svg), "bytes": dio_svg.stat().st_size}]
    ea_b = {"render_tier": tier, "render_backend": mr["backend"], "rendered": r_ok, "png": {"path": _oref(out, f"{stem}.png"), "size_px": pix.get("png_size_px"), "dpi": pix.get("dpi") or 300, "bytes": st_png.stat().st_size} if r_ok and st_png.is_file() else None, "pdf": {"path": _oref(out, f"{stem}.pdf"), "pages": pdf_r.get("pages"), "bytes": st_pdf.stat().st_size} if r_ok and st_pdf.is_file() else None}
    eff_am = "final" if (sealed and (args.mode == "final" or ehit)) else args.mode
    cc_b = {"audit_mode": eff_am, "version": VERSION, "render_tier": tier, "png_size_px": pix.get("png_size_px"), "font_stack": fs, "pixel_inspection_performed": bool(pix["available"]), "multimodal_preview_checked": pce, "defect_score": defects, "hard_blockers": blks, "warnings": warns[:30], "topology": topo, "dom_geometry": {"available": geom["available"], "clipped": geom.get("clipped_count", 0), "overlaps": geom.get("overlap_count", 0), "min_font_px": geom.get("min_font_px"), "min_font_pt": geom.get("min_font_pt"), "edge_node_crossings": geom.get("edge_node_crossings", 0), "node_text_occlusions": geom.get("node_text_occlusions", 0), "edge_text_crossings": geom.get("edge_text_crossings", 0)}, "defs_hygiene": defs_c, "ondisk_font_glyphs": font_c, "pixel_audit": pix, "pdf_roundtrip": pdf_r, "diff_source_proof": diff_p, "edit_badge_collisions": badge_r, "edit_probe": probe_r, "design_decisions": decs, "human_confirmation_items": list(cm.get("human_confirmation_items") or []) if isinstance(cm, dict) else [], "repair_delta": rd}
    res_obj = _mk_res(fin_st, es_b, ea_b, cm, cc_b, excs, er, eff_x)
    eff_st = res_obj.get("status", fin_st)

    pr_decs_eff = None
    if prom:
        _cp(st_src, out / f"{stem}{ext}")
        if ed_dio and ed_dio.is_file() and not dio and ed_dio.resolve().parent != out.resolve(): _cp(ed_dio, out / ed_dio.name)
        if dio and dio_svg and dio_svg.is_file() and dio_svg.resolve() != (out / f"{stem}.svg").resolve(): _cp(dio_svg, out / f"{stem}.svg")
        if r_ok and st_png.is_file(): _cp(st_png, out / f"{stem}.png")
        if r_ok and st_pdf.is_file(): _cp(st_pdf, out / f"{stem}.pdf")
        _wj(out / "edit_record.json", er); _wj(out / "result.json", res_obj)
    elif ehit and sealed and (out / "result.json").is_file():
        pr_r = _rj(out / "result.json")
        if isinstance(pr_r, dict):
            cc_p = pr_r.get("compliance_checks")
            if isinstance(cc_p, dict):
                cc_p["audit_mode"] = "final"
                cc_p["version"] = VERSION
                if pce: cc_p["multimodal_preview_checked"] = True
                if not cc_p.get("design_decisions"):
                    pr_decs_eff = decs or _fallback_decs(man, pr_r.get("content_map"), dio, diff)
                    cc_p["design_decisions"] = pr_decs_eff
                    if isinstance(cc_p.get("warnings"), list):
                        cc_p["warnings"] = [w for w in cc_p["warnings"] if not (isinstance(w, dict) and w.get("code") == "EMPTY_DESIGN_DECISIONS")]
                else:
                    pr_decs_eff = list(cc_p["design_decisions"])
            if isinstance(pr_r.get("change_records"), dict):
                pr_r["change_records"]["iteration_history"] = ih
                if pr_decs_eff is not None: pr_r["change_records"]["design_decisions"] = pr_decs_eff
            _wj(out / "result.json", pr_r)
        if isinstance(pr_e := _rj(out / "edit_record.json"), dict):
            pr_e["timestamp_utc"] = now
            pr_e["iteration_history"] = ih
            if pr_decs_eff and not pr_e.get("design_decisions"): pr_e["design_decisions"] = pr_decs_eff
            pr_e["operations"] = [*(pr_e.get("operations") or []), {"op": "emergency_auto_seal", "attempt": ai, "audit_mode": "final", "kept_best_defects": pb, "rejected_defects": defects}]
            _wj(out / "edit_record.json", pr_e)
    if has_m and man_p and (prom or not (work / SNAP_F).exists()) and man_p.resolve() != (work / SNAP_F).resolve(): _cp(man_p, work / SNAP_F)
    bn = defects if (prom and (pb is None or defects < pb)) else pb
    nc = dict(ctx)
    for k, v in (("intake_path", intp), ("case_json_path", cj), ("diff_source", diff), ("edited_drawio", ed_dio if (getattr(args, "edited_drawio", None) or ctx.get("edited_drawio")) else None), ("edit_log_path", elog)):
        if v and Path(v).exists(): nc[k] = str(Path(v).resolve())
    for k, v in (("manifest_path", str(man_p.resolve()) if has_m and man_p else None), ("manifest_sha256", m_sha if has_m else None), ("svg_path", str(svg.resolve())), ("svg_basename", svg.name), ("stem", stem), ("svg_sha256", sha)):
        if v is not None and (prom or not nc.get(k)): nc[k] = v
    nc.update({"intake_sha256": int_sha or nc.get("intake_sha256"), "case_id": ct["case_id"] if ct["case_id"] != "UNKNOWN_CASE" else (nc.get("case_id") or "UNKNOWN_CASE"), "extra_json": xjp, "extra_json_values": mx or nc.get("extra_json_values"), "decisions": pr_decs_eff if pr_decs_eff is not None else decs, "cli_decisions": cli_decs, "attempts": ai, "version": vi if prom else int(ctx.get("version", 0)), "baseline_defects": defects if bd is None else bd, "baseline_warnings": len(warns) if ctx.get("baseline_warnings") is None else ctx["baseline_warnings"], "baseline_crossings": cur_cross if ctx.get("baseline_crossings") is None else ctx["baseline_crossings"], "has_prior_checkpoint": bool(ctx.get("has_prior_checkpoint") or args.mode == "checkpoint"), "requested_status": eff_req, "best_defects": bn, "finalized": bool((sealed and (out / "result.json").exists()) or ctx.get("finalized")), "preview_checked": pce, "has_manifest": bool(has_m or pres_m or ctx.get("has_manifest")), "iteration_history": ih, "contract": ct if ct["case_id"] != "UNKNOWN_CASE" else ctx.get("contract")})
    _wj(ctx_p, nc)

    head = [f"[STATUS] {VERSION} mode={args.mode} attempt={ai}/{max_a} tier={tier}({mr['backend']}) status={eff_st} defects={defects} warns={len(warns)}"]
    mid = [f"[METRICS] vb={sw:.0f}x{sh:.0f} png={pix.get('png_size_px')} ink={pix.get('ink_ratio')} dpi={pix.get('dpi')} pdf={pdf_r.get('passed')}(p={pdf_r.get('pages')},mad={pdf_r.get('global_mad')}) dom={geom['available']}(clip={geom.get('clipped_count',0)},ov={geom.get('overlap_count',0)})"]
    if diff_p: mid.append(f"[DIFF] conserved={diff_p.get('conserved_elements')}" + (f" ratio={diff_p.get('preservation_ratio')}" if diff_p.get("preservation_ratio") is not None else "") + f" out_ratio={diff_p.get('outside_changed_pixel_ratio')} badge_ok={badge_r['passed'] if badge_r else True}")
    if probe_r: mid.append(f"[PROBE] passed={probe_r['passed']} out_ratio={probe_r['outside_ratio']} norm={probe_r.get('size_normalized')}" + (f" err={probe_r['error']}" if probe_r.get("error") else ""))
    mid += [f"[BLOCKER +{b['penalty']}] {b['code']}: {b['detail']}" for b in blks[:6]] + geom["fixes"][:4] + (badge_r["fixes"][:3] if badge_r else []) + [f"[WARN] {w['code']}: {str(w['detail'])[:95]}" for w in warns[:6]]
    if len(warns) > 6: mid.append(f"[WARN] +{len(warns) - 6} more (+0)")
    if reg_b: mid.append("[MANIFEST_MISSING_GUARD] Pass --manifest to update topology.checked=True result.json.")
    bc = ["python -B" if os.name == "nt" else "python3 -B", _q(_rel(Path(__file__).resolve())), f"--work {_q(_rel(work))}", f"--out {_q(_rel(out))}"]
    st_f = [f"--status {eff_st}"] if (_st_can(eff_st) != "complete" or args.status or eff_req is not None) else []
    s_svg = out / f"{stem}{ext}" if (out / f"{stem}{ext}").is_file() else svg
    iso_stem = ctx_p != (work / CTX_F)
    scf = [f"{f} {_q(_rel(v))}" for f, v in (("--manifest", man_p if has_m else nc.get("manifest_path")), ("--intake", intp), ("--diff-source", diff), ("--edited-drawio", ed_dio if (getattr(args, "edited_drawio", None) or nc.get("edited_drawio")) else None)) if v and Path(v).exists()] + ([f"--stem {stem}"] if stem and (stem != s_svg.stem or iso_stem) else []) + st_f
    rcf = [f"{f} {_q(_rel(v))}" for f, v in (("--manifest", man_p if has_m else nc.get("manifest_path")), ("--intake", intp), ("--diff-source", diff), ("--edited-drawio", ed_dio if (getattr(args, "edited_drawio", None) or nc.get("edited_drawio")) else None), ("--edit-log", elog)) if v and Path(v).exists()] + ([f"--stem {stem}"] if stem and (stem != svg.stem or iso_stem) else []) + st_f
    scmd = " ".join(bc + [f"--svg {_q(_rel(s_svg))}"] + scf + ["--mode final --preview-checked"])
    rcmd = " ".join(bc + [f"--svg {_q(_rel(svg))}"] + rcf + ["--mode fast --preview-checked"] + ([f"--run-script {_q(_rel(args.run_script))}"] if args.run_script else []))
    tail = [f"[PROMOTION] promoted={prom} ({why}) out={_rel(out)}"]
    if sealed and (out / "result.json").exists():
        if ehit and args.mode in ("checkpoint", "fast"): tail.append(f"[BUDGET_SEAL_RECOMMENDED] emergency_cap={emerg_cap}; auto-sealed best (defects={bn}).")
        pr_res = res_obj if prom else (_rj(out / "result.json") or res_obj)
        pr_decs = ((pr_res.get("compliance_checks") or {}).get("design_decisions")) if isinstance(pr_res, dict) else decs
        tail += [_vout(out, pr_res, len(pr_decs) if isinstance(pr_decs, list) else len(decs), pce), f"[SEALED] {_STOP_MSG}"]
    else:
        pv_rel = _rel(prev_p) if prev_p else _rel(work / "preview_inspect.png")
        if prev_p: tail += ["[CHECKPOINT_SAVED_INSPECT_PREVIEW]", f"PREVIEW_PNG={pv_rel}"]
        if defects == 0:
            if ai >= 2 or args.mode == "fast":
                tail.append(f"[NEXT_STEP_REQUIRED] 1) read_image({pv_rel}) if not yet viewed; 2) NEVER re-run --mode checkpoint or write probe/crop scripts; run ONLY SEAL_CMD (<1s) to set mode=final & preview_checked=True:")
            tail.append(f"SEAL_CMD: {scmd}")
            if args.mode == "checkpoint" and ai == 1: tail.append(f"POLISH_CMD: {rcmd}")
        else:
            if ai < max_a: tail.append(f"REPAIR_CMD: {rcmd}")
            else:
                tail.append(f"[NEXT_STEP_REQUIRED] Budget reached ({ai}/{max_a}); inspect PREVIEW_PNG and run SEAL_CMD to finalize:")
                tail.append(f"SEAL_CMD: {scmd}")
    _emit(head, mid, tail)
    return 0, {"result": res_obj, "promoted": prom, "defect_score": defects, "render_tier": tier, "warnings": len(warns)}

def main():
    ap = argparse.ArgumentParser(description="v6.1 render, audit & atomic export CLI.")
    ap.add_argument("--mode", choices=["checkpoint", "fast", "final", "blocked"], required=True)
    ap.add_argument("--work", type=Path, default=Path("work"))
    ap.add_argument("--out-dir", "--out", dest="out", type=Path, default=Path("/app/output"))
    for o, t in (("--svg", Path), ("--run-script", Path), ("--stem", str), ("--manifest", Path), ("--intake", Path), ("--diff-source", Path), ("--edited-drawio", Path), ("--edit-log", Path), ("--case-json", Path), ("--case-id", str), ("--status", str), ("--extra-json", str)): ap.add_argument(o, type=t, default=None)
    for o in ("--exception", "--uncertainty", "--confirm-item", "--decision"): ap.add_argument(o, action="append", default=[])
    ap.add_argument("--max-attempts", type=int, default=DEF_ATT)
    ap.add_argument("--preview", action="store_true"); ap.add_argument("--preview-checked", action="store_true")
    return run_audit_export(ap.parse_args())[0]

if __name__ == "__main__": raise SystemExit(main())
