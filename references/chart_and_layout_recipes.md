# Declarative Layout, Chart & Surgical Edit Recipes (`v9.0-bio-craft-solver`)

Reusable recipes for `bio_layout.py`, `chart_kit.py`, `svg_kit.py`, and `_svg_edit.py` using generic placeholders (`Ligand-A`, `Receptor-R1`, `Kinase-A`, `Enzyme-E1`, `Metabolite-M1`, `Gene-X`, `Inhibitor-I1`).

## 1. Four Declarative `BioDiagram` Topologies (`bio_layout.py`)

`BioDiagram` solves coordinates, compartment sizing, perpendicular membrane docking, beside-arrow catalysis, obstacle-avoiding curves, and 1:1 `auto_legend` in `to_svg()`.

### A. `flow` — Multi-Compartment Signaling Cascade

```python
import bio_layout as bl

d = bl.BioDiagram(title="Ligand-A Cascade", case_id="SYN-FLOW", vlim=3.5, default_source_ref="notes.md")
d.panel("A", "Mechanism", letter="A", kind="pathway")
d.compartment("ext", "Extracellular", kind="extracellular", panel="A", layout="flow")
d.compartment("cyt", "Cytosol", kind="cytosol", panel="A", layout="flow")
d.compartment("nuc", "Nucleus", kind="nucleus", parent="cyt", layout="flow")
d.membrane("pm", between=("ext", "cyt"), orient="h", label="Plasma membrane", panel="A")
d.node("lig", "Ligand-A", kind="cytokine", comp="ext", col=0, row=0)
d.receptor("r1", "Receptor-R1", membrane="pm", archetype="dimer", col=0)
d.node("ka", "Kinase-A", kind="kinase", comp="cyt", col=0, row=0, log2fc=2.15, ptm="P", sr="quant.csv")
d.node("kb", "Kinase-B", kind="kinase", comp="cyt", col=1, row=0, log2fc=-1.60, sr="quant.csv")
d.node("tf1", "Factor-TF1", kind="tf", comp="nuc", col=0, row=0, log2fc=1.45, sr="quant.csv")
d.dna("gx", "*Gene-X*", comp="nuc", tss_label="TSS", near="tf1")
d.edge("e1", "lig", "r1", polarity="binding")
d.edge("e2", "r1", "ka", polarity="activation")
d.edge("e3", "ka", "kb", polarity="inhibition", label="Ser-P")
d.edge("e4", "ka", "tf1", polarity="translocation")
d.edge("e5", "tf1", "gx", polarity="activation")
svg = d.to_svg()
```

### B. `ring` — Cyclic Metabolic Pathway + Antiporter

```python
d = bl.BioDiagram(title="Synthetic Metabolic Cycle", vlim=3.5)
d.compartment("mit", "Mitochondrial Matrix", kind="mito", layout="ring")
d.compartment("cyt", "Cytosol", kind="cytosol", layout="ring")
d.membrane("imm", between=("mit", "cyt"), orient="h", label="Inner membrane")
d.transporter("t1", "Transporter-T1", membrane="imm", col=0)
d.node("m1", "Metabolite-M1", kind="metabolite", comp="mit", ring_idx=0)
d.node("m2", "Metabolite-M2", kind="metabolite", comp="mit", ring_idx=1)
d.node("m3", "Metabolite-M3", kind="metabolite", comp="cyt", ring_idx=2)
d.node("m4", "Metabolite-M4", kind="metabolite", comp="cyt", ring_idx=3)
d.node("e1", "Enzyme-E1", kind="enzyme", comp="mit", log2fc=1.85, sr="quant.csv")
d.edge("r1", "m1", "m2", polarity="conversion")
d.edge("c1", "e1", "r1", polarity="catalysis")
d.cofactor("cf1", "r1", "2 ATP -> 2 ADP + Pi", direction="pair")
d.edge("t_out", "m2", "t1", polarity="translocation", curve=28)
d.edge("t_c", "t1", "m3", polarity="translocation", curve=28)
```

### C. `grid` — Dual-State Comparison & D. `track` — Domain / Timeline Multi-Panel
- **`grid`:** Declare paired panels (`"Basal Active"` vs. `"+ Inhibitor-I1"`) with `layout="grid"` compartments mirroring `(col, row)` positions; encode `Inhibitor-I1 —| Kinase-A` (`inhibition`) and `directness="indirect"` on attenuated arms under one shared `vlim`.
- **`track`:** Use `layout="track"` for sequential trajectories or combine `svg_kit.domain_bar(x, y, w, h, domains, mutations=...)` with a companion `d.panel("B", ..., kind="chart")` + `d.chart("B", fig, prefix="pb")`.

## 2. Seven Zero-Lock-In Publication Chart Builders (`chart_kit.py`)

Each builder returns `(fig, ax)` (`svg.fonttype="none"`, `axes.unicode_minus=False`, Okabe-Ito colors, despined top/right, Latin/CJK fonts); customize freely before `d.chart(pid, fig, prefix="pb")` or `svg_kit.embed_mpl(fig, x, y, w, h, prefix="pb")`.

| Builder (`chart_kit.py` → `(fig, ax)`) | Use Case | Built-In Guardrails |
| --- | --- | --- |
| `diverging_bar(labels, values, err=None, qvals=None, vlim=None, ...)` | `log2FC`, NES | Shared `RdBu_r` `vlim`; calibrated x-limits; `NA` text at `x=0` |
| `grouped_bar(groups, series, err=None, sig=None, baseline=None, ...)` | Condition means | Okabe-Ito; top legend clear of bars; no `ns` on baseline `1.0` |
| `volcano_plot(log2fc, neg_log10_p, labels=None, fc_cut=1.0, p_cut=1.301, ...)` | Omics scatter | Dashed cutoffs; collision-repelled top-hit labels |
| `heatmap(matrix, row_labels, col_labels, vlim=None, cmap="RdBu_r", ...)` | Matrix grid | Pure-vector tiles; WCAG text contrast; hatched `NA` cells |
| `line_or_dose(x, series, err=None, log_x=False, step=False, ...)` | Kinetics / `IC50` / KM | Error bars, semi-log x-axis, guide lines, `step=True` survival |
| `dotplot(terms, sizes, colors, size_label="Count", color_label="-log10(FDR)", ...)` | Enrichment | Dual bubble-size + continuous color legend |
| `violin_box(groups, values_list, sig=None, ...)` | Small-N groups | Quantile boxes + deterministic jitter + sig brackets |

Call `chart_kit.style_pub_ax(ax, xlabel=..., ylabel=..., grid="x", lang="auto")` for arbitrary custom plots.

## 3. Source-Preserving `.svg` & `.drawio` Surgical Edits (`_svg_edit.py`)

```python
import _svg_edit as se, _render_backends as rb

tree, root = se.load_svg("/input/source.svg")
se.set_text(se.find_by_id(root, "lbl-ka"), "Kinase-A (P)")
se.set_edge_marker(root, se.find_by_id(root, "edge-ka-kb"), marker_end="mk-inh", stroke="#B91C1C")
se.save_svg_and_diff(tree, "/input/source.svg", "work/ed.svg", "work/edit_log.json", ["Polarity+PTM"])

ops = [{"op": "set_label", "id": "c1", "label": "Kinase-A"},
       {"op": "set_style", "id": "e2", "props": {"endArrow": "dash", "strokeColor": "#B91C1C"}}]
se.edit_drawio("/input/source.drawio", "work/ed.drawio", ops, "work/edit_log.json")
rb.render_drawio_to_svg("work/ed.drawio", "work/ed_preview.svg")
```
