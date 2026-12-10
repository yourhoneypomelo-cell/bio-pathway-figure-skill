# Bio-Pathway Figure Skill (`v5.4.4`)

A clean-room, reusable agent skill for constructing and surgically editing publication-grade biological pathway diagrams, multi-panel quantitative composites, and editable vector/slide deliverables from primary research papers, multi-sheet experimental source tables, third-party SVGs, multi-page `.drawio` files, and editable `.pptx` decks.

## What's New in `v5.4.4`

- **Calm, low-overhead execution core (`bio_canvas.py`, `audit_export.py`, `SKILL.md`):** Preserves the proven `v5.4.1` readable unminified 2D canvas, 4.75 pt print typography floor, 2× crisp inspection preview, and strict 2-attempt calm sealing rhythm while adding silent unique SVG ID deduplication, root `<svg font-family>` injection, inline `data-*` entity/edge provenance + `<metadata id="bio-meta">`, distinct `family` stacked-card motif, `mk-translocation` marker, `layer-legend` z-order layering, enclosing-panel Matplotlib clamping with Linux CJK fonts & deterministic `svg.hashsalt`, and fast `<1s` preview-verified sealing.
- **Authentic multi-format real-paper intake & lossless editing (`intake.py`, `_svg_edit.py`, `_render_backends.py`):** Captions-first `paper_index.md` (`<= 6.6 KB`, `PAPER_INDEX_CAP=6800`), `openpyxl` merged-cell header propagation, wide table column profiling, explicit `domain_label_mismatch` reporting, lightweight `.pptx` shape/font/table profiling plus in-place `_svg_edit.edit_pptx(...)` patching, multi-page `.drawio` `<diagram>` targeting (`page=`) and stacked `page_index="all"` vector preview with perpendicular edge-label clearance, and automatic writable `/tmp` cache configuration for non-root Linux containers.
- **Verifiable visual honesty & reusable ecosystem (`references/`, `examples/`):** Hash-bound `--preview-checked` verification, non-destructive `edit_probe` on Attempt 1, native `--edited-drawio`/`--edited-pptx` output syncing, reusable [references/failure_modes.md](references/failure_modes.md) and [references/bio_nomenclature_lexicon.json](references/bio_nomenclature_lexicon.json), and clean 6-topology runnable recipes.

## Purpose & Scope Boundary

- **In scope:** Source-grounded 2D biological mechanism and signaling/metabolic pathway diagrams, multi-panel quantitative composites (from CSV/TSV/XLSX replicates and summary tables), scientific validation flowcharts, and lossless source-preserving edits of `.svg`, `.drawio`, and `.pptx` files with full provenance (`result.json`, `edit_record.json`).
- **Out of scope:** Pure aesthetic layout beautification divorced from biological accuracy, statistical re-analysis or hypothesis testing beyond source tables, experimental design, manuscript drafting/rewriting, and 3D atomic molecular surface rendering.
- **Core principles:**
  - *Source-grounded honesty:* Every entity, PTM site, compartment, edge polarity, and numerical value comes from `/input/`. Contradictions, unresolved causal directions (`unspecified`), and missing auxiliary tables are disclosed transparently; corrupt or absent primary inputs exit cleanly as `blocked`.
  - *Orthogonal visual grammar:* Polarity, directness, and PTM/LOF overlays occupy separate channels; enzymes catalyze substrate-to-product conversion midpoints, and cofactors couple via tangent arcs.
  - *Source-preserving edits:* Existing `.svg`, `.drawio`, and `.pptx` diagrams are patched in place, keeping untouched IDs, coordinates, XML comments, namespaces, Illustrator CSS/transforms, native tables, and speaker notes intact.

## Architecture

