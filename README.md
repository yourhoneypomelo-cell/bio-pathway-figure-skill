# Bio-Pathway Figure Skill (`bio-pathway-figure`, `v11.6`)

Publication-grade biological mechanism and signaling pathway authoring, source-preserving vector editing, quantitative multi-panel composition, and DOM/pixel/PDF contract verification for scientific agent workflows.

## Architecture Overview

`bio-pathway-figure` separates high-level scientific reasoning (done by the model) from deterministic SVG geometry, publication typography, Matplotlib quantitative plotting, multi-format intake, and contract-compliant rendering/auditing (done by clean, dependency-light Python scripts).

### File Map

| Path | Responsibility |
| --- | --- |
| `SKILL.md` | Compact runtime entrypoint (`<= 7.5 KiB`) with contract rules, anti-truncation guidance, workflow steps, and a complete inline API Quick-Card. |
| `scripts/intake.py` | Multi-format input profiling for `case.json`, `figure-workorder.json`, PDFs (text + page index + rasterized pages), CSV/TSV/XLSX tables, `.svg`, `.drawio`, DOCX/PPTX (text + extracted media), and font/renderer availability. |
| `scripts/svg_kit.py` | Coordinate-free `BandLayout` compiler and low-level `Scene` vector engine emitting clean, editable, layered SVG (`compartments`, `membranes`, `dna`, `edges`, `nodes`, `edge_labels`, `annotations`, `legend`) with inline `data-*` provenance and `<metadata id="bio-meta">`. |
| `scripts/plot_kit.py` | Publication-grade Matplotlib-to-SVG quantitative chart helpers (`diverging_bar`, `grouped_bar`, `dose_response`, `volcano_plot`, `heatmap_panel`, `box_strip_plot`) with colorblind-safe palettes, `svg.fonttype='none'` editable text, deterministic `svg.hashsalt`, and automatic CJK font selection. |
| `scripts/_svg_edit.py` | Source-preserving `lxml` editor for existing `.svg` and `.drawio` files, preserving original IDs, coordinates, and styles while generating structured element-level diff records. |
| `scripts/_render_backends.py` | Five-tier deterministic rendering cascade (Playwright Chromium DOM + 300 DPI PNG + 1-page PDF, Headless Chromium CLI, `rsvg-convert`/`inkscape`, Matplotlib/PyMuPDF fallback, and honest Tier-6 degraded reporting) plus native stdlib mxGraph `.drawio -> .svg` renderer. |
| `scripts/audit_export.py` | Unified checkpoint/final/blocked auditor and exporter enforcing DOM text overlap/clipping checks, edge-node crossing detection, biological polarity/legend consistency, table-value fidelity, 1-page PDF text-recall round-trip, preview-hash visual verification lock, and atomic export of editable source, 300 DPI PNG, 1-page PDF, `edit_record.json`, and `result.json`. |
| `references/bio_visual_grammar.md` | Three-axis orthogonal biological visual grammar (polarity vs. directness vs. quantitative channel), gene/protein italicization conventions, compartment topology, and publication cleanliness standards. |
| `references/chart_recipes.md` | Quantitative figure design patterns (diverging `log2FC` bars, grouped condition bars with error bars and significance brackets, 4PL semi-log dose-response curves, heatmaps, and NA handling). |
| `references/palettes_and_motifs.json` | Machine-readable colorblind-safe diverging/categorical palettes, semantic node tints, WCAG AA contrast anchors, arrow marker specifications, and cross-platform CJK/Latin font fallback stacks. |
| `examples/create_and_quant_example.md` | End-to-end synthetic reference for authoring a multi-compartment mechanism figure paired with a quantitative chart panel via `BandLayout`, `work/panel_b.py`, and `plot_kit`. |
| `examples/edit_and_partial_example.md` | End-to-end synthetic reference for source-preserving `.svg`/`.drawio` surgical revision, conflict disclosure (`conflict_callout`), and honest `partial` status reporting. |

## Core Scientific & Visual Principles

