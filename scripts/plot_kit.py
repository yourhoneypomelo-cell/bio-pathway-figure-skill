"""Colorblind-safe publication Matplotlib charts embedded via svg_kit."""

from __future__ import annotations

import math
import os
import re
import sys
import warnings
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle
from matplotlib.ticker import LogLocator
import numpy as np

_DIR = str(Path(__file__).resolve().parent)
if _DIR not in sys.path:
  sys.path.insert(0, _DIR)

import svg_kit as sk
embed_mpl = sk.embed_mpl  # noqa: E402

CB_PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#334155", "#7C3AED")
HATCHES = ("", "///", "...", "xxx", "\\\\\\", "+++")
MARKERS = ("o", "^", "s", "D", "v", "P")
LINESTYLES = ("-", "-.", "--", ":")
_BASE_WORDS = frozenset({"ctrl", "control", "vehicle", "dmso", "untreated", "baseline", "mock", "ref", "reference", "wt"})
_BASE_ZH = ("对照", "基线", "软基质", "未处理", "空白")

def _num(val):
  if val is None or isinstance(val, bool) or type(val).__name__ == "bool_":
    return math.nan
  try:
    out = float(str(val).strip().replace("\u2212", "-"))
  except (TypeError, ValueError):
    return math.nan
  return out if math.isfinite(out) else math.nan

def _new_fig(w, h, dpi=96.0, has_cjk=False):
  plt.rcParams["svg.hashsalt"] = "biofig"
  plt.rcParams["svg.fonttype"] = "none"
  plt.rcParams["axes.unicode_minus"] = False
  plt.rcParams["font.family"] = "sans-serif"
  cjk_f = ["Noto Sans CJK SC", "Source Han Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei", "Microsoft YaHei", "SimHei"]
  lat_f = ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"]
  plt.rcParams["font.sans-serif"] = (cjk_f + lat_f) if has_cjk else (lat_f + cjk_f)
  fig, ax = plt.subplots(figsize=(max(2.4, float(w) / dpi), max(1.8, float(h) / dpi)), dpi=dpi)
  fig.patch.set_facecolor("none")
  fig.patch.set_alpha(0.0)
  ax.set_facecolor("none")
  return fig, ax

def _style(ax, grid="x", title="", xlabel="", ylabel=""):
  ax.spines["top"].set_visible(False)
  ax.spines["right"].set_visible(False)
  for side in ("left", "bottom"):
    ax.spines[side].set(color="#475569", linewidth=0.9)
  ax.set_axisbelow(True)
  if grid:
    ax.grid(axis=grid, color="#94A3B8", linestyle="--", linewidth=0.6, alpha=0.25)
  ax.tick_params(colors="#334155", labelsize=9.2, length=3.5, width=0.8)
  if title:
    ax.set_title(title, fontsize=10.6, fontweight="bold", color="#0F172A", loc="left", pad=8)
  if xlabel:
    ax.set_xlabel(xlabel, fontsize=9.6, color="#1E293B", labelpad=5, linespacing=1.65)
  if ylabel:
    ax.set_ylabel(ylabel, fontsize=9.6, color="#1E293B", labelpad=5)

def _stars(val):
  if val is None or isinstance(val, bool):
    return ""
  if isinstance(val, str):
    n = _num(val)
    if not math.isfinite(n):
      return val.strip()
    val = n
  n = _num(val)
  if not math.isfinite(n):
    return ""
  return "***" if n < 0.001 else ("**" if n < 0.01 else ("*" if n < 0.05 else ""))

def _is_ns(txt):
  return txt.strip().lower().replace(".", "") in ("ns", "n s", "not significant")

def _signed(v, digits=2):
  return f"\u2212{abs(v):.{digits}f}" if v < 0 else (f"+{v:.{digits}f}" if v > 0 else f"{0.0:.{digits}f}")

def _empty(ax, fig, x, y, w, h, title, prefix):
  _style(ax, None, title)
  ax.set(xticks=[], yticks=[])
  ax.text(0.5, 0.5, "No quantitative data", ha="center", va="center", fontsize=9.5, color="#64748B", transform=ax.transAxes)
  return sk.embed_mpl(fig, x, y, w, h, prefix=prefix)

def _fit_4pl(xa, ya):
  if len(xa) < 4:
    return None
  try:
    from scipy.optimize import curve_fit
  except ImportError:
    return None

  def _hill(xv, bot, top, ec50, slope):
    return bot + (top - bot) / (1.0 + np.power(np.clip(xv / max(ec50, 1e-18), 1e-12, 1e12), slope))

  ylo, yhi, xlo, xhi = float(ya.min()), float(ya.max()), float(xa.min()), float(xa.max())
  sp = max(yhi - ylo, 1.0)
  p0 = [ylo, yhi, math.sqrt(xlo * xhi), -1.0 if ya[-1] > ya[0] else 1.0]
  try:
    with warnings.catch_warnings():
      warnings.simplefilter("ignore")
      popt, _ = curve_fit(_hill, xa, ya, p0=p0, maxfev=4000,
          bounds=([ylo - 0.35 * sp, ylo - 0.1 * sp, xlo * 0.01, -8.0],
          [yhi + 0.1 * sp, yhi + 0.35 * sp, xhi * 100.0, 8.0]))
  except (RuntimeError, ValueError, FloatingPointError):
    return None
  return ((lambda g: _hill(g, *popt)), tuple(float(p) for p in popt)) if np.all(np.isfinite(popt)) else None

