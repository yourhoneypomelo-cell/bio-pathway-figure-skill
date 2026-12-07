"""Stateless publication SVG boilerplate and biological motif helpers."""

import html
import io
import json
from math import cos, hypot, isfinite, radians, sin
from pathlib import Path
import re
from re import search, sub

FONT_SANS = (
    "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', "
    "'Noto Sans CJK SC', 'Source Han Sans SC', 'Noto Sans SC', "
    "'WenQuanYi Zen Hei', 'WenQuanYi Micro Hei', 'Microsoft YaHei', SimHei, sans-serif"
)

PALETTE = {
    "bg": "#FFFFFF",
    "ink": "#0F172A",
    "muted": "#64748B",
    "extracellular": "#F8FAFC",
    "cytosol": "#F4F7FA",
    "nucleus": "#EEF2FF",
    "mito": "#FFFBEB",
    "er": "#F1F5F9",
    "golgi": "#F0FDF4",
    "activation": "#1E293B",
    "inhibition": "#B91C1C",
    "catalysis": "#0F766E",
    "conversion": "#334155",
    "reversible": "#334155",
    "binding": "#475569",
    "recruitment": "#7C3AED",
    "translocation": "#0369A1",
    "cleavage": "#C2410C",
    "unspecified": "#475569",
    "okabe_ito": [
        "#0072B2", "#E69F00", "#009E73", "#D55E00",
        "#CC79A7", "#56B4E9", "#F0E442", "#000000",
    ],
}

_RDBU = [
    "2166AC", "4393C3", "92C5DE", "D1E5F0", "F7F7F7",
    "FDDBC7", "F4A582", "D6604D", "B2182B",
]

_CHEM = (
    (r"\b(PP?)_i\b", r"\1_{i}"),
    (
        r"\b(?:H2O2?|CO2|O2|NH4|HCO3|CoQ10(?:H2)?|FADH2|IP3|PIP[23]|log2FC)(?!\w)",
        lambda m: sub(r"\d+", r"_{\g<0>}", m[0]),
    ),
    (r"\b([A-Z][a-z])([23][+-])(?![\w+-])", r"\1^{\2}"),
    (r"(\}|\b[A-Z]\w{0,9})([+-]/[+-]|[+-]{1,2})(?![\w+->])", r"\1^{\2}"),
)

# Canonical polarity specification shared 1:1 between edge_svg() and legend_svg().
# (stroke_hex, marker_start, marker_end, default_dash, en_label, zh_label)
_POL_SPEC = {
    "activation": ("#1E293B", "", "mk-act", "", "Activation", "激活"),
    "inhibition": ("#B91C1C", "", "mk-inh", "", "Inhibition", "抑制"),
    "catalysis": ("#0F766E", "", "mk-cat", "", "Catalysis", "催化"),
    "conversion": ("#334155", "", "mk-conv", "", "Conversion", "代谢转化"),
    "reversible": ("#334155", "mk-rev-s", "mk-rev-e", "", "Reversible", "可逆反应"),
    "binding": ("#475569", "", "mk-bind", "", "Binding", "结合"),
    "recruitment": ("#7C3AED", "", "mk-rec", "", "Recruitment", "招募"),
    "translocation": ("#0369A1", "", "mk-trans", "", "Translocation", "转运/易位"),
    "cleavage": ("#C2410C", "", "mk-cleave", "", "Cleavage", "剪切"),
    "unspecified": ("#475569", "mk-unspec", "mk-unspec", "6,4", "Unspecified", "方向未定"),
}

_DIR_DASH = {
    "direct": "",
    "indirect": "6,4",
    "attenuated": "6,4",
    "hypothetical": "2.6,3.4",
    "secreted": "2.4,3.2",
}

_DIR_LABEL = {
    "direct": ("Direct", "直接作用"),
    "indirect": ("Indirect", "间接作用"),
    "attenuated": ("Attenuated", "减弱信号"),
    "hypothetical": ("Hypothetical", "推测/假设"),
    "secreted": ("Secreted / paracrine", "分泌/旁分泌"),
}

_COMP_STYLE = {
    "extracellular": ("#F8FAFC", "#CBD5E1"),
    "cytosol": ("#F4F7FA", "#94A3B8"),
    "nucleus": ("#EEF2FF", "#6366F1"),
    "mito": ("#FFFBEB", "#D97706"),
    "er": ("#F1F5F9", "#94A3B8"),
    "golgi": ("#F0FDF4", "#16A34A"),
    "tumor": ("#FEF2F2", "#DC2626"),
    "tcell": ("#F4F7FA", "#64748B"),
    "treg": ("#F5F3FF", "#7C3AED"),
}

_KIND_STROKE = {
    "protein": "#334155",
    "kinase": "#1D4ED8",
    "phosphatase": "#0369A1",
    "enzyme": "#0F766E",
    "tf": "#4F46E5",
    "gene": "#4338CA",
    "complex": "#475569",
    "metabolite": "#9A3412",
    "cytokine": "#B45309",
    "drug": "#B45309",
    "receptor": "#0369A1",
    "transporter": "#0369A1",
    "channel": "#0369A1",
    "outcome": "#0F766E",
    "process": "#334155",
}

_MKS = (
    ("act", 9, '<path d="M0,1L9,5 0,9Z" fill="#1E293B" stroke="none"/>'),
    ("inh", 5, '<path d="M5,1V9" stroke="#B91C1C" stroke-width="2.4"/>'),
    ("cat", 5, '<circle cx="5" cy="5" r="3.6" fill="#FFF" stroke="#0F766E"/>'),
    ("conv", 8, '<path d="M1,2L9,5 1,8"/>'),
    ("rev-s", 2, '<path d="M9,3L1,5 6,1"/>'),
    ("rev-e", 8, '<path d="M1,7L9,5 4,9"/>'),
    ("bind", 5, '<path d="M0,5L5,1 10,5 5,9Z" fill="#475569" stroke="none"/>'),
    ("rec", 8, '<path d="M1,2L5,5 1,8M5,2L9,5 5,8" stroke="#7C3AED"/>'),
    ("trans", 8, '<path d="M0,1L9,5 0,9 2,5Z" fill="#0369A1" stroke="none"/>'),
    ("cleave", 5, '<path d="M2,2L8,8M8,2L2,8" stroke="#C2410C"/>'),
    ("unspec", 5, '<circle cx="5" cy="5" r="3.2" fill="#FFF" stroke="#475569" stroke-width="1.6"/>'),
)

_MC = [0]
_MEM_C = [0]


def _safe_flt(v):
    if v is None or type(v).__name__[:4] == "bool" or str(v).strip() == "":
        return None
    try:
        x = float(v)
        return x if isfinite(x) else None
    except Exception:
        return None


def esc(s):
    return html.escape("" if s is None else str(s), True)


def _plain(s):
    t = sub(r"(?is)(?:&lt;|<)/?(?:tspan(?:\s[^<>]*)?|i|em|b|strong|sub|sup)(?:&gt;|>)", "", "" if s is None else str(s))
    return sub(r"(?<![\w*])\*([A-Za-z][\w-]{0,18})\*(?![\w*])", r"\1", html.unescape(t))


def text_w(s, fs=10.0):
    """Estimate rendered text width in SVG px with CJK-aware glyph widths."""
    plain = _plain(s)
    if not plain:
        return 0.0
    total = 0.0
    for ch in plain:
        o = ord(ch)
        if o > 0x2E7F:
            total += 1.02
        elif ch in "ilI1.,:;|!'`·()[]/- ":
            total += 0.33
        elif ch in "MWmw@#%&":
            total += 0.78
        elif "A" <= ch <= "Z":
            total += 0.64
        else:
            total += 0.50
    return total * float(fs)


def rdbu_r(v, vlim=3.5):
    try:
        if type(v).__name__[:4] == "bool" or not isfinite(x := float(v)):
            raise ValueError
    except Exception:
        return "url(#pat-na-hatch)"
    lim = abs(float(vlim)) or 1.0
    p = (max(-1.0, min(1.0, x / lim)) + 1.0) * 4.0
    i = min(7, int(p))
    c0, c1 = bytes.fromhex(_RDBU[i]), bytes.fromhex(_RDBU[i + 1])
    return "#" + "".join(f"{round(a + (b - a) * (p - i)):02X}" for a, b in zip(c0, c1))


def text_on(bg_hex):
    m = re.fullmatch(r"(?i)#?([\da-f]{3}|[\da-f]{6})", str(bg_hex or "").strip())
    if not m:
        return "#0F172A"
    s = m[1] if len(m[1]) == 6 else "".join(c * 2 for c in m[1])
    lum = sum(
        w * (v / 3294.6 if v <= 10.02 else ((v + 14.025) / 269.025) ** 2.4)
        for w, v in zip((0.2126, 0.7152, 0.0722), bytes.fromhex(s))
    )
    return "#FFFFFF" if lum <= 0.2 else "#0F172A"


def _fmt(raw, fs=11.0, chem=False):
    bs = f'font-size="{max(9.2, float(fs) * 0.78):.1f}" baseline-shift='
    st = {
        "i": 'font-style="italic"',
        "b": 'font-weight="700"',
        "sub": bs + '"sub"',
        "sup": bs + '"super"',
    }
    st["em"], st["strong"], st["_"], st["^"] = st["i"], st["b"], st["sub"], st["sup"]
    depth, out = 0, []
    parts = re.split(r"(?i)(</?(?:tspan(?:\s[^<>]*)?|i|em|b|strong|sub|sup)/?>)", raw)
    for k, tok in enumerate(parts):
        if k % 2:
            tg = tok.strip("</>").split()[0].lower()
            if tg != "tspan":
                cl, sc = tok[1] == "/", tok[-2:] == "/>"
                depth = max(0, depth + (not sc) * (1 - 2 * cl) * (tg[:2] == "su"))
                tok = "" if sc else ("</tspan>" if cl else f"<tspan {st[tg]}>")
        elif chem and not depth:
            for pat, rep in _CHEM:
                tok = sub(pat, rep, tok)
            tok = sub(r"&(?!#?\w+;)", "&amp;", tok).replace("<", "&lt;").replace(">", "&gt;")
            tok = sub(r"([_^])\{([^}]+)\}", lambda x: f"<tspan {st[x[1]]}>{x[2]}</tspan>", tok)
        else:
            tok = sub(r"&(?!#?\w+;)", "&amp;", tok).replace("<", "&lt;").replace(">", "&gt;")
        out.append(sub(r"&amp;(lt|gt);", r"&\1;", tok) if k % 2 == 0 else tok)
    return "".join(out)


def fmt_chem(s, fs=11.0):
    raw = "" if s is None else str(s)
    return _fmt(sub(r"(?<![\w*])\*([A-Za-z][\w-]{0,18})\*(?![\w*])", r"<i>\1</i>", raw), fs, True)


def _dedup_defs(xml):
    m = search(r"(?is)(<defs\b[^>]*>)(.*?)(</defs>)", str(xml or ""))
    if not m:
        return xml
    items = [t[0] for t in re.finditer(r"(?is)<!--.*?-->|<([A-Za-z_][\w:.-]*)\b[^>]*?(?:/>|>.*?</\1>)", m[2])]
    if not items:
        return xml
    last, ids = {}, []
    for i, it in enumerate(items):
        im = search(r'^<[A-Za-z_][\w:.-]*\b[^>]*?(?<![\w-])id=["\']([^"\']+)', it)
        eid = im[1] if im else None
        ids.append(eid)
        if eid:
            last[eid] = i
    kept = [it for i, (it, eid) in enumerate(zip(items, ids)) if eid is None or last[eid] == i]
    return xml[: m.start()] + m[1] + "".join(kept) + m[3] + xml[m.end() :]


def _dedup_body_ids(body, seed_ids=()):
    """Keep first occurrence of each XML id; suffix subsequent duplicates __2, __3."""
    used = set(seed_ids)

    def _repl(m):
        prefix, val, quote = m[1], m[2], m[3]
        if val not in used:
            used.add(val)
            return m[0]
        idx = 2
        while f"{val}__{idx}" in used:
            idx += 1
        nv = f"{val}__{idx}"
        used.add(nv)
        return f"{prefix}{nv}{quote}"

    return sub(r'((?<![\w-])id=(["\']))([^"\']+)(\2)', lambda m: _repl((m[0], m[1], m[3], m[2])), body)


def _fix_zero_halos(body):
    """Repair degenerate 0x0 <rect> halos inside <g data-halo='1'> using sibling <text>."""

    def _fix_g(m):
        g_open, inner, g_close = m[1], m[2], m[3]
        rm = search(r"(?is)<rect\b([^>]*?)(?:/>|>\s*</rect>)", inner)
        if not rm:
            return m[0]
        rattr = rm[1]
        wm = search(r'(?<![\w-])width=["\']([\d.eE+-]+)', rattr)
        hm = search(r'(?<![\w-])height=["\']([\d.eE+-]+)', rattr)
        rw = float(wm[1]) if wm else 0.0
        rh = float(hm[1]) if hm else 0.0
        if rw > 0.5 and rh > 0.5:
            return m[0]
        tm = search(r"(?is)<text\b([^>]*)>(.*?)</text>", inner)
        if not tm:
            return g_open + inner[: rm.start()] + inner[rm.end() :] + g_close
        tattr, ttxt = tm[1], tm[2]
        xm = search(r'(?<![\w-])x=["\']([\d.eE+-]+)', tattr)
        ym = search(r'(?<![\w-])y=["\']([\d.eE+-]+)', tattr)
        fm = search(r'(?<![\w-])font-size=["\']([\d.eE+-]+)', tattr)
        am = search(r'(?<![\w-])text-anchor=["\'](\w+)', tattr)
        if not (xm and ym):
            return g_open + inner[: rm.start()] + inner[rm.end() :] + g_close
        tx, ty = float(xm[1]), float(ym[1])
        tfs = float(fm[1]) if fm else 9.5
        anc = (am[1] if am else "start").lower()
        nw = max(14.0, text_w(ttxt, tfs) + 8.0)
        nh = max(11.0, tfs + 4.0)
        rx = tx - nw / 2 if anc == "middle" else (tx - nw + 4.0 if anc == "end" else tx - 4.0)
        ry = ty - tfs * 0.86 - 1.5
        rep = f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="2.5" fill="#FFFFFF" fill-opacity="0.93"/>'
        return g_open + inner[: rm.start()] + rep + inner[rm.end() :] + g_close

    return sub(r'(?is)(<g\b[^>]*data-halo=["\']1["\'][^>]*>)(.*?)(</g>)', _fix_g, body)


