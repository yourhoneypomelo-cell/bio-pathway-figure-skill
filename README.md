# Bio-Pathway Figure Skill (`v5.4.2`)

A reusable Harbor agent skill for constructing and surgically editing publication-grade 2D biological mechanism diagrams, signaling pathways, quantitative composites, and editable vector outputs from primary papers, tabular source data, third-party SVGs, and `.drawio` XML files.

## Highlights (`v5.4.2`)

- **Real-paper 20+ page PDF & Source Data intake:** Generates a compact `<= 6.6 KB` (`6,800 B`) captions-first `paper_index.md` for multi-page PDFs, prioritizes true figure captions ahead of in-text mentions, isolates PDF page rendering on an independent 22s budget, excludes scaffold files (`example-input.json`, `output-contract.md`), and avoids false-partial downgrades on non-file target-output strings.
- **Verified `--mode final` sealing (`pixel_inspection_performed` bound to preview check):** Checkpoints and fast polish runs never prematurely seal as uninspected checkpoints; every non-blocked figure inspects `PREVIEW_PNG` and seals cleanly via `<1s` hash-cached `--mode final --preview-checked`.
- **Geometric compartment auto-inference & provenance verification:** Omitting `compartment=` automatically infers the enclosing organelle, cell, compartment, or membrane; entity and edge `source_ref` provenance is tracked and verified against CSV/XLSX/PDF inputs.
- **4-channel quantitative encoding:** Orthogonal data mapping across zero-centered `RdBu_r` color (`log2fc`), node size / edge stroke width (`weight`), statistical significance badges (`significance`), and explicit `NA` diagonal hatch (`is_na=True`).
- **Standalone `.drawio` vector preview & true `.drawio` diff:** Standalone `.drawio` diagrams auto-render vector SVG->PNG/PDF previews via `audit_export.py`, while `--edited-drawio` emits exact cell-level `diff_source_proof`.
- **`resources.yaml` awareness & non-blocking sealing:** Multi-format `intake.py` incorporates `resources.yaml` alongside `case.json`, `task.md`, `figure-workorder.json`, 15–30p PDFs, and multi-tab merged-header `.xlsx` workbooks; `--status partial` is persisted cleanly through final seal.

## Purpose & Scope Boundary

- **In scope (Biological Mechanism & Pathway Figures):** Accurate representation of biological entities (genes vs. proteins, species capitalization, complexes vs. paralog families, cell types, subcellular compartments), orthogonal interaction semantics (activation, inhibition, catalysis, conversion, binding, recruitment, translocation, cleavage, unspecified), directional/transmembrane/feedback topology, self-consistent legends & data encodings, and editable vector sources (`.svg` / `.drawio`) with verifiable `.png` / `.pdf` exports.
- **Out of scope (Task Boundary):** This skill is **not responsible** for numerical statistical hypothesis testing or statistical-analysis conclusions, experimental protocol design, or manuscript writing and editorial layout beautification. Quantitative panels strictly render source-supplied measurements (`CSV`/`TSV`/`XLSX`/paper values) without fabricating statistics.
- **Source-grounded honesty:** Every entity, PTM, compartment, polarity, and numeric value comes strictly from `/input/`. Contradictions, undirected relationships (`unspecified`), and missing auxiliary tables are explicitly disclosed (`partial`), and corrupt or absent primary inputs exit cleanly as `blocked` with zero fabricated figures.

## Methodological Innovation & Verifiable Gain

Compared against unguided base agents and rigid single-template diagram scripts, this skill separates **deterministic scientific verification/plumbing** from **flexible 2D biological composition**:

