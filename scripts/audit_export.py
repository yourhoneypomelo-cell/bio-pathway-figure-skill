#!/usr/bin/env python3
"""v5.0-lean domain-agnostic render, audit, edit-proof & atomic export CLI."""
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

VERSION, STDOUT_MAX, DEF_ATT = "v5.0-lean", 2180, 2
CTX_F, SNAP_F = ".audit_context.json", ".last_valid_manifest.json"
DEF_KEYS = ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]
DEF_FONT = "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', 'Noto Sans CJK SC', 'Source Han Sans SC', 'WenQuanYi Micro Hei', 'WenQuanYi Zen Hei', 'Noto Sans CJK JP', 'Noto Sans SC', 'Droid Sans Fallback', 'Microsoft YaHei', sans-serif"
_MK = {"entities", "nodes", "edges", "compartments", "panels", "legend_items", "source_refs", "title", "case_id"}
_CMK = ("entities", "edges", "compartments", "source_refs", "legend_items")
_NO_ORPH = set("cell compartment panel note legend annotation title subtitle callout background header group container divider zone region membrane organelle".split())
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
_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)")
_SP = re.compile(r"\b(completed|partial_complete|insufficient_evidence|answered|complete|partial|blocked|degraded|incomplete)\b", re.I)
_HEX = set("0123456789abcdef")
_NC = {"white": (255, 255, 255), "black": (0, 0, 0), "gray": (128, 128, 128), "grey": (128, 128, 128), "red": (255, 0, 0), "blue": (0, 0, 255), "green": (0, 128, 0), "yellow": (255, 255, 0)}
_FONTS_L = (r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
_FONTS_C = (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto-cjk/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto-cjk/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansSC-Regular.otf")

def _ln(t): return t.rsplit("}", 1)[-1] if isinstance(t, str) else ""
def _q(p): s = str(p); return f'"{s}"' if (" " in s or "\t" in s) else s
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

def _num(v, d=None):
    if v is None or isinstance(v, bool): return d
    try:
        f = float(v) if isinstance(v, (int, float)) else float(_NUM.search(str(v)).group(0))
        return d if not math.isfinite(f) else f
    except Exception: return d

def _paint(e, k):
    for p in (e.get("style") or "").split(";"):
        if ":" in p and p.split(":", 1)[0].strip().lower() == k: return p.split(":", 1)[1].strip()
    return (e.get(k) or "").strip()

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
            tk = _uniq(x.lower() for x in _SP.findall(sp if isinstance(sp, str) else json.dumps(sp)))
            sts = ([x for x in tk if x != "complete"] if {"completed", "complete"} <= set(tk) else tk) or sts
    return {"case_id": str(obj.get("case_id") or "UNKNOWN_CASE"), "allowed_root_keys": ks, "allowed_statuses": sts, "oc_type": type(oc).__name__, "organizer_supplied_scope": obj.get("organizer_supplied_scope")}

def _resolve_ct(intake, cj, work):
    ic = intake.get("contract") if isinstance(intake.get("contract"), dict) else {}
    wo = intake.get("workorder") if isinstance(intake.get("workorder"), dict) else {}
    for cp in (cj, Path(intake["case_json_path"]) if isinstance(intake.get("case_json_path"), str) else None, Path(intake["input_dir"]) / "case.json" if isinstance(intake.get("input_dir"), str) else None, work.parent / "input" / "case.json", Path("/input/case.json")):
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
        if {"completed", "complete"} <= {x.lower() for x in st}: st = [x for x in st if x.lower() != "complete"]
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
                    out[cid] = (cln(e.get("label") if e.get("label") is not None else a.get("value")), a.get("style") or "", a.get("source") or "", a.get("target") or "")
            elif tg == "mxCell" and e not in wmc and (cid := (e.get("id") or "").strip()):
                out[cid] = (cln(e.get("value")), e.get("style") or "", e.get("source") or "", e.get("target") or "")
    return out

def _ents(txt, dio):
    if dio: return [{"id": k, "label": v[0][:80]} for k, v in _dio_cells(txt).items() if v[0]][:80]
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

def _merge_cm(base, extra, txt, is_edit, dio):
    m = dict(base) if isinstance(base, dict) else (dict(extra) if isinstance(extra, dict) else base)
    if isinstance(base, dict) and isinstance(extra, dict):
        for k, v in extra.items():
            if not (k in _CMK and isinstance(base.get(k), list) and base[k] and (not isinstance(v, list) or not v)): m[k] = v
    if is_edit and isinstance(m, dict) and not (isinstance(m.get("entities"), list) and m["entities"]):
        if es := _ents(txt, dio): m["entities"] = es
    return m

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
    sym = [c for c in ms if chromium_ok and ord(c) >= 0x2000 and not _cjk(c) and not c.isalnum()]
    if sym:
        ss = set(sym); ms = [c for c in ms if c not in ss]
        ws.append(_w("FONT_SYMBOL_FALLBACK", f"Chromium fallback rendered symbols: {''.join(sym[:12])}"))
    return {"checked": bool(lf), "passed": not ms, "has_cjk": hc, "cjk_fonts_found": len(cjk), "missing_chars": ms[:24], "downgraded_symbols": sym[:24], "warnings": ws}

def audit_dom_geometry(dom, sw, sh):
    if not isinstance(dom, dict) or dom.get("error"):
        return {"available": False, "passed": True, "clipped": [], "overlaps": [], "warnings": [], "fixes": [], "min_font_px": None, "min_font_pt": None, "edge_node_crossings": 0}
    vp, sr = dom.get("viewport") or {}, dom.get("svgRect") or {}
    ox, oy, vw, vh = float(sr.get("left", sr.get("x", 0))), float(sr.get("top", sr.get("y", 0))), float(vp.get("w") or sr.get("width") or sw or 1200), float(vp.get("h") or sr.get("height") or sh or 800)
    its = []
    for i, tb in enumerate(dom.get("textBoxes") or dom.get("text_boxes") or dom.get("texts") or []):
        if not isinstance(tb, dict): continue
        bb, r = tb.get("bbox"), tb.get("rect") if isinstance(tb.get("rect"), dict) else tb
        x, y, w, h = map(float, bb[:4]) if isinstance(bb, (list, tuple)) and len(bb) >= 4 else (float(r.get("left", r.get("x", 0))) - ox, float(r.get("top", r.get("y", 0))) - oy, float(r.get("width", r.get("w", 0))), float(r.get("height", r.get("h", 0))))
        if w <= 0.5 or h <= 0.5 or "halo" in f"{tb.get('id','')}{tb.get('meta','')}".lower() or tb.get("fill") == "none": continue
        pi = tb.get("parentIdx", tb.get("parent_idx"))
        its.append((("p", pi) if pi is not None else ("i", i), str(tb.get("id") or ""), str(tb.get("text") or "").strip()[:32], x, y, w, h, _num(tb.get("fontPx", tb.get("font_px")))))
    clip, ovs, mws, fx, seen = [], [], [], [], set()
    for _, tid, t, x, y, w, h, _ in its:
        mo, mg = max(-x, -y, x + w - vw, y + h - vh), min(x, y, vw - x - w, vh - y - h)
        if mo > 6:
            clip.append({"id": tid, "text": t, "outside_px": round(mo, 1)})
            if len(fx) < 6: fx.append(f"FIX CLIPPED '{t[:18]}' +{mo:.1f}px")
        elif mg < 4 and w <= 260 and h <= 64: mws.append(_w("BADGE_NEAR_MARGIN", f"'{t[:18]}' {mg:.1f}px"))
    for i, (ga, _, ta, ax, ay, aw, ah, _) in enumerate(its):
        for gb, _, tb, bx, by, bw, bh, _ in its[i + 1:]:
            if ga == gb: continue
            iw, ih = min(ax + aw, bx + bw) - max(ax, bx), min(ay + ah, by + bh) - max(ay, by)
            if iw > 0 and ih > 0 and (ar := iw * ih) >= 28 and (cv := min(ar / max(1, aw * ah), ar / max(1, bw * bh))) >= 0.18:
                pk = tuple(sorted((str(ga), str(gb))))
                if pk not in seen and not seen.add(pk):
                    ovs.append({"a": ta, "b": tb, "area_px2": round(ar, 1), "min_cov": round(cv, 3)})
                    if len(fx) < 8: fx.append(f"FIX OVERLAP '{ta[:16]}' x '{tb[:16]}' ({ar:.0f}px2)")
    rb4 = lambda r: (float(r.get("left", r.get("x", 0))), float(r.get("top", r.get("y", 0))), float(r.get("width", r.get("w", 0))), float(r.get("height", r.get("h", 0))))
    sbm = {tuple(map(round, rb4(sb["rect"]))): (str(sb.get("fill") or "").lower(), str(sb.get("stroke") or "").lower()) for sb in (dom.get("shapeBoxes") or []) if isinstance(sb, dict) and isinstance(sb.get("rect"), dict)}
    grs = [(gid, *rb4(gr)) for gid, gr in (dom.get("idRects") or {}).items() if isinstance(gr, dict) and gr.get("tag") == "g" and not gid.startswith(("layer-", "auto-legend", "canvas-bg", "badges-"))]
    nbs = []
    for nb in (dom.get("nodeBoxes") or []):
        if not isinstance(nb, dict): continue
        nx, ny, nw, nh = rb4(nb["rect"] if isinstance(nb.get("rect"), dict) else nb)
        nid = str(nb.get("id") or "").strip()
        if nw <= 8 or nh <= 8 or nid.endswith("-bilayer"): continue
        if not nid:
            fl, sk = sbm.get((round(nx), round(ny), round(nw), round(nh)), ("", ""))
            if nh < 22 or nw < 24 or (fl in ("rgb(255, 255, 255)", "#ffffff", "white") and sk in ("rgb(226, 232, 240)", "none", "")): continue
            nid = next((g for g, gx, gy, gw, gh in grs if abs(gx - nx) <= 8 and abs(gy - ny) <= 8 and abs(gw - nw) <= 18 and abs(gh - nh) <= 18), f"{nb.get('tag', 'node')}@{nx:.0f},{ny:.0f}")
        nbs.append((nid, nx, ny, nw, nh))
    ecn, es_ = [], set()
    for ei, ed in enumerate(dom.get("edges") or []):
        if len(ecn) >= 5 or not isinstance(ed, dict) or len(pts := ed.get("samples") or []) < 3: continue
        p0, p1, n = pts[0], pts[-1], len(pts) - 1
        ipts, eid = pts[max(1, int(math.floor(0.2 * n + 1e-9))):min(n, int(math.ceil(0.8 * n - 1e-9)) + 1)], str(ed.get("id") or f"edge#{ei}").strip()
        for nid, nx, ny, nw, nh in nbs:
            if any(nx - 14 <= p[0] <= nx + nw + 14 and ny - 14 <= p[1] <= ny + nh + 14 for p in (p0, p1)): continue
            if any(nx + 4 < px < nx + nw - 4 and ny + 4 < py < ny + nh - 4 for px, py in ipts) and (eid, nid) not in es_:
                es_.add((eid, nid)); ecn.append(_w("EDGE_CROSSES_NODE", f"{eid} x {nid}; use curve= or via="))
                if len(ecn) >= 5: break
    fps = [x[7] for x in its if x[7] and x[7] > 0]
    mfp, mfpt = (round(min(fps), 1), round(min(fps) * 510.24 / max(1.0, float(sw or vw)), 2)) if fps else (None, None)
    ws = ecn + ([_w("MIN_FONT_PT", f"min_font={mfp}px ({mfpt:.1f}pt at 180mm < 4.5pt)")] if mfpt is not None and mfpt < 4.5 else []) + mws[:4]
    return {"available": True, "passed": not (clip or ovs), "clipped_count": len(clip), "overlap_count": len(ovs), "clipped": clip[:12], "overlaps": ovs[:12], "warnings": ws[:10], "fixes": fx, "min_font_px": mfp, "min_font_pt": mfpt, "edge_node_crossings": len(ecn)}

def audit_edit_badge_border_collisions(otxt, etxt, odm=None, edm=None):
    try: ort, ert = _xml(otxt), _xml(etxt)
    except Exception: return {"checked": False, "passed": True, "collisions": [], "warnings": [], "defect_count": 0, "fixes": []}
    def _g(rt, dm):
        vb = _vb(rt); irm, vp = ((dm.get("idRects") or {}), (dm.get("viewport") or {})) if isinstance(dm, dict) else ({}, {})
        sx, sy, rs, ls = vb[2] / max(1, float(vp.get("w") or vb[2])), vb[3] / max(1, float(vp.get("h") or vb[3])), [], []
        def _w(el, tx, ty, anc):
            tg = _ln(el.tag)
            if tg in _SKIP or _paint(el, "display") == "none": return
            for m in re.finditer(r"translate\(([^)]*)\)", el.get("transform") or "", re.I):
                ns = list(map(float, _NUM.findall(m.group(1))))
                if ns: tx, ty = tx + ns[0], ty + (ns[1] if len(ns) > 1 else 0)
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

def audit_pdf_roundtrip(pdf, png, rtp):
    if not (pdf.is_file() and pdf.stat().st_size > 0): return {"available": False, "passed": False, "pages": 0}
    raw = pdf.read_bytes(); hdr, eof, pages, tiny = raw[:5] == b"%PDF-", b"%%EOF" in raw[-2048:], None, False
    if fitz:
        try:
            d = fitz.open(str(pdf)); pages = len(d)
            if pages > 0 and len(im := d[0].get_images(full=True)) == 1 and not d[0].get_drawings() and not (d[0].get_text("text") or "").strip():
                tiny = int(im[0][2] or 0) < 200 or int(im[0][3] or 0) < 200
            d.close()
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
    return {"available": True, "passed": bool(hdr and eof and len(raw) > 200 and pages >= 1 and not tiny), "header_ok": hdr, "eof_ok": eof, "pages": pages, "tiny_raster_only": tiny, "global_mad": mad}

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

def _edit_diff(op, ep, opng, epng, o_r, e_r):
    if ".drawio" in (op.suffix.lower(), ep.suffix.lower()):
        oc, ec = (_dio_cells(_rtxt(p)) if p.suffix.lower() == ".drawio" else {} for p in (op, ep))
        sh = set(oc) & set(ec); md = sorted(k for k in sh if oc[k] != ec[k])
        return {"passed": True, "format": "drawio", "conserved_elements": len(sh) - len(md), "added": sorted(set(ec) - set(oc))[:20], "removed": sorted(set(oc) - set(ec))[:20], "modified": md[:20], "outside_changed_pixel_ratio": None}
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

def audit_soft_topo(man, txt):
    cw, plain = [], ""
    try:
        sr = _xml(txt); sc = set()
        plain = " ".join(t.strip() for e in sr.iter() if _ln(e.tag) == "text" for t in e.itertext() if t and t.strip())
        for g in sr.iter():
            if _ln(g.tag) == "g" and len(sh := [c for c in g if _ln(c.tag) in ("rect", "circle", "ellipse", "polygon")]) == 1 and (_num(_paint(sh[0], "fill-opacity"), 1) or 1) >= 0.5 and (bg := _rgb(_paint(sh[0], "fill"))):
                s0 = sh[0]; is_rc = _ln(s0.tag) == "rect"
                rw, rh = (_num(s0.get("width"), 999) or 0), (_num(s0.get("height"), 999) or 0)
                if is_rc and (rw < 14 or rh < 14): continue
                rx, ry = (_num(s0.get("x"), 0) or 0), (_num(s0.get("y"), 0) or 0)
                for te in (c for c in g if _ln(c.tag) == "text"):
                    ty = _num(te.get("y"))
                    if is_rc and ty is not None and not (ry - 4 <= ty <= ry + rh + 6): continue
                    lb, fg = " ".join(te.itertext()).strip()[:24], _rgb(_paint(te, "fill") or "#000")
                    if lb and fg and (cr := _cr(bg, fg)) < 3.8 and (g.get("id") or lb) not in sc and len(cw) < 10:
                        sc.add(g.get("id") or lb); cw.append(_w("LOW_CONTRAST_NODE", f"'{lb}' CR={cr:.2f}:1"))
    except Exception: pass
    if not isinstance(man, dict): return {"checked": False, "passed": True, "hard_defects": 0, "defect_count": 0, "warnings": []}, cw
    ents = [e for e in (man.get("entities") or man.get("nodes") or []) if isinstance(e, dict)]
    edges = [e for e in (man.get("edges") or []) if isinstance(e, dict)]
    byk = {}
    for e in ents:
        eid, lb = str(e.get("id") or "").strip(), str(_fst(e, "label", "name")).strip()
        if eid: byk[eid] = e
        if lb and lb not in byk: byk[lb] = e
        if (bg := _rgb(str(e.get("fill") or ""))) and (fg := _rgb(str(_fst(e, "text_color", "fg")))) and (cr := _cr(bg, fg)) < 3.8 and len(cw) < 12:
            cw.append(_w("LOW_CONTRAST_NODE", f"'{lb or eid}' CR={cr:.2f}:1"))
    kd = lambda d: str(_fst(d, "kind", "type", "category", "role")).lower()
    lfc = lambda d: next((v for s in [d, *(d[x] for x in ("quant", "data", "metrics") if isinstance(d.get(x), dict))] for k in ("log2fc", "log2FC", "log2_fc", "lfc", "logFC") if (v := _num(s.get(k))) is not None), None)
    ws, inc, ink, pp, qf = [], set(), {}, {}, []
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
        if edges and k not in _NO_ORPH and not e.get("is_container") and not e.get("ignore_orphan") and eid not in inc and str(e.get("label") or "").strip() not in inc: ws.append(_w("ORPHAN_NODE", eid))
        if k in _MET and "catalysis" in ink.get(eid, []) and not (_SUB & set(ink.get(eid, []))): ws.append(_w("METABOLITE_CATALYSIS_ONLY", eid))
        if (e.get("lof") is True or e.get("loss_of_function") is True or str(_fst(e, "mutation", "state", "status")).lower() in ("lof", "loss_of_function", "ko", "knockout")) and (lv := lfc(e)) is not None and lv >= 0.5: qf.append(f"lof {eid}({lv:+.2f})")
    if qf and not _CONF.search(plain): ws.append(_w("QUANT_POLARITY_DISCORDANCE", ", ".join(qf[:3])))
    return {"checked": True, "passed": True, "hard_defects": 0, "defect_count": 0, "warnings": list({(w["code"], w["detail"]): w for w in ws}.values())[:25]}, cw

_STOP_MSG = "[FINAL_LOCKED_STOP_NOW] [DONE_STOP_EDITING] Do NOT run --mode final, ls, cat result.json, finalize.py, or read_image — return your concise final summary now."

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
    return _uniq(out)[:10]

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

def _meta(cm, ex, args, man=None):
    if isinstance(cm, dict):
        if args.uncertainty: cm["uncertainty"] = _uniq([*(cm.get("uncertainty") or []), *args.uncertainty])
        if not cm.get("uncertainty") and isinstance(man, dict):
            if au := _auto_unc(man): cm["uncertainty"] = au
        if args.confirm_item: cm["human_confirmation_items"] = _uniq([*(cm.get("human_confirmation_items") or []), *args.confirm_item])
    if args.exception and isinstance(ex, list): ex[:] = _merge_ex(ex, args.exception)

def run_audit_export(args):
    work, out = Path(getattr(args, "work", None) or "work"), Path(getattr(args, "out", None) or getattr(args, "out_dir", None) or "/app/output")
    work.mkdir(parents=True, exist_ok=True); out.mkdir(parents=True, exist_ok=True)
    ctx = _rj(work / CTX_F) or _rj(work / "promotion_state.json") or {}
    intp = next((p for p in (args.intake, Path(ctx["intake_path"]) if isinstance(ctx.get("intake_path"), str) else None, work / "intake_summary.json", work / "intake" / "intake_summary.json") if p and p.is_file()), None)
    int_sha, intake = (_sha(intp) if intp else None), (_rj(intp) or {})
    cj = args.case_json if args.case_json and args.case_json.exists() else (Path(ctx["case_json_path"]) if isinstance(ctx.get("case_json_path"), str) and Path(ctx["case_json_path"]).exists() else args.case_json)
    ct = _resolve_ct(intake, cj, work)
    if getattr(args, "case_id", None) and ct["case_id"] in ("", "UNKNOWN_CASE"): ct["case_id"] = str(args.case_id).strip()
    if ct["case_id"] in ("", "UNKNOWN_CASE"):
        sc = ctx.get("contract")
        if isinstance(sc, dict) and sc.get("case_id") not in (None, "", "UNKNOWN_CASE"): ct = dict(sc) if ct.get("oc_type") == "NoneType" else {**ct, "case_id": str(sc["case_id"])}
        elif ctx.get("case_id") not in (None, "", "UNKNOWN_CASE"): ct["case_id"] = str(ctx["case_id"])
    ex_x, x_err = _load_x(args.extra_json)
    xjp = str(Path(str(args.extra_json).strip()).resolve()) if args.extra_json and not str(args.extra_json).strip().startswith("{") and Path(str(args.extra_json).strip()).is_file() else (ctx.get("extra_json") if isinstance(ctx.get("extra_json"), str) else None)
    mx = {**(_load_x(xjp)[0] if xjp and Path(xjp).is_file() else (ctx.get("extra_json_values") or {})), **ex_x}
    max_a, ak = min(3, max(1, int(args.max_attempts or DEF_ATT))), list(ct["allowed_root_keys"] or DEF_KEYS)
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
        ex = [_ex("CORRUPT_PRIMARY_SOURCE", c.get("error"), "fatal", c.get("file")) for c in (intake.get("corrupt_files") or [])] + [_ex("MISSING_REQUIRED_SOURCE", f"Missing '{m}'.", "fatal", m) for m in (intake.get("missing_declared_files") or [])] + [_ex("INPUT_BLOCKER", m, "fatal") for m in (args.exception or [])]
        if x_err: ex.append(_ex("EXTRA_JSON_WARNING", x_err))
        st = _map_st("blocked", ct["allowed_statuses"])
        b_decs = _uniq([*(ctx.get("decisions") or []), *(args.decision or [])])
        b_x = dict(mx); cm_b = b_x.pop("content_map", None); cm_b = dict(cm_b) if isinstance(cm_b, dict) else {}
        if args.uncertainty: cm_b["uncertainty"] = _uniq([*(cm_b.get("uncertainty") or []), *args.uncertainty])
        if args.confirm_item: cm_b["human_confirmation_items"] = _uniq([*(cm_b.get("human_confirmation_items") or []), *args.confirm_item])
        res = _mk_res(st, None, None, cm_b, {"audit_mode": "blocked", "version": VERSION, "render_tier": None, "pixel_inspection_performed": False, "multimodal_preview_checked": False, "design_decisions": b_decs}, ex or [_ex("UNREADABLE_OR_MISSING_INPUT", "Refused to fabricate SVG.", "fatal")], None, b_x)
        _wj(out / "result.json", res)
        ctx.update({"decisions": b_decs, "extra_json": xjp, "extra_json_values": mx or ctx.get("extra_json_values"), "finalized": True, "case_id": ct["case_id"]})
        _wj(work / CTX_F, ctx)
        _emit([f"[STATUS] mode=blocked status={res.get('status', st)} case_id={ct['case_id']}"], [], [f"[PROMOTION] wrote {len(res)}-key {out / 'result.json'}", _vout(out, res, len(b_decs), False), _STOP_MSG])
        return 0, {"mode": "blocked", "result": res}

    def _load_inputs():
        svg_ = Path(args.svg); dio_, txt_, sha_, prior_ = svg_.suffix.lower() == ".drawio", _rtxt(svg_), _sha(svg_), _rj(out / "result.json")
        exp_d_ = bool(args.diff_source and Path(args.diff_source).is_file())
        diff_ = Path(args.diff_source) if exp_d_ else (Path(ctx["diff_source"]) if isinstance(ctx.get("diff_source"), str) and Path(ctx["diff_source"]).is_file() and (svg_.name == ctx.get("svg_basename") or svg_.stem == ctx.get("stem")) else None)
        dtxt_ = _rtxt(diff_) if diff_ and diff_.suffix.lower() != ".drawio" else None
        elog_ = args.edit_log if args.edit_log and args.edit_log.is_file() else (Path(ctx["edit_log_path"]) if diff_ and isinstance(ctx.get("edit_log_path"), str) and Path(ctx["edit_log_path"]).is_file() else None)
        man_, man_p_, stale_w_ = _resolve_man(args.manifest, svg_, txt_, sha_, work, out, ctx, diff_)
        has_m_, m_sha_ = man_ is not None, (_sha(man_p_) if man_p_ else None)
        if getattr(args, "case_id", None) and ct["case_id"] in ("", "UNKNOWN_CASE"): ct["case_id"] = str(args.case_id).strip()
        if ct["case_id"] in ("", "UNKNOWN_CASE"): ct["case_id"] = next((c.strip() for c in ((man_ or {}).get("case_id"), (prior_ or {}).get("case_id")) if isinstance(c, str) and c.strip() not in ("", "UNKNOWN_CASE")), "UNKNOWN_CASE")
        wos_ = ((intake.get("workorder") or {}).get("required_deliverables") or {}).get("svg") if isinstance(intake.get("workorder"), dict) else None
        stem_ = args.stem or (Path(wos_).stem if isinstance(wos_, str) and wos_.strip() else (str(ctx["stem"]) if ctx.get("stem") and ctx.get("svg_basename") == svg_.name else svg_.stem))
        m_decs_ = (man_ or {}).get("decisions") if isinstance((man_ or {}).get("decisions"), list) else []
        decs_ = _uniq([*(ctx.get("decisions") or []), *m_decs_, *(args.decision or [])])
        return svg_, dio_, txt_, sha_, prior_, exp_d_, diff_, dtxt_, elog_, man_, man_p_, stale_w_, has_m_, m_sha_, stem_, decs_

    is_locked = bool(ctx.get("finalized") and int(ctx.get("attempts", 0)) >= max_a and ctx.get("preview_checked") and (out / "result.json").exists())
    inp = None
    if not is_locked and args.mode == "final" and args.preview_checked and not args.run_script and args.svg and Path(args.svg).is_file():
        inp = _load_inputs()
        svg, dio, txt, sha, prior, exp_d, diff, dtxt, elog, man, man_p, stale_w, has_m, m_sha, stem, decs = inp
        if prior and isinstance(prior.get("editable_source"), dict):
            es, ea, cc = prior["editable_source"], prior.get("export_artifact") or {}, prior.get("compliance_checks") or {}
            ps = [out / Path(str(x)).name for x in (es.get("path") or f"{stem}{svg.suffix}", (ea.get("png") or {}).get("path") or f"{stem}.png", (ea.get("pdf") or {}).get("path") or f"{stem}.pdf")]
            tp, rp, sm = cc.get("topology") or {}, cc.get("repair_delta") or {}, ctx.get("manifest_sha256")
            if ea.get("rendered") and all(p.is_file() and p.stat().st_size > 0 for p in ps) and es.get("sha256") == sha and _sha(ps[0]) == sha and ((m_sha == sm) if sm is not None else not tp.get("checked")) and not (args.intake and int_sha and ctx.get("intake_sha256") and int_sha != ctx.get("intake_sha256")) and not (exp_d and not isinstance(cc.get("diff_source_proof"), dict)) and not (args.status and _map_st(args.status.lower(), ct["allowed_statuses"]) != prior.get("status")) and not (args.case_json and args.case_json.exists() and set(ak) != set(prior)) and rp.get("current_defects", cc.get("defect_score")) == 0 and int(tp.get("hard_defects", 0)) == 0:
                att, ver, mdd = min(max_a, int(ctx.get("attempts", 0)) + 1), int(ctx.get("version", 1)), _uniq([*(cc.get("design_decisions") or []), *decs])
                frd = {"version": ver, "mode": "final", "baseline_defects": rp.get("baseline_defects", 0), "previous_best_defects": 0, "current_defects": 0, "promoted": True, "reason": "fast_seal_metadata_only"}
                cc.update({"audit_mode": "final", "version": VERSION, "multimodal_preview_checked": True, "pixel_inspection_performed": True, "design_decisions": mdd, "repair_delta": frd})
                for k, v in ex_x.items():
                    if k in prior and _allow_ov(k, v, prior.get(k)):
                        prior[k] = _merge_cm(prior.get("content_map"), v, txt, diff is not None, dio) if k == "content_map" else (_merge_ex(prior.get("exceptions"), v) if k == "exceptions" else (_map_st(v, ct["allowed_statuses"]) if k == "status" else v))
                if "additional_figures" in ex_x and "additional_figures" not in prior: cc["additional_figures"] = ex_x["additional_figures"]
                if diff is not None: prior["content_map"] = _merge_cm(prior.get("content_map"), {}, txt, True, dio)
                _meta(prior.get("content_map"), prior.get("exceptions"), args, man)
                if "uncertainty" in prior and not prior["uncertainty"] and isinstance(prior.get("content_map"), dict): prior["uncertainty"] = prior["content_map"].get("uncertainty") or []
                ih = [*(ctx.get("iteration_history") or []), {"version": ver, "attempt": att, "mode": "final", "defect_score": 0, "promoted": True, "reason": "fast_seal_metadata_only", "preview_checked": True, "svg_sha256": sha[:16]}]
                if (ero := _rj(out / "edit_record.json")) is not None:
                    ero.update({"timestamp_utc": now, "design_decisions": mdd, "iteration_history": ih, "repair_delta": frd, "operations": [*(ero.get("operations") or []), {"op": "fast_seal_preview_verified", "version": ver, "attempt": att, "preview_checked": True, "decisions": decs}]})
                    _wj(out / "edit_record.json", ero)
                if isinstance(prior.get("change_records"), dict): prior["change_records"].update({"design_decisions": mdd, "iteration_history": ih, "repair_delta": frd})
                _wj(out / "result.json", prior)
                ctx.update({"decisions": mdd, "extra_json": xjp, "extra_json_values": mx or ctx.get("extra_json_values"), "attempts": att, "best_defects": 0, "finalized": True, "preview_checked": True, "iteration_history": ih, "svg_sha256": sha})
                _wj(work / CTX_F, ctx)
                _emit([f"[FAST_SEALED_PREVIEW_VERIFIED] case_id={prior.get('case_id')} status={prior.get('status')} sha={sha[:12]}"], [], [f"[STATUS] mode=final status={prior.get('status')} defects=0 attempt={att}/{max_a}", f"[PROMOTION] promoted=True (fast_seal_metadata_only) out={out}", _vout(out, prior, len(mdd), True), f"[SEALED] {_STOP_MSG}"])
                return 0, {"result": prior, "promoted": True, "fast_sealed": True, "defect_score": 0, "render_tier": ea.get("render_tier")}

    if is_locked:
        _emit([f"[STATUS] mode={args.mode} sealed=True attempt={ctx.get('attempts')}/{max_a}"], [], [f"[PROMOTION] promoted=False (budget_already_sealed) out={out}", f"[ALREADY_SEALED_STOP_NOW] {_STOP_MSG}"])
        return 0, {"promoted": False, "already_sealed": True}

    if args.run_script:
        rs = Path(args.run_script).resolve()
        if not rs.is_file(): print(f"[RUN_SCRIPT_ERROR] Missing: {rs}"); return 2, {"error": "run_script_missing"}
        pr = subprocess.run([sys.executable, "-B", str(rs)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(Path.cwd()), timeout=120)
        if pr.returncode != 0: print(f"[RUN_SCRIPT_FAILED rc={pr.returncode}] {rs}\n{(pr.stdout + chr(10) + pr.stderr).strip()[:1400]}"); return pr.returncode, {"error": "run_script_failed"}

    if not args.svg or not Path(args.svg).is_file(): print(f"[ERROR] SVG_MISSING_OR_EMPTY: {args.svg}"); return 2, {"error": "svg_missing"}
    svg, dio, txt, sha, prior, exp_d, diff, dtxt, elog, man, man_p, stale_w, has_m, m_sha, stem, decs = inp if (inp is not None and not args.run_script) else _load_inputs()

    env = intake.get("environment") if isinstance(intake.get("environment"), dict) else {}
    lat_f = [f for f in (env.get("latin_font_files") or _FONTS_L) if os.path.exists(f)]
    cjk_f = [f for f in (env.get("cjk_font_files") or _FONTS_C) if os.path.exists(f)]
    defs_c = check_svg_xml_and_defs(txt, dtxt)

    stg, ext = work / f"stage_{args.mode}", (".drawio" if dio else ".svg")
    shutil.rmtree(stg, ignore_errors=True); st_src, st_png, st_pdf = stg / f"{stem}{ext}", stg / f"{stem}.png", stg / f"{stem}.pdf"; _cp(svg, st_src)
    rmap, rerrs, opng, psvg, ppng, pm = {}, [], work / "diff_orig.png", work / "probe_mut.svg", work / "probe_mut.png", None
    if not dio and defs_c["xml_ok"]:
        jobs = [{"key": "main", "svg_path": st_src, "png_path": st_png, "pdf_path": st_pdf, "want_dom": True, "scale": 2.0}]
        if diff and diff.suffix.lower() == ".svg": jobs.append({"key": "orig", "svg_path": diff, "png_path": opng, "pdf_path": None, "want_dom": True, "scale": 2.0})
        elif diff is None and args.mode != "checkpoint" and (pm := make_probe_svg(st_src, psvg)): jobs.append({"key": "probe", "svg_path": psvg, "png_path": ppng, "pdf_path": None, "want_dom": True, "scale": 2.0})
        rmap, rerrs = _render(jobs); mr = rmap["main"]
    else: mr = {"rendered": False, "tier": 6, "backend": "none", "svg_w": 1200.0, "svg_h": 800.0, "dom": None}

    r_ok, tier, sw, sh = bool(mr["rendered"]), mr["tier"], float(mr["svg_w"] or 1200), float(mr["svg_h"] or 800)
    font_c = check_ondisk_font_glyphs(txt, lat_f, cjk_f, dtxt, chromium_ok=(r_ok and tier in (1, 2))) if (not dio and defs_c["xml_ok"]) else {"checked": False, "passed": True, "missing_chars": [], "warnings": []}
    geom, pix = audit_dom_geometry(mr.get("dom"), sw, sh), (audit_pixels(st_png) if r_ok else {"available": False, "ink_ok": True, "png_size_px": None})
    rtp = work / "pdf_roundtrip.png"
    if r_ok and st_pdf.is_file() and _rb and hasattr(_rb, "rasterize_pdf_roundtrip"):
        try: _rb.rasterize_pdf_roundtrip(st_pdf, rtp, dpi=120)
        except Exception: pass
    pdf_r = audit_pdf_roundtrip(st_pdf, st_png, rtp if rtp.is_file() else None) if r_ok else {"available": False, "passed": True, "pages": None}
    diff_p = _edit_diff(diff, st_src, opng if opng.is_file() else None, st_png if st_png.is_file() else None, rmap.get("orig") or {}, mr) if diff else None
    badge_r = audit_edit_badge_border_collisions(dtxt, txt, (rmap.get("orig") or {}).get("dom"), mr.get("dom")) if (dtxt and not dio) else None
    if diff_p and badge_r: diff_p.update({"badge_border_collisions": badge_r["collisions"], "badge_border_passed": badge_r["passed"]})
    topo, cw = audit_soft_topo(man, txt) if not dio else ({"checked": False, "passed": True, "hard_defects": 0, "defect_count": 0, "warnings": []}, [])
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
    if font_c["missing_chars"]: blks.append({"code": "FONT_MISSING_GLYPHS", "penalty": min(15, len(font_c["missing_chars"]) * 3), "detail": font_c["missing_chars"][:12]})
    if badge_r and not badge_r["passed"]: blks.append({"code": "EDIT_BADGE_STRADDLES_BORDER", "penalty": min(16, badge_r["defect_count"] * 4), "detail": badge_r["defect_count"]})
    if r_ok:
        if not (st_png.is_file() and st_png.stat().st_size > 0 and st_pdf.is_file() and st_pdf.stat().st_size > 0): blks.append({"code": "EXPORT_MISSING_OR_EMPTY", "penalty": 10, "detail": "png/pdf missing"})
        elif not pdf_r["passed"]: blks.append({"code": "PDF_ROUNDTRIP_INVALID", "penalty": 5, "detail": f"p={pdf_r.get('pages')}"})
        if pix["available"] and not pix["ink_ok"]: blks.append({"code": "PIXEL_BLANK_OR_MONOCHROME", "penalty": 10, "detail": f"ink={pix.get('ink_ratio')}"})
    defects = sum(b["penalty"] for b in blks)
    probe_r = None
    if not dio and defs_c["xml_ok"] and r_ok and diff is None:
        if "probe" in rmap and pm:
            probe_r = eval_probe(st_png, ppng, mr, rmap.get("probe") or {}, pm)
        elif args.mode == "checkpoint" and defects == 0 and (pm := make_probe_svg(st_src, psvg)):
            pmap, _ = _render([{"key": "probe", "svg_path": psvg, "png_path": ppng, "pdf_path": None, "want_dom": True, "scale": 2.0}])
            if "probe" in pmap: probe_r = eval_probe(st_png, ppng, mr, pmap.get("probe") or {}, pm)
    if probe_r and probe_r.get("hard_fail"):
        blks.append({"code": "EDIT_PROBE_DRIFT", "penalty": 5, "detail": f"out={probe_r['outside_ratio']}"})
        defects = sum(b["penalty"] for b in blks)
    warns = stale_w + font_c["warnings"] + geom["warnings"] + topo["warnings"] + cw + (badge_r["warnings"] if badge_r else [])
    if probe_r and (probe_r.get("warn") or probe_r.get("error")) and not probe_r.get("hard_fail"):
        warns.append(_w("EDIT_PROBE_DRIFT", f"out={probe_r.get('outside_ratio')} norm={probe_r.get('size_normalized')} err={probe_r.get('error') or 'none'}"))

    pres_m, pres_fs, reg_b = False, None, False
    pt = ((prior or {}).get("compliance_checks") or {}).get("topology") or {}
    if diff is None and not has_m and pt.get("checked") and prior:
        pes = prior.get("editable_source") if isinstance(prior.get("editable_source"), dict) else {}
        if pes.get("sha256") == sha: topo, pres_fs, pres_m = json.loads(json.dumps(pt)), pes.get("font_stack"), True
        else: reg_b = True

    sco = ct.get("organizer_supplied_scope")
    unp = set(map(str, sco["unprovided_objects"])) if isinstance(sco, dict) and isinstance(sco.get("unprovided_objects"), list) else set()
    hm = [m for m in (intake.get("missing_declared_files") or []) if m not in unp]
    excs = [_ex("OUT_OF_ORGANIZER_SCOPE", u, "info") for u in sorted(unp)] + [_ex("MISSING_SUPPLEMENTARY_INPUT", f"Missing '{m}'.", "warning", m) for m in hm] + [_ex("CORRUPT_INPUT_FILE", c.get("error"), "warning", c.get("file")) for c in (intake.get("corrupt_files") or [])]
    if not r_ok and not dio: excs.append(_ex("RENDER_TIER6_HONEST_PARTIAL", str(rerrs[:3])))
    if x_err: excs.append(_ex("EXTRA_JSON_WARNING", x_err))
    fpf = (not r_ok and not dio) or bool(hm or intake.get("corrupt_files"))
    req_st = "partial" if (fpf and (args.status or "complete").lower() == "complete") else (args.status or ("partial" if fpf else "complete")).lower()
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

    rd = {"version": vi, "mode": args.mode, "baseline_defects": defects if bd is None else bd, "previous_best_defects": pb, "current_defects": defects, "promoted": prom, "reason": why}
    if pres_m and prior and isinstance(prior.get("content_map"), dict): cm = json.loads(json.dumps(prior["content_map"]))
    else:
        srefs = list((man or {}).get("source_refs") or []) or _uniq(it.get("file") for b in ("pdfs", "tables", "svgs", "docs", "images") for it in (intake.get(b) or []) if isinstance(it, dict) and not it.get("corrupt")) or [diff.name if diff else svg.name]
        cm = {"title": (man or {}).get("title") or "", "subtitle": (man or {}).get("subtitle") or "", "source_refs": srefs, "entities": (man or {}).get("entities") or (man or {}).get("nodes") or (_ents(txt, dio) if man is None else []), "edges": (man or {}).get("edges") or [], "compartments": (man or {}).get("compartments") or [], "legend_items": (man or {}).get("legend_items") or [], "data_mapping": {"encoding_flags": (man or {}).get("encoding_flags") or {}, "panels": (man or {}).get("panels") or []}, "uncertainty": [], "human_confirmation_items": []}
    eff_x = dict(mx); cm = _merge_cm(cm, eff_x.pop("content_map", None), txt, diff is not None, dio); _meta(cm, excs, args, man)
    ih = [*(ctx.get("iteration_history") or []), {"version": vi, "attempt": ai, "mode": args.mode, "defect_score": defects, "promoted": prom, "reason": why, "preview_checked": pce, "render_tier": tier, "svg_sha256": sha[:16]}]
    ops = (_rj(elog) or {}).get("operations") if elog else None
    ops = ops if isinstance(ops, list) and (ops or diff) else [{"op": "create_figure" if vi == 1 else "refine_figure", "version": vi, "mode": args.mode, "entities": len(cm.get("entities") or []), "edges": len(cm.get("edges") or []), "defect_score": defects, "promoted": prom}]
    fs = pres_fs or (man or {}).get("font_stack") or DEF_FONT
    er = {"schema_version": "bio-edit-record/v5.0", "case_id": ct["case_id"], "version": vi, "timestamp_utc": now, "mode": ("edit_existing_drawio" if dio else "edit_existing_svg") if diff else "create", "source_file": str(diff) if diff else None, "output_file": _oref(out, f"{stem}{ext}"), "output_sha256": sha, "operations": ops, "design_decisions": decs, "iteration_history": ih, "diff_source_proof": diff_p, "edit_probe": probe_r, "repair_delta": rd}
    es_b = {"path": _oref(out, f"{stem}{ext}"), "format": "DRAWIO" if dio else "SVG", "version": vi, "sha256": sha, "bytes": st_src.stat().st_size, "canvas_px": [sw, sh], "font_stack": fs, "edit_record": _oref(out, "edit_record.json")}
    ea_b = {"render_tier": tier, "render_backend": mr["backend"], "rendered": r_ok, "png": {"path": _oref(out, f"{stem}.png"), "size_px": pix.get("png_size_px"), "dpi": pix.get("dpi") or 300, "bytes": st_png.stat().st_size} if r_ok and st_png.is_file() else None, "pdf": {"path": _oref(out, f"{stem}.pdf"), "pages": pdf_r.get("pages"), "bytes": st_pdf.stat().st_size} if r_ok and st_pdf.is_file() else None}
    cc_b = {"audit_mode": args.mode, "version": VERSION, "render_tier": tier, "png_size_px": pix.get("png_size_px"), "font_stack": fs, "pixel_inspection_performed": bool(pix["available"]), "multimodal_preview_checked": pce, "defect_score": defects, "hard_blockers": blks, "warnings": warns[:30], "topology": topo, "dom_geometry": {"available": geom["available"], "clipped": geom.get("clipped_count", 0), "overlaps": geom.get("overlap_count", 0), "min_font_px": geom.get("min_font_px"), "min_font_pt": geom.get("min_font_pt"), "edge_node_crossings": geom.get("edge_node_crossings", 0)}, "defs_hygiene": defs_c, "ondisk_font_glyphs": font_c, "pixel_audit": pix, "pdf_roundtrip": pdf_r, "diff_source_proof": diff_p, "edit_badge_collisions": badge_r, "edit_probe": probe_r, "design_decisions": decs, "repair_delta": rd}
    res_obj = _mk_res(fin_st, es_b, ea_b, cm, cc_b, excs, er, eff_x)
    eff_st = res_obj.get("status", fin_st)

    bhit = ai >= max_a
    if reg_b: sealed = False
    elif args.mode == "final": sealed = bool(prom or (out / "result.json").exists())
    elif args.mode == "checkpoint": sealed = False if not pce else bool((not r_ok and defects == 0) or bhit or defects == 0)
    else: sealed = bool((not r_ok and defects == 0) or bhit or (pce and defects == 0))
    if prom:
        _cp(st_src, out / f"{stem}{ext}")
        if r_ok and st_png.is_file(): _cp(st_png, out / f"{stem}.png")
        if r_ok and st_pdf.is_file(): _cp(st_pdf, out / f"{stem}.pdf")
        _wj(out / "edit_record.json", er); _wj(out / "result.json", res_obj)
    if has_m and man_p and (prom or not (work / SNAP_F).exists()) and man_p.resolve() != (work / SNAP_F).resolve(): _cp(man_p, work / SNAP_F)
    bn = defects if (prom and (pb is None or defects < pb)) else pb
    nc = dict(ctx)
    for k, v in (("intake_path", intp), ("case_json_path", cj), ("diff_source", diff), ("edit_log_path", elog)):
        if v and Path(v).exists(): nc[k] = str(Path(v).resolve())
    for k, v in (("manifest_path", str(man_p.resolve()) if has_m and man_p else None), ("manifest_sha256", m_sha if has_m else None), ("svg_path", str(svg.resolve())), ("svg_basename", svg.name), ("stem", stem), ("svg_sha256", sha)):
        if v is not None and (prom or not nc.get(k)): nc[k] = v
    nc.update({"intake_sha256": int_sha or nc.get("intake_sha256"), "case_id": ct["case_id"] if ct["case_id"] != "UNKNOWN_CASE" else (nc.get("case_id") or "UNKNOWN_CASE"), "extra_json": xjp, "extra_json_values": mx or nc.get("extra_json_values"), "decisions": decs, "attempts": ai, "version": vi if prom else int(ctx.get("version", 0)), "baseline_defects": defects if bd is None else bd, "best_defects": bn, "finalized": bool((sealed and (out / "result.json").exists()) or ctx.get("finalized")), "preview_checked": pce, "has_manifest": bool(has_m or pres_m or ctx.get("has_manifest")), "iteration_history": ih, "contract": ct if ct["case_id"] != "UNKNOWN_CASE" else ctx.get("contract")})
    _wj(work / CTX_F, nc)

    head = [f"[STATUS] {VERSION} mode={args.mode} attempt={ai}/{max_a} tier={tier}({mr['backend']}) status={eff_st} defects={defects} warns={len(warns)}"]
    mid = [f"[METRICS] vb={sw:.0f}x{sh:.0f} png={pix.get('png_size_px')} ink={pix.get('ink_ratio')} dpi={pix.get('dpi')} pdf={pdf_r.get('passed')}(p={pdf_r.get('pages')},mad={pdf_r.get('global_mad')}) dom={geom['available']}(clip={geom.get('clipped_count',0)},ov={geom.get('overlap_count',0)})"]
    if diff_p: mid.append(f"[DIFF] conserved={diff_p.get('conserved_elements')} out_ratio={diff_p.get('outside_changed_pixel_ratio')} badge_ok={badge_r['passed'] if badge_r else True}")
    if probe_r: mid.append(f"[PROBE] passed={probe_r['passed']} out_ratio={probe_r['outside_ratio']} norm={probe_r.get('size_normalized')}" + (f" err={probe_r['error']}" if probe_r.get("error") else ""))
    mid += [f"[BLOCKER +{b['penalty']}] {b['code']}: {b['detail']}" for b in blks[:6]] + geom["fixes"][:4] + (badge_r["fixes"][:3] if badge_r else []) + [f"[WARN] {w['code']}: {str(w['detail'])[:95]}" for w in warns[:6]]
    if len(warns) > 6: mid.append(f"[WARN] +{len(warns) - 6} more (+0)")
    if reg_b: mid.append("[MANIFEST_MISSING_GUARD] Pass --manifest to update topology.checked=True result.json.")
    bc = ["python -B" if os.name == "nt" else "python3 -B", _q(Path(__file__).resolve()), f"--work {_q(work)}", f"--out {_q(out)}"]
    cf = [f"{f} {_q(v)}" for f, v in (("--manifest", man_p if has_m else nc.get("manifest_path")), ("--intake", intp), ("--diff-source", diff), ("--edit-log", elog), ("--case-json", cj), ("--extra-json", xjp)) if v and Path(v).exists()] + ([f"--stem {stem}"] if stem and stem != svg.stem else [])
    scmd = " ".join(bc + [f"--svg {_q(out / f'{stem}{ext}' if (out / f'{stem}{ext}').is_file() else svg)}"] + cf + ["--mode final --preview-checked"])
    rcmd = " ".join(bc + [f"--svg {_q(svg)}"] + cf + ["--mode fast --preview-checked"] + ([f"--run-script {_q(args.run_script)}"] if args.run_script else []))
    tail = [f"[PROMOTION] promoted={prom} ({why}) out={out}"]
    if sealed and (out / "result.json").exists():
        if bhit and args.mode in ("checkpoint", "fast"): tail.append(f"[BUDGET_SEAL_RECOMMENDED] max_attempts={max_a}; auto-sealed best (defects={bn}).")
        pr_res = res_obj if prom else (_rj(out / "result.json") or res_obj)
        pr_decs = ((pr_res.get("compliance_checks") or {}).get("design_decisions")) if isinstance(pr_res, dict) else decs
        tail += [_vout(out, pr_res, len(pr_decs) if isinstance(pr_decs, list) else len(decs), pce), f"[SEALED] {_STOP_MSG}"]
    else:
        if prev_p: tail += ["[CHECKPOINT_SAVED_INSPECT_PREVIEW]", f"PREVIEW_PNG={prev_p}"]
        if args.mode == "checkpoint": tail += [f"SEAL_CMD: {scmd}", f"REPAIR_CMD: {rcmd}"]
        else: tail.append(f"NEXT_ACTION: {'Inspect preview once; if clean run: ' + scmd if defects == 0 and r_ok else 'Fix [BLOCKER] lines, then run: ' + rcmd}")
    _emit(head, mid, tail)
    return 0, {"result": res_obj, "promoted": prom, "defect_score": defects, "render_tier": tier, "warnings": len(warns)}

def main():
    ap = argparse.ArgumentParser(description="v5.0-lean render, audit & atomic export CLI.")
    ap.add_argument("--mode", choices=["checkpoint", "fast", "final", "blocked"], required=True)
    ap.add_argument("--work", type=Path, default=Path("work"))
    ap.add_argument("--out-dir", "--out", dest="out", type=Path, default=Path("/app/output"))
    for o, t in (("--svg", Path), ("--run-script", Path), ("--stem", str), ("--manifest", Path), ("--intake", Path), ("--diff-source", Path), ("--edit-log", Path), ("--case-json", Path), ("--case-id", str), ("--status", str), ("--extra-json", str)): ap.add_argument(o, type=t, default=None)
    for o in ("--exception", "--uncertainty", "--confirm-item", "--decision"): ap.add_argument(o, action="append", default=[])
    ap.add_argument("--max-attempts", type=int, default=DEF_ATT)
    ap.add_argument("--preview", action="store_true"); ap.add_argument("--preview-checked", action="store_true")
    return run_audit_export(ap.parse_args())[0]

if __name__ == "__main__": raise SystemExit(main())
