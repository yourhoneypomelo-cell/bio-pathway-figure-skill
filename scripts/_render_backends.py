#!/usr/bin/env python3
"""5-tier process-group SVG->PNG/PDF renderer + Tier 6 honest partial."""
from __future__ import annotations
import contextlib, math, os, re, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

sys.dont_write_bytecode = True
try: from PIL import Image
except ImportError: Image = None  # type: ignore
try: import fitz
except ImportError: fitz = None  # type: ignore

DEFAULT_TIMEOUT_S, MAX_VP, MAX_PNG, MAX_PX, MAX_FB = 45.0, 8192, 6400, 36_000_000, 4800
_AL = {"pw": "playwright", "playwright_chromium": "playwright", "browser": "browser_cli", "chrome": "browser_cli", "chromium": "browser_cli", "edge": "browser_cli", "msedge": "browser_cli", "rsvg-convert": "rsvg", "rsvg_convert": "rsvg", "inkscape_cli": "inkscape"}
_PLEG: dict[str, bool] = {}

JS_DOM = r"""()=>{
const s=document.querySelector('svg');if(!s)return{available:false,error:'no_svg'};
const sr=s.getBoundingClientRect(),ro=r=>({left:r.left,top:r.top,right:r.right,bottom:r.bottom,width:r.width,height:r.height});
const bad=e=>!!e.closest('defs,marker,clipPath,pattern,mask');
const vis=e=>{const c=getComputedStyle(e);return c.display!=='none'&&c.visibility!=='hidden'&&parseFloat(c.opacity||'1')>0.01;};
const fld=f=>!!(f&&f!=='none'&&f!=='transparent'&&f!=='rgba(0, 0, 0, 0)');
const textBoxes=[],shapeBoxes=[],nodeBoxes=[],edges=[],idRects={},vA=Math.max(1,sr.width*sr.height);
s.querySelectorAll('text').forEach((t,i)=>{if(!vis(t)||bad(t))return;
  const cs=getComputedStyle(t),ts=[...t.querySelectorAll('tspan')].filter(x=>!x.querySelector('tspan')&&(x.textContent||'').trim());
  (ts.length?ts:((t.textContent||'').trim()?[t]:[])).forEach(l=>{const r=l.getBoundingClientRect();if(r.width<=.2&&r.height<=.2)return;
    const lc=getComputedStyle(l);textBoxes.push({parentIdx:i,id:l.id||t.id||'',text:(l.textContent||'').trim(),fontPx:parseFloat(lc.fontSize||cs.fontSize||'12'),fontStyle:lc.fontStyle||cs.fontStyle||'normal',rect:ro(r)});});});
s.querySelectorAll('rect,ellipse,circle,path,polygon').forEach(sh=>{if(!vis(sh)||bad(sh))return;
  const r=sh.getBoundingClientRect();if(r.width<=.1&&r.height<=.1)return;
  const tg=sh.tagName.toLowerCase(),cs=getComputedStyle(sh),fl=(cs.fill||'').toLowerCase();
  shapeBoxes.push({tag:tg,id:sh.id||'',rect:ro(r),fill:fl,stroke:(cs.stroke||'').toLowerCase()});
  if(tg!=='path'&&fld(fl)&&r.width>=12&&r.height>=12&&r.width*r.height/vA<=.18)nodeBoxes.push({id:sh.id||'',tag:tg,x:r.left,y:r.top,w:r.width,h:r.height});});
s.querySelectorAll('path,line,polyline').forEach(ed=>{if(!vis(ed)||bad(ed))return;
  const cs=getComputedStyle(ed),me=ed.getAttribute('marker-end')||cs.markerEnd||'',ms=ed.getAttribute('marker-start')||cs.markerStart||'';
  if(fld((cs.fill||'').toLowerCase())||(ed.tagName.toLowerCase()==='path'&&/[zZ]\s*$/.test((ed.getAttribute('d')||'').trim())))return;
  if(!((me&&me!=='none')||(ms&&ms!=='none')||/edge|arrow|link/i.test(ed.id||'')))return;
  try{const L=ed.getTotalLength(),m=ed.getScreenCTM();if(L<12||!m)return;
    const pts=[];for(let i=0;i<=10;i++){const p=ed.getPointAtLength(L*i/10);pts.push([m.a*p.x+m.c*p.y+m.e,m.b*p.x+m.d*p.y+m.f]);}
    edges.push({id:ed.id||'',samples:pts,rect:ro(ed.getBoundingClientRect())});}catch(e){}});
s.querySelectorAll('[id]').forEach(e=>{if(!bad(e)){const r=e.getBoundingClientRect();if(r.width>0||r.height>0)idRects[e.id]={tag:e.tagName.toLowerCase(),x:r.left,y:r.top,w:r.width,h:r.height};}});
return{available:true,viewport:{x:sr.left,y:sr.top,w:sr.width,h:sr.height},textBoxes,shapeBoxes,nodeBoxes,edges,idRects};}"""


