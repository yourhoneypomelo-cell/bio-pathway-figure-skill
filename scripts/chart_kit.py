"""Publication-grade, zero-lock-in Matplotlib chart builders.

Every builder returns ``(fig, ax)`` so callers can freely apply native
Matplotlib tweaks before embedding via ``svg_kit.embed_mpl(fig, ...)`` or
saving directly to SVG/PNG with editable ``fonttype='none'`` text.
"""

from __future__ import annotations

import math
import os
import re
import tempfile

os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "mpl"))

import matplotlib as mpl
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
import matplotlib.pyplot as plt
import numpy as np

OKABE_ITO = (
  "#0072B2", "#D55E00", "#009E73", "#CC79A7",
  "#E69F00", "#56B4E9", "#64748B",
)
_INK, _TITLE_INK, _MUTED, _SPINE, _GRID = "#1E293B", "#0F172A", "#64748B", "#334155", "#E2E8F0"
_LATIN_FONTS = [
  "Arial", "Helvetica", "Liberation Sans", "DejaVu Sans",
  "Noto Sans CJK SC", "Source Han Sans SC", "Noto Sans SC",
  "Microsoft YaHei", "SimHei", "WenQuanYi Micro Hei", "WenQuanYi Zen Hei", "sans-serif",
]
_CJK_FONTS = [
  "Noto Sans CJK SC", "Source Han Sans SC", "Noto Sans SC",
  "Microsoft YaHei", "SimHei", "WenQuanYi Micro Hei", "WenQuanYi Zen Hei",
  "Arial", "Helvetica", "Liberation Sans", "DejaVu Sans", "sans-serif",
]
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_BASE_ASCII_RE = re.compile(
  r"(?<![A-Za-z])(?:control|ctrl|basal|untreated|vehicle|wt|soft)(?![A-Za-z])",
  re.IGNORECASE,
)
_BASE_CJK = ("软基质", "对照", "基线", "未处理")
_P_NOTE = "* p < 0.05, ** p < 0.01, *** p < 0.001"
_Q_NOTE = "* q < 0.05, ** q < 0.01, *** q < 0.001"
_MARKERS = ("o", "s", "^", "D", "v", "P", "X")


def _to_float(val):
  if val is None or isinstance(val, (bool, np.bool_)):
    return None
  try:
    num = float(str(val).strip().replace("\u2212", "-"))
  except (TypeError, ValueError):
    return None
  return num if math.isfinite(num) else None


def _has_cjk(*items):
  for item in items:
    if isinstance(item, str) and _CJK_RE.search(item):
      return True
    if isinstance(item, dict) and _has_cjk(*item.keys(), *item.values()):
      return True
    if isinstance(item, (list, tuple, set)) and _has_cjk(*item):
      return True
  return False


def _resolve_cjk(lang, *items):
  code = str(lang or "auto").strip().lower()
  if code.startswith("zh") or "zh" in code or code in ("bilingual", "bi"):
    return True
  return False if code == "en" else _has_cjk(*items)


def _apply_rc(use_cjk):
  mpl.rcParams["svg.fonttype"] = "none"
  mpl.rcParams["axes.unicode_minus"] = False
  mpl.rcParams["font.family"] = "sans-serif"
  mpl.rcParams["font.sans-serif"] = list(_CJK_FONTS if use_cjk else _LATIN_FONTS)


def _new_fig(figsize, use_cjk):
  _apply_rc(use_cjk)
  fig, ax = plt.subplots(figsize=figsize, dpi=150)
  fig.patch.set_facecolor("#FFFFFF")
  ax.set_facecolor("#FFFFFF")
  return fig, ax


def _sig_token(raw):
  if raw is None:
    return ""
  if isinstance(raw, (int, float, np.number)) and not isinstance(raw, (bool, np.bool_)):
    num = _to_float(raw)
    if num is None:
      return ""
    return "***" if num < 0.001 else ("**" if num < 0.01 else ("*" if num < 0.05 else ""))
  text = str(raw).strip()
  return "" if (not text or text.lower() in ("none", "nan", "na")) else text


def _is_ns_token(token):
  return str(token or "").strip().lower().rstrip(".") in ("ns", "n.s")


def _normalize_series(series, err=None, sig=None):
  if isinstance(series, dict):
    raw_items = [(str(name), seq, {}) for name, seq in series.items()]
  elif isinstance(series, (list, tuple)):
    raw_items = []
    for idx, entry in enumerate(series):
      if isinstance(entry, dict):
        name = str(entry.get("name", entry.get("label", f"Series {idx + 1}")))
        seq = entry.get("values", entry.get("data", entry.get("y", [])))
        raw_items.append((name, seq, entry))
      elif isinstance(entry, (list, tuple)) and len(entry) == 2 and isinstance(entry[0], str):
        raw_items.append((entry[0], entry[1], {}))
      else:
        raw_items.append((f"Series {idx + 1}", entry, {}))
  else:
    raise TypeError(f"Unsupported series type: {type(series).__name__}")

  n_ser = len(raw_items)
  n_grp = max((len(seq) for _, seq, _ in raw_items), default=0)
  if (
    isinstance(sig, (list, tuple)) and n_ser > 0 and n_grp > 0 and n_ser != n_grp
    and len(sig) == n_grp and all(isinstance(row, (list, tuple)) and len(row) == n_ser for row in sig)
  ):
    sig = [[sig[g][s] for g in range(n_grp)] for s in range(n_ser)]
  if (
    isinstance(err, (list, tuple)) and n_ser > 0 and n_grp > 0 and n_ser != n_grp
    and len(err) == n_grp and all(isinstance(row, (list, tuple)) and len(row) == n_ser for row in err)
  ):
    err = [[err[g][s] for g in range(n_grp)] for s in range(n_ser)]

  records = []
  for idx, (name, raw_vals, meta) in enumerate(raw_items):
    vals = [_to_float(val) for val in raw_vals]
    count = len(vals)
    src_err = (
      err.get(name) if isinstance(err, dict)
      else (err[idx] if isinstance(err, (list, tuple)) and idx < len(err) else None)
    )
    if src_err is None:
      src_err = meta.get("err", meta.get("sd", meta.get("sem")))
    errs = [
      abs(_to_float(src_err[i]))
      if (src_err is not None and i < len(src_err) and _to_float(src_err[i]) is not None)
      else None
      for i in range(count)
    ]
    src_sig = (
      sig.get(name) if isinstance(sig, dict)
      else (sig[idx] if isinstance(sig, (list, tuple)) and idx < len(sig) else None)
    )
    if src_sig is None:
      src_sig = meta.get("sig")
    sigs = [_sig_token(src_sig[i]) if (src_sig is not None and i < len(src_sig)) else "" for i in range(count)]
    records.append({"name": name, "values": vals, "err": errs, "sig": sigs, "color": meta.get("color")})
  return records


