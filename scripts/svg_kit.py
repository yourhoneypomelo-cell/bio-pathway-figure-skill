"""Publication-grade SVG primitives and stateless geometry helpers."""

from __future__ import annotations

import html
import io
import json
import math
import os
import re
import tempfile
from typing import NamedTuple

os.environ["MPLBACKEND"] = "Agg"

FONT_SANS = (
  "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', "
  "'Noto Sans CJK SC', 'Source Han Sans SC', 'WenQuanYi Micro Hei', "
  "'WenQuanYi Zen Hei', 'Noto Sans SC', 'Microsoft YaHei', sans-serif"
)
FONT_MONO = "Consolas, monospace"

_RDBU_STOPS = (
  "2166AC", "4393C3", "92C5DE", "D1E5F0", "F7F7F7",
  "FDDBC7", "F4A582", "D6604D", "B2182B",
)
PALETTE = {
  "compartments": {
    "extracellular": "#F8FAFC", "cytosol": "#F4F7FA",
    "nucleus": "#F1F3FA", "mito": "#FAF2F2", "membrane": "#FDF6E3",
  },
  "nodes": {
    "protein": "#DCEBFA", "enzyme": "#D8F0EA",
    "receptor": "#E8E2F8", "tf": "#FBE5D6", "metabolite": "#E0F2FE",
  },
  "edges": {
    "activation": "#1E293B", "inhibition": "#B91C1C", "catalysis": "#0F766E",
    "binding": "#3730A3", "translocation": "#0369A1", "cleavage": "#B45309",
  },
}
_DATA_KEYS = frozenset({
  "case_id", "title", "subtitle", "lang", "status",
  "default_source_ref", "quant_label", "quant_vlim", "source_refs",
})
_PROMOTER_SKIP = frozenset({"val", "value", "adj", "min", "max", "id", "ref"})
_FONT_NAME_RE = re.compile(
  r"^(?:arial|helvetica|noto\s+sans|source\s+han|microsoft\s+yahei|simhei|dejavu|liberation|sans-serif|wenquanyi|times\s+new\s+roman|calibri|consolas|courier)",
  re.I,
)
_META_KEYS = frozenset({
  "design_decisions", "conflict_notes", "uncertainty",
  "human_confirmation_items", "panels", "exceptions",
})
_MC = 0

class EdgeGeom(NamedTuple):

  sx: float
  sy: float
  ex: float
  ey: float
  mx: float
  my: float
  d: str

def _hex_rgb(color):
  raw = str(color).strip().lstrip("#")
  if len(raw) == 3:
    raw = "".join(c * 2 for c in raw)
  if len(raw) == 6:
    try:
      v = int(raw, 16)
      return (v >> 16) & 255, (v >> 8) & 255, v & 255
    except ValueError:
      pass
  return 241, 245, 249

def _luminance(color):
  return sum(
    w * (c / 3294.6 if c < 11 else ((c / 255.0 + 0.055) / 1.055) ** 2.4)
    for w, c in zip((0.2126, 0.7152, 0.0722), _hex_rgb(color))
  )

def contrast_ratio(fg, bg):
  l1, l2 = _luminance(fg), _luminance(bg)
  return round((max(l1, l2) + 0.05) / (min(l1, l2) + 0.05), 4)

def text_on(bg):
  return "#FFFFFF" if _luminance(bg) <= 0.20 else "#0F172A"

def esc(s):
  return html.escape(str(s), quote=True)

def _hex(color):
  text = str(color).strip()
  return esc(text if text.startswith("#") else f"#{text}")

def _text_w(txt, fs):
  plain = re.sub(r"<[^>]+>|\^|[{}]", "", str(txt))
  return sum(fs * (1.02 if ord(ch) > 127 else 0.54) for ch in plain)

def _rect(x, y, w, h, fill, stroke=None, sw=1.2, rx=0, extra="", op=None, fop=None, dash=None, halo=False):
  st = f' stroke="{esc(stroke)}" stroke-width="{sw:g}"' if stroke else ""
  rd = f' rx="{rx:.1f}"' if rx else ""
  parts = [extra]
  if halo:
    parts.append(' data-halo="1"')
  if op is not None:
    parts.append(f' opacity="{op:g}"')
  if fop is not None:
    parts.append(f' fill-opacity="{fop:g}"')
  if dash:
    parts.append(f' stroke-dasharray="{dash}"')
  return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"{rd} fill="{esc(fill)}"{st}{"".join(parts)}/>'

def _txt(x, y, inner, fs=11, fill="#0F172A", anchor="middle", weight=None, italic=False):
  anc = f' text-anchor="{anchor}"' if anchor else ""
  wt = f' font-weight="{weight}"' if weight else ""
  it = ' font-style="italic"' if italic else ""
  return f'<text x="{x:.1f}" y="{y:.1f}"{anc} font-size="{fs:g}"{wt}{it} fill="{esc(fill)}">{inner}</text>'

def rdbu_r(v, vlim=3.5):
  if v is None or isinstance(v, bool) or type(v).__name__ == "bool_":
    return "url(#pat-na-hatch)"
  try:
    num = float(str(v).strip().replace("\u2212", "-"))
    lim = abs(float(vlim)) or 1.0
  except (TypeError, ValueError):
    return "url(#pat-na-hatch)"
  if not (math.isfinite(num) and math.isfinite(lim)):
    return "url(#pat-na-hatch)"
  pos = (max(-1.0, min(1.0, num / lim)) + 1.0) * 4.0
  idx = min(7, int(pos))
  frac = pos - idx
  r, g, b = (round(a + (b - a) * frac) for a, b in zip(_hex_rgb(_RDBU_STOPS[idx]), _hex_rgb(_RDBU_STOPS[idx + 1])))
  return f"#{r:02X}{g:02X}{b:02X}"

def marker(mid, kind="act", color="#1E293B"):
  if not isinstance(mid, str) or not re.fullmatch(r"[A-Za-z_][\w.-]*", mid.strip()):
    raise ValueError(
      f"marker(mid, ...) requires a valid SVG id string for <defs>, got {mid!r}; "
      "attach url(#mk-cat) via marker-end on a <path> instead."
    )
  mid = mid.strip()
  c = _hex(color)
  table = {
    "inh": (f'<path d="M3,1V11" fill="none" stroke="{c}" stroke-width="2.4"/>', 3, 6, 12),
    "cat": (f'<circle cx="5" cy="5" r="3.4" fill="#FFFFFF" stroke="{c}" stroke-width="1.8"/>', 5, 10, 10),
    "bind": (f'<circle cx="5" cy="5" r="3.2" fill="{c}"/>', 5, 10, 10),
    "rec": (f'<path d="M1,1 8,5 1,9" fill="none" stroke="{c}" stroke-width="1.9"/>', 7.5, 10, 10),
    "cleave": (f'<path d="M5,1V11M2,9 8,3" fill="none" stroke="{c}" stroke-width="2"/>', 5, 10, 12),
    "rev-s": (f'<path d="M9,8 1,6H9Z" fill="{c}"/>', 1.5, 10, 10),
    "rev-e": (f'<path d="M1,2 9,4H1Z" fill="{c}"/>', 8.5, 10, 10),
  }
  aliases = {"inhibition": "inh", "tbar": "inh", "catalysis": "cat",
      "binding": "bind", "recruitment": "rec", "cleavage": "cleave"}
  key = aliases.get(kind, kind)
  body, ref_x, mw, mh = table.get(key, (f'<path d="M0,1 9,4 0,7 2,4Z" fill="{c}"/>', 8.5, 10, 8))
  return (
    f'<marker id="{esc(mid)}" markerWidth="{mw:g}" markerHeight="{mh:g}" '
    f'refX="{ref_x:g}" refY="{mh / 2:g}" markerUnits="userSpaceOnUse" orient="auto">{body}</marker>'
  )

def defs_bundle(vlim=None, bilayer_h=20, extra=""):
  _ = vlim
  t = max(10.0, float(bilayer_h))
  rad = round(min(3.4, t * 0.15), 1)
  pitch = round(max(6.8, rad * 3.0), 1)
  cx, hy, dx = pitch / 2.0, rad + 0.6, rad * 0.4
  tails = "".join(
    f"M{cx + s * dx:.1f},{y0:.1f}Q{cx:.1f},{(y0 + y1) / 2:.1f} {cx + s * dx:.1f},{y1:.1f}"
    for y0, y1 in ((hy + rad, t / 2 - 0.5), (t - hy - rad, t / 2 + 0.5)) for s in (-1, 1)
  )
  heads = "".join(f'<circle cx="{cx:g}" cy="{cy:.1f}" r="{rad:g}" fill="#F59E0B" stroke="#B45309"/>'
          for cy in (hy, t - hy))
  tile = f'<rect width="{pitch:g}" height="{t:g}" fill="#FDF6E3"/><path d="{tails}" fill="none" stroke="#D97706" stroke-width="0.8"/>{heads}'

  def _pat(pid, body, deg=0, pw=pitch, ph=t):
    return f'<pattern id="pat-{pid}" width="{pw:g}" height="{ph:g}" patternUnits="userSpaceOnUse" patternTransform="rotate({deg:g})">{body}</pattern>'

  specs = (
    ("act", "act", "#1E293B"), ("conv", "act", "#0F766E"), ("trans", "act", "#0369A1"),
    ("inh", "inh", "#B91C1C"), ("cat", "cat", "#0F766E"), ("rev-s", "rev-s", "#0F766E"),
    ("rev-e", "rev-e", "#0F766E"), ("bind", "bind", "#3730A3"), ("rec", "rec", "#6D28D9"),
    ("cleave", "cleave", "#B45309"),
  )
  mks = "".join(marker(f"mk-{n}", k, col) for n, k, col in specs)
  na = '<rect width="8" height="8" fill="#F1F5F9"/><line y2="8" stroke="#CBD5E1" stroke-width="2.4"/>'
  stops = "".join(f'<stop offset="{i / 8:g}" stop-color="#{hx}"/>' for i, hx in enumerate(_RDBU_STOPS))
  return (
    f'<defs>{mks}{_pat("bilayer-h", tile)}{_pat("bilayer-v", tile, 90)}'
    f'{_pat("na-hatch", na, 45, 8, 8)}<linearGradient id="grad-rdbu">{stops}</linearGradient>{extra}</defs>'
  )

def _safe_id(raw):
  s = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(raw or "").strip())
  return s if (s and (s[0].isalpha() or s[0] == "_")) else f"x_{s}"

def _comp_tag(cid, kind, label, sr):
  cl = re.sub(r"\s+", " ", str(label or "")).strip()
  ca = f' id="comp-{esc(_safe_id(cid))}" data-compartment-id="{esc(cid)}" data-kind="{esc(kind)}" data-label="{esc(cl)}"' if cid else ""
  return ca + (f' data-source-ref="{esc(sr)}"' if sr else "")

_MEMB_C = 0