def parse_svg_dimensions(svg_text):
    """Return (width, height) px from SVG viewBox or root width/height."""
    hd = (re.search(r"<svg\b[^>]*>", svg_text, re.I | re.S) or [svg_text[:4096]])[0]
    if mv := re.search(r'\bviewBox\s*=\s*["\']([^"\']+)["\']', hd, re.I):
        pts = re.split(r"[\s,]+", mv[1].strip())
        if len(pts) == 4:
            try:
                if (w := float(pts[2])) > 0 and (h := float(pts[3])) > 0: return w, h
            except ValueError: pass
    u = {"px": 1.0, "pt": 96 / 72, "in": 96.0, "cm": 96 / 2.54, "mm": 96 / 25.4}
    mw, mh = re.search(r'\bwidth\s*=\s*["\']([\d.]+)\s*(px|pt|mm|cm|in)?', hd, re.I), re.search(r'\bheight\s*=\s*["\']([\d.]+)\s*(px|pt|mm|cm|in)?', hd, re.I)
    return max(1.0, float(mw[1]) * u.get((mw[2] or "px").lower(), 1.0) if mw else 1280.0), max(1.0, float(mh[1]) * u.get((mh[2] or "px").lower(), 1.0) if mh else 780.0)


def _dis(d=()):
    ts = os.environ.get("BIO_SKILL_DISABLE_BACKENDS", "").split(",") + (d.split(",") if isinstance(d, str) else [x for i in (d or ()) for x in str(i).split(",")])
    return {_AL.get(t.strip().lower(), t.strip().lower()) for t in ts if t.strip()}


def _vp_dpr(w, h, sc):
    vw, vh, d = max(16, min(MAX_VP, math.ceil(w))), max(16, min(MAX_VP, math.ceil(h))), max(0.5, float(sc))
    if max(vw, vh) * d > MAX_PNG: d = MAX_PNG / max(vw, vh)
    if vw * vh * d * d > MAX_PX: d = min(d, math.sqrt(MAX_PX / (vw * vh)))
    return vw, vh, max(0.5, round(d, 3))


def _ok(p, kd):
    try:
        if (sz := p.stat().st_size) < 64: return False
        with p.open("rb") as f: hd = f.read(16); f.seek(max(0, sz - 1024)); tl = f.read(1024)
        return (hd.startswith(b"\x89PNG\r\n\x1a\n") and b"IEND" in tl[-64:]) if kd == "png" else (hd.startswith(b"%PDF-") and b"%%EOF" in tl)
    except OSError: return False