```text
bio-pathway-figure/
├── SKILL.md                             # Agent workflow, budget/exception rules & inline v5.4.4 API quick-card
├── README.md                            # Overview, scope boundary, setup, CLI reference & self-check
├── GITHUB_URL.txt                       # Canonical public repository URL
├── scripts/
│   ├── intake.py                        # PDF (text/pages/OCR), CSV/XLSX (merged headers), DOCX/PPTX, SVG, draw.io
│   ├── bio_canvas.py                    # Explicit 2D biological SVG canvas, 4-channel encoding & provenance
│   ├── _svg_edit.py                     # Lossless SVG, multi-page .drawio & .pptx surgical editor + diff log
│   ├── _render_backends.py              # 5-tier SVG->PNG/PDF cascade, multi-page .drawio preview & Tier-6 partial
│   └── audit_export.py                  # Build, audit, visual hash-lock, edit-probe & atomic seal CLI
├── references/
│   ├── palettes_and_motifs.json         # Okabe-Ito tokens, 9-stop RdBu_r, distinct family/complex shapes, font stacks
│   ├── bio_visual_grammar.md            # 3-axis visual grammar & species nomenclature
│   ├── bio_nomenclature_lexicon.json    # Machine-readable species casing, entity class, PTM & cell-alias lexicon
│   ├── failure_modes.md                 # Structured guide to all 7 exception & failure modes
│   └── layout_recipes.md                # 6 runnable Python recipes across topologies
└── examples/
    ├── create_and_quant_example.md      # Illustrative synthetic create + quantitative walkthrough
    └── edit_and_partial_example.md      # Illustrative synthetic edit, partial & blocked walkthrough
```

Walkthroughs & references: see [examples/create_and_quant_example.md](examples/create_and_quant_example.md), [examples/edit_and_partial_example.md](examples/edit_and_partial_example.md), [references/bio_visual_grammar.md](references/bio_visual_grammar.md), [references/failure_modes.md](references/failure_modes.md), and [references/bio_nomenclature_lexicon.json](references/bio_nomenclature_lexicon.json).

## Installation & Dependencies

- **Default skill path:** `/skills/weekly-skill` inside standard containers (or your local skill root / `Base dir` from `<skill_resources>` when running locally).
- **Python:** 3.10+
- **Recommended packages:** `lxml`, `Pillow`, `matplotlib`, `numpy`, `openpyxl`, `PyMuPDF` (`pymupdf`/`fitz`), `python-pptx`.
- **Stdlib / lightweight fallbacks:** Core ingestion and editing degrade gracefully when optional packages are absent:
  - `lxml` -> Python stdlib `xml.etree.ElementTree` (with SVG namespace preservation in `_svg_edit.py` and `intake.py`).
  - `openpyxl` -> `pandas` -> built-in stdlib `zipfile` + XML `.xlsx` reader (`stdlib_zip_xml`) in `intake.py`.
  - `pymupdf`/`fitz` -> `pdfplumber` -> `pypdf`/`PyPDF2` -> Poppler CLI (`pdftotext`, `pdftoppm`, `pdfinfo`).
  - `.pptx` reading and surgical text/font/subtitle patching work with pure stdlib `zipfile` + XML even without `python-pptx`.
- **Optional OCR & Slide Rasterization:** `tesseract` (for scanned PDF pages) and `soffice`/`libreoffice` (for `.pptx` slide PNG rendering).
- **Render cascade:** Playwright Chromium (preferred for SVG/CSS/italic/CJK parity), falling back automatically to headless browser CLI, Inkscape, `rsvg-convert`, or CairoSVG (or honest `partial` status if no rasterizer is installed).
- **Fonts:** Standard sans-serif (`Liberation Sans`, `DejaVu Sans`, `Arial`) plus a CJK font (`Noto Sans CJK SC`, `WenQuanYi Micro Hei`, `WenQuanYi Zen Hei`, or `Microsoft YaHei`) for bilingual exports.

```bash
pip install lxml pillow matplotlib numpy openpyxl pymupdf python-pptx playwright
python -m playwright install chromium
```

## Self-Check / Verification

Run this 3-line check from the skill root (e.g., `/skills/weekly-skill` or local checkout) to verify intake, provenance-tagged vector synthesis, audit, and export end-to-end:

```bash
mkdir -p /tmp/bio_check/in /tmp/bio_check/out && printf "entity,log2FC\nKinase-K,2.1\nRegulator-N,NA\n" > /tmp/bio_check/in/quant.csv
python -B scripts/intake.py --input-dir /tmp/bio_check/in --out /tmp/bio_check/work/intake_summary.json
python -B -c "import sys; sys.path.insert(0,'scripts'); import bio_canvas as bc; c=bc.Canvas(title='Self-Check',default_source_ref='quant.csv'); c.add_node('a','Kinase-K',300,260,kind='kinase',log2fc=2.1,source_ref='quant.csv'); c.add_node('b','Regulator-N',580,260,is_na=True,source_ref='quant.csv'); c.add_edge('a','b',source_ref='quant.csv'); c.add_auto_legend(); c.save('/tmp/bio_check/work/fig.svg','/tmp/bio_check/work/manifest.json')" && python -B scripts/audit_export.py --mode final --svg /tmp/bio_check/work/fig.svg --manifest /tmp/bio_check/work/manifest.json --intake /tmp/bio_check/work/intake_summary.json --work /tmp/bio_check/work --out-dir /tmp/bio_check/out --preview-checked
```

Expected outputs: exit code `0`, stdout ending in `[VERIFIED_OUTPUTS]` + `[FINAL_LOCKED_STOP_NOW]`, and `/tmp/bio_check/out/` containing `fig.svg`, `fig.png`, `fig.pdf` (when a Tier 1-5 renderer is available; otherwise honest `status: "partial"`), `edit_record.json`, and `result.json` with `defect_score: 0`.

## Quickstart

Commands below use the standard container path `/skills/weekly-skill/scripts` (substitute `<SKILL_DIR>/scripts` locally):

```bash
# 1. Scan source inputs, build compact <= 6.6 KB paper_index.md & render key PDF pages
python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages

# 2. Build, audit & export checkpoint (+ work/preview_inspect.png)
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py \
  --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output

# 3. Inspect work/preview_inspect.png once; apply targeted patch if needed, inspect updated preview, then seal (<1s)
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --svg /app/output/fig.svg \
  --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output --preview-checked

# 4. Stop cleanly on corrupt/missing primary inputs
python -B /skills/weekly-skill/scripts/audit_export.py --mode blocked --intake work/intake_summary.json --out-dir /app/output
```

## CLI Flags & Exit Codes

- **`intake.py`:** `--input-dir PATH` (required), `--out PATH` (required), optional `--render-pages-dir PATH`, `--max-pages N` (default `8`), `--ocr PAGES` (comma-separated 1-based page list), `--time-budget SEC` (default `28`). Generates captions-first `paper_index.md` (`<= 6.6 KB`, `PAPER_INDEX_CAP=6800`) for multi-page PDFs and profiles table columns, merged headers, `.svg`, `.drawio`, and `.pptx` shapes/fonts/tables. Exit code `0` on completion.
- **`audit_export.py`:**
  - Core: `--mode {checkpoint,fast,final,blocked}` (required), `--svg PATH`, `--work PATH` (default `work`), `--out-dir PATH` (default `/app/output`), `--run-script PATH`, `--stem NAME`, `--manifest PATH`, `--intake PATH`, `--diff-source PATH`, `--edited-drawio PATH`, `--edited-pptx PATH`, `--edit-log PATH`.
  - Contract & provenance: `--case-json PATH`, `--case-id ID`, `--status {complete,partial,blocked}`, `--extra-json PATH_OR_JSON`, repeatable `--exception TEXT`, `--uncertainty TEXT`, `--confirm-item TEXT`, `--decision TEXT`.
  - Iteration & preview: `--max-attempts N` (default `2`), `--preview`, `--preview-checked`.
  - Exit codes: `0` = completed/sealed (including clean `--mode blocked` emission); `2` = missing `--svg` or `--run-script` file; non-zero = propagated exit code when `--run-script` fails.

## Output Contract