def bilayer(x, y, length, orient="h", h=20, label="", sr=""):
  global _MEMB_C
  _MEMB_C += 1
  is_h = orient == "h"
  bw, bh = (length, h) if is_h else (h, length)
  t = max(10.0, float(h))
  rad = round(min(3.2, t * 0.145), 1)
  pitch = round(max(7.6, rad * 3.0), 1)
  hy, dx = rad + 0.7, rad * 0.38
  n_lip = max(1, int(float(length) // pitch))
  x_pad = (float(length) - n_lip * pitch) / 2.0
  tails, heads = [], []
  r2 = 2.0 * rad
  for i in range(n_lip):
    cx = x_pad + (i + 0.5) * pitch
    for y0, y1 in ((hy + rad, t / 2.0 - 0.6), (t - hy - rad, t / 2.0 + 0.6)):
      ym = (y0 + y1) / 2.0
      tails.append(f"M{cx - dx:.1f},{y0:.1f}Q{cx:.1f},{ym:.1f} {cx - dx:.1f},{y1:.1f}"
             f"M{cx + dx:.1f},{y0:.1f}Q{cx:.1f},{ym:.1f} {cx + dx:.1f},{y1:.1f}")
    for cy in (hy, t - hy):
      heads.append(f"M{cx - rad:.1f},{cy:.1f}a{rad:g},{rad:g} 0 1,0 {r2:g},0a{rad:g},{rad:g} 0 1,0 -{r2:g},0")
  tx, rot = (x, "") if is_h else (x + t, " rotate(90)")
  lip = (
    f'<g transform="translate({tx:g},{y:g}){rot}">'
    f'<path d="{"".join(tails)}" fill="none" stroke="#D97706" stroke-width="0.8"/>'
    f'<path d="{"".join(heads)}" fill="#F59E0B" stroke="#B45309" stroke-width="0.9"/></g>'
  )
  lbl = ""
  if label:
    lx, ly = x + (length if is_h else t) / 2.0, y - (5.0 if is_h else 7.0)
    hw = max(48.0, _text_w(label, 9.8) + 12.0)
    lbl = (f'<g data-memb-lbl="1">'
         + _rect(lx - hw / 2, ly - 11, hw, 14, "#FFFFFF", rx=3, fop=0.92, halo=True)
         + _txt(lx, ly, esc(label), 9.8, "#92400E", weight=600) + "</g>")
  cl = re.sub(r"\s+", " ", str(label or "")).strip()
  ca = f' data-compartment-id="membrane-{_MEMB_C}" data-compartment-kind="membrane" data-label="{esc(cl)}"' if cl else ""
  sa = f' data-source-ref="{esc(sr)}"' if sr else ""
  return (
    f'<g id="membrane-{_MEMB_C}" data-membrane="1" data-membrane-orient="{"h" if is_h else "v"}"{ca}{sa}>'
    f'{_rect(x, y, bw, bh, "#FDF6E3", "#D97706", 0.9)}{lip}{lbl}</g>'
  )

def mito(x, y, w, h, cid="", label="Mitochondrion", sr="", fill="#FAF2F2", stroke="#B97B7B", label_pos="tc"):
  rx = min(w, h) * 0.32
  ix, iy, iw, ih, irx = x + 9, y + 9, max(16.0, w - 18), max(16.0, h - 18), max(6.0, rx - 8)
  sx, sw = ix + irx * 0.65, max(20.0, iw - irx * 1.3)
  count = max(2, min(5, int(sw / 46)))
  step = sw / (count + 1)
  depth = min(ih * 0.16, 32.0)
  loops = []
  for i in range(1, count + 1):
    cx = sx + i * step
    y0, y1 = (iy, iy + depth) if i % 2 else (iy + ih, iy + ih - depth)
    loops.append(f'<path d="M{cx - 7.5:.1f},{y0:.1f}C{cx - 7.5:.1f},{y1:.1f} {cx + 7.5:.1f},{y1:.1f} {cx + 7.5:.1f},{y0:.1f}" '
           f'fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.2" opacity="0.72"/>')
  lbl = ""
  if label and str(label).strip():
    hw = max(48.0, _text_w(label, 11.0) + 10.0)
    lp = str(label_pos or "tc").lower()
    lx = (x + rx * 0.7 + hw / 2) if lp == "tl" else ((x + w - rx * 0.7 - hw / 2) if lp == "tr" else (x + w / 2))
    lbl = (_rect(lx - hw / 2, y - 16.5, hw, 14.0, "#FFFFFF", rx=3, fop=0.92, halo=True)
         + _txt(lx, y - 6, esc(label), 11, "#7F1D1D", weight=700))
  return (
    f'<g{_comp_tag(cid, "mitochondrion", label, sr)}>'
    f'{_rect(x, y, w, h, fill, stroke, 2, rx)}'
    f'{_rect(ix, iy, iw, ih, "#FDF8F8", stroke, 1.2, irx, op=0.9)}'
    f'{"".join(loops)}{lbl}</g>'
  )

def nucleus(x, y, w, h, cid="", label="Nucleus", sr="", fill="#F1F3FA", stroke="#6366F1", label_pos="tl"):
  rx = min(w, h) * 0.22
  lbl = ""
  if label:
    avail = max(24.0, w - 24.0)
    tw = _text_w(label, 11.0)
    inset = max(16.0, min(rx * 0.72, w * 0.24))
    lp = str(label_pos or "tl").lower()
    if lp == "tc" or tw > w - inset - 16.0:
      nfs = 11.0 if tw <= avail else max(8.2, round(11.0 * avail / max(1.0, tw), 1))
      lbl = _txt(x + w / 2.0, y + 22, esc(label), nfs, "#312E81", anchor="middle", weight=700)
    elif lp == "tr":
      lbl = _txt(x + w - inset, y + 23, esc(label), 11, "#312E81", anchor="end", weight=700)
    else:
      lbl = _txt(x + inset, y + 23, esc(label), 11, "#312E81", anchor=None, weight=700)
  return (
    f'<g{_comp_tag(cid, "nucleus", label, sr)}>'
    f'{_rect(x, y, w, h, fill, stroke, 1.8, rx, dash="14 4")}'
    f'{_rect(x + 6, y + 6, max(8.0, w - 12), max(8.0, h - 12), "#F6F7FC", stroke, 1.1, max(4.0, rx - 5), dash="14 4", op=0.8)}'
    f"{lbl}</g>"
  )

def golgi(x, y, w, h, cid="", label="Golgi", sr="", fill="#FEFCE8", stroke="#CA8A04"):
  cx, arch = x + w / 2.0, min(h * 0.14, 12.0)
  sac_h = max(4.0, (h - arch - 8.0) / 6.2)
  step = (h - arch - sac_h - 4.0) / 3.0 if h > sac_h + arch + 4.0 else sac_h * 1.1
  fc, sc, sacs = esc(fill), esc(stroke), []
  for i, frac in enumerate((0.78, 0.92, 0.94, 0.80)):
    hw = max(8.0, w * frac / 2.0 - 4.0)
    yc = y + arch + sac_h / 2.0 + 2.0 + i * step
    dip, rim = arch * (0.95 - 0.12 * i), sac_h * 0.62
    ty, by, xl, xr = yc - sac_h * 0.42, yc + sac_h * 0.42, cx - hw, cx + hw
    sacs.append(
      f'<path d="M{xl:.1f},{ty:.1f}Q{cx:.1f},{ty - dip:.1f} {xr:.1f},{ty:.1f}'
      f'C{xr + rim:.1f},{ty - 1.2:.1f} {xr + rim:.1f},{by + 1.2:.1f} {xr:.1f},{by:.1f}'
      f'Q{cx:.1f},{by - dip:.1f} {xl:.1f},{by:.1f}'
      f'C{xl - rim:.1f},{by + 1.2:.1f} {xl - rim:.1f},{ty - 1.2:.1f} {xl:.1f},{ty:.1f}Z" '
      f'fill="{fc}" stroke="{sc}" stroke-width="1.35"/>'
    )
  vr = max(2.2, min(4.2, sac_h * 0.42))
  ves = (f'<circle cx="{x + vr + 1.5:.1f}" cy="{y + h * 0.72:.1f}" r="{vr:.1f}" fill="{fc}" stroke="{sc}" stroke-width="1.1"/>'
       f'<circle cx="{x + w - vr - 1.5:.1f}" cy="{y + h * 0.30:.1f}" r="{vr:.1f}" fill="{fc}" stroke="{sc}" stroke-width="1.1"/>')
  lbl = _txt(cx, y - 6, esc(label), 11, "#854D0E", weight=700) if label else ""
  return f'<g{_comp_tag(cid, "golgi", label, sr)}>{"".join(sacs)}{ves}{lbl}</g>'

def er_mesh(x, y, w, h, cid="", label="ER", sr="", fill="#F0FDF4", stroke="#15803D"):
  folds = max(3, min(5, int(h // 22) + 1))
  step = max(8.0, (h - 14.0) / max(1, folds - 1))
  tube = max(4.0, min(11.0, step * 0.44))
  turn = min(step * 0.5, max(4.0, w * 0.12))
  xl, xr = x + tube / 2 + turn + 3, x + w - tube / 2 - turn - 3
  if xr <= xl:
    xl, xr = x + w * 0.3, x + w * 0.7
  y0, segs = y + 7.0, [f"M{xl:.1f},{y + 7.0:.1f}"]
  for i in range(folds):
    yi, right = y0 + i * step, i % 2 == 0
    xe = xr if right else xl
    segs.append(f"L{xe:.1f},{yi:.1f}")
    if i < folds - 1:
      yn, bx = y0 + (i + 1) * step, xe + (turn if right else -turn)
      segs.append(f"C{bx:.1f},{yi:.1f} {bx:.1f},{yn:.1f} {xe:.1f},{yn:.1f}")
  pd = "".join(segs)
  lbl = _txt(x + w / 2, y - 6, esc(label), 11, "#14532D", weight=700) if label else ""
  return (
    f'<g{_comp_tag(cid, "er", label, sr)}>'
    f'{_rect(x, y, w, h, fill, rx=min(14.0, min(w, h) * 0.2), fop=0.45)}'
    f'<path d="{pd}" fill="none" stroke="{esc(stroke)}" stroke-width="{tube + 2.6:.1f}" stroke-linecap="round" stroke-linejoin="round" opacity="0.88"/>'
    f'<path d="{pd}" fill="none" stroke="{esc(fill)}" stroke-width="{tube:.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
    f"{lbl}</g>"
  )

def receptor(x, y, kind="dimer", orient="v", fill="#E8E2F8", stroke="#4C1D95", w=34, h=52,
    label="", label_side="", eid="", sr="", log2fc=None, vlim=3.5, is_na=False, lof=False,
    ptm="", conflict="", species="", aliases="", **_extra):
  na = bool(is_na)
  mapped = rdbu_r(log2fc, vlim) if (not na and log2fc is not None) else None
  if na or (mapped is not None and mapped.startswith("url(")):
    fill, na = "url(#pat-na-hatch)", True
  elif mapped is not None:
    fill = mapped
  hw, hh, fc, sc = w / 2.0, h / 2.0, esc(fill), esc(stroke)
  if kind == "y":
    sh = (f'<path d="M0,{hh:.1f}V{hh * 0.05:.1f}M0,{hh * 0.08:.1f}L{-hw * 0.85:.1f},{-hh * 0.85:.1f}'
        f'M0,{hh * 0.08:.1f}L{hw * 0.85:.1f},{-hh * 0.85:.1f}M{-hw * 0.42:.1f},{-hh * 0.22:.1f}L{-hw * 0.92:.1f},{-hh * 0.52:.1f}'
        f'M{hw * 0.42:.1f},{-hh * 0.22:.1f}L{hw * 0.92:.1f},{-hh * 0.52:.1f}" fill="none" stroke="{sc}" stroke-width="3.2" stroke-linecap="round"/>')
  elif kind == "gpcr":
    dx, ty, by = w / 6.0, -hh * 0.56, hh * 0.56
    loops = "".join(
      f"M{-hw + i * dx:.1f},{ty if i % 2 else by:.1f}Q{-hw + (i + 0.5) * dx:.1f},{(ty - hh * 0.24) if i % 2 else (by + hh * 0.24):.1f} {-hw + (i + 1) * dx:.1f},{ty if i % 2 else by:.1f}"
      for i in range(1, 5)
    )
    tms = "".join(_rect(-hw + i * dx - 2.5, ty, 5, by - ty, fill, stroke, 1.2, 2.5) for i in range(1, 6))
    sh = f'<path d="{loops}" fill="none" stroke="{sc}" stroke-width="1.2"/>{tms}'
  elif kind in ("channel", "transporter", "pore", "antiporter"):
    pw = max(6.0, w * 0.28)
    sh = (
      _rect(-hw, -hh * 0.9, pw, hh * 1.8, fill, stroke, 1.35, min(6.0, pw * 0.5))
      + _rect(hw - pw, -hh * 0.9, pw, hh * 1.8, fill, stroke, 1.35, min(6.0, pw * 0.5))
      + f'<path d="M0,{-hh * 0.95:.1f}V{hh * 0.95:.1f}" fill="none" stroke="{sc}" stroke-width="1.1" stroke-dasharray="2.5,2.5" opacity="0.55"/>'
    )
  else:
    sh = "".join(
      f'<path d="M{s * hw * 0.82:.1f},{-hh * 0.92:.1f}Q{s * hw * 0.78:.1f},{-hh * 0.32:.1f} {s * hw * 0.38:.1f},{-hh * 0.18:.1f}'
      f'V{hh * 0.48:.1f}Q{s * hw * 0.72:.1f},{hh * 0.96:.1f} {s * hw * 0.34:.1f},{hh * 0.98:.1f}'
      f'Q{s * hw * 0.12:.1f},{hh * 0.98:.1f} {s * hw * 0.14:.1f},{hh * 0.48:.1f}'
      f'V{-hh * 0.22:.1f}Q{s * hw * 0.42:.1f},{-hh * 0.42:.1f} {s * hw * 0.54:.1f},{-hh * 0.92:.1f}Z" fill="{fc}" stroke="{sc}" stroke-width="1.35"/>'
      for s in (-1, 1)
    )
  rot = " rotate(-90)" if orient == "h" else ""
  icon = f'<g transform="translate({x:g},{y:g}){rot}">{sh}</g>'
  lbl_svg = ""
  if label:
    ex_x = (hh if orient == "h" else hw) + 7.0
    ex_y = (hw if orient == "h" else hh) + 10.0
    side = (label_side or ("right" if orient == "h" else "top")).lower()
    clean_l = re.sub(r"<[^>]+>", "", str(label)).strip()
    lw = max(24.0, _text_w(clean_l, 10.2) + 8.0)
    if side == "inside":
      lx, ly, anc, hx = x, y + 3.5, "middle", x - lw / 2.0
    elif side == "left":
      lx, ly, anc, hx = x - ex_x, y + 3.5, "end", x - ex_x - lw + 3.0
    elif side == "right":
      lx, ly, anc, hx = x + ex_x, y + 3.5, "start", x + ex_x - 3.0
    elif side == "bottom":
      lx, ly, anc, hx = x, y + ex_y + 3.0, "middle", x - lw / 2.0
    else:
      lx, ly, anc, hx = x, y - ex_y, "middle", x - lw / 2.0
    lbl_svg = (f'<g data-halo="1">{_rect(hx, ly - 10.5, lw, 13.8, "#FFFFFF", rx=3, fop=0.95, halo=True)}'
           f'{_txt(lx, ly, fmt_chem(label, 10.2), 10.2, "#0F172A", anchor=anc, weight=600)}</g>')
  if eid:
    cl = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(label or eid))).strip()
    extra_a = ""
    if log2fc is not None and not na:
      try:
        extra_a += f' data-log2fc="{float(str(log2fc).strip().replace(chr(0x2212), "-")):g}"'
      except (TypeError, ValueError):
        pass
    for k_, v_ in (("is-na", "true" if na else ""), ("lof", "true" if lof else ""), ("ptm", ptm), ("conflict", conflict), ("species", species), ("aliases", aliases), ("source-ref", sr)):
      if v_:
        extra_a += f' data-{k_}="{esc(v_)}"'
    ori_tag = "h" if orient == "h" else "v"
    return f'<g id="node-{esc(_safe_id(eid))}" data-entity-id="{esc(eid)}" data-kind="receptor" data-orient="{ori_tag}" data-label="{esc(cl)}"{extra_a}>{icon}{lbl_svg}</g>'
  return f"<g>{icon}{lbl_svg}</g>" if lbl_svg else icon

def promoter_tss(x, y, label="", direction=1, height=18, width=22, color="#1E293B"):
  sign = 1 if direction >= 0 else -1
  c, ty, tip = _hex(color), y - height, x + sign * width
  base = tip - sign * 5.5
  lbl = _txt(x + sign * width * 0.5, ty - 5, fmt_chem(label, 9.5), 9.5, c, weight=600) if label else ""
  return (
    f'<g><path d="M{x:g},{y:g}V{ty:g}H{base:.1f}" fill="none" stroke="{c}" stroke-width="1.7" stroke-linejoin="round"/>'
    f'<path d="M{tip:.1f},{ty:g}L{base:.1f},{ty - 3.6:.1f}L{base:.1f},{ty + 3.6:.1f}Z" fill="{c}"/>{lbl}</g>'
  )

def edge_label(x, y, txt, fs=9.8, color="#334155", bg="#FFFFFF", italic=False):
  ew, eh = max(18.0, _text_w(txt, fs) + 8.0), fs + 5.0
  return (
    f'<g data-halo="1">{_rect(x - ew / 2, y - eh / 2, ew, eh, bg, rx=3, fop=0.93, halo=True)}'
    f'{_txt(x, y + fs * 0.34, fmt_chem(txt, fs), fs, color, italic=italic)}</g>'
  )

def _fmt_chem_seg(seg, fs, offset=0.0):
  wb, we = r"(?<!\w)", r"(?![\w+-])"
  text = seg.replace("+/-", "\u00b1").replace(" -> ", " \u2192 ")
  text = re.sub(r"(?<=[A-Za-z0-9)])->(?=[A-Za-z0-9(])", " \u2192 ", text)
  rules = (
    (r"(?<![A-Za-z_])u(M|g|L|mol)\b", "\u00b5\\1"),
    (wb + r"(O|NH|NO|SO|PO|HCO)([234])\^?(\d?[+-])" + we, r"\1_{\2}^{\3}"),
    (r"\^([+\-\u2212]?\d+[+-]?|[+-]+|[A-Za-z\d]+)", r"^{\1}"),
    (wb + r"(?:H2O2?|CO2|O2|N2|H2S?|NH3|CoQ10(?:H2)?|FADH2|IP3|PIP[23]|[IELG]C50|[EL]D50)" + we,
     lambda m: re.sub(r"\d+", r"_{\g<0>}", m.group(0))),
    (wb + r"([A-Z][a-z]?)([2-6][+-])" + we, r"\1^{\2}"),
    (wb + r"([A-Z][A-Za-z\d]{0,9})(-/-|\+/+)(?=$|[\s,;)\]}])", r"\1^{\2}"),
    (wb + r"([A-Z][A-Za-z\d]{0,9})([+-]{1,2})(?=$|[\s/,;:)\]}])", r"\1^{\2}"),
    (wb + r"P_([a-z][A-Za-z\d]{1,7})\b",
     lambda m: m.group(0) if m.group(1) in _PROMOTER_SKIP else f"P_{{{m.group(1)}}}"),
  )
  for pat, repl in rules:
    text = re.sub(pat, repl, text)
  sf, out = max(9.0, round(fs * 0.78, 1)), []
  for tok in re.split(r"([_^]\{[^}]+\})", text):
    if not tok:
      continue
    is_sc = tok[:2] in ("^{", "_{")
    dz = round(((-fs * 0.26 if tok[0] == "^" else fs * 0.19) if is_sc else 0.0) - offset, 1)
    offset = round(offset + dz, 1)
    attrs = (f' font-size="{sf:g}"' if is_sc else "") + (f' dy="{dz:g}"' if dz else "")
    inner = tok[2:-1] if is_sc else tok
    if is_sc and tok[0] == "^" and re.match(r"^-\d+$", inner):
      inner = inner.replace("-", "\u2212")
    out.append(f"<tspan{attrs}>{esc(inner)}</tspan>" if attrs else esc(inner))
  return "".join(out), offset

def fmt_chem(s, fs=11.0):
  text = re.sub(r"(?<![\w*])\*([A-Za-z][A-Za-z0-9-]{1,18})\*(?![\w*])", r"<i>\1</i>", str(s or ""))
  if not re.search(r"<i(?:\s[^>]*)?>", text, re.I):
    return _fmt_chem_seg(text, fs)[0]
  out, offset = [], 0.0
  for part in re.split(r"(<i(?:\s[^>]*)?>.*?</i>)", text, flags=re.I | re.S):
    if not part:
      continue
    m = re.match(r"^<i(?:\s[^>]*)?>(.*)</i>$", part, flags=re.I | re.S)
    chunk, offset = _fmt_chem_seg(m.group(1) if m else part, fs, offset)
    out.append(f'<tspan font-style="italic">{chunk}</tspan>' if m else chunk)
  return "".join(out)

def _convert_text_html(inner):
  if not re.search(r"</?(?:i|em|b|strong|sub|sup)(?=\s|>)", inner, re.I):
    return inner
  tok_re = re.compile(r"(</?(?:i|em|b|strong|sub|sup)(?:\s[^>]*)?>|<tspan(?:\s[^>]*)?>|</tspan>)", re.I)
  alias = {"em": "i", "strong": "b"}
  style = {"i": 'font-style="italic"', "b": 'font-weight="700"', "sub": 'font-size="9"', "sup": 'font-size="9"'}
  stack, cur_dy, out = [], 0.0, []

  def _tgt():
    for tag in reversed(stack):
      if tag in ("sub", "sup"):
        return 2.2 if tag == "sub" else -3.2
    return 0.0

  for tok in tok_re.split(inner):
    if not tok:
      continue
    om = re.match(r"^<(i|em|b|strong|sub|sup)(?:\s[^>]*)?>$", tok, re.I)
    if om:
      norm = alias.get(om.group(1).lower(), om.group(1).lower())
      stack.append(norm)
      dz = round(_tgt() - cur_dy, 1)
      cur_dy = round(cur_dy + dz, 1)
      out.append(f'<tspan {style[norm]}{f" dy={chr(34)}{dz:g}{chr(34)}" if dz else ""}>')
    elif (cm := re.match(r"^</(i|em|b|strong|sub|sup)\s*>$", tok, re.I)):
      norm = alias.get(cm.group(1).lower(), cm.group(1).lower())
      if norm in stack:
        while stack:
          out.append("</tspan>")
          if stack.pop() == norm:
            break
    elif tok.lower().startswith("<tspan"):
      dm = re.search(r'\bdy="([^"]+)"', tok)
      if dm:
        try:
          cur_dy = round(cur_dy + float(dm.group(1)), 1)
        except ValueError:
          pass
        out.append(tok)
      else:
        dz = round(_tgt() - cur_dy, 1)
        cur_dy = round(cur_dy + dz, 1)
        out.append(tok[:-1] + f' dy="{dz:g}">' if dz else tok)
    elif tok.lower() == "</tspan>":
      out.append(tok)
    else:
      dz = round(_tgt() - cur_dy, 1)
      cur_dy = round(cur_dy + dz, 1)
      out.append(f'<tspan dy="{dz:g}">{tok}</tspan>' if dz else tok)

  out.extend("</tspan>" for _ in stack)
  return "".join(out)

_VALID_TEXT_TAG_RE = re.compile(r"(</?(?:tspan|text|i|em|b|strong|sub|sup|a)(?:\s[^<>]*)?/?>)", re.I)
_BARE_AMP_RE = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);)")

def _escape_raw_text_xml(inner):
  if "<" not in inner and ">" not in inner and "&" not in inner:
    return inner
  parts = _VALID_TEXT_TAG_RE.split(inner)
  for i in range(0, len(parts), 2):
    seg = parts[i]
    if seg:
      seg = _BARE_AMP_RE.sub("&amp;", seg)
      parts[i] = seg.replace("<", "&lt;").replace(">", "&gt;")
  return "".join(parts)

def _fix_ht(body):
  return re.sub(r"(<text\b[^>]*?)(?<!/)>(.*?)(</text>)",
      lambda m: f"{m.group(1)}>{_convert_text_html(_escape_raw_text_xml(m.group(2)))}{m.group(3)}",
      body, flags=re.I | re.S)

def ring_pts(x, y, rx, ry, n, start_deg=-90.0):
  if n <= 0:
    return []
  step = 360.0 / n
  return [(round(x + rx * math.cos(math.radians(start_deg + i * step)), 2),
       round(y + ry * math.sin(math.radians(start_deg + i * step)), 2),
       round(start_deg + i * step, 2)) for i in range(n)]

def row_xs(x, w, n, pad=72.0):
  n = max(1, int(n))
  if n == 1:
    return [round(float(x) + float(w) / 2.0, 1)]
  span = max(0.0, float(w) - 2.0 * float(pad))
  step = span / (n - 1)
  return [round(float(x) + float(pad) + i * step, 1) for i in range(n)]

def col_ys(y, h, n, pad=54.0):
  n = max(1, int(n))
  if n == 1:
    return [round(float(y) + float(h) / 2.0, 1)]
  span = max(0.0, float(h) - 2.0 * float(pad))
  step = span / (n - 1)
  return [round(float(y) + float(pad) + i * step, 1) for i in range(n)]

def grid_slots(x, y, w, h, cols, rows, pad_x=72.0, pad_y=54.0):
  xs = row_xs(x, w, cols, pad_x)
  ys = col_ys(y, h, rows, pad_y)
  return [[(cx, cy) for cx in xs] for cy in ys]

def pack_zone(x, y, w, h, rows, pad_x=78.0, pad_y=42.0):
  if not rows:
    return {}
  rlist = [list(r) if isinstance(r, (list, tuple)) else [r] for r in rows]
  n_rows = len(rlist)
  eff_py = min(float(pad_y), max(22.0, float(h) * 0.22)) if n_rows > 1 else float(h) / 2.0
  ys = col_ys(y, h, n_rows, eff_py)
  out = {}
  for ry, row in zip(ys, rlist):
    n_cols = len(row)
    if n_cols == 0:
      continue
    eff_px = min(float(pad_x), max(40.0, float(w) / max(2.2, 2.0 * n_cols))) if n_cols > 1 else float(w) / 2.0
    xs = row_xs(x, w, n_cols, eff_px)
    for cx, item in zip(xs, row):
      if item is not None and str(item).strip():
        out[str(item).strip()] = (cx, ry)
  return out

def ring_layout(cx, cy, rx, ry, n, start_deg=-90.0, enz_offset=76.0):
  pts = ring_pts(cx, cy, rx, ry, n, start_deg)
  enz, cof = [], []
  for i in range(len(pts)):
    ang = math.radians(start_deg + (i + 0.5) * (360.0 / max(1, len(pts))))
    ca, sa = math.cos(ang), math.sin(ang)
    enz.append((round(cx + (rx + enz_offset) * ca, 1), round(cy + (ry + enz_offset) * sa, 1)))
    cof.append("right" if abs(ca) >= abs(sa) and ca >= 0 else ("left" if abs(ca) >= abs(sa) else ("bottom" if sa >= 0 else "top")))
  return {"nodes": [(p[0], p[1]) for p in pts], "enzymes": enz, "cof_sides": cof}

def split_ring_layout(cx, cy, rx, ry, top_n=2, bot_n=4, split_y=None, enz_offset=86.0):
  cx, cy, rx, ry = float(cx), float(cy), float(rx), float(ry)
  my = cy if split_y is None else float(split_y)
  top_n = len(top_n) if isinstance(top_n, (list, tuple)) else top_n
  bot_n = len(bot_n) if isinstance(bot_n, (list, tuple)) else bot_n
  top_n, bot_n = max(1, int(top_n)), max(1, int(bot_n))
  top_angs = [-90.0] if top_n == 1 else ([-148.0, -32.0] if top_n == 2 else [(-154.0 + i * (128.0 / (top_n - 1))) for i in range(top_n)])
  bot_angs = [90.0] if bot_n == 1 else ([32.0, 148.0] if bot_n == 2 else ([24.0, 64.0, 116.0, 156.0] if bot_n == 4 else [(24.0 + i * (132.0 / (bot_n - 1))) for i in range(bot_n)]))
  tcy, bcy = my - 14.0, my + 16.0
  rx_b = rx * 1.12
  try_, bry = ry * 0.82, ry * 0.90
  top_pts = [(round(cx + rx * math.cos(math.radians(a)), 1), round(tcy + try_ * math.sin(math.radians(a)), 1)) for a in top_angs]
  bot_pts = [(round(cx + rx_b * math.cos(math.radians(a)), 1), round(bcy + bry * math.sin(math.radians(a)), 1)) for a in bot_angs]
  def _enz(angs, oy, orx, ory, default_ang, eo_x, eo_y):
    mids = [default_ang] if len(angs) < 2 else [(angs[i] + angs[i + 1]) / 2.0 for i in range(len(angs) - 1)]
    ep, cs = [], []
    for a in mids:
      rad = math.radians(a)
      ca, sa = math.cos(rad), math.sin(rad)
      ep.append((round(cx + (orx + eo_x) * ca, 1), round(oy + (ory + eo_y) * sa, 1)))
      cs.append("right" if abs(ca) >= abs(sa) and ca >= 0 else ("left" if abs(ca) >= abs(sa) else ("bottom" if sa >= 0 else "top")))
    return ep, cs
  if top_n == 2:
    top_enz, top_cof = [(round(cx, 1), round(tcy - try_ * 0.96, 1))], ["top"]
  else:
    top_enz, top_cof = _enz(top_angs, tcy, rx, try_, -90.0, enz_offset * 0.78, enz_offset * 0.55)
  bot_enz, bot_cof = _enz(bot_angs, bcy, rx_b, bry, 90.0, enz_offset, enz_offset * 0.85)
  return {
    "transporter": (round(cx, 1), round(my, 1)),
    "top": top_pts, "bot": bot_pts,
    "top_enzymes": top_enz, "bot_enzymes": bot_enz,
    "top_cof_sides": top_cof, "bot_cof_sides": bot_cof,
  }

def _clip(cx, cy, w, h, ux, uy, pad, shape):
  hx, hy = max(0.0, w / 2.0 + pad), max(0.0, h / 2.0 + pad)
  if hx == 0.0 and hy == 0.0:
    return cx, cy
  if shape in ("ellipse", "circle", "oval"):
    denom = math.hypot(ux / hx if hx > 1e-12 else 0.0, uy / hy if hy > 1e-12 else 0.0)
    dist = 1.0 / denom if denom > 1e-12 else 0.0
  else:
    dist = min(hx / abs(ux) if abs(ux) > 1e-12 else float("inf"),
        hy / abs(uy) if abs(uy) > 1e-12 else float("inf"))
  return cx + dist * ux, cy + dist * uy

def dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=3.0, curve=0.0, shape0="rect", shape1="rect"):
  dist = math.hypot(x1 - x0, y1 - y0)
  if dist < 1e-9:
    return EdgeGeom(round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2),
        round(x0, 2), round(y0, 2), f"M{x0:.1f},{y0:.1f}L{x1:.1f},{y1:.1f}")
  ux, uy = (x1 - x0) / dist, (y1 - y0) / dist
  s0_raw = _clip(x0, y0, w0, h0, ux, uy, 0.0, shape0)
  e0_raw = _clip(x1, y1, w1, h1, -ux, -uy, 0.0, shape1)
  raw_gap = dist - math.hypot(s0_raw[0] - x0, s0_raw[1] - y0) - math.hypot(e0_raw[0] - x1, e0_raw[1] - y1)
  eff_pad = min(float(pad), max(0.0, (raw_gap - 10.0) / 2.0)) if abs(curve) < 1e-9 else float(pad)
  if abs(curve) < 1e-9:
    sx, sy = _clip(x0, y0, w0, h0, ux, uy, eff_pad, shape0)
    ex, ey = _clip(x1, y1, w1, h1, -ux, -uy, eff_pad, shape1)
    if (ex - sx) * ux + (ey - sy) * uy < 6.0:
      mid_x, mid_y = (x0 + x1) / 2.0, (y0 + y1) / 2.0
      sx, sy = mid_x - ux * 5.0, mid_y - uy * 5.0
      ex, ey = mid_x + ux * 5.0, mid_y + uy * 5.0
    mx, my, path = (sx + ex) / 2.0, (sy + ey) / 2.0, f"M{sx:.1f},{sy:.1f}L{ex:.1f},{ey:.1f}"
  elif abs(curve) >= 24.0:
    cx, cy = (x0 + x1) / 2.0 - uy * curve, (y0 + y1) / 2.0 + ux * curve
    d0 = math.hypot(cx - x0, cy - y0) or 1.0
    d1 = math.hypot(cx - x1, cy - y1) or 1.0
    sx, sy = _clip(x0, y0, w0, h0, (cx - x0) / d0, (cy - y0) / d0, pad, shape0)
    ex, ey = _clip(x1, y1, w1, h1, (cx - x1) / d1, (cy - y1) / d1, pad, shape1)
    mx, my = (sx + 2.0 * cx + ex) / 4.0, (sy + 2.0 * cy + ey) / 4.0
    path = f"M{sx:.1f},{sy:.1f}Q{cx:.1f},{cy:.1f} {ex:.1f},{ey:.1f}"
  else:
    sx, sy = _clip(x0, y0, w0, h0, ux, uy, pad, shape0)
    ex, ey = _clip(x1, y1, w1, h1, -ux, -uy, pad, shape1)
    cx, cy = (sx + ex) / 2.0 - uy * curve, (sy + ey) / 2.0 + ux * curve
    mx, my = (sx + 2.0 * cx + ex) / 4.0, (sy + 2.0 * cy + ey) / 4.0
    path = f"M{sx:.1f},{sy:.1f}Q{cx:.1f},{cy:.1f} {ex:.1f},{ey:.1f}"
  return EdgeGeom(round(sx, 2), round(sy, 2), round(ex, 2), round(ey, 2), round(mx, 2), round(my, 2), path)