def _kill(pr):
    try: subprocess.run(["taskkill", "/T", "/F", "/PID", str(pr.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10) if sys.platform == "win32" else os.killpg(os.getpgid(pr.pid), signal.SIGKILL)
    except Exception:
        try: pr.kill()
        except Exception: pass
    try: pr.wait(timeout=2)
    except Exception: pass


def _run(cmd, to=DEFAULT_TIMEOUT_S, env=None, watch=None):
    cf, ns = (subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0), sys.platform != "win32"
    if watch:
        op, kd = watch
        pr = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=cf, start_new_session=ns, env=env)
        t0, lsz, st = time.monotonic(), -1, None
        while True:
            if (rc := pr.poll()) is not None: return (0, "") if _ok(op, kd) else (rc, f"EXIT_{rc}")
            if _ok(op, kd):
                sz, now = (op.stat().st_size if op.exists() else -1), time.monotonic()
                if sz > 0 and sz == lsz and st is not None and now - st >= 0.35: _kill(pr); return 0, ""
                if sz != lsz: lsz, st = sz, now
            if time.monotonic() - t0 >= to: ok = _ok(op, kd); _kill(pr); return (0, "") if ok else (-9, f"TIMEOUT_{to:.1f}s")
            time.sleep(0.1)
    pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", creationflags=cf, start_new_session=ns, env=env)
    try: _, err = pr.communicate(timeout=to); return pr.returncode, err
    except subprocess.TimeoutExpired: _kill(pr); return -9, f"TIMEOUT_{to:.1f}s"


@contextlib.contextmanager
def _tmp(pre):
    d = Path(tempfile.mkdtemp(prefix=pre))
    try: yield d
    finally: shutil.rmtree(str(d), ignore_errors=True)


def _stamp(p):
    if Image is None or not p.exists(): return None
    try:
        with Image.open(p) as im:
            sz = [im.width, im.height]
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                bg = Image.new("RGBA", im.size, (255, 255, 255, 255)); bg.alpha_composite(im.convert("RGBA")); rgb = bg.convert("RGB")
            else: rgb = im.convert("RGB")
            rgb.save(p, format="PNG", dpi=(300, 300)); return sz
    except Exception: return None


def _html(txt, vw, vh):
    b = re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", txt.lstrip("\ufeff"))
    return f"<!doctype html><html><head><meta charset='utf-8'><style>@page{{size:{vw*.75:.2f}pt {vh*.75+.5:.2f}pt;margin:0;}}html,body{{margin:0;padding:0;width:{vw}px;height:{vh}px;background:#fff;overflow:hidden;}}body>svg{{display:block;width:{vw}px;height:{vh}px;}}</style></head><body>{b}</body></html>"


def _res(t, be, w, h, vw, vh, sc, pp, dp, psz, dom=None):
    return {"rendered": True, "tier": t, "backend": be, "svg_w": w, "svg_h": h, "vp_w": vw, "vp_h": vh, "scale": sc, "png_path": str(pp) if pp else None, "pdf_path": str(dp) if dp else None, "png_size": psz, "pdf_is_vector": bool(dp), "dom": dom}


def find_playwright_browser():
    """Scan Playwright Chromium caches (Linux & Windows)."""
    bs = [Path.home() / ".cache/ms-playwright", Path("/root/.cache/ms-playwright"), Path("/ms-playwright")]
    if (ep := os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()) and ep != "0": bs.insert(0, Path(ep))
    if la := os.environ.get("LOCALAPPDATA", "").strip(): bs.append(Path(la) / "ms-playwright")
    pts = ("chromium-*/chrome-win*/chrome.exe", "chromium_headless_shell-*/chrome-*/*shell*.exe") if sys.platform == "win32" else ("chromium-*/chrome-linux*/chrome", "chromium_headless_shell-*/chrome-*/*shell*")
    return next((str(h) for b in dict.fromkeys(bs) if b.is_dir() for pt in pts for h in sorted(b.glob(pt), reverse=True) if h.is_file() and (sys.platform == "win32" or os.access(str(h), os.X_OK))), None)


def find_system_browser():
    """Locate Chrome/Chromium/Edge CLI binary (system paths, then PW cache)."""
    cs = [shutil.which(n) for n in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "msedge")] + ["/usr/bin/chromium", "/usr/bin/google-chrome", "/opt/google/chrome/chrome", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    return next((c for c in cs if c and os.path.isfile(c)), None) or find_playwright_browser()


def _t1_pw(jobs, to):
    from playwright.sync_api import sync_playwright
    la = ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage", "--disable-gpu", "--font-render-hinting=none"]
    tms, out = int(max(5.0, to) * 1000), {}
    ltms = min(15000, tms)
    with _tmp("bpw_") as td, sync_playwright() as pw:
        try: br = pw.chromium.launch(headless=True, args=la, timeout=ltms)
        except Exception:
            if not (exe := find_playwright_browser() or find_system_browser()): raise
            br = pw.chromium.launch(headless=True, executable_path=exe, args=la, timeout=ltms)
        try:
            for i, j in enumerate(jobs):
                st = Path(j["svg_path"]).read_text("utf-8", "replace"); w, h = parse_svg_dimensions(st)
                vw, vh, dpr = _vp_dpr(w, h, float(j.get("scale", 2.0)))
                hp = td / f"j{i}.html"; hp.write_text(_html(st, vw, vh), "utf-8")
                pp, dp = (Path(j["png_path"]) if j.get("png_path") else None), (Path(j["pdf_path"]) if j.get("pdf_path") else None)
                ctx = br.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=dpr)
                try:
                    pg = ctx.new_page()
                    pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(("file:", "data:", "about:")) else r.abort())
                    pg.goto(hp.resolve().as_uri(), wait_until="load", timeout=tms)
                    try: pg.evaluate("()=>document.fonts&&document.fonts.ready")
                    except Exception: pass
                    pg.wait_for_timeout(80)
                    dom, psz = (pg.evaluate(JS_DOM) if j.get("want_dom") else None), None
                    if pp:
                        pp.parent.mkdir(parents=True, exist_ok=True); pg.screenshot(path=str(pp), type="png")
                        if not _ok(pp, "png"): raise RuntimeError("bad PNG")
                        psz = _stamp(pp)
                    if dp:
                        dp.parent.mkdir(parents=True, exist_ok=True); pg.pdf(path=str(dp), print_background=True, prefer_css_page_size=True, page_ranges="1")
                        if not _ok(dp, "pdf"): raise RuntimeError("bad PDF")
                finally: ctx.close()
                out[j["key"]] = _res(1, "playwright_chromium", w, h, vw, vh, dpr, pp, dp, psz, dom)
        finally: br.close()
    return out


