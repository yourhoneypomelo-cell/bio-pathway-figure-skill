# Bio-Pathway Figure Skill (`bio-pathway-figure`, v2.0)

Clean-room, modular Harbor Skill for generating and surgically editing publication-grade **biological mechanism and signaling pathway diagrams** (`biological_mechanism_pathway`) with full source provenance, automated geometric/pixel/PDF auditing, and honest failure reporting.

## 1. Purpose, Scope & Negative Triggers
- **In Scope**:
  - Creating layered, editable vector SVG biological mechanism and pathway diagrams from primary papers (PDFs including embedded schematics and scanned pages), quantitative tables (`.csv`, `.tsv`, `.xlsx`), or structured notes (`.md`, `.docx`, `.pptx`, `.drawio`).
  - Combining mechanistic pathways with editable quantitative sub-panels (e.g., `log2FC` diverging `RdBu_r` + `NA` hatching, CSS-scoped `matplotlib` `svg.fonttype='none'` embedded panels).
  - Source-preserving surgical edits on dirty third-party SVGs (preserving XML comments, CDATA `<style>`, `xmlns:inkscape`/`xlink`, affine `matrix(...)` transforms, and untouched elements).
  - Exporting 300 DPI PNG + single-page vector PDF + pixel inspection + `/app/output/edit_record.json` + zero-extra-root-key `/app/output/result.json`.
- **Negative Triggers (Out of Scope)**:
  - Does NOT perform statistical hypothesis testing, differential expression reanalysis, experimental protocol design, or journal manuscript typesetting.
  - Never fabricates missing biological mechanisms or quantitative data when primary inputs are unreadable or missing.

## 2. Environment Dependencies & 5-Tier Degradation Matrix
- **Core Runtime**: Python 3.10+ standard library (`python -B`, UTF-8, offline — zero network calls).
- **Optional Acceleration Packages** (pure-stdlib fallbacks included for `.xlsx`, `.docx`, `.pptx`, `.drawio`, YAML, PNG headers): `lxml`, `PyMuPDF` (`fitz`), `Pillow`, `numpy`, `openpyxl`, `matplotlib`, `tesseract`.
- **True 5-Tier SVG -> PNG/PDF Rendering Chain** (35s process-group hard timeout; never fakes PDF via broken raster/reportlab hacks):
  1. **Tier 1**: Playwright Chromium (single-browser multi-page reuse, `--no-sandbox`, `@page` CSS, 300 DPI `pHYs`, full DOM CTM geometry audit).
  2. **Tier 2**: System Chromium / Chrome / Edge CLI.
  3. **Tier 3**: Inkscape CLI (`--export-type=png/pdf`).
  4. **Tier 4**: `rsvg-convert`.
  5. **Tier 5**: `cairosvg`.
  6. **Tier 6 (Honest Partial)**: Preserves valid editable SVG, reports `status: "partial"` with exact backend diagnostics, and refuses to fabricate broken PNG/PDF.

## 3. Architecture Overview (3 Entrypoints, Decoupled Context vs Backend)
- **Ultra-Lean LLM Context**: `SKILL.md` (`<= 7.5 KB`) embeds a `<= 42`-line API Quick-Card and strict `<= 2,500`-char Text-First stdout caps so Agents never open backend source code or exhaust the 16,384-token response cap.
- **Modular Offline Toolkit**:
  - `scripts/intake.py`: Multi-format triage, 7-mount `resources.yaml` scanner, multi-PDF smart page rendering (including high-text figure pages & 0-char scans with lazy `tesseract` OCR), table profiling, dirty-SVG broken-ref detection, Latin-First/CJK font & renderer probes.
  - `scripts/bio_canvas.py` + `scripts/_svg_edit.py` + `references/palettes_and_motifs.json`: Single-Source-of-Truth `Canvas.save(svg, manifest)`, 9 biological primitives, 3-axis orthogonal edges, opt-in micro-layout (`grid_pos`, `distribute_row`, `auto_wrap_box`, obstacle-avoiding `add_edge`), CSS-scoped `embed_matplotlib_panel`, and `lxml`-first surgical SVG edit helpers.
  - `scripts/audit_export.py` + `scripts/_render_backends.py` + `scripts/_audit_checks.py`: Unified `--mode checkpoint|fast|final|blocked` CLI with atomic non-regressing promotion, 2D SAT OBB overlap/crossing checks, legend-mask-subtracted color checks, on-disk font glyph + PDF roundtrip MAD parity, dual-render `getBoundingClientRect()` `--diff-source` proof, and equal-length `edit_probe`.

## 4. Quickstart CLI Invocation
```text
# 1. One-shot intake (echoes SKILL_DIR & PYTHON_EXE)
python -B <SKILL_DIR>/scripts/intake.py /input /app/work

# 2a. Blocked fast-path (when primary inputs are corrupt/missing)
python -B <SKILL_DIR>/scripts/audit_export.py --mode blocked --work /app/work --out /app/output

# 2b. Create / Edit -> Early checkpoint (Call <= 8) -> Fast repair -> Final lock
python -B /app/work/build_figure.py
python -B <SKILL_DIR>/scripts/audit_export.py --mode checkpoint --work /app/work --out /app/output --svg /app/work/cand_v1/figure.svg --preview
python -B <SKILL_DIR>/scripts/audit_export.py --mode final --work /app/work --out /app/output --svg /app/work/cand_v2/figure.svg
```

## 5. Input / Output Contract
- Reads `/input/case.json` (supporting both `list` and `dict` `output_contract`, `status` enums, and `organizer_supplied_scope`), `/input/task.md`, `/input/artifacts/figure-workorder.json`, and primary files.
- Writes **exactly 5 final deliverables** to `/app/output/` (intermediate previews/roundtrip PNGs stay strictly in `/app/work/`): `<stem>.svg`, `<stem>.png` (300 DPI), `<stem>.pdf` (single-page vector), `edit_record.json`, and zero-extra-root-key `result.json` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`).

## 6. Biological Visual Grammar Highlights
- **3-Axis Orthogonal Edges**: `polarity` (`activation`, `inhibition`, `catalysis`, `reversible`, `binding`, `recruitment`, `translocation` [always solid], `cleavage_degradation`, `unspecified`) × `ptm` (`P`, `Ub`, `Ac`, `Me`, `SUMO`, `OH`, `Gly`) × `directness` (`direct`, `indirect`, `hypothetical`).
- **Typography & Encoding**: Latin-First, CJK-Fallback font stack; 6-species gene italicization/case rules; synonym deduplication; LOF red-cross annotation without polarity inversion; `RdBu_r` + `NA` hatch visual encoding mutex.

## 7. Known Limitations & Failure Handling
- Non-SVG legacy formats (`.drawio`, `.pptx`) are extracted structurally for faithful reconstruction rather than binary in-place rewriting.
- Very dense >40-node pathways should be partitioned into multi-panel or dual-state layouts (`add_panel_frame`) to uphold the 180 mm print-equivalent font floor (`>= 7.0 pt` primary, `>= 5.5 pt` secondary). See `references/failure_modes.md` for all 10 deterministic exception handlers.

## 8. Maintenance & Version
- **Version**: `2.0.0` (Clean-Room Original Architecture, MIT License).
- **Verification**: Validated via non-mocked Playwright Chromium, PyMuPDF, Tesseract OCR, and multi-tier fault-injection unit suites (`eval_harness` & `tests/`).

<!-- calibration-anchor: v3.3-variance-check-online4 -->
