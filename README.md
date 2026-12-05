# Bio-Pathway Figure Skill (`v6.1`)

A reusable agent skill for constructing and surgically editing publication-grade biological pathway diagrams, quantitative composites, and editable vector outputs from papers, tables, third-party SVGs, and `.drawio` XML files.

## What's New in `v6.1`

- **Auto-oriented transmembrane receptors & unobstructed IgG `antibody_y` (`orientation="auto"`):** Automatically infers vertical/bottom membrane orientation (`v`, `v_left`, `h_down`) across explicit bilayers and `add_cell` walls (both straddling and flush-inside), renders soluble crimson IgG Y-silhouettes (`kind="drug"`, `compartment="extracellular"`) without label-box occlusion, and adds a dedicated mini transmembrane receptor swatch plus double-bordered `process` pills for clear categorical separation.
- **Automatic publication typography & obstacle-detour routing:** Renders pharmacological subscripts (`IC50`/`EC50`), lineage markers, micro-units (`uM -> µM`), and promoter subscripts (`P_tet`) cleanly—including on canvas titles/subtitles—while preserving identifier tokens (`P_value`, mutant codes), pairs `dst=edge_id` targeting with midpoint pullback, and upgrades obstacle-blocked curves to rounded corridor detours.
- **Hardened provenance, standalone `.drawio` export & intake filtering:** Filters prose sentences out of `runtime_files` in `intake._fvals()` while preserving real filenames, sanitizes `edit_record.json` paths, upgrades emergency auto-seals to `audit_mode="final"`, raises multi-line CJK Matplotlib tick spacing, and keeps inset print margins across all canvases.
- **1-command synthetic self-verification (`scripts/self_check.py`):** Zero-config reproducible verifier testing Create + Quant (including `orientation="auto"` on a vertical `add_cell` wall + `antibody_y`), SVG Edit, `.drawio` Edit, Partial persistence, Blocked fail-closed handling, `intake._fvals()` prose safety, typography guards, and `SKILL.md` hygiene in an isolated temporary directory.

## Purpose

- **Source-grounded honesty:** Every entity, PTM, compartment, polarity, and value comes from `/input/`. Contradictions and missing auxiliary tables are disclosed on canvas and in `exceptions`; corrupt or absent primary inputs exit cleanly as `blocked`.
- **Compact Python layouts:** Short builder scripts (~70-130 lines) compose compartments, bilayers, cells, organelles, metabolic rings (`add_cycle_nodes` + `place_ring_enzymes`), domain bars, evenly spaced rows/columns (`distribute_row`/`distribute_col`), declarative node/edge batches (`add_nodes`/`add_edges`), and embedded `matplotlib` plots without fragile raw SVG XML strings.
- **Orthogonal visual grammar:** Polarity, directness, and PTM/LOF overlays occupy separate channels; enzymes catalyze substrate-to-product conversion midpoints, and cofactors couple via tangent arcs (including 1-sided half-arcs).
- **Source-preserving edits:** Existing `.svg` and `.drawio` diagrams are patched in place, keeping untouched IDs, coordinates, XML comments, namespaces, CDATA/Illustrator CSS, affine transforms, and styles intact.

## Method & Engineering Boundaries

