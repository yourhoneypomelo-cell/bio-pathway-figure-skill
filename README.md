# Bio-Pathway Figure (`v9.0-bio-craft-solver`)

Clean-room, offline-safe Harbor Skill for authoring and surgically editing publication-grade 2D biological mechanism diagrams, signaling cascades, cyclic metabolic pathways, domain/timeline tracks, and quantitative charts from PDFs, tables (`.csv`/`.tsv`/`.xlsx`/`.xlsm`), `.docx`/`.pptx`, `.svg`, and `.drawio`. Emits layered editable sources (`.svg`/`.drawio`), 300 DPI `.png`, 1-page vector `.pdf`, `edit_record.json`, and a verified 7-key `/app/output/result.json`—zero hardcoded pathway templates, zero network calls.

**Scope Boundary:** Strictly scoped to scientific visual encoding (entities, nomenclature, polarities, compartment topology, legend-to-data consistency), editable vector sources, and export audits. Does not perform statistical inference, experimental design, or manuscript typesetting.

## 1. Innovation Boundaries vs. Existing Approaches

| Pillar | Raw LLM SVG Prompting | Rigid Template DSLs / Preset Plotters | `v9.0-bio-craft-solver` |
| --- | --- | --- | --- |
| **Topology & Layout** | Manual `(x, y)` arithmetic causes overlaps, clipping, inverted membranes, and token loops | Fixed templates break on mixed cascades + rings or asymmetric panels | **Declarative Solver (`bio_layout.py`)**: solves `flow`, `ring`, `grid`, and `track` topologies, compartment bounds, perpendicular membrane docking, beside-arrow catalysis, and obstacle-avoiding curves |
| **Biological Craft** | Flat untyped boxes, raw `<i>`/`<sub>`, tints clashing with `log2FC` | Opaque scene graphs block direct SVG editing | **Semantic *Nature/Cell* Primitives (`svg_kit.py`)**: 14 entity silhouettes with subtle top-lit fills, organelle/bilayer/DNA/vesicle/domain-bar motifs, `<tspan>` `fmt_chem()`, inline `data-*` SSOT |
| **Companion Charts** | Ad-hoc plots risk clipping, raster text, CJK tofu, or `ns` on baseline `1.0` | Hardcoded presets fail on novel Source Data charts | **Zero-Lock-In Builders (`chart_kit.py`)**: 7 collision-safe Matplotlib builders returning standard `(fig, ax)` for unrestricted customization before CSS-scoped vector `embed_mpl()` |
| **Figure Revision** | Redraws source figures from scratch, breaking untouched IDs and styles | Export-only; cannot patch `.svg`/`.drawio` in place | **Surgical Editing (`_svg_edit.py`)**: in-place `lxml` `.svg` & `.drawio` `mxCell` patching with SHA-256 and element-preservation diffs |
| **Audit & Visual Seal** | No DOM geometry, PDF recall, or visual-review guarantees | Syntax-only checks; blind to overlaps or stale previews | **Multi-Tier Audit (`audit_export.py`)**: Playwright `getBoundingClientRect()`, PDF text recall, bio/table warnings, PIL zoom crops, and SVG-SHA256-bound `--preview-checked` seal |

## 2. Architecture & File Inventory

Runtime APIs are inlined in `SKILL.md` (zero runtime doc-read overhead); `references/` and `examples/` supply static ecosystem resources for authors and downstream adopters.