def _is_baseline_series(idx, name, values, all_values, baseline):
  if baseline is not None:
    if isinstance(baseline, (set, list, tuple)):
      if idx in baseline or name in baseline:
        return True
    elif idx == baseline or name == baseline:
      return True
  label = str(name or "").strip()
  if _BASE_ASCII_RE.search(label) or any(tok in label for tok in _BASE_CJK):
    return True
  finite = [val for val in values if val is not None]
  if len(all_values) >= 2 and finite and all(abs(val - 1.0) <= 1e-6 for val in finite):
    if any(val is not None and abs(val - 1.0) > 1e-6 for j, seq in enumerate(all_values) if j != idx for val in seq):
      return True
  return False


def _rel_luminance(rgba):
  def _lin(ch):
    return ch / 12.92 if ch <= 0.03928 else ((ch + 0.055) / 1.055) ** 2.4
  return 0.2126 * _lin(rgba[0]) + 0.7152 * _lin(rgba[1]) + 0.0722 * _lin(rgba[2])


def _set_title(ax, title, pad=10):
  if title:
    ax.set_title(title, fontsize=10.8, fontweight="bold", color=_TITLE_INK, loc="left", pad=pad)


def _place_top_legend(ax, handles, labels, title="", ncol=None, fontsize=9.0, **leg_kw):
  if not handles:
    _set_title(ax, title, pad=10)
    return None
  eff_ncol = ncol or min(len(handles), 4)
  n_rows = max(1, math.ceil(len(handles) / max(1, eff_ncol)))
  kw = dict(
    loc="lower left", bbox_to_anchor=(0.0, 1.015),
    ncol=eff_ncol, frameon=False, fontsize=fontsize,
    handlelength=1.15, handletextpad=0.45, columnspacing=1.1, borderaxespad=0.0,
  )
  kw.update(leg_kw)
  leg = ax.legend(handles, labels, **kw)
  for txt in leg.get_texts():
    txt.set_color(_INK)
  _set_title(ax, title, pad=10 + 18 * n_rows)
  return leg


def _place_footnote(fig, ax, note):
  if not note:
    return None
  fig.canvas.draw()
  renderer = fig.canvas.get_renderer()
  ax_bb = ax.get_window_extent(renderer)
  lowest_y = ax_bb.y0
  for tick in ax.get_xticklabels():
    if tick.get_text():
      tb = tick.get_window_extent(renderer)
      if tb.height > 0:
        lowest_y = min(lowest_y, tb.y0)
  if ax.xaxis.label.get_text():
    lb = ax.xaxis.label.get_window_extent(renderer)
    if lb.height > 0:
      lowest_y = min(lowest_y, lb.y0)
  gap_px = 6.0 * fig.dpi / 72.0
  y_axes = (lowest_y - gap_px - ax_bb.y0) / max(1.0, ax_bb.height)
  txt = ax.text(
    0.0, y_axes, note, transform=ax.transAxes, ha="left", va="top",
    fontsize=8.6, style="italic", color=_MUTED,
  )
  fig.canvas.draw()
  tb = txt.get_window_extent(renderer)
  if tb.y0 < 4.0:
    shift = (8.0 - tb.y0) / max(1.0, fig.bbox.height)
    if fig.subplotpars.bottom + shift < 0.42:
      fig.subplots_adjust(bottom=fig.subplotpars.bottom + shift)
  return txt


def _calibrate_horiz_xlim(fig, ax, text_items, min_pad_pt=8.0):
  """Solve coupled left/right spine clearance via exact pixel-to-data bounds."""
  if not text_items:
    return
  pad_px = float(min_pad_pt) * fig.dpi / 72.0
  for attempt in range(4):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ax_bb = ax.get_window_extent(renderer)
    ax_w = max(40.0, ax_bb.width)
    cur_lo, cur_hi = ax.get_xlim()

    left_reqs, right_reqs = [], []
    violated = False
    for txt, anchor_x, side in text_items:
      tb = txt.get_window_extent(renderer)
      anchor_px = ax.transData.transform((anchor_x, 0.0))[0]
      if side == "left":
        overhang = max(tb.width, anchor_px - tb.x0)
        left_reqs.append((anchor_x, (overhang + pad_px) / ax_w))
        if tb.x0 < ax_bb.x0 + pad_px:
          violated = True
      else:
        overhang = max(tb.width, tb.x1 - anchor_px)
        right_reqs.append((anchor_x, (overhang + pad_px) / ax_w))
        if tb.x1 > ax_bb.x1 - pad_px:
          violated = True
    if not violated:
      break

    max_fl = max((frac for _, frac in left_reqs), default=0.0)
    max_fr = max((frac for _, frac in right_reqs), default=0.0)
    if attempt == 0 and max_fl + max_fr > 0.66:
      scale = 0.60 / (max_fl + max_fr)
      for txt, _, _ in text_items:
        txt.set_fontsize(max(7.0, round(txt.get_fontsize() * scale, 2)))
      continue

    span = cur_hi - cur_lo
    for anchor_l, fl in left_reqs:
      clamped_l = min(0.46, fl)
      span = max(span, (cur_hi - anchor_l) / max(0.22, 1.0 - clamped_l))
      for anchor_r, fr in right_reqs:
        clamped_r = min(0.46, fr)
        span = max(span, (anchor_r - anchor_l) / max(0.18, 1.0 - clamped_l - clamped_r))
    for anchor_r, fr in right_reqs:
      clamped_r = min(0.46, fr)
      span = max(span, (anchor_r - cur_lo) / max(0.22, 1.0 - clamped_r))

    new_lo = min([cur_lo] + [anchor_l - min(0.46, fl) * span for anchor_l, fl in left_reqs])
    new_hi = max([cur_hi] + [anchor_r + min(0.46, fr) * span for anchor_r, fr in right_reqs])
    if abs(new_lo - cur_lo) < 1e-6 and abs(new_hi - cur_hi) < 1e-6:
      break
    ax.set_xlim(new_lo, new_hi)


def _set_cat_xticks(ax, positions, labels):
  ax.set_xticks(positions)
  rotate = max((len(lbl) for lbl in labels), default=0) > 10 and len(labels) >= 5
  ax.set_xticklabels(
    labels, fontsize=9.3, color=_INK,
    rotation=25 if rotate else 0, ha="right" if rotate else "center",
  )


def _add_colorbar(fig, ax, mappable, label, shrink=0.84):
  cbar = fig.colorbar(mappable, ax=ax, fraction=0.045, pad=0.04, shrink=shrink)
  try:
    cbar.solids.set_rasterized(False)
    cbar.solids.set_edgecolor("face")
  except Exception:
    pass
  cbar.outline.set_edgecolor(_MUTED)
  cbar.outline.set_linewidth(0.75)
  cbar.ax.tick_params(labelsize=8.4, colors=_INK, length=3)
  if label:
    cbar.set_label(label, fontsize=9.1, color=_INK, labelpad=6)
  return cbar


