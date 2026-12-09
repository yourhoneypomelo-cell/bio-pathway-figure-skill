# Bio-Pathway Figure Skill (`v5.5.3`)

A reusable agent skill for constructing and surgically editing publication-grade biological pathway diagrams, quantitative composites, and editable vector outputs from papers, tables, third-party SVGs, and `.drawio` XML files.

## What's New in `v5.5.3`

- **9 publication-grade visual & full XML provenance upgrades (`bio_canvas.py` & `_svg_edit.py`):** Automatic stripping of duplicate panel-letter prefixes (`A A:` -> `A`); separate note typography floor with auto-stacking and enclosing-panel clamping; nested `add_matplotlib_panel` auto-detection (no duplicate shadow frame, clamped inner bounds) plus per-`Text` Linux CJK fallback font enforcement and automatic `, sans-serif` fallback normalization in embedded Matplotlib SVGs; collision-aware `significance` badge placement; widened `add_diverging_bar_panel` tracks (`show_balance=False` default); deferred top-layer membrane labels placed in lowest-overlap slots; phantom `†` legend suppression when no node carries `conflict=True`; compact vertical receptor wrapping + cell-header collision tracking + edge-crossing-aware `_auto_curve`; and full inline SVG provenance (`data-panel-id`, `data-compartment-id`, `data-entity-id`, `data-edge-id`, `data-src`, `data-dst`, `data-log2fc`, `data-is-na`, `data-source-ref`, `data-case-id`, and `<metadata id="bio-meta">` on both created and surgically edited SVGs).
- **Calm single-polish loop & `<1s` fast-seal (`audit_export.py`):** Default `DEF_ATT=3` with `POLISH_CMD` emitted at Attempt 1 only (`[RECOMMEND_SEAL_NOW]` + `SEAL_CMD` on Attempt 2+), Attempt-1-only `edit_probe` (reused when passed), `.last_valid_manifest.json` snapshot pinning so rejected polish attempts still hit `<1s` fast-seal, `--max-pages 8` default in `intake.py`, and `quant` metadata propagation into `content_map.data_mapping`.
- **Precision blockers + actionable geometry advisories:** Zero-false-positive blockers for `ENZYME_CONVERSION_MISUSE` and strict filename/internal-token `CANVAS_INTERNAL_LEAK` (zero false positives on gene/stat tokens like `p53`/`p21`/`E1-E3`/`p_adj`), paired with live browser `domOrder`-verified `[WARN]` advisories for `NODE_OCCLUDES_TEXT`, `EDGE_CROSSES_NODE`, and `EDGE_TOO_SHORT` (`<10px` collapsed arrows).
- **Real-paper 20+ page PDF & Source Data intake:** Generates a compact `<= 7.4 KB` captions-first `paper_index.md` for `>= 3p` PDFs, ranks true figure captions (`rk=0`) ahead of in-text mentions (`rk=1`), isolates PDF rendering on an independent 22s budget, excludes scaffold files, and preserves `--mode final --preview-checked` lifecycle.

## Purpose

- **Source-grounded honesty:** Every entity, PTM, compartment, polarity, and value comes from `/input/`. Contradictions and missing auxiliary tables are disclosed on canvas and in `exceptions`; corrupt or absent primary inputs exit cleanly as `blocked`.
- **Compact Python layouts:** Short builder scripts (~80-160 lines) compose compartments, bilayers, cells, organelles, metabolic rings (`add_cycle_nodes` + `place_ring_enzymes`), domain bars, evenly spaced rows/columns (`distribute_row`/`distribute_col`), and embedded `matplotlib` plots without fragile raw SVG XML strings.
- **Orthogonal visual grammar:** Polarity, directness, and PTM/LOF overlays occupy separate channels; enzymes catalyze substrate-to-product conversion midpoints, and cofactors couple via tangent arcs (including 1-sided half-arcs).
- **Source-preserving edits:** Existing `.svg` and `.drawio` diagrams are patched in place, keeping untouched IDs, coordinates, XML comments, namespaces, CDATA/Illustrator CSS, affine transforms, and styles intact.

## Architecture