def _resolve_sig(sigs, ci, si, cat, ser, n_ser, base_idx):
  if sigs is None:
    return ""
  raw = ""
  if isinstance(sigs, dict):
    raw = sigs.get((ci, si), sigs.get((cat, ser), ""))
    if raw == "":
      s_seq = sigs.get(ser)
      if s_seq is None:
        sl = str(ser).strip().lower()
        s_seq = next((v for k, v in sigs.items() if isinstance(k, str) and k.strip().lower().replace("_", " ") == sl.replace("_", " ")), None)
      if isinstance(s_seq, (list, tuple)) and ci < len(s_seq):
        raw = s_seq[ci]
  elif isinstance(sigs, (list, tuple)) and sigs:
    if isinstance(sigs[0], (list, tuple, np.ndarray)):
      raw = sigs[si][ci] if (si < len(sigs) and ci < len(sigs[si])) else ""
    else:
      tgt = min((i for i in range(n_ser) if i not in base_idx), default=0)
      raw = sigs[ci] if (si == tgt and ci < len(sigs)) else ""
  txt = _stars(raw)
  return "" if (txt and si in base_idx and _is_ns(txt)) else txt

def diverging_bar(
  labels, values, x, y, w, h, vlim=None, qvals=None,
  xlabel="log2FC", title="", sort=True, italic_labels=False, prefix=None,
  err=None, show_q=False,
):
  _cjk = bool(re.search(r"[\u4e00-\u9fff]", " ".join([str(xlabel or ""), str(title or ""), *(str(lb) for lb in labels)])))
  fig, ax = _new_fig(w, h, has_cjk=_cjk)
  try:
    items = [
      (
        str(lb),
        _num(v),
        qvals[i] if (qvals is not None and i < len(qvals)) else None,
        max(0.0, _num(err[i])) if (err is not None and i < len(err) and math.isfinite(_num(err[i]))) else 0.0,
      )
      for i, (lb, v) in enumerate(zip(labels, values))
    ]
    if not items:
      return _empty(ax, fig, x, y, w, h, title, prefix)
    fin = [abs(v) + ev for _, v, _, ev in items if math.isfinite(v)]
    _vl = sk.norm_vlim(vlim, 0.0) if vlim is not None else 0.0
    lim = _vl if _vl > 0 else (max(fin) if fin else 1.0)
    if sort:
      items.sort(key=lambda t: (1, t[1]) if math.isfinite(t[1]) else (0, 0.0))

    pad = (max(lim * 0.11, max(fin, default=lim) * 0.095) if err is not None else lim * 0.045)
    starred = False
    lbl_fs = 7.0 if (show_q and float(w) < 420.0) else (7.6 if (show_q and float(w) < 510.0) else (8.4 if show_q else 9.0))
    tags_neg, tags_pos = [], []
    ekw = {"ecolor": "#1E293B", "elinewidth": 0.9, "capsize": 2.4}
    for i, (_, val, qv, ev) in enumerate(items):
      if math.isfinite(val):
        xerr = ev if (err is not None and ev > 0) else None
        ax.barh(i, val, height=0.66, xerr=xerr, error_kw=ekw,
            color=sk.rdbu_r(val, lim), edgecolor="#475569", linewidth=0.55)
        qnum = _num(qv) if qv is not None else math.nan
        if show_q and math.isfinite(qnum):
          if float(w) < 420.0 and qnum < 1e-3:
            qtxt = f"q={qnum:.0e}".replace("e-0", "e-")
          else:
            qtxt = f"q={qnum:.4f}".rstrip("0").rstrip(".") if qnum >= 1e-4 else f"q={qnum:.1e}"
          two_line = (float(w) < 510.0) and ((float(h) / max(1, len(items))) >= 42.0)
          tag = f"{_signed(val)}\n{qtxt}" if two_line else f"{_signed(val)} {qtxt}"
        elif err is not None and ev > 0 and qv is None:
          tag = f"{_signed(val)} \u00b1 {ev:.2f}"
        else:
          st = _stars(qv)
          st = "" if (st and _is_ns(st)) else st
          starred = starred or bool(st)
          tag = f"{_signed(val)} {st}" if st else _signed(val)
        tip = val + (ev + pad if val >= 0 else -(ev + pad))
        ax.text(tip, i, tag, va="center", linespacing=0.92,
            ha="left" if val >= 0 else "right", fontsize=lbl_fs, color="#1E293B")
        tag_w_ch = max((len(ln) for ln in tag.splitlines()), default=len(tag))
        (tags_pos if val >= 0 else tags_neg).append((abs(val) + ev, tag_w_ch))
      else:
        ax.barh(i, 0.0, height=0.66, color="#F1F5F9", hatch="///", edgecolor="#CBD5E1")
        ax.text(pad, i, "NA", va="center", ha="left", fontsize=9.0, color="#64748B")

    ax.axvline(0.0, color="#334155", linewidth=1.0, zorder=3)
    base_span = max(max(fin, default=0.0), lim)
    max_yt = max((len(t[0]) for t in items), default=8)
    half_pt = max(62.0, (float(w) * 0.75 - min(160.0, max_yt * 5.2 + 16.0)) * 0.48)
    char_pt = lbl_fs * 0.54
    def _side_need(entries):
      best = base_span * 1.15
      for mag, nch in entries:
        frac = min(0.64, (nch * char_pt + 12.0) / half_pt)
        best = max(best, (mag + pad) / max(0.28, 1.0 - frac))
      return best
    left_lim = _side_need(tags_neg)
    right_lim = _side_need(tags_pos)
    sym = max(left_lim, right_lim, base_span * (1.58 if starred else 1.38))
    ax.set_xlim(-sym, sym)
    ax.set_yticks(np.arange(len(items)))
    ax.set_yticklabels([t[0] for t in items], fontsize=9.3, fontstyle="italic" if italic_labels else "normal")
    x_lbl = f"{xlabel}\n* q<0.05   ** q<0.01   *** q<0.001" if starred else xlabel
    _style(ax, "x", title, xlabel=x_lbl)
    fig.tight_layout()
    ax_w_pt = max(84.0, ax.get_position().width * fig.get_figwidth() * 72.0)
    half_exact = max(42.0, ax_w_pt * 0.48)
    def _exact_need(entries):
      best = base_span * 1.15
      for mag, nch in entries:
        frac = min(0.76, (nch * lbl_fs * 0.62 + 16.0) / half_exact)
        best = max(best, (mag + pad) / max(0.18, 1.0 - frac))
      return best
    sym2 = max(sym, _exact_need(tags_neg), _exact_need(tags_pos))
    # Cap runaway whitespace without ever clipping negative bar+q labels into the y-axis spine
    max_mult = 2.85 if show_q else 2.15
    sym_cap = max(base_span * 1.45, min(sym2, base_span * max_mult))
    ax.set_xlim(-sym_cap, sym_cap)
    step = 2.0 if (lim <= 4.2 and sym_cap > 6.2 and float(w) < 420.0) else (1.0 if lim <= 4.2 else (2.0 if lim <= 8.5 else max(1.0, round(lim / 3.0))))
    k_max = max(1, int(math.floor(lim / step + 1e-6)))
    ticks = [round(-k * step, 4) for k in range(k_max, 0, -1)] + [0.0] + [round(k * step, 4) for k in range(1, k_max + 1)]
    ax.set_xticks(ticks)
    ax.set_xticklabels([("\u2212" + f"{abs(t):g}") if t < 0 else f"{t:g}" for t in ticks], fontsize=8.8)
    fig.tight_layout()
    return sk.embed_mpl(fig, x, y, w, h, prefix=prefix)
  finally:
    plt.close(fig)