- **Editable source:** Primary `.svg` (plus `.drawio` for multi-page draw.io edits or `.pptx` for slide deck edits) with named `<g>` layers and real selectable `<text>`.
- **Exports:** 300 DPI `.png`, 1-page vector `.pdf` (selectable text; also auto-rendered for standalone `.drawio`), and `work/preview_inspect.png`.
- **`edit_record.json`:** Design decisions, XML/cell/slide diffs (`diff_source_proof`), conserved vs. modified IDs.
- **`result.json`:** Root keys strictly matching `case.json` `output_contract` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`). Status is `complete`, `partial` (missing auxiliary source, unresolved conflict, or fallback renderer — persisted across fast-seal), or `blocked` (primary sources missing/corrupt; zero fabricated figures).

## 6-Topology Real-Paper Recipe Matrix

See [references/layout_recipes.md](references/layout_recipes.md) for runnable Python templates across common biological figure topologies:

| # | Topology | Primary Primitives | Typical Use Case |
| --- | --- | --- | --- |
| 1 | [Multi-Compartment Cascade](references/layout_recipes.md#1-multi-compartment-cascade) | `add_compartment`, `add_membrane`, `add_organelle`, `add_receptor`, `add_catalysis_to_edge`, `add_cofactor_arc` | Transmembrane signaling coupled to cytosolic/organelle enzymatic steps and nuclear transcription |
| 2 | [Cyclic Metabolic Ring](references/layout_recipes.md#2-cyclic-metabolic-ring) | `add_cycle_nodes`, `place_ring_enzymes`, `add_cofactor_arc` | Closed biochemical cycles with radially placed enzymes, cofactors, and allosteric inputs |
| 3 | [Dual-State Multi-Cell Comparison](references/layout_recipes.md#3-dual-state-multi-cell) | `layout_grid`, `add_panel`, `add_cell`, `add_receptor(orientation="v")` | Baseline vs. perturbation/blockade across interacting sender and effector cells |
| 4 | [4-Panel Quantitative Composite (`A/B/C/D`)](references/layout_recipes.md#4-4-panel-composite-matplotlib) | `add_domain_bar`, `add_diverging_bar_panel`, `add_matplotlib_panel`, `add_conflict_callout` | Domain architecture bars, regulatory motifs, enrichment bars, dose-response plots, and conflict notes |
| 5 | [Surgical `.svg` & `.drawio` Edit](references/layout_recipes.md#5-surgical-svg-drawio-edit) | `_svg_edit.load_svg`, `set_text`, `set_edge_marker`, `add_ptm_badge`, `edit_drawio`, `edit_pptx` | Source-preserving text, edge polarity, CSS/matrix style, PTM badge, multi-page `.drawio`, and `.pptx` patches |
| 6 | [Source-Data Grouped Assay Chart](references/layout_recipes.md#6-source-data-xlsxcsv-bar-chart) | `work/intake/tables/*.json` / `csv.DictReader`, `matplotlib` (`figsize=(ew/96, eh/96)`), `add_matplotlib_panel` | English or bilingual grouped mean ± SEM bar charts with significance brackets from tabular source data |

## Supported Formats

| Role | Formats | Notes |
| --- | --- | --- |
| Input | `.pdf` | 15-30p text/section triage, captions-first index, 8-page default figure rendering, optional Tesseract OCR |
| Input | `.md`, `.txt`, `.json`, `.yaml` | Narratives, contracts, `figure-workorder.json`, `resources.yaml` |
| Input | `.docx`, `.pptx` | Word paragraphs/tables/footnotes & slide shapes/fonts/tables/notes (+ optional LibreOffice slide PNGs) |
| Input | `.csv`, `.tsv`, `.xlsx` | Multi-tab/merged-cell quantitative overlays, error bars, explicit `NA` |
| Input | `.svg`, `.drawio` | Plain/Illustrator CSS+matrix SVG & multi-page compressed `mxfile` XML, in-place patching & diff |
| Output | `.svg`, `.drawio`, `.pptx`, `.png`, `.pdf` | Editable source + 300 DPI PNG + 1-page vector PDF (including multi-page `.drawio` stacked vector preview) |
| Output | `edit_record.json`, `result.json` | Provenance (`source_ref`), compliance checks, and structured exceptions |

## Methodological Innovations & Boundaries vs. Baselines

| Capability | Raw LLM Prompt / Direct SVG Baseline | Generic Diagramming (Mermaid / Graphviz / Raw Matplotlib) | `bio-pathway-figure` (`v5.4.4`) | Scope Boundary |
| --- | --- | --- | --- | --- |
| **3-Axis Bio Visual Grammar** | Ad-hoc arrow colors & mixed meanings; enzymes drawn as substrate-to-product arrows | Fixed graph edges; no reaction-midpoint catalysis or coupled cofactor tangent arcs | Orthogonal *polarity* × *directness* × *PTM/LOF* tokens, distinct `family`/`complex`/`protein` motifs, `add_catalysis_to_edge`, and `add_cofactor_arc` | 2D mechanistic schematics only (not 3D atomic surfaces) |
| **Quantitative 4-Channel Integrity** | Manual hex guessing; `NA` values dropped or plotted as `0` | Requires hand-coded colormaps and separate legends | Zero-centered `RdBu_r` (`log2fc`), `weight`, `significance`, and explicit `NA` hatch with merged-cell `.xlsx` parsing and table fidelity checks | Requires numeric/tabular inputs in `/input/` |
| **Source-Preserving Vector & Slide Edits** | Often redraws entire SVG/draw.io/PPTX, destroying untouched IDs, styles, and tables | Cannot patch third-party Illustrator SVG, multi-page `.drawio`, or `.pptx` slides in place | `_svg_edit.py` patches targeted nodes/edges/badges/slides in place, preserves namespaces/CDATA/transforms/tables/notes, and emits `diff_source_proof` | Binary raster-only inputs cannot be patched as native vectors |
| **Verifiable Audit & Provenance** | Single-shot generation with unverified overlaps, clipped fonts, or missing glyphs | No DOM geometry check, PDF text recall check, or localized editability probe | Inline `data-*` attributes + `<metadata id="bio-meta">`, Playwright DOM geometry + font/PDF round-trip checks, hash-bound preview verification, `edit_probe`, and `repair_delta` | Full DOM geometry requires a browser renderer (graceful Tier 2-6 fallback when absent) |

## Verifiable Gain (`repair_delta` & `edit_probe`)

Every exported `result.json` and `edit_record.json` records machine-auditable evidence of quality gain and vector editability without unverified self-claims:

- **`repair_delta` (`compliance_checks.repair_delta`):** Captures `defects_before` -> `defects_after`, `warnings_before` -> `warnings_after`, and `crossings_before` -> `crossings_after` across attempts, with monotonic promotion protection rejecting regressions while preserving the best verified artifacts.
- **`edit_probe` (`compliance_checks.edit_probe`):** Performs a non-destructive single-label mutation on the exported SVG, re-renders, and measures `outside_ratio` (pixels changed outside the mutated element's bounding box) to verify true vector editability.
- **`diff_source_proof` (`compliance_checks.diff_source_proof`):** On edit tasks (`--diff-source`), reports `conserved_elements`, `preservation_ratio`, `outside_changed_pixel_ratio`, and badge-border collision checks.

## Versioning & Maintenance

- **Current version:** `v5.4.4` (synchronized across `README.md`, `SKILL.md`, `scripts/audit_export.py`, and `references/`).
- **Compatibility:** Python 3.10+, non-root Linux containers (auto `/tmp` cache fallback for Matplotlib/XDG/LibreOffice), Windows, and macOS.
- **Limitations & honest failure modes:** See [references/failure_modes.md](references/failure_modes.md) for degraded scans, locked-down renderers, missing CJK fonts, overcrowding triage, and corrupt input handling.
- **License:** MIT License — `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`.