def _draw_sig_text(ax, xpos, ypos, token, ha="center", va="bottom", halo=False):
  is_star = "*" in token
  kw = dict(
    ha=ha, va=va,
    fontsize=9.7 if is_star else 7.9,
    fontweight="bold" if is_star else "normal",
    color=_TITLE_INK if is_star else _MUTED,
    zorder=5,
  )
  if halo:
    kw["bbox"] = dict(facecolor="#FFFFFF", edgecolor="none", alpha=0.88, pad=0.55)
  return ax.text(xpos, ypos, token, **kw)


def _finalize(fig, ax, note="", horiz_texts=None, pad_pt=8.0):
  fig.tight_layout()
  if note:
    _place_footnote(fig, ax, note)
  if horiz_texts:
    _calibrate_horiz_xlim(fig, ax, horiz_texts, min_pad_pt=pad_pt)


def style_pub_ax(ax, xlabel="", ylabel="", title="", grid="x", lang="auto"):
  """Apply clean Nature/Science typography, spines, and subtle grid to ``ax``."""
  existing = [tobj.get_text() for tobj in ax.findobj(mpl.text.Text)]
  _apply_rc(_resolve_cjk(lang, xlabel, ylabel, title, existing))
  ax.spines["top"].set_visible(False)
  ax.spines["right"].set_visible(False)
  for side in ("left", "bottom"):
    ax.spines[side].set_color(_SPINE)
    ax.spines[side].set_linewidth(0.9)
  ax.set_axisbelow(True)
  if grid in ("x", "y", "both"):
    ax.grid(True, axis=grid, color=_GRID, linestyle="--", linewidth=0.65, alpha=0.95)
  else:
    ax.grid(False)
  ax.tick_params(axis="both", which="major", colors=_INK, labelsize=9.5, length=3.5, width=0.85, direction="out", pad=4)
  if xlabel:
    ax.set_xlabel(xlabel, fontsize=10.0, fontweight="medium", color=_INK, labelpad=6)
  if ylabel:
    ax.set_ylabel(ylabel, fontsize=10.0, fontweight="medium", color=_INK, labelpad=6)
  _set_title(ax, title, pad=10)
  for tobj in ax.findobj(mpl.text.Text):
    tobj.set_fontfamily("sans-serif")
  return ax


def diverging_bar(
  labels, values, err=None, qvals=None, vlim=None, xlabel="log2FC", title="",
  pos_color="#D55E00", neg_color="#0072B2", highlight=None, show_legend=True,
  lang="auto", figsize=(5.4, 3.6),
):
  """Build a collision-proof signed horizontal bar chart with optional NA rows."""
  labels = [str(lbl) for lbl in labels]
  vals = [_to_float(val) for val in values]
  count = len(labels)
  errs = [
    abs(_to_float(err[i])) if (err is not None and i < len(err) and _to_float(err[i]) is not None) else 0.0
    for i in range(count)
  ]
  q_toks = [_sig_token(qvals[i]) if (qvals is not None and i < len(qvals)) else "" for i in range(count)]
  use_cjk = _resolve_cjk(lang, labels, xlabel, title)
  fig, ax = _new_fig(figsize, use_cjk)
  style_pub_ax(ax, xlabel=xlabel, ylabel="", title="", grid="x", lang="zh" if use_cjk else "en")

  hl_set = set(highlight) if highlight is not None else set()
  y_pos = np.arange(count, dtype=float)
  pos_idx, neg_idx, na_idx, specs = [], [], [], []
  has_star = False

  for idx, val in enumerate(vals):
    if val is None:
      na_idx.append(idx)
      continue
    (pos_idx if val >= 0 else neg_idx).append(idx)
    e_val = errs[idx]
    star = q_toks[idx] if "*" in q_toks[idx] else ""
    has_star = has_star or bool(star)
    text = f"{val:+.2f}" if val != 0 else "0.00"
    if e_val > 0:
      text = f"{text} \u00b1 {e_val:.2f}"
    if star:
      text = f"{text} {star}"
    tip = (val + e_val) if val >= 0 else (val - e_val)
    specs.append((idx, val, tip, text))

  min_tip = min([0.0] + [tip for _, val, tip, _ in specs if val < 0])
  max_tip = max([0.0] + [tip for _, val, tip, _ in specs if val >= 0])
  if isinstance(vlim, (list, tuple)) and len(vlim) == 2:
    lo, hi = min(float(vlim[0]), min_tip), max(float(vlim[1]), max_tip)
  elif vlim is not None:
    lim = abs(float(vlim))
    lo, hi = min(-lim, min_tip), max(lim, max_tip)
  else:
    lo, hi = min_tip, max_tip
  span = max(hi - lo, 1.0)
  gap = 0.025 * span
  req_lo, req_hi = lo, hi
  for _, val, tip, text in specs:
    margin = max(0.14 * span, len(text) * 0.018 * span)
    if val < 0:
      req_lo = min(req_lo, tip - gap - margin)
    else:
      req_hi = max(req_hi, tip + gap + margin)
  if na_idx:
    req_hi = max(req_hi, 0.31 * span)
  if req_hi <= req_lo:
    req_lo, req_hi = -1.0, 1.0

  for group_idx, color in ((pos_idx, pos_color), (neg_idx, neg_color)):
    if not group_idx:
      continue
    ys = [y_pos[i] for i in group_idx]
    vs = [vals[i] for i in group_idx]
    es = [errs[i] for i in group_idx]
    edges = [_TITLE_INK if (labels[i] in hl_set or i in hl_set) else "none" for i in group_idx]
    lws = [1.15 if (labels[i] in hl_set or i in hl_set) else 0.0 for i in group_idx]
    bars = ax.barh(ys, vs, height=0.62, color=color, edgecolor=edges, zorder=3)
    for bar, lw in zip(bars, lws):
      bar.set_linewidth(lw)
    if any(ev > 0 for ev in es):
      ax.errorbar(vs, ys, xerr=es, fmt="none", ecolor=_SPINE, elinewidth=1.0, capsize=2.5, capthick=0.9, zorder=4)

  ax.axvline(0.0, color=_SPINE, linewidth=0.95, zorder=2)
  ax.set_xlim(req_lo, req_hi)
  ax.set_yticks(y_pos)
  ax.set_yticklabels(labels, fontsize=9.5, color=_INK)
  ax.invert_yaxis()
  ax.set_ylim(count - 0.45, -0.55)
  for idx, tick in enumerate(ax.get_yticklabels()):
    if labels[idx] in hl_set or idx in hl_set:
      tick.set_fontweight("bold")
      tick.set_color(_TITLE_INK)

  text_items = []
  for idx, val, tip, text in specs:
    is_neg = val < 0
    tobj = ax.annotate(
      text, xy=(tip, y_pos[idx]), xytext=(-5 if is_neg else 5, 0),
      textcoords="offset points", ha="right" if is_neg else "left", va="center",
      fontsize=8.5, fontweight="bold" if (labels[idx] in hl_set or idx in hl_set) else "normal",
      color=_INK, zorder=5,
    )
    text_items.append((tobj, tip, "left" if is_neg else "right"))

  na_x = max(0.06 * span, 0.04 * (req_hi - req_lo))
  for idx in na_idx:
    tobj = ax.text(na_x, y_pos[idx], "NA", ha="left", va="center", fontsize=8.6, style="italic", color=_MUTED, zorder=5)
    text_items.append((tobj, na_x, "right"))

  if show_legend and pos_idx and neg_idx:
    leg_labels = ("正值 / 上调", "负值 / 下调") if use_cjk else ("Positive / Up", "Negative / Down")
    handles = [Patch(facecolor=pos_color, edgecolor="none"), Patch(facecolor=neg_color, edgecolor="none")]
    _place_top_legend(ax, handles, leg_labels, title=title, ncol=2)
  else:
    _set_title(ax, title, pad=10)

  _finalize(fig, ax, note=_Q_NOTE if has_star else "", horiz_texts=text_items, pad_pt=8.0)
  return fig, ax


