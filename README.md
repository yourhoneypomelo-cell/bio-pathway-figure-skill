# Bio-Pathway Figure Skill (`v5.2`)

A reusable agent skill for constructing and surgically editing publication-grade biological pathway diagrams, quantitative composites, and editable vector outputs from papers, tables, third-party SVGs, and `.drawio` XML files.

## Purpose

- **Source-grounded honesty:** Every entity, PTM, compartment, polarity, and value comes from `/input/`. Contradictions and missing auxiliary tables are disclosed on canvas and in `exceptions`; corrupt or absent primary inputs exit cleanly as `blocked`.
- **Compact Python layouts:** Short builder scripts (~80-160 lines) compose compartments, bilayers, cells, organelles, metabolic rings (`add_cycle_nodes` + `place_ring_enzymes`), domain bars, evenly spaced rows/columns (`distribute_row`/`distribute_col`), and embedded `matplotlib` plots without fragile raw SVG XML strings.
- **Orthogonal visual grammar:** Polarity, directness, and PTM/LOF overlays occupy separate channels; enzymes catalyze substrate-to-product conversion midpoints, and cofactors couple via tangent arcs.
- **Source-preserving edits:** Existing `.svg` and `.drawio` diagrams are patched in place, keeping untouched IDs, coordinates, XML comments, namespaces, CDATA CSS, transforms, and styles intact.

## Architecture

```text
bio-pathway-figure/
├── SKILL.md                           # Agent workflow & inline v5.2 API quick-card
├── README.md                          # Overview, setup, CLI reference & self-check
├── GITHUB_URL.txt                     # Canonical repository URL
├── scripts/
│   ├── intake.py                      # PDF (text/pages/OCR), CSV/XLSX, DOCX/PPTX, SVG, draw.io
│   ├── bio_canvas.py                  # Explicit 2D biological SVG canvas & primitives
│   ├── _svg_edit.py                   # Surgical SVG & draw.io XML editor + diff log
│   ├── _render_backends.py            # 5-tier SVG->PNG/PDF renderer cascade + Tier-6 partial
│   └── audit_export.py                # Build, audit, render cascade & atomic seal
├── references/
│   ├── palettes_and_motifs.json       # Okabe-Ito tokens, 9-stop RdBu_r, font stacks
│   ├── bio_visual_grammar.md          # Visual grammar & species nomenclature
│   └── layout_recipes.md              # 6 runnable Python recipes across topologies
└── examples/
    ├── create_and_quant_example.md    # Synthetic create + quantitative walkthrough
    └── edit_and_partial_example.md    # Synthetic edit, partial & blocked walkthrough
```

Walkthroughs: see [examples/create_and_quant_example.md](examples/create_and_quant_example.md) (create + `log2FC`/`NA` mapping) and [examples/edit_and_partial_example.md](examples/edit_and_partial_example.md) (surgical edit, honest `partial`, and `blocked`).

## Installation & Dependencies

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

Run this 3-line check from the skill root to verify intake, vector synthesis, audit, and export end-to-end:

```bash
mkdir -p /tmp/bio_check/in /tmp/bio_check/out && printf "entity,log2FC\nKinase-K,2.1\nRegulator-N,NA\n" > /tmp/bio_check/in/quant.csv
python -B scripts/intake.py --input-dir /tmp/bio_check/in --out /tmp/bio_check/work/intake_summary.json
python -B -c "import sys; sys.path.insert(0,'scripts'); import bio_canvas as bc; c=bc.Canvas(title='Self-Check'); c.add_node('a','Kinase-K',300,260,kind='kinase',log2fc=2.1); c.add_node('b','Regulator-N',580,260,is_na=True); c.add_edge('a','b'); c.add_auto_legend(); c.save('/tmp/bio_check/work/fig.svg','/tmp/bio_check/work/manifest.json')" && python -B scripts/audit_export.py --mode final --svg /tmp/bio_check/work/fig.svg --manifest /tmp/bio_check/work/manifest.json --intake /tmp/bio_check/work/intake_summary.json --work /tmp/bio_check/work --out-dir /tmp/bio_check/out --preview-checked
```