def _fmt_fc_sub(label, sub, log2fc, show_fc):
  if not show_fc or log2fc is None or isinstance(log2fc, bool):
    return sub
  try:
    fv = float(str(log2fc).strip().replace("\u2212", "-"))
  except (TypeError, ValueError):
    return sub
  if not math.isfinite(fv):
    return sub
  hay = f"{label} {sub}".replace("\u2212", "-")
  if f"{abs(fv):.2f}" in hay or (f"{abs(fv):.1f}" in hay and re.search(r"[+-]\s*\d", hay)):
    return sub
  tag = f"+{fv:.2f}" if fv > 0 else (f"\u2212{abs(fv):.2f}" if fv < 0 else "0.00")
  return f"{sub} \u00b7 {tag}" if sub else f"log2FC {tag}"

def _node_box_dims(w, label, sub_disp, fs, auto_fit):
  sfs = max(9.0, round(fs * 0.78, 1))
  if not auto_fit:
    return float(w), sfs
  cl = re.sub(r"<[^>]+>", "", str(label or "")).strip()
  cs = re.sub(r"<[^>]+>", "", str(sub_disp or "")).strip()
  lw = _text_w(cl, fs) + 16.0
  sw = (_text_w(cs, sfs) + 14.0) if cs else 0.0
  cap = float(w) + 36.0
  if sw > max(float(w), lw) and sw > cap and cs:
    sfs = max(7.8, round(sfs * cap / max(1.0, sw), 1))
    sw = _text_w(cs, sfs) + 14.0
  need = max(lw, sw)
  return (round(min(float(w) + 72.0, need), 1) if need > float(w) else float(w)), sfs