def _fix_style_fonts(body):
    cjk = "'Noto Sans CJK SC', 'Source Han Sans SC', 'WenQuanYi Zen Hei', 'Microsoft YaHei', sans-serif"

    def _ff(m):
        val = m[2].strip()
        if search(r"Noto Sans CJK|WenQuanYi|Source Han", val, re.I):
            return m[0]
        val = sub(r"(?i),?\s*sans-serif\s*$", "", val).rstrip(", ")
        return f"{m[1]}{val}, {cjk}" if val else f"{m[1]}{FONT_SANS}"

    return sub(
        r"(?is)(<style\b[^>]*>)(.*?)(</style>)",
        lambda s: s[1] + sub(r"(font-family\s*:\s*)([^;}\n]+)", _ff, s[2]) + s[3],
        body,
    )


def defs_bundle(vlim=None, extra=""):
    ms = "".join(
        f'<marker id="mk-{mid}" markerWidth="10" markerHeight="10" refX="{rx}" refY="5" '
        f'orient="auto" markerUnits="userSpaceOnUse" fill="none" stroke="#334155" '
        f'stroke-width="1.7" stroke-linecap="round">{shape}</marker>'
        for mid, rx, shape in _MKS
    )
    grads = (
        ("rdbu", _RDBU, ""),
        ("nuc", ("F5F7FF", "E0E7FF"), ' x2="0" y2="1"'),
        ("mito", ("FFFBEB", "FDE68A"), ' x2="0" y2="1"'),
        ("er", ("F8FAFC", "E2E8F0"), ' x2="0" y2="1"'),
    )
    gs = "".join(
        f'<linearGradient id="grad-{g}"{orient}>'
        + "".join(f'<stop offset="{i / (len(cs) - 1):g}" stop-color="#{c}"/>' for i, c in enumerate(cs))
        + "</linearGradient>"
        for g, cs, orient in grads
    )
    pat = (
        '<pattern id="pat-na-hatch" width="8" height="8" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(45)">'
        '<rect width="8" height="8" fill="#F1F5F9"/>'
        '<path d="M0,4H8" stroke="#CBD5E1" stroke-width="2"/>'
        "</pattern>"
    )
    return _dedup_defs(f"<defs>{ms}{pat}{gs}{extra}</defs>")


def edge_label(x, y, txt, fs=10.2, color="#334155", bg="#FFFFFF", alpha=0.94, anchor="middle", pad_x=4.5, pad_y=2.2, fw="500"):
    """Emit crisp text on a CJK-aware rounded white halo rectangle."""
    if txt is None or str(txt).strip() == "":
        return ""
    s = str(txt)
    fs_f = float(fs)
    hw = max(14.0, text_w(s, fs_f) + 2.0 * pad_x)
    hh = max(11.0, fs_f * 1.18 + 2.0 * pad_y)
    anc = (anchor or "middle").lower()
    rx = x - hw / 2.0 if anc == "middle" else (x - hw + pad_x if anc == "end" else x - pad_x)
    ry = y - fs_f * 0.88 - pad_y * 0.8
    return (
        f'<g data-halo="1">'
        f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{hw:.1f}" height="{hh:.1f}" rx="2.8" '
        f'fill="{esc(bg)}" fill-opacity="{alpha:g}"/>'
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anc}" font-size="{fs_f:g}" '
        f'font-weight="{fw}" fill="{esc(color)}">{fmt_chem(s, fs_f)}</text></g>'
    )


def header_svg(title, subtitle="", x=28, y=34, title_fs=19.5, sub_fs=11.0):
    parts = [
        f'<text id="fig-title" x="{x:g}" y="{y:g}" font-size="{title_fs:g}" '
        f'font-weight="700" fill="#0F172A">{fmt_chem(title, title_fs)}</text>'
    ]
    if subtitle:
        parts.append(
            f'<text id="fig-subtitle" x="{x:g}" y="{y + sub_fs * 1.7:.1f}" '
            f'font-size="{sub_fs:g}" fill="#475569">{fmt_chem(subtitle, sub_fs)}</text>'
        )
    return f'<g id="fig-header">{"".join(parts)}</g>'


def panel_svg(x, y, w, h, letter="", title="", subtitle="", rx=12, fill="#FFFFFF", stroke="#CBD5E1", badge_fill="#0F172A"):
    parts = [
        f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx:g}" '
        f'fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.15"/>'
    ]
    tx = x + 16
    if letter:
        cx, cy = x + 23, y + 22
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="10.5" fill="{esc(badge_fill)}"/>'
            f'<text x="{cx:.1f}" y="{cy + 4.1:.1f}" text-anchor="middle" '
            f'font-size="11.5" font-weight="700" fill="#FFFFFF">{esc(letter)}</text>'
        )
        tx = x + 41
    if title:
        parts.append(
            f'<text x="{tx:.1f}" y="{y + 26.2:.1f}" font-size="13" font-weight="700" '
            f'fill="#0F172A">{fmt_chem(title, 13)}</text>'
        )
    if subtitle:
        parts.append(
            f'<text x="{tx:.1f}" y="{y + 41.5:.1f}" font-size="9.8" '
            f'fill="#64748B">{fmt_chem(subtitle, 9.8)}</text>'
        )
    pid = f' id="panel-{sub(r"[^A-Za-z0-9_-]+", "", str(letter or "card")).lower()}"' if letter else ""
    return f"<g{pid}>{''.join(parts)}</g>"


def comp_svg(cid, x, y, w, h, label="", kind="cytosol", fill=None, stroke=None, rx=12, label_pos="tl", dashed=False, sr=""):
    df, ds = _COMP_STYLE.get(str(kind or "cytosol").lower(), ("#F4F7FA", "#94A3B8"))
    fl, sk = fill or df, stroke or ds
    da = ' stroke-dasharray="6,4"' if dashed else ""
    sra = f' data-source-ref="{esc(sr)}"' if sr else ""
    lp = (label_pos or "tl").lower()
    if lp == "tc":
        lx, ly, anc = x + w / 2.0, y + 19, "middle"
    elif lp == "tr":
        lx, ly, anc = x + w - 12, y + 19, "end"
    elif lp == "bl":
        lx, ly, anc = x + 12, y + h - 10, "start"
    elif lp == "br":
        lx, ly, anc = x + w - 12, y + h - 10, "end"
    else:
        lx, ly, anc = x + 12, y + 19, "start"
    lbl = (
        f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anc}" font-size="11.2" '
        f'font-weight="700" fill="{esc(sk if sk not in ("#CBD5E1", "#94A3B8") else "#334155")}">'
        f"{fmt_chem(label, 11.2)}</text>"
        if label
        else ""
    )
    pl = esc(_plain(label or cid))
    return (
        f'<g id="comp-{esc(cid)}" data-compartment-id="{esc(cid)}" data-kind="{esc(kind)}" '
        f'data-label="{pl}"{sra}>'
        f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx:g}" '
        f'fill="{esc(fl)}" stroke="{esc(sk)}" stroke-width="1.35"{da}/>{lbl}</g>'
    )


def mito_svg(x, y, w, h, cid="mito", label="Mitochondrion", sr="", label_pos="bl"):
    """Double-membrane mitochondrion with warm amber gradient and wavy cristae."""
    rx = min(28.0, h * 0.28, w * 0.14)
    inset = 5.5
    cy_bot = y + h - 22.0
    n_waves = max(3, int(w // 68))
    wx0, wx1 = x + 18.0, x + w - 18.0
    step = (wx1 - wx0) / n_waves
    amp = min(9.0, max(4.5, h * 0.045))
    d1 = [f"M{wx0:.1f},{cy_bot:.1f}"]
    d2 = [f"M{wx0:.1f},{cy_bot - amp * 2.1:.1f}"]
    for i in range(n_waves):
        mx = wx0 + (i + 0.5) * step
        ex = wx0 + (i + 1.0) * step
        sgn = -1.0 if i % 2 == 0 else 1.0
        d1.append(f"Q{mx:.1f},{cy_bot + sgn * amp:.1f} {ex:.1f},{cy_bot:.1f}")
        d2.append(f"Q{mx:.1f},{cy_bot - amp * 2.1 - sgn * amp:.1f} {ex:.1f},{cy_bot - amp * 2.1:.1f}")
    lp = (label_pos or "bl").lower()
    ly = y + 20.0 if lp.startswith("t") else y + h - 8.5
    lx = (x + w / 2.0) if lp.endswith("c") else ((x + w - 15.0) if lp.endswith("r") else (x + 15.0))
    anc = "middle" if lp.endswith("c") else ("end" if lp.endswith("r") else "start")
    sra = f' data-source-ref="{esc(sr)}"' if sr else ""
    lbl = (
        f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anc}" font-size="11.0" font-weight="700" '
        f'fill="#92400E">{fmt_chem(label, 11.0)}</text>'
        if label
        else ""
    )
    return (
        f'<g id="comp-{esc(cid)}" data-compartment-id="{esc(cid)}" data-kind="mito" '
        f'data-label="{esc(_plain(label or cid))}"{sra}>'
        f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx:.1f}" '
        f'fill="url(#grad-mito)" fill-opacity="0.52" stroke="#D97706" stroke-width="1.8"/>'
        f'<rect x="{x + inset:.1f}" y="{y + inset:.1f}" width="{max(10, w - 2 * inset):.1f}" '
        f'height="{max(10, h - 2 * inset):.1f}" rx="{max(4, rx - inset):.1f}" '
        f'fill="none" stroke="#F59E0B" stroke-width="1.0" stroke-opacity="0.72"/>'
        f'<path d="{"".join(d1)}" fill="none" stroke="#F59E0B" stroke-width="1.15" stroke-opacity="0.58"/>'
        f'<path d="{"".join(d2)}" fill="none" stroke="#F59E0B" stroke-width="1.0" stroke-opacity="0.40"/>'
        f"{lbl}</g>"
    )


def nucleus_svg(x, y, w, h, cid="nucleus", label="Nucleus", shape="rect", sr="", label_pos="tl"):
    """Double dashed nuclear envelope (rounded rectangle or ellipse)."""
    sra = f' data-source-ref="{esc(sr)}"' if sr else ""
    if str(shape).lower() == "ellipse":
        cx, cy, rx, ry = x + w / 2.0, y + h / 2.0, w / 2.0, h / 2.0
        env = (
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
            f'fill="url(#grad-nuc)" fill-opacity="0.62" stroke="#6366F1" stroke-width="1.5" stroke-dasharray="7,4"/>'
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{max(4, rx - 4.5):.1f}" ry="{max(4, ry - 4.5):.1f}" '
            f'fill="none" stroke="#818CF8" stroke-width="0.9" stroke-dasharray="5,5"/>'
        )
        lx, ly, anc = cx, (y + 20.0 if (label_pos or "tl").startswith("t") else y + h - 10.0), "middle"
    else:
        rx = min(20.0, h * 0.22, w * 0.12)
        env = (
            f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx:.1f}" '
            f'fill="url(#grad-nuc)" fill-opacity="0.60" stroke="#6366F1" stroke-width="1.5" stroke-dasharray="7,4"/>'
            f'<rect x="{x + 4.5:.1f}" y="{y + 4.5:.1f}" width="{max(8, w - 9):.1f}" height="{max(8, h - 9):.1f}" '
            f'rx="{max(4, rx - 4):.1f}" fill="none" stroke="#818CF8" stroke-width="0.9" stroke-dasharray="5,5"/>'
        )
        lp = (label_pos or "tl").lower()
        lx = (x + w / 2.0) if lp.endswith("c") else ((x + w - 13.0) if lp.endswith("r") else (x + 13.0))
        ly = y + 19.5 if lp.startswith("t") else y + h - 9.0
        anc = "middle" if lp.endswith("c") else ("end" if lp.endswith("r") else "start")
    lbl = (
        f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anc}" font-size="11.0" '
        f'font-weight="700" fill="#4338CA">{fmt_chem(label, 11.0)}</text>'
        if label
        else ""
    )
    return (
        f'<g id="comp-{esc(cid)}" data-compartment-id="{esc(cid)}" data-kind="nucleus" '
        f'data-label="{esc(_plain(label or cid))}"{sra}>{env}{lbl}</g>'
    )


def dna_locus_svg(x, y, w, tss_x=None, direction=1, label="", genes=None, color="#4F46E5"):
    """Double horizontal chromatin line with optional bent TSS arrow and inline gene boxes."""
    tx = (x + 20.0) if tss_x is None else float(tss_x)
    d = 1 if direction >= 0 else -1
    parts = [
        f'<line x1="{x:g}" y1="{y - 2:.1f}" x2="{x + w:g}" y2="{y - 2:.1f}" stroke="{esc(color)}" stroke-width="1.4"/>',
        f'<line x1="{x:g}" y1="{y + 2:.1f}" x2="{x + w:g}" y2="{y + 2:.1f}" stroke="{esc(color)}" stroke-width="1.4" stroke-opacity="0.55"/>',
        f'<path d="M{tx:.1f},{y - 2:.1f}V{y - 16:.1f}H{tx + d * 18:.1f}" fill="none" stroke="{esc(color)}" stroke-width="1.6"/>',
        f'<path d="M{tx + d * 13:.1f},{y - 19.5:.1f}L{tx + d * 20:.1f},{y - 16:.1f} {tx + d * 13:.1f},{y - 12.5:.1f}Z" fill="{esc(color)}"/>',
    ]
    if label:
        parts.append(
            f'<text x="{tx:.1f}" y="{y - 21:.1f}" text-anchor="middle" font-size="9.8" '
            f'font-weight="600" fill="{esc(color)}">{esc(label)}</text>'
        )
    for g in genes or ():
        gx, gname, gw = (g[0], g[1], g[2] if len(g) > 2 else max(52, text_w(g[1], 10.5) + 14))
        parts.append(
            f'<rect x="{gx - gw / 2:.1f}" y="{y - 11.5:.1f}" width="{gw:.1f}" height="23" rx="4" '
            f'fill="#FFFFFF" stroke="{esc(color)}" stroke-width="1.35"/>'
            f'<text x="{gx:.1f}" y="{y + 3.8:.1f}" text-anchor="middle" font-size="10.5" '
            f'font-weight="600" font-style="italic" fill="#1E1B4B">{fmt_chem(gname, 10.5)}</text>'
        )
    return f'<g data-dna-locus="1">{"".join(parts)}</g>'