| Mechanism | What This Skill Handles Cleanly | Honest Engineering Boundary |
| --- | --- | --- |
| **3-Axis Biological Grammar + Midpoint Catalysis** | Separates polarity (marker + color), directness (solid/dashed/dotted), and PTM/LOF overlays; connects enzymes to conversion edge midpoints (`add_catalysis_to_edge`) and cofactors via tangent arcs (`add_cofactor_arc`) instead of anti-pattern `substrate -> enzyme -> product` chains. | Built for 2D mechanistic pathways, metabolic cycles, domain bars, cell-cell schematics, and chart insets; **does not** render 3D atomic structures, protein ribbons, or molecular surfaces. |
| **4-Channel Quantitative Encoding & Table Fidelity** | Maps numeric tables to zero-centered `RdBu_r` (`log2fc`), node scale / edge width (`weight`/`size_scale`), and explicit diagonal hatch (`is_na=True`, never imputed to `0`), cross-checking mapped values against parsed CSV/XLSX tables (`TABLE_VALUE_MISMATCH`) and mirroring on-canvas `add_conflict_callout` items into `exceptions`/`uncertainty`/`human_confirmation_items`. | Quantitative fidelity requires machine-readable tables (`.csv`/`.tsv`/`.xlsx`) or explicit numeric prose; quantitative values embedded only inside low-resolution raster plots cannot be reliably digitized without source data. |
| **Geometric Compartment Inference & Dual-Format Surgical Editing** | Auto-infers `compartment` from enclosing organelle/cell/compartment/membrane geometry; patches existing `.svg` (CSS/CDATA/matrix) and `.drawio` (plain/compressed `mxGraphModel`) in place with element/cell-level `diff_source_proof` and per-element `source_ref` stamping. | Scanned or flattened raster figures (`.png`/`.jpg`/scanned `.pdf`) cannot be edited as native vectors; OCR accuracy on scanned pages depends on scan DPI and installed Tesseract language packs, and illegible text is flagged rather than guessed. |
| **Closed-Loop DOM + Pixel + PDF + Edit-Probe Verification** | Audits rendered DOM `getBoundingClientRect()` (clipping, text overlaps, edge crossings, contrast), raster ink/DPI, 1-page PDF text recall & roundtrip visual fidelity, and single-character `edit_probe` mutation stability across a 5-tier renderer cascade. | Selectable CJK glyphs in vector PDF require an installed host CJK font; if all 5 vector/headless render backends are unavailable in a locked-down sandbox, the pipeline degrades transparently to Tier-6 honest `partial` rather than fabricating PNG/PDF parity. Corrupt or missing primary inputs fail closed as `blocked`. |

## Architecture

```text
bio-pathway-figure/
├── SKILL.md                           # Agent workflow, draft-fast discipline & inline v6.1 API quick-card
├── README.md                          # Overview, method boundaries, setup, CLI reference & compatibility
├── GITHUB_URL.txt                     # Canonical repository URL
├── scripts/
│   ├── intake.py                      # PDF (text/pages/OCR), CSV/XLSX, DOCX/PPTX, resources.yaml, SVG, draw.io
│   ├── bio_canvas.py                  # Explicit 2D biological SVG canvas, batch helpers & 4-channel encoding
│   ├── _svg_edit.py                   # Surgical SVG & draw.io XML editor + diff log
│   ├── _render_backends.py            # 5-tier SVG->PNG/PDF renderer cascade + Tier-6 partial
│   ├── audit_export.py                # Build, audit, .drawio vector preview, render cascade & atomic seal
│   └── self_check.py                  # 1-command zero-config synthetic 6-scenario verification suite
├── references/
│   ├── palettes_and_motifs.json       # Okabe-Ito tokens, 9-stop RdBu_r, font stacks
│   ├── bio_visual_grammar.md          # Visual grammar & species nomenclature
│   └── layout_recipes.md              # 6 runnable Python recipes across topologies
└── examples/
    ├── create_and_quant_example.md    # Synthetic create + quantitative walkthrough & expected JSON schemas
    └── edit_and_partial_example.md    # Synthetic edit, partial & blocked walkthrough
```

Walkthroughs: see [examples/create_and_quant_example.md](examples/create_and_quant_example.md) (create + `log2FC`/`NA` mapping + `source_ref` provenance + synthetic output schemas) and [examples/edit_and_partial_example.md](examples/edit_and_partial_example.md) (surgical `.svg`/`.drawio` edit, honest `partial`, and `blocked`).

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

