# Bio-Pathway Figure Skill (`v5.0`)

A reusable agent skill for constructing and surgically editing publication-grade biological pathway diagrams, quantitative composites, and editable vector outputs from papers, tables, third-party SVGs, and `.drawio` XML files.

## Purpose

- **Source-grounded honesty:** Every entity, PTM, compartment, polarity, and value comes from `/input/`. Contradictions and missing auxiliary tables are disclosed on canvas and in `exceptions`; corrupt or absent primary inputs exit cleanly as `blocked`.
- **Compact Python layouts:** Short builder scripts (~80-160 lines) compose compartments, bilayers, cells, organelles, metabolic rings, domain bars, timelines, and embedded `matplotlib` plots without fragile raw SVG XML strings.
- **Orthogonal visual grammar:** Polarity, directness, and PTM/LOF overlays occupy separate channels; enzymes catalyze substrate-to-product conversion midpoints, and cofactors couple via tangent arcs.
- **Source-preserving edits:** Existing `.svg` and `.drawio` diagrams are patched in place, keeping untouched IDs, coordinates, XML comments, namespaces, CDATA CSS, transforms, and styles intact.

## Architecture

```text
bio-pathway-figure/
├── SKILL.md                           # Agent workflow & inline v5.0 API quick-card
├── README.md                          # Overview, setup, CLI reference & contract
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
│   └── layout_recipes.md              # 5 runnable Python recipes across topologies
└── examples/
    ├── create_and_quant_example.md    # Synthetic create + quantitative walkthrough
    └── edit_and_partial_example.md    # Synthetic edit, partial & blocked walkthrough
```

## Installation & Dependencies

- **Python:** 3.10+
- **Core packages:** `lxml`, `Pillow`, `matplotlib`, `numpy`, `openpyxl`, `PyMuPDF` (`fitz`).
- **Optional OCR:** `pytesseract` + system `tesseract` (for scanned PDF pages).
- **Render cascade:** Playwright Chromium (preferred for SVG/CSS/CJK parity), falling back automatically to headless browser CLI, Inkscape, `rsvg-convert`, or CairoSVG (or clean `partial` status if no rasterizer is installed).
- **Fonts:** Standard sans-serif (`Liberation Sans`, `Arial`, `DejaVu Sans`) plus a CJK font (`Noto Sans CJK SC`, `WenQuanYi Zen Hei`, `Microsoft YaHei`, or `SimHei`) for bilingual exports.

```bash
pip install lxml pillow matplotlib numpy openpyxl pymupdf pytesseract playwright
python -m playwright install chromium
```

## Quickstart

```bash
# 1. Scan source inputs & render key PDF pages
python -B scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages

# 2. Build, audit & export checkpoint (+ work/preview_inspect.png)
python -B scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py \
  --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output

# 3. Inspect work/preview_inspect.png; polish via --mode fast if needed, then seal (<1s)
python -B scripts/audit_export.py --mode final --svg work/fig.svg \
  --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output --preview-checked

# 4. Stop cleanly on corrupt/missing primary inputs
python -B scripts/audit_export.py --mode blocked --intake work/intake_summary.json --out-dir /app/output
```

## CLI Flags

- **`intake.py`:** `--input-dir`, `--out`, `--render-pages-dir`, optional `--max-pages`, `--ocr`, `--time-budget`.
- **`audit_export.py`:** `--mode {checkpoint,fast,final,blocked}`, `--svg`, `--out-dir`, optional `--run-script`, `--manifest`, `--intake`, `--diff-source`, `--preview-checked`, `--max-attempts N` (default `2`), `--decision TEXT`, `--extra-json PATH`.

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