def _parse_series(series, n_cat, hatch, err=None):
  entries = (
    [{"name": str(k), **(v if isinstance(v, dict) else {"vals": v})} for k, v in series.items()]
    if isinstance(series, dict) else list(series)
  )
  out = []
  for i, entry in enumerate(entries):
    is_d = isinstance(entry, dict)
    name = str(entry.get("name", f"Series {i + 1}") if is_d else entry[0])
    vals = ([_num(v) for v in (entry.get("vals", []) if is_d else entry[1])] + [math.nan] * n_cat)[:n_cat]
    raw_e = entry.get("err") if is_d else None
    if raw_e is None and err is not None:
      if isinstance(err, dict):
        raw_e = err.get(name)
      elif isinstance(err, (list, tuple)) and i < len(err):
        raw_e = err[i]
    errs = ([max(0.0, _num(e)) if math.isfinite(_num(e)) else 0.0 for e in raw_e] + [0.0] * n_cat)[:n_cat] if raw_e is not None else None
    col = (entry.get("color") if is_d else None) or CB_PALETTE[i % len(CB_PALETTE)]
    hpat = entry["hatch"] if (is_d and "hatch" in entry) else (HATCHES[i % len(HATCHES)] if hatch else "")
    out.append((name, vals, errs, col, hpat))
  return out

