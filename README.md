# Bio-Pathway Figure Skill (`bio-pathway-figure`, v4.2)

Clean-room, modular Harbor Skill for constructing and surgically editing publication-grade **biological mechanism and signaling pathway diagrams** (`biological_mechanism_pathway`) with full source provenance, a hybrid `AutoPathway` + explicit `Canvas` multi-topology layout engine, instant metadata fast-sealing, automated geometric/topology/pixel/PDF auditing, and honest failure reporting.

## 1. Purpose, Scope & Negative Triggers
- **In Scope**:
  - Creating layered, editable vector SVG biological mechanism and pathway diagrams from primary papers (PDFs including embedded schematics and scanned pages), quantitative tables (`.csv`, `.tsv`, `.xlsx`), or structured notes (`.md`, `.docx`, `.pptx`, `.drawio`).
  - **Hybrid Multi-Topology Architecture**: Default zero-coordinate `AutoPathway` handles dense vertical transduction cascades and multi-cell TME synapses (including automatic 2-row 6-cell dual-state layouts) in `<= 120 LOC` with zero output truncation, while explicit 2D `Canvas` (`add_compartment`, `add_node`, `add_edge`, `embed_matplotlib_panel`, `save(svg, manifest)`) supports non-cascade topologies — metabolic cycles/rings, stacked wide A+B composites, developmental timelines, CRISPR/genetic circuits, protein domain architectures, and 2x2 A/B/C/D multi-panel figures — with the same automatic `manifest.json`, organelles, diverging color encoding, and `1.4×` publication markers.
  - Combining mechanistic pathways with editable quantitative sub-panels: vertically balanced native `right_barh_panel` using continuous diverging `RdBu_r` color encoding (with summary annotation block), multi-panel CSS-scoped `right_matplotlib` (`svg.fonttype='none'`), zero-centered diverging `log2FC` node fills with optimal WCAG text contrast (`max(cr_white, cr_dark)`), auto inline `log2FC`/`NA` values, unmasked diagonal `NA` hatching, and publication-clean titles/axes (no literal `RdBu_r` tokens or `snake_case` filenames rendered on canvas).
  - Source-preserving surgical edits on real third-party SVGs (Illustrator, Inkscape, BioRender, matplotlib) — both `@id`-addressed and id-less — preserving XML comments, CDATA `<style>`, third-party namespaces (`xmlns:inkscape`, `xlink`), affine `matrix(...)` transforms, and untouched elements with `@id` + structural tag/XPath conservation proof and edit-mode compartment-border clearance audit.
  - Exporting 300 DPI PNG + single-page vector PDF + 1-pass visual preview inspection + instant `<1s` metadata fast-seal (`~8–12` reqs typical) + `/app/output/edit_record.json` + zero-extra-root-key `/app/output/result.json`.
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
- **Disciplined LLM Context**: `SKILL.md` (`<= 7.5 KiB` / `7,680 B`) embeds a `<= 42`-line Inline API Quick-Card and strict `<= 2,500`-char Text-First stdout caps; agents never read `scripts/*.py`, while selectively consulting `references/bio_visual_grammar.md` or `references/practice_cookbook.md` only for rare species or non-cascade `Canvas` recipes.
- **Modular Offline Toolkit**:
  - `scripts/intake.py` + `scripts/_intake_parsers.py`: Multi-format triage, 7-mount `resources.yaml` scanner, multi-PDF smart page rendering (including high-text figure pages & 0-char scans with lazy `tesseract` OCR), `.csv`/`.tsv`/`.xlsx`/`.docx`/`.pptx`/`.drawio` extraction, dirty-SVG broken-ref detection, and font/renderer probes.
  - `scripts/bio_canvas.py` + `scripts/_auto_pathway.py` + `scripts/_svg_edit.py` + `references/palettes_and_motifs.json`:
    - `AutoPathway` (`_auto_pathway.py`): Zero-coordinate automatic layout for `vertical_cascade` and `multi_cell` TME (auto-paired synapses, 6-cell 2-row dual-state layouts), collision-free anti-collinear edge/badge routing, vertically balanced `right_barh_panel` with continuous diverging `RdBu_r` bars and summary block, and multi-panel `right_matplotlib`.
    - `Canvas` (`bio_canvas.py`): Explicit 2D Single-Source-of-Truth canvas for non-cascade topologies (cycles/rings, stacked wide A+B, timelines, CRISPR/genetic circuits, protein domains, 2x2 multi-panel composites) with 9 biological primitives, `1.4×` publication-scale 3-axis orthogonal markers, optimal WCAG text contrast (`max(cr_white, cr_dark)`), auto inline `log2FC`/`NA`, unmasked diagonal `NA` hatching, micro-layout helpers, and CSS-scoped `embed_matplotlib_panel`.
    - `_svg_edit.py`: `lxml`-first surgical SVG editor supporting both `@id`-based edits (`edit_text`, `set_attr`, `ensure_marker`, `set_edge_polarity`, `add_badge_near` with interior compartment clearance) and id-less third-party SVGs (`find_text_by_content`, `edit_text_by_content`, `recolor`, `add_node`, `add_edge`, `remove_element`, and structural tag/XPath `compute_diff_source_proof`).
  - `scripts/audit_export.py` + `scripts/_render_backends.py` + `scripts/_audit_checks.py`: Unified `--run-script` + `--mode checkpoint|fast|final|blocked` CLI with `--preview` / `--preview-checked` 1-pass visual verification, automatic `manifest`/`intake` persistence & `<1s` instant metadata seal on clean `--mode final --preview-checked` (typical end-to-end budget `~8–12` reqs), `--extra-json` / `--decision` contract hooks, atomic non-regressing promotion, 2D SAT OBB overlap/crossing + **19+3 biological/edit invariants**, legend-mask-subtracted color audit, on-disk font glyph + PDF roundtrip MAD parity, dual-render `--diff-source` proof, and equal-length `edit_probe`.

