# Quantitative Chart Recipes (`plot_kit` & `svg_kit.embed_mpl`, `v7.4`)

Use `plot_kit` for standard numeric tables (`.csv`/`.xlsx`/`.tsv`) — pure-vector editable `<text>` (`svg.fonttype="none"`, deterministic `svg.hashsalt="biofig"`, CJK-safe sans-serif stack, zero `<image>` rasters, auto-closes figure, returns SVG fragment `-> str` at `x,y,w,h`). For custom kinetics/survival/multi-axis plots, author a clean Matplotlib figure and embed via `sk.embed_mpl(fig, x, y, w, h, prefix=...)`. Never write raw `plt.barh` with inside-bar text!

| Data Pattern | Function & Key Args (`-> str`) | Standard |
| --- | --- | --- |
| Fold-change / GSEA NES (`±SEM`, `q`) | `diverging_bar(labels, values, x, y, w, h, vlim=None, qvals=None, xlabel='log2FC', err=None, show_q=False, sort=True, italic_labels=False, prefix=None)` | Exact post-`tight_layout` headroom clear of error bars & spines; shared `rdbu_r` `vlim` |
| Multi-condition means (`±SD/SEM`) | `grouped_bar(cats, series, x, y, w, h, baseline=None, sig_labels=None, xlabel='', ylabel='', horizontal=True, hatch=True, show_values=True, vlim=None, err=None, prefix=None)` | Okabe-Ito + hatch + vertical stagger; bilingual/all-`1.0` baseline auto-suppressed from `ns`; distinct `xlabel`/`ylabel` |
| Concentration (`IC50`/`EC50`) | `dose_response(conc, curves, x, y, w, h, ic50_line=50.0, fit_4pl=True, prefix=None)` | Semi-log minor ticks, 4PL Hill fit + `IC50` |
| Differential omics | `volcano_plot(log2fc, neglog10p, x, y, w, h, labels=None, fc_thr=1.0, p_thr=1.301, top_n=8, prefix=None)` | `±fc_thr`/`p_thr` dashed lines + callouts |
| Entity × condition matrix | `heatmap_panel(matrix, rows, cols, x, y, w, h, vlim=None, annotate=True, prefix=None)` | Pure-vector `<rect>` tiles + `NA` hatch |
| Small-N replicates (`n>=3`) | `box_strip_plot(groups, x, y, w, h, ylabel='', prefix=None)` | Quantile boxes + deterministic jitter |

- Match `vlim` across Panel A, `sk.colorbar()`, and Panel B. Use a unique `prefix` (`"pb"`, `"pc"`) per embedded chart; never stamp `ns` on baseline controls, never invent unstated statistical test names, and never impute `NA` as `0`.

```python
import plot_kit as pk
def build_panel_b(x=900, y=90, w=540, h=300, vlim=3.5):
    return pk.diverging_bar(["Path-A", "Path-B", "Path-C"], [2.41, 1.82, -2.38], x, y, w, h,
        vlim=vlim, qvals=[0.0004, 0.0028, 0.0005], err=[0.18, 0.14, 0.20], show_q=True, xlabel="NES ± SEM", prefix="pb")
```