def grouped_bar(
  categories, series, x, y, w, h, baseline=None, sig_labels=None,
  xlabel="", title="", horizontal=True, hatch=True, italic_cats=False, prefix=None,
  show_values=True, vlim=None, err=None, ylabel="",
):
  _snames = list(series.keys()) if isinstance(series, dict) else [str(e.get("name", "") if isinstance(e, dict) else e[0]) for e in (series or ())]
  _cjk = bool(re.search(r"[\u4e00-\u9fff]", " ".join([str(xlabel or ""), str(ylabel or ""), str(title or ""), *(str(c) for c in categories), *_snames])))
  fig, ax = _new_fig(w, h, has_cjk=_cjk)
  try:
    cats = [str(c) for c in categories]
    if not cats or not series:
      return _empty(ax, fig, x, y, w, h, title, prefix)
    parsed = _parse_series(series, len(cats), hatch, err=err)
    bval = _num(baseline) if isinstance(baseline, (int, float)) and not isinstance(baseline, bool) else math.nan
    has_var = any(
      len({round(v, 4) for v in vs if math.isfinite(v)}) > 1
      for _, vs, *_ in parsed
    )
    base_idx = {
      i for i, (nm, vs, *_) in enumerate(parsed)
      if (isinstance(baseline, str) and nm.strip().lower() == baseline.strip().lower())
      or any(tok in _BASE_WORDS for tok in nm.lower().replace("-", " ").split())
      or any(zw in nm for zw in _BASE_ZH)
      or (math.isfinite(bval) and (fv := [v for v in vs if math.isfinite(v)]) and all(abs(v - bval) < 1e-9 for v in fv))
      or (len(parsed) >= 2 and has_var and (fv := [v for v in vs if math.isfinite(v)]) and all(abs(v - 1.0) < 1e-6 for v in fv))
    }
    n_cat, n_ser = len(cats), len(parsed)
    bw, base_pos, ext = (0.82 if horizontal else 0.78) / n_ser, np.arange(n_cat, dtype=float), [0.0]
    ekw = {"ecolor": "#1E293B", "elinewidth": 0.9, "capsize": 2.4}
    for si, (nm, vs, errs, col, hpat) in enumerate(parsed):
      pos = base_pos + (si - (n_ser - 1) / 2.0) * bw
      va = np.array([v if math.isfinite(v) else 0.0 for v in vs], dtype=float)
      kw = {"color": col, "hatch": hpat, "edgecolor": "#1E293B", "linewidth": 0.55, "label": nm, "error_kw": ekw}
      (ax.barh(pos, va, height=bw * 0.82, xerr=errs, **kw) if horizontal
      else ax.bar(pos, va, width=bw * 0.9, yerr=errs, **kw))
      ext.extend(v + (errs[ci] if errs else 0.0) * (1 if v >= 0 else -1) for ci, v in enumerate(vs) if math.isfinite(v))

    lo_raw, hi_raw = min(ext), max(ext)
    has_neg = lo_raw < 0
    _vl_g = sk.norm_vlim(vlim, 0.0) if vlim is not None else 0.0
    span = max(hi_raw - lo_raw, (_vl_g * (2.0 if has_neg else 1.0)) if _vl_g > 0 else 1.0, 1.0)
    max_tag_len = 0
    bar_px = (float(h if horizontal else w) * 0.72) / max(1, n_cat * n_ser)
    v_tips = {}
    for ci in range(n_cat):
      row_prev_y = None
      for si, (nm, vs, errs, *_) in enumerate(parsed):
        off = (si - (n_ser - 1) / 2.0) * bw
        v = vs[ci]
        if not math.isfinite(v):
          if horizontal:
            ax.text(span * 0.025, base_pos[ci] + off, "NA", va="center", ha="left", fontsize=7.8, color="#64748B")
          else:
            ax.text(base_pos[ci] + off, span * 0.025, "NA", ha="center", va="bottom", fontsize=7.8, color="#64748B")
          continue
        sig = _resolve_sig(sig_labels, ci, si, cats[ci], nm, n_ser, base_idx)
        use_v = show_values and (horizontal or not (sig and bar_px < 24.0))
        vstr = (_signed(v) if has_neg else f"{v:.2f}".rstrip("0").rstrip(".")) if use_v else ""
        lbl_t = f"{vstr} {sig}".strip() if (vstr or sig) else ""
        if not lbl_t:
          continue
        max_tag_len = max(max_tag_len, len(lbl_t))
        tip = v + ((errs[ci] if errs else 0.0) + span * 0.028) * (1 if v >= 0 else -1)
        fs_t = (6.4 if bar_px < 17.5 else (7.0 if bar_px < 26.0 else 7.9)) if (use_v and n_ser >= 2) else 8.6
        val_kw = {"fontsize": fs_t, "color": "#0F172A", "zorder": 5}
        if math.isfinite(bval):
          val_kw["bbox"] = {"boxstyle": "round,pad=0.14", "fc": "#FFFFFF", "ec": "none", "alpha": 0.90}
        if horizontal:
          ax.text(tip, base_pos[ci] + off, lbl_t, va="center", ha="left" if v >= 0 else "right", **val_kw)
        else:
          if row_prev_y is not None and bar_px < 36.0 and abs(tip - row_prev_y) < span * 0.085:
            tip = row_prev_y + span * 0.095 * (1 if v >= 0 else -1)
          row_prev_y = tip
          v_tips[(ci, si)] = tip
          ax.text(base_pos[ci] + off, tip, lbl_t, ha="center", va="bottom" if v >= 0 else "top", **val_kw)

    if math.isfinite(bval):
      (ax.axvline if horizontal else ax.axhline)(bval, color="#475569", linestyle="--", linewidth=1.0, zorder=2)
    if v_tips:
      hi_raw = max(hi_raw, max(v_tips.values()))
      lo_raw = min(lo_raw, min(v_tips.values()))
    pad_d = span * (max(0.18, min(0.42 if not horizontal else 0.30, 0.11 + max_tag_len * 0.025)) if (show_values or sig_labels) else 0.12)
    vl = sk.norm_vlim(vlim, 0.0) if vlim is not None else 0.0
    lim_lo = min(-vl, lo_raw - pad_d) if has_neg else 0.0
    lim_hi = max(vl, hi_raw + pad_d) if (hi_raw > 0 or vl > 0) else span * 0.12
    fst = "italic" if italic_cats else "normal"
    if horizontal:
      ax.set_yticks(base_pos)
      ax.set_yticklabels(cats, fontsize=9.3, fontstyle=fst)
      ax.invert_yaxis()
      ax.set_xlim(lim_lo, lim_hi)
      _style(ax, "x", "" if n_ser > 1 else title, xlabel=xlabel or ylabel, ylabel=ylabel if xlabel else "")
    else:
      ax.set_xticks(base_pos)
      ax.set_xticklabels(cats, fontsize=9.3, fontstyle=fst, rotation=25 if n_cat >= 5 else 0, ha="right" if n_cat >= 5 else "center")
      ax.set_ylim(lim_lo, lim_hi)
      _metric_re = re.compile(r"expr|fold|ratio|mean|rel|%|fc|nes|score|viab|conc|量|表达|比值|相对", re.I)
      eff_xl = xlabel if (ylabel or not _metric_re.search(xlabel or "")) else ""
      eff_yl = ylabel or (xlabel if _metric_re.search(xlabel or "") else "")
      _style(ax, "y", "" if n_ser > 1 else title, xlabel=eff_xl, ylabel=eff_yl)
    if n_ser > 1:
      if title:
        ax.set_title(title, fontsize=10.6, fontweight="bold", color="#0F172A", loc="left", pad=22)
      ax.legend(frameon=False, fontsize=8.6, loc="lower center", bbox_to_anchor=(0.5, 1.01),
           ncol=min(n_ser, 3), handletextpad=0.35, columnspacing=0.9)
    fig.tight_layout()
    return sk.embed_mpl(fig, x, y, w, h, prefix=prefix)
  finally:
    plt.close(fig)