def node_box(
  eid, x, y, w, h, label, sub="", kind="protein", fill=None, stroke="#334155", rx=8,
  log2fc=None, vlim=3.5, padj=None, is_na=False, lof=False, ptm="", conflict="",
  sr="", italic_label=False, fs=12.0, auto_fit=True, show_fc=True, species="", aliases="", **_extra,
):
  na = bool(is_na)
  mapped = rdbu_r(log2fc, vlim) if (not na and log2fc is not None) else None
  if na or (mapped is not None and mapped.startswith("url(")):
    box_fill, fg, na, halo = "url(#pat-na-hatch)", "#0F172A", True, True
  elif mapped is not None:
    box_fill, fg, halo = mapped, text_on(mapped), False
  else:
    box_fill, halo = fill or "#F8FAFC", False
    fg = text_on(box_fill)

  sub_disp = _fmt_fc_sub(label, sub, log2fc, show_fc and not na)
  w, sfs = _node_box_dims(w, label, sub_disp, fs, auto_fit)
  bx, by = x - w / 2.0, y - h / 2.0

  clean_label = re.sub(r"(?<![\w*])\*([A-Za-z][A-Za-z0-9-]{1,18})\*(?![\w*])", r"\1", str(label or ""))
  clean_label = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", clean_label)).strip() or str(eid)
  pairs = [("entity-id", eid), ("kind", kind), ("label", clean_label)]
  if log2fc is not None and not na:
    pairs.append(("log2fc", f"{float(str(log2fc).strip().replace(chr(0x2212), '-')):g}"))
  for k, v in (("padj", padj), ("is-na", "true" if na else None), ("lof", "true" if lof else None),
      ("ptm", ptm or None), ("conflict", conflict or None), ("species", species or None),
      ("aliases", aliases or None), ("source-ref", sr or None)):
    if v is not None:
      pairs.append((k, v))
  attr_str = " ".join(f'data-{k}="{esc(v)}"' for k, v in pairs)

  halo_svg = ""
  if halo:
    tw = max(_text_w(clean_label, fs), _text_w(re.sub(r"<[^>]+>", "", sub_disp), sfs) if sub_disp else 0.0)
    hw = min(max(12.0, w - 6.0), max(22.0, tw + 10.0))
    hh = min(max(12.0, h - 6.0), (fs + sfs + 7.0) if sub_disp else (fs + 5.0))
    halo_svg = _rect(x - hw / 2, y - hh / 2, hw, hh, "#FFFFFF", rx=3, fop=0.93, halo=True)

  if sub_disp:
    sfg = "#E2E8F0" if fg == "#FFFFFF" else "#475569"
    sfg = sfg if (halo or contrast_ratio(sfg, box_fill) >= 4.0) else fg
    y_lbl = y - sfs * 0.28
    sub_svg = _txt(x, y + fs * 0.78, fmt_chem(sub_disp, sfs), sfs, sfg)
  else:
    y_lbl, sub_svg = y + fs * 0.35, ""

  badges = []
  if ptm:
    pw = max(16.0, _text_w(ptm, 9.0) + 6.0)
    px, py = bx + w - pw / 2.0 - 2.0, by - 6.0
    badges.append(f'<g data-halo="1" data-badge="1">{_rect(px, py, pw, 14, "#FEF3C7", "#B45309", 1.0, 7)}{_txt(px + pw / 2, py + 10.2, esc(ptm), 9, "#78350F", weight=700)}</g>')
  if lof:
    badges.append(f'<g data-halo="1" data-badge="1"><circle cx="{bx + 2:.1f}" cy="{by + 1:.1f}" r="7.5" fill="#FEE2E2" stroke="#B91C1C" stroke-width="1.2"/>'
            + _txt(bx + 2, by + 4.4, "\u00d7", 10, "#991B1B", weight=700) + '</g>')
  if conflict:
    badges.append(f'<g data-halo="1" data-badge="1"><circle cx="{bx + w - 2:.1f}" cy="{by + h - 1:.1f}" r="7.5" fill="#FEF9C3" stroke="#CA8A04" stroke-width="1.1"/>'
            + _txt(bx + w - 2, by + h + 2.2, "\u26a0", 9.5, "#854D0E", weight=700) + '</g>')
  eff_it = bool(italic_label) and str(kind or "").lower() not in ("metabolite", "process", "cell")
  return (
    f'<g id="node-{esc(_safe_id(eid))}" {attr_str}>{_rect(bx, by, w, h, box_fill, stroke, 1.4, rx)}{halo_svg}'
    f'{_txt(x, y_lbl, fmt_chem(label, fs), fs, fg, weight=700, italic=eff_it)}{sub_svg}{"".join(badges)}</g>'
  )

def legend_badge(kind, x, y, label="", text=""):
  k = str(kind or "").lower()
  lbl_s, txt_s = str(label or "").strip(), str(text or "").strip()
  if k == "lof":
    g = (f'<circle cx="{x + 9:.1f}" cy="{y:.1f}" r="7.5" fill="#FEE2E2" stroke="#B91C1C" stroke-width="1.2"/>'
       + _txt(x + 9, y + 3.4, "\u00d7", 10, "#991B1B", weight=700))
    lg, tx = "lof", x + 24.0
    disp = f"{lbl_s}: {txt_s}" if (lbl_s and txt_s and txt_s not in lbl_s) else (lbl_s or txt_s)
  elif k == "ptm":
    if txt_s and lbl_s and len(txt_s) > 14 and len(lbl_s) <= 12:
      lbl_s, txt_s = txt_s, lbl_s
    pt = txt_s or "P"
    pw = max(18.0, _text_w(pt, 9.0) + 6.0)
    g = _rect(x, y - 7.0, pw, 14.0, "#FEF3C7", "#B45309", 1.0, 7.0) + _txt(x + pw / 2.0, y + 3.2, esc(pt), 9, "#78350F", weight=700)
    lg, tx = "ptm", x + pw + 7.0
    disp = lbl_s
  elif k == "conflict":
    g = (f'<circle cx="{x + 9:.1f}" cy="{y:.1f}" r="7.5" fill="#FEF9C3" stroke="#CA8A04" stroke-width="1.1"/>'
       + _txt(x + 9, y + 3.2, "\u26a0", 9.5, "#854D0E", weight=700))
    lg, tx = "conflict", x + 24.0
    disp = f"{lbl_s}: {txt_s}" if (lbl_s and txt_s and txt_s not in lbl_s) else (lbl_s or txt_s)
  else:
    g = _rect(x, y - 7.0, 26.0, 14.0, "url(#pat-na-hatch)", "#64748B", 0.9, 3.0)
    lg, tx = "is_na", x + 33.0
    disp = f"{lbl_s}: {txt_s}" if (lbl_s and txt_s and txt_s not in lbl_s) else (lbl_s or txt_s)
  lt = _txt(tx, y + 3.5, fmt_chem(disp, 9.8), 9.8, "#334155", anchor="start") if disp else ""
  return f'<g data-legend-group="{lg}">{g}{lt}</g>'