def grouped_bar(
  groups, series, err=None, sig=None, baseline=None, ylabel="", xlabel="", title="",
  horizontal=False, na_groups=None, sig_note=None, colors=None, lang="auto", figsize=(5.4, 3.9),
):
  """Build a vertical or horizontal grouped bar chart with baseline/NA/sig guards."""
  groups = [str(grp) for grp in groups]
  recs = _normalize_series(series, err=err, sig=sig)
  n_groups, n_series = len(groups), len(recs)
  palette = list(colors) if colors else list(OKABE_ITO)
  na_explicit = set(na_groups) if na_groups is not None else set()

  if horizontal and ylabel and not xlabel:
    xlabel, ylabel = ylabel, ""
  use_cjk = _resolve_cjk(lang, groups, [rec["name"] for rec in recs], xlabel, ylabel, title)
  fig, ax = _new_fig(figsize, use_cjk)
  style_pub_ax(ax, xlabel=xlabel, ylabel=ylabel, title="", grid="x" if horizontal else "y", lang="zh" if use_cjk else "en")

  all_vals = [rec["values"] for rec in recs]
  is_base = [_is_baseline_series(i, rec["name"], rec["values"], all_vals, baseline) for i, rec in enumerate(recs)]
  na_idx = {
    g for g in range(n_groups)
    if g in na_explicit or groups[g] in na_explicit
    or all(g >= len(rec["values"]) or rec["values"][g] is None for rec in recs)
  }

  bar_w = 0.76 / max(1, n_series)
  positions = np.arange(n_groups, dtype=float)
  highs, lows = [0.0], [0.0]
  for rec in recs:
    for g in range(n_groups):
      if g in na_idx or g >= len(rec["values"]) or rec["values"][g] is None:
        continue
      ev = rec["err"][g] or 0.0
      highs.append(rec["values"][g] + ev)
      lows.append(rec["values"][g] - ev)
  max_v, min_v = max(highs), min(lows)
  data_span = max(max_v - min_v, 1.0)

  unit_base = min_v >= 0.0 and any(
    is_base[i]
    and any(val is not None for val in recs[i]["values"])
    and all(abs(val - 1.0) <= 1e-6 for val in recs[i]["values"] if val is not None)
    for i in range(n_series)
  )
  if unit_base:
    (ax.axvline if horizontal else ax.axhline)(1.0, color="#94A3B8", linestyle=":", linewidth=0.95, zorder=1)

  handles, horiz_texts = [], []
  has_star = False
  star_gap = max(0.035 * data_span, 0.06)

  for s_idx, rec in enumerate(recs):
    color = rec["color"] or palette[s_idx % len(palette)]
    offset = (s_idx - (n_series - 1) / 2.0) * bar_w
    v_pos, v_vals, v_errs = [], [], []
    for g in range(n_groups):
      if g in na_idx or g >= len(rec["values"]) or rec["values"][g] is None:
        continue
      v_pos.append(positions[g] + offset)
      v_vals.append(rec["values"][g])
      v_errs.append(rec["err"][g] or 0.0)

    if v_pos:
      has_e = any(ev > 0 for ev in v_errs)
      if horizontal:
        ax.barh(v_pos, v_vals, height=bar_w * 0.88, color=color, edgecolor="none", zorder=3)
        if has_e:
          ax.errorbar(v_vals, v_pos, xerr=v_errs, fmt="none", ecolor=_SPINE, elinewidth=0.95, capsize=2.2, capthick=0.85, zorder=4)
      else:
        ax.bar(v_pos, v_vals, width=bar_w * 0.88, color=color, edgecolor="none", zorder=3)
        if has_e:
          ax.errorbar(v_pos, v_vals, yerr=v_errs, fmt="none", ecolor=_SPINE, elinewidth=0.95, capsize=2.2, capthick=0.85, zorder=4)
    handles.append(Patch(facecolor=color, edgecolor="none"))

    for g in range(n_groups):
      if g in na_idx or g >= len(rec["values"]) or rec["values"][g] is None:
        continue
      tok = rec["sig"][g] if g < len(rec["sig"]) else ""
      if not tok or (is_base[s_idx] and _is_ns_token(tok)):
        continue
      val = rec["values"][g]
      has_star = has_star or ("*" in tok)
      ev = rec["err"][g] or 0.0
      center = positions[g] + offset
      tip = (val + ev + star_gap) if val >= 0 else (val - ev - star_gap)
      near_unit = unit_base and val >= 0 and abs(tip - 1.0) < 0.09 * data_span
      if horizontal:
        tobj = _draw_sig_text(ax, tip, center, tok, ha="left" if val >= 0 else "right", va="center", halo=near_unit)
        horiz_texts.append((tobj, tip, "right" if val >= 0 else "left"))
      else:
        _draw_sig_text(ax, center, tip, tok, ha="center", va="bottom" if val >= 0 else "top", halo=near_unit)

  lim_hi = max_v + max(0.24 * data_span, 0.28 * max(abs(max_v), 0.1))
  lim_lo = (min_v - 0.22 * data_span) if min_v < 0 else 0.0
  if horizontal:
    ax.set_xlim(lim_lo, lim_hi)
    ax.set_yticks(positions)
    ax.set_yticklabels(groups, fontsize=9.5, color=_INK)
    ax.invert_yaxis()
    ax.set_ylim(n_groups - 0.45, -0.55)
    if min_v < 0:
      ax.axvline(0.0, color=_SPINE, linewidth=0.9, zorder=2)
    na_x = max(0.04 * data_span, 0.03 * (lim_hi - lim_lo))
    for g in sorted(na_idx):
      tobj = ax.text(na_x, positions[g], "NA", ha="left", va="center", fontsize=8.6, style="italic", color=_MUTED, zorder=5)
      horiz_texts.append((tobj, na_x, "right"))
  else:
    ax.set_ylim(lim_lo, lim_hi)
    _set_cat_xticks(ax, positions, groups)
    if min_v < 0:
      ax.axhline(0.0, color=_SPINE, linewidth=0.9, zorder=2)
    for g in sorted(na_idx):
      ax.text(positions[g], 0.03 * data_span, "NA", ha="center", va="bottom", fontsize=8.6, style="italic", color=_MUTED, zorder=5)

  if n_series > 1:
    _place_top_legend(ax, handles, [rec["name"] for rec in recs], title=title)
  else:
    _set_title(ax, title, pad=10)

  note = sig_note if sig_note else (_P_NOTE if has_star else "")
  _finalize(fig, ax, note=note, horiz_texts=horiz_texts if horizontal else None, pad_pt=6.0)
  return fig, ax