def _t2_cli(sp, pp, dp, sc, to):
    if not (exe := find_system_browser()): raise RuntimeError("no browser CLI")
    st = sp.read_text("utf-8", "replace"); w, h = parse_svg_dimensions(st); vw, vh, dpr = _vp_dpr(w, h, sc)
    dleg = ("headless" in Path(exe).name.lower()) or (sys.platform.startswith("linux") and not os.environ.get("DISPLAY"))
    ds, pl = f"{dpr:.3f}".rstrip("0").rstrip("."), _PLEG.get(exe, dleg)
    with _tmp("bcli_") as td:
        hp = td / "f.html"; hp.write_text(_html(st, vw, vh), "utf-8"); uri = hp.resolve().as_uri()
        def _exp(kd, op, fm, fl):
            nonlocal pl
            op.parent.mkdir(parents=True, exist_ok=True)
            if op.exists(): op.unlink()
            es = []
            for leg, tl, sf in ((pl, to if pl else min(18.0, to), "a"), (not pl, to, "b")):
                pf = td / f"p{kd}{sf}"
                cmd = [exe, "--headless" if leg else "--headless=new", "--disable-gpu", "--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage", "--no-first-run", "--disable-crash-reporter", f"--user-data-dir={pf}", "--hide-scrollbars", *(fl if leg else fm), uri]
                try:
                    rc, err = _run(cmd, tl, watch=(op, kd))
                    if rc == 0 and _ok(op, kd): pl = _PLEG[exe] = leg; return
                    es.append(err[:60])
                finally: shutil.rmtree(str(pf), ignore_errors=True)
            raise RuntimeError(f"cli {kd}: {'|'.join(es)}")
        psz = None
        if pp: f_ = [f"--window-size={vw},{vh}", f"--force-device-scale-factor={ds}", f"--screenshot={pp.resolve()}"]; _exp("png", pp, f_, f_); psz = _stamp(pp)
        if dp: _exp("pdf", dp, ["--no-pdf-header-footer", f"--print-to-pdf={dp.resolve()}"], ["--print-to-pdf-no-header", f"--print-to-pdf={dp.resolve()}"])
    return _res(2, f"browser_cli:{Path(exe).name}", w, h, vw, vh, dpr, pp, dp, psz)


