# Multi-Topology Pathway Engineering Cookbook (`practice_cookbook.md`)

Practical layout and engineering patterns for clean-room biological mechanism diagrams (no fabricated benchmark scores; all recipes verified via unit tests and real Chromium DOM inspection).

## Pattern 1: Vertical Transduction Cascade (Extracellular -> Membrane -> Cytosol -> Organelle -> Nucleus)
- Canvas: `1280 x 780` (aspect ~1.64, crisp at 180 mm single/double-column journal print width).
- Horizontal band allocation:
  - Header (`y = 14..64`): concise title + mechanism subtitle.
  - Extracellular (`y = 74..156`): ligands, drugs, transported metabolites.
  - Plasma Membrane (`y = 166`, `thickness = 20`): place `add_receptor(..., cy=166, orientation="vertical")` centered directly on the membrane centerline so the receptor visibly spans extracellular and cytosolic sides.
  - Cytosol (`y = 186..470`): reserve left/center columns for signaling cascades (`grid_pos(z_cyto, col, row, 4, 2)`) and right side (`x = 860..1210`) for `add_organelle("mito", ..., kind="mitochondrion")`.
  - Nucleus (`y = 486..668`): `add_organelle("nuc", ..., kind="nucleus")` containing TFs + `add_dna_tss()` loci.
  - Legend (`y = 690..758`): `c.add_legend()` auto-populated from used polarities/scales.

## Pattern 2: Quantitative Mechanism + Embedded Matplotlib Sub-Panel
- Canvas: `1320 x 720`.
- Left (`x = 36..780`): Panel A mechanistic pathway with `quant_vlim` set to symmetric `max(abs(log2FC))` rounded up (e.g., `3.5`). Pass `log2fc=<val>` on measured nodes and `is_na=True` on missing-value nodes; do NOT mix categorical fills into the same panel.
- Right (`x = 804..1284`): Panel B frame (`add_panel_frame`) hosting `embed_matplotlib_panel("b", fig, ...)`.
  - Always set `plt.rcParams["svg.fonttype"] = "none"` and `plt.rcParams["pdf.fonttype"] = 42` before `fig.tight_layout()`.
  - Rotate dense x-axis labels (`rotation=30..35, ha="right"`) and add numeric annotations (`f"{v:.2f}"`) with clear vertical clearance from error bars.
  - `embed_matplotlib_panel` automatically prefixes every `@id`, rewrites `url(#...)`/`href`, and scopes all `<style>` rules under `#panel-b` so matplotlib's `*{white-space:pre}` cannot corrupt pathway text.

## Pattern 3: Dirty Third-Party SVG Surgical Edit (Source-Preserving)
- Never rebuild a third-party SVG from scratch when the workorder asks for targeted edits.
- Inspect `intake.py` output for `broken_url_refs`, `has_comments`, `has_cdata_style`, and `matrix_transforms`.
- Use `bio_canvas.load_svg` -> `edit_text` / `set_edge_polarity` / `ensure_marker` / `add_badge_near` -> `save_svg(..., edit_log_path=...)`:
  - `add_badge_near` inserts the badge inside the target edge's **own parent `<g>`**, automatically inheriting `transform="matrix(...)"`!
  - `set_edge_polarity` synchronizes inline CSS `style="..."` properties so inline specificity never silently overrides XML attributes.
  - Always run `audit_export.py` with `--diff-source <orig.svg> --edit-log <edit_log.json>` to obtain both structural conservation proof and dual-render `getBoundingClientRect()` pixel-mask proof (`outside_changed_pixel_ratio <= 0.001`).

## Pattern 4: Multi-Cell Side-by-Side TME Synapse & Dual-State Comparison
- Canvas: `1440 x 820` with top-vs-bottom or left-vs-right `add_panel_frame` for **State A (Untreated)** vs **State B (Intervention)** (or compact side-by-side 3 cells: Tumor Cell | CD8+ T Cell | Treg Cell with an adjacent State B intervention inset).
- Use `add_cell()` for each cell and `add_receptor(..., orientation="horizontal")` straddling the vertical intercellular membrane walls (`x = cell_right`).
- Keep node text concise (`<= 2` short lines via `auto_wrap_box`) and route inhibitory feedback loops with `curve=+/-55` so zero edges cross unrelated labels.