def bilayer_svg(x, y, length, orient="h", h=20, label="", sr="", mid="", label_frac=0.5):
    v, t = (orient or "h")[0] in "vV", max(10, h)
    p = 0.45 * t
    n, r = max(1, int(length // p)), p / 3.0
    xs = [(length - n * p + p) / 2.0 + i * p for i in range(n)]
    arc = f"a{r:.1f},{r:.1f} 0 1,0 "
    core = f'<rect x="0" y="{0.19 * t:.1f}" width="{length:g}" height="{0.62 * t:.1f}" fill="#FEF3C7" fill-opacity="0.35" stroke="none"/>'
    ts = "".join(f"M{c + s:.1f},{u * t:.1f}V{w * t:.1f}" for c in xs for u, w in ((0.33, 0.47), (0.67, 0.53)) for s in (-r / 3, r / 3))
    hs = "".join(f"M{c - r:.1f},{cy * t:.1f}{arc}{2 * r:.1f},0{arc}{-2 * r:.1f},0" for c in xs for cy in (0.19, 0.81))
    lf = max(0.08, min(0.92, float(label_frac)))
    lx = x + (t / 2.0 if v else length * lf)
    ly = y + (length * lf if v else t / 2.0) + 3.0
    lbl = edge_label(lx, ly, label, fs=10.2, color="#78350F", alpha=0.93, fw="600") if label else ""
    sra = f' data-source-ref="{esc(sr)}"' if sr else ""
    rot = " rotate(90)" if v else ""
    if not mid:
        _MEM_C[0] += 1
        mid = f"membrane-{_MEM_C[0]}"
    m_id = mid if str(mid).startswith("membrane-") else f"membrane-{mid}"
    return (
        f'<g id="{esc(m_id)}" data-membrane="1" data-membrane-id="{esc(m_id)}" data-membrane-orient="{"vh"[not v]}"{sra}>'
        f'<g transform="translate({x + v * t:g},{y:g}){rot}" stroke-width="0.9">'
        f'{core}<path d="{ts}" fill="none" stroke="#D97706"/>'
        f'<path d="{hs}" fill="#F59E0B" stroke="#B45309"/></g>{lbl}</g>'
    )


def _node_lines_and_h(h, label, sub="", log2fc=None, is_na=False, italic=False, kind="protein", fs=12.0, show_fc=True):
    kd = str(kind or "protein").lower()
    fc_val = None if is_na else _safe_flt(log2fc)
    fs_eff = max(9.6, float(fs))
    sub_fs = max(9.8, fs_eff - 2.0)
    lines = [(str(label), fs_eff, "700", italic or kd == "gene")]
    if sub:
        for ln in str(sub).split("\n"):
            if ln.strip():
                lines.append((ln.strip(), sub_fs, "400", False))
    if show_fc and is_na:
        lines.append(("log2FC NA", sub_fs, "600", False))
    elif show_fc and fc_val is not None:
        lines.append((f"{fc_val:+.2f}", sub_fs, "600", False))
    gap = max(12.2, fs_eff * 1.12)
    need_h = len(lines) * gap + 12.0 if len(lines) >= 2 else float(h)
    return lines, gap, max(float(h), round(need_h, 1)), fc_val


def node_svg(
    eid, x, y, w, h, label, sub="", kind="protein", fill=None, stroke=None,
    log2fc=None, vlim=3.5, is_na=False, lof=False, ptm="", conflict="",
    species="", aliases="", italic=False, fs=12.0, show_fc=True, sr="",
):
    """Emit a center-anchored biological entity node with distinct silhouette & provenance."""
    kd = str(kind or "protein").lower()
    lines, gap, h, fc_val = _node_lines_and_h(h, label, sub, log2fc, is_na, italic, kd, fs, show_fc)
    has_fc = fc_val is not None
    if is_na:
        fl, fg = "url(#pat-na-hatch)", "#334155"
    elif has_fc:
        fl = fill or rdbu_r(fc_val, vlim)
        fg = text_on(fl)
    else:
        fl = fill or "#F8FAFC"
        fg = text_on(fl)
    sk = stroke or ("#94A3B8" if is_na else _KIND_STROKE.get(kd, "#334155"))
    da = ' stroke-dasharray="5,3"' if (lof or is_na) else ""
    x0, y0 = x - w / 2.0, y - h / 2.0

    if kd in ("metabolite", "cytokine"):
        geom = f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:g}" height="{h:g}" rx="{h / 2.0:.1f}" fill="{esc(fl)}" stroke="{esc(sk)}" stroke-width="1.45"{da}/>'
    elif kd in ("drug", "tf"):
        c = min(13.0, w * 0.16, h * 0.44)
        pts = f"{x0 + c:.1f},{y0:.1f} {x0 + w - c:.1f},{y0:.1f} {x0 + w:.1f},{y:.1f} {x0 + w - c:.1f},{y0 + h:.1f} {x0 + c:.1f},{y0 + h:.1f} {x0:.1f},{y:.1f}"
        geom = f'<polygon points="{pts}" fill="{esc(fl)}" stroke="{esc(sk)}" stroke-width="1.45"{da}/>'
    elif kd == "complex":
        geom = (
            f'<rect x="{x0 + 4:.1f}" y="{y0 + 4:.1f}" width="{w:g}" height="{h:g}" rx="8" fill="#E2E8F0" stroke="{esc(sk)}" stroke-width="1.0" stroke-opacity="0.7"/>'
            f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:g}" height="{h:g}" rx="8" fill="{esc(fl)}" stroke="{esc(sk)}" stroke-width="1.45"{da}/>'
        )
    elif kd in ("outcome", "process"):
        geom = (
            f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:g}" height="{h:g}" rx="9" fill="{esc(fl)}" stroke="{esc(sk)}" stroke-width="1.6"{da}/>'
            f'<rect x="{x0 + 3.2:.1f}" y="{y0 + 3.2:.1f}" width="{max(4, w - 6.4):.1f}" height="{max(4, h - 6.4):.1f}" rx="6.2" fill="none" stroke="{esc(sk)}" stroke-width="0.85" stroke-opacity="0.65"/>'
        )
    elif kd in ("enzyme", "kinase", "phosphatase"):
        geom = (
            f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:g}" height="{h:g}" rx="8" fill="{esc(fl)}" stroke="{esc(sk)}" stroke-width="1.45"{da}/>'
            f'<line x1="{x0 + 8:.1f}" y1="{y0 + h - 3.2:.1f}" x2="{x0 + w - 8:.1f}" y2="{y0 + h - 3.2:.1f}" stroke="{esc(sk)}" stroke-width="2.0" stroke-opacity="0.55" stroke-linecap="round"/>'
        )
    elif kd in ("transporter", "channel"):
        geom = (
            f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:g}" height="{h:g}" rx="10" fill="{esc(fl)}" stroke="{esc(sk)}" stroke-width="1.55"{da}/>'
            f'<line x1="{x - w * 0.22:.1f}" y1="{y0 + 3:.1f}" x2="{x - w * 0.22:.1f}" y2="{y0 + h - 3:.1f}" stroke="{esc(sk)}" stroke-width="0.9" stroke-opacity="0.45"/>'
            f'<line x1="{x + w * 0.22:.1f}" y1="{y0 + 3:.1f}" x2="{x + w * 0.22:.1f}" y2="{y0 + h - 3:.1f}" stroke="{esc(sk)}" stroke-width="0.9" stroke-opacity="0.45"/>'
        )
    elif kd == "gene":
        geom = f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:g}" height="{h:g}" rx="4" fill="{esc(fl)}" stroke="{esc(sk)}" stroke-width="1.4"{da}/>'
    else:
        geom = f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:g}" height="{h:g}" rx="10" fill="{esc(fl)}" stroke="{esc(sk)}" stroke-width="1.4"{da}/>'

    start_y = y - (len(lines) - 1) * gap * 0.5 + float(fs) * 0.34
    t_els = []
    for idx, (ltxt, lfs, lfw, lit) in enumerate(lines):
        avail = max(24.0, w - (22.0 if kd in ("drug", "tf") else 12.0))
        tw = text_w(ltxt, lfs)
        if tw > avail:
            lfs = max(9.6, lfs * avail / tw)
        ist = ' font-style="italic"' if lit else ""
        op = ' fill-opacity="0.88"' if idx > 0 else ""
        t_els.append(
            f'<text x="{x:.1f}" y="{start_y + idx * gap:.1f}" text-anchor="middle" '
            f'font-size="{lfs:.1f}" font-weight="{lfw}"{ist} fill="{fg}"{op}>'
            f"{fmt_chem(ltxt, lfs)}</text>"
        )

    badges = []
    if ptm:
        pw = max(21.0, text_w(ptm, 9.6) + 8.0)
        bx, by = x0 + w - pw / 2.0 + 4.0, y0 - 1.0
        badges.append(
            f'<rect x="{bx - pw / 2:.1f}" y="{by - 8.2:.1f}" width="{pw:.1f}" height="16.0" rx="7.8" '
            f'fill="#FEF3C7" stroke="#D97706" stroke-width="1.0"/>'
            f'<text x="{bx:.1f}" y="{by + 3.2:.1f}" text-anchor="middle" font-size="9.6" '
            f'font-weight="700" fill="#92400E">{fmt_chem(ptm, 9.6)}</text>'
        )
    if lof:
        bx, by = x0 + w - 16.0, y0 + h + 1.0
        badges.append(
            f'<rect x="{bx - 16:.1f}" y="{by - 8.0:.1f}" width="32" height="15.5" rx="3" '
            f'fill="#FEF2F2" stroke="#B91C1C" stroke-width="0.95"/>'
            f'<text x="{bx:.1f}" y="{by + 3.2:.1f}" text-anchor="middle" font-size="9.6" '
            f'font-weight="700" fill="#991B1B">LOF</text>'
        )
    if conflict:
        bx, by = x0 + 2.0, y0 - 1.0
        badges.append(
            f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="7.8" fill="#FEF3C7" stroke="#B45309" stroke-width="1.0"/>'
            f'<text x="{bx:.1f}" y="{by + 3.3:.1f}" text-anchor="middle" font-size="9.6" '
            f'font-weight="700" fill="#92400E">!</text>'
        )

    attrs = [
        f'id="node-{esc(eid)}"',
        f'data-entity-id="{esc(eid)}"',
        f'data-kind="{esc(kd)}"',
        f'data-label="{esc(_plain(label))}"',
    ]
    if has_fc:
        attrs.append(f'data-log2fc="{fc_val:g}"')
    if is_na:
        attrs.append('data-is-na="true"')
    if lof:
        attrs.append('data-lof="true"')
    for k, val in (("species", species), ("aliases", aliases), ("ptm", ptm), ("conflict", conflict), ("source-ref", sr)):
        if val:
            attrs.append(f'data-{k}="{esc(_plain(val) if k == "aliases" else val)}"')
    return f'<g {" ".join(attrs)}>{geom}{"".join(t_els)}{"".join(badges)}</g>'


def receptor_svg(
    eid, x, y, label="", kind="dimer", orient="v", w=None, h=None,
    fill="#EFF6FF", stroke="#0369A1", label_side="auto", log2fc=None, vlim=3.5,
    is_na=False, lof=False, ptm="", conflict="", species="", aliases="", fs=10.2, sr="",
):
    """Transmembrane receptor/channel/antibody with guaranteed white-haloed label off bilayer.

    orient='v' spans a horizontal membrane; orient='h' spans a vertical membrane.
    """
    horiz = str(orient or "v").lower().startswith("h")
    kd = str(kind or "dimer").lower()
    fc_val = None if is_na else _safe_flt(log2fc)
    if is_na:
        fill = "url(#pat-na-hatch)"
    elif fc_val is not None:
        fill = rdbu_r(fc_val, vlim)
    rw = float(w if w is not None else (46 if horiz else (32 if kd == "y" else 30)))
    rh = float(h if h is not None else (24 if horiz else (40 if kd == "y" else 48)))

    if kd == "y":
        stem_h = (rw if horiz else rh) * 0.44
        arm_w = (rh if horiz else rw) * 0.48
        arm_h = (rw if horiz else rh) * 0.46
        y_rot = " rotate(-90)" if horiz else ""
        shapes = (
            f'<g transform="{y_rot.strip()}">'
            f'<path d="M0,{stem_h:.1f}V0M0,0L{-arm_w:.1f},{-arm_h:.1f}M0,0L{arm_w:.1f},{-arm_h:.1f}" '
            f'fill="none" stroke="{esc(stroke)}" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="M0,{stem_h:.1f}V0M0,0L{-arm_w:.1f},{-arm_h:.1f}M0,0L{arm_w:.1f},{-arm_h:.1f}" '
            f'fill="none" stroke="{esc(fill)}" stroke-width="1.6" stroke-linecap="round"/></g>'
        )
    elif kd == "dimer":
        sw, sh = (11, rh) if not horiz else (rw, 9.5)
        gap = 3.0
        if not horiz:
            shapes = (
                f'<rect x="{-sw - gap / 2:.1f}" y="{-sh / 2:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="5" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.4"/>'
                f'<rect x="{gap / 2:.1f}" y="{-sh / 2:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="5" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.4"/>'
            )
        else:
            shapes = (
                f'<rect x="{-sw / 2:.1f}" y="{-sh - gap / 2:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="4.5" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.4"/>'
                f'<rect x="{-sw / 2:.1f}" y="{gap / 2:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="4.5" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.4"/>'
            )
    elif kd == "channel":
        if not horiz:
            shapes = (
                f'<rect x="{-rw / 2:.1f}" y="{-rh / 2:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="8" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.5"/>'
                f'<rect x="{-4.5:.1f}" y="{-rh / 2 - 1:.1f}" width="9" height="{rh + 2:.1f}" fill="#FFFFFF" stroke="none"/>'
                f'<line x1="-4.5" y1="{-rh / 2:.1f}" x2="-4.5" y2="{rh / 2:.1f}" stroke="{esc(stroke)}" stroke-width="1.1"/>'
                f'<line x1="4.5" y1="{-rh / 2:.1f}" x2="4.5" y2="{rh / 2:.1f}" stroke="{esc(stroke)}" stroke-width="1.1"/>'
            )
        else:
            shapes = (
                f'<rect x="{-rw / 2:.1f}" y="{-rh / 2:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="7" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.5"/>'
                f'<rect x="{-rw / 2 - 1:.1f}" y="-4" width="{rw + 2:.1f}" height="8" fill="#FFFFFF" stroke="none"/>'
                f'<line x1="{-rw / 2:.1f}" y1="-4" x2="{rw / 2:.1f}" y2="-4" stroke="{esc(stroke)}" stroke-width="1.1"/>'
                f'<line x1="{-rw / 2:.1f}" y1="4" x2="{rw / 2:.1f}" y2="4" stroke="{esc(stroke)}" stroke-width="1.1"/>'
            )
    elif kd == "gpcr":
        nb = 5
        if not horiz:
            bw = max(4.2, (rw - 4) / nb)
            bx0 = -nb * bw / 2.0
            shapes = "".join(
                f'<rect x="{bx0 + i * bw:.1f}" y="{-rh / 2:.1f}" width="{bw - 1:.1f}" height="{rh:.1f}" rx="2.2" '
                f'fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.15"/>'
                for i in range(nb)
            )
        else:
            bh = max(4.0, (rh - 2) / nb)
            by0 = -nb * bh / 2.0
            shapes = "".join(
                f'<rect x="{-rw / 2:.1f}" y="{by0 + i * bh:.1f}" width="{rw:.1f}" height="{bh - 0.9:.1f}" rx="2.0" '
                f'fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.1"/>'
                for i in range(nb)
            )
    else:
        shapes = f'<rect x="{-rw / 2:.1f}" y="{-rh / 2:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="{min(rw, rh) / 2.0:.1f}" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.5"/>'

    side = (label_side or "auto").lower()
    if side == "auto":
        side = "top"
    rfs = max(9.4, float(fs or 10.2))
    if side == "top":
        lbl = edge_label(x, y - rh / 2.0 - 7.0, label, fs=rfs, color="#0F172A", alpha=0.95, anchor="middle", fw="600")
    elif side == "bottom":
        lbl = edge_label(x, y + rh / 2.0 + 14.5, label, fs=rfs, color="#0F172A", alpha=0.95, anchor="middle", fw="600")
    elif side == "left":
        lbl = edge_label(x - rw / 2.0 - 7.0, y + 3.4, label, fs=rfs, color="#0F172A", alpha=0.95, anchor="end", fw="600")
    elif side == "inside":
        lbl = f'<text x="{x:.1f}" y="{y + 3.4:.1f}" text-anchor="middle" font-size="{rfs:g}" font-weight="600" fill="{text_on(fill)}">{fmt_chem(label, rfs)}</text>'
    else:
        lbl = edge_label(x + rw / 2.0 + 7.0, y + 3.4, label, fs=rfs, color="#0F172A", alpha=0.95, anchor="start", fw="600")

    entity_kind = "drug" if kd == "y" else ("transporter" if kd == "channel" else "receptor")
    rattrs = [
        f'id="node-{esc(eid)}"',
        f'data-entity-id="{esc(eid)}"',
        f'data-kind="{entity_kind}"',
        'data-receptor="1"',
        f'data-label="{esc(_plain(label or eid))}"',
    ]
    if fc_val is not None:
        rattrs.append(f'data-log2fc="{fc_val:g}"')
    if is_na:
        rattrs.append('data-is-na="true"')
    if lof:
        rattrs.append('data-lof="true"')
    for k, val in (("species", species), ("aliases", aliases), ("ptm", ptm), ("conflict", conflict), ("source-ref", sr)):
        if val:
            rattrs.append(f'data-{k}="{esc(_plain(val) if k == "aliases" else val)}"')
    return (
        f'<g {" ".join(rattrs)}>'
        f'<g transform="translate({x:.1f},{y:.1f})">{shapes}</g>{lbl if label else ""}</g>'
    )


def dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=5, curve=0, shape0="rect", shape1="rect"):
    d = hypot(x1 - x0, y1 - y0) or 1.0
    cx = (x0 + x1) / 2.0 - (y1 - y0) / d * curve
    cy = (y0 + y1) / 2.0 + (x1 - x0) / d * curve

    def _clip(x, y, w, h, sh, p):
        r = hypot(cx - x, cy - y) or 1.0
        u, v = (cx - x) / r, (cy - y) / r
        hw, hh, eps = (w / 2.0) or 1.0, (h / 2.0) or 1.0, 1e-9
        s = str(sh or "rect").lower()
        ch = min(12.0, w * 0.16, h * 0.42) if s in ("hex", "drug", "tf") else 0.0
        if s == "ellipse":
            t = 1.0 / (hypot(u / hw, v / hh) or eps)
        else:
            t = min(hh / (abs(v) or eps), hh * hw / (hh * abs(u) + ch * abs(v) or eps))
        return x + u * (t + p), y + v * (t + p)

    if not curve:
        sx0, sy0 = _clip(x0, y0, w0, h0, shape0, 0.0)
        ex0, ey0 = _clip(x1, y1, w1, h1, shape1, 0.0)
        ux, uy = (x1 - x0) / d, (y1 - y0) / d
        raw_gap = (ex0 - sx0) * ux + (ey0 - sy0) * uy
        if raw_gap <= 2.0:
            mx0, my0 = (sx0 + ex0) / 2.0, (sy0 + ey0) / 2.0
            sx, sy = mx0 - ux * 5.0, my0 - uy * 5.0
            ex, ey = mx0 + ux * 5.0, my0 + uy * 5.0
        else:
            eff_p = min(float(pad), max(0.0, (raw_gap - 10.0) / 2.0))
            sx, sy = _clip(x0, y0, w0, h0, shape0, eff_p)
            ex, ey = _clip(x1, y1, w1, h1, shape1, eff_p)
    else:
        sx, sy = _clip(x0, y0, w0, h0, shape0, float(pad))
        ex, ey = _clip(x1, y1, w1, h1, shape1, float(pad))
    if curve:
        mx, my = (sx + 2.0 * cx + ex) / 4.0, (sy + 2.0 * cy + ey) / 4.0
        path_d = f"M{sx:.1f},{sy:.1f}Q{cx:.1f},{cy:.1f} {ex:.1f},{ey:.1f}"
    else:
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        path_d = f"M{sx:.1f},{sy:.1f}L{ex:.1f},{ey:.1f}"
    vals = [round(v, 2) for v in (sx, sy, ex, ey, mx, my)]
    return dict(zip(("sx", "sy", "ex", "ey", "mx", "my"), vals), d=path_d)


def edge_mid(x0, y0, w0, h0, x1, y1, w1, h1, pad=5, curve=0, shape0="rect", shape1="rect"):
    info = dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=pad, curve=curve, shape0=shape0, shape1=shape1)
    return info["mx"], info["my"]


def _colored_marker_id(mk_id, color):
    if not mk_id or not color:
        return mk_id, ""
    hx = sub(r"[^0-9A-Fa-f]", "", str(color))[:6].lower()
    if len(hx) != 6:
        return mk_id, ""
    base = mk_id[3:] if mk_id.startswith("mk-") else mk_id
    spec = next(((rx, sh) for mid, rx, sh in _MKS if mid == base), None)
    if not spec:
        return mk_id, ""
    rx, sh = spec
    cid = f"{mk_id}-{hx}"
    col = f"#{hx.upper()}"
    sh2 = sub(r'fill="#[0-9A-Fa-f]{3,6}"', lambda m: m[0] if m[0].upper() == 'FILL="#FFF"' else f'fill="{col}"', sh)
    sh2 = sub(r'stroke="#[0-9A-Fa-f]{3,6}"', f'stroke="{col}"', sh2)
    mdef = (
        f'<marker id="{cid}" markerWidth="10" markerHeight="10" refX="{rx}" refY="5" '
        f'orient="auto" markerUnits="userSpaceOnUse" fill="none" stroke="{col}" '
        f'stroke-width="1.7" stroke-linecap="round">{sh2}</marker>'
    )
    return cid, mdef


def _clip_box_toward(x, y, w, h, tx, ty, pad=5.0, shape="rect"):
    r = hypot(tx - x, ty - y) or 1.0
    u, v = (tx - x) / r, (ty - y) / r
    hw, hh, eps = (w / 2.0) or 1.0, (h / 2.0) or 1.0, 1e-9
    s = str(shape or "rect").lower()
    ch = min(12.0, w * 0.16, h * 0.42) if s in ("hex", "drug", "tf") else 0.0
    if s == "ellipse":
        t = 1.0 / (hypot(u / hw, v / hh) or eps)
    else:
        t = min(hh / (abs(v) or eps), hh * hw / (hh * abs(u) + ch * abs(v) or eps))
    return x + u * (t + pad), y + v * (t + pad)


def _edge_parts(
    eid, x0=0, y0=0, w0=0, h0=0, x1=0, y1=0, w1=0, h1=0, src="", dst="",
    polarity="activation", directness="direct", label="", curve=0, pad=5,
    lw=1.8, color=None, shape0="rect", shape1="rect", label_dx=0, label_dy=0,
    pts=None, sr="", _extra_defs=None,
):
    """Build semantic edge returning (path_xml, label_xml, mx, my)."""
    pol = str(polarity or "activation").lower()
    scol, ms_id, me_id, def_dash, _, _ = _POL_SPEC.get(pol, _POL_SPEC["activation"])
    col = color or scol
    if color and str(color).strip().upper() != scol.upper() and _extra_defs is not None:
        if ms_id:
            ms_id, md = _colored_marker_id(ms_id, col)
            if md:
                _extra_defs.append(md)
        if me_id:
            me_id, md = _colored_marker_id(me_id, col)
            if md:
                _extra_defs.append(md)
    dr = str(directness or "direct").lower()
    dash = _DIR_DASH.get(dr, "") or def_dash
    eff_pad = max(float(pad), 6.0) if pol == "inhibition" else float(pad)
    if pts and len(pts) >= 1:
        poly = [(float(px), float(py)) for px, py in pts]
        # Auto-connect intermediate waypoints to src/dst perimeter so lines never float detached
        if w0 > 0 and h0 > 0 and (abs(poly[0][0] - x0) > w0 / 2.0 + 18.0 or abs(poly[0][1] - y0) > h0 / 2.0 + 18.0):
            poly.insert(0, _clip_box_toward(x0, y0, w0, h0, poly[0][0], poly[0][1], eff_pad, shape0))
        if w1 > 0 and h1 > 0 and (abs(poly[-1][0] - x1) > w1 / 2.0 + 18.0 or abs(poly[-1][1] - y1) > h1 / 2.0 + 18.0):
            poly.append(_clip_box_toward(x1, y1, w1, h1, poly[-1][0], poly[-1][1], eff_pad, shape1))
        if len(poly) >= 2 and pol == "inhibition" and not (w1 > 0 and h1 > 0):
            dx, dy = poly[-1][0] - poly[-2][0], poly[-1][1] - poly[-2][1]
            seg = hypot(dx, dy)
            if seg > 7.0:
                poly[-1] = (poly[-1][0] - dx / seg * 5.5, poly[-1][1] - dy / seg * 5.5)
        path_d = "M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in poly)
        mi = max(1, len(poly) // 2)
        mx = (poly[mi - 1][0] + poly[mi][0]) / 2.0 if len(poly) >= 2 else poly[0][0]
        my = (poly[mi - 1][1] + poly[mi][1]) / 2.0 if len(poly) >= 2 else poly[0][1]
    else:
        dk = dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=eff_pad, curve=curve, shape0=shape0, shape1=shape1)
        path_d, mx, my = dk["d"], dk["mx"], dk["my"]

    msa = f' marker-start="url(#{ms_id})"' if ms_id else ""
    mea = f' marker-end="url(#{me_id})"' if me_id else ""
    dsa = f' stroke-dasharray="{dash}"' if dash else ""
    la = f' data-label="{esc(_plain(label))}"' if label else ""
    sra = f' data-source-ref="{esc(sr)}"' if sr else ""
    path_el = (
        f'<path id="edge-{esc(eid)}" data-edge-id="{esc(eid)}" data-src="{esc(src)}" '
        f'data-dst="{esc(dst)}" data-polarity="{esc(pol)}" data-directness="{esc(dr)}"{la}{sra} '
        f'd="{path_d}" fill="none" stroke="{esc(col)}" stroke-width="{lw:g}" '
        f'stroke-linecap="round" stroke-linejoin="round"{dsa}{msa}{mea}/>'
    )
    lbl_el = edge_label(mx + label_dx, my + label_dy + 3.2, label, fs=10.0, color=col, alpha=0.94) if label else ""
    return path_el, lbl_el, mx, my


def edge_svg(
    eid, x0=0, y0=0, w0=0, h0=0, x1=0, y1=0, w1=0, h1=0, src="", dst="",
    polarity="activation", directness="direct", label="", curve=0, pad=5,
    lw=1.8, color=None, shape0="rect", shape1="rect", label_dx=0, label_dy=0,
    pts=None, sr="", _extra_defs=None,
):
    """Emit a semantic biological edge docked to box borders (or explicit polyline pts) + halo label."""
    p_el, l_el, _, _ = _edge_parts(
        eid, x0, y0, w0, h0, x1, y1, w1, h1, src, dst, polarity, directness,
        label, curve, pad, lw, color, shape0, shape1, label_dx, label_dy, pts, sr, _extra_defs,
    )
    return p_el + l_el


def cofactor_svg(mx, my, label, side="bottom", offset=26, span=36, color="#475569", sr=""):
    """Curved coupled-cofactor arc (e.g. ATP -> ADP + Pi) beside a reaction midpoint."""
    sd = str(side or "bottom").lower()
    hs = float(span) / 2.0
    off = float(offset)
    if sd == "top":
        sx, sy, cx, cy, ex, ey = mx - hs, my - off, mx, my - 3.0, mx + hs, my - off
        lx, ly, anc = mx, my - off - 6.0, "middle"
    elif sd == "left":
        sx, sy, cx, cy, ex, ey = mx - off, my - hs, mx - 3.0, my, mx - off, my + hs
        lx, ly, anc = mx - off - 6.0, my + 3.0, "end"
    elif sd == "right":
        sx, sy, cx, cy, ex, ey = mx + off, my - hs, mx + 3.0, my, mx + off, my + hs
        lx, ly, anc = mx + off + 6.0, my + 3.0, "start"
    else:
        sx, sy, cx, cy, ex, ey = mx - hs, my + off, mx, my + 3.0, mx + hs, my + off
        lx, ly, anc = mx, my + off + 13.0, "middle"
    sra = f' data-source-ref="{esc(sr)}"' if sr else ""
    return (
        f'<g data-cofactor="1"{sra}>'
        f'<path d="M{sx:.1f},{sy:.1f}Q{cx:.1f},{cy:.1f} {ex:.1f},{ey:.1f}" '
        f'fill="none" stroke="{esc(color)}" stroke-width="1.3" marker-end="url(#mk-conv)"/>'
        f'{edge_label(lx, ly, label, fs=9.8, color=color, alpha=0.93, anchor=anc)}</g>'
    )