```text
bio-pathway-figure/
├── SKILL.md                           # Agent workflow, calm single-polish gate & inline v5.5 API quick-card
├── README.md                          # Overview, setup, CLI reference & self-check
├── GITHUB_URL.txt                     # Canonical repository URL
├── scripts/
│   ├── intake.py                      # PDF (text/pages/OCR), CSV/XLSX, DOCX/PPTX, resources.yaml, SVG, draw.io
│   ├── bio_canvas.py                  # Explicit 2D biological SVG canvas, auto-compartments & 4-channel encoding
│   ├── _svg_edit.py                   # Surgical SVG & draw.io XML editor + diff log
│   ├── _render_backends.py            # 5-tier SVG->PNG/PDF renderer cascade + Tier-6 partial
│   └── audit_export.py                # Build, audit, .drawio vector preview, render cascade & atomic seal
├── references/
│   ├── palettes_and_motifs.json       # Okabe-Ito tokens, 9-stop RdBu_r, font stacks
│   ├── bio_visual_grammar.md          # Visual grammar & species nomenclature
│   └── layout_recipes.md              # 6 runnable Python recipes across topologies
└── examples/
    ├── create_and_quant_example.md    # Synthetic create + quantitative walkthrough
    └── edit_and_partial_example.md    # Synthetic edit, partial & blocked walkthrough
```

Walkthroughs: see [examples/create_and_quant_example.md](examples/create_and_quant_example.md) (create + `log2FC`/`NA` mapping + `source_ref` provenance) and [examples/edit_and_partial_example.md](examples/edit_and_partial_example.md) (surgical `.svg`/`.drawio` edit, honest `partial`, and `blocked`).

## Installation & Dependencies

- **Default skill path:** `/skills/weekly-skill` inside standard containers (or your local skill root / `Base dir` from `<skill_resources>` when running locally).
- **Python:** 3.10+
- **Recommended packages:** `lxml`, `Pillow`, `matplotlib`, `numpy`, `openpyxl`, `PyMuPDF` (`fitz`).
- **Stdlib / lightweight fallbacks:** Core ingestion and editing degrade gracefully when optional packages are absent:
  - `lxml` -> Python stdlib `xml.etree.ElementTree` (with SVG namespace preservation in `_svg_edit.py` and `intake.py`).
  - `openpyxl` -> `pandas` -> built-in stdlib `zipfile` + XML `.xlsx` reader (`stdlib_zip_xml`) in `intake.py`.
  - `fitz` (`PyMuPDF`) -> `pdfplumber` -> `pypdf`/`PyPDF2` -> Poppler CLI (`pdftotext`, `pdftoppm`, `pdfinfo`).
- **Optional OCR:** `pytesseract` + system `tesseract` (for scanned PDF pages).
- **Render cascade:** Playwright Chromium (preferred for SVG/CSS/CJK parity), falling back automatically to headless browser CLI, Inkscape, `rsvg-convert`, or CairoSVG (or clean `partial` status if no rasterizer is installed).
- **Fonts:** Standard sans-serif (`Liberation Sans`, `Arial`, `DejaVu Sans`) plus a CJK font (`Noto Sans CJK SC`, `WenQuanYi Zen Hei`, `Microsoft YaHei`, or `SimHei`) for bilingual exports.

```bash
pip install lxml pillow matplotlib numpy openpyxl pymupdf pytesseract playwright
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
# 1. Scan source inputs & render key PDF pages
python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages

# 2. Build, audit & export checkpoint (+ work/preview_inspect.png)
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py \
  --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output

# 3. Inspect work/preview_inspect.png once; optionally run POLISH_CMD/REPAIR_CMD (--mode fast), then copy-paste SEAL_CMD (<1s)
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --svg /app/output/fig.svg \
  --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output --preview-checked

# 4. Stop cleanly on corrupt/missing primary inputs
python -B /skills/weekly-skill/scripts/audit_export.py --mode blocked --intake work/intake_summary.json --out-dir /app/output
```

## CLI Flags & Exit Codes

- **`intake.py`:** `--input-dir PATH` (required), `--out PATH` (required), optional `--render-pages-dir PATH`, `--max-pages N` (default `8`), `--ocr PAGES` (comma-separated 1-based page list), `--time-budget SEC` (default `28`). Exit code `0` on completion (corrupt/missing inputs and `resources.yaml` hints are reported in `intake_summary.json` and stdout).
- **`audit_export.py`:**
  - Core: `--mode {checkpoint,fast,final,blocked}` (required), `--svg PATH`, `--work PATH` (default `work`), `--out-dir PATH` (default `/app/output`), `--run-script PATH`, `--stem NAME`, `--manifest PATH`, `--intake PATH`, `--diff-source PATH`, `--edited-drawio PATH`, `--edit-log PATH`.
  - Contract & provenance: `--case-json PATH`, `--case-id ID`, `--status {complete,partial,blocked}`, `--extra-json PATH_OR_JSON`, repeatable `--exception TEXT`, `--uncertainty TEXT`, `--confirm-item TEXT`, `--decision TEXT`.
  - Iteration & preview: `--max-attempts N` (default `3`), `--preview`, `--preview-checked`.
  - Exit codes: `0` = completed/sealed (including clean `--mode blocked` emission); `2` = missing `--svg` or `--run-script` file; non-zero = propagated exit code when `--run-script` fails.

