# Bio-Pathway Figure Skill (`v7.5`)

Reusable clean-room Harbor Skill for creating and source-preservingly editing publication-grade biological mechanism diagrams, metabolic rings, multi-panel quantitative composites, and draw.io/SVG figures with verifiable `result.json` provenance.

## Architecture (12 Files, Clean Modular Pipeline)

| Component | Path | Responsibility |
| --- | --- | --- |
| Skill Contract & API Card | `SKILL.md` | Anti-16K file-split workflow (`plan.json -> panel_b.py -> layout.py -> build.py`), zero-probe inline exact API card, and fast visual verification loop |
| Multi-Format Intake | `scripts/intake.py` | Profiles PDFs (vector drawings + text + rendered pages + OCR fallback), `.csv`/`.tsv`/`.xlsx`/`.xls`, `.docx`/`.pptx` (`doc_media` extraction), `.svg`, `.drawio`, images, and workorder/output contracts |
| Vector Scene & Layout Kit | `scripts/svg_kit.py` | `Scene` builder with semantic `data-*` SSOT provenance, biological motifs (`mito`, `nucleus`, `golgi`, `er_mesh`, `membrane`, `receptor`, `dna_locus`, `cofactor`), coordinate-free layout helpers (`pack_zone`, `split_ring_layout`, `ring_layout`, `row_xs`, `col_ys`, `grid_slots`), obstacle-detouring edges, RdBu_r mapping, and deterministic `embed_mpl`/`wrap_svg` |
| Publication Chart Suite | `scripts/plot_kit.py` | Colorblind-safe (`Okabe-Ito` + `RdBu_r`) CJK-aware Matplotlib panels (`diverging_bar`, `grouped_bar`, `dose_response` with 4PL & multi-schema inputs, `volcano_plot`, `heatmap_panel`, `box_strip_plot`) with deterministic `svg.hashsalt="biofig"` and vector-only output |
| Source-Preserving Editor | `scripts/_svg_edit.py` | Non-destructive `lxml` SVG editor & structured diff logger plus `.drawio` XML editor (`edit_drawio`) preserving untouched IDs, styles, and geometry |
| Render & Audit Pipeline | `scripts/audit_export.py` & `scripts/_render_backends.py` | 5-tier rendering (`Playwright Chromium` -> `rsvg-convert`/`inkscape`/`libreoffice`/stdlib fallback -> honest Tier-6 partial), real DOM geometry & overlap/crossing audit, 1-page PDF round-trip check, table value fidelity audit, `0.05s` read-only PIL `--zoom-region` (hash-verified against current SVG), context-persisted `intake`/`case_id`, and atomic `result.json` + `edit_record.json` export |
| Visual & Chart References | `references/bio_visual_grammar.md`, `references/chart_recipes.md`, `examples/minimal_examples.md` | Static design grammar, quantitative chart recipes, and Create/Edit/Blocked reference templates |

## Core Design Principles

1. **Zero-Crash Exact API & Defensive Tolerance**: `SKILL.md` declares exact `inspect.signature()`-verified imports and defaults on Line 1, while `svg_kit.Scene` defensively accepts common aliases (`meta` dict, `sub=`, `len=`, `**_extra`) to prevent runtime `ModuleNotFoundError`/`TypeError` loops.
2. **Hard 16K Output-Budget Safety**: Splitting `plan.json` (0 coords) -> `panel_b.py` -> `layout.py` (using `pack_zone`/`split_ring_layout`) -> `build.py` eliminates long prose coordinate arithmetic that would otherwise hit Harbor's hard `16,384`-token response limit.
3. **Source-Preserving Editability & Provenance**: All generated SVGs keep real editable `<text>`/`<tspan>` (zero rasterized PNG cheats, `svg.fonttype="none"`), clean z-ordered `<g id="layer-*">` groups, inline `data-entity-id`/`data-edge-id`/`data-compartment-id`/`data-source-ref` attributes, and `<metadata id="bio-meta">` decisions/uncertainties.
4. **Honest Visual Inspection & Fast Clean Seal**: `audit_export.py` binds `--preview-checked` to the rendered SVG hash, supports instant `0.05s` read-only PIL zoom crops when the SVG is unchanged, emits quadrant crops only when defects/blockers exist, and fast-seals clean verified figures without redundant render loops.

## Quick Self-Check

```bash
python -B -c "import sys; sys.path.insert(0, 'scripts'); import svg_kit as sk, plot_kit as pk, _svg_edit as se; pos = sk.pack_zone(40, 120, 600, 300, [['A', 'B']]); sc = sk.Scene(800, 500, default_sr='demo', case_id='TEST'); sc.header('Test', 'Sub').comp('cy', 20, 80, 760, 380, 'Cytosol'); sc.node('A', *pos['A'], 120, 44, 'Protein A'); sc.node('B', *pos['B'], 120, 44, 'Protein B'); sc.edge('e1', 'A', 'B', 'activation'); svg = sc.to_svg(meta={'design_decisions': ['Self-check']}); assert '<svg ' in svg and 'data-entity-id=\"A\"' in svg; print('SELF_CHECK_OK', len(svg))"
```
