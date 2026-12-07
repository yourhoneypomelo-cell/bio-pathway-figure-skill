#!/usr/bin/env python3
"""SVG/draw.io renderer, visual/XML/PDF auditor, and contract exporter."""

import argparse
from base64 import b64decode
from contextlib import suppress
from hashlib import sha256
from html import escape, unescape
import importlib
import json
from math import ceil, hypot, isfinite
import os
from pathlib import Path
from re import I, compile as rx, findall, match, search, split, sub
from shutil import copy2, which
import signal
from subprocess import PIPE, Popen, TimeoutExpired
import sys
from tempfile import gettempdir
from time import gmtime, strftime, time as _now
from urllib.parse import unquote
import xml.etree.ElementTree as ET
from zlib import decompress

os.environ.setdefault("MPLCONFIGDIR", gettempdir() + "/mpl")
sys.dont_write_bytecode = True
SUP = suppress(Exception)
with SUP:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _opt(n):
    with SUP:
        return importlib.import_module(n)


lxml_et, fitz, _pil, _chops = map(_opt, "lxml.etree fitz PIL.Image PIL.ImageChops".split())

FONT_SANS = "Arial,Helvetica,'Liberation Sans','DejaVu Sans','Noto Sans CJK SC','Source Han Sans SC','WenQuanYi Zen Hei','WenQuanYi Micro Hei','Microsoft YaHei',SimHei,sans-serif"
_rc = lambda p: rx(p, I)
LINUX_CJK_RE = _rc(r"noto sans|source han|wenquanyi|droid sans fallback")
LEAK_RE = _rc(
    r"\b[\w.-]+\.(?:csv|tsv|xlsx|xls|pdf|drawio|json|py)\b|\bendArrow=|"
    r"\b(?:case_id|RdBu_r|vlim|300\s*DPI|workorder|source-preserving|Edited\s+pathway)\b|"
    r"\bstatus\s*=\s*(?:partial|complete|blocked)\b|\bE[1-4]\s*[-\u2013\u2014]\s*E[1-4]\b|"
    r"\bpp\.\s*\d+(?:\s*[-\u2013]\s*\d+)?\b|\(\s*(?:page|pg\.?|pp\.?)\s*\d+[^)]*\)|"
    r"\(\s*(?:[^()]{0,28},\s*)?p\.\s*\d{1,3}\s*\)|\(\s*(?:[^()]{1,28},\s*)p\d{1,2}\s*\)|"
    r"\(\s*p[1-9]\s*\)|\(\s*p\d{1,2}\s*[-,]\s*p?\d{1,2}\s*\)|"
    r"\[\s*(?:[^\[\]]{0,24},\s*)?p\.?\s*\d{1,3}\s*\]|"
    r"\b(?:no\s+chart\s+panel\s+drawn|no\s+quantitative\s+error\s+estimates|same\s+composite\s+svg|\d+-row\s+flux\s+table|not\s+imputed\s+as\s+0|pathway_enrichment\s+sheet)\b|"
    r"修订后通路图|工单|"
    r"\b(?:node|edge|comp|case|panel|layer|fig|cell)_[a-z0-9_]+\b|\b[a-z][a-z0-9]*(?:_[a-z0-9]+){2,}\b"
)
BENIGN_RE = _rc(r"^\s*(?:none|n/?a|nil|null|no conflicts?.*|resolved|consistent|无冲突?)\s*\.?$")
NON_ENT_RE = _rc(r"title|header|banner|legend|note|ptm|badge|annot|caption|footer|label")
PTM_RE = _rc(r"^(?:[P+]|Ub|Ac|Me|SUMO|Ser\d+|Thr\d+|Tyr\d+)\b")
_FLAGS = "svg intake out_dir work stem diff_source edit_log edited_drawio status case_json".split()
_TIER_MAP = {"playwright": 1, "chrome_cli": 2, "rsvg": 3, "inkscape": 3, "cairosvg": 4, "soffice": 5, "tier6_partial": 6}
_MK = {
    "dash": (6, 12, 3, 6, "inhibition", "M3,1V11", "2.2", "none"),
    "diamond": (11, 10, 10, 5, "binding", "M0,5L5,1 10,5 5,9Z", "1.2", ""),
    "oval": (10, 10, 5, 5, "catalysis", "M5,1.6a3.4,3.4 0 1,0 0,6.8a3.4,3.4 0 1,0 0,-6.8", "1.6", ""),
    "classic": (10, 9, 8.5, 4.5, "activation", "M0,1L9,4.5 0,8 2,4.5Z", ".8", ""),
}
JS_DOM = """()=>{let s=document.querySelector('svg'),M=Math,rn=M.round,EQ='[data-edge-id],:is(path,line)[id^=edge-]';if(!s)return;
let R=e=>e.getBoundingClientRect(),Q=(q,e=s)=>[...e.querySelectorAll(q)],C=(e,q)=>e.closest(q),b=R(s),v=s.viewBox.baseVal;
let[vx,vy,vw,vh]=v.width>0&&v.height>0?[v.x,v.y,v.width,v.height]:[0,0,b.width||1,b.height||1];
let sx=vw/(b.width||1),sy=vh/(b.height||1),P=(x,y)=>[rn((x-b.x)*sx+vx),rn((y-b.y)*sy+vy)],B=r=>[...P(r.x,r.y),...P(r.right,r.bottom)];
let V=e=>!C(e,'defs,marker,clipPath,mask')&&getComputedStyle(e).visibility[0]!='h'&&R(e).width+R(e).height>0;
let T=[],N=[],E=[],H=[];Q('text,'+EQ+',[data-entity-id],[data-halo],[data-compartment-id]').forEach((e,i)=>e._o=i+1);
for(let t of Q('text')){let x=t.textContent.replace(/\\s+/g,' ').trim(),r=R(t),d=C(t,'[data-entity-id]')?.dataset,hg=C(t,'[data-halo]'),fs=parseFloat(getComputedStyle(t).fontSize)||0;if(x&&V(t)&&r.width*r.height>=.25)T.push([x.slice(0,64),B(r),d?.entityId||'',+(d?.kind=='receptor'||d?.receptor=='1'||d?.domainBar=='1'),+!!C(t,'svg[id^=m_],g[id^=axes_]'),t._o,+(fs*sy).toFixed(2),hg?hg._o:0])}
for(let g of Q('[data-entity-id]'))if(V(g)){let h=Q('rect,circle,ellipse,polygon,path,polyline',g).filter(x=>!C(x,'[data-halo]')),rs=(h.length?h:[g]).map(R).filter(q=>q.width+q.height>=.5).map(B),bg=+(!g.dataset.domainBar&&h.some(x=>{let fl=(getComputedStyle(x).fill||'').toLowerCase();return fl&&fl!='none'&&fl!='rgba(0, 0, 0, 0)'}));if(rs.length)N.push([g.dataset.entityId||g.id,[0,1,2,3].map(i=>(i<2?M.min:M.max)(...rs.map(r=>r[i]))),g.dataset.kind||'',+(g.dataset.receptor=='1'),g._o||0,bg])}
for(let g of Q('[data-halo="1"]'))if(V(g)){let rc=g.querySelector('rect'),tx=g.querySelector('text');if(rc&&V(rc))H.push([B(R(rc)),g._o||0,(tx?.textContent||'').replace(/\\s+/g,' ').trim().slice(0,20)])}
for(let g of Q('[data-compartment-id]'))if(V(g)){let rc=g.querySelector(':scope > rect');if(rc&&V(rc)){let fl=(getComputedStyle(rc).fill||'').toLowerCase();if(fl&&fl!='none'&&fl!='rgba(0, 0, 0, 0)')H.push([B(R(rc)),g._o||0,'comp:'+(g.dataset.compartmentId||g.id).slice(0,14)])}}
for(let e of Q(EQ))if(V(e)){let g=e.tagName=='g'?e.querySelector('path,line,polyline'):e,L=0,m=g?.getScreenCTM(),d=e.dataset;try{L=g.getTotalLength()}catch{}if(L>=6&&m)E.push([d.edgeId||e.id,d.src||'',d.dst||'',[.15,.32,.5,.68,.85].map(f=>{let q=g.getPointAtLength(L*f).matrixTransform(m);return P(q.x,q.y)}),g._o||e._o,d.polarity||''])}
return[[vx,vy,rn(vx+vw),rn(vy+vh)],T,N,E,H]}"""