def dose_response(
  conc, curves, x, y, w, h,
  xlabel="Concentration (\u00b5M, log scale)", ylabel="Viability (% of control)",
  ic50_line=50.0, title="", fit_4pl=True, prefix=None, ylim=None,
):
  # Defensive positional adaptation (e.g. caller passed ic50_line, title, ylim right after h)
  if isinstance(xlabel, (int, float, bool)) or xlabel is None:
    _p_ic, _p_ti, _p_yl = xlabel, ylabel, ic50_line
    xlabel = "Concentration (\u00b5M, log scale)"
    ylabel = "Viability (% of control)"
    ic50_line = _p_ic
    if isinstance(_p_ti, str) and not title:
      title = _p_ti
    if isinstance(_p_yl, (list, tuple)) and ylim is None:
      ylim = _p_yl
  if isinstance(ic50_line, (list, tuple)):
    if ylim is None:
      ylim = ic50_line
    ic50_line = 50.0
  if isinstance(ic50_line, str):
    if not title:
      title = ic50_line
    ic50_line = 50.0
  if ic50_line is True:
    ic50_line = 50.0
  elif ic50_line is False:
    ic50_line = None
  elif ic50_line is not None:
    ic50_line = _num(ic50_line)
    if not math.isfinite(ic50_line):
      ic50_line = 50.0
  def _norm_curves(raw):
    if isinstance(raw, dict):
      out = []
      for k, v in raw.items():
        if isinstance(v, dict):
          out.append({"name": str(k), **v})
        elif isinstance(v, (list, tuple)) and len(v) in (2, 3) and isinstance(v[0], (list, tuple, np.ndarray)):
          rec = {"name": str(k), "y": v[0], "yerr": v[1]}
          if len(v) == 3:
            rec["ic50"] = v[2]
          out.append(rec)
        else:
          out.append({"name": str(k), "y": v})
      return out
    return list(raw or ())

  entries = _norm_curves(curves)
  _cnames = [str((e.get("name") or e.get("label") or "") if isinstance(e, dict) else (e[0] if e else "")) for e in entries]
  _cjk = bool(re.search(r"[\u4e00-\u9fff]", " ".join([str(xlabel or ""), str(ylabel or ""), str(title or ""), *_cnames])))
  fig, ax = _new_fig(w, h, has_cjk=_cjk)
  try:
    cf = [_num(c) for c in conc]
    if not cf or not entries:
      return _empty(ax, fig, x, y, w, h, title, prefix)
    drops, y_all = [], []
    for i, rc in enumerate(entries):
      is_d = isinstance(rc, dict)
      name = str((rc.get("name") or rc.get("label") or f"Curve {i + 1}") if is_d else rc[0])
      raw_y = (next((rc[k] for k in ("y", "mean", "vals", "values") if rc.get(k) is not None), []) if is_d else rc[1])
      ys = [_num(v) for v in raw_y]
      raw_ye = (
        next((rc[k] for k in ("yerr", "err", "sd", "sem", "std") if rc.get(k) is not None), None)
        if is_d else (rc[2] if len(rc) >= 3 and isinstance(rc[2], (list, tuple, np.ndarray)) else None)
      )
      ye = [_num(v) for v in raw_ye] if raw_ye is not None else None
      raw_ic50 = rc.get("ic50") if is_d else (rc[3] if len(rc) >= 4 else (rc[2] if len(rc) == 3 and not isinstance(rc[2], (list, tuple, np.ndarray)) else None))
      ic50 = _num(raw_ic50)
      col = (rc.get("color") if is_d else None) or CB_PALETTE[i % len(CB_PALETTE)]
      mk = (rc.get("marker") if is_d else None) or MARKERS[i % len(MARKERS)]
      ls = (rc.get("ls") if is_d else None) or LINESTYLES[i % len(LINESTYLES)]
      pts = sorted((xv, yv, ye[k] if (ye and k < len(ye) and math.isfinite(ye[k])) else 0.0)
            for k, (xv, yv) in enumerate(zip(cf, ys)) if math.isfinite(xv) and xv > 0 and math.isfinite(yv))
      if not pts:
        continue
      xa, ya, ea = (np.array([p[j] for p in pts], dtype=float) for j in range(3))
      y_all.extend((ya + ea).tolist())
      y_all.extend((ya - ea).tolist())
      fit = _fit_4pl(xa, ya) if fit_4pl else None
      if fit is not None:
        fn, (bot, top, ec50_f, slope) = fit
        grid = np.geomspace(float(xa[0]), float(xa[-1]), 140)
        ax.plot(grid, fn(grid), color=col, linestyle=ls, linewidth=1.7, zorder=2)
        if not math.isfinite(ic50) and ic50_line is not None and (bot - ic50_line) * (top - ic50_line) < 0 and abs(slope) > 1e-6:
          cand = ec50_f * (((top - ic50_line) / (ic50_line - bot)) ** (1.0 / slope))
          ic50 = cand if xa[0] <= cand <= xa[-1] else math.nan
      else:
        ax.plot(xa, ya, color=col, linestyle=ls, linewidth=1.6, zorder=2)
        if not math.isfinite(ic50) and ic50_line is not None:
          for k in range(len(xa) - 1):
            if (ya[k] - ic50_line) * (ya[k + 1] - ic50_line) <= 0 and ya[k] != ya[k + 1]:
              frac = (ic50_line - ya[k]) / (ya[k + 1] - ya[k])
              ic50 = 10.0 ** (math.log10(xa[k]) + frac * (math.log10(xa[k + 1]) - math.log10(xa[k])))
              break
      _unit = " \u00b5M" if ("\u00b5M" in str(xlabel) or "\u03bcM" in str(xlabel) or "uM" in str(xlabel)) else ""
      lbl = f"{name} (IC50={ic50:.2g}{_unit})" if (math.isfinite(ic50) and ic50 > 0) else name
      ax.errorbar(xa, ya, yerr=ea if np.any(ea > 0) else None, fmt=mk, color=col, markersize=5.6,
            markeredgecolor="#FFFFFF", markeredgewidth=0.65, ecolor=col, elinewidth=0.9, capsize=2.5, label=lbl, zorder=4)
      if math.isfinite(ic50) and ic50 > 0:
        yref = float(ic50_line) if ic50_line is not None else float(np.interp(math.log10(ic50), np.log10(xa), ya))
        drops.append((ic50, yref, col))

    if not y_all:
      return _empty(ax, fig, x, y, w, h, title, prefix)
    ax.set_xscale("log")
    ax.xaxis.set_minor_locator(LogLocator(base=10.0, subs=tuple(np.arange(2, 10) * 0.1)))
    ax.tick_params(axis="x", which="minor", length=2.2, width=0.6, colors="#64748B")
    if isinstance(ylim, (list, tuple)) and len(ylim) == 2 and all(math.isfinite(_num(v)) for v in ylim):
      ylo, yhi = float(_num(ylim[0])), float(_num(ylim[1]))
    else:
      ylo = min(0.0, min(y_all) - 6.0)
      yhi = max(y_all) + max(8.0, (max(y_all) - ylo) * 0.12)
    ax.set_ylim(ylo, yhi)
    if ic50_line is not None:
      ax.axhline(ic50_line, color="#64748B", linestyle="--", linewidth=0.9, alpha=0.8, zorder=1)
    for xv, yv, col in drops:
      ax.plot([xv, xv], [ylo, yv], color=col, linestyle=":", linewidth=1.05, alpha=0.65, zorder=1)
      ax.plot(xv, yv, marker="o", markersize=3.4, color=col, zorder=5)
    _style(ax, "both", "", xlabel=xlabel, ylabel=ylabel)
    n_crv = max(1, len(ax.get_legend_handles_labels()[0]))
    ncol = 1 if (n_crv == 2 and w < 380) else min(n_crv, 2)
    n_rows = max(1, math.ceil(n_crv / ncol))
    if title:
      ax.set_title(title, fontsize=10.6, fontweight="bold", color="#0F172A", loc="left", pad=10 + 16 * n_rows)
    ax.legend(frameon=False, fontsize=8.0, loc="lower center", bbox_to_anchor=(0.5, 1.02),
         ncol=ncol, handletextpad=0.3, columnspacing=0.7, borderaxespad=0.2)
    fig.tight_layout()
    return sk.embed_mpl(fig, x, y, w, h, prefix=prefix)
  finally:
    plt.close(fig)

