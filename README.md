# Bio-Pathway Figure (`v7.0-native-lean`)

Clean-room skill for authoring and editing bio pathway figures and plots from papers, tables, SVGs, and `.drawio` files. Uses a **tool-agnostic inline SVG `data-*` SSOT standard** (`data-entity-id`, `data-edge-id`, `data-compartment-id`, `data-legend-group`, `data-source-ref`, `<metadata id="bio-meta">`) preserved by Inkscape, Illustrator, Chromium, `rsvg-convert`, and `cairosvg`.

## Architecture (`8` Files)

| File | Role |
| --- | --- |
| `SKILL.md` | Visual craft, generator pattern, inline `data-*` & API card |
| `README.md` | Overview, setup, boundaries, schema, synthetic examples |
| `GITHUB_URL.txt` | Public repository URL |
| `scripts/intake.py` | PDF (`paper_index.md`), CSV/XLSX, DOCX/PPTX, SVG, `.drawio` |
| `scripts/_render_backends.py` | 5-tier SVG->PNG/PDF, Tier-6 `partial`, `JS_DOM`, `.drawio->SVG` |
| `scripts/_svg_edit.py` | Lossless `lxml` SVG/`.drawio` editor, diff, `decode_drawio_models` |
| `scripts/audit_export.py` | Atomic 4-mode export (`checkpoint\|fast\|final\|blocked`), SSOT |
| `scripts/svg_kit.py` | `defs_bundle`, `rdbu_r`, `text_on`, `fmt_chem`, `embed_mpl`, `wrap_svg` |

## Dependencies & Setup

Python 3.10+, run via `python -B` (`/skills/weekly-skill`). Optional deps (`lxml`, `Pillow`, `matplotlib`, `numpy`, `openpyxl`, `PyMuPDF`, `playwright`, `pytesseract`) fall back to stdlib XML/ZIP `.xlsx`, Poppler CLI, and the 5-tier render cascade; add `Noto Sans CJK SC` for CJK PDFs.

```bash
pip install lxml pillow matplotlib numpy openpyxl pymupdf playwright
python -m playwright install chromium
python -B tests/self_check_v7.py
```

## Boundaries

- **Non-3D:** 2D pathways, cycles, domain bars, and Matplotlib plots only.
- **OCR / raster:** Quantitative mapping needs tables or explicit prose; OCR depends on DPI and language packs.
- **Tier-6 `partial`:** Missing all 5 render backends degrades cleanly to `partial`.
- **Fail-closed `blocked`:** Missing/corrupt primary inputs emit `blocked` with no fake figures.

## Schema Compatibility

`result.json` follows the 7-key `output_contract` (`case_id`, `status`, `editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`) and forwards extra keys from `case.json`. `edit_record.json` stores `operations`, `design_decisions`, sanitized `diff_source_proof`, and `repair_delta`. Zero hardcoded gene/pathway tables.

## Synthetic Illustrative Examples

**1. Create + Quant (`svg_kit` + 7-key `result.json`):**
```python
import pathlib, sys; sys.path.insert(0, "/skills/weekly-skill/scripts"); import svg_kit as sk
bg = sk.rdbu_r(2.1, 3.0)
body = ('<g data-entity-id="lx" data-source-ref="p1"><rect x="40" y="60" width="96" height="36" fill="#E8F5E9"/><text x="88" y="83">Ligand-X</text></g>'
        f'<g data-entity-id="s1" data-log2fc="2.1" data-source-ref="q.csv"><rect x="190" y="60" width="106" height="36" fill="{bg}"/><text x="243" y="83" fill="{sk.text_on(bg)}">Sensor-S1</text></g>')
pathlib.Path("work/fig.svg").write_text(sk.wrap_svg(360, 150, body, defs=sk.defs_bundle(3.0), data_case_id="SYN-01"), "utf-8", newline="\n")
```
```json
{"case_id":"SYN-01","status":"complete","editable_source":{"path":"fig.svg"},"export_artifact":{"rendered":true},"content_map":{"entities":[{"id":"lx","source_ref":"p1"},{"id":"s1","log2fc":2.1,"source_ref":"q.csv"}],"edges":[]},"compliance_checks":{"audit_mode":"final"},"exceptions":[]}
```

**2. Surgical SVG / `.drawio` Edit + `partial`:**
```python
import _svg_edit as se
t, r = se.load_svg("/input/orig.svg"); se.set_text(se.find_by_id(r, "lbl-s1"), "Sensor-S1 (P)")
se.save_svg_and_diff(t, "/input/orig.svg", "work/ed.svg", "work/log.json", ["Edit"])
# se.edit_drawio("/input/o.drawio","work/ed.drawio",[{"op":"set_label","id":"c1","label":"Sensor-S1 (P)"}],"work/d.json")
```
```bash
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --svg work/ed.svg --diff-source /input/orig.svg --edit-log work/log.json --status partial --out-dir /app/output --preview-checked
```

MIT License - `https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill`