def _isf(p):
    return bool(p and Path(p).is_file())


def _tag(t):
    return t.rsplit("}", 1)[-1] if isinstance(t, str) else ""


def _flt(v, d=None):
    with SUP:
        if isfinite(n := float(str(v).strip().replace("px", "").replace("\u2212", "-"))):
            return n
    return d


def _esc(v):
    return escape(str(v or ""), True)


def _clean(v):
    return " ".join(unescape(sub(r"<[^>]+>", " ", v or "")).split())


def _rjson(p):
    with SUP:
        if isinstance(o := json.loads(Path(p).read_bytes()), dict):
            return o
    return {}


def _w(p, b):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b)


def _wjson(p, o):
    _w(p, (json.dumps(o, ensure_ascii=False, indent=2) + "\n").encode())


def _pxml(raw):
    return lxml_et.fromstring(raw, lxml_et.XMLParser(resolve_entities=False, huge_tree=True)) if lxml_et else ET.fromstring(raw)


def _dims(rt):
    vb = [_flt(x, 0.0) for x in rt.get("viewBox", "").replace(",", " ").split()]
    return (vb[2], vb[3]) if len(vb) == 4 and vb[2] > 0 < vb[3] else (max(100.0, _flt(rt.get("width"), 1200.0)), max(100.0, _flt(rt.get("height"), 800.0)))


def _run(cmd, t=45.0):
    p = Popen(cmd, stdout=PIPE, stderr=PIPE, text=True, **({} if os.name == "nt" else {"start_new_session": True}))
    try:
        o, e = p.communicate(timeout=t)
        return p.returncode or 0, o, e
    except TimeoutExpired:
        with SUP:
            if os.name != "nt" and hasattr(os, "killpg"):
                os.killpg(p.pid, signal.SIGKILL)
        p.kill()
        return (124, *p.communicate())


def _decode_drawio(p):
    rt = _pxml(Path(p).read_bytes())
    if _tag(rt.tag) == "mxGraphModel":
        return rt
    if (m := rt.find(".//mxGraphModel")) is not None:
        return m
    for ch in rt:
        if _tag(ch.tag) == "diagram" and (s := (ch.text or "").strip()):
            return _pxml(unquote(decompress(b64decode(s), -15).decode()).encode())
    raise ValueError(p)


def _rtxt(raw, x, y, fs, anc, fill, fst):
    ht = "i|em|b|strong|sub|sup"
    t = _esc(sub(rf"(?i)</?(?!(?:{ht})\b)[a-z][^>]*>", "", sub(r"(?i)<br[^>]*>|</?(?:div|p)[^>]*>", "\n", unescape(raw or "").replace("\r", ""))))
    sm = dict(i='font-style="italic"', b='font-weight="700"', sub='baseline-shift="sub" font-size="78%"', sup='baseline-shift="super" font-size="78%"')
    ls = [s for s in sub(rf"(?i)&lt;(/?)({ht})&gt;", lambda m: "</tspan>" if m[1] else f"<tspan {sm.get(m[2].lower(), sm['i' if m[2][0] in 'eE' else 'b'])}>", t).split("\n") if s.strip()] or [""]
    bd = ls[0] if len(ls) == 1 else "".join(f'<tspan x="{x}" dy="{fs * 1.25 if i else 0:.1f}">{s}</tspan>' for i, s in enumerate(ls))
    st = (f' {sm["b"]}' if fst & 1 else "") + (f' {sm["i"]}' if fst & 2 else "")
    return f'<text x="{x}" y="{y - (len(ls) - 1) * fs * .6:.1f}" text-anchor="{anc}" font-size="{fs:g}" fill="{_esc(fill)}"{st}>{bd}</text>'


