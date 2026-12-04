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

## Pattern 5: Iterative Repair Discipline (Max 2 Rounds)
- Check `[GEOM]` first: fix ALL reported `overlaps`, `overflows`, `edge_crosses_text`, and `edge_crosses_node` in ONE batched script edit (`cand_v2`), then verify via `--mode fast`.
- Never tweak coordinates blindly without reading `FIX:` lines; `audit_export.py --mode fast` automatically protects `/app/output/` against regressions.