def _run_exp(cmd, op, kd, to, env=None, tag="cli"):
    op.parent.mkdir(parents=True, exist_ok=True)
    rc, err = _run(cmd, to, env)
    if rc != 0 or not _ok(op, kd): raise RuntimeError(f"{tag} {kd}: {err[:90]}")
    return _stamp(op) if kd == "png" else None


def _t3_ink(sp, pp, dp, sc, to):
    if not (ink := shutil.which("inkscape")): raise RuntimeError("no inkscape")
    w, h = parse_svg_dimensions(sp.read_text("utf-8", "replace"))
    dpi = max(72, min(220 if abs(sc - 2.0) < 0.3 else round(96 * max(1.0, sc)), max(72, int(MAX_FB * 96 / max(w, h, 1.0)))))
    with _tmp("bink_") as td:
        (td / "c").mkdir(); (td / "k").mkdir()
        env = dict(os.environ, XDG_CONFIG_HOME=str(td / "c"), XDG_CACHE_HOME=str(td / "k"), NO_AT_BRIDGE="1")
        psz = _run_exp([ink, str(sp), "--export-type=png", f"--export-dpi={dpi}", "--export-background=#ffffff", "--export-background-opacity=1.0", f"--export-filename={pp}"], pp, "png", to, env, "ink") if pp else None
        if dp: _run_exp([ink, str(sp), "--export-type=pdf", f"--export-filename={dp}"], dp, "pdf", to, env, "ink")
    return _res(3, "inkscape_cli", w, h, math.ceil(w), math.ceil(h), round(dpi / 96, 3), pp, dp, psz)


def _t4_rsvg(sp, pp, dp, sc, to):
    if not (rs := shutil.which("rsvg-convert")): raise RuntimeError("no rsvg-convert")
    w, h = parse_svg_dimensions(sp.read_text("utf-8", "replace"))
    es = min(max(0.5, sc), MAX_FB / max(w, h, 1.0))
    dim = ["-w", str(max(16, min(MAX_FB, round(w * es))))] if w >= h else ["-h", str(max(16, min(MAX_FB, round(h * es))))]
    psz = _run_exp([rs, "-f", "png", "-b", "white", *dim, "-o", str(pp), str(sp)], pp, "png", to, tag="rsvg") if pp else None
    if dp: _run_exp([rs, "-f", "pdf", "-d", "96", "-p", "96", "-b", "white", "-o", str(dp), str(sp)], dp, "pdf", to, tag="rsvg")
    return _res(4, "rsvg_convert", w, h, math.ceil(w), math.ceil(h), round(es, 3), pp, dp, psz)


_CAIRO_SC = (
    "import sys,cairosvg;from pathlib import Path\n"
    "sp,op,kd,es=sys.argv[1],sys.argv[2],sys.argv[3],float(sys.argv[4])\n"
    "raw=Path(sp).read_bytes();fn=cairosvg.svg2png if kd=='png' else cairosvg.svg2pdf;kw={'scale':es} if kd=='png' else {}\n"
    "try: fn(bytestring=raw,write_to=op,background_color='white',**kw)\n"
    "except TypeError: fn(bytestring=raw,write_to=op,**kw)\n"
)


