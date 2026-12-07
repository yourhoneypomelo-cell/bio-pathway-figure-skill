# Bio-Pathway Figure (`v8.0.2-lean-native`)

Clean-room, offline-safe Harbor Skill for creating and editing publication-grade 2D biological mechanism diagrams, metabolic cycles, signaling cascades, and source-bound quantitative charts from PDFs, tables (`.csv`/`.tsv`/`.xlsx`/`.xlsm`), DOCX/PPTX, SVGs, and `.drawio`. Emits editable `.svg`/`.drawio`, 300 DPI `.png`, 1-page `.pdf`, `edit_record.json`, and 7-key `result.json` — zero hardcoded pathway templates, zero network calls.

## Innovations & Boundaries (vs. Raw Prompting & Heavy DSLs)

| Pillar | Capability | Boundary / Value |
| --- | --- | --- |
| **Stateless Native Composition** | Pure stateless `svg_kit.py` primitives (`bilayer`, `mito` with IMM + cristae, `nucleus`, `golgi`, `er_mesh`, `dna_locus`, `receptor`, `node_box`, `dock_edge`, `edge_svg`, `cofactor_svg`, `polarity_legend`, `colorbar`) with zero opaque mutable scene DSL | Avoids raw-SVG XML boilerplate token blowups AND heavy-DSL black-box layout traps; every layer and coordinate stays transparent and directly editable |
| **Native Matplotlib Embedding** | Unrestricted native Matplotlib (`svg.fonttype="none"`, transparent figure patch, scoped CSS, CJK fallback stack via `embed_mpl()`) | Supports arbitrary publication charts (bar, diverging `log2FC`, line/time-course, scatter/volcano, heatmap, box/violin, survival) with zero rigid preset ceiling |
| **Inline SVG `data-*` SSOT** | `data-entity-id`, `data-edge-id`, `data-compartment-id`, `data-panel-letter/title`, `data-legend-group`, `data-source-ref`, `data-log2fc`, `<metadata id="bio-meta">` inside SVG | Eliminates manifest drift; downstream vector editors retain semantic provenance without sidecar files |
| **Hard-Blocker Audit + Visual Seal** | Real-DOM Playwright `getBoundingClientRect()` hard-blocker checks (XML validity, dangling refs, clipping, text overlap, min font, 1-page PDF) + advisory biological/table warnings + 2×2 zoom crops + `--zoom-region` + SVG-SHA256 `--preview-checked` lock (`ecap=3`) | Prevents rubber-stamped visual checks (`pixel_inspection_performed` mirrors true `--preview-checked`) without trapping runs in auto-repair loops |
| **Source-Preserving Edits** | `_svg_edit.py` mutates `.svg` (lxml) & `.drawio` (`mxCell`) in place with SHA-256 & element-preservation diffs | Preserves untouched styles, coordinates & IDs instead of redrawing existing figures |

## Files (`9`)

- `SKILL.md`, `README.md`, `GITHUB_URL.txt`: self-contained workflow, inline API card, architecture docs, public repository URL.
- `examples/minimal_examples.md`: synthetic input (`case.json` + workorder), stateless `svg_kit` + native Matplotlib script, lossless edit CLI, and illustrative `result.json` (`complete`/`partial`/`blocked`).
- `scripts/intake.py`: multimodal profiler (PDF `paper_index.md` + page PNGs + OCR fallback, CSV/XLSX/XLSM, DOCX/PPTX, SVG, `.drawio`, on-disk font & renderer probe).
- `scripts/svg_kit.py`: stateless biological SVG primitives, chemical/italic typography formatter, transparent-patch CSS-scoped `embed_mpl()`, and `wrap_svg()`.
- `scripts/{_svg_edit,_render_backends,audit_export}.py`: lossless XML/draw.io editor, 5-tier renderer (+ Tier-6 honest partial), real-DOM audit, zoom crops, and atomic 7-key exporter.

## Quickstart CLI

```bash
S=/skills/weekly-skill/scripts
# 1. Profile inputs & discover available fonts/renderers
python -B $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
# 2. Checkpoint render + DOM/PDF audit + 2x2 zoom crops (add --diff-source/--edit-log/--edited-drawio on edits)
python -B $S/audit_export.py --mode checkpoint --run-script work/build.py --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway
# 3. Inspect PREVIEW_PNG + ZOOM_CROPS, batch surgical edits if needed, then seal
python -B $S/audit_export.py --mode final --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway --preview-checked
# 4. Missing/corrupt primary input (BLOCKED_MISSING_INPUT) -> honest blocked contract
python -B $S/audit_export.py --mode blocked --out-dir /app/output --intake work/intake_summary.json
```

## Output Contract, Dependencies & Limitations

- **7-Key `result.json`**: `case_id`, `status` (`complete` | `partial` for supplementary gap/conflict/Tier-6 | `blocked` for missing primary input, no fabricated figure), `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`, plus `edit_record.json` and any runtime `case.json` extra keys.
- **Dependencies**: Python 3.10+ (`python -B`); optional packages degrade gracefully (`playwright`, `matplotlib`/`numpy`/`scipy`, `lxml`, `pymupdf`/`pypdf`, `openpyxl`, `Pillow`). Render fallback chain: `playwright -> browser_cli -> inkscape -> rsvg-convert -> cairosvg -> Tier-6`. Install `Noto Sans CJK SC` on Linux for CJK PDF text fidelity.
- **Limitations & Self-Check**: Strictly scoped to scientific figure authoring, provenance, editability, and export audits (never fabricates measurements or imputes `NA` as `0`; text-only hosts leave `pixel_inspection_performed: false`). Offline self-check: execute `examples/minimal_examples.md` and confirm exit `0`, `def=0`, `pages=1`, and valid 7-key `result.json`.

MIT License — `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`