| Path | Role |
| --- | --- |
| `SKILL.md` | Self-contained agent workflow, canvas hygiene contract, file-split rules, and inline API quick-card |
| `README.md`, `GITHUB_URL.txt` | Engineering docs, innovation boundaries, CLI quickstart, fallback matrix, self-check, public repo URL |
| `scripts/intake.py` | Multimodal profiler: PDF `paper_index.md` + page PNGs + OCR, CSV/TSV/XLSX/XLSM parser, DOCX/PPTX text/media, SVG/`.drawio` inspector, font & renderer probe |
| `scripts/bio_layout.py` | Declarative `BioDiagram` solver (`flow`, `ring`, `grid`, `track`), compartment padding, perpendicular membrane docking, beside-arrow catalysis, cofactors, 1:1 `auto_legend` |
| `scripts/svg_kit.py` | Stateless vector primitives (14 entity kinds, `bilayer`, `mito` IMM+cristae, `nucleus`, `golgi`, `er_mesh`, `vesicle`, `receptor`, `transporter`, `dna_locus`, `domain_bar`, `colorbar`, `polarity_legend`), `fmt_chem()`, `embed_mpl()` |
| `scripts/chart_kit.py` | 7 Matplotlib builders (`diverging_bar`, `grouped_bar`, `volcano_plot`, `heatmap`, `line_or_dose`, `dotplot`, `violin_box`) + `style_pub_ax`, returning `(fig, ax)` with `fonttype="none"` |
| `scripts/audit_export.py` | Checkpoint/final/blocked auditor: DOM geometry, XML/defs hygiene, bio/table warnings, PDF round-trip, PIL zoom crops, edit-probe check, atomic 7-key exporter |
| `scripts/_render_backends.py` | 5-tier SVG renderer (+ Tier 6 honest partial), JS DOM telemetry, compact previews, and `.drawio`-to-SVG exporter (`drawio_cli` + `stdlib_mxgraph`) |
| `scripts/_svg_edit.py` | Lossless in-place `.svg` (`lxml`/stdlib) and `.drawio` (`mxCell`) editor with element-level diffs |
| `references/*`, `examples/*` | `bio_visual_grammar.md`, `palettes_and_motifs.json`, `chart_and_layout_recipes.md`, `minimal_examples.md` |

## 3. Quickstart CLI

```bash
S=/skills/weekly-skill/scripts
# 1. Profile /input artifacts, fonts, and available render tiers
python -B $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
# 2. Execute declarative build script + checkpoint DOM/PDF/XML audit + zoom crops
python -B $S/audit_export.py --mode checkpoint --run-script work/build.py --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway
# 3. Inspect PREVIEW_PNG & ZOOM_CROPS (optional PIL crop: --zoom-region x,y,w,h), then seal
python -B $S/audit_export.py --mode final --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway --preview-checked
# 4. Source-preserving edit (.svg/.drawio): attach --diff-source, --edited-drawio, --edit-log
python -B $S/audit_export.py --mode final --svg work/ed.svg --diff-source /input/src.drawio --edited-drawio work/ed.drawio --edit-log work/edit_log.json --intake work/intake_summary.json --out-dir /app/output --stem pathway_v2 --preview-checked
# 5. Missing/corrupt primary input -> honest blocked contract (no fabricated figure)
python -B $S/audit_export.py --mode blocked --out-dir /app/output --intake work/intake_summary.json
```

## 4. 7-Key Output Contract (`/app/output/result.json`)

Writes `/app/output/result.json` (7 root keys + any runtime `case.json` extra keys) and `/app/output/edit_record.json`:

- `case_id`: Input case identifier.
- `status`: `"complete"` | `"partial"` (supplementary gap, conflict, or Tier-6) | `"blocked"` (missing/corrupt primary input).
- `editable_source`: Primary `.svg`/`.drawio` path, format, version, SHA-256, bytes, `canvas_px`, `edit_record` (`null` if `blocked`).
- `export_artifact`: `render_tier` (`1`–`6`), `rendered`, 300 DPI `png` & 1-page vector `pdf` metadata (`null` if `blocked`).
- `content_map`: Inline-SVG-derived `title`, `lang`, `panels`, `compartments`, `entities` (`kind`, `species`, `aliases`, `log2fc`, `ptm`, `lof`, `source_ref`), `edges` (`src`, `dst`, `polarity`, `directness`, `source_ref`), `data_mapping`, `design_decisions`, `conflict_notes`.
- `compliance_checks`: `audit_mode`, `version`, `render_tier`, hash-bound `pixel_inspection_performed`, `defect_score`, `hard_blockers`, `warnings`, `dom_geometry`, `pixel_audit`, `defs_hygiene`, `topology`, `pdf_roundtrip`, `font_check`, `table_fidelity`, `edit_probe`, `diff_source_proof`, `repair_delta`.
- `exceptions`: Structured `{code, severity, detail}` records for missing/corrupt inputs, conflicts, or backend fallback.

## 5. Dependencies & 5-Tier Rendering Fallback Matrix