## 4. Quickstart CLI Invocation
Default `<SKILL_DIR>` in Harbor containers is `/skills/weekly-skill` (or Line 1 of `intake.py` if mounted elsewhere):
```text
# 1. One-shot intake (echoes SKILL_DIR & PYTHON_EXE)
python3 -B <SKILL_DIR>/scripts/intake.py /input /app/work

# 2a. Blocked fast-path (when primary inputs are corrupt/missing)
python3 -B <SKILL_DIR>/scripts/audit_export.py --mode blocked --work /app/work --out /app/output

# 2b. Create / Edit -> Checkpoint + Preview -> 1-Pass Visual Check -> Instant Seal or Fast Repair
python3 -B <SKILL_DIR>/scripts/audit_export.py --run-script /app/work/build_figure.py --mode checkpoint --work /app/work --out /app/output --svg /app/work/v1/fig.svg --manifest /app/work/v1/manifest.json --preview
# Inspect /app/work/preview_inspect.png ONCE via read_image (if available):
# - If clean (defect_score==0) -> auto-preserves manifest/intake & fast-seals in <1s (zero re-render):
python3 -B <SKILL_DIR>/scripts/audit_export.py --mode final --work /app/work --out /app/output --svg /app/work/v1/fig.svg --preview-checked
# - If 1-2 targeted fixes are needed (always pass --manifest on modified SVGs; <=3 tries):
python3 -B <SKILL_DIR>/scripts/audit_export.py --run-script /app/work/build_figure.py --mode fast --work /app/work --out /app/output --svg /app/work/v2/fig.svg --manifest /app/work/v2/manifest.json --preview-checked
```