Run the built-in 1-command synthetic verification suite from the skill root (uses only stdlib + local `scripts/` inside an auto-cleaned temporary directory, zero domain hardcoding):

```bash
python -B scripts/self_check.py
```

The verifier executes 6 isolated synthetic checks and prints a pass/fail summary table:
1. **Create + Quant:** `Canvas(1400, 900)`, `add_nodes`/`add_edges`, `add_cell` + auto-oriented `add_receptor(orientation="auto")`, soluble `antibody_y` (`kind="drug"`, `compartment="extracellular"`), `add_diverging_bar_panel`, `add_conflict_callout`, `checkpoint -> final --preview-checked` (`status == "complete"`, `multimodal_preview_checked == True`, 7 root keys, 100% `source_ref`, mirrored `conflict_notes`).
2. **Edit SVG:** Surgical `_svg_edit` patch + `save_svg_and_diff` + `audit_export` (`conserved_elements > 0`, edit-mode `source_ref` stamped).
3. **Edit `.drawio`:** Synthetic `mxGraphModel` cell patch + `audit_export` (vector SVG preview rendered, cell-level `diff_source_proof`).
4. **Partial Status:** `--status partial` persisted cleanly across `--mode final --preview-checked`.
5. **Blocked Status:** `--mode blocked` emits clean `content_map` with zero host temp-path leaks.
6. **Preflight Hygiene & Core Guards:** Verifies `SKILL.md` byte cap (`<= 7,680 B`), pure-ASCII frontmatter description (`<= 460` chars), Quick-Card line cap (`<= 42` lines), LF-only UTF-8 endings, `intake._fvals()` prose filtering, and publication typography transforms vs. identifier preservation.

## Quickstart

Commands below use the standard container path `/skills/weekly-skill/scripts` (substitute `<SKILL_DIR>/scripts` locally):

```bash
# 1. Scan source inputs & render key PDF pages
python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages

# 2. Build, audit & export v1 checkpoint (+ work/preview_inspect.png)
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py \
  --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output

# 3. Inspect work/preview_inspect.png; optionally run <=1 surgical polish (POLISH_CMD/REPAIR_CMD), then ALWAYS run SEAL_CMD (<1s)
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
- **`edit_record.json`:** Design decisions, structured operations, XML/cell-level diffs (`diff_source_proof`), `edit_probe`, and before/after `repair_delta`.
- **`result.json`:** Root keys strictly matching `case.json` `output_contract` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`). Status is `complete`, `partial` (missing auxiliary source, unresolved conflict, or fallback renderer -- persisted across fast-seal), or `blocked` (primary sources missing/corrupt; zero fabricated figures).

## Maintenance & Schema Compatibility