## Pattern 5: Non-Cascade Layout Cookbook (`bc.Canvas` Explicit 2D Coordinates)
Use `bc.AutoPathway` by default for vertical signaling cascades and multi-cell immune synapses (`<= 120 LOC`). Whenever a paper calls for a **non-cascade topology** — **metabolic cycle/ring**, **stacked wide A+B composite**, **developmental timeline**, **CRISPR/genetic circuit**, **protein domain architecture**, or **2x2 multi-panel A/B/C/D** — drop directly into explicit 2D `bc.Canvas` so you control exact geometry while retaining automatic `manifest.json` provenance, organelles, diverging `RdBu_r` fills (with optimal WCAG contrast & auto inline `log2FC`/`NA`), unmasked `NA` hatching, and `1.4×` publication markers.

### Complete ~75-Line Recipe: Cyclic Metabolic Ring + Stacked Wide Panel B
```python
import math, sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import bio_canvas as bc

plt.rcParams.update({
    "svg.fonttype": "none", "pdf.fonttype": 42, "axes.unicode_minus": False,
    "font.sans-serif": ["Liberation Sans", "Arial", "DejaVu Sans",
                        "Noto Sans CJK SC", "WenQuanYi Zen Hei", "Noto Sans SC"],
})

# 1. Explicit 2D Canvas (stacked wide Panel A top + quantitative Panel B bottom)
c = bc.Canvas(width=1280, height=840, title="Mitochondrial TCA-Itaconate Cycle & Flux Profile",
              subtitle="Cyclic ring topology paired with a stacked wide quantitative panel",
              case_id="case_tca_cycle", source_refs=["paper_p2", "table_flux.csv"], quant_vlim=3.0)

# 2. Compartments & Organelle (Panel A: y=82..472)
c.add_panel_frame("a", "A  Mitochondrial TCA & Itaconate Shunt", 36, 82, 1208, 390)
c.add_compartment("cyto", "Cytosol", 54, 118, 1172, 336, kind="cytosol")
c.add_organelle("mito", "Mitochondrial Matrix", 140, 140, 620, 294, kind="mitochondrion")

# 3. Circular ring coordinates (6 TCA intermediates around an ellipse)
rx, ry, cx0, cy0 = 215, 92, 445, 292
ring = [
    ("cit", "Citrate", -90, 0.45), ("aco", "cis-Aconitate", -25, 1.10),
    ("akg", "alpha-KG", 25, -0.85), ("suc", "Succinate", 90, 2.40),
    ("fum", "Fumarate", 155, -1.20), ("oaa", "Oxaloacetate", 205, None),  # NA -> unmasked hatch
]
for nid, lbl, deg, lfc in ring:
    rad = math.radians(deg)
    c.add_node(nid, lbl, cx=cx0 + rx * math.cos(rad), cy=cy0 + ry * math.sin(rad),
               kind="metabolite", log2fc=lfc, is_na=(lfc is None), source_ref="table_flux.csv")

# 4. Ring conversion edges (curved tangent around loop)
order = [r[0] for r in ring]
for i, src in enumerate(order):
    c.add_edge(src, order[(i + 1) % len(order)], polarity="activation", curve=18.0, source_ref="paper_p2")

# 5. Shunt enzyme (catalysis directed to PRODUCT) + cytosolic export
c.add_node("acod1", "ACOD1 (IRG1)", cx=895, cy=205, kind="protein", log2fc=2.85,
           aliases=["IRG1"], source_ref="table_flux.csv")
c.add_node("ita", "Itaconate", cx=895, cy=305, kind="metabolite", log2fc=2.60, source_ref="table_flux.csv")
c.add_node("sdh", "SDH Complex", cx=645, cy=392, kind="complex", log2fc=-1.45, source_ref="paper_p2")
c.add_node("keap1", "KEAP1", cx=1095, cy=305, kind="protein", log2fc=-0.10, source_ref="paper_p2")
c.add_edge("aco", "ita", polarity="activation", source_ref="paper_p2")
c.add_edge("acod1", "ita", polarity="catalysis", source_ref="paper_p2")
c.add_edge("ita", "sdh", polarity="inhibition", curve=28.0, source_ref="paper_p2")
c.add_edge("sdh", "fum", polarity="catalysis", source_ref="paper_p2")
c.add_edge("ita", "keap1", polarity="inhibition", label="alkylation", source_ref="paper_p2")

# 6. Stacked wide Panel B (y=492..724) with CSS-scoped editable matplotlib SVG
labels = ["ACOD1", "Itaconate", "Succinate", "cis-Aconitate", "alpha-KG", "Fumarate", "SDH"]
vals = [2.85, 2.60, 2.40, 1.10, -0.85, -1.20, -1.45]
colors = [plt.cm.RdBu_r((v + 3.0) / 6.0) for v in vals]  # never print literal colormap name
fig, ax = plt.subplots(figsize=(11.4, 2.05))
bars = ax.bar(labels, vals, color=colors, edgecolor="#334155", linewidth=0.8)
ax.axhline(0, color="#1E293B", linewidth=1.0)
ax.set_ylabel("log2FC (Stim / Ctrl)", fontsize=10); ax.set_ylim(-2.4, 3.6)
ax.spines[["top", "right"]].set_visible(False)
for b, v in zip(bars, vals):
    ax.text(b.get_x() + b.get_width() / 2, v + (0.14 if v >= 0 else -0.32),
            f"{v:+.2f}", ha="center", va="bottom" if v >= 0 else "top", fontsize=8.5)
fig.tight_layout()
c.add_panel_frame("b", "B  Differential Metabolite & Enzyme Abundance", 36, 492, 1208, 232)
c.embed_matplotlib_panel("b", fig, 54, 526, 1172, 188,
                         data_records=[{"entity": k, "log2fc": v} for k, v in zip(labels, vals)],
                         source_ref="table_flux.csv")
plt.close(fig)

# 7. Auto legend + dual save (SVG + manifest.json)
c.add_legend(x=36, y=742, w=1208, h=74, include_rdbu=True, include_na=True)
c.save("/app/work/v1/fig.svg", "/app/work/v1/manifest.json")
```

