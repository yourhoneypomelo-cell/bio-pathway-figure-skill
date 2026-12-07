import html
import io
import json
from math import hypot, isfinite
from pathlib import Path
import re
from re import search, sub

FONT_SANS = "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', 'Noto Sans CJK SC', 'Source Han Sans SC', 'Noto Sans SC', 'WenQuanYi Zen Hei', 'WenQuanYi Micro Hei', 'Microsoft YaHei', SimHei, sans-serif"
_H = ["#" + c for c in "FFFFFF 0F172A 64748B F8FAFC F1F5F9 EEF2FF FEF3C7 1E293B B91C1C 0F766E 334155 475569 0369A1 7C3AED C2410C 0072B2 E69F00 009E73 D55E00 CC79A7 56B4E9 F0E442 000000".split()]
PALETTE = dict(zip("bg ink muted extracellular cytosol nucleus mito activation inhibition catalysis conversion binding translocation recruitment cleavage".split(), _H[:15]), okabe_ito=_H[15:])
_RDBU = "2166AC 4393C3 92C5DE D1E5F0 F7F7F7 FDDBC7 F4A582 D6604D B2182B".split()
_CHEM = (
    (r"\b(?:H2O2?|CO2|O2|NH4|HCO3|CoQ10(?:H2)?|FADH2|IP3|PIP[23]|log2FC)(?!\w)", lambda m: sub(r"\d+", r"_{\g<0>}", m[0])),
    (r"\b([A-Z][a-z])([23][+-])(?![\w+-])", r"\1^{\2}"),
    (r"(\}|\b[A-Z]\w{0,9})([+-]/[+-]|[+-]{1,2})(?![\w+-])", r"\1^{\2}"),
)
_MKS = """act 9 M0,1L9,5 0,9Z" fill="#1E293B" stroke="none
inh 5 M5,1V9" stroke="#B91C1C" stroke-width="2.4
cat 5 3.6" fill="#FFF" stroke="#0F766E
conv 8 M1,2L9,5 1,8
rev-s 2 M9,3L1,5 6,1
rev-e 8 M1,7L9,5 4,9
bind 5 3.4" fill="#475569" stroke="none
rec 8 M1,2L5,5 1,8M5,2L9,5 5,8" stroke="#7C3AED
trans 8 M0,1L9,5 0,9 2,5Z" fill="#0369A1" stroke="none
cleave 5 M2,2L8,8M8,2L2,8" stroke="#C2410C"""
_MC = [0]


def esc(s):
    return html.escape("" if s is None else str(s), True)


def rdbu_r(v, vlim=3.5):
    try:
        if type(v).__name__[:4] == "bool" or not isfinite(x := float(v)):
            raise ValueError
    except Exception:
        return "url(#pat-na-hatch)"
    i = min(7, int(p := (max(-1, min(1, x / (abs(vlim) or 1))) + 1) * 4))
    return "#" + "".join(f"{round(a + (b - a) * (p - i)):02X}" for a, b in zip(*map(bytes.fromhex, _RDBU[i : i + 2])))


def text_on(bg_hex):
    m = re.fullmatch(r"(?i)#?([\da-f]{3}|[\da-f]{6})", str(bg_hex).strip())
    s = m and (m[1] if len(m[1]) == 6 else "".join(c * 2 for c in m[1]))
    return "#FFFFFF" if s and sum(w * (v / 3294.6 if v <= 10.02 else ((v + 14.025) / 269.025) ** 2.4) for w, v in zip((.2126, .7152, .0722), bytes.fromhex(s))) <= .2 else "#0F172A"