- **`result.json` 7-key + runtime extra-key forwarding:** Emits the canonical 7-key root contract by default (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`) and dynamically forwards any additional root keys declared in a case's `output_contract` (e.g., `edit_record`, `change_records`, `sources`, `uncertainty`, `organizer_supplied_scope`, `additional_figures`) without breaking downstream parsers.
- **`edit_record.json` & manifest schema stability:** Preserves backward-compatible schema fields (`schema_version`, `case_id`, `version`, `timestamp_utc`, `mode`, `operations`, `design_decisions`, `iteration_history`, `diff_source_proof`, `edit_probe`, `repair_delta`) and automatically ingests both dict and list edit logs (`save_svg_and_diff`, `edit_drawio`, or custom JSON lists).
- **Linux / Windows cross-backend stability:** Enforces UTF-8 LF-only serialization (`newline="\n"`), `python -B` (no `__pycache__` clutter), writable temporary `MPLCONFIGDIR`, relative-path `SEAL_CMD` emission when under `cwd`, and deterministic fallback across all 5 rendering tiers plus stdlib XML/XLSX readers.
- **Clean-room zero-domain-hardcoding contract:** Contains zero hardcoded gene, protein, disease, or pathway lookup tables; all biological identifiers, directions, compartments, and quantitative values are parsed exclusively from caller-supplied `/input/` artifacts.
- **Versioning & regression checks:** Semantic versioning (`v6.1`); validate any local modification by running `python -B scripts/self_check.py`.

## 6-Topology Real-Paper Recipe Matrix

See [references/layout_recipes.md](references/layout_recipes.md) for runnable Python templates across common biological figure topologies:

| # | Topology | Primary Primitives | Typical Use Case |
| --- | --- | --- | --- |
| 1 | [Multi-Compartment Cascade](references/layout_recipes.md#1-multi-compartment-cascade) | `add_compartment`, `add_membrane`, `add_organelle`, `add_receptor`, `add_catalysis_to_edge`, `add_cofactor_arc` | Transmembrane signaling coupled to cytosolic/organelle enzymatic steps and nuclear transcription |
| 2 | [Cyclic Metabolic Ring](references/layout_recipes.md#2-cyclic-metabolic-ring-add_cycle_nodes--place_ring_enzymes) | `add_cycle_nodes`, `place_ring_enzymes`, `add_cofactor_arc` | Closed biochemical cycles with radially placed enzymes, cofactors, and allosteric inputs |
| 3 | [Dual-State Aligned Multi-Cell Comparison](references/layout_recipes.md#3-dual-state-aligned-multi-cell-comparison) | `layout_grid`, `add_panel`, `add_cell`, `add_receptor(orientation="auto")` | Baseline vs. perturbation/blockade across interacting sender, effector, and regulator cells |
| 4 | [Multi-Panel Quantitative Composite (`A/B/C/D`)](references/layout_recipes.md#4-4-panel-abcd-composite-domain-bar--matplotlib--callout) | `add_domain_bar`, `add_diverging_bar_panel`, `add_matplotlib_panel`, `add_conflict_callout` | Domain architecture bars, regulatory motifs, enrichment bars, dose-response plots, and conflict notes |
| 5 | [Surgical `.svg` & `.drawio` Edit](references/layout_recipes.md#5-surgical-svg--drawio-edit) | `_svg_edit.load_svg`, `set_text`, `set_edge_marker`, `add_ptm_badge`, `edit_drawio` | Source-preserving text, edge polarity, CSS/matrix style, and PTM badge patches with XML/cell diffs |
| 6 | [Source-Data Grouped Assay Chart](references/layout_recipes.md#6-real-source-data-csv--xlsx-grouped-bar-chart) | `work/intake/tables/*.json` / `csv.DictReader`, `matplotlib` (`figsize=(ew/96, eh/96)`), `add_matplotlib_panel` | English or bilingual grouped mean +/- SEM bar charts with significance brackets from tabular source data |

## Supported Formats

| Role | Formats | Notes |
| --- | --- | --- |
| Input | `.pdf` | 15-30p text/section triage, automatic page PNG rendering (including 1-2p supplements), optional Tesseract OCR |
| Input | `.md`, `.txt`, `.json`, `.yaml` | Narratives, contracts, `figure-workorder.json`, `resources.yaml` |
| Input | `.docx`, `.pptx` | Word paragraphs/tables/headers/footnotes & slide text/notes (+ optional LibreOffice slide PNGs) |
| Input | `.csv`, `.tsv`, `.xlsx` | Multi-tab/merged-header quantitative overlays, error bars, explicit `NA` |
| Input | `.svg`, `.drawio` | Plain/Illustrator CSS+matrix SVG & plain/compressed `mxfile` XML, in-place DOM patching & cell-level diff |
| Output | `.svg`, `.drawio`, `.png`, `.pdf` | Editable source + 300 DPI PNG + 1-page vector PDF (including standalone `.drawio` vector preview) |
| Output | `edit_record.json`, `result.json` | Provenance (`source_ref`), compliance checks, before/after `repair_delta`, and structured exceptions |

## License

MIT License -- `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`.