def _place_volcano_labels(fig, ax, points):
  if not points:
    return
  fig.canvas.draw()
  renderer = fig.canvas.get_renderer()
  ax_bb = ax.get_window_extent(renderer)
  placed = []
  offsets = (
    (10, 10), (-10, 10), (14, -10), (-14, -10),
    (0, 16), (18, 4), (-18, 4), (0, -16), (22, 16), (-22, 16),
  )
  box_kw = dict(boxstyle="round,pad=0.14", facecolor="#FFFFFF", edgecolor="none", alpha=0.82)
  arr_kw = dict(arrowstyle="-", color=_MUTED, lw=0.65, shrinkA=0, shrinkB=2.5)
  for px, py, text in sorted(points, key=lambda item: (-item[1], -abs(item[0]))):
    chosen = None
    for dx, dy in offsets:
      ann = ax.annotate(
        text, xy=(px, py), xytext=(dx, dy), textcoords="offset points",
        fontsize=8.3, fontweight="bold", color=_TITLE_INK,
        ha="left" if dx >= 0 else "right", va="center",
        bbox=box_kw, arrowprops=arr_kw, zorder=6,
      )
      fig.canvas.draw()
      bb = ann.get_window_extent(renderer).expanded(1.06, 1.12)
      inside = bb.x0 >= ax_bb.x0 + 2 and bb.x1 <= ax_bb.x1 - 2 and bb.y0 >= ax_bb.y0 + 2 and bb.y1 <= ax_bb.y1 - 2
      if inside and not any(bb.overlaps(prev) for prev in placed):
        placed.append(bb)
        chosen = ann
        break
      ann.remove()
    if chosen is None:
      dx = 10 if px >= 0 else -10
      ann = ax.annotate(
        text, xy=(px, py), xytext=(dx, 10 + 10 * (len(placed) % 3)), textcoords="offset points",
        fontsize=8.1, fontweight="bold", color=_TITLE_INK,
        ha="left" if dx >= 0 else "right", va="center",
        bbox=box_kw, arrowprops=arr_kw, zorder=6,
      )
      fig.canvas.draw()
      placed.append(ann.get_window_extent(renderer))


def volcano_plot(
  log2fc, neg_log10_p, labels=None, highlight=None, fc_cut=1.0, p_cut=1.301,
  xlabel="log2FC", ylabel="-log10(padj)", title="", lang="auto", figsize=(5.2, 4.0),
):
  """Build a publication volcano plot with cutoffs and non-overlapping labels."""
  xs, ys, lbls = [], [], []
  for idx, (vx, vy) in enumerate(zip(log2fc, neg_log10_p)):
    fx, fy = _to_float(vx), _to_float(vy)
    if fx is not None and fy is not None:
      xs.append(fx)
      ys.append(fy)
      lbls.append(str(labels[idx]) if (labels is not None and idx < len(labels)) else "")

  use_cjk = _resolve_cjk(lang, lbls, xlabel, ylabel, title)
  fig, ax = _new_fig(figsize, use_cjk)
  style_pub_ax(ax, xlabel=xlabel, ylabel=ylabel, title="", grid="both", lang="zh" if use_cjk else "en")

  arr_x, arr_y = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
  up = (arr_x >= fc_cut) & (arr_y >= p_cut)
  down = (arr_x <= -fc_cut) & (arr_y >= p_cut)
  ns_mask = ~(up | down)

  ax.scatter(arr_x[ns_mask], arr_y[ns_mask], s=18, color="#CBD5E1", alpha=0.75, edgecolors="none", zorder=2)
  ax.scatter(arr_x[down], arr_y[down], s=24, color="#0072B2", alpha=0.88, edgecolors="#FFFFFF", linewidths=0.35, zorder=3)
  ax.scatter(arr_x[up], arr_y[up], s=24, color="#D55E00", alpha=0.88, edgecolors="#FFFFFF", linewidths=0.35, zorder=3)
  if fc_cut and fc_cut > 0:
    ax.axvline(fc_cut, color=_MUTED, linestyle="--", linewidth=0.85, zorder=1)
    ax.axvline(-fc_cut, color=_MUTED, linestyle="--", linewidth=0.85, zorder=1)
  if p_cut is not None:
    ax.axhline(p_cut, color=_MUTED, linestyle="--", linewidth=0.85, zorder=1)

  if len(arr_x):
    x_lim = max(abs(arr_x).max(), abs(fc_cut) + 0.5) * 1.15
    y_hi = max(arr_y.max(), (p_cut or 0.0) + 0.5) * 1.18
    ax.set_xlim(-x_lim, x_lim)
    ax.set_ylim(-0.04 * y_hi, y_hi)

  hl_pts = []
  if labels is not None:
    if highlight is not None:
      hl_set = set(highlight)
      sel = [i for i, name in enumerate(lbls) if name in hl_set or i in hl_set]
    else:
      sel = (
        sorted(np.where(up)[0].tolist(), key=lambda i: -(abs(arr_x[i]) * arr_y[i]))[:4]
        + sorted(np.where(down)[0].tolist(), key=lambda i: -(abs(arr_x[i]) * arr_y[i]))[:4]
      )
    if sel:
      dot_cols = ["#D55E00" if arr_x[i] >= 0 else "#0072B2" for i in sel]
      ax.scatter(arr_x[sel], arr_y[sel], s=36, c=dot_cols, edgecolors=_TITLE_INK, linewidths=0.95, zorder=5)
      hl_pts = [(float(arr_x[i]), float(arr_y[i]), lbls[i]) for i in sel if lbls[i]]

  counts = (int(up.sum()), int(down.sum()), int(ns_mask.sum()))
  leg_lbls = (
    (f"上调 ({counts[0]})", f"下调 ({counts[1]})", f"无差异 ({counts[2]})")
    if use_cjk else (f"Up ({counts[0]})", f"Down ({counts[1]})", f"NS ({counts[2]})")
  )
  handles = [
    Line2D([], [], marker="o", linestyle="", markersize=5.5, markerfacecolor=col, markeredgecolor="none")
    for col in ("#D55E00", "#0072B2", "#CBD5E1")
  ]
  _place_top_legend(ax, handles, leg_lbls, title=title, ncol=3)
  cut_parts = []
  if fc_cut and fc_cut > 0:
    cut_parts.append(f"|log2FC| ≥ {fc_cut:g}")
  if p_cut is not None and p_cut > 0:
    p_thr = 10.0 ** (-float(p_cut))
    cut_parts.append(f"padj < {p_thr:.2g}" if p_thr >= 1e-4 else f"-log10(padj) ≥ {p_cut:g}")
  cut_note = (("阈值: " if use_cjk else "Thresholds: ") + ", ".join(cut_parts)) if cut_parts else ""
  if cut_note:
    _place_footnote(fig, ax, cut_note)
  else:
    fig.tight_layout()
  _place_volcano_labels(fig, ax, hl_pts)
  return fig, ax