Python `3.10+` (`python -B`); stdlib covers XML/CSV/XLSX/`.drawio` fallbacks. Optional packages: `playwright`, `matplotlib`/`numpy`, `lxml`, `PyMuPDF`/`pypdf`, `openpyxl`, `Pillow`, `python-docx`/`python-pptx`, `cairosvg`. Install `Noto Sans CJK SC` (or `WenQuanYi Micro Hei`) on Linux for CJK PDF vector fidelity.

| Tier | Backend (`_render_backends.py`) | Capabilities & Degradation |
| --- | --- | --- |
| **1** | `playwright_chromium` | 300 DPI PNG + 1-page PDF + full JS `getBoundingClientRect()` DOM audit |
| **2** | `browser_cli` (Chromium/Chrome/Edge) | 300 DPI PNG + 1-page PDF (no JS DOM; XML/PDF checks active) |
| **3** | `inkscape_cli` | PNG + vector PDF via isolated Inkscape CLI (no DOM; symbol warning) |
| **4** | `rsvg_convert` | PNG + PDF via `librsvg` CLI (no DOM; symbol warning) |
| **5** | `cairosvg` | PNG + PDF via subprocess `cairosvg` (no DOM; symbol warning) |
| **6** | `none_honest_partial` | Keeps verified `.svg`/`.drawio`, sets `status="partial"` + `RENDER_TIER6_HONEST_PARTIAL` |

`.drawio` rendering uses `drawio` CLI when available, falling back deterministically to `stdlib_mxgraph` (preserving `data-*` provenance and `endArrow=dash` T-bars).

## 6. Scenarios, Limitations & Blocked Honesty Policy

- **Applicable Scenarios:** Multi-compartment cascades (`flow`), cyclic metabolic pathways with antiporters/cofactors (`ring`), dual-state comparisons (`grid`), protein domain/temporal tracks (`track`), companion charts (`chart_kit.py`), surgical `.svg`/`.drawio` edits (`_svg_edit.py`).
- **Explicit Limitations:** 2D static vector figures only (no 3D rendering or statistical inference); text-only hosts leave `pixel_inspection_performed: false`; CJK PDF embedding needs a host CJK font.
- **Conflict & Blocked Honesty Policy:** Missing/corrupt primary input → `status="blocked"`, `editable_source=null`, `export_artifact=null`, zero fabricated figures; missing/corrupt supplementary file → `status="partial"`; conflicting sources → `⚠` badge + `conflict_notes` + `DATA_CONFLICT_DISCLOSED` (never silently overwrite); `NA` rows → diagonal hatch on nodes / `NA` text at `x=0` on charts (never impute `0`); wrong domain labels → ground strictly in `/input/` files.

## 7. Reproducible Local Self-Check

```bash
python -B -c "
import json, pathlib, py_compile, sys, tempfile
root = pathlib.Path('.')
for p in sorted((root / 'scripts').glob('*.py')): py_compile.compile(str(p), doraise=True)
pal = json.loads((root / 'references/palettes_and_motifs.json').read_text('utf-8'))
assert len(pal['rdbu_r_diverging']['stops']) == 9 and len(pal['interaction_polarities']) == 10
sys.path.insert(0, str(root / 'scripts')); import svg_kit as sk
td = pathlib.Path(tempfile.mkdtemp(prefix='bio_smoke_'))
g = sk.dock_edge(120, 140, 120, 44, 340, 140, 120, 44)
ly = {'panels': sk.header('Smoke'), 'comps': sk.comp_box('c', 24, 64, 432, 160, 'Cytosol', sr='s'),
      'edges': sk.edge_svg('e1', 'a', 'b', g, 'activation', sr='s'),
      'nodes': sk.node_box('a', 120, 140, 120, 44, 'Kinase-A', kind='kinase', sr='s')
             + sk.node_box('b', 340, 140, 120, 44, 'Target-B', log2fc=1.8, sr='s')}
out = td / 'smoke.svg'
out.write_text(sk.wrap_svg(480, 260, ly, defs=sk.defs_bundle(), title='Smoke', case_id='SMOKE-01', quant_vlim=3.5), 'utf-8')
print('SELF_CHECK_OK', out, out.stat().st_size)
"
```

MIT License — `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`
