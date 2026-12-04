# Bio-Pathway Figure Skill (`bio-pathway-figure`, v4.0)

Clean-room, modular Harbor Skill for constructing and surgically editing publication-grade **biological mechanism and signaling pathway diagrams** (`biological_mechanism_pathway`) with full source provenance, zero-coordinate automatic pathway layout, automated geometric/topology/pixel/PDF auditing, and honest failure reporting.

## 1. Purpose, Scope & Negative Triggers
- **In Scope**:
  - Creating layered, editable vector SVG biological mechanism and pathway diagrams from primary papers (PDFs including embedded schematics and scanned pages), quantitative tables (`.csv`, `.tsv`, `.xlsx`), or structured notes (`.md`, `.docx`, `.pptx`, `.drawio`).
  - Zero-coordinate layout via `AutoPathway` (`vertical_cascade` and `multi_cell` TME including automatic 2-row 6-cell dual-state layouts), plus lower-level `Canvas` for custom or cyclic topologies.
  - Combining mechanistic pathways with editable quantitative sub-panels: native `right_barh_panel`, multi-panel CSS-scoped `right_matplotlib` (`svg.fonttype='none'`), and zero-centered `log2FC` diverging `RdBu_r` + `NA` hatching.
  - Source-preserving surgical edits on real third-party SVGs (Illustrator, Inkscape, BioRender, matplotlib) — both `@id`-addressed and id-less — preserving XML comments, CDATA `<style>`, third-party namespaces (`xmlns:inkscape`, `xlink`), affine `matrix(...)` transforms, and untouched elements with `@id` + structural tag/XPath conservation proof.
  - Exporting 300 DPI PNG + single-page vector PDF + 1-pass visual preview inspection + `/app/output/edit_record.json` + zero-extra-root-key `/app/output/result.json`.
- **Negative Triggers (Out of Scope)**:
  - Does NOT perform statistical hypothesis testing, differential expression reanalysis, experimental protocol design, or journal manuscript typesetting.
  - Never fabricates missing biological mechanisms or quantitative data when primary inputs are unreadable or missing.

## 2. Environment Dependencies, 5-Tier Rendering & Linux CJK Fonts
- **Core Runtime**: Python 3.10+ standard library (`python3 -B` / `python -B`, UTF-8, offline — zero network calls).
- **Optional Acceleration Packages** (pure-stdlib fallbacks included for `.xlsx`, `.docx`, `.pptx`, `.drawio`, YAML, PNG headers): `lxml`, `PyMuPDF` (`fitz`), `Pillow`, `numpy`, `openpyxl`, `matplotlib`, `tesseract`.
- **True 5-Tier SVG -> PNG/PDF Rendering Chain** (process-group isolated with hard timeouts; never fakes PDF via broken raster/reportlab hacks):
  1. **Tier 1**: Playwright Chromium (single-browser multi-page reuse, `--no-sandbox`, `@page` CSS, 300 DPI `pHYs`, full DOM CTM geometry extraction).
  2. **Tier 2**: System Chromium / Chrome / Edge CLI (headless screenshot + `--print-to-pdf`).
  3. **Tier 3**: Inkscape CLI (`--export-type=png --export-dpi=300` and `--export-type=pdf` only).
  4. **Tier 4**: `rsvg-convert` (`-f png` / `-f pdf`).
  5. **Tier 5**: `cairosvg`.
  6. **Tier 6 (Honest Partial)**: Preserves valid editable SVG, reports `status: "partial"` with exact backend diagnostics, and refuses to fabricate broken PNG/PDF.
- **Linux CJK Font Coverage**: `palettes_and_motifs.json`, `bio_canvas.py`, `_svg_edit.py`, and recommended `matplotlib` configs ship a unified Latin-First, CJK-Fallback font stack (`Arial`, `Helvetica`, `Liberation Sans`, `DejaVu Sans`, `Noto Sans CJK SC`, `Source Han Sans SC`, `WenQuanYi Micro Hei`, `WenQuanYi Zen Hei`, `Noto Sans CJK JP`, `Noto Sans SC`, `Droid Sans Fallback`, `Microsoft YaHei`, `SimHei`) so mixed Latin+Chinese labels render cleanly with zero tofu across Linux Harbor containers and Windows.