def heatmap(
  matrix, row_labels, col_labels, vlim=None, cmap="RdBu_r",
  cbar_label="log2FC", title="", annotate=True, lang="auto", figsize=(5.4, 4.2),
):
  """Build a heatmap with hatched NA cells, contrast-safe labels, and colorbar."""
  rows, cols = [str(r) for r in row_labels], [str(c) for c in col_labels]
  arr = np.array([[np.nan if _to_float(v) is None else _to_float(v) for v in row] for row in matrix], dtype=float)
  n_rows, n_cols = arr.shape
  use_cjk = _resolve_cjk(lang, rows, cols, cbar_label, title)
  fig, ax = _new_fig(figsize, use_cjk)
  style_pub_ax(ax, grid=False, lang="zh" if use_cjk else "en")
  for spine in ax.spines.values():
    spine.set_visible(True)
    spine.set_color(_MUTED)
    spine.set_linewidth(0.8)

  finite = arr[np.isfinite(arr)]
  is_div = any(key in str(cmap).lower() for key in ("rdbu", "bwr", "coolwarm", "seismic", "rdyl", "piyg", "prgn"))
  if isinstance(vlim, (list, tuple)) and len(vlim) == 2:
    vmin, vmax = float(vlim[0]), float(vlim[1])
  elif vlim is not None:
    lim = abs(float(vlim)) or 1.0
    vmin, vmax = (-lim, lim) if (is_div or (len(finite) and finite.min() < 0)) else (0.0, lim)
  elif len(finite):
    if is_div or (finite.min() < 0 < finite.max()):
      lim = max(abs(float(finite.min())), abs(float(finite.max())), 1e-6)
      vmin, vmax = -lim, lim
    else:
      vmin, vmax = float(finite.min()), float(finite.max())
      if abs(vmax - vmin) < 1e-9:
        vmin, vmax = vmin - 0.5, vmax + 0.5
  else:
    vmin, vmax = -1.0, 1.0

  cm = mpl.colormaps[cmap].copy()
  cm.set_bad("#F1F5F9")
  norm = Normalize(vmin=vmin, vmax=vmax)
  xs_e = np.arange(-0.5, n_cols + 0.5, 1.0)
  ys_e = np.arange(-0.5, n_rows + 0.5, 1.0)
  img = ax.pcolormesh(
    xs_e, ys_e, np.ma.masked_invalid(arr), cmap=cm, norm=norm,
    edgecolors="#FFFFFF", linewidth=1.1, shading="flat", rasterized=False,
  )
  ax.set_xlim(-0.5, n_cols - 0.5)
  ax.set_ylim(n_rows - 0.5, -0.5)

  ax.set_xticks(np.arange(n_cols))
  ax.set_yticks(np.arange(n_rows))
  rot = 35 if (max((len(col) for col in cols), default=0) > 7 or n_cols >= 6) else 0
  ax.set_xticklabels(cols, fontsize=9.2, color=_INK, rotation=rot, ha="right" if rot else "center")
  ax.set_yticklabels(rows, fontsize=9.2, color=_INK)
  ax.set_xticks(np.arange(-0.5, n_cols, 1.0), minor=True)
  ax.set_yticks(np.arange(-0.5, n_rows, 1.0), minor=True)
  ax.grid(which="minor", color="#FFFFFF", linestyle="-", linewidth=1.1)
  ax.tick_params(which="minor", length=0)

  cell_fs = min(8.8, max(6.8, 56.0 / max(n_rows, n_cols, 1)))
  for r_idx in range(n_rows):
    for c_idx in range(n_cols):
      val = arr[r_idx, c_idx]
      if not math.isfinite(val):
        ax.add_patch(
          Rectangle(
            (c_idx - 0.5, r_idx - 0.5), 1.0, 1.0,
            facecolor="#F1F5F9", edgecolor="#CBD5E1", hatch="///", linewidth=0.5, zorder=2,
          )
        )
        if annotate:
          ax.text(
            c_idx, r_idx, "NA", ha="center", va="center", fontsize=max(6.8, cell_fs - 0.4),
            style="italic", color="#475569", bbox=dict(facecolor="#FFFFFF", edgecolor="none", alpha=0.85, pad=0.8), zorder=4,
          )
      elif annotate:
        fg = "#FFFFFF" if _rel_luminance(cm(norm(val))) <= 0.22 else _TITLE_INK
        txt = f"{val:+.2f}" if (vmin < 0 < vmax and val != 0) else f"{val:.2f}"
        ax.text(c_idx, r_idx, txt, ha="center", va="center", fontsize=cell_fs, color=fg, zorder=4)

  _add_colorbar(fig, ax, img, cbar_label, shrink=0.88)
  _set_title(ax, title, pad=10)
  fig.tight_layout()
  return fig, ax


def _iter_ref_lines(lines):
  if lines is None:
    return []
  if isinstance(lines, (int, float, np.number)):
    return [(float(lines), "")]
  if isinstance(lines, dict):
    out = []
    for key, val in lines.items():
      fk, fv = _to_float(key), _to_float(val)
      if fk is not None:
        out.append((fk, str(val or "")))
      elif fv is not None:
        out.append((fv, str(key or "")))
    return out
  out = []
  for item in lines:
    pos = _to_float(item[0] if isinstance(item, (list, tuple)) and item else item)
    lbl = str(item[1] or "") if isinstance(item, (list, tuple)) and len(item) >= 2 else ""
    if pos is not None:
      out.append((pos, lbl))
  return out