1. **Source Grounding & Honest Uncertainty:** Every entity, PTM site, compartment boundary, interaction polarity, and numeric measurement is traced to `/input/` files via `data-source-ref` and `<metadata id="bio-meta">`. Unmeasured values remain neutral (`#F8FAFC`); explicit `NA` entries use diagonal hatching (`is_na=True`) and are never imputed as `0`. Genuine cross-source contradictions are disclosed explicitly without fabricating consensus; missing declared files trigger automatic `status="partial"` with structured exceptions.
2. **Three-Axis Biological Visual Grammar:**
   - **Polarity (Marker + Hue):** Activation (pointed arrow), Inhibition (red blunt T-bar), Catalysis (teal open circle docked to reaction midpoint), Conversion (solid reaction arrow), Reversible (double-headed), Binding (purple diamond/dot), Recruitment (violet arrow), Translocation (blue compartment-crossing arrow), Cleavage (amber scissors/bar).
   - **Directness (Dash Pattern):** Direct (solid), Indirect (long dash), Attenuated (short dash), Unresolved/Hypothetical (dotted).
   - **Quantitative Encoding (Symmetric `RdBu_r` Fill):** Diverging `log2FC` centered at `0` with symmetric `±vlim` colorbar shared between pathway nodes and quantitative panels; WCAG AA luminance auto-switches text between dark ink and white.
3. **Typography & Nomenclature:** Human gene symbols (*ITALIC ALL-CAPS*) and rodent gene symbols (*Italic Title-case*) use `italic_label=True`; proteins, complexes, and metabolites remain upright. Subscripts/superscripts (`CO₂`, `Ca²⁺`, `H₂O`), Greek letters (`α`, `β`, `γ`), and CJK labels render as real editable `<text>`/`<tspan>` nodes (never path-outlined glyphs or embedded PNG rasters).
4. **Coordinate-Free Layout & Budget Discipline:** `BandLayout` automatically computes compartment heights, organelle nesting (`Mitochondrion`, `Nucleus`, `Golgi`, `ER`), perpendicular transmembrane receptors on lipid bilayers, and legend/note clearance without manual pixel rehearsal. Splitting heavy quantitative charts or dual-state helpers into `work/panel_b.py` + `work/build.py` (with `PYTHONPATH` auto-configured by `audit_export.py --run-script`) prevents long-script token truncation.
5. **Visual-First Audit & Editability Preservation:** Every exported figure passes DOM geometry inspection (`getBoundingClientRect`), z-order occlusion checks, PDF 1-page round-trip verification, and multimodal pixel inspection (`read_image` bound to SVG SHA-256) prior to final sealing. Surgical edits modify existing `.svg` or `.drawio` trees in place and record exact element-level preservation diffs.

## Standard CLI Workflow

```bash
# 1. Profile all inputs and render multi-page PDF previews
python -B /skills/weekly-skill/scripts/intake.py \
  --input-dir /input \
  --out work/intake_summary.json \
  --render-pages-dir work/pdf_pages

# 2. Build editable SVG and run unified checkpoint audit + render
python -B /skills/weekly-skill/scripts/audit_export.py \
  --mode checkpoint \
  --run-script work/build.py \
  --svg work/pathway_figure.svg \
  --intake work/intake_summary.json \
  --out-dir /app/output

# 3. Inspect preview PNG (and any zoom crops), polish if needed, then seal
python -B /skills/weekly-skill/scripts/audit_export.py \
  --mode final \
  --svg work/pathway_figure.svg \
  --intake work/intake_summary.json \
  --out-dir /app/output \
  --preview-checked
```

## Output Contract

All deliverables are written atomically to `/app/output/`:
- Editable vector source (`.svg`, and preserved `.drawio` when editing draw.io diagrams)
- High-resolution 300 DPI raster export (`.png`)
- Single-page publication vector print export (`.pdf`)
- Structured `edit_record.json` (versioned operations, design decisions, source-preservation diff, repair delta)
- Contract-compliant `result.json` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`)