| Dimension | Unguided Base Agent | Rigid Black-Box Layout DSL | Bio-Pathway Figure Skill (`v5.4.2`) | Runtime Verifiable Evidence |
| :--- | :--- | :--- | :--- | :--- |
| **Input & Long-Paper Extraction** | Ad-hoc text dumps; truncates past 8 KB or misses late pages / merged `.xlsx` headers | Often ignores multi-format tables or raw `.drawio`/`.svg` layers | Captions-first `paper_index.md` (`<= 6.6 KB`), 10-page isolated PDF render, stdlib `.xlsx` fallback, `resources.yaml` awareness | `work/intake_summary.json`, `work/paper_index.md` |
| **Entity & Interaction Semantics** | Mixes genes/proteins, drops species italics, draws `enzyme -> metabolite` conversions | Fixed node boxes; struggles with multi-cell synapses & coupled cofactors | 3-axis orthogonal grammar (`polarity × directness × PTM/LOF`), midpoint catalysis, tangent cofactor arcs, distinct entity tokens | `content_map.entities`, `content_map.edges`, `compliance_checks.topology` |
| **Data & Legend Consistency** | Uncentered colors, omitted `NA`s, or mismatched legend bounds | Rigid chart slots; loses editable vector text | Zero-centered `RdBu_r` + explicit `NA` hatch mutex, `add_auto_legend`, editable `matplotlib` (`svg.fonttype='none'`) | `content_map.data_mapping`, `content_map.legend_items` |
| **Source-Preserving Edits** | Redraws existing diagrams from scratch, breaking IDs & Illustrator styles | Cannot patch third-party `.svg`/`.drawio` in place | In-place XML patching (`_svg_edit.py`) preserving untouched IDs, CDATA CSS, transforms & compressed `mxfile` | `edit_record.json` (`diff_source_proof`, `preservation_ratio`) |
| **Audit, Editability & Reliability** | Single bitmap export; no pixel/font/edit round-trip check; high `16,384`-token abort rate | Heavy opaque wrappers trigger `TypeError` & timeout loops | Multi-tier render cascade, non-destructive label-edit round-trip (`edit_probe`), checkpoint-to-final `repair_delta`, hash-bound `pixel_inspection_performed` | `result.json` (`compliance_checks.edit_probe`, `repair_delta`, `pixel_inspection_performed`) |

## Architecture

```text
bio-pathway-figure/
├── SKILL.md                           # Agent workflow & inline v5.4 API quick-card
├── README.md                          # Overview, scope boundary, innovation matrix, CLI & self-check
├── GITHUB_URL.txt                     # Canonical public repository URL
├── scripts/
│   ├── intake.py                      # PDF (text/pages/OCR), CSV/XLSX, DOCX/PPTX, resources.yaml, SVG, draw.io
│   ├── bio_canvas.py                  # Explicit 2D biological SVG canvas, auto-compartments & 4-channel encoding
│   ├── _svg_edit.py                   # Surgical SVG & draw.io XML editor + diff log
│   ├── _render_backends.py            # 5-tier SVG->PNG/PDF renderer cascade + Tier-6 partial
│   └── audit_export.py                # Build, audit, .drawio vector preview, render cascade & atomic seal
├── references/
│   ├── palettes_and_motifs.json       # Okabe-Ito tokens, 9-stop RdBu_r, font stacks
│   ├── bio_visual_grammar.md          # Visual grammar, species nomenclature & failure-mode recovery guide
│   └── layout_recipes.md              # 6 runnable Python recipes across topologies
└── examples/
    ├── create_and_quant_example.md    # Illustrative synthetic create + quantitative walkthrough
    └── edit_and_partial_example.md    # Illustrative synthetic edit, partial & blocked walkthrough
```

Walkthroughs: see [examples/create_and_quant_example.md](examples/create_and_quant_example.md) (illustrative create + `log2FC`/`NA` mapping + `source_ref` provenance + sample `result.json`) and [examples/edit_and_partial_example.md](examples/edit_and_partial_example.md) (illustrative surgical `.svg`/`.drawio` edit, honest `partial`, and `blocked`).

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
- **Fonts:** Standard sans-serif (`Liberation Sans`, `Arial`, `DejaVu Sans`) plus a CJK font (`Noto Sans CJK SC`, `WenQuanYi Micro Hei`, `WenQuanYi Zen Hei`, `Microsoft YaHei`, or `SimHei`) for bilingual exports.

```bash
pip install lxml pillow matplotlib numpy openpyxl pymupdf pytesseract playwright
python -m playwright install chromium
```

## Self-Check / Verification

Run this 3-line check from the skill root (e.g., `/skills/weekly-skill` or local checkout) to verify intake, provenance-tagged vector synthesis, audit, and export end-to-end:

```bash
mkdir -p /tmp/bio_check/in /tmp/bio_check/out && printf "entity,log2FC
Kinase-K,2.1
Regulator-N,NA
" > /tmp/bio_check/in/quant.csv
python -B scripts/intake.py --input-dir /tmp/bio_check/in --out /tmp/bio_check/work/intake_summary.json
python -B -c "import sys; sys.path.insert(0,'scripts'); import bio_canvas as bc; c=bc.Canvas(title='Self-Check',default_source_ref='quant.csv'); c.add_node('a','Kinase-K',300,260,kind='kinase',log2fc=2.1,source_ref='quant.csv'); c.add_node('b','Regulator-N',580,260,is_na=True,source_ref='quant.csv'); c.add_edge('a','b',source_ref='quant.csv'); c.add_auto_legend(); c.save('/tmp/bio_check/work/fig.svg','/tmp/bio_check/work/manifest.json')" && python -B scripts/audit_export.py --mode final --svg /tmp/bio_check/work/fig.svg --manifest /tmp/bio_check/work/manifest.json --intake /tmp/bio_check/work/intake_summary.json --work /tmp/bio_check/work --out-dir /tmp/bio_check/out --preview-checked
```

Expected outputs: exit code `0`, stdout ending in `[VERIFIED_OUTPUTS]` + `[FINAL_LOCKED_STOP_NOW]`, and `/tmp/bio_check/out/` containing `fig.svg`, `fig.png`, `fig.pdf` (when a Tier 1–5 renderer is available; otherwise honest `status: "partial"`), `edit_record.json`, and `result.json` with `defect_score: 0` and non-null `edit_probe`.

## Quickstart

Commands below use the standard container path `/skills/weekly-skill/scripts` (substitute `<SKILL_DIR>/scripts` locally):

```bash
# 1. Scan source inputs & render key PDF pages
python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages

# 2. Build, audit & export checkpoint (+ work/preview_inspect.png)
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py   --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output

# 3. Inspect work/preview_inspect.png once; optionally run one --mode fast polish, then copy-paste SEAL_CMD (<1s)
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --svg /app/output/fig.svg   --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output --preview-checked

# 4. Stop cleanly on corrupt/missing primary inputs
python -B /skills/weekly-skill/scripts/audit_export.py --mode blocked --intake work/intake_summary.json --out-dir /app/output
```

## CLI Flags & Exit Codes

- **`intake.py`:** `--input-dir PATH` (required), `--out PATH` (required), optional `--render-pages-dir PATH`, `--max-pages N` (default `10`), `--ocr PAGES` (comma-separated 1-based page list), `--time-budget SEC` (default `28`). Exit code `0` on completion (corrupt/missing inputs and `resources.yaml` hints are reported in `intake_summary.json` and stdout).
- **`audit_export.py`:**
  - Core: `--mode {checkpoint,fast,final,blocked}` (required), `--svg PATH`, `--work PATH` (default `work`), `--out-dir PATH` (default `/app/output`), `--run-script PATH`, `--stem NAME`, `--manifest PATH`, `--intake PATH`, `--diff-source PATH`, `--edited-drawio PATH`, `--edit-log PATH`.
  - Contract & provenance: `--case-json PATH`, `--case-id ID`, `--status {complete,partial,blocked}`, `--extra-json PATH_OR_JSON`, repeatable `--exception TEXT`, `--uncertainty TEXT`, `--confirm-item TEXT`, `--decision TEXT`.
  - Iteration & preview: `--max-attempts N` (default `3`, cap `4`), `--preview`, `--preview-checked`.
  - Exit codes: `0` = completed/sealed (including clean `--mode blocked` emission); `2` = missing `--svg` or `--run-script` file; non-zero = propagated exit code when `--run-script` fails.

## Output Contract