def line_or_dose(
  x, series, err=None, log_x=False, xlabel="", ylabel="", title="",
  vlines=None, hlines=None, sig_note=None, lang="auto", figsize=(5.4, 3.8),
  step=False, colors=None,
):
  """Build time-course, log-dose response (IC50/EC50), or step survival curves."""
  recs = _normalize_series(series, err=err)
  palette = list(colors) if colors else list(OKABE_ITO)
  x_raw = list(x)
  x_num = [_to_float(val) for val in x_raw]
  is_cat = any(val is None for val in x_num)
  x_coords = list(range(len(x_raw))) if is_cat else x_num

  use_cjk = _resolve_cjk(lang, x_raw if is_cat else [], [rec["name"] for rec in recs], xlabel, ylabel, title)
  fig, ax = _new_fig(figsize, use_cjk)
  style_pub_ax(ax, xlabel=xlabel, ylabel=ylabel, title="", grid="both", lang="zh" if use_cjk else "en")

  handles = []
  for idx, rec in enumerate(recs):
    color = rec["color"] or palette[idx % len(palette)]
    mk = _MARKERS[idx % len(_MARKERS)]
    pts = [
      (xc, yv, rec["err"][i])
      for i, (xc, yv) in enumerate(zip(x_coords, rec["values"]))
      if xc is not None and yv is not None and (not log_x or is_cat or xc > 0)
    ]
    if not pts:
      continue
    xv = np.array([p[0] for p in pts], dtype=float)
    yv = np.array([p[1] for p in pts], dtype=float)
    ev = np.array([p[2] if p[2] is not None else 0.0 for p in pts], dtype=float)
    has_e = any(p[2] is not None and p[2] > 0 for p in pts)

    if step:
      line, = ax.step(xv, yv, where="post", color=color, linewidth=2.0, zorder=3)
      if has_e:
        ax.fill_between(xv, yv - ev, yv + ev, step="post", color=color, alpha=0.14, linewidth=0, zorder=2)
      handles.append(line)
    else:
      use_mk = mk if len(xv) <= 18 else None
      if has_e and len(xv) <= 14:
        ax.errorbar(
          xv, yv, yerr=ev, color=color, marker=mk, markersize=4.8,
          markeredgecolor="#FFFFFF", markeredgewidth=0.55,
          linewidth=1.8, elinewidth=0.95, capsize=2.5, capthick=0.85, zorder=3,
        )
      else:
        ax.plot(
          xv, yv, color=color, marker=use_mk, markersize=4.5,
          markeredgecolor="#FFFFFF", markeredgewidth=0.5, linewidth=1.9, zorder=3,
        )
        if has_e:
          ax.fill_between(xv, yv - ev, yv + ev, color=color, alpha=0.15, linewidth=0, zorder=2)
      handles.append(Line2D([], [], color=color, marker=use_mk, markersize=5, linewidth=1.8))

  if is_cat:
    _set_cat_xticks(ax, x_coords, [str(val) for val in x_raw])
  elif log_x:
    ax.set_xscale("log")

  ymin, ymax = ax.get_ylim()
  yrng = max(ymax - ymin, 1e-6)
  ax.set_ylim(ymin - 0.06 * yrng, ymax + 0.12 * yrng)

  halo = dict(facecolor="#FFFFFF", edgecolor="none", alpha=0.82, pad=1.0)
  for pos, lbl in _iter_ref_lines(vlines):
    if log_x and not is_cat and pos <= 0:
      continue
    ax.axvline(pos, color=_MUTED, linestyle="--", linewidth=0.95, zorder=1)
    if lbl:
      ax.annotate(
        lbl, xy=(pos, 0.96), xycoords=("data", "axes fraction"),
        xytext=(4, 0), textcoords="offset points",
        ha="left", va="top", fontsize=8.2, color=_SPINE, bbox=halo, zorder=5,
      )
  for pos, lbl in _iter_ref_lines(hlines):
    ax.axhline(pos, color=_MUTED, linestyle="--", linewidth=0.95, zorder=1)
    if lbl:
      ax.annotate(
        lbl, xy=(0.98, pos), xycoords=("axes fraction", "data"),
        xytext=(0, 3), textcoords="offset points",
        ha="right", va="bottom", fontsize=8.2, color=_SPINE, bbox=halo, zorder=5,
      )

  if len(handles) > 1 or (len(handles) == 1 and recs[0]["name"] != "Series 1"):
    _place_top_legend(ax, handles, [rec["name"] for rec in recs], title=title)
  else:
    _set_title(ax, title, pad=10)
  _finalize(fig, ax, note=sig_note or "")
  return fig, ax


def dotplot(
  terms, sizes, colors, size_label="Count", color_label="-log10(FDR)",
  title="", lang="auto", figsize=(5.6, 4.0), x=None, xlabel=None, cmap=None,
):
  """Build a GO/KEGG enrichment dotplot with dual size and color legends."""
  t_list, x_list, s_list, c_list = [], [], [], []
  for term, xv, sv, cv in zip(terms, colors if x is None else x, sizes, colors):
    fx, fsv, fc = _to_float(xv), _to_float(sv), _to_float(cv)
    if fx is not None and fsv is not None and fc is not None:
      t_list.append(str(term))
      x_list.append(fx)
      s_list.append(max(0.0, fsv))
      c_list.append(fc)

  use_cjk = _resolve_cjk(lang, t_list, size_label, color_label, xlabel, title)
  fig, ax = _new_fig(figsize, use_cjk)
  style_pub_ax(ax, xlabel=color_label if xlabel is None else xlabel, ylabel="", title="", grid="both", lang="zh" if use_cjk else "en")

  count = len(t_list)
  y_pos = np.arange(count, dtype=float)
  s_arr, c_arr, x_arr = np.asarray(s_list, dtype=float), np.asarray(c_list, dtype=float), np.asarray(x_list, dtype=float)
  s_min, s_max = (float(s_arr.min()), float(s_arr.max())) if count else (1.0, 1.0)
  area = lambda val: 96.0 if s_max - s_min <= 1e-9 else 34.0 + 165.0 * ((val - s_min) / (s_max - s_min))
  areas = np.array([area(val) for val in s_arr]) if count else np.array([])

  if cmap is not None:
    eff_cmap = mpl.colormaps[cmap]
  elif count and c_arr.min() < 0 < c_arr.max():
    eff_cmap = mpl.colormaps["RdBu_r"]
  else:
    eff_cmap = LinearSegmentedColormap.from_list("pub_ylorrd", mpl.colormaps["YlOrRd"](np.linspace(0.24, 0.94, 256)))

  if count:
    c_min, c_max = float(c_arr.min()), float(c_arr.max())
    if c_min < 0 < c_max and cmap is None:
      lim = max(abs(c_min), abs(c_max))
      c_min, c_max = -lim, lim
    elif abs(c_max - c_min) < 1e-9:
      c_min, c_max = c_min - 0.5, c_max + 0.5
  else:
    c_min, c_max = 0.0, 1.0

  scatter = ax.scatter(
    x_arr, y_pos, s=areas, c=c_arr, cmap=eff_cmap, vmin=c_min, vmax=c_max,
    edgecolors=_SPINE, linewidths=0.7, alpha=0.92, zorder=3,
  )
  ax.set_yticks(y_pos)
  ax.set_yticklabels(t_list, fontsize=9.3, color=_INK)
  ax.invert_yaxis()
  ax.set_ylim(max(count - 0.4, 0.5), -0.6)
  if count:
    x_rng = max(float(x_arr.max() - x_arr.min()), 1.0)
    ax.set_xlim(float(x_arr.min()) - 0.14 * x_rng, float(x_arr.max()) + 0.14 * x_rng)

  _add_colorbar(fig, ax, scatter, color_label, shrink=0.82)
  if count:
    reps = [s_min] if abs(s_max - s_min) <= 1e-9 else [s_min, 0.5 * (s_min + s_max), s_max]
    size_handles = [
      Line2D(
        [], [], marker="o", linestyle="", markersize=math.sqrt(area(val)),
        markerfacecolor="#94A3B8", markeredgecolor=_SPINE, markeredgewidth=0.7,
      )
      for val in reps
    ]
    size_labels = [f"{size_label}: {val:g}" if idx == 0 else f"{val:g}" for idx, val in enumerate(reps)]
    _place_top_legend(
      ax, size_handles, size_labels, title=title, ncol=len(reps),
      fontsize=8.4, handlelength=1.4, handletextpad=0.72, columnspacing=1.35,
    )
  else:
    _set_title(ax, title, pad=10)
  fig.tight_layout()
  return fig, ax


