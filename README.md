# Bio-Pathway Figure (`v7.3.1-fast-ecosystem`)

Clean-room, offline-safe Harbor Skill for creating and editing publication-grade 2D biological mechanism diagrams, metabolic cycles, signaling cascades, and source-bound charts from PDFs, tables (`.csv`/`.tsv`/`.xlsx`/`.xlsm`), DOCX/PPTX, SVGs, and `.drawio`. Emits editable `.svg`/`.drawio`, 300 DPI `.png`, 1-page `.pdf`, `edit_record.json`, and 7-key `result.json` — zero hardcoded pathway templates, zero network calls.

## Innovations & Boundaries (vs. Generic Drawing / Static Templates)

| Pillar | Capability | Boundary / Value |
| --- | --- | --- |
| **Inline SVG `data-*` SSOT** | `data-entity-id`, `data-edge-id`, `data-compartment-id`, `data-panel-letter/title`, `data-legend-group`, `data-source-ref`, `data-log2fc`, `<metadata id="bio-meta">` inside SVG | Eliminates manifest drift; vector editors keep provenance without sidecar files |
| **8-Layer `Scene` Grammar** | Fixed z-order (`compartments->membranes->dna->edges->nodes->edge_labels->annotations->legend`), obstacle-aware `dock_edge()`, perpendicular `receptor()`, rounded-organelle inset (`mito()`/`nucleus()`), `dna_locus()` clamp, midpoint `catalysis`, `cofactor()` arcs | Prevents text overlap, parallel receptors, organelle overflows & coordinate loops while preserving freeform layout |
| **Real-DOM + Visual Seal** | Playwright `getBoundingClientRect()` occlusion/overflow/crossing/organelle/table/PDF audit, 2×2 zoom crops, `--zoom-region`, SVG-SHA256 visual re-inspection seal lock | `pixel_inspection_performed` reflects true `--preview-checked` inspection (never `bool(png_size)`) |
| **Source-Preserving Edits** | `_svg_edit.py` mutates `.svg` (lxml) & `.drawio` (`mxCell`) in place with SHA-256 & preservation diffs | Preserves untouched styles, coordinates & IDs instead of redrawing |
| **Chart Suite + Escape** | `plot_kit.py` (6 colorblind-safe Matplotlib recipes) + `sk.embed_mpl()` (`svg.fonttype="none"`, scoped CSS, CJK stack) | Covers standard plots plus arbitrary paper charts (line/scatter/dot/survival) |

## Files (`12`)

- `SKILL.md`, `README.md`, `GITHUB_URL.txt`: contract, workflow, inline API card, docs, repo URL.
- `references/{bio_visual_grammar,chart_recipes}.md`, `examples/minimal_examples.md`: 3-axis bio grammar, `plot_kit`/`embed_mpl` recipes, synthetic input + code + illustrative `result.json` (`complete`/`partial`/`blocked`).
- `scripts/intake.py`: multimodal profiler (PDF `paper_index.md` + page PNGs + OCR, CSV/XLSX/XLSM, DOCX/PPTX, SVG, `.drawio`, font/renderer probe).
- `scripts/{svg_kit,plot_kit}.py`: `Scene`, organic motifs, chemical/italic formatter, CSS-scoped `embed_mpl`, and vector Matplotlib charts.
- `scripts/{_svg_edit,_render_backends,audit_export}.py`: lossless XML/draw.io editor, 5-tier render (+ Tier-6), `JS_DOM` audit, zoom crops, atomic exporter.

## Quickstart CLI

```bash
S=/skills/weekly-skill/scripts
# 1. Profile inputs & discover fonts/renderers
python -B $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
# 2. Checkpoint render + DOM/bio/PDF audit + 2x2 zoom crops (use --diff-source/--edit-log/--edited-drawio on edits)
python -B $S/audit_export.py --mode checkpoint --run-script work/build.py --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway
# 3. Inspect PREVIEW_PNG + ZOOM_CROPS, patch if needed, then seal
python -B $S/audit_export.py --mode final --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway --preview-checked
# 4. Missing/corrupt primary input (BLOCKED_MISSING_INPUT) -> honest blocked contract
python -B $S/audit_export.py --mode blocked --out-dir /app/output --intake work/intake_summary.json
```

## Output Contract, Dependencies & Limitations

- **7-Key `result.json`**: `case_id`, `status` (`complete`|`partial` for gap/conflict/Tier-6|`blocked` for missing primary input, no fake fig), `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`, plus `edit_record.json` & runtime `case.json` keys.
- **Dependencies**: Python 3.10+ (`python -B`); optional packages degrade gracefully (`playwright`, `matplotlib`/`numpy`/`scipy`, `lxml`, `pymupdf`/`pypdf`, `openpyxl`, `Pillow`). Render order: `playwright->browser_cli->inkscape->rsvg-convert->cairosvg->Tier-6`. Install `Noto Sans CJK SC` on Linux for CJK PDFs.
- **Limitations & Self-Check**: Scoped to scientific figure expression, layout, provenance, editability & export checks (never invents data or imputes `NA` as `0`; text-only hosts keep `pixel_inspection_performed: false`). Offline check: run `examples/minimal_examples.md` and confirm exit `0`, `def=0`, `pages=1`, 7-key `result.json`.

MIT License — `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`