def _fmt(raw, fs=11, chem=False):
    bs = f'font-size="{max(8.5, fs * .76):.1f}" baseline-shift='
    st = dict(i='font-style="italic"', b='font-weight="700"', sub=bs + '"sub"', sup=bs + '"super"')
    st |= {"em": st["i"], "strong": st["b"], "_": st["sub"], "^": st["sup"]}
    d, out = 0, []
    for k, t in enumerate(re.split(r"(?i)(</?(?:tspan(?:\s[^<>]*)?|i|em|b|strong|sub|sup)/?>)", raw)):
        if k % 2:
            if (tg := t.strip("</>").split()[0].lower()) != "tspan":
                cl, sc = t[1] == "/", t[-2:] == "/>"
                d = max(0, d + (not sc) * (1 - 2 * cl) * (tg[:2] == "su"))
                t = "" if sc else ("</tspan>" if cl else f"<tspan {st[tg]}>")
        elif chem and not d:
            for p, r in _CHEM:
                t = sub(p, r, t)
            t = sub(r"&(?!#?\w+;)", "&amp;", t).replace("<", "&lt;").replace(">", "&gt;")
            t = sub(r"([_^])\{([^}]+)\}", lambda x: f"<tspan {st[x[1]]}>{x[2]}</tspan>", t)
        else:
            t = sub(r"&(?!#?\w+;)", "&amp;", t).replace("<", "&lt;").replace(">", "&gt;")
        out.append(sub(r"&amp;(lt|gt);", r"&\1;", t) if k % 2 == 0 else t)
    return "".join(out)


def fmt_chem(s, fs=11):
    return _fmt(sub(r"(?<![\w*])\*([A-Za-z][\w-]{0,18})\*(?![\w*])", r"<i>\1</i>", "" if s is None else str(s)), fs, True)


def _dedup_defs(xml):
    m = search(r"(?is)(<defs\b[^>]*>)(.*?)(</defs>)", str(xml or ""))
    if not m:
        return xml
    items = [t[0] for t in re.finditer(r"(?is)<!--.*?-->|<([A-Za-z_][\w:.-]*)\b[^>]*?(?:/>|>.*?</\1>)", m[2])]
    if not items:
        return xml
    last = {}
    ids = []
    for i, it in enumerate(items):
        im = search(r'^<[A-Za-z_][\w:.-]*\b[^>]*?(?<![\w-])id=["\']([^"\']+)', it)
        eid = im[1] if im else None
        ids.append(eid)
        if eid:
            last[eid] = i
    kept = [it for i, (it, eid) in enumerate(zip(items, ids)) if eid is None or last[eid] == i]
    return xml[: m.start()] + m[1] + "".join(kept) + m[3] + xml[m.end() :]


def _fix_style_fonts(body):
    cjk = "'Noto Sans CJK SC', 'Source Han Sans SC', 'WenQuanYi Zen Hei', 'Microsoft YaHei', sans-serif"
    def _ff(m):
        val = m[2].strip()
        if search(r"Noto Sans CJK|WenQuanYi|Source Han", val, re.I):
            return m[0]
        val = sub(r"(?i),?\s*sans-serif\s*$", "", val).rstrip(", ")
        return f"{m[1]}{val}, {cjk}" if val else f"{m[1]}{FONT_SANS}"
    return sub(r"(?is)(<style\b[^>]*>)(.*?)(</style>)", lambda s: s[1] + sub(r"(font-family\s*:\s*)([^;\"}\n]+)", _ff, s[2]) + s[3], body)


def defs_bundle(vlim=None, extra=""):
    ms = "".join(f'<marker id="mk-{i}" markerWidth="10" markerHeight="10" refX="{rx}" refY="5" orient="auto" markerUnits="userSpaceOnUse" fill="none" stroke="#334155" stroke-width="1.7" stroke-linecap="round">' + (f'<path d="{b}"/>' if b[0] == "M" else f'<circle cx="5" cy="5" r="{b}"/>') + "</marker>" for i, rx, b in (r.split(" ", 2) for r in _MKS.splitlines()))
    gs = "".join(f'<linearGradient id="grad-{g}"' + ("" if g == "rdbu" else ' x2="0" y2="1"') + ">" + "".join(f'<stop offset="{i / (len(cs) - 1):g}" stop-color="#{c}"/>' for i, c in enumerate(cs)) + "</linearGradient>" for g, cs in (("rdbu", _RDBU), ("nuc", ("F5F7FF", "E0E7FF")), ("mito", ("FFFBEB", "FDE68A"))))
    return _dedup_defs(f'<defs>{ms}<pattern id="pat-na-hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="8" fill="#F1F5F9"/><path d="M0,4H8" stroke="#CBD5E1" stroke-width="2"/></pattern>{gs}{extra}</defs>')