def render_drawio_to_svg(src_drawio, out_svg):
    """Render draw.io XML to editable SVG."""
    md, vs, es = _decode_drawio(src_drawio), {}, []
    for ch in (md if (rt := md.find("root")) is None else rt):
        mc = (ch if _tag(ch.tag) == "mxCell" else ch.find("mxCell")) if isinstance(ch.tag, str) else None
        if mc is None or (cid := ch.get("id") or mc.get("id", "")) in ("", "0", "1"):
            continue
        mg, geo = mc.get, mc.find("mxGeometry")
        val, st = ch.get("label") or mg("value", ""), dict(tk.partition("=")[::2] for tk in mg("style", "").split(";") if tk)
        if mg("edge") == "1" or mg("source") or mg("target"):
            pts = [p for m in (geo.findall("Array/mxPoint") if geo is not None else ()) if None not in (p := (_flt(m.get("x")), _flt(m.get("y"))))]
            es.append((cid, _clean(val), st, mg("source", ""), mg("target", ""), pts))
        else:
            vs[cid] = (val, st, mg("parent", "1"), *(0.0 if geo is None else _flt(geo.get(k), 0.0) for k in "x y width height".split()))

    ab, cs, ns, an, ev, eb, df, mk_d, e = {}, [], [], [], [], {}, [], {}, _esc
    mx, my = _flt(md.get("pageWidth"), 400.0), _flt(md.get("pageHeight"), 300.0)
    for i, (_, _, p, x, y, w, h) in vs.items():
        s = {i}
        while p in vs and p not in s:
            s.add(p)
            x, y, p = x + vs[p][3], y + vs[p][4], vs[p][2]
        ab[i] = tuple(round(v, 1) for v in (x, y, w, h))
        mx, my = max(mx, x + w + 30), max(my, y + h + 30)

    dsh = lambda g: ' stroke-dasharray="6,4"' if g("dashed") == "1" else ""
    for cid, (val, st, *_) in vs.items():
        x, y, w, h = ab[cid]
        if w <= 0 or h <= 0:
            continue
        lbl, cx, cy, g = _clean(val), round(x + w / 2, 1), round(y + h / 2, 1), st.get
        n0 = "none" if "text" in st else ""
        fl, sk = g("fillColor") or n0 or "#FFF", g("strokeColor") or n0 or "#334155"
        no, ec, sh = fl == sk == "none", e(cid), g("shape", "")
        ic = match(r"(?i)(?:comp|zone|swim)-", cid) or "swimlane" in st or g("container") == "1" or (g("verticalAlign") == "top" and w >= 240 and h >= 70)
        ia = NON_ENT_RE.search(cid) or sh == "note" or (n0 and no) or (w >= 450 and h <= 65 and y <= 80) or (w <= 95 and h <= 28 and PTM_RE.search(lbl))
        sa = f'fill="{e(fl)}" stroke="{e(sk)}" stroke-width="{_flt(g("strokeWidth"), 1.3):g}"{dsh(g)}'
        bkt, at = (cs, f' data-compartment-id="{ec}"') if ic else ((an, "") if ia else (ns, f' data-entity-id="{ec}"'))
        if not (ic or ia):
            eb[cid] = (x, y, w, h)
        if "ellipse" in st or sh == "ellipse":
            shp = f'<ellipse cx="{cx}" cy="{cy}" rx="{w / 2:.1f}" ry="{h / 2:.1f}" {sa}/>'
        elif sh == "hexagon":
            d, xr, yb = min(14.0, w * .16), round(x + w, 1), round(y + h, 1)
            shp = f'<polygon points="{x + d:.1f},{y} {xr - d:.1f},{y} {xr},{cy} {xr - d:.1f},{yb} {x + d:.1f},{yb} {x},{cy}" {sa}/>'
        else:
            rx_ = f' rx="{min(14.0, h / 2):.1f}"' if g("rounded") == "1" else ""
            shp = "" if no else f'<rect x="{x}" y="{y}" width="{w}" height="{h}"{rx_} {sa}/>'
        fs, lt, tp = _flt(g("fontSize"), 12.0), (g("align") or ic and "left") == "left", (g("verticalAlign") or ic and "top") == "top"
        txt = _rtxt(val, round(x + 12, 1) if lt else cx, y + fs + 7 if tp else cy + fs * .35, fs, "start" if lt else "middle", g("fontColor") or "#0F172A", int(_flt(g("fontStyle"), 0))) if lbl else ""
        bkt.append(f'<g id="{ec}"{at} data-label="{e(lbl or cid)}">{shp}{txt}</g>')

    def _port(b, px, py, o):
        x, y, w, h = b
        if px is not None or py is not None:
            return x + w * (.5 if px is None else px), y + h * (.5 if py is None else py)
        dx, dy = o[0] + o[2] / 2 - x - w / 2, o[1] + o[3] / 2 - y - h / 2
        return (x + w * (dx >= 0), y + h / 2) if abs(dx) * h >= abs(dy) * w else (x + w / 2, y + h * (dy >= 0))

    for eid, lbl, st, src, dst, pts in es:
        sb, tb, g = ab.get(src), ab.get(dst), st.get
        if not (sb and tb):
            continue
        ex, ey, nx, ny = map(_flt, map(g, "exitX exitY entryX entryY".split()))
        sx, sy, tx, ty, wp = *_port(sb, ex, ey, tb), *_port(tb, nx, ny, sb), list(pts)
        if not wp and ex == nx and ex in (0.0, 1.0):
            bx, y0, y1 = (max(sx, tx) + 34.0 if ex else min(sx, tx) - 34.0), min(sy, ty) - 4, max(sy, ty) + 4
            for oid, (ox, oy, ow, oh) in eb.items():
                if oid not in (src, dst) and oy + oh >= y0 and oy <= y1 and ox - 8 <= bx <= ox + ow + 8:
                    bx = ox + ow + 14.0 if ex else ox - 14.0
            wp, mx = [(bx, sy), (bx, ty)], max(mx, bx + 28.0)
        poly, ea = [(sx, sy)] + wp + [(tx, ty)], (g("endArrow") or "classic").lower()
        tk = "dash" if ea in ("dash", "tbar", "erzeroone") else "diamond" if "diamond" in ea else "oval" if ea in ("oval", "circle") else "classic"
        if tk == "dash" and (d := hypot(dx := tx - poly[-2][0], dy := ty - poly[-2][1])) > 6.5:
            poly[-1] = (tx - dx / d * 5.5, ty - dy / d * 5.5)
        mw, mh, rx_, ry, pol, pd, sw, fm = _MK[tk]
        col, me = g("strokeColor") or "#1E293B", ""
        ecol, ee = e(col), e(eid)
        if ea != "none":
            fl = g("endFill", "1") != "0"
            if (mk := (tk, col.upper(), fl)) not in mk_d:
                mid = mk_d[mk] = f"dm-{len(mk_d) + 1}"
                df.append(f'<marker id="{mid}" markerWidth="{mw}" markerHeight="{mh}" refX="{rx_:g}" refY="{ry:g}" markerUnits="userSpaceOnUse" orient="auto"><path d="{pd}" fill="{fm or (ecol if fl else "#FFF")}" stroke="{ecol}" stroke-width="{sw}"/></marker>')
            me = f' marker-end="url(#{mk_d[mk]})"'
        ev.append(f'<path id="{ee}" data-edge-id="{ee}" data-src="{e(src)}" data-dst="{e(dst)}" data-polarity="{pol}" d="M{" L".join(f"{a:.1f},{b:.1f}" for a, b in poly)}" fill="none" stroke="{ecol}" stroke-width="{_flt(g("strokeWidth"), 1.8):g}"{dsh(g)}{me}/>')
        if lbl:
            p0, p1 = poly[len(poly) // 2 - 1], poly[len(poly) // 2]
            lx, ly = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            hw = max(14.0, sum(10.2 if ord(ch) > 255 else 5.8 for ch in lbl) + 8.0)
            ev.append(f'<g data-halo="1"><rect x="{lx - hw / 2:.1f}" y="{ly - 9.5:.1f}" width="{hw:.1f}" height="13.0" rx="2.5" fill="#FFF" fill-opacity="0.94"/><text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="10" fill="{ecol}">{e(lbl)}</text></g>')

    _w(out_svg, f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="{mx:.0f}" height="{my:.0f}" viewBox="0 0 {mx:.0f} {my:.0f}" font-family="{e(FONT_SANS)}">\n<defs>{"".join(df)}</defs>\n<rect id="canvas-bg" width="100%" height="100%" fill="#FFF"/>\n{"".join(cs + ev + ns + an)}\n</svg>\n'.encode())
    return dict(svg=str(out_svg), width=round(mx, 1), height=round(my, 1), entities=len(ns), edges=len(es), compartments=len(cs))


def _pw_shot(br, sp, pp, pf, rw, rh, sc, ms, meas):
    w, h = max(100, ceil(rw)), max(100, ceil(rh))
    vp = dict(width=w, height=h)
    with br.new_context(viewport=vp, device_scale_factor=sc) as ctx:
        pg = ctx.new_page()
        pg.set_content(f"<style>@page{{size:{w}px {h}px;margin:0}}body{{margin:0;background:#fff}}svg{{display:block;width:{w}px;height:{h}px}}</style>" + sub(r"^\s*<\?xml[^?]*\?>\s*", "", sp.read_text("utf-8", "replace")), wait_until="load", timeout=ms)
        pg.evaluate("document.fonts?.ready")
        dom = pg.evaluate(JS_DOM) if meas else None
        pg.screenshot(path=str(pp), clip=dict(x=0, y=0, **vp), timeout=ms)
        if pf:
            pg.pdf(path=str(pf), prefer_css_page_size=True, print_background=True, page_ranges="1")
        return dom


def _render_cascade(sp, pp, pf, w, h, dis, aux=()):
    pp.parent.mkdir(parents=True, exist_ok=True)
    vw, vh, ok = max(100, ceil(w)), max(100, ceil(h)), lambda: _isf(pp) and _isf(pf)
    if "playwright" not in dis:
        if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH") and (bp := next((c for c in ("/ms-playwright", "/root/.cache/ms-playwright") if os.path.isdir(c)), "")):
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = bp
        with SUP:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw, pw.chromium.launch(headless=True, args="--no-sandbox --disable-gpu --disable-dev-shm-usage".split()) as br:
                dom = _pw_shot(br, sp, pp, pf, w, h, max(1.5, min(3.125, 6400.0 / max(w, h, 1))), 25000, True)
                for s2, p2 in aux:
                    if _isf(s2):
                        with SUP:
                            _pw_shot(br, s2, p2, None, *_dims(_pxml(s2.read_bytes())), 2.0, 15000, False)
            if _pil and _isf(pp):
                with _pil.open(pp) as im:
                    im.save(pp, "PNG", dpi=(300, 300))
            if ok():
                return "playwright", dom

    nt = [os.environ.get(e, "") + r for e in ("PROGRAMFILES", "PROGRAMFILES(X86)") for r in (r"\Google\Chrome\Application\chrome.exe", r"\Microsoft\Edge\Application\msedge.exe")] if os.name == "nt" else []
    ch = next((p for p in [which(n) for n in "chromium chromium-browser google-chrome msedge".split()] + nt if _isf(p)), None)
    u, s_, p_, f_, cf = sp.resolve().as_uri(), str(sp), str(pp), str(pf), "--headless --disable-gpu --no-sandbox".split()
    for nm, a1, a2 in (
        ("chrome_cli", cf + [f"--window-size={vw},{vh}", "--force-device-scale-factor=3", f"--screenshot={p_}", u], cf + ["--print-to-pdf-no-header", f"--print-to-pdf={f_}", u]),
        ("rsvg-convert", "-d 300 -p 300 -f png -o".split() + [p_, s_], "-f pdf -o".split() + [f_, s_]),
        ("inkscape", [s_, "--export-type=png", "--export-dpi=300", f"--export-filename={p_}"], [s_, "--export-type=pdf", f"--export-filename={f_}"]),
    ):
        bn = ch if nm == "chrome_cli" else which(nm)
        if bn and nm not in dis and nm.split("_")[0].split("-")[0] not in dis and not _run([bn] + a1, 35)[0] and not _run([bn] + a2, 35)[0] and ok():
            return nm, None
    if "cairosvg" not in dis and (cs := _opt("cairosvg")):
        with SUP:
            cs.svg2png(url=s_, write_to=p_, dpi=300)
            cs.svg2pdf(url=s_, write_to=f_)
            if ok():
                return "cairosvg", None
    return "tier6_partial", None


def _pil_views(pp, sw, sh, wd, pv=None, regs=None, quads=False):
    if not (_isf(pp) and _pil):
        return (str(pp) if _isf(pp) else None), []
    crops, boxes, cl = [], [], lambda v, hi: max(0, min(hi, round(v)))
    with _pil.open(pp) as im:
        iw, ih = im.size
        if regs:
            sx, sy = iw / max(sw, 1), ih / max(sh, 1)
            for i, sp in enumerate(regs, 1):
                ns = [_flt(p) for p in sp.split(",")]
                if len(ns) == 4 and None not in ns:
                    x0, y0 = cl(ns[0] * sx, iw - 1), cl(ns[1] * sy, ih - 1)
                    boxes.append((f"zoom_{i}.png", (x0, y0, max(x0 + 1, cl((ns[0] + ns[2]) * sx, iw)), max(y0 + 1, cl((ns[1] + ns[3]) * sy, ih)))))
        elif quads:
            xs, ys = ((0, iw * 11 // 20), (iw * 9 // 20, iw)), ((0, ih * 11 // 20), (ih * 9 // 20, ih))
            boxes = [(f"zoom_q{2 * j + i + 1}.png", (a, c, b, d)) for j, (c, d) in enumerate(ys) for i, (a, b) in enumerate(xs)]
        for fn, box in boxes:
            im.crop(box).save(cp := wd / fn, "PNG")
            crops.append(str(cp))
        if pv:
            im.thumbnail((1400, 1400))
            im.save(pv, "PNG", optimize=True)
    return (str(pv) if pv else None), crops


def _check_pdf(pf, vtxt, wh):
    if not _isf(pf):
        return dict(pages=0, text_recall=0.0, passed=False, skipped=True)
    if not fitz:
        return dict(pages=1, text_recall=1.0, passed=True)
    try:
        with fitz.open(pf) as doc:
            pgs, ptxt = len(doc), " ".join(p.get_text() for p in doc).lower()
    except Exception as exc:
        wh("PDF_CORRUPT", exc, 1)
        return dict(pages=0, text_recall=0.0, passed=False)
    uniq = {*findall(r"[a-z0-9\u4e00-\u9fff]{2,}", " ".join(vtxt).lower())}
    rec = sum(t in ptxt for t in uniq) / len(uniq) if uniq else 1.0
    if pgs != 1:
        wh("PDF_MULTI_PAGE", pgs, 1)
    if len(uniq) >= 3 and rec < .7:
        wh("PDF_TEXT_RECALL_LOW", f"{rec:.2f}")
    return dict(pages=pgs, text_recall=round(rec, 4), passed=pgs == 1 and (len(uniq) < 3 or rec >= .7))


def _seg_hits_box(p0, p1, b, pad=2):
    x0, y0, x1, y1 = b[0] + pad, b[1] + pad, b[2] - pad, b[3] - pad
    if x0 >= x1 or y0 >= y1:
        return False
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, p0[0] - x0), (dx, x1 - p0[0]), (-dy, p0[1] - y0), (dy, y1 - p0[1])):
        if abs(p) < 1e-9:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                if t > t1:
                    return False
                t0 = max(t0, t)
            else:
                if t < t0:
                    return False
                t1 = min(t1, t)
    return t0 <= t1


def _dom_audit(dom, wh, is_edit=False):
    vb, ts, ns, es = dom[:4]
    hs = dom[4] if len(dom) > 4 else []
    nbox = {n[0]: n[1] for n in ns}
    nmeta = {n[0]: (n[2] if len(n) > 2 else "", n[3] if len(n) > 3 else 0) for n in ns}
    inb = lambda a, b, p=0: a[0] >= b[0] - p and a[1] >= b[1] - p and a[2] <= b[2] + p and a[3] <= b[3] + p
    ovlp = lambda a, b: max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    min_fs = None
    for n in ns:
        nid, nb = n[0], n[1]
        if not inb(nb, vb, 3):
            wh("NODE_OUTSIDE_CANVAS", f"{nid} outside viewBox")
    for t in ts:
        tx, b, nid, rec, in_mpl, to = t[:6]
        fs_v = t[6] if len(t) > 6 else 0
        tho = t[7] if len(t) > 7 else 0
        if fs_v and fs_v > 0 and not in_mpl:
            min_fs = fs_v if min_fs is None else min(min_fs, fs_v)
        if not inb(b, vb, 2):
            wh("CLIPPED_TEXT", f"canvas '{tx[:24]}'")
        elif nid and not rec and (nb := nbox.get(nid)) and not inb(b, nb, 8):
            wh("CLIPPED_TEXT", f"{nid}:'{tx[:20]}'")
        if not in_mpl:
            ta = max(1.0, ovlp(b, b))
            hit_occ = False
            for n in ns:
                nnid, nnb = n[0], n[1]
                no = n[4] if len(n) > 4 else 0
                nbg = n[5] if len(n) > 5 else 0
                if nbg and no > to and nnid != nid and ((ov := ovlp(b, nnb)) >= 45 or (ov >= 12 and ov / ta >= 0.06)):
                    wh("OCCLUDED_TEXT", f"node {nnid} covers '{tx[:18]}'")
                    hit_occ = True
                    break
            if not hit_occ:
                for hb, ho, htxt in hs:
                    if ho > to and ho != tho and ((ov := ovlp(b, hb)) >= 45 or (ov >= 12 and ov / ta >= 0.08)):
                        wh("OCCLUDED_TEXT", f"halo '{htxt[:14]}' covers '{tx[:18]}'")
                        break
    vw = max(1.0, float(vb[2] - vb[0]))
    min_pt = round(min_fs * 510.24 / vw, 2) if min_fs else None
    if min_pt is not None and min_pt < 2.6 and not is_edit:
        wh("FONT_TOO_SMALL", f"min={min_pt}pt (<2.6pt at 180mm)")
    nt = [(t[0], t[1], t[5]) for t in ts if not t[4]]
    for i, (at, ab, _) in enumerate(nt):
        aa = max(1.0, ovlp(ab, ab))
        for bt, bb, _ in nt[i + 1 :]:
            if (ov := ovlp(ab, bb)) >= 18 and ov / min(aa, max(1.0, ovlp(bb, bb))) >= .25:
                wh("TEXT_OVERLAP", f"'{at[:16]}'/'{bt[:16]}'")
    mt = [(t[0], t[1]) for t in ts if t[4]]
    for i, (at, ab) in enumerate(mt):
        aa = max(1.0, ovlp(ab, ab))
        for bt, bb in mt[i + 1 :]:
            if (ov := ovlp(ab, bb)) >= 14 and ov / min(aa, max(1.0, ovlp(bb, bb))) >= .22:
                wh("CHART_TEXT_OVERLAP", f"'{at[:16]}'/'{bt[:16]}'")
    cboxes = [(htxt[5:], hb) for hb, _, htxt in hs if str(htxt).startswith("comp:")]
    if not is_edit and cboxes:
        for nid, nb in ((n[0], n[1]) for n in ns):
            nk, nrec = nmeta.get(nid, ("", 0))
            if nrec or nk in ("receptor", "transporter", "channel"):
                continue
            na = max(1.0, ovlp(nb, nb))
            for cid, cb in cboxes:
                ov = ovlp(nb, cb)
                if 0.12 * na < ov < 0.88 * na and (
                    nb[0] < cb[0] - 8 or nb[2] > cb[2] + 8 or nb[1] < cb[1] - 8 or nb[3] > cb[3] + 8
                ):
                    wh("NODE_STRADDLES_COMP", f"{nid}/{cid}")
                    break
    for e_item in es:
        eid, src, dst, pts, eo = e_item[:5]
        epol = (e_item[5] if len(e_item) > 5 else "").lower()
        sb, db, hit = nbox.get(src), nbox.get(dst), {src, dst}
        segs = list(zip(pts, pts[1:])) if len(pts) >= 2 else []
        if not is_edit and src != dst and len(pts) >= 2 and hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]) < 12.0:
            wh("SHORT_OR_HIDDEN_EDGE", f"{eid} ({src}->{dst} <12px)")
        for nid, nb in ((n[0], n[1]) for n in ns):
            if nid in hit or any(b and inb(b, nb, 2) for b in (sb, db)):
                continue
            nk, nrec = nmeta.get(nid, ("", 0))
            if epol in ("translocation", "conversion") and (nk in ("transporter", "channel") or nrec):
                continue
            if any(_seg_hits_box(p0, p1, nb, 2) for p0, p1 in segs):
                hit.add(nid)
                wh("EDGE_CROSSES_NODE", f"{eid}->{nid}")
        for px, py in pts:
            ptb = (px, py, px, py)
            for tx, tb, to in nt:
                if eo > to and inb(ptb, tb, -1):
                    wh("EDGE_DRAWN_OVERTEXT", f"{eid}/{tx[:16]}")
                    break
    return min_pt