def colorbar(x, y, w, h, vlim=3.5, label="log2FC"):
  vl, yb = abs(float(vlim)) or 1.0, y + h
  neg_lbl = f"\u2212{vl:g}"
  ttl = _txt(x + w / 2, y - 5, fmt_chem(label, 9.5), 9.5, "#1E293B", weight=600) if label else ""
  return (
    f'<g data-legend-group="quant">{ttl}{_rect(x, y, w, h, "url(#grad-rdbu)", "#64748B", 0.8, 2)}'
    f'<path d="M{x:g},{yb:g}v3M{x + w / 2:.1f},{yb:g}v3M{x + w:g},{yb:g}v3" stroke="#475569" stroke-width="0.9"/>'
    f'{_txt(x, yb + 12, neg_lbl, 9, "#334155", "start")}'
    f'{_txt(x + w / 2, yb + 12, "0", 9, "#334155")}'
    f'{_txt(x + w, yb + 12, f"+{vl:g}", 9, "#334155", "end")}</g>'
  )

def panel_frame(x, y, w, h, letter="", title="", subtitle="", fill="#FFFFFF", stroke="#CBD5E1", rx=12):
  parts = [_rect(x, y, w, h, fill, stroke, 1.1, rx)]
  tx = x + 14.0
  if letter:
    parts.append(_rect(x + 12, y + 10, 22, 22, "#0F172A", rx=5) + _txt(x + 23, y + 25.5, esc(letter), 13, "#FFFFFF", weight=700))
    tx = x + 42.0
  if title:
    parts.append(_txt(tx, y + 25, fmt_chem(title, 13.5), 13.5, "#0F172A", anchor=None, weight=700))
  if subtitle:
    parts.append(_txt(tx, y + (40 if title else 25), fmt_chem(subtitle, 10.0), 10, "#64748B", anchor=None))
  return f'<g>{"".join(parts)}</g>'

def embed_mpl(fig, x, y, w, h, prefix=None, lang=None):
  global _MC
  _MC += 1
  os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "mpl"))
  import matplotlib as mpl

  has_cjk = False
  for tobj in fig.findobj(mpl.text.Text):
    txt = tobj.get_text()
    if "\n" in txt:
      tobj.set_linespacing(max(tobj._linespacing, 1.48))
    if re.search(r"[\u4e00-\u9fff]", txt):
      has_cjk = True
    fams = [str(f).lower() for f in (tobj.get_fontfamily() or ())]
    if not any(k in f for f in fams for k in ("mono", "courier", "consolas", "serif")):
      tobj.set_fontfamily("sans-serif")
  use_zh = (lang is not None and "zh" in str(lang).lower()) or (lang is None and has_cjk)
  raw_p = f"mpl{_MC}" if not prefix or (prefix == "mpl" and _MC > 1) else str(prefix)
  pref = f"m_{re.sub(r'[^A-Za-z0-9_]', '_', raw_p)}_"
  named = [f.strip(" '") for f in FONT_SANS.split(",") if f.strip(" '") != "sans-serif"]
  chain = (named[4:] + named[:4] if use_zh else named) + ["sans-serif"]

  buf = io.BytesIO()
  with mpl.rc_context({"svg.fonttype": "none", "svg.hashsalt": "biofig", "axes.unicode_minus": False, "font.family": "sans-serif", "font.sans-serif": chain}):
    fig.savefig(buf, format="svg", bbox_inches="tight", metadata={"Date": None})
  sm = re.search(r"<svg([^>]*)>(.*)</svg>", buf.getvalue().decode("utf-8"), flags=re.I | re.S)
  vbm = re.search(r'viewBox="([^"]+)"', sm.group(1))
  vb = vbm.group(1) if vbm else f"0 0 {w:g} {h:g}"
  inner = sm.group(2)
  full_ff = ", ".join((f"'{f}'" if " " in f else f) for f in chain)
  inner = re.sub(
    r"(font-family\s*:\s*)([^;\"]+)",
    lambda m: m.group(0) if ("Noto Sans CJK" in m.group(2) or "monospace" in m.group(2).lower()) else f"{m.group(1)}{full_ff}",
    inner,
  )
  imap = {oid: f"{pref}{oid}" for oid in re.findall(r'\bid="([^"]+)"', inner)}
  inner = re.sub(r'(\bid="|\b(?:xlink:)?href="#|url\([\'"]?#)([^)"\']+)',
      lambda m: m.group(1) + imap.get(m.group(2), m.group(2)), inner)

  def _scope(m):
    def _rule(r):
      if "@" in r.group(1):
        return r.group(0)
      sels = [f"#{pref}r " + re.sub(r"#([\w-]+)", lambda c: "#" + imap.get(c.group(1), c.group(1)), s.strip())
          for s in r.group(1).split(",") if s.strip()]
      return ",".join(sels) + r.group(2)
    return "<style>" + re.sub(r"([^{}]+)(\{[^}]*\})", _rule, m.group(1)) + "</style>"

  inner = re.sub(r"<style[^>]*>(.*?)</style>", _scope, inner, flags=re.I | re.S)
  rid = f"{pref}r"
  svg_out = f'<svg id="{rid}" xmlns:xlink="http://www.w3.org/1999/xlink" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" viewBox="{vb}">{inner}</svg>'
  _PENDING_MPL.append((_MC, rid, svg_out))
  if len(_PENDING_MPL) > 24:
    del _PENDING_MPL[:-24]
  return svg_out

_PENDING_MPL: list[tuple[int, str, str]] = []

def wrap_svg(w, h, body, defs=None, meta=None, **kw):
  if "font_family" not in kw and "font-family" not in kw:
    kw["font_family"] = FONT_SANS
  meta_out = dict(meta) if isinstance(meta, dict) else {}
  resolved = {}
  for k, v in kw.items():
    if v is None or v == "":
      continue
    norm_k = k.replace("-", "_")
    if norm_k in ("width", "height", "viewbox", "xmlns", "path", "out", "out_path", "output", "file", "filepath"):
      continue
    if norm_k in _META_KEYS:
      if norm_k not in meta_out:
        meta_out[norm_k] = v
      continue
    if isinstance(v, str) and re.search(r"(?:^[A-Za-z]:[\\/]|^/(?:tmp|var|private|home|Users|root|mnt|app)/)", v.strip()):
      continue
    if norm_k == "source_ref":
      if not _FONT_NAME_RE.search(str(v).strip()) and "data-default-source-ref" not in resolved:
        resolved["data-default-source-ref"] = (str(v), False)
      continue
    if norm_k == "default_source_ref" and _FONT_NAME_RE.search(str(v).strip()):
      continue
    explicit = k.startswith(("data_", "data-"))
    name = f"data-{k.replace('_', '-')}" if k in _DATA_KEYS else k.replace("_", "-")
    val = ";".join(str(x) for x in v) if isinstance(v, (list, tuple)) else str(v)
    if not (name in resolved and resolved[name][1] and not explicit):
      resolved[name] = (val, explicit)
  _undbl = re.compile(r"&amp;(amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);")
  _clean_attr = lambda val: _undbl.sub(lambda m: f"&{m.group(1)};", esc(val))
  attrs = "".join(f' {n}="{_clean_attr(v)}"' for n, (v, _) in resolved.items())
  m_svg = (f'\n<metadata id="bio-meta" type="application/json">'
       f'<![CDATA[{json.dumps(meta_out, ensure_ascii=False).replace("]]>", "]]]]><![CDATA[>")}]]></metadata>') if meta_out else ""
  return (
    f'<?xml version="1.0" encoding="UTF-8"?>\n'
    f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w:g}" height="{h:g}" viewBox="0 0 {w:g} {h:g}"{attrs}>'
    f'{m_svg}\n{defs or ""}\n{_fix_ht(body)}\n</svg>\n'
  ).replace("\r", "")

_POL_STYLE = {
  "activation": ("#1E293B", "url(#mk-act)", ""),
  "inhibition": ("#B91C1C", "url(#mk-inh)", ""),
  "catalysis": ("#0F766E", "url(#mk-cat)", ""),
  "conversion": ("#0F766E", "url(#mk-conv)", ""),
  "reversible": ("#0F766E", "url(#mk-rev-e)", "url(#mk-rev-s)"),
  "binding": ("#3730A3", "url(#mk-bind)", ""),
  "recruitment": ("#6D28D9", "url(#mk-rec)", ""),
  "translocation": ("#0369A1", "url(#mk-trans)", ""),
  "cleavage": ("#B45309", "url(#mk-cleave)", ""),
  "unspecified": ("#64748B", "", ""),
}
_LAYER_ORDER = ("compartments", "membranes", "dna", "edges", "nodes", "edge_labels", "annotations", "legend")

_POL_LABELS = {
  "activation": ("activation", "激活"),
  "inhibition": ("inhibition", "抑制"),
  "catalysis": ("catalysis", "催化"),
  "conversion": ("conversion", "转化"),
  "reversible": ("reversible", "可逆转化"),
  "binding": ("binding", "结合"),
  "recruitment": ("recruitment", "招募"),
  "translocation": ("translocation", "转位 / 跨膜"),
  "cleavage": ("cleavage", "切割"),
  "unspecified": ("unspecified", "未定极性"),
}

