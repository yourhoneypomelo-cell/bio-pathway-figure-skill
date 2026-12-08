# Bio-Pathway Figure Skill (`v7.4.2`)

A clean-room, offline-safe Harbor Skill for constructing and surgically editing publication-grade biological mechanism diagrams, metabolic cycles, and companion quantitative charts from primary research papers, multi-sheet tables, third-party SVGs, and `.drawio` (`mxfile`) files.

Every run produces editable vector sources (`.svg` and, when editing draw.io, `.drawio`), 300 DPI `.png`, 1-page vector `.pdf` with selectable text, `edit_record.json` with verifiable diffs and repair deltas, and a contract-compliant `result.json` grounded strictly in `/input/` via inline SVG `data-*` Single-Source-of-Truth (SSOT) attributes and `<metadata id="bio-meta">`.

## Architecture (`13` Files, Zero Hardcoded Gene Lists, Zero Network Calls)

```text
bio-pathway-figure/
├── SKILL.md                           # Self-contained agent workflow, anti-16K split guard & inline API Quick-Card
├── README.md                          # Overview, innovation boundaries, setup, runnable self-check & CLI reference
├── GITHUB_URL.txt                     # Canonical public repository URL
├── scripts/
│   ├── intake.py                      # Multimodal intake: PDF (text/vector-figure ranking/page PNGs/OCR), CSV/XLSX (incl. stdlib zip-XML), DOCX/PPTX (+ embedded doc_media), SVG, draw.io, resources.yaml & font probe
│   ├── svg_kit.py                     # Layered Scene API (8 semantic z-layers, auto-clamped organelles, perpendicular transmembrane receptors/channels, obstacle-deflecting edges, declarative slot/ring helpers, deterministic embed_mpl)
│   ├── plot_kit.py                    # Colorblind-safe vector Matplotlib chart builders (diverging_bar, grouped_bar, dose_response, volcano_plot, heatmap_panel, box_strip_plot; CJK-safe, deterministic svg.hashsalt)
│   ├── _svg_edit.py                   # Lossless lxml/ElementTree SVG & compressed/plain .drawio XML editor with element/cell-level diffs
│   ├── _render_backends.py            # 5-tier SVG->PNG/PDF cascade (Playwright Chromium -> browser CLI -> Inkscape -> rsvg-convert -> CairoSVG -> Tier-6 honest partial) + inline-provenance stdlib draw.io->SVG renderer
│   └── audit_export.py                # Unified checkpoint/fast/final/blocked audit & atomic export: DOM/leaf-tspan geometry, 24 biological/legend/leak invariants, table fidelity cross-check, PDF round-trip MAD/recall, read-only PIL detail zoom & SHA-256 visual recheck lock
├── references/
│   ├── palettes_and_motifs.json       # Okabe-Ito tokens, 9-stop zero-centered RdBu_r, compartment fills & CJK font stacks
│   ├── bio_visual_grammar.md          # 3-axis interaction grammar, compartment nesting, species nomenclature & hygiene rules
│   └── chart_recipes.md               # Quantitative chart selection matrix & vector embedding conventions
└── examples/
    └── minimal_examples.md            # Synthetic Create+Quant & Edit/Partial/Blocked walkthroughs with illustrative result.json
```

## Innovation Boundaries vs. Baseline Agents