def volcano_plot(
  log2fc, neglog10p, x, y, w, h, labels=None, fc_thr=1.0, p_thr=1.301, top_n=8,
  xlabel="log2 fold change", ylabel="-log10(FDR q)", title="", prefix=None,
):
  fig, ax = _new_fig(w, h)
  try:
    rows = [(fc, pv, str(labels[i]) if (labels is not None and i < len(labels) and labels[i]) else "")
        for i, (fc, pv) in enumerate((_num(a), _num(b)) for a, b in zip(log2fc, neglog10p))
        if math.isfinite(fc) and math.isfinite(pv)]
    if not rows:
      return _empty(ax, fig, x, y, w, h, title, prefix)
    fcs, ps = np.array([r[0] for r in rows]), np.array([r[1] for r in rows])
    up, dn = (fcs >= fc_thr) & (ps >= p_thr), (fcs <= -fc_thr) & (ps >= p_thr)
    ns = ~(up | dn)
    for mask, col, sz, al, ec, name, z in (
      (ns, "#CBD5E1", 18, 0.72, "none", "NS", 2),
      (dn, "#2166AC", 28, 0.88, "#FFFFFF", "Down", 3),
      (up, "#B2182B", 28, 0.88, "#FFFFFF", "Up", 3),
    ):
      ax.scatter(fcs[mask], ps[mask], s=sz, color=col, alpha=al, edgecolors=ec, linewidths=0.4, label=f"{name} ({int(mask.sum())})", zorder=z)
    for xv in (-fc_thr, fc_thr):
      ax.axvline(xv, color="#64748B", linestyle="--", linewidth=0.85, zorder=1)
    ax.axhline(p_thr, color="#64748B", linestyle="--", linewidth=0.85, zorder=1)
    mfc, mp = max(float(np.abs(fcs).max()), fc_thr * 1.4, 1.0), max(float(ps.max()), p_thr * 1.4, 1.0)
    ax.set(xlim=(-mfc * 1.24, mfc * 1.24), ylim=(0.0, mp * 1.28))

    if labels is not None and top_n > 0:
      cands = [(pv * abs(fc) / max(fc_thr, 0.5), fc, pv, lb) for (fc, pv, lb), sg in zip(rows, up | dn) if lb and sg]
      cands = cands or [(pv * abs(fc), fc, pv, lb) for fc, pv, lb in rows if lb]
      placed, xs, ys_ = [], mfc * 2.48, mp * 1.28
      for _, fc, pv, lb in sorted(cands, reverse=True)[:top_n]:
        tx, ty = fc, pv + ys_ * 0.065
        for step in range(14):
          if not any(abs(tx - px) < xs * 0.16 and abs(ty - py) < ys_ * 0.14 for px, py in placed):
            break
          dx_s = -0.09 if (fc >= 0 and step % 2 == 0) else (0.09 if fc < 0 and step % 2 == 0 else 0.0)
          dy_s = 0.09 if step % 2 == 1 else -0.06
          tx, ty = tx + xs * dx_s, max(ys_ * 0.12, ty + ys_ * dy_s)
        tx, ty = max(-mfc * 1.04, min(mfc * 1.04, tx)), min(ty, ys_ * 0.93)
        placed.append((tx, ty))
        ax.annotate(lb, xy=(fc, pv), xytext=(tx, ty), fontsize=8.8, color="#0F172A", ha="center", va="bottom",
              arrowprops={"arrowstyle": "-", "color": "#94A3B8", "lw": 0.6})
    _style(ax, "both", "", xlabel=xlabel, ylabel=ylabel)
    if title:
      ax.set_title(title, fontsize=10.6, fontweight="bold", color="#0F172A", loc="left", pad=22)
    ax.legend(frameon=False, fontsize=9.0, loc="lower center", bbox_to_anchor=(0.5, 1.0),
         ncol=3, handletextpad=0.25, columnspacing=0.8)
    fig.tight_layout()
    return sk.embed_mpl(fig, x, y, w, h, prefix=prefix)
  finally:
    plt.close(fig)

