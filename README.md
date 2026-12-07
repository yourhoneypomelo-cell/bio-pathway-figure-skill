# `bio-pathway-figure` (`v9.5-ultra-lean`)

Clean-room Harbor Skill for creating and surgically editing publication-grade biological mechanism diagrams, signaling/metabolic pathway figures, and source-grounded quantitative multi-panel figures (`challenge-83d4f050`).

## Design Philosophy & Innovation Boundaries

Rather than forcing diverse biological topologies through a monolithic layout DSL that degrades unseen real-paper figures, `v9.5-ultra-lean` separates concerns cleanly across **4 lightweight Python modules (`~70 KB` total)**:

1. **Bespoke Biological Composition (Native Agent + `svg_defs.py`):** Gives the agent complete spatial and aesthetic freedom to compose *Nature Reviews / Cell*-style subcellular architecture, dual-bilayer synapses, metabolic rings, and native Matplotlib panels, while supplying deterministic SVG boilerplate (`<defs>` markers, pure-vector phospholipid bilayers, zero-centered `RdBu_r` WCAG contrast mapping, Unicode/chemical `<tspan>` formatting, box/hex edge docking, and CJK-safe Matplotlib/SVG embedding).
2. **Inline `data-*` Single-Source-of-Truth Provenance:** Entities, edges, compartments, legends, species, aliases, and `<metadata id="bio-meta">` live directly inside the editable SVG XML so downstream reviewers can inspect, edit any label in Inkscape/Illustrator, and re-export without external manifest drift.
3. **Lossless Source-Preserving Edits (`_svg_edit.py`):** Edits existing third-party `.svg` and `.drawio` files in place while preserving untouched geometry and generating structured element-level diffs (`edit_record.json`), plus pure-vector `.drawio` SVG rendering with automatic outward detour routing for same-side inhibitory edges.
4. **Non-Locking Verification & 5-Tier Export (`export_audit.py`):** Runs a 5-tier rendering cascade (Playwright Chromium with DOM bounding-box audit -> system Chromium/Edge -> `rsvg-convert` -> `inkscape` -> `cairosvg` -> honest Tier-6 `partial`), 1-page PDF font/text round-trip check, non-destructive SVG editability round-trip probe (`edit_probe`), 0.05s read-only PIL `--zoom-region` detail inspection, and atomic 7-key `/app/output/result.json` export.

## Repository Layout

| Path | Role |
| --- | --- |
| `SKILL.md` | Self-contained Skill instructions, biological visual grammar, workflow, and complete inline API card |
| `scripts/intake.py` | Multi-format intake profiler (PDF index + caption-prioritized page rendering, CSV/XLSX/XLSM, DOCX/PPTX media, `.svg`/`.drawio`, missing-input blocking) |
| `scripts/svg_defs.py` | Stateless SVG boilerplate helpers (`defs_bundle`, `bilayer_svg`, `rdbu_r`, `text_on`, `fmt_chem`, `dock_edge`, `embed_mpl`, `embed_svg`, `wrap_svg`) |
| `scripts/_svg_edit.py` | Lossless `.svg` and `.drawio` surgical editor with element-level diff recording |
| `scripts/export_audit.py` | 5-tier renderer, `.drawio`-to-SVG converter, DOM/XML/PDF/editability auditor, and atomic contract exporter |
| `examples/minimal_examples.md` | Minimal synthetic input, CLI invocation, and illustrative `result.json` schema |
| `GITHUB_URL.txt` | Public repository URL |

## Quickstart CLI

```bash
S=/skills/weekly-skill/scripts

# 1. Profile all inputs and render key PDF pages
python -B "$S/intake.py" --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages

# 2. Render checkpoint preview, run DOM/PDF/XML audit, and stage deliverables
python -B "$S/export_audit.py" --mode checkpoint --run-script work/build.py \
  --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway

# 3. Optional instant PIL detail zoom for dense regions (0.05s, no re-render)
python -B "$S/export_audit.py" --mode checkpoint --svg work/pathway.svg \
  --out-dir /app/output --stem pathway --zoom-region 0,0,700,500

# 4. Seal final verified deliverables after inspecting preview pixels
python -B "$S/export_audit.py" --mode final --svg work/pathway.svg \
  --intake work/intake_summary.json --out-dir /app/output --stem pathway --preview-checked
```

## Runtime Dependencies & Limitations
- **Python 3.10+ stdlib** plus standard scientific packages (`lxml`, `matplotlib`, `numpy`, `Pillow`, `pymupdf`/`pypdf`/`pdfplumber`, `openpyxl`, `playwright`).
- **5-Tier Render Fallback:** Falls back gracefully if Chromium is unavailable; if all raster backends are absent, emits valid editable SVG and records honest `status="partial"` (`RENDER_TIER6_HONEST_PARTIAL`).
- **Limitations:** Does not perform statistical re-analysis or fabricate missing experimental replicates/values; unresolved source contradictions are flagged honestly with `status="partial"` and documented in `exceptions` and `meta["conflict_notes"]`.