| Capability Area | Common Baseline Agent Failure | `bio-pathway-figure` Method Improvement | Verified Boundary / Limitation |
| --- | --- | --- | --- |
| **Multimodal Paper & Data Intake** | Misses vector-only PDF figures, scanned pages, merged-header `.xlsx`, or compressed `.drawio` XML; assumes wrong `domain` labels. | `intake.py` scores PDF pages by vector drawings + captions, auto-OCRs scanned pages via `tesseract`, extracts DOCX/PPTX `doc_media`, falls back to stdlib `.xlsx` zip-XML, and parses JSON-Schema contracts cleanly. | Legacy binary `.xls` (OLE2) and heavily degraded scans are flagged honestly (`unsupported_format` / low-OCR warning) rather than guessed. |
| **Semantic Bio-Visual Grammar & Topology** | Flat generic boxes, unoriented receptors parallel to bilayers, organelles protruding outside cytosol, double-negative sign inversions, prose-only legends. | 3-axis orthogonal grammar (10 polarities × 4 directness patterns × PTM/LOF/conflict overlays), perpendicular auto-oriented `dimer`/`channel`/`gpcr`/`y` motifs, panel/cytosol auto-clamping, obstacle-deflecting edges, and 1:1 `polarity_legend()`. | Scoped to 2D mechanistic schematics, rings, domain tracks, and quantitative insets — not atomic 3D structural surfaces. |
| **Quantitative & Chart Integrity** | Swapped chart axes, baseline control bars stamped `ns`, `NA` imputed as `0`, random Matplotlib clipPath IDs, or unquantified nodes tinted blue/red colliding with `log2FC`. | `plot_kit.py` enforces shared `RdBu_r` `vlim`, exact post-`tight_layout` axis headroom, vertical bar-label staggering, bilingual/all-`1.0` baseline detection, deterministic `svg.hashsalt`, and automated `_check_table_fidelity` cross-checks against `/input/` tables. | Custom multi-axis or survival plots fall back cleanly to native Matplotlib embedded via `svg_kit.embed_mpl()` (`svg.fonttype="none"`). |
| **Verifiable Audit & Visual Recheck Lock** | Uninspected overlaps/clipping, silent `<i>` drops in SVG/PDF, or destructive full-redraw "edits" destroying untouched IDs and styles. | Inline `data-*` SSOT + `<metadata id="bio-meta">` populate `content_map`, `design_decisions`, `uncertainty`, `human_confirmation_items`, `repair_delta`, `pdf_roundtrip` recall/MAD, CTM-masked `diff_source_proof`, read-only 0.05s PIL `--zoom-region`, and SHA-256 preview-change lock (`--preview-checked`). | Visual inspection requires multimodal image viewing (`read_image`); in text-only environments, `pixel_inspection_performed` stays honestly `false`. |

## Installation & Graceful Fallbacks

- **Default container skill root:** `/skills/weekly-skill` (or local checkout path when running outside Harbor).
- **Python:** 3.10+ (`python -B` recommended to avoid `.pyc` artifacts).
- **Recommended packages:** `lxml`, `Pillow`, `matplotlib`, `numpy`, `openpyxl`, `PyMuPDF` (`fitz`), `playwright`.
- **Automatic graceful degradation:**
  - `lxml` -> stdlib `xml.etree.ElementTree` (preserving SVG namespaces).
  - `openpyxl` -> `pandas` -> built-in stdlib `zipfile` + XML `.xlsx` parser (`stdlib_zip_xml`).
  - `fitz` -> `pdfplumber` -> `pypdf`/`PyPDF2` -> Poppler CLI (`pdftotext`, `pdftoppm`, `pdfinfo`).
  - Optional OCR: `pytesseract` + `tesseract` (`chi_sim+eng`).
  - Render cascade: `Playwright Chromium` -> `browser CLI (chrome/chromium/edge)` -> `Inkscape` -> `rsvg-convert` -> `CairoSVG` -> **Tier-6 honest `partial`** (never fabricates PNG/PDF parity when no rasterizer exists).
  - Fonts: Sans-serif stack with CJK fallbacks (`Noto Sans CJK SC`, `Source Han Sans SC`, `WenQuanYi Zen Hei`, `Microsoft YaHei`, `SimHei`).

```bash
pip install lxml pillow matplotlib numpy openpyxl pymupdf playwright
python -m playwright install chromium
```

## Runnable Self-Check (End-to-End Verification)

Run this 3-step self-check from the skill root to verify intake, inline `data-*` vector synthesis, audit, render, and atomic seal end-to-end:

```bash
mkdir -p /tmp/bio_check/in /tmp/bio_check/work /tmp/bio_check/out && printf "entity,log2FC\nKinase-A,2.10\nRegulator-N,NA\n" > /tmp/bio_check/in/quant.csv
python -B scripts/intake.py --input-dir /tmp/bio_check/in --out /tmp/bio_check/work/intake_summary.json
python -B -c "import pathlib,sys;sys.path.insert(0,'scripts');import svg_kit as sk;sc=sk.Scene(960,520,vlim=3.5,default_sr='quant.csv',case_id='SELF_CHECK');sc.header('Synthetic Self-Check','Kinase signaling');sc.comp('cy',24,76,912,350,'Cytosol',kind='cytosol');sc.node('k',280,240,140,52,'Kinase-A',kind='kinase',log2fc=2.10);sc.node('r',620,240,140,52,'Regulator-N',is_na=True);sc.edge('e1','k','r','activation',label='phosphorylates');sc.colorbar(24,452,200,12);sc.polarity_legend(260,458,cols=3);pathlib.Path('/tmp/bio_check/work/fig.svg').write_text(sc.to_svg(meta={'design_decisions':['Synthetic smoke test']}),'utf-8')" && python -B scripts/audit_export.py --mode checkpoint --svg /tmp/bio_check/work/fig.svg --intake /tmp/bio_check/work/intake_summary.json --work /tmp/bio_check/work --out-dir /tmp/bio_check/out
```

Then inspect `/tmp/bio_check/work/preview_inspect.png` and seal cleanly:

```bash
python -B scripts/audit_export.py --mode final --svg /tmp/bio_check/work/fig.svg --intake /tmp/bio_check/work/intake_summary.json --work /tmp/bio_check/work --out-dir /tmp/bio_check/out --preview-checked
```

Expected result: exit code `0`, `[SEALED]` + `[DONE_STOP_EDITING]`, and `/tmp/bio_check/out/` containing editable `fig.svg`, 300 DPI `fig.png`, 1-page vector `fig.pdf` (or honest `status: "partial"` on Tier-6 hosts), `edit_record.json`, and 7-key `result.json` with `defect_score: 0`.

## Quickstart & CLI Reference

```bash
# 1. Multimodal intake + key PDF page rendering
python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages

# 2. Build, audit & export checkpoint (+ preview_inspect.png + quadrant crops)
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --run-script work/build.py \
  --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output

# 3. Optional 0.05s read-only PIL detail zoom (zero re-render, zero attempt increment)
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --svg work/fig.svg \
  --intake work/intake_summary.json --out-dir /app/output --zoom-region 200,120,420,280

# 4. Seal after visual inspection of preview_inspect.png
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --svg work/fig.svg \
  --intake work/intake_summary.json --out-dir /app/output --preview-checked

# 5. Honest fail-closed output on missing/corrupt primary input
python -B /skills/weekly-skill/scripts/audit_export.py --mode blocked --intake work/intake_summary.json --out-dir /app/output
```

Key flags on `audit_export.py`: `--mode {checkpoint,fast,final,blocked}`, `--svg`, `--out-dir`, `--work`, `--run-script`, `--stem`, `--intake`, `--case-json`, `--case-id`, `--diff-source`, `--edit-log`, `--edited-drawio`, `--status {complete,partial,blocked}`, `--zoom-region x,y,w,h` (repeatable), `--preview-checked`, `--decision`, `--uncertainty`, `--confirm-item`, `--exception`.

## Supported Topologies & Formats

- **Topologies:** Multi-compartment signaling cascades (`pack_zone`), cyclic & cross-membrane metabolic rings (`ring_layout`, `split_ring_layout`), dual-state comparative cell synapses, multi-panel quantitative composites (`A/B/C/D`), domain-architecture tracks, and source-preserving `.svg` / `.drawio` edits. See [references/bio_visual_grammar.md](references/bio_visual_grammar.md), [references/chart_recipes.md](references/chart_recipes.md), and [examples/minimal_examples.md](examples/minimal_examples.md).
- **Inputs:** `.pdf`, `.md`, `.txt`, `.json`, `.yaml`, `.docx`, `.pptx`, `.csv`, `.tsv`, `.xlsx`, `.svg`, `.drawio`.
- **Outputs (`/app/output/`):** Editable `.svg` (+ `.drawio`), 300 DPI `.png`, 1-page vector `.pdf`, `edit_record.json`, and `result.json` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`).

## License

MIT License — `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`