- **Editable source:** Primary `.svg` (and `.drawio` for draw.io edits) with named `<g>` layers and real selectable `<text>`.
- **Exports:** 300 DPI `.png`, 1-page vector `.pdf` (selectable text; also auto-rendered for standalone `.drawio`), and `work/preview_inspect.png`.
- **`edit_record.json`:** Design decisions, XML/cell-level diffs (`diff_source_proof` with `preservation_ratio`), iteration history, `edit_probe`, and `repair_delta`.
- **`result.json`:** Root keys strictly matching `case.json` `output_contract` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`). Status is `complete`, `partial` (distinguishing missing auxiliary materials, undetermined causal direction, or renderer/motif limits — persisted across fast-seal), or `blocked` (primary sources missing/corrupt; zero fabricated figures).

## 6-Topology Real-Paper Recipe Matrix

See [references/layout_recipes.md](references/layout_recipes.md) for runnable Python templates across common biological figure topologies:

| # | Topology | Primary Primitives | Typical Use Case |
| --- | --- | --- | --- |
| 1 | [Multi-Compartment Cascade](references/layout_recipes.md#1-multi-compartment-cascade) | `add_compartment`, `add_membrane`, `add_organelle`, `add_receptor`, `add_catalysis_to_edge`, `add_cofactor_arc` | Transmembrane signaling coupled to cytosolic/organelle enzymatic steps and nuclear transcription |
| 2 | [Cyclic Metabolic Ring](references/layout_recipes.md#2-cyclic-metabolic-ring) | `add_cycle_nodes`, `place_ring_enzymes`, `add_cofactor_arc` | Closed biochemical cycles with radially placed enzymes, cofactors, and allosteric inputs |
| 3 | [Dual-State Multi-Cell Comparison](references/layout_recipes.md#3-dual-state-multi-cell) | `layout_grid`, `add_panel`, `add_cell`, `add_receptor(orientation="v")` | Baseline vs. perturbation/blockade across interacting sender and effector cells |
| 4 | [Multi-Panel Quantitative Composite (`A/B/C/D`)](references/layout_recipes.md#4-4-panel-composite-with-matplotlib) | `add_domain_bar`, `add_diverging_bar_panel`, `add_matplotlib_panel`, `add_conflict_callout` | Domain architecture bars, regulatory motifs, enrichment bars, dose-response plots, and conflict notes |
| 5 | [Surgical `.svg` and `.drawio` Edit](references/layout_recipes.md#5-surgical-svg-and-drawio-edit) | `_svg_edit.load_svg`, `set_text`, `set_edge_marker`, `add_ptm_badge`, `edit_drawio` | Source-preserving text, edge polarity, CSS/matrix style, and PTM badge patches with XML/cell diffs |
| 6 | [Source-Data Grouped Assay Chart](references/layout_recipes.md#6-source-data-xlsxcsv-bar-chart) | `work/intake/tables/*.json` / `csv.DictReader`, `matplotlib` (`figsize=(ew/96, eh/96)`), `add_matplotlib_panel` | English or bilingual grouped mean ± SEM bar charts with significance brackets from tabular source data |

## Supported Formats

| Role | Formats | Notes |
| --- | --- | --- |
| Input | `.pdf` | 15–30p text/section triage, captions-first index, page PNG rendering, optional Tesseract OCR |
| Input | `.md`, `.txt`, `.json`, `.yaml` | Narratives, contracts, `figure-workorder.json`, `resources.yaml` |
| Input | `.docx`, `.pptx` | Word paragraphs/tables/headers/footnotes & slide text/notes (+ optional LibreOffice slide PNGs) |
| Input | `.csv`, `.tsv`, `.xlsx` | Multi-tab/merged-header quantitative overlays, error bars, explicit `NA` |
| Input | `.svg`, `.drawio` | Plain/Illustrator CSS+matrix SVG & plain/compressed `mxfile` XML, in-place DOM patching & cell-level diff |
| Output | `.svg`, `.drawio`, `.png`, `.pdf` | Editable source + 300 DPI PNG + 1-page vector PDF (including standalone `.drawio` vector preview) |
| Output | `edit_record.json`, `result.json` | Provenance (`source_ref`), compliance checks (`edit_probe`, `repair_delta`), and structured exceptions |

## Limitations & Failure Modes

See also [references/bio_visual_grammar.md#9-failure-modes-and-recovery-guide](references/bio_visual_grammar.md#9-failure-modes-and-recovery-guide) for actionable recovery rules across all 7 scientific and export exception classes:

- **2D schematic scope:** Built for mechanistic schematics, rings, domain bars, timelines, and chart insets—not atomic 3D molecular surfaces.
- **Degraded scans:** OCR quality depends on scan DPI and installed Tesseract language packs; illegible text is flagged rather than guessed.
- **Locked-down sandboxes:** If all vector renderers are missing, the pipeline refuses to fake PNG/PDF parity and reports `partial` with environment diagnostics.
- **CJK PDF fonts:** Selectable CJK glyphs require an installed CJK font on the host; missing glyphs are flagged during export audit.
- **Corrupt inputs:** Truncated PDFs or invalid XML fail closed as `blocked` with file-level diagnostics.

## Maintenance & Versioning

- **Version:** `v5.4.2` (synchronized with `scripts/audit_export.py` `VERSION = "v5.4.2"`).
- **Repository:** `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill` (MIT License).
- **Execution budget compatibility:** Engineered for `64` model requests, `900s` wall time, and `16,384` single-response output tokens (including reasoning) in offline Linux containers without external network calls.
- **Reproducibility:** Verify every modification with the Self-Check command above before publishing; keep `GITHUB_URL.txt` synchronized with the exact published commit.