def violin_box(
  groups, values_list, ylabel="", xlabel="", title="", sig=None,
  lang="auto", figsize=(5.2, 3.8), colors=None, sig_note=None,
):
  """Build a clean boxplot + jittered points (with subtle violin for larger n)."""
  if isinstance(values_list, dict):
    groups = [str(g) for g in (groups if groups else values_list.keys())]
    raw_lists = [values_list.get(g, []) for g in groups]
  else:
    groups, raw_lists = [str(g) for g in groups], list(values_list)

  palette = list(colors) if colors else list(OKABE_ITO)
  use_cjk = _resolve_cjk(lang, groups, xlabel, ylabel, title)
  fig, ax = _new_fig(figsize, use_cjk)
  style_pub_ax(ax, xlabel=xlabel, ylabel=ylabel, title="", grid="y", lang="zh" if use_cjk else "en")

  cleaned = [[_to_float(v) for v in seq if _to_float(v) is not None] for seq in raw_lists]
  n_groups = len(groups)
  positions = np.arange(n_groups, dtype=float)
  rng = np.random.default_rng(42)
  all_nums = [val for seq in cleaned for val in seq]
  y_min, y_max = (min(all_nums), max(all_nums)) if all_nums else (0.0, 1.0)
  y_span = max(y_max - y_min, 1.0)

  for idx, vals in enumerate(cleaned):
    color = palette[idx % len(palette)]
    if not vals:
      ax.text(positions[idx], y_min + 0.04 * y_span, "NA", ha="center", va="bottom", fontsize=8.6, style="italic", color=_MUTED)
      continue
    arr = np.asarray(vals, dtype=float)
    if len(arr) >= 8 and float(np.ptp(arr)) > 1e-9:
      vp = ax.violinplot([arr], positions=[positions[idx]], widths=0.66, showmeans=False, showmedians=False, showextrema=False)
      for body in vp["bodies"]:
        body.set_facecolor(color)
        body.set_edgecolor("none")
        body.set_alpha(0.20)
        body.set_zorder(2)
    if len(arr) >= 2:
      bp = ax.boxplot(
        [arr], positions=[positions[idx]], widths=0.36, patch_artist=True, showfliers=False, zorder=3,
        boxprops=dict(facecolor=color, edgecolor=color, linewidth=1.2, alpha=0.28),
        medianprops=dict(color=_TITLE_INK, linewidth=1.6),
        whiskerprops=dict(color=_SPINE, linewidth=1.0),
        capprops=dict(color=_SPINE, linewidth=1.0),
      )
      for box in bp["boxes"]:
        box.set_edgecolor(color)
    pt_size = 26 if len(arr) <= 15 else (14 if len(arr) <= 60 else 8)
    ax.scatter(
      positions[idx] + rng.uniform(-0.13, 0.13, size=len(arr)), arr, s=pt_size,
      color=color, edgecolors="#FFFFFF", linewidths=0.45, alpha=0.84, zorder=4,
    )

  has_star, top_y = False, y_max
  if sig is not None:
    idx_map = {name: idx for idx, name in enumerate(groups)}
    if isinstance(sig, (list, tuple)) and sig and isinstance(sig[0], (list, tuple)) and len(sig[0]) >= 3:
      cur_y = y_max + 0.06 * y_span
      for item in sig:
        left = item[0] if isinstance(item[0], int) else idx_map.get(str(item[0]))
        right = item[1] if isinstance(item[1], int) else idx_map.get(str(item[1]))
        tok = _sig_token(item[2])
        if left is None or right is None or not tok:
          continue
        has_star = has_star or ("*" in tok)
        tick_h = 0.025 * y_span
        ax.plot([left, left, right, right], [cur_y, cur_y + tick_h, cur_y + tick_h, cur_y], color=_SPINE, linewidth=0.9, zorder=5)
        _draw_sig_text(ax, 0.5 * (left + right), cur_y + tick_h + 0.01 * y_span, tok)
        top_y = cur_y + tick_h + 0.07 * y_span
        cur_y += 0.13 * y_span
    else:
      for idx, raw_tok in enumerate(sig):
        if idx >= n_groups or not cleaned[idx]:
          continue
        tok = _sig_token(raw_tok)
        if not tok or (_is_baseline_series(idx, groups[idx], cleaned[idx], cleaned, None) and _is_ns_token(tok)):
          continue
        has_star = has_star or ("*" in tok)
        y_sig = max(cleaned[idx]) + 0.05 * y_span
        _draw_sig_text(ax, positions[idx], y_sig, tok)
        top_y = max(top_y, y_sig + 0.05 * y_span)

  _set_cat_xticks(ax, positions, groups)
  ax.set_xlim(-0.55, n_groups - 0.45)
  ax.set_ylim(y_min - 0.08 * y_span, max(top_y + 0.14 * y_span, y_max + 0.22 * y_span))
  _set_title(ax, title, pad=10)
  _finalize(fig, ax, note=sig_note if sig_note else (_P_NOTE if has_star else ""))
  return fig, ax