def domain_bar_svg(eid, x, y, w, length, domains, lollipops=None, h=24, label="", unit="aa", sr=""):
    """Linear protein domain bar with ruler ticks and auto-staggered mutation lollipops."""
    tot = max(1.0, float(length))
    sx = lambda pos: x + max(0.0, min(tot, float(pos))) / tot * float(w)
    parts = [
        f'<rect x="{x:g}" y="{y + h * 0.34:.1f}" width="{w:g}" height="{h * 0.32:.1f}" '
        f'rx="3" fill="#CBD5E1" stroke="#64748B" stroke-width="0.9"/>'
    ]
    oi = PALETTE["okabe_ito"]
    for i, dom in enumerate(domains or ()):
        if isinstance(dom, dict):
            d0, d1 = dom.get("start", 0), dom.get("end", tot)
            dname = dom.get("label") or dom.get("name") or ""
            dcol = dom.get("fill") or dom.get("color") or oi[i % len(oi)]
        else:
            d0, d1 = dom[0], dom[1]
            dname = dom[2] if len(dom) > 2 else ""
            dcol = dom[3] if len(dom) > 3 else oi[i % len(oi)]
        dx0, dx1 = sx(d0), sx(d1)
        dw = max(4.0, dx1 - dx0)
        parts.append(
            f'<rect x="{dx0:.1f}" y="{y:g}" width="{dw:.1f}" height="{h:g}" rx="4" '
            f'fill="{esc(dcol)}" stroke="#1E293B" stroke-width="1.0"/>'
        )
        if dname:
            tw = text_w(dname, 10.0)
            if tw + 6 <= dw:
                parts.append(
                    f'<text x="{dx0 + dw / 2:.1f}" y="{y + h * 0.65:.1f}" text-anchor="middle" '
                    f'font-size="10.0" font-weight="600" fill="{text_on(dcol)}">{fmt_chem(dname, 10.0)}</text>'
                )
            else:
                parts.append(edge_label(dx0 + dw / 2, y + h + 35.5, dname, fs=9.5, color="#1E293B", alpha=0.92))

    # Ruler baseline & ticks
    ry = y + h + 8.0
    parts.append(f'<line x1="{x:g}" y1="{ry:.1f}" x2="{x + w:g}" y2="{ry:.1f}" stroke="#94A3B8" stroke-width="0.9"/>')
    nticks = max(2, min(6, int(w // 110)))
    for i in range(nticks + 1):
        val = round(tot * i / nticks)
        tx = sx(val)
        tlab = f"{val} {unit}" if i == nticks and unit else str(val)
        anc = "start" if i == 0 else ("end" if i == nticks else "middle")
        parts.append(
            f'<line x1="{tx:.1f}" y1="{ry:.1f}" x2="{tx:.1f}" y2="{ry + 4:.1f}" stroke="#64748B" stroke-width="0.9"/>'
            f'<text x="{tx:.1f}" y="{ry + 14.5:.1f}" text-anchor="{anc}" font-size="9.4" fill="#475569">{esc(tlab)}</text>'
        )

    # Auto-staggered mutation / site lollipops above bar (stems first, halo labels on top)
    lols = []
    for lp in lollipops or ():
        if isinstance(lp, dict):
            lols.append((float(lp.get("pos", 0)), str(lp.get("label") or lp.get("text") or ""), lp.get("color", "#B91C1C")))
        else:
            lols.append((float(lp[0]), str(lp[1]) if len(lp) > 1 else "", lp[2] if len(lp) > 2 else "#B91C1C"))
    lols.sort(key=lambda t: t[0])
    tier_right = [-1e9, -1e9, -1e9, -1e9]
    placed = []
    for pos, ltxt, lcol in lols:
        lx = sx(pos)
        lw_est = max(36.0, text_w(ltxt, 9.4) + 12.0)
        tier = next((ti for ti, tr in enumerate(tier_right) if lx - lw_est / 2.0 >= tr + 6.0), -1)
        if tier < 0:
            tier = min(range(len(tier_right)), key=lambda ti: tier_right[ti])
        tier_right[tier] = lx + lw_est / 2.0
        cy = y - 19.0 - tier * 24.0
        placed.append((lx, cy, ltxt, lcol, tier))
    for lx, cy, _, lcol, _ in placed:
        parts.append(
            f'<line x1="{lx:.1f}" y1="{y:g}" x2="{lx:.1f}" y2="{cy:.1f}" stroke="{esc(lcol)}" stroke-width="1.2"/>'
            f'<circle cx="{lx:.1f}" cy="{cy:.1f}" r="3.6" fill="{esc(lcol)}" stroke="#FFFFFF" stroke-width="0.8"/>'
        )
    for lx, cy, ltxt, lcol, _ in placed:
        if ltxt:
            parts.append(edge_label(lx, cy - 9.0, ltxt, fs=9.4, color=lcol, alpha=0.95, fw="600", pad_y=1.6))
    if label:
        max_tier = max((p[4] for p in placed), default=-1)
        title_y = (y - 42.0 - max_tier * 24.0) if max_tier >= 0 else (y - 11.0)
        parts.append(
            f'<text x="{x:g}" y="{title_y:.1f}" font-size="11.5" font-weight="700" '
            f'fill="#0F172A">{fmt_chem(label, 11.5)}</text>'
        )

    sra = f' data-source-ref="{esc(sr)}"' if sr else ""
    return (
        f'<g id="node-{esc(eid)}" data-entity-id="{esc(eid)}" data-kind="protein" '
        f'data-domain-bar="1" data-label="{esc(_plain(label or eid))}"{sra}>{"".join(parts)}</g>'
    )


def ring_pts(cx, cy, rx, ry, n, start_deg=-90.0):
    """Return n evenly spaced (x, y) coordinates around an ellipse for cyclic pathways."""
    n = max(1, int(n))
    return [
        (round(cx + rx * cos(radians(start_deg + 360.0 * i / n)), 1),
         round(cy + ry * sin(radians(start_deg + 360.0 * i / n)), 1))
        for i in range(n)
    ]


def row_xs(x, w, n, pad=72.0):
    """Return n evenly spaced x centers within [x+pad, x+w-pad]."""
    n = max(1, int(n))
    if n == 1:
        return [round(x + w / 2.0, 1)]
    x0, x1 = x + pad, x + w - pad
    return [round(x0 + (x1 - x0) * i / (n - 1), 1) for i in range(n)]


def col_ys(y, h, n, pad=54.0):
    """Return n evenly spaced y centers within [y+pad, y+h-pad]."""
    n = max(1, int(n))
    if n == 1:
        return [round(y + h / 2.0, 1)]
    y0, y1 = y + pad, y + h - pad
    return [round(y0 + (y1 - y0) * i / (n - 1), 1) for i in range(n)]


def grid_slots(x, y, w, h, cols, rows, pad_x=74.0, pad_y=54.0):
    """Transparent grid slot calculator: returns rows x cols list of (cx, cy) tuples."""
    xs = row_xs(x, w, cols, pad_x)
    ys = col_ys(y, h, rows, pad_y)
    return [[(cx, cy) for cx in xs] for cy in ys]


def ring_layout(cx, cy, rx, ry, n, start_deg=-90.0, enz_offset=72.0):
    """Transparent cyclic-pathway slot calculator: nodes, outside enzymes, and inward cofactor sides."""
    n = max(2, int(n))
    nodes = ring_pts(cx, cy, rx, ry, n, start_deg)
    enzymes, cof_sides = [], []
    for i in range(n):
        ang = radians(start_deg + 360.0 * (i + 0.5) / n)
        ex = round(cx + (rx + enz_offset) * cos(ang), 1)
        ey = round(cy + (ry + enz_offset * 0.85) * sin(ang), 1)
        enzymes.append((ex, ey))
        # Cofactor sits cleanly on the inward side opposite the enzyme
        ux, uy = -cos(ang), -sin(ang)
        cof_sides.append(("right" if ux >= 0 else "left") if abs(ux) >= abs(uy) else ("bottom" if uy >= 0 else "top"))
    return {"nodes": nodes, "enzymes": enzymes, "cof_sides": cof_sides}


def _mpl_init(figsize, has_cjk=False):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    nf = FONT_SANS.replace("'", "").split(", ")[:-1]
    plt.rcParams.update({
        "svg.fonttype": "none",
        "axes.unicode_minus": False,
        "font.family": "sans-serif",
        "font.sans-serif": nf[4:] + nf[:4] if has_cjk else nf,
        "font.size": 9.5,
        "axes.labelsize": 10.0,
        "axes.titlesize": 10.5,
        "xtick.labelsize": 9.0,
        "ytick.labelsize": 9.0,
    })
    fig, ax = plt.subplots(figsize=figsize, dpi=150)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#334155")
    ax.spines["bottom"].set_color("#334155")
    return fig, ax


def bar_panel(labels, vals, errs=None, stars=None, horizontal=True, vlim=None, xlabel="", title="", figsize=(5.2, 3.6)):
    """Zero-lock-in publication diverging/regular bar starter returning (fig, ax)."""
    import numpy as np
    cjk = any(ord(c) > 11903 for s in list(labels) + [xlabel, title] for c in str(s))
    fig, ax = _mpl_init(figsize, cjk)
    vs = [float(v) for v in vals]
    es = [float(e) if e is not None else 0.0 for e in (errs or [0.0] * len(vs))]
    idx = np.arange(len(vs))
    mixed = vlim is not None or (min(vs, default=0) < 0 < max(vs, default=0))
    lim = float(vlim) if vlim is not None else max([abs(v) + abs(e) for v, e in zip(vs, es)] or [1.0])
    cols = [rdbu_r(v, lim) for v in vs] if mixed else [PALETTE["okabe_ito"][i % 7] for i in range(len(vs))]
    span = max([abs(v) + abs(e) for v, e in zip(vs, es)] or [1.0])
    if horizontal:
        ax.barh(idx, vs, xerr=es if errs else None, color=cols, edgecolor="#1E293B", linewidth=0.8, height=0.62, capsize=3, error_kw={"lw": 1.0, "ecolor": "#334155"})
        if mixed:
            ax.axvline(0, color="#475569", linewidth=0.9)
        ax.set_yticks(idx)
        ax.set_yticklabels(labels)
        ax.invert_yaxis()
        ax.set_xlabel(xlabel)
        if title:
            ax.set_title(title, fontweight="bold", pad=8)
        fig.tight_layout()
        ax_w_pt = max(72.0, float(ax.get_position().width) * float(figsize[0]) * 72.0)
        txts = [((f"{v:+.2f} ± {e:.2f}" if errs else f"{v:+.2f}") + (f" {stars[i]}" if stars and i < len(stars) and stars[i] else "")) for i, (v, e) in enumerate(zip(vs, es))]
        tfs = 8.4
        pos_pt = max((text_w(txts[i], tfs) + 12.0 for i, v in enumerate(vs) if v >= 0), default=0.0)
        neg_pt = max((text_w(txts[i], tfs) + 12.0 for i, v in enumerate(vs) if v < 0), default=0.0)
        if (pos_pt + neg_pt) / ax_w_pt > 0.56:
            tfs = max(7.2, round(tfs * 0.56 * ax_w_pt / max(1.0, pos_pt + neg_pt), 1))
            pos_pt = max((text_w(txts[i], tfs) + 10.0 for i, v in enumerate(vs) if v >= 0), default=0.0)
            neg_pt = max((text_w(txts[i], tfs) + 10.0 for i, v in enumerate(vs) if v < 0), default=0.0)
        f_pos = min(0.40, pos_pt / ax_w_pt)
        f_neg = min(0.40, neg_pt / ax_w_pt)
        raw_lo = min(0.0, min(v - e for v, e in zip(vs, es)))
        raw_hi = max(0.0, max(v + e for v, e in zip(vs, es)))
        raw_span = max(0.5, raw_hi - raw_lo)
        tot_span = raw_span / max(0.24, 1.0 - f_pos - f_neg)
        lo = raw_lo - (tot_span * f_neg if neg_pt > 0 else raw_span * 0.06)
        hi = raw_hi + (tot_span * f_pos if pos_pt > 0 else raw_span * 0.06)
        ax.set_xlim(lo, hi)
        off = tot_span * (5.0 / ax_w_pt)
        for i, (v, e, txt) in enumerate(zip(vs, es, txts)):
            tx = (v + e + off) if v >= 0 else (v - e - off)
            ax.text(tx, i, txt, va="center", ha="left" if v >= 0 else "right", fontsize=tfs, color="#0F172A")
    else:
        ax.bar(idx, vs, yerr=es if errs else None, color=cols, edgecolor="#1E293B", linewidth=0.8, width=0.58, capsize=3, error_kw={"lw": 1.0, "ecolor": "#334155"})
        if mixed:
            ax.axhline(0, color="#475569", linewidth=0.9)
        ax.set_xticks(idx)
        ax.set_xticklabels(labels)
        ax.set_ylabel(xlabel)
        lo = min(0.0, min(v - e for v, e in zip(vs, es))) - (span * 0.25 if mixed else 0.0)
        hi = max(0.0, max(v + e for v, e in zip(vs, es))) + span * 0.28
        ax.set_ylim(lo, hi)
        for i, (v, e) in enumerate(zip(vs, es)):
            st = (stars[i] if stars and i < len(stars) and stars[i] else "")
            txt = (f"{v:.2f}±{e:.2f}" if errs else f"{v:.2f}") + (f"\n{st}" if st else "")
            ty = (v + e + span * 0.04) if v >= 0 else (v - e - span * 0.04)
            ax.text(i, ty, txt, ha="center", va="bottom" if v >= 0 else "top", fontsize=8.4, color="#0F172A")
    if title:
        ax.set_title(title, fontweight="bold", pad=8)
    ax.grid(axis="x" if horizontal else "y", linestyle=":", alpha=0.35, color="#94A3B8")
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, ax


def grouped_bar_panel(groups, series_dict, errs_dict=None, stars_dict=None, ylabel="", baseline=None, title="", figsize=(6.8, 3.4), colors=None):
    """Zero-lock-in publication grouped-bar starter (handles signed/negative bars, no baseline ns)."""
    import numpy as np
    names = list(series_dict.keys())
    cjk = any(ord(c) > 11903 for s in list(groups) + names + [ylabel, title] for c in str(s))
    fig, ax = _mpl_init(figsize, cjk)
    ns_s, ng = len(names), len(groups)
    bw = min(0.26, 0.78 / max(1, ns_s))
    xs = np.arange(ng)
    dcols = ["#94A3B8", "#B91C1C", "#EA8C2E", "#0072B2", "#009E73", "#CC79A7"]
    cols = [colors.get(nm, dcols[i % len(dcols)]) for i, nm in enumerate(names)] if isinstance(colors, dict) else (list(colors) if colors else dcols)
    parsed = []
    ymin, ymax = 0.0, 0.0
    for si, nm in enumerate(names):
        vs = [float(v) for v in series_dict[nm]]
        has_e = bool(errs_dict and nm in errs_dict)
        es = [abs(float(e)) for e in errs_dict[nm]] if has_e else [0.0] * ng
        is_base = baseline is not None and all(abs(v - baseline) < 1e-6 for v in vs)
        offs = xs + (si - (ns_s - 1) / 2.0) * bw
        for v, e in zip(vs, es):
            ymin = min(ymin, v - e)
            ymax = max(ymax, v + e)
        parsed.append((si, nm, offs, vs, es, has_e, is_base))
    span = max(1.0, ymax - ymin)
    pad = max(0.06, span * 0.032)
    for si, nm, offs, vs, es, has_e, is_base in parsed:
        ax.bar(offs, vs, width=bw * 0.92, yerr=es if has_e else None, color=cols[si % len(cols)], edgecolor="#1E293B", linewidth=0.8, capsize=2.8, label=nm, error_kw={"lw": 0.95, "ecolor": "#1E293B"})
        sts = stars_dict.get(nm) if stars_dict else None
        for gi, (x0, v, e) in enumerate(zip(offs, vs, es)):
            st = "" if is_base else (sts[gi] if sts and gi < len(sts) and sts[gi] else "")
            if v >= 0:
                lbl = (f"{st}\n{v:.2f}\n±{e:.2f}" if (st and has_e) else (f"{v:.2f}\n±{e:.2f}" if has_e else (f"{st}\n{v:.2f}" if st else f"{v:.2f}")))
                ax.text(x0, v + e + pad, lbl, ha="center", va="bottom", fontsize=7.8, color="#0F172A", bbox={"fc": "#FFFFFF", "ec": "none", "alpha": 0.82, "pad": 0.6})
            else:
                lbl = (f"{v:.2f}\n±{e:.2f}\n{st}" if (st and has_e) else (f"{v:.2f}\n±{e:.2f}" if has_e else (f"{v:.2f}\n{st}" if st else f"{v:.2f}")))
                ax.text(x0, v - e - pad, lbl, ha="center", va="top", fontsize=7.8, color="#0F172A", bbox={"fc": "#FFFFFF", "ec": "none", "alpha": 0.82, "pad": 0.6})
    if ymin < 0:
        ax.axhline(0, color="#334155", linewidth=0.95, zorder=2)
    if baseline is not None:
        ax.axhline(baseline, color="#64748B", linestyle="--", linewidth=0.95, zorder=1)
    ax.set_xticks(xs)
    ax.set_xticklabels(groups)
    ax.set_ylabel(ylabel)
    if ymin < 0:
        ax.set_ylim(ymin - span * 0.36, max(0.5, ymax + span * 0.36))
    else:
        ax.set_ylim(0, max(1.5, ymax * 1.36))
    ax.legend(frameon=False, ncol=min(3, ns_s), loc="lower center", bbox_to_anchor=(0.5, 1.01), fontsize=8.8)
    if title:
        ax.set_title(title, fontweight="bold", pad=28)
    ax.grid(axis="y", linestyle=":", alpha=0.35, color="#94A3B8")
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, ax


def line_scatter_panel(x, series_dict, errs_dict=None, xlabel="", ylabel="", xlog=False, title="", figsize=(5.2, 3.4), colors=None, markers=None):
    """Zero-lock-in publication time-course / dose-response starter returning (fig, ax)."""
    names = list(series_dict.keys())
    cjk = any(ord(c) > 11903 for s in names + [xlabel, ylabel, title] for c in str(s))
    fig, ax = _mpl_init(figsize, cjk)
    dcols, dmks = PALETTE["okabe_ito"], ["o", "s", "^", "D", "v"]
    for i, nm in enumerate(names):
        ys = [float(v) for v in series_dict[nm]]
        es = [float(e) for e in errs_dict[nm]] if errs_dict and nm in errs_dict else None
        col = colors.get(nm, dcols[i % len(dcols)]) if isinstance(colors, dict) else (colors[i % len(colors)] if colors else dcols[i % len(dcols)])
        mk = markers.get(nm, dmks[i % 5]) if isinstance(markers, dict) else (markers[i % len(markers)] if markers else dmks[i % 5])
        if es:
            ax.errorbar(x, ys, yerr=es, fmt=f"-{mk}", color=col, linewidth=1.7, markersize=5.0, capsize=3, label=nm)
        else:
            ax.plot(x, ys, f"-{mk}", color=col, linewidth=1.7, markersize=5.0, label=nm)
    if xlog:
        ax.set_xscale("log")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if len(names) > 1:
        ax.legend(frameon=False, fontsize=8.8)
    if title:
        ax.set_title(title, fontweight="bold", pad=8)
    ax.grid(True, linestyle=":", alpha=0.35, color="#94A3B8")
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, ax


def colorbar_svg(x, y, w=200, h=12, vlim=3.5, label="log2FC", na_swatch=False, na_label="NA (unmeasured)"):
    lim = abs(float(vlim)) or 1.0
    parts = [
        f'<g data-legend-group="quant">'
        f'<text x="{x:g}" y="{y - 5.5:.1f}" font-size="10.2" font-weight="600" fill="#334155">{fmt_chem(label, 10.2)}</text>'
        f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="2.5" fill="url(#grad-rdbu)" stroke="#64748B" stroke-width="0.8"/>'
        f'<text x="{x:g}" y="{y + h + 12.5:.1f}" text-anchor="start" font-size="9.6" fill="#475569">-{lim:g}</text>'
        f'<text x="{x + w / 2:.1f}" y="{y + h + 12.5:.1f}" text-anchor="middle" font-size="9.6" fill="#475569">0</text>'
        f'<text x="{x + w:g}" y="{y + h + 12.5:.1f}" text-anchor="end" font-size="9.6" fill="#475569">+{lim:g}</text>'
        f"</g>"
    ]
    if na_swatch:
        ny = y + h + 20.0
        parts.append(
            f'<g data-legend-group="is_na">'
            f'<rect x="{x:g}" y="{ny:.1f}" width="22" height="12" rx="2.5" fill="url(#pat-na-hatch)" stroke="#94A3B8" stroke-width="0.9" stroke-dasharray="3,2"/>'
            f'<text x="{x + 28:.1f}" y="{ny + 9.8:.1f}" font-size="9.8" fill="#475569">{fmt_chem(na_label, 9.8)}</text></g>'
        )
    return "".join(parts)


def legend_svg(x, y, polarities=None, directness=None, badges=None, cols=4, col_w=168, row_h=22, title="", lang="en", max_w=None):
    """Emit a 1:1 synchronized polarity/directness/badge legend matching edge_svg()."""
    ls = str(lang or "en").lower()
    zh = ls.startswith("zh")
    bi = "zh-en" in ls or "bi" in ls
    pick = lambda en, cn: f"{en} / {cn}" if bi else (cn if zh else en)
    lbls = []
    for pol in polarities or ():
        pk = str(pol).lower()
        if pk in _POL_SPEC:
            lbls.append(pick(_POL_SPEC[pk][4], _POL_SPEC[pk][5]))
    for dr in directness or ():
        en_l, cn_l = _DIR_LABEL.get(str(dr).lower(), (str(dr), str(dr)))
        lbls.append(pick(en_l, cn_l))
    bmap = {"na": ("NA (unmeasured)", "未测得 (NA)"), "is_na": ("NA (unmeasured)", "未测得 (NA)"),
            "lof": ("Loss-of-function", "功能缺失 (LOF)"), "ptm": ("PTM / phospho", "翻译后修饰"),
            "conflict": ("Source conflict", "来源数据冲突")}
    for bg in badges or ():
        if str(bg).lower() in bmap:
            lbls.append(pick(*bmap[str(bg).lower()]))
    max_lw = max((text_w(s, 10.2) for s in lbls), default=80.0)
    eff_col_w = max(float(col_w), round(max_lw + 54.0, 1))
    cols = max(1, int(cols))
    if max_w is not None and max_w > eff_col_w:
        cols = max(1, min(cols, int(float(max_w) // eff_col_w)))
    parts = []
    cy = float(y)
    if title:
        parts.append(f'<text x="{x:g}" y="{cy:.1f}" font-size="10.8" font-weight="700" fill="#0F172A">{fmt_chem(title, 10.8)}</text>')
        cy += 16.5
    idx = 0
    for pol in polarities or ():
        pk = str(pol).lower()
        if pk not in _POL_SPEC:
            continue
        col, ms_id, me_id, def_dash, en_l, cn_l = _POL_SPEC[pk]
        gx = x + (idx % cols) * eff_col_w
        gy = cy + (idx // cols) * row_h
        msa = f' marker-start="url(#{ms_id})"' if ms_id else ""
        mea = f' marker-end="url(#{me_id})"' if me_id else ""
        dsa = f' stroke-dasharray="{def_dash}"' if def_dash else ""
        parts.append(
            f'<line x1="{gx + 4:.1f}" y1="{gy:.1f}" x2="{gx + 34:.1f}" y2="{gy:.1f}" '
            f'stroke="{col}" stroke-width="1.8"{dsa}{msa}{mea}/>'
            f'<text x="{gx + 42:.1f}" y="{gy + 3.6:.1f}" font-size="10.2" fill="#334155">{esc(pick(en_l, cn_l))}</text>'
        )
        idx += 1
    for dr in directness or ():
        dk = str(dr).lower()
        dash = _DIR_DASH.get(dk, "")
        en_l, cn_l = _DIR_LABEL.get(dk, (dr, dr))
        gx = x + (idx % cols) * eff_col_w
        gy = cy + (idx // cols) * row_h
        dsa = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(
            f'<line x1="{gx + 4:.1f}" y1="{gy:.1f}" x2="{gx + 34:.1f}" y2="{gy:.1f}" '
            f'stroke="#334155" stroke-width="1.7"{dsa}/>'
            f'<text x="{gx + 42:.1f}" y="{gy + 3.6:.1f}" font-size="10.2" fill="#334155">{esc(pick(en_l, cn_l))}</text>'
        )
        idx += 1
    for bg in badges or ():
        bk = str(bg).lower()
        gx = x + (idx % cols) * eff_col_w
        gy = cy + (idx // cols) * row_h
        if bk in ("na", "is_na"):
            parts.append(
                f'<g data-legend-group="is_na"><rect x="{gx + 6:.1f}" y="{gy - 6.5:.1f}" width="24" height="13" rx="2.5" '
                f'fill="url(#pat-na-hatch)" stroke="#94A3B8" stroke-dasharray="3,2"/>'
                f'<text x="{gx + 42:.1f}" y="{gy + 3.6:.1f}" font-size="10.2" fill="#334155">{esc(pick("NA (unmeasured)", "未测得 (NA)"))}</text></g>'
            )
        elif bk == "lof":
            parts.append(
                f'<g data-legend-group="lof"><rect x="{gx + 4:.1f}" y="{gy - 7.5:.1f}" width="32" height="15" rx="3" '
                f'fill="#FEF2F2" stroke="#B91C1C" stroke-dasharray="3,2"/>'
                f'<text x="{gx + 20:.1f}" y="{gy + 3.3:.1f}" text-anchor="middle" font-size="9.6" font-weight="700" fill="#991B1B">LOF</text>'
                f'<text x="{gx + 42:.1f}" y="{gy + 3.6:.1f}" font-size="10.2" fill="#334155">{esc(pick("Loss-of-function", "功能缺失 (LOF)"))}</text></g>'
            )
        elif bk == "ptm":
            parts.append(
                f'<g data-legend-group="ptm"><rect x="{gx + 8:.1f}" y="{gy - 7.5:.1f}" width="22" height="15" rx="7.5" '
                f'fill="#FEF3C7" stroke="#D97706"/>'
                f'<text x="{gx + 19:.1f}" y="{gy + 3.3:.1f}" text-anchor="middle" font-size="9.6" font-weight="700" fill="#92400E">P</text>'
                f'<text x="{gx + 42:.1f}" y="{gy + 3.6:.1f}" font-size="10.2" fill="#334155">{esc(pick("PTM / phospho", "翻译后修饰"))}</text></g>'
            )
        elif bk == "conflict":
            parts.append(
                f'<g data-legend-group="conflict"><circle cx="{gx + 19:.1f}" cy="{gy:.1f}" r="7.5" fill="#FEF3C7" stroke="#B45309"/>'
                f'<text x="{gx + 19:.1f}" y="{gy + 3.3:.1f}" text-anchor="middle" font-size="9.6" font-weight="700" fill="#92400E">!</text>'
                f'<text x="{gx + 42:.1f}" y="{gy + 3.6:.1f}" font-size="10.2" fill="#334155">{esc(pick("Source conflict", "来源数据冲突"))}</text></g>'
            )
        idx += 1
    return f'<g data-legend-group="polarity">{"".join(parts)}</g>'


def _embed(raw, x, y, w, h, prefix, kind, fix_font=False):
    _MC[0] += 1
    sm = search(r"(?is)<svg\b([^>]*)>(.*)</svg>", raw)
    if not sm:
        return ""
    hd, cp = sm[1], sub(r"\W+", "_", prefix or kind)
    m_vb = search(r'(?i)viewBox=["\']([^"\']+)', hd)
    if m_vb:
        vb = m_vb[1]
    else:
        vb = "0 0 " + " ".join(
            m[1] if (m := search(rf'(?i)(?<![\w-]){a}=["\']([\d.]+)', hd)) else f"{fb:g}"
            for a, fb in (("width", w), ("height", h))
        )
    p = f"{kind}_{cp}_{_MC[0]}_"
    s = sub(r"(?is)<metadata.*?</metadata>", "", sm[2])
    im = {o: f"{p}{o}" for o in re.findall(r'(?<![\w-])id=["\']([^"\']+)', s)}
    _rid = lambda m: m[1] + im.get(m[2], m[2])
    s = sub(r'((?<![\w-])id=["\']|\b(?:xlink:)?href=["\']#|url\(["\']?#)([^)"\']+)', _rid, s)
    if fix_font:
        s = sub(r"(font-family\s*:\s*)[^;\"}\n]+", r"\1" + FONT_SANS, s)
        s = sub(r"((?<![\w-])font\s*:\s*(?:(?:italic|oblique|bold|\d{3})\s+)*[\d.]+(?:px|pt|em|rem)(?:/[\d.]+(?:px|pt|em|%)?)?\s+)[^;\"}\n]+", r"\1" + FONT_SANS, s)
    s = sub(
        r"(?is)<style[^>]*>(.*?)</style>",
        lambda m: "<style>"
        + sub(
            r"([^}{]+)(\{[^{}]*\})",
            lambda r: r[0]
            if "@" in r[1]
            else ",".join(f"#{p}r {q}" for u in sub(r"(#)([\w-]+)", _rid, r[1]).split(",") if (q := u.strip())) + r[2],
            m[1],
        )
        + "</style>",
        s,
    )
    return (
        f'<svg id="{p}r" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" '
        f'viewBox="{esc(vb)}" preserveAspectRatio="xMidYMid meet">{s}</svg>'
    )


def embed_mpl(fig, x, y, w, h, prefix="mpl", lang="auto"):
    from matplotlib import rc_context, text

    zh = "zh" in str(lang).lower() or (
        lang == "auto" and any(ord(c) > 11903 for t in fig.findobj(text.Text) for c in t.get_text())
    )
    nf = FONT_SANS.replace("'", "").split(", ")[:-1]
    with rc_context({
        "svg.fonttype": "none",
        "svg.hashsalt": f"bio-pathway-{sub(r'[^a-zA-Z0-9_-]', '', str(prefix or 'mpl'))}-{_MC[0] + 1}",
        "axes.unicode_minus": False,
        "font.family": "sans-serif",
        "font.sans-serif": nf[4:] + nf[:4] if zh else nf,
    }):
        buf = io.BytesIO()
        fig.savefig(buf, format="svg", bbox_inches="tight", facecolor="none", metadata={"Date": None, "Creator": None})
    return _embed(buf.getvalue().decode("utf-8"), x, y, w, h, prefix, "m", True)


def embed_svg(svg_source, x, y, w, h, prefix="emb"):
    s = str(svg_source or "")
    p = "<" not in s and Path(s)
    return _embed(p.read_text("utf-8") if p and p.is_file() else s, x, y, w, h, prefix, "e")


def wrap_svg(
    w, h, body, defs=None, meta=None, case_id="", title="", subtitle="",
    lang="auto", default_source_ref="", quant_label=None, quant_vlim=None,
):
    attrs = "".join(
        f' data-{k.replace("_", "-")}="{esc(v)}"'
        for k, v in (
            ("case_id", case_id), ("title", title), ("subtitle", subtitle),
            ("lang", lang), ("default_source_ref", default_source_ref),
            ("quant_label", quant_label), ("quant_vlim", quant_vlim),
        )
        if v not in (None, "")
    )
    ms = f'\n<metadata id="bio-meta">{esc(json.dumps(meta, ensure_ascii=False))}</metadata>' if meta is not None else ""
    df = defs_bundle(quant_vlim) if defs is None else _dedup_defs(defs)
    def_ids = set(re.findall(r'(?<![\w-])id=["\']([^"\']+)', df))
    if meta is not None:
        def_ids.add("bio-meta")
    bd = sub(
        r'(?is)(data-label=")([^"]*)(")',
        lambda m: m[1] + sub(r"(?i)(?:&lt;|<)/?(?:i|em|b|strong|sub|sup)(?:&gt;|>)", "", m[2]) + m[3],
        str(body or ""),
    )
    bd = _fix_zero_halos(bd)
    bd = _fix_style_fonts(
        sub(r"(?is)(<text\b[^>]*?(?<!/)>)(.*?)(</text>)", lambda m: m[1] + _fmt(m[2]) + m[3], bd)
    )
    has_bg = bool(search(r'(?<![\w-])id=["\']canvas-bg["\']', bd))
    if not has_bg:
        def_ids.add("canvas-bg")
    bd = _dedup_body_ids(bd, def_ids)
    bg = "" if has_bg else '<rect id="canvas-bg" width="100%" height="100%" fill="#FFFFFF"/>\n'
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{w:g}" height="{h:g}" viewBox="0 0 {w:g} {h:g}" font-family="{FONT_SANS}"{attrs}>'
        f"{ms}\n{df}\n{bg}{bd}\n</svg>\n"
    )


def _seg_hits_aabb(p0, p1, bx, by, bw, bh, shrink=2.0):
    x0, y0 = bx - bw / 2.0 + shrink, by - bh / 2.0 + shrink
    x1, y1 = bx + bw / 2.0 - shrink, by + bh / 2.0 - shrink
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


class Fig:
    """Thin coordinate-registry & semantic-layer container over stateless svg_defs helpers.

    No layout solver: every coordinate passed by the caller is preserved verbatim.
    """

    _ORDER = ("compartments", "membranes", "edges", "nodes", "edge-labels", "charts", "legend")

    def __init__(self, w=1460, h=900, vlim=3.5, default_sr="", case_id="", title="", subtitle="", lang="auto", quant_label="log2FC"):
        self.w, self.h, self.vlim = float(w), float(h), float(vlim)
        self.default_sr, self.case_id = default_sr, case_id
        self.title, self.subtitle, self.lang, self.quant_label = title, subtitle, lang, quant_label
        self.layers = {k: [] for k in ("header",) + self._ORDER}
        self.boxes, self.box_kinds, self.edge_mids, self.membranes = {}, {}, {}, []
        self._pending_panels, self._pending_bilayers, self._pending_edges, self._pending_cof, self._pending_cb, self._pending_leg = [], [], [], [], [], []
        self._note_boxes, self._rec_label_boxes = [], []
        self._pols, self._dirs, self._badges, self._extra_markers = [], [], [], []
        self._has_fc, self._cb_na_drawn = False, False

    def _track(self, lst, val):
        if val and val not in lst:
            lst.append(val)

    def _sr(self, sr):
        return sr if sr else self.default_sr

    def add(self, layer, svg_xml):
        k = layer if layer in self.layers else "nodes"
        if svg_xml:
            self.layers[k].append(str(svg_xml))
        return self

    def register(self, eid, cx, cy, w, h, shape="rect", kind="protein"):
        self.boxes[str(eid)] = (float(cx), float(cy), float(w), float(h), str(shape))
        self.box_kinds[str(eid)] = str(kind or "protein").lower()
        return self

    def header(self, title, subtitle="", x=28, y=34, title_fs=19.5, sub_fs=11.0, sub=None):
        st = subtitle if subtitle else (sub or "")
        self.title = self.title or title
        self.subtitle = self.subtitle or st
        return self.add("header", header_svg(title, st, x, y, title_fs, sub_fs))

    def panel(self, x, y, w, h, letter="", title="", subtitle="", rx=12, fill="#FFFFFF", stroke="#CBD5E1", badge_fill="#0F172A"):
        self._pending_panels.append([float(x), float(y), float(w), float(h), letter, title, subtitle, rx, fill, stroke, badge_fill])
        return self

    def _clamp_in_panel(self, x, y, w, h):
        x, y, w, h = float(x), float(y), float(w), float(h)
        for pp in self._pending_panels:
            px, py, pw, ph, _let, title, sub = pp[0], pp[1], pp[2], pp[3], pp[4], pp[5], pp[6]
            if not (title or sub):
                continue
            hdr = 49.0 if sub else 34.0
            if px - 2.0 <= x and x + w <= px + pw + 2.0 and py <= y < py + hdr and y + h > py + hdr + 24.0:
                ny = py + hdr
                h = max(24.0, (y + h) - ny)
                y = ny
        return x, y, w, h

    def comp(self, cid, x, y, w, h, label="", kind="cytosol", fill=None, stroke=None, rx=12, label_pos="tl", dashed=False, sr=""):
        x, y, w, h = self._clamp_in_panel(x, y, w, h)
        return self.add("compartments", comp_svg(cid, x, y, w, h, label, kind, fill, stroke, rx, label_pos, dashed, self._sr(sr)))

    def mito(self, x, y, w, h, cid="mito", label="Mitochondrion", sr="", label_pos="bl"):
        x, y, w, h = self._clamp_in_panel(x, y, w, h)
        return self.add("compartments", mito_svg(x, y, w, h, cid, label, self._sr(sr), label_pos))

    def nucleus(self, x, y, w, h, cid="nucleus", label="Nucleus", shape="rect", sr="", label_pos="tl"):
        x, y, w, h = self._clamp_in_panel(x, y, w, h)
        return self.add("compartments", nucleus_svg(x, y, w, h, cid, label, shape, self._sr(sr), label_pos))

    def dna(self, x, y, w, tss_x=None, direction=1, label="", genes=None, color="#4F46E5"):
        return self.add("nodes", dna_locus_svg(x, y, w, tss_x, direction, label, genes, color))

    def bilayer(self, x, y, length, orient="h", h=20, label="", sr="", mid=""):
        v = str(orient or "h")[0] in "vV"
        self.membranes.append((float(x), float(y), float(length), "v" if v else "h", float(h)))
        self._pending_bilayers.append((float(x), float(y), float(length), "v" if v else "h", float(h), label, self._sr(sr), mid))
        return self

    def node(self, eid, x, y, w, h, label, sub="", kind="protein", **kw):
        if "italic_label" in kw:
            kw["italic"] = bool(kw.pop("italic_label") or kw.get("italic", False))
        kw.setdefault("vlim", self.vlim)
        kw["sr"] = self._sr(kw.get("sr", ""))
        if kw.get("is_na"):
            self._track(self._badges, "na")
        if kw.get("lof"):
            self._track(self._badges, "lof")
        if kw.get("ptm"):
            self._track(self._badges, "ptm")
        if kw.get("conflict"):
            self._track(self._badges, "conflict")
        if _safe_flt(kw.get("log2fc")) is not None and not kw.get("is_na"):
            self._has_fc = True
        _, _, eff_h, _ = _node_lines_and_h(h, label, sub, kw.get("log2fc"), kw.get("is_na", False), kw.get("italic", False), kind, kw.get("fs", 12.0), kw.get("show_fc", True))
        sh = "hex" if str(kind or "").lower() in ("drug", "tf") else "rect"
        self.register(eid, x, y, w, eff_h, sh, kind)
        return self.add("nodes", node_svg(eid, x, y, w, eff_h, label, sub, kind, **kw))

    def receptor(self, eid, x, y, label="", kind="dimer", orient="auto", **kw):
        ori = str(orient or "auto").lower()
        if ori == "auto":
            best, best_d = "v", 1e9
            for bx, by, blen, bori, bh in self.membranes:
                if bori == "h" and bx - 16 <= x <= bx + blen + 16:
                    d = abs(y - (by + bh / 2.0))
                    if d <= 42 and d < best_d:
                        best, best_d = "v", d
                elif bori == "v" and by - 16 <= y <= by + blen + 16:
                    d = abs(x - (bx + bh / 2.0))
                    if d <= 42 and d < best_d:
                        best, best_d = "h", d
            ori = best
        horiz = ori.startswith("h")
        kd = str(kind or "dimer").lower()
        rw = float(kw.get("w") if kw.get("w") is not None else (46 if horiz else (32 if kd == "y" else 30)))
        rh = float(kw.get("h") if kw.get("h") is not None else (24 if horiz else (40 if kd == "y" else 48)))
        kw.setdefault("vlim", self.vlim)
        kw["sr"] = self._sr(kw.get("sr", ""))
        if kw.get("is_na"):
            self._track(self._badges, "na")
        if kw.get("lof"):
            self._track(self._badges, "lof")
        if kw.get("ptm"):
            self._track(self._badges, "ptm")
        if kw.get("conflict"):
            self._track(self._badges, "conflict")
        if _safe_flt(kw.get("log2fc")) is not None and not kw.get("is_na"):
            self._has_fc = True
        ek = "drug" if kd == "y" else ("transporter" if kd == "channel" else "receptor")
        self.register(eid, x, y, rw, rh, "rect", ek)
        if label:
            side = str(kw.get("label_side") or "auto").lower()
            if side == "auto":
                side = "top"
            if side != "inside":
                rfs = max(9.4, float(kw.get("fs") or 10.2))
                lw = max(14.0, text_w(str(label), rfs) + 9.0)
                lh = max(11.0, rfs * 1.18 + 4.4)
                if side == "top":
                    lcx, lcy = float(x), float(y) - rh / 2.0 - 7.0 - rfs * 0.32
                elif side == "bottom":
                    lcx, lcy = float(x), float(y) + rh / 2.0 + 14.5 - rfs * 0.32
                elif side == "left":
                    lcx, lcy = float(x) - rw / 2.0 - 7.0 - lw / 2.0 + 4.5, float(y) + 3.4 - rfs * 0.32
                else:
                    lcx, lcy = float(x) + rw / 2.0 + 7.0 + lw / 2.0 - 4.5, float(y) + 3.4 - rfs * 0.32
                self._rec_label_boxes.append((str(eid), lcx, lcy, lw, lh))
        return self.add("nodes", receptor_svg(eid, x, y, label, kind, ori, **kw))

    def domain_bar(self, eid, x, y, w, length, domains, lollipops=None, h=24, label="", unit="aa", sr=""):
        self.register(eid, x + w / 2.0, y + h / 2.0, w, h, "rect", "protein")
        return self.add("nodes", domain_bar_svg(eid, x, y, w, length, domains, lollipops, h, label, unit, self._sr(sr)))

    def _resolve(self, ref):
        if isinstance(ref, (tuple, list)) and len(ref) >= 2:
            return float(ref[0]), float(ref[1]), 2.0, 2.0, "rect", ""
        key = str(ref)
        if key in self.boxes:
            return (*self.boxes[key], key)
        if key in self.edge_mids:
            mx, my = self.edge_mids[key]
            return mx, my, 4.0, 4.0, "rect", key
        raise KeyError(f"Fig.edge unknown endpoint {ref!r}; register node/receptor/edge first")

    def _obstacle_hits(self, x0, y0, x1, y1, sx, sy, ex, ey, curve, skip_ids, pol, label=""):
        obs = [
            (nid, bx, by, bw, bh)
            for nid, (bx, by, bw, bh, _) in self.boxes.items()
            if nid not in skip_ids
            and not (pol in ("translocation", "conversion") and self.box_kinds.get(nid) in ("transporter", "channel", "receptor"))
        ] + [
            (nid, bx, by, bw, bh)
            for nid, bx, by, bw, bh in self._rec_label_boxes
            if nid not in skip_ids
        ]
        if not obs:
            return 0
        if not curve:
            pts = [(sx, sy), ((sx + ex) / 2.0, (sy + ey) / 2.0), (ex, ey)]
            segs = [((sx, sy), (ex, ey))]
            mid = pts[1]
        else:
            d = hypot(x1 - x0, y1 - y0) or 1.0
            cx = (x0 + x1) / 2.0 - (y1 - y0) / d * curve
            cy = (y0 + y1) / 2.0 + (x1 - x0) / d * curve
            pts = [
                ((1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t ** 2 * ex, (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t ** 2 * ey)
                for t in (0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)
            ]
            segs = list(zip(pts, pts[1:]))
            mid = pts[4]
        pad_b = 28.0
        lbl_pad = max(36.0, text_w(label, 10.0) / 2.0 + 16.0) if label else 34.0
        oob = 100 if (
            any(px < pad_b or px > self.w - pad_b or py < pad_b or py > self.h - pad_b for px, py in pts)
            or mid[0] < lbl_pad or mid[0] > self.w - lbl_pad or mid[1] < 32.0 or mid[1] > self.h - 32.0
        ) else 0
        hits = oob
        for _, bx, by, bw, bh in obs:
            if any(_seg_hits_aabb(p0, p1, bx, by, bw, bh) for p0, p1 in segs):
                hits += 1
        return hits

    def _emit_edge(self, eid, src, dst, pol, dr, label, curve, pad, lw, color, label_dx, label_dy, pts, sr):
        if pts and len(pts) >= 1:
            x0 = y0 = w0 = h0 = x1 = y1 = w1 = h1 = 0.0
            sh0 = sh1 = "rect"
            s_id = src if isinstance(src, str) else ""
            d_id = dst if isinstance(dst, str) else ""
            if self._ready(src):
                x0, y0, w0, h0, sh0, s_id = self._resolve(src)
            if self._ready(dst):
                x1, y1, w1, h1, sh1, d_id = self._resolve(dst)
            p_el, l_el, mx, my = _edge_parts(
                eid, x0, y0, w0, h0, x1, y1, w1, h1, s_id, d_id, pol, dr, label,
                0, pad, lw, color, sh0, sh1, label_dx, label_dy, pts, sr, _extra_defs=self._extra_markers,
            )
            self.edge_mids[str(eid)] = (mx, my)
        else:
            x0, y0, w0, h0, sh0, s_id = self._resolve(src)
            x1, y1, w1, h1, sh1, d_id = self._resolve(dst)
            ep = max(float(pad), 6.0) if pol == "inhibition" else float(pad)
            eff_curve = float(curve or 0)
            dk = dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=ep, curve=eff_curve, shape0=sh0, shape1=sh1)
            if eff_curve == 0.0 and len(self.boxes) > 2:
                skip = {s_id, d_id}
                h_cur = self._obstacle_hits(x0, y0, x1, y1, dk["sx"], dk["sy"], dk["ex"], dk["ey"], 0.0, skip, pol, label)
                if h_cur > 0:
                    best = (h_cur, 0.0, dk)
                    for cand in (58.0, -58.0, 96.0, -96.0, 140.0, -140.0, 190.0, -190.0, 245.0, -245.0):
                        dk_c = dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=ep, curve=cand, shape0=sh0, shape1=sh1)
                        hc = self._obstacle_hits(x0, y0, x1, y1, dk_c["sx"], dk_c["sy"], dk_c["ex"], dk_c["ey"], cand, skip, pol, label)
                        if hc < best[0]:
                            best = (hc, cand, dk_c)
                            if hc == 0:
                                break
                    eff_curve, dk = best[1], best[2]
            eff_ldx, eff_ldy = float(label_dx or 0), float(label_dy or 0)
            if label and eff_ldx == 0.0 and eff_ldy == 0.0 and self.boxes:
                lmx, lmy = dk["mx"], dk["my"]
                lhw, lhh = max(12.0, text_w(label, 10.0) / 2.0 + 5.5), 9.0

                def _lhits(lx, ly):
                    if lx - lhw < 16.0 or lx + lhw > self.w - 16.0 or ly - lhh < 16.0 or ly + lhh > self.h - 16.0:
                        return 100
                    hits_b = sum(
                        1 for _, (bx, by, bw, bh, _) in self.boxes.items()
                        if min(lx + lhw, bx + bw / 2.0 + 2.0) > max(lx - lhw, bx - bw / 2.0 - 2.0)
                        and min(ly + lhh, by + bh / 2.0 + 2.0) > max(ly - lhh, by - bh / 2.0 - 2.0)
                    )
                    hits_r = sum(
                        1 for _, bx, by, bw, bh in self._rec_label_boxes
                        if min(lx + lhw, bx + bw / 2.0 + 2.0) > max(lx - lhw, bx - bw / 2.0 - 2.0)
                        and min(ly + lhh, by + bh / 2.0 + 2.0) > max(ly - lhh, by - bh / 2.0 - 2.0)
                    )
                    return hits_b + hits_r

                if (lh0 := _lhits(lmx, lmy)) > 0:
                    sx_d = 1.0 if (eff_curve < 0 and (y1 - y0) >= 0) or (eff_curve > 0 and (y1 - y0) < 0) else -1.0
                    vy1 = max(20.0, max(h0, h1) / 2.0 + 14.0)
                    c_offs = [(0.0, -vy1), (0.0, vy1), (0.0, -vy1 - 14.0), (0.0, vy1 + 14.0), (sx_d * (lhw + 8.0), 0.0), (-sx_d * (lhw + 8.0), 0.0)]
                    if abs(y1 - y0) > abs(x1 - x0):
                        c_offs = [(sx_d * (lhw + 8.0), 0.0), (-sx_d * (lhw + 8.0), 0.0), (0.0, -vy1), (0.0, vy1)]
                    best_l = (lh0, 0.0, 0.0)
                    for cdx, cdy in c_offs:
                        ch = _lhits(lmx + cdx, lmy + cdy)
                        if ch < best_l[0]:
                            best_l = (ch, cdx, cdy)
                            if ch == 0:
                                break
                    eff_ldx, eff_ldy = best_l[1], best_l[2]
            p_el, l_el, mx, my = _edge_parts(
                eid, x0, y0, w0, h0, x1, y1, w1, h1, s_id, d_id, pol, dr, label,
                eff_curve, pad, lw, color, sh0, sh1, eff_ldx, eff_ldy, None, sr, _extra_defs=self._extra_markers,
            )
            self.edge_mids[str(eid)] = (mx, my)
        self.add("edges", p_el)
        if l_el:
            self.add("edge-labels", l_el)
        return self

    def _ready(self, ref):
        return (isinstance(ref, (tuple, list)) and len(ref) >= 2) or str(ref) in self.boxes or str(ref) in self.edge_mids

    def edge(self, eid, src, dst, polarity="activation", directness="direct", label="", curve=0, pad=5, lw=1.8, color=None, label_dx=0, label_dy=0, pts=None, sr=""):
        pol = str(polarity or "activation").lower()
        dr = str(directness or "direct").lower()
        self._track(self._pols, pol)
        if dr in _DIR_DASH and dr != "direct":
            self._track(self._dirs, "direct")
            self._track(self._dirs, dr)
        sr_v = self._sr(sr)
        # Always defer to to_svg() so obstacle-deflection sees ALL registered nodes!
        self._pending_edges.append((eid, src, dst, pol, dr, label, curve, pad, lw, color, label_dx, label_dy, pts, sr_v))
        return self

    def cofactor(self, target_edge=None, label="", side="bottom", offset=26, span=36, color="#475569", sr="", edge_id=None):
        te = edge_id if target_edge is None else target_edge
        sr_v = self._sr(sr)
        if isinstance(te, (tuple, list)) and len(te) >= 2:
            return self.add("edges", cofactor_svg(float(te[0]), float(te[1]), label, side, offset, span, color, sr_v))
        self._pending_cof.append((te, label, side, offset, span, color, sr_v))
        return self

    def mpl(self, fig, x, y, w, h, prefix="mpl", lang="auto"):
        xml = embed_mpl(fig, x, y, w, h, prefix, lang)
        try:
            import matplotlib.pyplot as plt
            plt.close(fig)
        except Exception:
            pass
        return self.add("charts", xml)

    def svg(self, svg_src=None, x=0, y=0, w=400, h=300, prefix="emb", layer="charts", src=None):
        return self.add(layer, embed_svg(src if svg_src is None else svg_src, x, y, w, h, prefix))

    def note(self, x, y, txt, fs=10.0, color="#334155", anchor="start", halo=False, layer="legend"):
        self._note_boxes.append((float(x), float(y) - float(fs), float(y) + 6.0))
        if halo:
            return self.add(layer, edge_label(x, y, txt, fs=fs, color=color, anchor=anchor))
        return self.add(layer, f'<text x="{x:g}" y="{y:g}" text-anchor="{anchor}" font-size="{fs:g}" fill="{esc(color)}">{fmt_chem(txt, fs)}</text>')

    def colorbar(self, x, y, w=200, h=12, vlim=None, label=None, na_swatch=None, na_label="NA (unmeasured)"):
        self._pending_cb.append((x, y, w, h, vlim, label, na_swatch, na_label))
        return self

    def legend(self, x, y, polarities=None, directness=None, badges=None, cols=5, col_w=168, row_h=22, title="", lang=None):
        self._pending_leg.append((x, y, polarities, directness, badges, cols, col_w, row_h, title, lang))
        return self

    def _detect_lang(self):
        if self.lang and str(self.lang).lower() != "auto":
            return self.lang
        txt = " ".join(x for xs in self.layers.values() for x in xs) + f" {self.title} {self.subtitle}"
        has_cjk = bool(search(r"[\u4e00-\u9fff]", txt))
        if not has_cjk:
            return "en"
        has_en = bool(search(r"[A-Za-z]{4,}", self.title or ""))
        return "zh-en" if has_en else "zh"

    def to_svg(self, meta=None, extra_defs=""):
        for bx, by, blen, bori, bh, blbl, bsr, bmid in self._pending_bilayers:
            lf = 0.5
            if blbl and bori == "h" and blen >= 160 and self.boxes:
                hw = max(40.0, text_w(blbl, 10.2) + 16.0) / 2.0
                cy_m = by + bh / 2.0
                margin = min(0.28, (hw + 14.0) / blen)

                def _hits(f):
                    cx_l = bx + blen * f
                    lx0, lx1, ly0, ly1 = cx_l - hw - 6.0, cx_l + hw + 6.0, cy_m - 16.0, cy_m + 16.0
                    return sum(
                        1 for _, (nx, ny, nw, nh, _) in self.boxes.items()
                        if min(lx1, nx + nw / 2.0 + 4.0) > max(lx0, nx - nw / 2.0 - 4.0)
                        and min(ly1, ny + nh / 2.0 + 4.0) > max(ly0, ny - nh / 2.0 - 4.0)
                    )

                if _hits(0.5) > 0:
                    cands = (margin, 1.0 - margin, 0.28, 0.72, 0.5)
                    lf = min(cands, key=_hits)
            self.add("membranes", bilayer_svg(bx, by, blen, bori, bh, blbl, bsr, bmid, label_frac=lf))
        self._pending_bilayers.clear()
        rem = list(self._pending_edges)
        self._pending_edges.clear()
        for _ in range(4):
            nxt = []
            for item in rem:
                if (item[12] and len(item[12]) >= 2) or (self._ready(item[1]) and self._ready(item[2])):
                    self._emit_edge(*item)
                else:
                    nxt.append(item)
            rem = nxt
            if not rem:
                break
        for item in rem:
            self._emit_edge(*item)
        for te, lbl, side, off, span, col, srv in self._pending_cof:
            mx, my = self.edge_mids[str(te)]
            self.add("edge-labels", cofactor_svg(mx, my, lbl, side, off, span, col, srv))
        self._pending_cof.clear()
        cb_rects = []
        for x, y, w, h, vlim, label, na_swatch, na_label in self._pending_cb:
            draw_na = ("na" in self._badges) if na_swatch is None else bool(na_swatch)
            if draw_na:
                self._cb_na_drawn = True
            self.add("legend", colorbar_svg(x, y, w, h, self.vlim if vlim is None else vlim, self.quant_label if label is None else label, draw_na, na_label))
            cb_rects.append((float(x), float(y) - 14.0, float(x) + max(float(w), 180.0), float(y) + float(h) + (34.0 if draw_na else 16.0)))
        self._pending_cb.clear()
        eff_lang = self._detect_lang()
        leg_spans = []
        for x, y, polarities, directness, badges, cols, col_w, row_h, title, lang in self._pending_leg:
            ly = float(y)
            top_pad = 12.0 if title else 5.0
            for cx0, cy0, cx1, cy1 in cb_rects:
                if float(x) < cx1 + 24.0 and float(x) + 260.0 > cx0 - 24.0 and ly - top_pad < cy1 + 10.0 and ly + 40.0 > cy0:
                    ly = max(ly, cy1 + (22.0 if title else 14.0))
            pols = self._pols if polarities is None else polarities
            dirs = self._dirs if directness is None else directness
            bdgs = [b for b in (self._badges if badges is None else badges) if not (self._cb_na_drawn and str(b).lower() in ("na", "is_na"))]
            lg = eff_lang if lang is None or str(lang).lower() == "auto" else lang
            max_w = max(180.0, self.w - float(x) - 16.0)
            lsvg = legend_svg(x, ly, pols, dirs, bdgs, cols, col_w, row_h, title, lg, max_w=max_w)
            n_items = sum(1 for p in (pols or ()) if str(p).lower() in _POL_SPEC) + len(dirs or ()) + len(bdgs or ())
            if n_items:
                # Recompute effective cols matching legend_svg horizontal clamping for height expansion
                bi = "zh-en" in str(lg).lower() or "bi" in str(lg).lower()
                ecw = max(float(col_w), 210.0 if bi else float(col_w))
                ecols = max(1, min(int(cols), int(max_w // ecw))) if max_w > ecw else 1
                nrows = (n_items + ecols - 1) // ecols
                need_h = ly + (16.5 if title else 0.0) + (nrows - 1) * float(row_h) + 22.0
                leg_spans.append((float(x), ly - top_pad, need_h))
                if need_h > self.h:
                    self.h = round(need_h, 1)
            self.add("legend", lsvg)
        self._pending_leg.clear()
        if self._pending_panels:
            p_xmls = []
            for idx_p, pp in enumerate(self._pending_panels):
                px, py, pw, ph = pp[0], pp[1], pp[2], pp[3]
                y_cap = None
                for j_p, op in enumerate(self._pending_panels):
                    if j_p != idx_p and op[1] >= py + ph - 8.0 and min(px + pw, op[0] + op[2]) > max(px, op[0]) + 10.0:
                        y_cap = op[1] - 12.0 if y_cap is None else min(y_cap, op[1] - 12.0)
                max_b = py + ph
                # If a legend/colorbar starts inside this panel's card, expand panel card bottom to cleanly enclose it (and any notes below it in the same column)
                has_in_leg = False
                for lx, ly0, ly1 in leg_spans:
                    if px <= lx <= px + pw - 20.0 and py <= ly0 <= py + ph + 16.0:
                        has_in_leg = True
                        max_b = max(max_b, ly1 + 12.0)
                for cx0, cy0, cx1, cy1 in cb_rects:
                    if px <= cx0 <= px + pw - 20.0 and py <= cy0 <= py + ph + 16.0:
                        has_in_leg = True
                        max_b = max(max_b, cy1 + 12.0)
                if has_in_leg:
                    for nx, ny0, ny1 in self._note_boxes:
                        if px <= nx <= px + pw - 20.0 and py <= ny0 <= max_b + 80.0:
                            max_b = max(max_b, ny1 + 18.0)
                if y_cap is not None:
                    max_b = min(max_b, y_cap)
                if max_b > py + ph:
                    ph = round(max_b - py, 1)
                    if py + ph + 16.0 > self.h:
                        self.h = round(py + ph + 16.0, 1)
                p_xmls.append(panel_svg(px, py, pw, ph, *pp[4:]))
            self.layers["compartments"] = p_xmls + self.layers["compartments"]
            self._pending_panels.clear()
        chunks = list(self.layers["header"])
        for k in self._ORDER:
            if self.layers[k]:
                chunks.append(f'<g id="layer-{k}">{"".join(self.layers[k])}</g>')
        body_s = "\n".join(chunks)
        if not self.default_sr and isinstance(meta, dict):
            raw_sr = meta.get("default_source_ref") or meta.get("sources") or meta.get("source") or ""
            if isinstance(raw_sr, (list, tuple)):
                raw_sr = "; ".join(str(x) for x in raw_sr[:3] if x)
            self.default_sr = str(raw_sr).strip()[:140]
        if self.default_sr:
            sr_attr = f' data-source-ref="{esc(self.default_sr)}"'
            body_s = sub(
                r'(<(?:g|path)\b(?=[^>]*\bdata-(?:entity|edge|compartment)-id=)(?![^>]*\bdata-source-ref=)[^>]*?)(/?>)',
                lambda m: f"{m[1]}{sr_attr}{m[2]}",
                body_s,
            )
        df = defs_bundle(self.vlim, "".join(self._extra_markers) + (extra_defs or ""))
        return wrap_svg(
            self.w, self.h, body_s, defs=df, meta=meta,
            case_id=self.case_id, title=self.title, subtitle=self.subtitle,
            lang=eff_lang, default_source_ref=self.default_sr,
            quant_label=self.quant_label if self._has_fc else None,
            quant_vlim=self.vlim if self._has_fc else None,
        )