## Output Contract

- **Editable source:** Primary `.svg` (and `.drawio` for draw.io edits) with named `<g>` layers and real selectable `<text>`.
- **Exports:** 300 DPI `.png`, 1-page vector `.pdf` (selectable text; also auto-rendered for standalone `.drawio`), and `work/preview_inspect.png`.
- **`edit_record.json`:** Design decisions, XML/cell-level diffs (`diff_source_proof`), conserved vs. modified IDs.
- **`result.json`:** Root keys strictly matching `case.json` `output_contract` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`). Status is `complete`, `partial` (missing auxiliary source, unresolved conflict, or fallback renderer — persisted across fast-seal), or `blocked` (primary sources missing/corrupt; zero fabricated figures).

## 6-Topology Real-Paper Recipe Matrix

See [references/layout_recipes.md](references/layout_recipes.md) for runnable Python templates across common biological figure topologies:

| # | Topology | Primary Primitives | Typical Use Case |
| --- | --- | --- | --- |
| 1 | [Multi-Compartment Cascade](references/layout_recipes.md#1-multi-compartment-cascade) | `add_compartment`, `add_membrane`, `add_organelle`, `add_receptor`, `add_catalysis_to_edge`, `add_cofactor_arc` | Transmembrane signaling coupled to cytosolic/organelle enzymatic steps and nuclear transcription |
| 2 | [Cyclic Metabolic Ring](references/layout_recipes.md#2-cyclic-metabolic-ring-add_cycle_nodes--place_ring_enzymes) | `add_cycle_nodes`, `place_ring_enzymes`, `add_cofactor_arc` | Closed biochemical cycles with radially placed enzymes, cofactors, and allosteric inputs |
| 3 | [Dual-State Aligned Multi-Cell Comparison](references/layout_recipes.md#3-dual-state-aligned-multi-cell-comparison) | `layout_grid`, `add_panel`, `add_cell`, `add_receptor(orientation="v")` | Baseline vs. perturbation/blockade across interacting sender and effector cells |
| 4 | [Multi-Panel Quantitative Composite (`A/B/C/D`)](references/layout_recipes.md#4-4-panel-abcd-composite-domain-bar--matplotlib--callout) | `add_domain_bar`, `add_diverging_bar_panel`, `add_matplotlib_panel`, `add_conflict_callout` | Domain architecture bars, regulatory motifs, enrichment bars, dose-response plots, and conflict notes |
| 5 | [Surgical `.svg` & `.drawio` Edit](references/layout_recipes.md#5-surgical-svg--drawio-edit) | `_svg_edit.load_svg`, `set_text`, `set_edge_marker`, `add_ptm_badge`, `edit_drawio` | Source-preserving text, edge polarity, CSS/matrix style, and PTM badge patches with XML/cell diffs |
| 6 | [Source-Data Grouped Assay Chart](references/layout_recipes.md#6-real-source-data-csv--xlsx-grouped-bar-chart) | `work/intake/tables/*.json` / `csv.DictReader`, `matplotlib` (`figsize=(ew/96, eh/96)`), `add_matplotlib_panel` | English or bilingual grouped mean ± SEM bar charts with significance brackets from tabular source data |

## Supported Formats

| Role | Formats | Notes |
| --- | --- | --- |
| Input | `.pdf` | 15-30p text/section triage, page PNG rendering, optional Tesseract OCR |
| Input | `.md`, `.txt`, `.json`, `.yaml` | Narratives, contracts, `figure-workorder.json`, `resources.yaml` |
| Input | `.docx`, `.pptx` | Word paragraphs/tables/headers/footnotes & slide text/notes (+ optional LibreOffice slide PNGs) |
| Input | `.csv`, `.tsv`, `.xlsx` | Multi-tab/merged-header quantitative overlays, error bars, explicit `NA` |
| Input | `.svg`, `.drawio` | Plain/Illustrator CSS+matrix SVG & plain/compressed `mxfile` XML, in-place DOM patching & cell-level diff |
| Output | `.svg`, `.drawio`, `.png`, `.pdf` | Editable source + 300 DPI PNG + 1-page vector PDF (including standalone `.drawio` vector preview) |
| Output | `edit_record.json`, `result.json` | Provenance (`source_ref`), compliance checks, and structured exceptions |

## Methodological Innovations & Boundaries vs. Baselines

| Capability | Raw LLM Prompt / Direct SVG Baseline | Generic Diagramming (Mermaid / Graphviz / Raw Matplotlib) | `bio-pathway-figure` (`v5.5`) | Scope Boundary |
| --- | --- | --- | --- | --- |
| **3-Axis Bio Visual Grammar** | Ad-hoc arrow colors & mixed meanings; enzymes often drawn as substrate-to-product arrows | Fixed graph edges; no reaction-midpoint catalysis or coupled cofactor tangent arcs | Orthogonal *polarity* × *directness* × *PTM/LOF* tokens, `add_catalysis_to_edge`, and `add_cofactor_arc` | 2D mechanistic schematics only (not 3D atomic surfaces) |
| **Quantitative 4-Channel Integrity** | Manual hex guessing; `NA` values frequently dropped or plotted as `0` | Requires hand-coded colormaps and separate legends | Zero-centered `RdBu_r` (`log2fc`), `weight`, `significance`, and explicit `NA` diagonal hatch with automatic `content_map.data_mapping.quant` and CSV/XLSX table fidelity checks | Requires numeric/tabular inputs in `/input/` |
| **Source-Preserving Vector Edits** | Often redraws entire SVG/draw.io, destroying untouched IDs, styles, and Illustrator CSS | Cannot patch existing third-party SVG or compressed `.drawio` XML in place | `_svg_edit.py` patches only targeted nodes/edges/badges, preserves XML namespaces/comments/CDATA/transforms, and emits element/cell-level `diff_source_proof` | Binary raster-only inputs cannot be patched as native vectors |
| **Verifiable Audit & Provenance** | Single-shot generation with unverified text overlaps, clipped fonts, or missing glyphs | No DOM geometry check, PDF text recall check, or localized editability probe | Inline `data-compartment-id`/`data-entity-id`/`data-edge-id`/`data-log2fc`/`data-source-ref` + `<metadata id="bio-meta">`, Playwright DOM geometry + on-disk font/PDF round-trip checks, `edit_probe`, and before/after `repair_delta` | Full DOM geometry requires a browser renderer (graceful Tier 2-6 fallback when absent) |

## Verifiable Gain (`repair_delta` & `edit_probe`)

Every exported `result.json` and `edit_record.json` records machine-auditable evidence of quality gain and vector editability without relying on unverified self-claims:

- **`repair_delta` (`compliance_checks.repair_delta`):** Captures `defects_before` -> `defects_after`, `warnings_before` -> `warnings_after`, and `crossings_before` -> `crossings_after` across checkpoint and fast-repair attempts, with automatic monotonic promotion guard (`promoted=False` rejects regressions while preserving the best verified artifacts and `.last_valid_manifest.json` snapshot for `<1s` fast-seal).
- **`edit_probe` (`compliance_checks.edit_probe`):** Performs a non-destructive single-label mutation on the exported SVG, re-renders, and measures `outside_ratio` (pixels changed outside the mutated element's bounding box) to prove the output is genuinely editable vector geometry rather than a fragile rasterized image.
- **`diff_source_proof` (`compliance_checks.diff_source_proof`):** On edit tasks (`--diff-source`), reports `conserved_elements`, `preservation_ratio`, `outside_changed_pixel_ratio`, and badge-border collision checks for both `.svg` and `.drawio` deliverables.

## Limitations & Honest Failure Modes

- **2D schematic scope:** Built for mechanistic schematics, rings, domain bars, timelines, and chart insets—not atomic 3D molecular surfaces.
- **Degraded scans:** OCR quality depends on scan DPI and installed Tesseract language packs; illegible text is flagged rather than guessed.
- **Locked-down sandboxes:** If all vector renderers are missing, the pipeline refuses to fake PNG/PDF parity and reports `partial` with environment diagnostics.
- **CJK PDF fonts:** Selectable CJK glyphs require an installed CJK font on the host; missing glyphs are flagged during export audit.
- **Corrupt inputs:** Truncated PDFs or invalid XML fail closed as `blocked` with file-level diagnostics.

## License

MIT License — `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`.