### Quick Coordinate Templates for Other Non-Cascade Topologies (`bc.Canvas`)
- **Developmental Timeline (`1360 x 720`)**: Place 4–6 horizontal stage columns (`add_compartment("s1", "E8.5 ...", x, 90, w, 500, dashed=True)`) linked left-to-right via solid `activation`/`translocation` progression arrows; reserve bottom strip for a continuous gradient bar or `embed_matplotlib_panel` pseudotime trajectory.
- **CRISPR / Genetic Circuit (`1280 x 760`)**: Place horizontal promoter + `add_dna_tss()` operon tracks across 2–3 rows (`y = 210, 390, 560`) and wire negative/positive feedback arcs with `add_arch_edge(..., arch_y=...)` so repressive loops clear all CDS labels cleanly.
- **Protein Domain Architecture (`1280 x 680`)**: Draw full-length backbone bars via contiguous `add_node(..., w=domain_w, h=38)` blocks anchored on a shared `cy` per isoform/ortholog row, add PTM/mutation callout markers above via `add_edge` or `raw("badges", ...)`, and keep a scale bar (`aa`) + domain legend below.
- **2x2 Multi-Panel A/B/C/D (`1400 x 900`)**: Allocate four equal `add_panel_frame` quadrants (`x in {36, 712}`, `y in {82, 444}`, `w=652, h=344`) mixing mechanistic sub-graphs (`add_node`/`add_edge`) with CSS-scoped `embed_matplotlib_panel` charts and one shared bottom `c.add_legend(y=808)`.

## Pattern 6: Iterative Repair Discipline (Max 2 Rounds)
- Check `[GEOM]` and `[TOPO_FAIL]` first: fix ALL reported `overlaps`, `overflows`, `edge_crosses_text`, `edge_crosses_node`, and invariant errors in ONE batched script edit (`cand_v2`), then verify via `--mode fast --manifest <m> --preview-checked`.
- If `checkpoint` already has `defect_score==0` after the 1-shot `read_image` visual check, skip re-rendering and seal instantly via `--mode final --svg <v1> --preview-checked` (`<1s`, auto-preserves `manifest`/`intake`).
- Never tweak coordinates blindly without reading `FIX:` lines; `audit_export.py --mode fast` automatically protects `/app/output/` against regressions.