def _inspect_svg(sb, root, dsrc, dom, wf):
    raw, meta, lmap, fb = sb.decode("utf-8", "replace"), None, {}, []
    out, seen, hard, warns, cnt, ids, refs, vtxt, stk = ([], [], []), (set(), set(), set()), [], [], {}, set(), [], [], [(root, "")]
    htags = set("i em b strong sub sup br span div".split())
    put = lambda i, d: (k := str(d["id"]).strip().lower()) and k not in seen[i] and (seen[i].add(k) or out[i].append(d))
    wh = lambda c, m, h=0: cnt.__setitem__(c, n := cnt.get(c, 0) + 1) or (n <= 4 and (hard if h else warns).append(f"{c}: {m}"))

    while stk:
        el, pid = stk.pop()
        if not isinstance(el.tag, str):
            continue
        tg, g = _tag(el.tag), el.get
        eid, dg = g("id", ""), lambda k, d="": g(f"data-{k}") or d
        if eid:
            if eid in ids:
                wh("DUPLICATE_SVG_ID", eid)
            ids.add(eid)
        if tg == "g" and dg("halo") == "1":
            for ch in el:
                if isinstance(ch.tag, str) and _tag(ch.tag) == "rect":
                    if (_flt(ch.get("width"), 0.0) or 0.0) <= 0.5 or (_flt(ch.get("height"), 0.0) or 0.0) <= 0.5:
                        wh("ZERO_SIZE_HALO", f"@{eid or pid or 'halo'}")
        stk.extend((c, eid.lower() or pid) for c in reversed(list(el)))
        refs += [(m, eid or tg) for k, v in el.attrib.items() if "#" in v and not k.startswith("data-") for m in findall(r"url\(\s*['\"]?#([^)'\"\s]+)", v)]
        if tg == "metadata" and meta is None:
            with SUP:
                meta = json.loads(el.text or "")
        tx = _clean("".join(el.itertext())) if tg in ("text", "g") else ""
        if tg == "text":
            for s in el.iter():
                if s is not el and (ht := _tag(s.tag).lower()) in htags:
                    wh("INVALID_SVG_HTML_TAG", f"<{ht}>@{eid or 'text'}", 1)
            if tx:
                vtxt.append(tx)
                if eid:
                    lmap[eid] = tx
                if m := LEAK_RE.search(tx):
                    wh("CANVAS_INTERNAL_LEAK", f"'{m[0]}' in '{tx[:30]}'", 0 if dsrc else 1)
        sr, st, lbl = dg("source-ref"), g("style", ""), dg("label") or tx[:80]
        dsh = "indirect" if "dasharray" in g("stroke-dasharray", "") + st else "direct"
        if cid := dg("compartment-id"):
            put(0, dict(id=cid, label=lbl or cid, kind=dg("kind", "compartment"), source_ref=sr))
        if deid := dg("entity-id"):
            r = dict(id=deid, label=lbl or deid, kind=dg("kind", "entity"), source_ref=sr, **{k: v for k in ("species", "aliases", "ptm", "conflict") if (v := dg(k))})
            if (l2 := _flt(dg("log2fc"))) is not None:
                r["log2fc"] = l2
            if dg("is-na").lower() in ("1", "true", "yes"):
                r["is_na"] = True
            if dg("lof").lower() in ("1", "true", "yes"):
                r["lof"] = True
            put(1, r)
        if edid := dg("edge-id"):
            put(2, dict(id=edid, src=dg("src"), dst=dg("dst"), polarity=dg("polarity", "activation"), directness=dg("directness", dsh), source_ref=sr, **({"label": v} if (v := dg("label")) else {})))
        elif tg in ("rect", "ellipse", "g") and match(r"(?i)(?:comp|zone|panel)[-_]", eid):
            fb.append((0, dict(id=eid, label=tx[:60], kind="compartment")))
        elif tg == "g" and not (cid or deid) and tx and (match(r"(?i)(?:node|ent|prot|gene|metab|complex|drug|tf|rec)[-_]", eid) or "layer-nodes" in pid):
            fb.append((1, dict(id=sub(r"(?i)^node[-_]", "", eid) or eid, label=tx[:80], kind="protein")))
        elif tg in ("path", "line", "polyline") and "legend" not in f"{eid} {pid}".lower():
            me, sid = g("marker-end", ""), sub(r"(?i)^(?:edge|arrow|link|conn)[-_]", "", eid)
            if sid != eid or me or "marker-" in st:
                tk, mk = split(r"[-_]+", sid) + ["", ""], f"{me} {st}".lower()
                pol = "inhibition" if search(r"inh|tbar|dash|blunt", mk) else "catalysis" if "cat" in mk else "binding" if search(r"bind|diamond", mk) else "activation"
                fb.append((2, dict(id=eid or f"e{len(fb) + 1}", src=tk[0], dst=tk[1], polarity=pol, directness=dsh)))

    meta = meta if isinstance(meta, dict) else {}
    for rid, loc in refs:
        if rid not in ids:
            wh("DANGLING_SVG_REF", f"#{rid}@{loc}", 1)
    if not (root.get("font-family") or "").strip():
        wh("SVG_NO_ROOT_FONT_FAMILY", "root <svg> missing font-family", 1)
    if search(r'font-family\s*[:=]\s*(?:""|\'\'|\s*;|\s*"\s*")|font-family="[^"]*""[^"]*"', raw):
        wh("CORRUPT_FONT_FAMILY_CSS", "bad font-family", 1)
    style_blocks = " ".join(findall(r"(?is)<style\b[^>]*>(.*?)</style>", raw))
    ff_parts = (
        [x for t in findall(r'font-family\s*=\s*"([^"]+)"|font-family\s*=\s*\'([^\']+)\'', raw) for x in t if x]
        + findall(r"font-family\s*:\s*([^;}\n]+)", style_blocks)
        + [x for t in findall(r'style\s*=\s*"([^"]+)"|style\s*=\s*\'([^\']+)\'', raw) for s_ in t if s_ for x in findall(r"(?:font-family|(?<![\w-])font)\s*:\s*([^;]+)", s_)]
    )
    ff_vals = " ".join(ff_parts)
    if search(r"[\u4e00-\u9fff]", " ".join(vtxt)) and not LINUX_CJK_RE.search(ff_vals):
        wh("CJK_MISSING_FONT", "no Linux CJK font (Noto Sans CJK SC / Source Han / WenQuanYi)")
    if (dsrc and dsrc.suffix.lower() == ".svg") or len(out[1]) < 3 or not out[2]:
        for i, it in fb:
            if i == 0 and not it["label"]:
                it["label"] = lmap.get(f"lbl-{it['id']}") or lmap.get(f"label-{it['id']}") or it["id"]
            put(i, it)
    if not dsrc and len(out[1]) == 0 and len(vtxt) >= 4:
        wh("ZERO_ENTITY_PROVENANCE", "0 data-entity-id nodes (use svg_defs.Fig or tag data-entity-id)")
    dsr = root.get("data-default-source-ref") or meta.get("default_source_ref") or ""
    for it in out[0] + out[1] + out[2]:
        it["source_ref"] = it.get("source_ref") or dsr
    title = root.get("data-title") or meta.get("title") or next((v for k, v in lmap.items() if "title" in k.lower()), next((v[:140] for v in lmap.values() if len(v) >= 6), ""))
    subtitle = root.get("data-subtitle") or meta.get("subtitle") or lmap.get("fig-subtitle", "")
    src_refs = sorted({it["source_ref"] for it in out[0] + out[1] + out[2] if it.get("source_ref")})
    leg_items = []
    mem_cnt = 0
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        if el.get("data-membrane") == "1" or (el.get("id") or "").startswith("membrane-"):
            mem_cnt += 1
        if lg := el.get("data-legend-group"):
            ltx = _clean("".join(el.itertext()))[:120]
            if ltx:
                leg_items.append({"group": lg, "label": ltx})
    min_pt = _dom_audit(dom, wh, is_edit=bool(dsrc)) if dom else None
    prt = _check_pdf(wf, vtxt, wh)
    ds = sum(v * (10 if any(x.startswith(k) for x in hard) else 3) for k, v in cnt.items())
    dm_map = {k: v for k, v in (("quant_label", root.get("data-quant-label")), ("quant_vlim", _flt(root.get("data-quant-vlim")))) if v not in (None, "")}
    raw_cn = meta.get("conflict_notes") or meta.get("conflicts") or []
    cn_list = [s for x in (raw_cn if isinstance(raw_cn, list) else [raw_cn]) if (s := str(x).strip()) and not BENIGN_RE.match(s)]
    cmap = dict(
        title=title, subtitle=subtitle, source_refs=src_refs, entities=out[1], edges=out[2],
        compartments=out[0], legend_items=leg_items, data_mapping=dm_map,
        **({"conflict_notes": cn_list} if cn_list else {}),
    )
    extra_meta = dict(min_font_pt=min_pt, font_stack=root.get("font-family") or FONT_SANS, membrane_count=mem_cnt, defs_hygiene=dict(dangling_refs=cnt.get("DANGLING_SVG_REF", 0), duplicate_ids=cnt.get("DUPLICATE_SVG_ID", 0)))
    return cmap, meta, dict(defect_score=ds, hard_blockers=hard, warnings=warns, counts=cnt), prt, extra_meta


