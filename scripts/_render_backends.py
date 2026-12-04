#!/usr/bin/env python3
"""Internal 5-tier process-group-isolated SVG->PNG/PDF render engine + Tier 6 honest partial.

Tiers (never uses fake fitz+reportlab SVG conversion):
  Tier 1: Playwright Chromium (single-browser multi-page reuse, --no-sandbox, @page CSS, 300 DPI pHYs, DOM extract)
  Tier 2: System Chromium / Chrome / Edge CLI
  Tier 3: Inkscape CLI (--export-type, adaptive DPI)
  Tier 4: rsvg-convert
  Tier 5: cairosvg
  Tier 6: Honest partial (returns rendered=False without fabricating broken PNG/PDF)

Honors BIO_SKILL_DISABLE_BACKENDS env var (comma-separated: playwright,browser_cli,inkscape,rsvg,cairosvg,all).
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

sys.dont_write_bytecode = True

try:
    from PIL import Image
except ImportError:
    Image = None  # type: ignore

try:
    import fitz
except ImportError:
    fitz = None  # type: ignore

HARD_TIMEOUT_S = 35.0
BROWSER_CLI_TIMEOUT_S = 45.0

JS_AUDIT_DOM = r"""
() => {
  const svg = document.querySelector('svg');
  if (!svg) return { error: 'no_svg' };
  const svgRect = svg.getBoundingClientRect();
  function xpt(ctm, x, y) { return [ctm.a * x + ctm.c * y + ctm.e, ctm.b * x + ctm.d * y + ctm.f]; }
  function ancMeta(el) {
    const ids = [], cls = [];
    let cur = el;
    while (cur && cur !== svg) {
      if (cur.id) ids.push(cur.id);
      const cn = typeof cur.className === 'string' ? cur.className : (cur.className && cur.className.baseVal) || '';
      if (cn) cls.push(cn);
      cur = cur.parentNode;
    }
    return ids.join(' ') + ' ' + cls.join(' ');
  }
  function isVis(el) {
    const cs = window.getComputedStyle(el);
    return !cs || (cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity || '1') > 0.01);
  }
  const textBoxes = [];
  Array.from(svg.querySelectorAll('text')).forEach((tel, tIdx) => {
    if (!isVis(tel)) return;
    const cs = window.getComputedStyle(tel);
    const tspans = Array.from(tel.querySelectorAll('tspan')).filter(ts => ts.querySelectorAll('tspan').length === 0 && (ts.textContent || '').trim().length > 0);
    const leaves = tspans.length > 0 ? tspans : ((tel.textContent || '').trim() ? [tel] : []);
    const meta = ancMeta(tel);
    leaves.forEach((leaf) => {
      try {
        const bb = leaf.getBBox();
        const ctm = leaf.getScreenCTM();
        if (!bb || !ctm || bb.width <= 0.2 || bb.height <= 0.2) return;
        const lcs = window.getComputedStyle(leaf);
        const fontPx = parseFloat(lcs.fontSize || cs.fontSize || '12') * Math.hypot(ctm.a, ctm.b);
        const r = leaf.getBoundingClientRect();
        textBoxes.push({
          parentIdx: tIdx, id: leaf.id || tel.id || '', text: (leaf.textContent || '').trim(),
          fullText: (tel.textContent || '').trim(), fontPx, meta,
          rect: { left: r.left, top: r.top, width: r.width, height: r.height },
          corners: [
            xpt(ctm, bb.x, bb.y), xpt(ctm, bb.x + bb.width, bb.y),
            xpt(ctm, bb.x + bb.width, bb.y + bb.height), xpt(ctm, bb.x, bb.y + bb.height),
          ],
        });
      } catch (e) {}
    });
  });

  const nodeBoxes = [];
  const vpArea = Math.max(1, svgRect.width * svgRect.height);
  Array.from(svg.querySelectorAll('rect, circle, ellipse, polygon')).forEach((sh) => {
    if (!isVis(sh) || sh.closest('defs, marker, clipPath, pattern, mask')) return;
    const r = sh.getBoundingClientRect();
    if (r.width < 12 || r.height < 12 || (r.width * r.height) / vpArea > 0.14) return;
    const fill = (window.getComputedStyle(sh).fill || '').toLowerCase();
    if (!fill || fill === 'none' || fill === 'transparent' || fill === 'rgba(0, 0, 0, 0)') return;
    nodeBoxes.push({ id: sh.id || '', x: r.left, y: r.top, w: r.width, h: r.height, meta: ancMeta(sh) });
  });

  const edges = [];
  Array.from(svg.querySelectorAll('path, line, polyline')).forEach((ed) => {
    if (!isVis(ed) || ed.closest('defs, marker, clipPath, pattern, mask')) return;
    const cs = window.getComputedStyle(ed);
    const fill = (cs.fill || '').toLowerCase();
    if (fill && fill !== 'none' && fill !== 'transparent' && fill !== 'rgba(0, 0, 0, 0)') return;
    if (ed.tagName.toLowerCase() === 'path' && /[zZ]\s*$/.test((ed.getAttribute('d') || '').trim())) return;
    const mEnd = cs.markerEnd && cs.markerEnd !== 'none' ? cs.markerEnd : (ed.getAttribute('marker-end') || '');
    const mStart = cs.markerStart && cs.markerStart !== 'none' ? cs.markerStart : (ed.getAttribute('marker-start') || '');
    const meta = (ed.id || '') + ' ' + ancMeta(ed);
    if (!((mEnd && mEnd !== 'none') || (mStart && mStart !== 'none') || /edge|arrow|link/i.test(meta))) return;
    let L = 0;
    try { L = ed.getTotalLength(); } catch (e) { return; }
    const ctm = ed.getScreenCTM();
    if (L < 18 || !ctm) return;
    const samples = [];
    for (let i = 0; i <= 15; i++) {
      const p = ed.getPointAtLength((L * i) / 15);
      samples.push(xpt(ctm, p.x, p.y));
    }
    edges.push({ id: ed.id || '', meta, samples, strokeWidth: parseFloat(cs.strokeWidth || '1') || 1 });
  });

  const idRects = {};
  Array.from(svg.querySelectorAll('[id]')).forEach((el) => {
    if (el.closest('defs')) return;
    try {
      const r = el.getBoundingClientRect();
      if (r && (r.width > 0 || r.height > 0)) {
        const cs = window.getComputedStyle(el);
        idRects[el.id] = { x: r.left, y: r.top, w: r.width, h: r.height, strokeWidth: parseFloat(cs.strokeWidth || '0') || 0 };
      }
    } catch (e) {}
  });

  return { viewport: { x: svgRect.left, y: svgRect.top, w: svgRect.width, h: svgRect.height }, textBoxes, nodeBoxes, edges, idRects };
}
"""


def parse_svg_dimensions(svg_text: str) -> Tuple[float, float]:
    m = re.search(r'viewBox\s*=\s*["\']([^"\']+)["\']', svg_text)
    if m:
        parts = [p for p in re.split(r"[\s,]+", m.group(1).strip()) if p]
        if len(parts) == 4:
            try:
                w, h = float(parts[2]), float(parts[3])
                if w > 10 and h > 10:
                    return w, h
            except Exception:
                pass
    mw = re.search(r'\bwidth\s*=\s*["\']([0-9]+(?:\.[0-9]+)?)', svg_text)
    mh = re.search(r'\bheight\s*=\s*["\']([0-9]+(?:\.[0-9]+)?)', svg_text)
    return (float(mw.group(1)) if mw else 1280.0), (float(mh.group(1)) if mh else 780.0)


def _disabled_backends() -> set[str]:
    raw = os.environ.get("BIO_SKILL_DISABLE_BACKENDS", "").strip().lower()
    if not raw:
        return set()
    return {x.strip() for x in raw.split(",") if x.strip()}


def _is_complete_export(path: Path, kind: str) -> bool:
    """Return True iff path exists with valid PNG/PDF header + trailer bytes."""
    try:
        sz = path.stat().st_size
        if sz < 200:
            return False
        with path.open("rb") as f:
            head = f.read(16)
            f.seek(max(0, sz - 1024))
            tail = f.read(1024)
        if kind == "png":
            return head.startswith(b"\x89PNG\r\n\x1a\n") and (b"IEND" in tail[-64:])
        if kind == "pdf":
            return head.startswith(b"%PDF-") and (b"%%EOF" in tail)
        return True
    except Exception:
        return False


def _kill_proc_tree(proc: subprocess.Popen) -> None:
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=10)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        proc.wait(timeout=2)
    except Exception:
        pass


def _run_isolated_cmd(
    cmd: List[str],
    timeout_s: float = HARD_TIMEOUT_S,
    env: Optional[Dict[str, str]] = None,
    watch_out: Optional[Tuple[Path, str]] = None,
) -> Tuple[int, str, str]:
    """Run external renderer subprocess in its own process group with hard tree kill on timeout."""
    cflags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    if watch_out is not None:
        out_path, out_kind = watch_out
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=cflags,
            start_new_session=(sys.platform != "win32"),
            env=env,
        )
        t0 = time.monotonic()
        stable_since: Optional[float] = None
        last_sz = -1
        while True:
            rc = proc.poll()
            if rc is not None:
                if _is_complete_export(out_path, out_kind):
                    return 0, "", ""
                return rc, "", f"EXIT_{rc}"
            if _is_complete_export(out_path, out_kind):
                try:
                    cur_sz = out_path.stat().st_size
                except Exception:
                    cur_sz = -1
                now = time.monotonic()
                if cur_sz > 0 and cur_sz == last_sz:
                    if stable_since is None:
                        stable_since = now
                    elif now - stable_since >= 0.35:
                        _kill_proc_tree(proc)
                        return 0, "", ""
                else:
                    last_sz = cur_sz
                    stable_since = now
            if time.monotonic() - t0 >= timeout_s:
                ok_late = _is_complete_export(out_path, out_kind)
                _kill_proc_tree(proc)
                if ok_late:
                    return 0, "", ""
                return -9, "", f"TIMEOUT_KILLED_{timeout_s}s"
            time.sleep(0.12)

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=cflags,
        start_new_session=(sys.platform != "win32"),
        env=env,
    )
    try:
        out, err = proc.communicate(timeout=timeout_s)
        return proc.returncode, out, err
    except subprocess.TimeoutExpired:
        _kill_proc_tree(proc)
        return -9, "", f"TIMEOUT_KILLED_{timeout_s}s"


def _stamp_png_300dpi(png_path: Path) -> None:
    if Image is None or not png_path.exists():
        return
    try:
        with Image.open(png_path) as im:
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                rgba = im.convert("RGBA")
                bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
                bg.alpha_composite(rgba)
                rgb = bg.convert("RGB")
            else:
                rgb = im.convert("RGB")
            rgb.save(png_path, format="PNG", dpi=(300, 300))
    except Exception:
        pass


def _make_html_wrapper(svg_text: str, vw: int, vh: int) -> str:
    w_pt = vw * 0.75
    h_pt = vh * 0.75
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<style>@page{{size:{w_pt:.2f}pt {h_pt:.2f}pt;margin:0;}}"
        f"html,body{{margin:0;padding:0;width:{vw}px;height:{vh}px;background:#ffffff;overflow:hidden;}}"
        f"body > svg{{display:block;width:{vw}px;height:{vh}px;}}</style>"
        f"</head><body>{svg_text}</body></html>"
    )


def _find_system_browser() -> Optional[str]:
    direct_cands: List[Optional[str]] = [
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        shutil.which("chromium-headless-shell"),
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("msedge"),
        "/opt/google/chrome/chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for cand in direct_cands:
        if cand and os.path.isfile(cand):
            return cand

    # Scan Playwright-managed Chromium / headless-shell cache directories (Linux/Docker containers)
    pw_bases: List[Path] = []
    env_pw = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if env_pw and env_pw != "0":
        pw_bases.append(Path(env_pw))
    pw_bases.extend([
        Path("/root/.cache/ms-playwright"),
        Path("/ms-playwright"),
        Path.home() / ".cache" / "ms-playwright",
    ])
    pw_globs = (
        "chromium-*/chrome-linux/chrome",
        "chromium-*/chrome-linux64/chrome",
        "chromium_headless_shell-*/chrome-linux/headless_shell",
        "chromium_headless_shell-*/chrome-linux64/headless_shell",
        "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
    )
    seen_bases: set[str] = set()
    for base in pw_bases:
        bkey = str(base)
        if bkey in seen_bases or not base.is_dir():
            continue
        seen_bases.add(bkey)
        for pat in pw_globs:
            try:
                hits = sorted(base.glob(pat), reverse=True)
            except Exception:
                hits = []
            for h in hits:
                if h.is_file() and (sys.platform == "win32" or os.access(str(h), os.X_OK)):
                    return str(h)
    return None


def _safe_rmtree(path: Path) -> None:
    """Best-effort recursive removal that never raises on transient OS/Windows profile locks."""
    try:
        shutil.rmtree(str(path), ignore_errors=True)
    except Exception:
        pass


@contextlib.contextmanager
def _safe_temp_dir(prefix: str) -> Iterator[Path]:
    """Create a temp directory whose cleanup suppresses transient OSErrors (e.g. WinError 267)."""
    tmp = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield tmp
    finally:
        _safe_rmtree(tmp)


def _browser_cli_flags(exe: str, user_data: Path, legacy: bool = False) -> List[str]:
    return [
        exe,
        "--headless" if legacy else "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-setuid-sandbox",
        "--disable-dev-shm-usage",
        "--no-first-run",
        "--disable-crash-reporter",
        "--disable-extensions",
        "--disable-background-networking",
        f"--user-data-dir={user_data}",
        "--hide-scrollbars",
    ]


# ---------------------------------------------------------------------------
# Tier 1: Single-Browser Multi-Page Playwright Chromium Batch Renderer
# ---------------------------------------------------------------------------
def _render_batch_playwright(jobs: List[Dict[str, Any]]) -> Dict[str, Any]:
    from playwright.sync_api import sync_playwright

    out_map: Dict[str, Any] = {}
    with _safe_temp_dir(prefix="bio_pw_render_") as tmp_dir:
        with sync_playwright() as pw:
            launch_args = [
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--font-render-hinting=none",
            ]
            try:
                browser = pw.chromium.launch(
                    headless=True,
                    args=launch_args,
                    timeout=int(HARD_TIMEOUT_S * 1000),
                )
            except Exception:
                sys_exe = _find_system_browser()
                if not sys_exe:
                    raise
                browser = pw.chromium.launch(
                    headless=True,
                    executable_path=sys_exe,
                    args=launch_args,
                    timeout=int(HARD_TIMEOUT_S * 1000),
                )
            try:
                for idx, job in enumerate(jobs):
                    key = job["key"]
                    svg_path = Path(job["svg_path"])
                    png_out = Path(job["png_path"]) if job.get("png_path") else None
                    pdf_out = Path(job["pdf_path"]) if job.get("pdf_path") else None
                    want_dom = bool(job.get("want_dom", True))
                    scale = float(job.get("scale", 2.0))

                    svg_text = svg_path.read_text(encoding="utf-8", errors="replace")
                    w, h = parse_svg_dimensions(svg_text)
                    vw = max(100, min(5200, int(math.ceil(w))))
                    vh = max(100, min(5200, int(math.ceil(h))))
                    # Cap total pixels to stay crisp and fast on wide multi-cell figures
                    if max(vw, vh) * scale > 5200:
                        scale = max(1.0, round(5200.0 / max(vw, vh), 2))

                    html_p = tmp_dir / f"job_{idx}.html"
                    html_p.write_text(_make_html_wrapper(svg_text, vw, vh), encoding="utf-8")

                    ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=scale)
                    page = ctx.new_page()

                    def _block_ext(route):
                        if route.request.url.startswith(("file:", "data:", "about:")):
                            route.continue_()
                        else:
                            route.abort()

                    page.route("**/*", _block_ext)
                    page.goto(html_p.resolve().as_uri(), wait_until="load", timeout=int(HARD_TIMEOUT_S * 1000))
                    page.wait_for_timeout(100)

                    dom = page.evaluate(JS_AUDIT_DOM) if want_dom else None
                    png_bytes: Optional[bytes] = None
                    if png_out is not None:
                        png_out.parent.mkdir(parents=True, exist_ok=True)
                        png_bytes = page.screenshot(path=str(png_out), type="png", full_page=False)
                        _stamp_png_300dpi(png_out)
                    elif job.get("want_png_bytes"):
                        png_bytes = page.screenshot(type="png", full_page=False)

                    if pdf_out is not None:
                        pdf_out.parent.mkdir(parents=True, exist_ok=True)
                        page.pdf(
                            path=str(pdf_out),
                            print_background=True,
                            prefer_css_page_size=True,
                            page_ranges="1",
                        )
                    ctx.close()
                    out_map[key] = {
                        "rendered": True,
                        "tier": 1,
                        "backend": "playwright_chromium",
                        "svg_w": w,
                        "svg_h": h,
                        "vp_w": vw,
                        "vp_h": vh,
                        "scale": scale,
                        "dom": dom,
                        "png_bytes": png_bytes,
                    }
            finally:
                browser.close()
    return out_map


_BROWSER_PREFER_LEGACY: Dict[str, bool] = {}


def _render_single_tier2_browser_cli(svg_path: Path, png_path: Optional[Path], pdf_path: Optional[Path]) -> Dict[str, Any]:
    exe = _find_system_browser()
    if not exe:
        raise RuntimeError("No system Chromium/Chrome/Edge CLI found")
    svg_text = svg_path.read_text(encoding="utf-8", errors="replace")
    w, h = parse_svg_dimensions(svg_text)
    vw, vh = max(100, min(5200, int(math.ceil(w)))), max(100, min(5200, int(math.ceil(h))))
    with _safe_temp_dir(prefix="bio_cli_render_") as tmp_dir:
        html_p = tmp_dir / "fig.html"
        html_p.write_text(_make_html_wrapper(svg_text, vw, vh), encoding="utf-8")
        uri = html_p.resolve().as_uri()

        def _invoke(
            profile_name: str,
            extra_flags: List[str],
            legacy: bool = False,
            timeout_s: float = BROWSER_CLI_TIMEOUT_S,
            watch_out: Optional[Tuple[Path, str]] = None,
        ) -> Tuple[int, str, str]:
            prof = tmp_dir / profile_name
            try:
                return _run_isolated_cmd(
                    _browser_cli_flags(exe, prof, legacy=legacy) + extra_flags + [uri],
                    timeout_s=timeout_s,
                    watch_out=watch_out,
                )
            finally:
                _safe_rmtree(prof)

        exe_name_low = Path(exe).name.lower()
        prefer_legacy = _BROWSER_PREFER_LEGACY.get(exe, "headless" in exe_name_low)
        probe_timeout = min(15.0, BROWSER_CLI_TIMEOUT_S)
        if png_path is not None:
            png_path.parent.mkdir(parents=True, exist_ok=True)
            png_flags = [f"--window-size={vw},{vh}", "--force-device-scale-factor=2", f"--screenshot={png_path.resolve()}"]
            rc, _o, err = _invoke(
                "profile_png",
                png_flags,
                legacy=prefer_legacy,
                timeout_s=BROWSER_CLI_TIMEOUT_S if prefer_legacy else probe_timeout,
                watch_out=(png_path, "png"),
            )
            if rc != 0 or not png_path.exists() or png_path.stat().st_size < 200:
                # Fallback to alternate headless mode with a fresh profile dir, preserving 2x Hi-DPI!
                alt_legacy = not prefer_legacy
                rc2, _o2, err2 = _invoke(
                    "profile_legacy_png",
                    png_flags,
                    legacy=alt_legacy,
                    timeout_s=BROWSER_CLI_TIMEOUT_S,
                    watch_out=(png_path, "png"),
                )
                if rc2 != 0 or not png_path.exists() or png_path.stat().st_size < 200:
                    raise RuntimeError(f"browser_cli screenshot failed: {err[:160]} | {err2[:160]}")
                prefer_legacy = alt_legacy
            _BROWSER_PREFER_LEGACY[exe] = prefer_legacy
            _stamp_png_300dpi(png_path)
        if pdf_path is not None:
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            first_flags = (
                ["--print-to-pdf-no-header", f"--print-to-pdf={pdf_path.resolve()}"]
                if prefer_legacy
                else ["--no-pdf-header-footer", f"--print-to-pdf={pdf_path.resolve()}"]
            )
            rc, _o, err = _invoke(
                "profile_pdf",
                first_flags,
                legacy=prefer_legacy,
                timeout_s=BROWSER_CLI_TIMEOUT_S if prefer_legacy else probe_timeout,
                watch_out=(pdf_path, "pdf"),
            )
            if rc != 0 or not pdf_path.exists() or pdf_path.stat().st_size < 200:
                alt_legacy = not prefer_legacy
                alt_flags = (
                    ["--print-to-pdf-no-header", f"--print-to-pdf={pdf_path.resolve()}"]
                    if alt_legacy
                    else ["--no-pdf-header-footer", f"--print-to-pdf={pdf_path.resolve()}"]
                )
                rc2, _o2, err2 = _invoke(
                    "profile_legacy_pdf",
                    alt_flags,
                    legacy=alt_legacy,
                    timeout_s=BROWSER_CLI_TIMEOUT_S,
                    watch_out=(pdf_path, "pdf"),
                )
                if rc2 != 0 or not pdf_path.exists() or pdf_path.stat().st_size < 200:
                    raise RuntimeError(f"browser_cli print-to-pdf failed: {err[:160]} | {err2[:160]}")
    return {"rendered": True, "tier": 2, "backend": f"system_browser_cli:{Path(exe).name}", "svg_w": w, "svg_h": h, "vp_w": vw, "vp_h": vh, "dom": None}


def _render_single_tier3_inkscape(svg_path: Path, png_path: Optional[Path], pdf_path: Optional[Path]) -> Dict[str, Any]:
    ink = shutil.which("inkscape")
    if not ink:
        raise RuntimeError("inkscape not found")
    w, h = parse_svg_dimensions(svg_path.read_text(encoding="utf-8", errors="replace"))
    with _safe_temp_dir(prefix="bio_ink_") as tmp_dir:
        cfg_dir = tmp_dir / "config"
        cache_dir = tmp_dir / "cache"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        cache_dir.mkdir(parents=True, exist_ok=True)
        ink_env = dict(os.environ)
        ink_env["XDG_CONFIG_HOME"] = str(cfg_dir)
        ink_env["XDG_CACHE_HOME"] = str(cache_dir)
        ink_env["NO_AT_BRIDGE"] = "1"
        if png_path is not None:
            png_path.parent.mkdir(parents=True, exist_ok=True)
            vw_cap = max(int(math.ceil(max(w, h))), 1)
            ink_dpi = min(300, max(120, int(4200 * 96 / vw_cap)))
            rc, _o, err = _run_isolated_cmd(
                [
                    ink, str(svg_path), "--export-type=png", f"--export-dpi={ink_dpi}",
                    "--export-background=#ffffff", "--export-background-opacity=1.0",
                    f"--export-filename={png_path}",
                ],
                env=ink_env,
            )
            if rc != 0 or not png_path.exists():
                raise RuntimeError(f"inkscape png failed: {err[:160]}")
            _stamp_png_300dpi(png_path)
        if pdf_path is not None:
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            rc, _o, err = _run_isolated_cmd(
                [ink, str(svg_path), "--export-type=pdf", f"--export-filename={pdf_path}"],
                env=ink_env,
            )
            if rc != 0 or not pdf_path.exists():
                raise RuntimeError(f"inkscape pdf failed: {err[:160]}")
    return {"rendered": True, "tier": 3, "backend": "inkscape_cli", "svg_w": w, "svg_h": h, "vp_w": int(w), "vp_h": int(h), "dom": None}


def _render_single_tier4_rsvg(svg_path: Path, png_path: Optional[Path], pdf_path: Optional[Path]) -> Dict[str, Any]:
    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        raise RuntimeError("rsvg-convert not found")
    w, h = parse_svg_dimensions(svg_path.read_text(encoding="utf-8", errors="replace"))
    if png_path is not None:
        png_path.parent.mkdir(parents=True, exist_ok=True)
        rc, _o, err = _run_isolated_cmd(
            [rsvg, "-f", "png", "-b", "white", "-z", "2", "-d", "300", "-p", "300", "-o", str(png_path), str(svg_path)]
        )
        if rc != 0 or not png_path.exists():
            raise RuntimeError(f"rsvg png failed: {err[:160]}")
        _stamp_png_300dpi(png_path)
    if pdf_path is not None:
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        rc, _o, err = _run_isolated_cmd([rsvg, "-f", "pdf", "-o", str(pdf_path), str(svg_path)])
        if rc != 0 or not pdf_path.exists():
            raise RuntimeError(f"rsvg pdf failed: {err[:160]}")
    return {"rendered": True, "tier": 4, "backend": "rsvg_convert", "svg_w": w, "svg_h": h, "vp_w": int(w), "vp_h": int(h), "dom": None}


def _render_single_tier5_cairosvg(svg_path: Path, png_path: Optional[Path], pdf_path: Optional[Path]) -> Dict[str, Any]:
    import cairosvg  # type: ignore
    svg_bytes = svg_path.read_bytes()
    w, h = parse_svg_dimensions(svg_bytes.decode("utf-8", errors="replace"))
    if png_path is not None:
        png_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            cairosvg.svg2png(bytestring=svg_bytes, write_to=str(png_path), dpi=300, scale=2.0, background_color="white")
        except TypeError:
            cairosvg.svg2png(bytestring=svg_bytes, write_to=str(png_path), dpi=300, scale=2.0)
        _stamp_png_300dpi(png_path)
    if pdf_path is not None:
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        cairosvg.svg2pdf(bytestring=svg_bytes, write_to=str(pdf_path))
    return {"rendered": True, "tier": 5, "backend": "cairosvg", "svg_w": w, "svg_h": h, "vp_w": int(w), "vp_h": int(h), "dom": None}


def render_batch(jobs: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[str]]:
    """Render one or more SVG jobs through Tiers 1->5, or honest Tier 6 partial if all unavailable."""
    disabled = _disabled_backends()
    tried_errors: List[str] = []

    if "all" not in disabled and "playwright" not in disabled:
        try:
            return _render_batch_playwright(jobs), tried_errors
        except Exception as e:
            tried_errors.append(f"T1_playwright: {e}")

    tier_funcs = [
        ("browser_cli", _render_single_tier2_browser_cli),
        ("inkscape", _render_single_tier3_inkscape),
        ("rsvg", _render_single_tier4_rsvg),
        ("cairosvg", _render_single_tier5_cairosvg),
    ]
    for name, fn in tier_funcs:
        if "all" in disabled or name in disabled:
            tried_errors.append(f"{name}: disabled_by_env")
            continue
        try:
            res_map: Dict[str, Any] = {}
            for job in jobs:
                res_map[job["key"]] = fn(
                    Path(job["svg_path"]),
                    Path(job["png_path"]) if job.get("png_path") else None,
                    Path(job["pdf_path"]) if job.get("pdf_path") else None,
                )
            return res_map, tried_errors
        except Exception as e:
            tried_errors.append(f"{name}: {e}")

    # Tier 6: Honest partial (NEVER forge broken PDF/PNG via reportlab!)
    res_map = {}
    for job in jobs:
        w, h = parse_svg_dimensions(Path(job["svg_path"]).read_text(encoding="utf-8", errors="replace"))
        res_map[job["key"]] = {
            "rendered": False,
            "tier": 6,
            "backend": "none_honest_partial",
            "svg_w": w,
            "svg_h": h,
            "vp_w": int(w),
            "vp_h": int(h),
            "dom": None,
            "errors": tried_errors,
        }
    return res_map, tried_errors


def rasterize_pdf_roundtrip(pdf_path: Path, out_png: Path, dpi: int = 150) -> bool:
    """Rasterize page 1 of exported PDF into /app/work/pdf_roundtrip.png for MAD parity check."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    if fitz is not None:
        try:
            doc = fitz.open(str(pdf_path))
            if len(doc) >= 1:
                doc[0].get_pixmap(dpi=dpi, alpha=False).save(str(out_png))
                doc.close()
                return True
            doc.close()
        except Exception:
            pass
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm:
        prefix = out_png.with_suffix("")
        rc, _o, _e = _run_isolated_cmd([pdftoppm, "-png", "-r", str(dpi), "-f", "1", "-l", "1", "-singlefile", str(pdf_path), str(prefix)])
        if rc == 0 and out_png.exists():
            return True
    return False


def make_compact_preview(src_png: Path, dst_preview: Path, max_side: int = 1600, max_bytes: int = 450_000) -> Optional[Path]:
    """Create <=1600px, <=450KB optional preview image in /app/work/preview_inspect.png."""
    if Image is None or not src_png.exists():
        return None
    dst_preview.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src_png) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        if max(w, h) > max_side:
            scale = max_side / float(max(w, h))
            rgb = rgb.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        rgb.save(dst_preview, format="PNG", optimize=True)
        # If still > max_bytes, step down resolution cleanly to stay under 450KB
        for factor in (0.8, 0.65, 0.5):
            if dst_preview.stat().st_size <= max_bytes:
                break
            nw, nh = max(200, int(rgb.width * factor)), max(200, int(rgb.height * factor))
            rgb.resize((nw, nh), Image.Resampling.LANCZOS).save(dst_preview, format="PNG", optimize=True)
    return dst_preview