## 5. Input / Output Contract
- Reads `/input/case.json` (supporting `list` and `dict` `output_contract`, `status` enums, custom contract fields via `--extra-json`, recorded design rationale via `--decision`, and `organizer_supplied_scope`), `/input/task.md`, `/input/artifacts/figure-workorder.json`, and primary files.
- Writes **exactly 5 final deliverables** to `/app/output/` (intermediate previews/roundtrip PNGs stay strictly in `/app/work/`): `<stem>.svg`, `<stem>.png` (300 DPI), `<stem>.pdf` (single-page vector), `edit_record.json`, and zero-extra-root-key `result.json` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`, plus any contract-declared custom fields).

## 6. Biological Visual Grammar Highlights
- **3-Axis Orthogonal Edges (`1.4×` Publication Markers)**: `polarity` (`activation`, `inhibition`, `catalysis`, `reversible`, `binding`, `recruitment`, `translocation` [always solid], `cleavage_degradation`, `unspecified` [plain headless line]) x `ptm` (`P`, `Ub`, `Ac`, `Me`, `SUMO`, `OH`, `Gly`, or site-specific e.g. `Ser79-P`) x `directness` (`direct`, `indirect`, `hypothetical`). Markers scale at `1.4×` (`markerUnits="userSpaceOnUse"`) with tangent pullback for crisp 180 mm journal legibility.
- **Typography, Contrast & Quantitative Encoding**: Latin-First, CJK-Fallback font stack; 6-species gene italicization/case rules; synonym deduplication; LOF red-cross annotation without polarity inversion; optimal WCAG foreground contrast (`max(cr_white, cr_dark)`) on zero-centered diverging `log2FC` fills; auto inline `log2FC`/`NA` values; unmasked diagonal `NA` hatching; continuous diverging `RdBu_r` Panel B bars; explicit on-canvas conflict footnotes/callouts; publication-clean titles/axes without raw colormap tokens or `snake_case` filenames.
- **Localization & Biochemical Fidelity (`v4.2`)**: `GPX4` catalysis targets `Lipid-OH` (never `Lipid-OOH`); secreted ECM enzymes (`MMP2`/`TIMP1`) sit in `extracellular`/`ecm` (genes in `nucleus`); irreversible ectonucleotidase hydrolysis (`ATP->AMP->Adenosine`); distinct KEAP1–NRF2 Cys-oxidation vs Cul3-ubiquitination labeling; soluble antibody drugs (`Anti-PD-1`) reside inside `cleft`/`extracellular`, inhibit surface receptors (never intracellular `SHP2`), and sever `PD-1:PD-L1` binding in blockade state; T-cell synapse schematics always wire `TCR-CD3 -> ZAP70`; edit-mode PTM/edge badges sit strictly inside compartments (`>= 8 px` from borders).

## 7. Known Limitations & Failure Handling
- Non-SVG legacy formats (`.drawio`, `.pptx`) are extracted structurally for faithful reconstruction rather than binary in-place rewriting.
- Very dense >40-node pathways should use multi-panel (`right_barh_panel` / multi-panel `right_matplotlib`), explicit 2D `Canvas` multi-panel layouts, or 2-row dual-state `multi_cell` layouts to uphold the 180 mm print-equivalent font floor (`>= 7.0 pt` primary, `>= 5.5 pt` secondary). See `references/failure_modes.md` for all 19 deterministic exception handlers.

## 8. Maintenance, Version & Honest Ecosystem Verification
- **Version**: `4.2.0` (Clean-Room Original Architecture, MIT License).
- **v4.2 Updates**: Hybrid `AutoPathway` + explicit `Canvas` multi-topology guidance & cookbook, automatic `manifest`/`intake` persistence with `<1s` instant metadata seal (`~8–12` reqs), optimal WCAG text contrast (`max(cr_white, cr_dark)`), auto inline `log2FC`/`NA`, unmasked diagonal `NA` hatching, `1.4×` publication markers, continuous `RdBu_r` Panel B encoding, and 19+3 biological/edit invariants (`GPX4 -> Lipid-OH`, soluble mAb -> surface receptor not `SHP2`, `TCR-CD3 -> ZAP70`).
- **Honest Local Paired A/B Ablation Note** *(synthetic local offline harness only — NOT official competition scores)*:
  - In controlled paired A/B testing under a locked offline LLM (`16,384`-token output cap, `64` max requests, isolated sandbox, stateless SHA-256-committed blind visual critics across 6 synthetic multi-modal/quantitative/dirty-SVG/bilingual/blocked/TME stress tasks), unassisted baseline runs (**Arm A**, without `bio_canvas` or the skill workflow) hit output-token truncation on dense from-scratch pathway creation tasks (`0/10` dense create passes; `1/3` dirty-SVG edit passes; unweighted 6-case mean `27.10/100`).
  - Adding the skill + `bio_canvas` toolkit (**Arm B**, pre-v4.2 baseline audit) eliminated output-token truncation (`0` truncations, `0` honesty violations), raised core pass rate to `12/12` (unweighted 6-case mean `94.49/100`, `+67.39` vs Arm A; blind visual `13/13` pair wins, `+18.15/40` mean visual delta; core mean `18.17` requests / `186.3s` wall time), confirming the primary ablation value of decoupled programmatic SVG generation (`bio_canvas`) + structured audit. That same audit honestly flagged `6` blind-critic P0 visual/biological defects (including `GPX4` target polarity, soluble mAb-to-`SHP2` routing, and omitted `TCR-CD3 -> ZAP70`) plus multi-turn sealing overhead — all directly targeted by `v4.2`.
- **Unit & Integration Verification**: Validated locally via non-mocked Playwright Chromium, PyMuPDF, Tesseract OCR, id-less third-party SVG surgical edit suites, and multi-tier fault-injection unit tests (`tests/`).