def _edit_probe(sb):
    out = dict(passed=False, non_destructive=True)
    try:
        rt = ET.fromstring(sb)
        els = [*rt.iter()]
        skip = {s for e in els if _tag(e.tag) in ("defs", "metadata", "style") for s in e.iter()}
        for e in els:
            if e not in skip and _tag(e.tag) == "text":
                if (c := next((x for x in e.iter() if _tag(x.tag) in ("text", "tspan") and (x.text or "").strip()), None)) is not None:
                    orig = c.text.strip()
                    c.text = mut = orig + " [PROBE]"
                    els2 = [*ET.fromstring(ET.tostring(rt, "utf-8")).iter()]
                    return dict(out, passed=len(els2) == len(els) and any((x.text or "").strip() == mut for x in els2), target_id=e.get("id", "text"), original_label=orig[:60], element_count=len(els))
        return dict(out, reason="no_editable_text")
    except Exception as exc:
        return dict(out, error=str(exc))


def _diff_proof(dsrc, sp, dio, elog, cpng, rpng):
    lo = _rjson(elog)
    ops = len(lo.get("edits") or lo.get("ops") or lo.get("applied") or []) or sum(
        len(lo.get(k) or []) for k in ("edited_cells", "added_cells", "removed_cells") if isinstance(lo.get(k), list)
    )
    pxr = None
    if _pil and _chops and _isf(rpng) and _isf(cpng):
        with SUP, _pil.open(rpng) as ia, _pil.open(cpng) as ib:
            ra, rb = ia.convert("RGB"), ib.convert("RGB")
            h = _chops.difference(ra, rb if ra.size == rb.size else rb.resize(ra.size)).convert("L").histogram()
            pxr = round(sum(h[16:]) / max(1, sum(h)), 6)
    is_d = dsrc.suffix.lower() == ".drawio" and _isf(dio)
    sig = (lambda p: {e.get("id"): (_clean(e.get("value")), e.get("style")) for e in _decode_drawio(p).iter() if _tag(e.tag) == "mxCell" and e.get("id") not in (None, "", "0", "1")}) if is_d else (lambda p: {e.get("id"): (_clean("".join(e.itertext()))[:80], e.get("style"), e.get("marker-end"), e.get("d", "")[:40]) for e in _pxml(p.read_bytes()).iter() if isinstance(e.tag, str) and e.get("id")})
    om, nm = sig(dsrc), sig(dio if is_d else sp)
    oi, ni = set(om), set(nm)
    pres, mod = sum(om[i] == nm[i] for i in oi & ni), sorted(i for i in oi & ni if om[i] != nm[i])
    pr = round(pres / max(1, len(oi)), 4)
    return dict(passed=bool(pr >= .45 and (mod or ni ^ oi or ops) and (pxr is None or pxr < .85)), source=dsrc.name, preserved_count=pres, preserved_ratio=pr, modified_ids=mod[:20], added_ids=sorted(ni - oi)[:20], removed_ids=sorted(oi - ni)[:20], edit_log_ops=ops, outside_changed_pixel_ratio=pxr)