Expected outputs: exit code `0`, stdout ending in `[VERIFIED_OUTPUTS]` + `[FINAL_LOCKED_STOP_NOW]`, and `/tmp/bio_check/out/` containing `fig.svg`, `fig.png`, `fig.pdf` (when a Tier 1-5 renderer is available; otherwise honest `status: "partial"`), `edit_record.json`, and `result.json` with `defect_score: 0`.

## Quickstart

```bash
# 1. Scan source inputs & render key PDF pages
python -B scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages

# 2. Build, audit & export checkpoint (+ work/preview_inspect.png)
python -B scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py \
  --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output

# 3. Inspect work/preview_inspect.png; polish via --mode fast if needed, then copy-paste SEAL_CMD (<1s)
python -B scripts/audit_export.py --mode final --svg /app/output/fig.svg \
  --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output --preview-checked

# 4. Stop cleanly on corrupt/missing primary inputs
python -B scripts/audit_export.py --mode blocked --intake work/intake_summary.json --out-dir /app/output
```

## CLI Flags & Exit Codes

- **`intake.py`:** `--input-dir PATH` (required), `--out PATH` (required), optional `--render-pages-dir PATH`, `--max-pages N` (default `8`), `--ocr PAGES` (comma-separated 1-based page list), `--time-budget SEC` (default `28`). Exit code `0` on completion (corrupt/missing inputs are reported in `intake_summary.json` and stdout).
- **`audit_export.py`:**
  - Core: `--mode {checkpoint,fast,final,blocked}` (required), `--svg PATH`, `--work PATH` (default `work`), `--out-dir` / `--out PATH` (default `/app/output`), `--run-script PATH`, `--stem NAME`, `--manifest PATH`, `--intake PATH`, `--diff-source PATH`, `--edit-log PATH`.
  - Contract & provenance: `--case-json PATH`, `--case-id ID`, `--status {complete,partial,blocked}`, `--extra-json PATH_OR_JSON`, repeatable `--exception TEXT`, `--uncertainty TEXT`, `--confirm-item TEXT`, `--decision TEXT`.
  - Iteration & preview: `--max-attempts N` (default `2`), `--preview`, `--preview-checked`.
  - Exit codes: `0` = completed/sealed (including clean `--mode blocked` emission); `2` = missing `--svg` or `--run-script` file; non-zero = propagated exit code when `--run-script` fails.

## Output Contract

- **Editable source:** Primary `.svg` (and `.drawio` for draw.io edits) with named `<g>` layers and real selectable `<text>`.
- **Exports:** 300 DPI `.png`, 1-page vector `.pdf` (selectable text), and `work/preview_inspect.png`.
- **`edit_record.json`:** Design decisions, XML diffs, conserved vs. modified IDs.
- **`result.json`:** Root keys strictly matching `case.json` `output_contract` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`). Status is `complete`, `partial` (missing auxiliary source, unresolved conflict, or fallback renderer), or `blocked` (primary sources missing/corrupt; zero fabricated figures).

## Supported Formats

| Role | Formats | Notes |
| --- | --- | --- |
| Input | `.pdf` | Text extraction, page PNG rendering, optional Tesseract OCR |
| Input | `.md`, `.txt`, `.json` | Narratives, contracts, `figure-workorder.json` |
| Input | `.csv`, `.tsv`, `.xlsx` | Multi-sheet quantitative overlays, error bars, explicit `NA` |
| Input | `.svg`, `.drawio` | Plain or compressed `mxfile` XML, in-place DOM patching |
| Output | `.svg`, `.drawio`, `.png`, `.pdf` | Editable source + 300 DPI PNG + 1-page vector PDF |
| Output | `edit_record.json`, `result.json` | Provenance, compliance checks, and structured exceptions |

## Limitations & Honest Failure Modes

- **2D schematic scope:** Built for mechanistic schematics, rings, domain bars, timelines, and chart insets—not atomic 3D molecular surfaces.
- **Degraded scans:** OCR quality depends on scan DPI and installed Tesseract language packs; illegible text is flagged rather than guessed.
- **Locked-down sandboxes:** If all vector renderers are missing, the pipeline refuses to fake PNG/PDF parity and reports `partial` with environment diagnostics.
- **CJK PDF fonts:** Selectable CJK glyphs require an installed CJK font on the host; missing glyphs are flagged during export audit.
- **Corrupt inputs:** Truncated PDFs or invalid XML fail closed as `blocked` with file-level diagnostics.

## License

MIT License — `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`.