def _t5_cairo(sp, pp, dp, sc, to):
    w, h = parse_svg_dimensions(sp.read_text("utf-8", "replace"))
    es, psz = round(min(max(0.5, sc), MAX_FB / max(w, h, 1.0)), 3), None
    for out, kd in ((pp, "png"), (dp, "pdf")):
        if not out: continue
        r = _run_exp([sys.executable, "-B", "-c", _CAIRO_SC, str(sp), str(out), kd, str(es)], out, kd, to, tag="cairosvg")
        if kd == "png": psz = r
    return _res(5, "cairosvg", w, h, math.ceil(w), math.ceil(h), es, pp, dp, psz)


def render_batch(jobs, timeout_s=DEFAULT_TIMEOUT_S, disabled=()):
    """Render SVG jobs through Tiers 1->5, or honest Tier 6 partial."""
    dis, errs = _dis(disabled), []
    if not (dis & {"all", "playwright"}):
        try: return _t1_pw(jobs, timeout_s), errs
        except Exception as e: errs.append(f"T1_playwright: {e}")
    else: errs.append("T1_playwright: disabled")
    for nm, tag, fn in (("browser_cli", "T2_browser_cli", _t2_cli), ("inkscape", "T3_inkscape", _t3_ink), ("rsvg", "T4_rsvg", _t4_rsvg), ("cairosvg", "T5_cairosvg", _t5_cairo)):
        if dis & {"all", nm}: errs.append(f"{tag}: disabled"); continue
        try: return {j["key"]: fn(Path(j["svg_path"]), Path(j["png_path"]) if j.get("png_path") else None, Path(j["pdf_path"]) if j.get("pdf_path") else None, float(j.get("scale", 2.0)), float(j.get("timeout_s", timeout_s))) for j in jobs}, errs
        except Exception as e: errs.append(f"{tag}: {e}")
    return {j["key"]: {"rendered": False, "tier": 6, "backend": "none_honest_partial", "svg_w": (wh := parse_svg_dimensions(Path(j["svg_path"]).read_text("utf-8", "replace")) if Path(j["svg_path"]).is_file() else (0.0, 0.0))[0], "svg_h": wh[1], "vp_w": math.ceil(wh[0]), "vp_h": math.ceil(wh[1]), "scale": 0.0, "png_path": None, "pdf_path": None, "png_size": None, "pdf_is_vector": False, "dom": None, "errors": list(errs)} for j in jobs}, errs


def render_svg(svg_path, png_path, pdf_path=None, scale=2.0, timeout_s=DEFAULT_TIMEOUT_S, disabled=(), want_dom=False):
    """Render one SVG to PNG (and optional vector PDF) via Tiers 1->5."""
    rm, errs = render_batch([{"key": "m", "svg_path": str(svg_path), "png_path": str(png_path) if png_path else None, "pdf_path": str(pdf_path) if pdf_path else None, "scale": scale, "timeout_s": timeout_s, "want_dom": want_dom}], timeout_s, disabled)
    r = dict(rm["m"]); r.setdefault("errors", errs)
    if errs and r.get("rendered"): r["fallback_errors"] = errs
    return r


def measure_dom_geometry(svg_path, timeout_s=30.0, disabled=()):
    """Measure exact getBoundingClientRect() geometry via Playwright Chromium."""
    sp = Path(svg_path); w, h = parse_svg_dimensions(sp.read_text("utf-8", "replace"))
    if _dis(disabled) & {"all", "playwright"}: return {"available": False, "error": "playwright disabled", "svg_w": w, "svg_h": h}
    try: return {**(_t1_pw([{"key": "d", "svg_path": str(sp), "scale": 1.0, "want_dom": True}], timeout_s)["d"].get("dom") or {"available": False}), "svg_w": w, "svg_h": h}
    except Exception as e: return {"available": False, "error": str(e), "svg_w": w, "svg_h": h}