def heatmap_panel(
  matrix, row_labels, col_labels, x, y, w, h, vlim=None,
  cbar_label="log2FC", annotate=True, title="", prefix=None,
):
  fig, ax = _new_fig(w, h)
  try:
    arr = np.array([[_num(v) for v in row] for row in matrix], dtype=float)
    if arr.ndim != 2 or arr.size == 0:
      return _empty(ax, fig, x, y, w, h, title, prefix)
    nr, nc = arr.shape
    fin = arr[np.isfinite(arr)]
    _vl_h = sk.norm_vlim(vlim, 0.0) if vlim is not None else 0.0
    lim = (_vl_h if _vl_h > 0 else (float(np.abs(fin).max()) if fin.size else 1.0)) or 1.0
    dig = 1 if nc >= 6 else 2
    for r in range(nr):
      for c in range(nc):
        val = arr[r, c]
        if not math.isfinite(val):
          ax.add_patch(Rectangle((c - 0.5, r - 0.5), 1.0, 1.0, facecolor="#F1F5F9", edgecolor="#CBD5E1", hatch="///", linewidth=0.8))
          if annotate:
            ax.text(c, r, "NA", ha="center", va="center", fontsize=9.0, color="#475569")
        else:
          col_hex = sk.rdbu_r(val, lim)
          ax.add_patch(Rectangle((c - 0.5, r - 0.5), 1.0, 1.0, facecolor=col_hex, edgecolor="#FFFFFF", linewidth=1.0))
          if annotate:
            txt = f"\u2212{abs(val):.{dig}f}" if val < 0 else f"{val:.{dig}f}"
            ax.text(c, r, txt, ha="center", va="center", fontsize=9.0, color=sk.text_on(col_hex))
    ax.set_xlim(-0.5, nc - 0.5)
    ax.set_ylim(nr - 0.5, -0.5)

    cl, rl = [str(c) for c in col_labels[:nc]], [str(r) for r in row_labels[:nr]]
    rot = 32 if nc >= 5 or any(len(c) > 9 for c in cl) else 0
    ax.set_xticks(np.arange(len(cl)))
    ax.set_xticklabels(cl, fontsize=9.2, rotation=rot, ha="right" if rot else "center")
    ax.set_yticks(np.arange(len(rl)))
    ax.set_yticklabels(rl, fontsize=9.2)
    for sp in ax.spines.values():
      sp.set(edgecolor="#94A3B8", linewidth=0.8)
    if title:
      ax.set_title(title, fontsize=10.6, fontweight="bold", color="#0F172A", loc="left", pad=8)
    # Pure vector colorbar (zero embedded base64 raster <image> tags in exported SVG)
    cax = ax.inset_axes([1.04, 0.0, 0.055, 1.0])
    n_steps = 40
    step_h = (2.0 * lim) / n_steps
    for si in range(n_steps):
      y0 = -lim + si * step_h
      ym = y0 + 0.5 * step_h
      cax.add_patch(Rectangle((0.0, y0), 1.0, step_h * 1.04, facecolor=sk.rdbu_r(ym, lim), edgecolor="none"))
    cax.set_xlim(0.0, 1.0)
    cax.set_ylim(-lim, lim)
    cax.set_xticks([])
    cax.yaxis.tick_right()
    cax.yaxis.set_label_position("right")
    cax.set_yticks([-lim, 0.0, lim])
    cax.set_yticklabels([f"\u2212{lim:g}", "0", f"+{lim:g}"], fontsize=9.0, color="#334155")
    cax.set_ylabel(cbar_label, fontsize=9.2, color="#1E293B", labelpad=5)
    for sp in cax.spines.values():
      sp.set(edgecolor="#64748B", linewidth=0.7)
    fig.tight_layout()
    return sk.embed_mpl(fig, x, y, w, h, prefix=prefix)
  finally:
    plt.close(fig)