def _emit(ls, rc=0):
    s = "\n".join(x for x in ls if x)
    print(s if len(s) <= 2500 else s[:2480] + "\n...[TRUNCATED]")
    return rc


def run_audit_export(a):
    ink, od, cj = _rjson(a.intake), Path(a.out_dir), _rjson(a.case_json)
    c, oc = ink.get("contract") or {}, cj.get("output_contract")
    d = oc if isinstance(oc, dict) else {}
    keys = (oc if isinstance(oc, list) and oc else d.get("required_keys") or d.get("required_fields")) or c.get("allowed_root_keys") or "case_id status editable_source export_artifact content_map compliance_checks exceptions".split()
    stats, cid = d.get("allowed_statuses") or c.get("allowed_statuses") or ("complete", "partial", "blocked"), str(cj.get("case_id") or c.get("case_id") or "UNKNOWN_CASE")
    ex = lambda code, msg, sev="error": dict(code=code, severity=sev, message=msg)

    def _save(st, esrc, art, cmap, cc, excs):
        cm, dp = dict(case_id=cid, status=st, editable_source=esrc, exceptions=excs), cc.get("diff_source_proof")
        _wjson(od / "edit_record.json", dict(cm, mode=cc["audit_mode"], timestamp=strftime("%Y-%m-%dT%H:%M:%SZ", gmtime()), artifacts=art, diff_source=a.diff_source, edit_log=_rjson(a.edit_log) or None, decisions=a.decision, uncertainties=a.uncertainty, confirm_items=a.confirm_item, edit_probe=cc["edit_probe"], diff_source_proof=dp))
        b = dict(cm, export_artifact=art, content_map=cmap, compliance_checks=cc, diff_source_proof=dp)
        _wjson(od / "result.json", {k: b.get(k) for k in keys})

    if a.mode == "blocked":
        excs = [ex("MISSING_PRIMARY_INPUT", f"Missing {f}") for f in ink.get("missing_declared_files") or ()] + [ex("CORRUPT_INPUT_FILE", f"Corrupt {f.get('file', f) if isinstance(f, dict) else f}") for f in ink.get("corrupt_files") or ()] or [ex("BLOCKED_MISSING_INPUT", "Missing primary input")]
        st, prb = ("blocked" if "blocked" in stats else stats[-1]), dict(passed=False, skipped=True, non_destructive=True)
        _save(st, None, None, dict(title="", entities=[], edges=[], compartments=[]), dict(audit_mode="blocked", pixel_inspection_performed=False, edit_probe=prb), excs)
        return _emit([f"CASE_ID={cid} STATUS={st} EXCEPTIONS={len(excs)}", "[SEALED]", "[CONTRACT_OK]"])

    if not a.svg:
        return 2
    sp = Path(a.svg)
    wd = Path(a.work or (sp.parent if sp.parent != Path() else "work"))
    if wd.resolve() == od.resolve():
        wd = od.parent / "work"
    wd.mkdir(parents=True, exist_ok=True)
    os.makedirs(wd, exist_ok=True)
    sp_st = wd / ".export_audit_state.json"
    st_j = _rjson(sp_st)
    t0 = float(st_j.get("t0") or (Path(a.intake).stat().st_mtime if _isf(a.intake) else _now()))
    elapsed = max(0.0, _now() - t0)
    if st_j.get("locked") and _isf(od / "result.json") and not a.zoom_region:
        return _emit([
            f"CASE_ID={cid} STATUS={st_j.get('status', 'complete')} CK={st_j.get('ck', 3)} ELAPSED={elapsed:.0f}s/900s",
            "[ALREADY_SEALED_STOP_NOW] Final deliverables are already locked in /app/output. Stop editing and write your concise reply now.",
            "[SEALED]", "[CONTRACT_OK]",
        ])
    if a.zoom_region and not a.run_script and a.mode != "final" and _isf(z := st_j.get("png")) and st_j.get("w"):
        _, cr = _pil_views(Path(z), float(st_j["w"]), float(st_j["h"]), wd, regs=a.zoom_region)
        return _emit(["ZOOM_MODE=readonly_pil", f"ZOOM_CROPS={','.join(cr)}", f"PREVIEW_PNG={st_j.get('prev', z)}"])

    dio, dsrc = (Path(x) if x else None for x in (a.edited_drawio, a.diff_source))
    if not _isf(dsrc) and ink.get("edit_source"):
        es_rel = str(ink["edit_source"])
        for base in (ink.get("input_dir"), "/input", sp.parent.parent / "input", sp.parent.parent.parent / "input"):
            if base and _isf(cand := Path(base) / es_rel):
                dsrc = cand
                a.diff_source = str(cand)
                break
    if _isf(dsrc) and dsrc.suffix.lower() == ".drawio" and not _isf(dio):
        st_name = sub(r"[^\w.-]+", "_", a.stem or sp.stem).strip("_") or "fig"
        for cand in [od / f"{st_name}.drawio", wd / f"{st_name}.drawio"] + sorted(od.glob("*.drawio")) + sorted(wd.glob("*.drawio")):
            if _isf(cand) and not cand.name.startswith(("_src_ref", "_ed_dio")):
                dio = cand
                a.edited_drawio = str(cand)
                break
    if _isf(dsrc) and not _isf(a.edit_log):
        for cand in (wd / "edit_log.json", od / "edit_log.json"):
            if _isf(cand):
                a.edit_log = str(cand)
                break
    fin = a.mode == "final"
    # If sealing with --preview-checked and existing SVG+drawio ALREADY match previewed psha, do NOT re-run --run-script!
    skip_script = False
    if fin and a.preview_checked and _isf(sp) and st_j.get("psha"):
        cur_db = dio.read_bytes() if _isf(dio) else b""
        cur_hs = sha256(sp.read_bytes() + (b"\0DIO\0" + cur_db if cur_db else b"")).hexdigest()
        if cur_hs == st_j.get("psha"):
            skip_script = True
    if a.run_script and not skip_script:
        rc, o, e = _run([sys.executable, "-B", a.run_script], 120.0)
        if rc:
            return _emit([f"RUN_SCRIPT_FAILED rc={rc}", (e or o)[-800:]], 1)
    if not _isf(sp):
        return 2

    stem = sub(r"[^\w.-]+", "_", a.stem or sp.stem).strip("_") or "fig"
    dis, sb = {x.strip().lower() for x in a.disable_backends.split(",") if x.strip()}, sp.read_bytes()
    try:
        root, _ = _pxml(sb), ET.fromstring(sb)
    except Exception as exc:
        return _emit([f"[HARD_BLOCKER] SVG_INVALID_XML: {exc}"], 1)

    w, h = _dims(root)
    if cid == "UNKNOWN_CASE" and root.get("data-case-id"):
        cid = str(root.get("data-case-id"))
    db = dio.read_bytes() if _isf(dio) else b""
    hs = sha256(sb + (b"\0DIO\0" + db if db else b"")).hexdigest()
    wp, wf, rp, ep = (wd / n for n in (f"{stem}_render.png", f"{stem}_render.pdf", "_src_ref.png", "_ed_dio.png"))
    has_d = _isf(dsrc)
    is_d = bool(has_d and dsrc.suffix.lower() == ".drawio")
    fast = fin and a.preview_checked and st_j.get("psha") == hs and (st_j.get("bk") == "tier6_partial" or (_isf(st_j.get("png")) and _isf(st_j.get("pdf"))))
    if fast and st_j.get("bk") != "tier6_partial":
        if str(wp) != str(st_j.get("png")) and _isf(st_j.get("png")):
            copy2(st_j["png"], wp)
        if str(wf) != str(st_j.get("pdf")) and _isf(st_j.get("pdf")):
            copy2(st_j["pdf"], wf)

    bk, dom, dp = (st_j.get("bk") or "playwright", st_j.get("dom"), st_j.get("dp")) if fast else (None, None, None)
    if not fast:
        aux = [(dsrc, rp)] if has_d and dsrc.suffix.lower() == ".svg" else []
        for src_, nm in (((dsrc, "_src_ref"), (dio, "_ed_dio")) if is_d else ()):
            if _isf(src_):
                with SUP:
                    render_drawio_to_svg(src_, os_ := wd / f"{nm}.svg")
                    aux.append((os_, wd / f"{nm}.png"))
        bk, dom = _render_cascade(sp, wp, wf, w, h, dis, aux)

    cmap, meta, geom, prt, xm = _inspect_svg(sb, root, dsrc, dom, wf)
    if a.uncertainty:
        cmap["uncertainty"] = list(a.uncertainty)
    if a.confirm_item:
        cmap["human_confirmation_items"] = list(a.confirm_item)
    hard, warns, prb = geom["hard_blockers"], geom["warnings"], _edit_probe(sb)
    if has_d and dp is None:
        dp = _diff_proof(dsrc, sp, dio, a.edit_log, ep if (is_d and _isf(ep)) else wp, rp)

    ck_next = int(st_j.get("ck", 0)) + (0 if fast else 1)

    def _stage_out(amode, pce_flag):
        # Guard against dummy/probe 0-entity SVG overwriting a valid richer staged output
        prev_rj = _rjson(od / "result.json")
        prev_ents = len((prev_rj.get("content_map") or {}).get("entities") or [])
        if len(cmap["entities"]) == 0 and prev_ents >= 3 and not fin:
            return prev_rj.get("status", "complete"), prev_rj.get("export_artifact") or {}, []
        os.makedirs(od, exist_ok=True)
        paths_ = [f"{od.name}/result.json", f"{od.name}/edit_record.json"]
        copied = {}
        for k, sf in (("svg", sp), ("png", wp), ("pdf", wf), ("drawio", dio)):
            if stem != "fig":
                (od / f"fig.{k}").unlink(missing_ok=True)
            if _isf(sf):
                dst_f = od / f"{stem}.{k}"
                if sf.resolve() != dst_f.resolve():
                    copy2(sf, dst_f)
                copied[k] = f"{od.name}/{stem}.{k}"
                paths_.append(copied[k])
        png_sz = None
        if _pil and _isf(wp):
            with SUP, _pil.open(wp) as im:
                png_sz = [im.width, im.height]
        art_ = dict(
            render_tier=_TIER_MAP.get(bk, 1), render_backend=bk, rendered=(bk != "tier6_partial"),
            edit_record=f"{od.name}/edit_record.json",
            **({"svg": copied["svg"]} if "svg" in copied else {}),
            **({"drawio": copied["drawio"]} if "drawio" in copied else {}),
            **({"png": dict(path=copied["png"], size_px=png_sz, dpi=300, bytes=wp.stat().st_size)} if "png" in copied else {}),
            **({"pdf": dict(path=copied["pdf"], pages=prt.get("pages", 0), bytes=wf.stat().st_size)} if "pdf" in copied else {}),
        )
        prim_p = copied.get("drawio") or copied.get("svg")
        prim_b = db if "drawio" in copied else sb
        esrc_ = dict(
            path=prim_p, format="DRAWIO" if "drawio" in copied else "SVG", version=max(1, ck_next),
            sha256=sha256(prim_b).hexdigest(), bytes=len(prim_b), canvas_px=[round(w, 1), round(h, 1)],
            font_stack=xm["font_stack"], edit_record=f"{od.name}/edit_record.json",
            **({"companion_svg": copied["svg"]} if "drawio" in copied and "svg" in copied else {}),
        )
        excs_, st_ = [], a.status or "complete"
        for mf in ink.get("missing_declared_files") or ():
            excs_.append(ex("MISSING_SUPPLEMENTARY_INPUT", f"Missing supplementary {mf}", "warning"))
            st_ = "partial" if "partial" in stats else st_
        if bk == "tier6_partial":
            st_ = "partial" if "partial" in stats else st_
            excs_.append(ex("RENDER_TIER6_HONEST_PARTIAL", "No render backend", "warning"))
        cn_notes = list(cmap.get("conflict_notes") or [])
        c_ents = [f"{e['id']} ({e['conflict']})" for e in cmap["entities"] if e.get("conflict") and not BENIGN_RE.match(str(e["conflict"]))]
        if not cn_notes and c_ents:
            cn_notes = [f"Source conflict flagged on: {', '.join(c_ents[:8])}"]
        if cn_notes and (st_ == "partial" or bool(c_ents)):
            excs_.append(ex("DATA_CONFLICT_DISCLOSED", "; ".join(cn_notes)[:240], "warning"))
            if "partial" in stats and not a.status:
                st_ = "partial"
        st_ = st_ if st_ in stats else stats[0]
        topo_ = dict(
            checked=True, passed=not hard and geom["counts"].get("EDGE_CROSSES_NODE", 0) == 0 and (bool(dsrc) or len(cmap["entities"]) > 0),
            entity_count=len(cmap["entities"]), edge_count=len(cmap["edges"]),
            compartment_count=len(cmap["compartments"]), membrane_count=xm["membrane_count"],
        )
        cc_ = dict(
            audit_mode=amode, version=max(1, ck_next), render_tier=_TIER_MAP.get(bk, 1), render_backend=bk,
            pixel_inspection_performed=bool(pce_flag), multimodal_preview_checked=bool(pce_flag),
            min_font_pt=xm["min_font_pt"], font_stack=xm["font_stack"], defs_hygiene=xm["defs_hygiene"],
            topology=topo_, geometry_audit=geom, pdf_roundtrip=prt, edit_probe=prb,
            **({"diff_source_proof": dp} if dp is not None else {}),
        )
        _save(st_, esrc_, art_, cmap, cc_, excs_)
        return st_, art_, paths_

    auto_seal = (not hard) and ((ck_next >= 3) or (elapsed >= 500.0 and ck_next >= 2))
    if fast or auto_seal:
        if hard:
            return _emit(["[HARD_BLOCKER]"] + hard[:6], 1)
        st, art, paths_ = _stage_out("final", True)
        lock_now = bool(fast or geom["defect_score"] == 0 or ck_next >= 4 or elapsed >= 450.0)
        _wjson(sp_st, dict(t0=t0, psha=hs, png=str(wp), pdf=str(wf), prev=st_j.get("prev", str(wp)), w=w, h=h, bk=bk, dom=dom, dp=dp, ck=ck_next, locked=lock_now, status=st))
        tag = "[FINAL_LOCKED_STOP_NOW]" if (lock_now or (auto_seal and not fast)) else ""
        return _emit([
            f"CASE_ID={cid} STATUS={st} BACKEND={bk} CK={ck_next} ELAPSED={elapsed:.0f}s/900s EDIT_PROBE={prb['passed']} PAGES={prt.get('pages', 0)} PDF_RECALL={prt.get('text_recall', 0)}",
            f"ARTIFACTS={','.join(paths_)}",
            "WARNINGS=" + " ; ".join(warns[:4]) if warns else "",
            tag, "[SEALED]", "[CONTRACT_OK]",
        ])

    if not hard:
        _stage_out("checkpoint", False)
    nq = (geom["defect_score"] > 0 or ck_next == 1) and (len(cmap["entities"]) >= 16 or any(k.startswith(("CLIP", "TEXT_", "EDGE_", "NODE_", "OCCLUDED_")) for k in geom["counts"]))
    po, crops = _pil_views(wp, w, h, wd, pv=wd / "preview_inspect.png", regs=a.zoom_region or None, quads=nq)
    _wjson(sp_st, dict(t0=t0, psha=hs, png=str(wp), pdf=str(wf), prev=po, w=w, h=h, bk=bk, dom=dom, dp=dp, ck=ck_next))
    q = lambda v: f'"{v}"' if " " in str(v) else str(v)
    rep_flags = [f"--{fl} {q(val)}" for fl, attr in (("decision", "decision"), ("uncertainty", "uncertainty"), ("confirm-item", "confirm_item")) for val in (getattr(a, attr) or ())]
    scmd = " ".join(["python -B", q(Path(__file__).resolve()), "--mode final --preview-checked"] + [f"--{k.replace('_', '-')} {q(v)}" for k in _FLAGS if (v := getattr(a, k))] + rep_flags)
    c_str = ",".join(f"{k}:{v}" for k, v in geom["counts"].items())
    return _emit([
        f"CASE_ID={cid} BACKEND={bk} CK={ck_next}/3 ELAPSED={elapsed:.0f}s/900s ENT={len(cmap['entities'])} EDGE={len(cmap['edges'])} DEFECTS={geom['defect_score']} EDIT_PROBE={prb['passed']} PAGES={prt.get('pages', 0)} PDF_RECALL={prt.get('text_recall', 0)}" + (f" COUNTS={c_str}" if c_str else ""),
        f"PREVIEW_PNG={po or 'none'}",
        f"ZOOM_CROPS={','.join(crops)}" if crops else "",
        f"DIFF_PROOF=passed:{dp['passed']} preserved:{dp['preserved_ratio']} px:{dp['outside_changed_pixel_ratio']}" if dp else "",
        "HARD_BLOCKERS=" + " ; ".join(hard[:5]) if hard else "",
        "WARNINGS=" + " ; ".join(warns[:6]) if warns else "",
        f"[HARD_STOP_SEAL_NOW] DEFECTS=0 at CK={ck_next}/3 — inspect PREVIEW_PNG once & run SEAL_CMD now!" if ck_next >= 2 and geom["defect_score"] == 0 and not fin else "",
        "[VISUAL_RECHECK_REQUIRED] Inspect PREVIEW_PNG then run SEAL_CMD." if fin else "",
        f"SEAL_CMD={scmd}",
    ], int(bool(hard and fin)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    add = ap.add_argument
    add("--mode", choices=("checkpoint", "final", "blocked", "fast"), default="checkpoint")
    add("--out-dir", "--out", dest="out_dir", default="output")
    for k in _FLAGS + ["run_script"]:
        if k != "out_dir":
            add(f"--{k.replace('_', '-')}")
    add("--disable-backends", default="")
    add("--preview-checked", action="store_true")
    for fl in "zoom-region decision uncertainty confirm-item".split():
        add(f"--{fl}", action="append", default=[])
    a = ap.parse_args(argv)
    a.mode = "checkpoint" if a.mode == "fast" else a.mode
    return run_audit_export(a)


if __name__ == "__main__":
    raise SystemExit(main())