def export_pdf_from_svg_or_png(svg_path, pdf_path, png_path=None, timeout_s=DEFAULT_TIMEOUT_S, disabled=(), allow_raster_fallback=True):
    """Export vector PDF via Tiers 1->5; raster PNG fallback only if permitted."""
    op = Path(pdf_path); r = render_svg(svg_path, None, op, 1.0, timeout_s, disabled)
    if r.get("rendered") and _ok(op, "pdf"): return {"exported": True, "tier": r["tier"], "backend": r["backend"], "is_vector": True, "pdf_path": str(op), "errors": r.get("fallback_errors", [])}
    errs, pp = list(r.get("errors") or []), (Path(png_path) if png_path else None)
    if allow_raster_fallback and "raster" not in _dis(disabled) and pp and _ok(pp, "png") and Image is not None:
        try:
            op.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(pp) as im: im.convert("RGB").save(op, format="PDF", resolution=300.0)
            if _ok(op, "pdf"): return {"exported": True, "tier": 5, "backend": "pil_raster_png", "is_vector": False, "pdf_path": str(op), "errors": errs}
        except Exception as e: errs.append(f"pil:{e}")
    return {"exported": False, "tier": 6, "backend": "none_honest_partial", "is_vector": False, "pdf_path": None, "errors": errs}


def probe_backends():
    """Probe available rendering tiers and helper binaries."""
    import importlib, importlib.util as _iu
    def _has(m):
        try: return _iu.find_spec(m) is not None
        except Exception: return False
    def _imp_ok(m):
        try: importlib.import_module(m); return True
        except Exception: return False
    pw, cairo, pwe, sb, ink, rs, dis = _has("playwright"), _imp_ok("cairosvg"), find_playwright_browser(), find_system_browser(), shutil.which("inkscape"), shutil.which("rsvg-convert"), _dis()
    av = [{"tier": t, "name": n} for t, n, ok in ((1, "playwright", pw and bool(pwe or sb)), (2, "browser_cli", bool(sb)), (3, "inkscape", bool(ink)), (4, "rsvg", bool(rs)), (5, "cairosvg", cairo)) if ok and not (dis & {"all", n})]
    return {"playwright_pkg": pw, "playwright_browser": pwe, "browser_cli": sb, "inkscape": ink, "rsvg_convert": rs, "cairosvg": cairo, "pil": Image is not None, "pymupdf": fitz is not None, "pdftoppm": shutil.which("pdftoppm"), "pdffonts": shutil.which("pdffonts"), "disabled_env": sorted(dis), "available_tiers": av, "best_tier": av[0]["tier"] if av else 6}


def rasterize_pdf_roundtrip(pdf_path, out_png, dpi=150):
    """Rasterize page 1 of a PDF to PNG."""
    pp, op = Path(pdf_path), Path(out_png); op.parent.mkdir(parents=True, exist_ok=True)
    if fitz is not None:
        try:
            with fitz.open(str(pp)) as d:
                if len(d) >= 1: d[0].get_pixmap(dpi=dpi, alpha=False).save(str(op)); return _ok(op, "png")
        except Exception: pass
    return bool((pm := shutil.which("pdftoppm")) and _run([pm, "-png", "-r", str(dpi), "-f", "1", "-l", "1", "-singlefile", str(pp), str(op.with_suffix(""))])[0] == 0 and _ok(op, "png"))


def make_compact_preview(src_png, dst_preview, max_side=1600, max_bytes=450_000):
    """Create compact RGB PNG preview <= max_side and <= max_bytes."""
    sp, dp = Path(src_png), Path(dst_preview)
    if Image is None or not sp.exists(): return None
    dp.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(sp) as im:
        rgb = im.convert("RGB")
        if max(rgb.size) > max_side: s = max_side / max(rgb.size); rgb = rgb.resize((max(1, int(rgb.width * s)), max(1, int(rgb.height * s))), Image.Resampling.LANCZOS)
        rgb.save(dp, format="PNG", optimize=True)
        for f in (0.8, 0.65, 0.5):
            if dp.stat().st_size <= max_bytes: break
            rgb.resize((max(160, int(rgb.width * f)), max(160, int(rgb.height * f))), Image.Resampling.LANCZOS).save(dp, format="PNG", optimize=True)
    return dp