class Scene:

  def __init__(self, w=1460, h=920, vlim=3.5, default_sr="", bg="#FFFFFF", **svg_kw):
    if "width" in svg_kw:
      w = svg_kw.pop("width")
    if "height" in svg_kw:
      h = svg_kw.pop("height")
    clean_sr = "" if _FONT_NAME_RE.search(str(default_sr or "").strip()) else str(default_sr or "").strip()
    self.w, self.h, self.vlim, self.default_sr, self.bg = w, h, vlim, clean_sr, bg
    self.svg_kw = dict(svg_kw)
    self.layers = {k: [] for k in _LAYER_ORDER}
    self.nodes: dict[str, tuple[float, float, float, float, str]] = {}
    self.edges: dict[str, EdgeGeom] = {}
    self.membranes: list[tuple[float, float, float, float, str]] = []
    self._memb_entries: list[tuple[int, float, float, float, float, str]] = []
    self.panels: list[tuple[float, float, float, float]] = []
    self.comps: list[tuple[float, float, float, float]] = []
    self._comp_hdrs: list[tuple[float, float, float, float]] = []
    self._cyto_boxes: list[tuple[float, float, float, float]] = []
    self._rec_label_boxes: list[tuple[str, float, float, float, float]] = []
    self._edge_label_boxes: list[tuple[float, float, float, float]] = []
    self._pair_mids: dict[tuple[str, str], list[tuple[float, float]]] = {}
    self._rec_h: list[tuple[str, float, float, str]] = []
    self._edge_eps: list[tuple[str, str, float, float, float, float]] = []
    self._custom_mks: dict[str, str] = {}
    self._leg_n = 0
    self._mpl_seq = _MC
    self.used_polarities: list[str] = []
    self.used_directness: set[str] = set()

  def add(self, layer, svg_str):
    if svg_str:
      self.layers[layer if layer in self.layers else "annotations"].append(svg_str)
    return self

  def header(self, title="", subtitle="", x=24, y=34, **kw):
    title = title or kw.get("t", "")
    subtitle = subtitle or kw.get("sub", "")
    if title:
      self.svg_kw.setdefault("title", re.sub(r"<[^>]+>", "", str(title)).strip())
    if subtitle:
      self.svg_kw.setdefault("subtitle", re.sub(r"<[^>]+>", "", str(subtitle)).strip())
    t = _txt(x, y, fmt_chem(title, 18.5), 18.5, "#0F172A", anchor="start", weight=700)
    s = _txt(x, y + 21, fmt_chem(subtitle, 11.0), 11.0, "#475569", anchor="start") if subtitle else ""
    return self.add("annotations", t + s)

  def panel(self, x, y, w, h, letter="", title="", subtitle="", **kw):
    self.panels.append((float(x), float(y), float(w), float(h)))
    return self.add("compartments", panel_frame(x, y, w, h, letter, title, subtitle, **kw))

  def _clamp_in_panel(self, x, y, w, h):
    fx, fy, fw, fh = float(x), float(y), float(w), float(h)
    for px, py, pw, ph in self.panels:
      if px - 4.0 <= fx and fx + fw <= px + pw + 4.0 and py <= fy < py + 48.0 and fy + fh <= py + ph + 8.0:
        shift = py + 48.0 - fy
        fy = py + 48.0
        fh = max(60.0, fh - shift) if fy + fh > py + ph - 6.0 else fh
        break
    return fx, fy, fw, fh

  def _clamp_in_cyto(self, x, y, w, h):
    fx, fy, fw, fh = float(x), float(y), float(w), float(h)
    cx, cy = fx + fw / 2.0, fy + fh / 2.0
    for kx, ky, kw, kh in self._cyto_boxes:
      if kx <= cx <= kx + kw and ky <= cy <= ky + kh and kw >= fw + 12.0 and kh >= fh + 24.0:
        if 0 < (kx + 6.0 - fx) <= 48.0:
          fx = kx + 6.0
        if 0 < (fx + fw - (kx + kw - 6.0)) <= 48.0:
          fx = kx + kw - 6.0 - fw
        if 0 < (ky + 22.0 - fy) <= 48.0:
          fy = ky + 22.0
        if 0 < (fy + fh - (ky + kh - 6.0)) <= 48.0:
          fy = ky + kh - 6.0 - fh
        break
    return fx, fy, fw, fh

  def comp(self, cid, x, y, w, h, label="", kind="compartment", fill="#F4F7FA",
       stroke="#CBD5E1", rx=10, sr="", label_pos="tl", label_color="#334155", **_extra):
    x, y, w, h = self._clamp_in_panel(x, y, w, h)
    self.comps.append((float(x), float(y), float(w), float(h)))
    if (kind or "").lower() in ("cytosol", "tcell", "tumor", "treg") or "cyto" in str(cid or "").lower():
      self._cyto_boxes.append((float(x), float(y), float(w), float(h)))
    cl = re.sub(r"\s+", " ", str(label or "")).strip()
    lbl = ""
    if cl:
      pos = (label_pos or "tl").lower()
      lx, anc = (x + w / 2.0, "middle") if pos == "tc" else ((x + w - 14.0, "end") if pos == "tr" else (x + 14.0, "start"))
      lbl = _txt(lx, y + 20, esc(cl), 11.5, label_color, anchor=anc, weight=700)
      hw = max(30.0, _text_w(cl, 11.5) + 8.0)
      hx0 = (lx - hw / 2.0) if pos == "tc" else ((lx - hw) if pos == "tr" else lx)
      self._comp_hdrs.append((hx0, float(y) + 6.0, hx0 + hw, float(y) + 25.0))
    g = f'<g{_comp_tag(cid, kind, cl, sr or self.default_sr)}>{_rect(x, y, w, h, fill, stroke, 1.25, rx)}{lbl}</g>'
    return self.add("compartments", g)

  def mito(self, x, y, w, h, cid="", label="Mitochondrion", sr="", **kw):
    x, y, w, h = self._clamp_in_cyto(*self._clamp_in_panel(x, y, w, h))
    self.comps.append((float(x) + 14.0, float(y) + 14.0, max(20.0, float(w) - 28.0), max(20.0, float(h) - 28.0)))
    cid = cid or f"mito{len(self.layers['compartments']) + 1}"
    return self.add("compartments", mito(x, y, w, h, cid, label, sr or self.default_sr, **kw))

  def nucleus(self, x, y, w, h, cid="", label="Nucleus", sr="", **kw):
    x, y, w, h = self._clamp_in_cyto(*self._clamp_in_panel(x, y, w, h))
    self.comps.append((float(x) + 14.0, float(y) + 14.0, max(20.0, float(w) - 28.0), max(20.0, float(h) - 28.0)))
    if label:
      tw_n = max(30.0, _text_w(label, 11.0) + 8.0)
      lp = str(kw.get("label_pos") or "tl").lower()
      rx_n = min(float(w), float(h)) * 0.22
      inset_n = max(16.0, min(rx_n * 0.72, float(w) * 0.24))
      hx0_n = (float(x) + float(w) / 2.0 - tw_n / 2.0) if lp == "tc" else ((float(x) + float(w) - inset_n - tw_n) if lp == "tr" else (float(x) + inset_n))
      self._comp_hdrs.append((hx0_n, float(y) + 9.0, hx0_n + tw_n, float(y) + 28.0))
    cid = cid or f"nuc{len(self.layers['compartments']) + 1}"
    return self.add("compartments", nucleus(x, y, w, h, cid, label, sr or self.default_sr, **kw))

  def golgi(self, x, y, w, h, cid="", label="Golgi", sr="", **kw):
    cid = cid or f"golgi{len(self.layers['compartments']) + 1}"
    return self.add("compartments", golgi(x, y, w, h, cid, label, sr or self.default_sr, **kw))

  def er_mesh(self, x, y, w, h, cid="", label="ER", sr="", **kw):
    cid = cid or f"er{len(self.layers['compartments']) + 1}"
    return self.add("compartments", er_mesh(x, y, w, h, cid, label, sr or self.default_sr, **kw))

  def membrane(self, *args, **kw):
    al = list(args)
    if al and isinstance(al[0], str):
      al.pop(0)
    x = al[0] if len(al) > 0 else kw.pop("x", 0)
    y = al[1] if len(al) > 1 else kw.pop("y", 0)
    length = al[2] if len(al) > 2 else kw.pop("length", kw.pop("len", kw.pop("w", 400)))
    orient = kw.pop("orient", "h")
    h = kw.pop("h", 20)
    label = kw.pop("label", "")
    sr = kw.pop("sr", "")
    if len(al) > 3:
      if isinstance(al[3], (int, float)):
        h = al[3]
      else:
        orient = al[3]
    if len(al) > 4:
      if isinstance(al[4], (int, float)):
        h = al[4]
      elif al[4] in ("h", "v"):
        orient = al[4]
      else:
        label = al[4]
    if len(al) > 5 and not label:
      label = al[5]
    if len(al) > 6 and not sr:
      sr = al[6]
    is_h = str(orient).lower() != "v"
    bw, bh = (float(length), float(h)) if is_h else (float(h), float(length))
    idx_m = len(self.layers["membranes"])
    self.membranes.append((float(x), float(y), bw, bh, "h" if is_h else "v"))
    self._memb_entries.append((idx_m, float(x), float(y), bw, bh, "h" if is_h else "v"))
    return self.add("membranes", bilayer(x, y, length, "h" if is_h else "v", h, label, sr or self.default_sr))

  def dna_locus(self, x, y, w, tss_x=None, direction=1, label="", color="#6366F1", sr="", **_extra):
    rungs = "".join(f"M{rx:.1f},{y - 3:.1f}V{y + 3:.1f}" for rx in range(int(x + 10), int(x + w - 6), 16))
    lad = f'<path d="M{x:g},{y - 3:.1f}H{x + w:g}M{x:g},{y + 3:.1f}H{x + w:g}{rungs}" stroke="{_hex(color)}" stroke-width="1.35" fill="none" opacity="0.72"/>'
    tss = promoter_tss(x + 8 if tss_x is None else tss_x, y - 3, label, direction) if tss_x is not False else ""
    sa = f' data-source-ref="{esc(sr or self.default_sr)}"' if (sr or self.default_sr) else ""
    return self.add("dna", f"<g{sa}>{lad}{tss}</g>")

  def node(self, eid, x, y, w, h, label, sub="", **kw):
    kw.setdefault("vlim", self.vlim)
    kw.setdefault("sr", self.default_sr)
    auto_fit = kw.get("auto_fit", True)
    show_fc = kw.get("show_fc", True)
    na = bool(kw.get("is_na", False))
    sub_disp = _fmt_fc_sub(label, sub, kw.get("log2fc"), show_fc and not na)
    aw, _ = _node_box_dims(w, label, sub_disp, kw.get("fs", 12.0), auto_fit)
    nx, ny, fh = float(x), float(y), float(h)
    if self.comps:
      cands = [c for c in self.comps if c[0] <= nx <= c[0] + c[2] and c[1] <= ny <= c[1] + c[3] and c[2] >= aw + 12.0]
      if cands:
        cx, cy, cw, ch = min(cands, key=lambda c: c[2] * c[3])
        clamped_x = max(cx + 6.0 + aw / 2.0, min(cx + cw - 6.0 - aw / 2.0, nx))
        if abs(clamped_x - nx) <= 38.0:
          nx = clamped_x
        if ch >= fh + 16.0:
          clamped_y = max(cy + 6.0 + fh / 2.0, min(cy + ch - 6.0 - fh / 2.0, ny))
          if abs(clamped_y - ny) <= 38.0:
            ny = clamped_y
    for hx0, hy0, hx1, hy1 in self._comp_hdrs:
      if min(nx + aw / 2.0, hx1 + 4.0) > max(nx - aw / 2.0, hx0 - 4.0) and ny - fh / 2.0 < hy1 + 3.0 and ny + fh / 2.0 > hy0:
        cand_y = hy1 + 4.0 + fh / 2.0
        if cand_y - ny <= 42.0:
          ny = cand_y
    self.nodes[eid] = (nx, ny, aw, fh, "rect")
    self.add("nodes", node_box(eid, nx, ny, w, h, label, sub, **kw))
    return eid

  def _align_receptor_orient(self, x, y, orient):
    fx, fy = float(x), float(y)
    best_d, best_m = 36.0, None
    for mx, my, mw, mh, mo in self.membranes:
      dx = max(mx - fx, 0.0, fx - (mx + mw))
      dy = max(my - fy, 0.0, fy - (my + mh))
      d = math.hypot(dx, dy)
      if d < best_d:
        best_d, best_m = d, mo
    if best_m == "v":
      return "h"  # span horizontally (perpendicular) across vertical membrane
    if best_m == "h":
      return "v"  # span vertically (perpendicular) across horizontal membrane
    return "h" if orient == "h" else "v"

  def receptor(self, eid, x, y, kind="dimer", orient="auto", fill="#E8E2F8", stroke="#4C1D95",
      w=34, h=52, label="", label_side="", sr="", **kw):
    eff_o = self._align_receptor_orient(x, y, orient)
    rw, rh = (float(h), float(w)) if eff_o == "h" else (float(w), float(h))
    self.nodes[eid] = (float(x), float(y), rw, rh, "rect")
    side = (label_side or ("right" if eff_o == "h" else "top")).lower()
    if label:
      clean_l = re.sub(r"<[^>]+>", "", str(label)).strip()
      lw = max(24.0, _text_w(clean_l, 10.2) + 8.0)
      ex_x = (float(h) / 2.0 if eff_o == "h" else float(w) / 2.0) + 7.0
      ex_y = (float(w) / 2.0 if eff_o == "h" else float(h) / 2.0) + 10.0
      if side == "left":
        rcx, rcy = float(x) - ex_x - lw / 2.0 + 3.0, float(y) - 3.6
      elif side == "right":
        rcx, rcy = float(x) + ex_x + lw / 2.0 - 3.0, float(y) - 3.6
      elif side == "bottom":
        rcx, rcy = float(x), float(y) + ex_y - 0.6
      elif side == "inside":
        rcx, rcy = float(x), float(y) - 3.6
      else:
        rcx, rcy = float(x), float(y) - ex_y - 3.6
      self._rec_label_boxes.append((eid, rcx, rcy, lw, 14.0))
      if eff_o == "h" and side in ("left", "right"):
        self._rec_h.append((eid, float(x), float(y), side))
    kw.setdefault("vlim", self.vlim)
    self.add("nodes", receptor(x, y, kind, eff_o, fill, stroke, w, h, label, label_side, eid, sr or self.default_sr, **kw))
    return eid

  def _edge_hits(self, geom, src, dst):
    cx, cy = 2.0 * geom.mx - 0.5 * (geom.sx + geom.ex), 2.0 * geom.my - 0.5 * (geom.sy + geom.ey)
    obs = [(nx - nw / 2.0 + 3.0, ny - nh / 2.0 + 3.0, nx + nw / 2.0 - 3.0, ny + nh / 2.0 - 3.0)
           for k, (nx, ny, nw, nh, _) in self.nodes.items() if k not in (src, dst) and nw > 8.0 and nh > 8.0]
    if not obs:
      return 0
    hits = 0
    for ox0, oy0, ox1, oy1 in obs:
      for i in range(1, 12):
        t = i / 12.0
        u = 1.0 - t
        px = u * u * geom.sx + 2.0 * u * t * cx + t * t * geom.ex
        py = u * u * geom.sy + 2.0 * u * t * cy + t * t * geom.ey
        if ox0 <= px <= ox1 and oy0 <= py <= oy1:
          hits += 1
          break
    return hits

  def edge(self, eid, src, dst, polarity="activation", directness="direct", label="",
       curve=0.0, pad=3.0, width=None, color=None, sr="", label_dx=0.0, label_dy=0.0,
       weight=None, fs=9.5, **_extra):
    if src not in self.nodes:
      raise KeyError(f"Scene.edge({eid!r}): unknown src {src!r}")
    x0, y0, w0, h0, s0 = self.nodes[src]
    if dst in self.nodes:
      x1, y1, w1, h1, s1 = self.nodes[dst]
    elif dst in self.edges:
      eg_t = self.edges[dst]
      x1, y1, w1, h1, s1 = eg_t.mx, eg_t.my, 0.0, 0.0, "rect"
      pad = 0.0 if polarity == "catalysis" else pad
    else:
      raise KeyError(f"Scene.edge({eid!r}): unknown dst {dst!r} (neither node nor edge)")
    geom = dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=pad, curve=curve, shape0=s0, shape1=s1)
    if dst in self.nodes:
      pk = (src, dst) if src <= dst else (dst, src)
      pm = self._pair_mids.get(pk, ())
      in_b = lambda g: 20.0 <= g.mx <= self.w - 20.0 and 20.0 <= g.my <= self.h - 20.0
      clr = lambda g: all(math.hypot(g.mx - px, g.my - py) >= 18.0 for px, py in pm)
      if pm and not clr(geom):
        cands = [c for c in (-curve, 28.0, -28.0, 52.0, -52.0) if abs(c - curve) > 4.0]
        for c in cands:
          cg = dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=pad, curve=c, shape0=s0, shape1=s1)
          if in_b(cg) and clr(cg):
            geom = cg
            break
      elif curve == 0.0 and (bh := self._edge_hits(geom, src, dst)) > 0:
        for c in (40.0, -40.0, 80.0, -80.0, 125.0, -125.0, 175.0, -175.0):
          cg = dock_edge(x0, y0, w0, h0, x1, y1, w1, h1, pad=pad, curve=c, shape0=s0, shape1=s1)
          if in_b(cg) and clr(cg) and (ch := self._edge_hits(cg, src, dst)) < bh:
            geom, bh = cg, ch
            if bh == 0:
              break
      self._pair_mids.setdefault(pk, []).append((geom.mx, geom.my))
    self.edges[eid] = geom
    self._edge_eps.append((src, dst, geom.sx, geom.sy, geom.ex, geom.ey))
    if polarity not in self.used_polarities and not (polarity == "unspecified" and directness == "hypothetical"):
      self.used_polarities.append(polarity)
    if directness in ("indirect", "attenuated", "hypothetical") and not (polarity == "unspecified" and directness == "indirect"):
      self.used_directness.add(directness)
    dcol, me, ms = _POL_STYLE.get(polarity, _POL_STYLE["activation"])
    col = _hex(color or dcol)
    if color and col.upper() != dcol.upper():
      hx = re.sub(r"[^0-9a-f]", "", col.lower())[:6] or "custom"
      for attr, ref in (("me", me), ("ms", ms)):
        m_ref = re.match(r"url\(#mk-([a-z-]+)\)", ref or "")
        if m_ref:
          base_k = m_ref.group(1)
          cmid = f"mk-{base_k}-{hx}"
          if cmid not in self._custom_mks:
            mk_kind = "act" if base_k in ("act", "conv", "trans") else base_k
            self._custom_mks[cmid] = marker(cmid, mk_kind, col)
          if attr == "me":
            me = f"url(#{cmid})"
          else:
            ms = f"url(#{cmid})"
    sw = width if width is not None else (2.0 if polarity == "inhibition" else 1.7)
    dash = (' stroke-dasharray="7,4"' if directness == "indirect" else
        ' stroke-dasharray="3,3"' if directness == "attenuated" else
        ' stroke-dasharray="2.6,3.4"' if directness == "hypothetical" else
        ' stroke-dasharray="5,4"' if polarity == "unspecified" else "")
    wa = f' data-weight="{esc(weight)}"' if weight is not None else ""
    la = f' data-label="{esc(label)}"' if label else ""
    msa = f' marker-start="{ms}"' if ms else ""
    mea = f' marker-end="{me}"' if me else ""
    sra = f' data-source-ref="{esc(sr or self.default_sr)}"' if (sr or self.default_sr) else ""
    path = (f'<path data-edge-id="{esc(eid)}" data-src="{esc(src)}" data-dst="{esc(dst)}" '
        f'data-polarity="{esc(polarity)}" data-directness="{esc(directness)}"{la}{wa}{sra} '
        f'd="{geom.d}" fill="none" stroke="{col}" stroke-width="{sw:g}" stroke-linecap="round"{dash}{msa}{mea}/>')
    self.add("edges", path)
    if label:
      lcol = col if polarity == "inhibition" else "#334155"
      dx_e, dy_e = geom.ex - geom.sx, geom.ey - geom.sy
      elen = math.hypot(dx_e, dy_e)
      ldx, ldy = float(label_dx), float(label_dy)
      if elen < 78.0 and ldx == 0.0 and ldy == 0.0:
        if abs(dx_e) >= abs(dy_e):
          ldy = -14.0
        else:
          ldx = 34.0
      lhw = max(12.0, _text_w(label, fs) / 2.0 + 5.0)
      lhh = (fs + 5.0) / 2.0 + 2.0
      pb = (12.0, 12.0, self.w - 12.0, self.h - 12.0)
      for px, py, pw, ph in self.panels:
        if px <= x0 <= px + pw and py <= y0 <= py + ph and px <= x1 <= px + pw and py <= y1 <= py + ph:
          pb = (px + 8.0, py + 8.0, px + pw - 8.0, py + ph - 8.0)
          break
      def _lhits(lx, ly):
        if lx - lhw < pb[0] or lx + lhw > pb[2] or ly - lhh < pb[1] or ly + lhh > pb[3]:
          return 100
        hb = sum(10 for _, (bx, by, bw, bh, _) in self.nodes.items()
                 if min(lx + lhw, bx + bw / 2.0 + 2.5) > max(lx - lhw, bx - bw / 2.0 - 2.5)
                 and min(ly + lhh, by + bh / 2.0 + 2.5) > max(ly - lhh, by - bh / 2.0 - 2.5))
        hr = sum(10 for _, bx, by, bw, bh in self._rec_label_boxes
                 if min(lx + lhw, bx + bw / 2.0 + 2.0) > max(lx - lhw, bx - bw / 2.0 - 2.0)
                 and min(ly + lhh, by + bh / 2.0 + 2.0) > max(ly - lhh, by - bh / 2.0 - 2.0))
        hl = sum(6 for bx, by, bw, bh in self._edge_label_boxes
                 if min(lx + lhw, bx + bw / 2.0 + 2.0) > max(lx - lhw, bx - bw / 2.0 - 2.0)
                 and min(ly + lhh, by + bh / 2.0 + 2.0) > max(ly - lhh, by - bh / 2.0 - 2.0))
        return hb + hr + hl
      lx_f, ly_f = geom.mx + ldx, geom.my + ldy
      if (lh0 := _lhits(lx_f, ly_f)) > 0:
        best_l = (lh0, lx_f, ly_f)
        for ox, oy in ((0, -16), (0, 18), (0, -28), (0, 28), (dx_e * 0.2, dy_e * 0.2), (-dx_e * 0.2, -dy_e * 0.2), (lhw + 12, 0), (-(lhw + 12), 0), (lhw + 12, -16), (-(lhw + 12), 18)):
          cx_, cy_ = geom.mx + ox, geom.my + oy
          ch = _lhits(cx_, cy_)
          if ch < best_l[0]:
            best_l = (ch, cx_, cy_)
            if ch == 0:
              break
        lx_f, ly_f = best_l[1], best_l[2]
      self._edge_label_boxes.append((lx_f, ly_f, lhw * 2.0, lhh * 2.0))
      self.add("edge_labels", edge_label(lx_f, ly_f, label, fs=fs, color=lcol))
    return geom

  def cofactor(self, eid, target_edge, label, side="top", offset=28.0, span=40.0, color="#0F766E", sr="", **_extra):
    if target_edge not in self.edges:
      raise KeyError(f"Scene.cofactor({eid!r}): unknown target_edge {target_edge!r}")
    if "conversion" not in self.used_polarities:
      self.used_polarities.append("conversion")
    tg = self.edges[target_edge]
    dx, dy = tg.ex - tg.sx, tg.ey - tg.sy
    ln = math.hypot(dx, dy) or 1.0
    tx, ty = dx / ln, dy / ln
    nx, ny = -ty, tx
    want = {"top": (0, -1), "bottom": (0, 1), "left": (-1, 0), "right": (1, 0)}.get(side, (0, -1))
    if nx * want[0] + ny * want[1] < 0:
      nx, ny = -nx, -ny
    hs = span / 2.0
    is_pair = ("->" in str(label or "") or "\u2192" in str(label or ""))
    ew_c = max(18.0, _text_w(label, 9.0) + 8.0)
    eh_c = 14.0

    def _cof_geom(nnx, nny, tsh=0.0):
      mx_, my_ = tg.mx + tx * tsh, tg.my + ty * tsh
      if is_pair:
        pts = (
          mx_ - tx * hs + nnx * offset, my_ - ty * hs + nny * offset,
          mx_ + tx * hs + nnx * offset, my_ + ty * hs + nny * offset,
          mx_ + nnx * (8.0 - offset), my_ + nny * (8.0 - offset),
        )
      else:
        out_kw = re.search(r"\b(out|release|product|urea|fumarate|co2|pi|h2o|adp|amp|ppi|nad\+|nadp\+)\b", str(label or ""), re.I)
        if out_kw:
          pts = (
            mx_ + nnx * 3.0, my_ + nny * 3.0,
            mx_ + tx * hs * 0.75 + nnx * offset, my_ + ty * hs * 0.75 + nny * offset,
            mx_ + tx * hs * 0.2 + nnx * (offset * 0.55), my_ + ty * hs * 0.2 + nny * (offset * 0.55),
          )
        else:
          pts = (
            mx_ - tx * hs * 0.75 + nnx * offset, my_ - ty * hs * 0.75 + nny * offset,
            mx_ + nnx * 3.0, my_ + nny * 3.0,
            mx_ - tx * hs * 0.2 + nnx * (offset * 0.55), my_ - ty * hs * 0.2 + nny * (offset * 0.55),
          )
      if abs(nnx) > 0.65:
        lx_, ly_ = mx_ + nnx * (offset + 9.0), my_ + nny * (offset + 9.0)
        lcx = (lx_ - ew_c / 2.0 + 4.0) if nnx < 0 else (lx_ + ew_c / 2.0 - 4.0)
      else:
        lx_, ly_ = mx_ + nnx * (offset + 14.0), my_ + nny * (offset + 14.0)
        lcx = lx_
      return pts, lx_, ly_, lcx

    def _cof_pen(nnx, nny, tsh, flip_pen):
      (p_ax, p_ay, p_bx, p_by, p_cx, p_cy), _, ly_, lcx = _cof_geom(nnx, nny, tsh)
      mx_, my_ = tg.mx + tx * tsh, tg.my + ty * tsh
      pts_ = [(p_ax, p_ay), (p_bx, p_by), (lcx, ly_)] + [
        ((1 - t) ** 2 * p_ax + 2 * (1 - t) * t * p_cx + t ** 2 * p_bx,
         (1 - t) ** 2 * p_ay + 2 * (1 - t) * t * p_cy + t ** 2 * p_by)
        for t in (0.2, 0.5, 0.8)
      ]
      oob = sum(1 for px_, py_ in pts_ if not (12.0 <= px_ <= self.w - 12.0 and 12.0 <= py_ <= self.h - 12.0))
      mhits = 0
      for mx, my, mw, mh, mo in self.membranes:
        for px_, py_ in pts_:
          if mx - 4.0 <= px_ <= mx + mw + 4.0 and my - 4.0 <= py_ <= my + mh + 4.0:
            mhits += 1
          elif mo == "h" and mx <= px_ <= mx + mw and ((my_ > my + mh and py_ < my) or (my_ < my and py_ > my + mh)):
            mhits += 2
          elif mo == "v" and my <= py_ <= my + mh and ((mx_ > mx + mw and px_ < mx) or (mx_ < mx and px_ > mx + mw)):
            mhits += 2
      nhits = 0
      lx0, ly0, lx1, ly1 = lcx - ew_c / 2.0, ly_ - eh_c / 2.0, lcx + ew_c / 2.0, ly_ + eh_c / 2.0
      for _, (bx_, by_, bw_, bh_, _) in self.nodes.items():
        if bw_ <= 8.0 or bh_ <= 8.0:
          continue
        if min(lx1, bx_ + bw_ / 2.0 + 3.0) > max(lx0, bx_ - bw_ / 2.0 - 3.0) and min(ly1, by_ + bh_ / 2.0 + 3.0) > max(ly0, by_ - bh_ / 2.0 - 3.0):
          nhits += 2
        if any(bx_ - bw_ / 2.0 + 2.0 <= px_ <= bx_ + bw_ / 2.0 - 2.0 and by_ - bh_ / 2.0 + 2.0 <= py_ <= by_ + bh_ / 2.0 - 2.0 for px_, py_ in pts_[:-1]):
          nhits += 1
      lhits = sum(
        1 for bx_, by_, bw_, bh_ in self._edge_label_boxes
        if min(lx1, bx_ + bw_ / 2.0 + 2.0) > max(lx0, bx_ - bw_ / 2.0 - 2.0)
        and min(ly1, by_ + bh_ / 2.0 + 2.0) > max(ly0, by_ - bh_ / 2.0 - 2.0)
      )
      ehits = 0
      for _, _, esx, esy, eex, eey in self._edge_eps:
        if abs(esx - tg.sx) < 1.0 and abs(esy - tg.sy) < 1.0 and abs(eex - tg.ex) < 1.0 and abs(eey - tg.ey) < 1.0:
          continue
        for k_e in range(1, 10):
          fe = k_e / 10.0
          ex_, ey_ = esx + (eex - esx) * fe, esy + (eey - esy) * fe
          if lx0 - 3.0 <= ex_ <= lx1 + 3.0 and ly0 - 3.0 <= ey_ <= ly1 + 3.0:
            ehits += 1
            break
      return mhits * 25 + ehits * 16 + nhits * 14 + oob * 18 + lhits * 10 + flip_pen + (3 if tsh else 0)

    cands_c = [
      (_cof_pen(s * nx, s * ny, tsh, 0 if s == 1 else 2), s * nx, s * ny, tsh)
      for s in (1, -1) for tsh in (0.0, 28.0, -28.0)
    ]
    _, nx, ny, best_tsh = min(cands_c, key=lambda c: c[0])
    (ax, ay, bx, by, cx, cy), lx_c, ly_c, lcx_c = _cof_geom(nx, ny, best_tsh)
    self._edge_label_boxes.append((lcx_c, ly_c, ew_c, eh_c))
    sra = f' data-source-ref="{esc(sr or self.default_sr)}"' if (sr or self.default_sr) else ""
    self.add("edges", f'<path data-edge-id="{esc(eid)}" data-src="{esc(target_edge)}" data-dst="{esc(target_edge)}" '
              f'data-polarity="conversion" data-directness="direct"{sra} '
              f'd="M{ax:.1f},{ay:.1f}Q{cx:.1f},{cy:.1f} {bx:.1f},{by:.1f}" '
              f'fill="none" stroke="{_hex(color)}" stroke-width="1.35" marker-end="url(#mk-conv)"/>')
    if abs(nx) > 0.65:
      anc = "end" if nx < 0 else "start"
      rx = (lx_c - ew_c + 4.0) if anc == "end" else (lx_c - 4.0)
      lbl_g = (f'<g data-halo="1">{_rect(rx, ly_c - eh_c / 2.0, ew_c, eh_c, "#FFFFFF", rx=3, fop=0.93, halo=True)}'
           f'{_txt(lx_c, ly_c + 3.1, fmt_chem(label, 9.0), 9.0, "#334155", anchor=anc)}</g>')
      self.add("edge_labels", lbl_g)
    else:
      self.add("edge_labels", edge_label(lx_c, ly_c, label, fs=9.0, color="#334155"))
    return self

  def polarity_legend(self, x, y, kinds=None, cols=2, title="", lang="auto",
      show_directness=True, col_w=146.0, row_h=20.0, **_extra):
    pols = list(kinds) if kinds is not None else list(self.used_polarities)
    if not pols:
      return self
    ll = str(lang or "auto").lower()
    if ll == "auto":
      scene_blob = "".join(s for k in ("compartments", "nodes", "edge_labels", "annotations") for s in self.layers[k])
      ll = "zh-en" if re.search(r"[\u4e00-\u9fff]", scene_blob) else "en"

    def _lbl(en, zh):
      if ll in ("zh-en", "bilingual", "bi"):
        return f"{zh} {en}"
      return zh if ll.startswith("zh") else en

    items = []
    for p in pols:
      if p not in _POL_STYLE:
        continue
      col, me, ms = _POL_STYLE[p]
      sw = 2.0 if p == "inhibition" else 1.7
      en, zh = _POL_LABELS.get(p, (p, p))
      items.append((col, sw, "5,4" if p == "unspecified" else "", me, ms, _lbl(en, zh)))
    if show_directness:
      if "indirect" in self.used_directness:
        items.append(("#475569", 1.7, "7,4", "url(#mk-act)", "", _lbl("indirect", "间接作用")))
      if "attenuated" in self.used_directness:
        items.append(("#64748B", 1.7, "3,3", "url(#mk-act)", "", _lbl("attenuated", "减弱作用")))
      if "hypothetical" in self.used_directness:
        items.append(("#64748B", 1.7, "2.6,3.4", "", "", _lbl("unresolved / hypothetical", "未定 / 推测")))
    if not items:
      return self
    max_lw = max(_text_w(it[5], 9.6) for it in items)
    eff_col_w = max(float(col_w), round(max_lw + 64.0, 1))
    in_p = [px + pw - float(x) - 10.0 for px, py, pw, ph in self.panels
        if px <= float(x) <= px + pw and py <= float(y) <= py + ph]
    avail_w = min(in_p) if in_p else (float(self.w) - float(x) - 10.0)
    nc = max(1, int(cols))
    while nc > 1 and (nc - 1) * eff_col_w + 42.0 + max_lw > avail_w:
      nc -= 1
    parts = []
    y0 = float(y)
    for px, py, pw, ph in self.panels:
      pb = py + ph
      if px - 12.0 <= float(x) <= px + pw + 12.0 and pb - 2.0 <= y0 <= pb + 8.0 and y0 + 36.0 < float(self.h):
        y0 = pb + 14.0
        break
    if title:
      parts.append(_txt(x, y0, esc(title), 10.2, "#0F172A", anchor="start", weight=700))
      y0 += 16.0
    for idx, (col, sw, dash, me, ms, text) in enumerate(items):
      r, c = divmod(idx, nc)
      ix, iy = float(x) + c * eff_col_w, y0 + r * float(row_h)
      da = f' stroke-dasharray="{dash}"' if dash else ""
      msa = f' marker-start="{ms}"' if ms else ""
      mea = f' marker-end="{me}"' if me else ""
      parts.append(
        f'<line x1="{ix:.1f}" y1="{iy:.1f}" x2="{ix + 34.0:.1f}" y2="{iy:.1f}" '
        f'stroke="{col}" stroke-width="{sw:g}" stroke-linecap="round"{da}{msa}{mea}/>'
        f'{_txt(ix + 42.0, iy + 3.5, esc(text), 9.6, "#334155", anchor="start")}'
      )
    self._leg_n += 1
    lid = "legend-polarity" if self._leg_n == 1 else f"legend-polarity-{self._leg_n}"
    return self.add("legend", f'<g id="{lid}" data-legend-group="polarity">{"".join(parts)}</g>')

  def colorbar(self, x, y, w=240, h=14, vlim=None, label="log2FC", **_extra):
    return self.add("legend", colorbar(x, y, w, h, self.vlim if vlim is None else vlim, label))

  def legend_badge(self, kind, x, y, label="", text="", **_extra):
    return self.add("legend", legend_badge(kind, x, y, label, text))

  def note(self, x, y, txt, fs=9.5, color="#334155", halo=True, italic=False, anchor="start", max_w=None, **_extra):
    s_txt = str(txt or "")
    avail = max_w
    if avail is None and anchor == "start":
      in_p = [px + pw - float(x) - 14.0 for px, py, pw, ph in self.panels
          if px <= float(x) <= px + pw and py <= float(y) <= py + ph]
      avail = min(in_p) if in_p else (float(self.w) - float(x) - 16.0)
    raw_lines = s_txt.splitlines() or [s_txt]
    lines = []
    for rl in raw_lines:
      if avail is not None and avail >= 120.0 and _text_w(rl, fs) > avail:
        words = re.findall(r"\S+\s*", rl) if " " in rl else list(rl)
        cur = ""
        for tok in words:
          cand = (cur + tok).rstrip()
          if cur and _text_w(cand, fs) > avail:
            lines.append(cur.rstrip())
            cur = tok.lstrip()
          else:
            cur += tok
        if cur.strip():
          lines.append(cur.rstrip())
      else:
        lines.append(rl)
    lines = lines or [s_txt]
    lh = round(fs * 1.38, 1)
    if len(lines) == 1:
      if halo:
        ew, eh = max(18.0, _text_w(lines[0], fs) + 8.0), fs + 5.0
        rx = (x - 4.0) if anchor == "start" else ((x - ew + 4.0) if anchor == "end" else (x - ew / 2.0))
        g = (f'<g data-halo="1">{_rect(rx, y - eh / 2.0, ew, eh, "#FFFFFF", rx=3, fop=0.93, halo=True)}'
           f'{_txt(x, y + fs * 0.34, fmt_chem(lines[0], fs), fs, color, anchor=anchor, italic=italic)}</g>')
        return self.add("annotations", g)
      return self.add("annotations", _txt(x, y, fmt_chem(lines[0], fs), fs, color, anchor=anchor, italic=italic))
    ew = max(18.0, max(_text_w(ln, fs) for ln in lines) + 8.0)
    eh = (len(lines) - 1) * lh + fs + 5.0
    tspans = "".join(
      f'<tspan x="{x:g}"' + ("" if i == 0 else f' dy="{lh:g}"') + f'>{fmt_chem(ln, fs)}</tspan>'
      for i, ln in enumerate(lines)
    )
    t_el = _txt(x, y + fs * 0.34, tspans, fs, color, anchor=anchor, italic=italic)
    if halo:
      rx = (x - 4.0) if anchor == "start" else ((x - ew + 4.0) if anchor == "end" else (x - ew / 2.0))
      return self.add("annotations", f'<g data-halo="1">{_rect(rx, y - fs * 0.5 - 2.5, ew, eh, "#FFFFFF", rx=3, fop=0.93, halo=True)}{t_el}</g>')
    return self.add("annotations", t_el)

  def to_svg(self, bilayer_h=20, extra_defs="", meta=None, **kw):
    if isinstance(bilayer_h, dict) and meta is None:
      meta, bilayer_h = bilayer_h, 20
    merged = {**self.svg_kw, **kw}
    if self.default_sr and "default_source_ref" not in merged:
      merged["default_source_ref"] = self.default_sr
    bg_rect = _rect(0, 0, self.w, self.h, self.bg) if self.bg else ""
    node_chunks = list(self.layers["nodes"])
    if self._rec_h and self._edge_eps:
      nudge_ids = set()
      for reid, rx, ry, side in self._rec_h:
        sgn = 1.0 if side == "right" else -1.0
        for s_id, d_id, sx, sy, ex, ey in self._edge_eps:
          if s_id == reid and (ex - rx) * sgn > 12.0 and abs(sy - ry) < 16.0 and abs(ey - sy) < 32.0:
            nudge_ids.add(_safe_id(reid))
          elif d_id == reid and (sx - rx) * sgn > 12.0 and abs(ey - ry) < 16.0 and abs(sy - ey) < 32.0:
            nudge_ids.add(_safe_id(reid))
      if nudge_ids:
        node_chunks = [
          re.sub(r'<g data-halo="1">', '<g data-halo="1" transform="translate(0,17)">', s, count=1)
          if any(f'id="node-{nid}"' in s for nid in nudge_ids) else s
          for s in node_chunks
        ]
    if node_chunks and not any('data-log2fc="' in s for s in node_chunks):
      _qt = {
        "protein": "#EEF6FF", "enzyme": "#ECF7F1", "kinase": "#ECF7F1", "phosphatase": "#ECF7F1",
        "receptor": "#F3EFFB", "complex": "#F3EFFB", "tf": "#FEF7EC", "gene": "#FEF7EC",
        "metabolite": "#ECFAFE", "drug": "#FDF2F4", "cytokine": "#FDF2F4",
      }
      node_chunks = [
        re.sub(
          r'(data-kind="([a-z]+)"[^>]*><rect\b[^>]*?\bfill=")#F8FAFC(")',
          lambda m: f"{m.group(1)}{_qt.get(m.group(2), '#F8FAFC')}{m.group(3)}",
          s, count=1,
        )
        for s in node_chunks
      ]
    comp_chunks = list(self.layers["compartments"])
    v_membs = [(mx, my, mw, mh) for mx, my, mw, mh, mo in self.membranes if mo == "v"]
    if v_membs and comp_chunks:
      def _shift_hdr(m):
        tx, ty = float(m.group(1)), float(m.group(2))
        for mx, my, mw, mh in v_membs:
          if mx - 2.0 <= tx <= mx + mw + 4.0 and my - 12.0 <= ty <= my + mh:
            return f'<text x="{mx + mw + 10.0:.1f}" y="{ty:.1f}" text-anchor="start"'
        return m.group(0)
      comp_chunks = [
        re.sub(r'<text x="([\d.]+)" y="([\d.]+)" text-anchor="start"', _shift_hdr, s, count=1)
        if 'data-compartment-id="' in s else s
        for s in comp_chunks
      ]
    memb_chunks = list(self.layers["membranes"])
    if memb_chunks and self._memb_entries and self.nodes:
      for idx_m, mx, my, mw, mh, mo in self._memb_entries:
        if 0 <= idx_m < len(memb_chunks):
          s = memb_chunks[idx_m]
          if mo == "h" and 'data-memb-lbl="1"' in s and mw >= 220.0:
            mid_x = mx + mw / 2.0
            near_n = [nx for nx, ny, nw, nh, _ in self.nodes.values() if abs(ny - (my + mh / 2.0)) <= max(44.0, nh / 2.0 + 22.0)]
            if any(abs(nx - mid_x) < 95.0 for nx in near_n):
              cands = (mx + mw * 0.17, mx + mw * 0.83)
              best_x = max(cands, key=lambda cx_: min((abs(cx_ - nx) for nx in near_n), default=999.0))
              memb_chunks[idx_m] = s.replace('<g data-memb-lbl="1">', f'<g data-memb-lbl="1" transform="translate({best_x - mid_x:.1f},0)">', 1)
    ann_chunks = list(self.layers["annotations"])
    all_existing = "".join(s for vs in self.layers.values() for s in vs)
    for seq_m, rid_m, svg_m in _PENDING_MPL:
      if seq_m > self._mpl_seq and f'id="{rid_m}"' not in all_existing:
        ann_chunks.append(svg_m)
        all_existing += svg_m
    dna_chunks = list(self.layers["dna"])
    if ann_chunks and self.nodes:
      _line_re = re.compile(
        r'^\s*<line\b(?=[^>]*\bx1="([-\d.]+)")(?=[^>]*\by1="([-\d.]+)")(?=[^>]*\bx2="([-\d.]+)")(?=[^>]*\by2="([-\d.]+)")[^>]*/>\s*$'
      )
      kept_ann = []
      for s in ann_chunks:
        lm = _line_re.match(s) if "marker-" not in s else None
        if lm:
          lx1, ly1, lx2, ly2 = (float(lm.group(i)) for i in range(1, 5))
          xlo, xhi = min(lx1, lx2), max(lx1, lx2)
          ylo, yhi = min(ly1, ly2), max(ly1, ly2)
          crossed = sum(
            1 for nx_, ny_, nw_, nh_, _ in self.nodes.values()
            if nw_ > 12.0 and nh_ > 12.0 and (
              (abs(ly1 - ly2) <= 2.0 and ny_ - nh_ / 2.0 + 3.0 <= ly1 <= ny_ + nh_ / 2.0 - 3.0 and xlo < nx_ - nw_ / 4.0 and xhi > nx_ + nw_ / 4.0)
              or (abs(lx1 - lx2) <= 2.0 and nx_ - nw_ / 2.0 + 3.0 <= lx1 <= nx_ + nw_ / 2.0 - 3.0 and ylo < ny_ - nh_ / 4.0 and yhi > ny_ + nh_ / 4.0)
            )
          )
          if crossed >= 2:
            dna_chunks.append(s)
            continue
        kept_ann.append(s)
      ann_chunks = kept_ann
    _layer_map = {
      "compartments": comp_chunks, "membranes": memb_chunks, "dna": dna_chunks,
      "nodes": node_chunks, "annotations": ann_chunks,
    }
    chunks = [bg_rect] + [
      f'<g id="layer-{k}" data-layer="{k}">{"".join(_layer_map.get(k, self.layers[k]))}</g>'
      for k in _LAYER_ORDER if _layer_map.get(k, self.layers[k])
    ]
    all_extra = "".join(self._custom_mks.values()) + (extra_defs or "")
    return wrap_svg(self.w, self.h, "".join(chunks), defs_bundle(self.vlim, bilayer_h, all_extra), meta=meta, **merged)
