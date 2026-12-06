# Quantitative Chart Recipes (`plot_kit` & `embed_mpl`)

ALWAYS use `plot_kit` for numeric tables (`.csv`/`.xlsx`/`.tsv`) — pure-vector editable `<text>` (`svg.fonttype="none"`, zero `<image>` rasters, auto-closes figure, returns SVG fragment `-> str` at `x,y,w,h`). Never write raw `plt.barh` with inside-bar text!

| Data Pattern | Function & Key Args (`-> str`) | Standard |
| --- | --- | --- |
| Fold-change / GSEA NES (`±SEM`, `q`) | `diverging_bar(labels, values, x, y, w, h, vlim=None, qvals=None, xlabel='log2FC', err=None, show_q=False, sort=True, italic_labels=False, prefix=None)` | External `±SEM`/`q` labels clear of error bars; shared `rdbu_r` `vlim` |
| Multi-condition means (`±SD/SEM`) | `grouped_bar(cats, series, x, y, w, h, baseline=None, sig_labels=None, xlabel='', ylabel='', err=None, horizontal=True, hatch=True, show_values=True, vlim=None, prefix=None)` | Colorblind-safe + hatch + `±SEM`; `xlabel` = numeric unit, `ylabel` = category; pass dict/2D `sig_labels` per series; no `ns` on baseline |
| Concentration (`IC50`/`EC50`) | `dose_response(conc, curves, x, y, w, h, ic50_line=50.0, fit_4pl=True, prefix=None)` | Semi-log minor ticks, 4PL Hill fit + `IC50` |
| Differential omics | `volcano_plot(log2fc, neglog10p, x, y, w, h, labels=None, fc_thr=1.0, p_thr=1.301, top_n=8, prefix=None)` | `±fc_thr`/`p_thr` dashed lines + callouts |
| Entity × condition matrix | `heatmap_panel(matrix, rows, cols, x, y, w, h, vlim=None, annotate=True, prefix=None)` | Pure-vector `<rect>` tiles + `NA` hatch |
| Small-N replicates (`n>=3`) | `box_strip_plot(groups, x, y, w, h, ylabel='', prefix=None)` | Quantile boxes + deterministic jitter |

- Match `vlim` across Panel A, `sk.colorbar()`, and Panel B; NEVER plot incompatible units (e.g., `hours` + `fold`) on one bar chart or place an `RdBu` colorbar under a categorical `grouped_bar`. Unique `prefix` (`"pb"`, `"pc"`) per embedded chart; never stamp `ns` on baseline controls or impute `NA` as `0`.

## Arbitrary Real-Paper Charts (`sk.embed_mpl` Escape Hatch)

For real-paper Source Data chart types outside the 6 presets above (e.g., time-course / line kinetics with error bands, scatter + regression, GO/KEGG enrichment dot-plot, stacked composition bars, Kaplan-Meier survival curve, or multi-facet subplots), build a clean Matplotlib figure (`svg.fonttype="none"`, Okabe-Ito colorblind-safe colors, zero inside-bar text) and embed it as pure vector SVG via `sk.embed_mpl(fig, x, y, w, h, prefix="pc")`:

```python
import matplotlib.pyplot as plt, svg_kit as sk
def build_timecourse(x=900, y=90, w=540, h=300):
    fig, ax = plt.subplots(figsize=(w / 96.0, h / 96.0), dpi=96)
    ax.errorbar([0, 2, 6, 12, 24], [1.0, 1.8, 3.1, 2.7, 2.2], yerr=[0.1, 0.15, 0.22, 0.2, 0.18],
                marker="o", color="#0072B2", capsize=3, label="Treatment")
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    ax.set(xlabel="Time (h)", ylabel="Normalized signal"); ax.legend(frameon=False)
    fig.tight_layout()
    svg_frag = sk.embed_mpl(fig, x, y, w, h, prefix="tc")
    plt.close(fig)
    return svg_frag
```

```python
import plot_kit as pk
def build_panel_b(x=900, y=90, w=540, h=300, vlim=3.5):
    return pk.diverging_bar(["Path-A", "Path-B", "Path-C"], [2.41, 1.82, -2.38], x, y, w, h,
        vlim=vlim, qvals=[0.0004, 0.0028, 0.0005], err=[0.18, 0.14, 0.20], show_q=True, xlabel="NES ± SEM", prefix="pb")
```