## 3. Architecture Overview (3 Entrypoints, Decoupled Context vs Backend)
- **Disciplined LLM Context**: `SKILL.md` (`<= 7.5 KiB` / `7,680 B`) embeds a `<= 42`-line Inline API Quick-Card and strict `<= 2,500`-char Text-First stdout caps; agents never read `scripts/*.py`, while selectively consulting `references/bio_visual_grammar.md` or `references/practice_cookbook.md` only for uncommon species or chart idioms.
- **Modular Offline Toolkit**:
  - `scripts/intake.py` + `scripts/_intake_parsers.py`: Multi-format triage, 7-mount `resources.yaml` scanner, multi-PDF smart page rendering (including high-text figure pages & 0-char scans with lazy `tesseract` OCR), `.csv`/`.tsv`/`.xlsx`/`.docx`/`.pptx`/`.drawio` extraction, dirty-SVG broken-ref detection, and font/renderer probes.
  - `scripts/bio_canvas.py` + `scripts/_auto_pathway.py` + `scripts/_svg_edit.py` + `references/palettes_and_motifs.json`:
    - `AutoPathway` (`_auto_pathway.py`): Zero-coordinate automatic layout for `vertical_cascade` and `multi_cell` TME (auto-paired synapses, 6-cell 2-row dual-state layouts), collision-free edge/badge routing, `right_barh_panel`, and multi-panel `right_matplotlib`.
    - `Canvas` (`bio_canvas.py`): Lower-level Single-Source-of-Truth canvas with 9 biological primitives, 3-axis orthogonal edges, micro-layout helpers, and CSS-scoped `embed_matplotlib_panel` for custom/cyclic topologies.
    - `_svg_edit.py`: `lxml`-first surgical SVG editor supporting both `@id`-based edits (`edit_text`, `set_attr`, `ensure_marker`, `set_edge_polarity`, `add_badge_near`) and id-less third-party SVGs (`find_text_by_content`, `edit_text_by_content`, `recolor`, `add_node`, `add_edge`, `remove_element`, and structural tag/XPath `compute_diff_source_proof`).
  - `scripts/audit_export.py` + `scripts/_render_backends.py` + `scripts/_audit_checks.py`: Unified `--run-script` + `--mode checkpoint|fast|final|blocked` CLI with `--preview` / `--preview-checked` 1-pass visual verification, `--extra-json` / `--decision` contract hooks, atomic non-regressing promotion, 2D SAT OBB overlap/crossing + biological topology integrity checks, legend-mask-subtracted color audit, on-disk font glyph + PDF roundtrip MAD parity, dual-render `--diff-source` proof, and equal-length `edit_probe`.

## 4. Quickstart CLI Invocation
Default `<SKILL_DIR>` in Harbor containers is `/skills/weekly-skill` (or Line 1 of `intake.py` if mounted elsewhere):
```text
# 1. One-shot intake (echoes SKILL_DIR & PYTHON_EXE)
python3 -B <SKILL_DIR>/scripts/intake.py /input /app/work

# 2a. Blocked fast-path (when primary inputs are corrupt/missing)
python3 -B <SKILL_DIR>/scripts/audit_export.py --mode blocked --work /app/work --out /app/output

# 2b. Create / Edit -> Chained Checkpoint + Preview -> 1-Pass Visual Check -> Fast Repair / Final Seal
python3 -B <SKILL_DIR>/scripts/audit_export.py --run-script /app/work/build_figure.py --mode checkpoint --work /app/work --out /app/output --svg /app/work/v1/fig.svg --preview
# Inspect /app/work/preview_inspect.png ONCE via read_image (if available):
# - If clean & defects=0:
python3 -B <SKILL_DIR>/scripts/audit_export.py --mode final --work /app/work --out /app/output --svg /app/work/v1/fig.svg --preview-checked
# - If 1-2 targeted fixes are needed (up to 3 attempts):
python3 -B <SKILL_DIR>/scripts/audit_export.py --run-script /app/work/build_figure.py --mode fast --work /app/work --out /app/output --svg /app/work/v2/fig.svg --preview-checked
```

## 5. Input / Output Contract
- Reads `/input/case.json` (supporting `list` and `dict` `output_contract`, `status` enums, custom contract fields via `--extra-json`, recorded design rationale via `--decision`, and `organizer_supplied_scope`), `/input/task.md`, `/input/artifacts/figure-workorder.json`, and primary files.
- Writes **exactly 5 final deliverables** to `/app/output/` (intermediate previews/roundtrip PNGs stay strictly in `/app/work/`): `<stem>.svg`, `<stem>.png` (300 DPI), `<stem>.pdf` (single-page vector), `edit_record.json`, and zero-extra-root-key `result.json` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`, plus any contract-declared custom fields).

## 6. Biological Visual Grammar Highlights
- **3-Axis Orthogonal Edges**: `polarity` (`activation`, `inhibition`, `catalysis`, `reversible`, `binding`, `recruitment`, `translocation` [always solid], `cleavage_degradation`, `unspecified`) x `ptm` (`P`, `Ub`, `Ac`, `Me`, `SUMO`, `OH`, `Gly`, or site-specific e.g. `Ser79-P`) x `directness` (`direct`, `indirect`, `hypothetical`).
- **Typography & Encoding**: Latin-First, CJK-Fallback font stack; 6-species gene italicization/case rules; synonym deduplication; LOF red-cross annotation without polarity inversion; `RdBu_r` + `NA` hatch visual encoding mutex.

## 7. Known Limitations & Failure Handling
- Non-SVG legacy formats (`.drawio`, `.pptx`) are extracted structurally for faithful reconstruction rather than binary in-place rewriting.
- Very dense >40-node pathways should use multi-panel (`right_barh_panel` / multi-panel `right_matplotlib`) or 2-row dual-state `multi_cell` layouts to uphold the 180 mm print-equivalent font floor (`>= 7.0 pt` primary, `>= 5.5 pt` secondary). See `references/failure_modes.md` for all 10 deterministic exception handlers.

## 8. Maintenance & Version
- **Version**: `4.0.0` (Clean-Room Original Architecture, MIT License).
- **Verification**: Validated via non-mocked Playwright Chromium, PyMuPDF, Tesseract OCR, id-less third-party SVG surgical edit suites, and multi-tier fault-injection unit tests (`tests/`).