def box_strip_plot(groups, x, y, w, h, ylabel="", title="", prefix=None):
  fig, ax = _new_fig(w, h)
  try:
    cleaned = [(str(n), np.array([v for v in (_num(i) for i in vs) if math.isfinite(v)], dtype=float)) for n, vs in groups]
    if not cleaned or all(a.size == 0 for _, a in cleaned):
      return _empty(ax, fig, x, y, w, h, title, prefix)
    pos = np.arange(1, len(cleaned) + 1, dtype=float)
    ne = [i for i, (_, a) in enumerate(cleaned) if a.size > 0]
    bp = ax.boxplot([cleaned[i][1] for i in ne], positions=[pos[i] for i in ne], widths=0.48,
        patch_artist=True, showfliers=False,
        medianprops={"color": "#0F172A", "linewidth": 1.6},
        whiskerprops={"color": "#475569", "linewidth": 1.0},
        capprops={"color": "#475569", "linewidth": 1.0})
    for box, i in zip(bp["boxes"], ne):
      box.set(facecolor=CB_PALETTE[i % len(CB_PALETTE)], alpha=0.26, edgecolor=CB_PALETTE[i % len(CB_PALETTE)], linewidth=1.1)
    rng = np.random.default_rng(42)
    for i, (p, (_, arr)) in enumerate(zip(pos, cleaned)):
      if arr.size:
        jit = rng.uniform(-0.14, 0.14, size=arr.size) if arr.size > 1 else np.zeros(1)
        ax.scatter(p + jit, arr, s=26, color=CB_PALETTE[i % len(CB_PALETTE)],
             marker=MARKERS[i % len(MARKERS)], alpha=0.86, edgecolors="#FFFFFF", linewidths=0.5, zorder=4)
    ax.set_xticks(pos)
    ax.set_xticklabels([f"{n}\n(n={a.size})" for n, a in cleaned], fontsize=9.1)
    ax.set_xlim(0.4, len(cleaned) + 0.6)
    _style(ax, "y", title, ylabel=ylabel)
    fig.tight_layout()
    return sk.embed_mpl(fig, x, y, w, h, prefix=prefix)
  finally:
    plt.close(fig)
