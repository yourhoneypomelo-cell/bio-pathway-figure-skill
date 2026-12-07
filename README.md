# `bio-pathway-figure` (`v10.4-fast-craft`)

Clean-room Harbor Skill for creating and surgically editing publication-grade biological mechanism diagrams, signaling/metabolic pathway figures, and source-grounded quantitative multi-panel figures (`challenge-83d4f050`).

## Design Philosophy & Innovation Boundaries

`v10.4-fast-craft` replaces opaque constraint-solver layout DSLs with transparent pure-math slot/ring helpers and zero-lock-in Matplotlib starters across **4 clean PEP-8 Python modules (`~180 KB` total, `8` files)**:

1. **Bespoke Composition + Thin `Fig` Registry (`svg_defs.py`):** Preserves caller coordinates verbatim (zero opaque solver) while providing transparent slot calculators (`grid_slots`, `row_xs`, `col_ys`, `ring_layout`), publication vector motifs (`comp`, `mito`, `nucleus`, `dna`, `bilayer` with `id="membrane-*"`, auto-fit `node`, auto-perpendicular haloed `receptor`, ID-docked obstacle-detour `edge` with color-matched markers & reaction-midpoint `catalysis`, `cofactor`, `domain_bar`), zero-lock-in Matplotlib starters (`bar_panel`, `grouped_bar_panel`, `line_scatter_panel` returning `(fig, ax)` with deterministic `svg.hashsalt` and outside-whisker labels), and deferred CJK-aware `colorbar`/`legend`, freely mixable with raw SVG via `add()`/`register()`.
2. **Automatic XML, Font & Legend Hygiene (`wrap_svg` + `legend_svg`):** Deduplicates `<defs>` and body XML `id`s, repairs zero-size `<g data-halo="1">` rects (self-closing and paired), strips raw HTML from `data-label`, enforces readable `>=10.5px` typography and Linux/CJK font stacks (`Noto Sans CJK SC`, `Source Han Sans SC`, `WenQuanYi Zen Hei`), maps signed `log2FC` onto WCAG-checked `RdBu_r`, and shares one canonical polarity table between `Fig.edge()` and `Fig.legend()` (including filled diamond `mk-bind` matching `.drawio` `endArrow=diamond`).
3. **Inline `data-*` SSOT + Rich Verifiable `result.json`:** Entities, edges, compartments, legends, species, aliases, PTMs, conflicts, and `<metadata id="bio-meta">` live inside editable SVG XML (`svg.fonttype='none'`) in semantic `<g id="layer-...">` layers and automatically populate `editable_source` (`path/format/version/sha256/bytes/canvas_px/font_stack`), `export_artifact` (`render_tier/png/pdf` metadata), `content_map` (`source_refs/legend_items/data_mapping/conflict_notes/uncertainty`), and `compliance_checks` (`topology/defs_hygiene/min_font_pt/pdf_roundtrip/edit_probe/diff_source_proof`).
4. **Lossless Edits & Convergent 5-Tier Export (`_svg_edit.py`, `export_audit.py`):** Surgically edits `.svg` and `.drawio` files in place with element-level diff proof (`edit_record.json`), renders via a 5-tier cascade (Playwright Chromium + exact segment-box DOM audit -> system Chromium/Edge -> `rsvg-convert` -> `inkscape` -> `cairosvg` -> honest Tier-6 `partial`), verifies Linux CJK font coverage, 1-page PDF text round-trip, and non-destructive `edit_probe`, provides 0.05s read-only PIL `--zoom-region`, and enforces `CK<=3` / `540s` convergence sealing so runs finish fast under budget.

## Repository Layout

| Path | Role |
| --- | --- |
| `SKILL.md` | Self-contained Skill instructions, biological visual grammar, anti-16K 2-file workflow, 1-pass scientific/visual gate, and inline API card |
| `scripts/intake.py` | Multi-format intake profiler (PDF index + caption-prioritized page rendering, CSV/TSV/XLSX/XLSM/legacy `.xls`, DOCX/PPTX media, `.svg`/`.drawio`, fast `ENV=` probe, missing-input blocking) |
| `scripts/svg_defs.py` | Biological motif builders, transparent slot/ring helpers, zero-lock-in Matplotlib starters, thin `Fig` layer/edge registry, and `wrap_svg()` XML hygiene |
| `scripts/_svg_edit.py` | Lossless `.svg` and `.drawio` surgical editor with element-level diff recording |
| `scripts/export_audit.py` | 5-tier renderer, `.drawio`-to-SVG converter, segment-box DOM/XML/Linux-CJK/PDF/editability auditor, convergent auto-sealer, and atomic 7-key contract exporter |
| `examples/minimal_examples.md` | Minimal synthetic Create+Chart, Source-Preserving Edit, Partial Conflict, and Blocked CLI examples with illustrative `result.json` |
| `GITHUB_URL.txt` | Public repository URL |

## Quickstart CLI

```bash
S=/skills/weekly-skill/scripts

# 1. Profile all inputs and render key PDF pages
python -B "$S/intake.py" --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages

# 2. Render checkpoint preview, run DOM/PDF/XML audit, and stage deliverables
python -B "$S/export_audit.py" --mode checkpoint --run-script work/build.py \
  --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway

# 3. Optional instant PIL detail zoom for dense regions (0.05s, omit --run-script)
python -B "$S/export_audit.py" --mode checkpoint --svg work/pathway.svg \
  --out-dir /app/output --stem pathway --zoom-region 0,0,700,500

# 4. Seal final verified deliverables after inspecting preview pixels
python -B "$S/export_audit.py" --mode final --svg work/pathway.svg \
  --intake work/intake_summary.json --out-dir /app/output --stem pathway --preview-checked
```

## Runtime Dependencies & Limitations
- **Python 3.10+ stdlib** plus standard scientific packages (`lxml`, `matplotlib`, `numpy`, `Pillow`, `pymupdf`/`pypdf`/`pdfplumber`, `openpyxl`, `playwright`).
- **5-Tier Render Fallback:** Falls back gracefully if Chromium is unavailable; if all raster backends are absent, emits valid editable SVG and records honest `status="partial"` (`RENDER_TIER6_HONEST_PARTIAL`).
- **Limitations:** Does not perform statistical re-analysis or fabricate missing experimental replicates/values; unresolved source contradictions are flagged honestly with `status="partial"` (`DATA_CONFLICT_DISCLOSED`) and missing primary inputs halt cleanly with `status="blocked"`.