def bilayer_svg(x, y, length, orient="h", h=20, label="", sr=""):
    v, t = (orient or "h")[0] in "vV", max(10, h)
    n, r = max(1, int(length // (p := .45 * t))), p / 3
    xs = [(length - n * p + p) / 2 + i * p for i in range(n)]
    a = f"a{r:.1f},{r:.1f} 0 1,0 "
    core = f'<rect x="0" y="{0.19*t:.1f}" width="{length:g}" height="{0.62*t:.1f}" fill="#FEF3C7" fill-opacity="0.35" stroke="none"/>'
    ts = "".join(f"M{c+s:.1f},{u*t:.1f}V{w*t:.1f}" for c in xs for u, w in ((.33, .47), (.67, .53)) for s in (-r / 3, r / 3))
    hs = "".join(f"M{c-r:.1f},{cy*t:.1f}{a}{2*r:.1f},0{a}{-2*r:.1f},0" for c in xs for cy in (.19, .81))
    lx, ly = x + (t if v else length) / 2, y + (length if v else t) / 2 + 3
    plain = sub(r"<[^>]+>", "", str(label)) if label else ""
    hw = max(34, sum(10.5 if ord(ch) > 255 else 6.0 for ch in plain) + 12) if plain else 0
    lbl = f'<g data-halo="1"><rect x="{lx - hw / 2:.1f}" y="{ly - 10.5:.1f}" width="{hw:.1f}" height="14" rx="3" fill="#FFF" fill-opacity="0.93"/><text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="10" font-weight="600" fill="#78350F">{fmt_chem(label, 10)}</text></g>' if label else ""
    return f'<g data-membrane="1" data-membrane-orient="{"vh"[not v]}"' + (f' data-source-ref="{esc(sr)}"' if sr else "") + f'><g transform="translate({x + v * t:g},{y:g}){" rotate(90)" * v}" stroke-width=".9">{core}<path d="{ts}" fill="none" stroke="#D97706"/><path d="{hs}" fill="#F59E0B" stroke="#B45309"/></g>{lbl}</g>'


def dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=5, curve=0, shape0="rect", shape1="rect"):
    d = hypot(x1 - x0, y1 - y0) or 1
    cx, cy = (x0 + x1) / 2 - (y1 - y0) / d * curve, (y0 + y1) / 2 + (x1 - x0) / d * curve
    def _c(x, y, w, h, sh):
        r = hypot(cx - x, cy - y) or 1
        u, v, hw, hh, e = (cx - x) / r, (cy - y) / r, w / 2 or 1, h / 2 or 1, 1e-9
        c = min(12, w * .16, h * .42) if (s := str(sh).lower()) == "hex" else 0
        t = 1 / (hypot(u / hw, v / hh) or e) if s == "ellipse" else min(hh / (abs(v) or e), hh * hw / (hh * abs(u) + c * abs(v) or e))
        return x + u * (t + pad), y + v * (t + pad)
    sx, sy, ex, ey = *_c(x0, y0, w0, h0, shape0), *_c(x1, y1, w1, h1, shape1)
    mx, my = ((sx + 2 * cx + ex) / 4, (sy + 2 * cy + ey) / 4) if curve else ((sx + ex) / 2, (sy + ey) / 2)
    return dict(zip("sx sy ex ey mx my".split(), [round(v, 2) for v in (sx, sy, ex, ey, mx, my)]), d=f"M{sx:.1f},{sy:.1f}" + (f"Q{cx:.1f},{cy:.1f} " if curve else "L") + f"{ex:.1f},{ey:.1f}")


def _embed(raw, x, y, w, h, prefix, kind, fix_font=False):
    _MC[0] += 1
    if not (sm := search(r"(?is)<svg\b([^>]*)>(.*)</svg>", raw)):
        return ""
    hd, cp = sm[1], sub(r"\W+", "_", prefix or kind)
    vb = m[1] if (m := search(r'(?i)viewBox=["\']([^"\']+)', hd)) else "0 0 " + " ".join(m[1] if (m := search(rf'(?i)(?<![\w-]){a}=["\']([\d.]+)', hd)) else f"{fb:g}" for a, fb in (("width", w), ("height", h)))
    p, s = f"{kind}_{cp}_{_MC[0]}_", sub(r"(?is)<metadata.*?</metadata>", "", sm[2])
    im = {o: f"{p}{o}" for o in re.findall(r'(?<![\w-])id=["\']([^"\']+)', s)}
    def _rid(m):
        return m[1] + im.get(m[2], m[2])
    s = sub(r'((?<![\w-])id=["\']|\b(?:xlink:)?href=["\']#|url\(["\']?#)([^)"\']+)', _rid, s)
    s = sub(r"(font-family\s*:\s*)[^;\"}\n]+", r"\1" + FONT_SANS, s) if fix_font else s
    s = sub(r"(?is)<style[^>]*>(.*?)</style>", lambda m: "<style>" + sub(r"([^}{]+)(\{[^{}]*\})", lambda r: r[0] if "@" in r[1] else ",".join(f"#{p}r {q}" for u in sub(r"(#)([\w-]+)", _rid, r[1]).split(",") if (q := u.strip())) + r[2], m[1]) + "</style>", s)
    return f'<svg id="{p}r" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" viewBox="{esc(vb)}" preserveAspectRatio="xMidYMid meet">{s}</svg>'


def embed_mpl(fig, x, y, w, h, prefix="mpl", lang="auto"):
    from matplotlib import rc_context, text
    zh = "zh" in lang.lower() or lang == "auto" and any(ord(c) > 11903 for t in fig.findobj(text.Text) for c in t.get_text())
    nf = FONT_SANS.replace("'", "").split(", ")[:-1]
    with rc_context({"svg.fonttype": "none", "axes.unicode_minus": False, "font.family": "sans-serif", "font.sans-serif": nf[4:] + nf[:4] if zh else nf}):
        fig.savefig(buf := io.BytesIO(), format="svg", bbox_inches="tight", facecolor="none")
    return _embed(buf.getvalue().decode(), x, y, w, h, prefix, "m", True)


def embed_svg(svg_source, x, y, w, h, prefix="emb"):
    p = "<" not in (s := str(svg_source or "")) and Path(s)
    return _embed(p.read_text("utf8") if p and p.is_file() else s, x, y, w, h, prefix, "e")


def wrap_svg(w, h, body, defs=None, meta=None, case_id="", title="", subtitle="", lang="auto", default_source_ref="", quant_label=None, quant_vlim=None):
    at = "".join(f' data-{k.replace("_", "-")}="{esc(v)}"' for k, v in locals().items() if k not in "w h body defs meta".split() and v not in (None, ""))
    ms = f'\n<metadata id="bio-meta">{esc(json.dumps(meta, ensure_ascii=False))}</metadata>' if meta is not None else ""
    df = defs_bundle(quant_vlim) if defs is None else _dedup_defs(defs)
    bd = sub(r'(?is)(data-label=")([^"]*)(")', lambda m: m[1] + sub(r"(?i)(?:&lt;|<)/?(?:i|em|b|strong|sub|sup)(?:&gt;|>)", "", m[2]) + m[3], str(body or ""))
    bd = _fix_style_fonts(sub(r"(?is)(<text\b[^>]*?(?<!/)>)(.*?)(</text>)", lambda m: m[1] + _fmt(m[2]) + m[3], bd))
    bg = "" if search(r'(?<![\w-])id=["\']canvas-bg["\']', bd) else '<rect id="canvas-bg" width="100%" height="100%" fill="#FFFFFF"/>\n'
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w:g}" height="{h:g}" viewBox="0 0 {w:g} {h:g}" font-family="{FONT_SANS}"{at}>{ms}\n{df}\n{bg}{bd}\n</svg>\n'
