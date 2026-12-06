# Bio-Pathway Figure (`v7.2.11-hybrid-clean`)

Clean-room, offline-safe skill for 2D biological pathways, metabolic cycles, and companion charts from papers, tables, SVGs, and `.drawio` files. Emits editable `.svg` (+`.drawio`), 300 DPI `.png`, 1p `.pdf`, `edit_record.json`, and 7-key `result.json` via inline SVG `data-*` SSOT (`data-entity-id`, `data-edge-id`, `data-compartment-id`, `data-legend-group`, `data-source-ref`, `<metadata id="bio-meta">`) — zero hardcoded gene lists, zero network calls.

## Files (`12`)
- `SKILL.md`, `README.md`, `GITHUB_URL.txt`: workflow, anti-16K split guard, inline API card, repo URL.
- `references/{bio_visual_grammar,chart_recipes}.md`, `examples/minimal_examples.md`: grammar, `plot_kit` matrix, examples.
- `scripts/intake.py`: PDF (`paper_index.md` + page PNGs), CSV/XLSX, DOCX/PPTX, SVG, `.drawio` profiler.
- `scripts/{svg_kit,plot_kit}.py`: `Scene` (8-layer z-order, obstacle-aware docking, motifs, `cofactor`, `embed_mpl`) & vector Matplotlib charts.
- `scripts/{_svg_edit,_render_backends,audit_export}.py`: lossless XML/draw.io editor, 5-tier render (+ Tier-6), `JS_DOM` + bio/geometry audit, zoom crops & SHA-256 seal lock.

## Setup
Python 3.10+ (`python -B`, `/skills/weekly-skill`); optional deps degrade cleanly; install `Noto Sans CJK SC` for CJK. Backends: `playwright -> browser_cli -> inkscape -> rsvg -> cairosvg -> Tier-6`. `pixel_inspection_performed` mirrors `--preview-checked`; modified SVGs require visual re-inspection before sealing. Missing/corrupt primary inputs emit `status: "blocked"`.

MIT License — `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`
