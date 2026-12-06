---
name: bio-pathway-figure
description: Create/edit bio pathway figures (SVG, draw.io, 300DPI PNG, PDF, edit_record.json, result.json) via Python SVG, inline data-* SSOT & audit.
---

# Bio-Pathway Figure

## Contract
- **Sources:** Ground entities, PTMs, compartments, polarities & values in `/input/` & `figure-workorder.json`; ignore wrong `domain`. Root: `/skills/weekly-skill`.
- **Status (`/app/output/`):** `complete` | `partial` (aux gap, conflict, Tier-6) | `blocked` (primary missing/corrupt; no fake fig).
- **Outputs:** `.svg` (+`.drawio`), 300DPI `.png`, 1p `.pdf`, `edit_record.json`, exact `output_contract` `result.json`.
- **Clean canvas:** Keep `case_id`, raw filenames, page numbers, OCR notes & `snake_case` off graphics.

## Workflow
1. **Intake:** Run `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `MODE=BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD` & stop.
2. **Inspect:** `paper_index.md` (`>=3p` PDFs) + `full_text.txt` line ranges + `read_image` key `work/pdf_pages/*.png`.
3. **Generate (`work/build_figure.py`):** Write a concise modular Python SVG generator (`<=140` LOC: `draw_panel_*()`, `NODES`/`EDGES`, `svg_kit` `<defs>`) **right after intake** — no raw inline XML or probes first. Start with a 10-line zone comment (`1360x880`-`1520x980`); let Playwright measure boxes.
4. **Audit & Seal:** Run `audit_export.py --mode checkpoint --run-script work/build_figure.py` -> `read_image(PREVIEW_PNG)`. Check **both** layout **and** bio accuracy (links, polarity/species/compartments, `p` vs `FDR q`, legend parity). Do 1-2 batched polish passes (patch failing lines only) -> run `SEAL_CMD` (`--mode final --preview-checked`) -> **STOP on `[SEALED]`**.
5. **Edit / Conflicts:** Patch `.svg`/`.drawio` via `_svg_edit` (`--diff-source`, `--edit-log`, `--edited-drawio`). Log conflicts in `conflict_notes` + clean callout.

## Nature Reviews Visual Craft & Grammar
- **Palette & Silhouettes:** Low-chroma washes (`#F8FAFC`/`#F4F7FA`/`#F1F3FA`/`#FAF2F2`) under crisp accents. Organic Bézier silhouettes: single-strip double phospholipid membranes (`pat-bilayer-h` with `height="20"`, `pat-bilayer-v` with `width="20"`), folded cristae, stacked Golgi, transmembrane receptors oriented **perpendicular across** their membrane (horizontal helices on vertical walls), soluble Y-shaped crimson IgG antibodies in synaptic clefts, DNA promoter TSS arrows, domain bars.
- **3-Axis Grammar:** `polarity` (marker+color) x `directness` (solid/dashed/dotted) x `PTM/LOF` (badges + WT polarity). `conversion` = substrate->product only; enzymes dock on midpoints (`mk-cat`, `data-dst="<eid>"`); cofactors arc off midpoints; antiparallel toggle switches (`0` X-crossings).
- **4-Channel Encoding:** `log2fc` (`RdBu_r`, `text_on()` white text on dark red/blue, `0`-tick colorbar), unmeasured `NA` (`pat-na-hatch` + opaque white text halo, not `0`), stroke width, node size, optional significance `*` — every used channel appears in the Legend.
- **Typography & Plots:** Italic genes (`<i>`), upright proteins/metabolites/complexes; `12-13px` node labels, `9.5-10.5px` secondary/edge labels, `>= 9.0px` sub/sup (`fmt_chem()`); `±`, `→`, `µM`, `–` (no raw `+/-`, `->`, `uM`). Plots via `Matplotlib` (`Agg`, open top/right spines, `embed_mpl()`, redundant marker shapes, explicit `p` vs `FDR q`, sorted bars).
- **Clean Markup:** Flat opaque primitives only; omit SVG blur/shadow filters, CSS stroke ordering, and zero-width-space XML entities.

**CLI discipline (`ALWAYS python -B`):** Full API is below. **NEVER** `ls`/`glob` `SKILL_DIR`, read/grep `scripts/*.py` (incl. `pwsh`/`bash`/`Select-String`), write `_fonttest*`/`probe*`/`crop*`/`verify*` scripts, or edit `output/result.json` unless a command actually errors. `embed_mpl()` already handles CJK fonts automatically.

## Inline API Quick-Card
```python
# SVG data-* SSOT (no manifest.json):
# <svg data-case-id data-title data-default-source-ref data-quant-label data-quant-vlim>
# <metadata id="bio-meta">{"design_decisions":[],"conflict_notes":[],"uncertainty":[],"human_confirmation_items":[]}</metadata>
# <g data-compartment-id data-label data-source-ref>
# <g data-entity-id data-kind data-label data-log2fc data-is-na data-lof data-ptm data-source-ref>
# <path data-edge-id data-src data-dst data-polarity data-directness data-weight data-source-ref/>
# kind: protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
# polarity: activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified
# directness: direct|indirect|hypothetical | <g data-legend-group> (polarity|kind|quant|is_na|lof|weight|significance|size_scale|ptm|conflict)
# svg_kit: FONT_SANS, PALETTE, defs_bundle(vlim=None,bilayer_h=20,extra="") [mk-act|inh|cat|conv|rev-s|rev-e|bind|rec|trans|cleave; pat-bilayer-h|v; pat-na-hatch; grad-rdbu]
#   rdbu_r(v,vlim=3.5), text_on(bg), contrast_ratio(fg,bg), esc(s), fmt_chem(s,fs=11.0), embed_mpl(fig,x,y,w,h,prefix="mpl"), wrap_svg(w,h,body,defs=None,meta=None,**kw)
# _svg_edit: load_svg(p)->(t,r), find_by_id(r,id), find_text(r,q,regex=0), set_text(el,t,italic_tokens=None), set_attr(el,**kw), set_style_prop(el,prop,val)
#   ensure_marker(r,mid,k,color), set_edge_marker(r,el,marker_end,stroke), add_ptm_badge(r,par,bid,t,x,y,avoid_borders=[]), save_svg_and_diff(t,orig,out,log,notes)
#   edit_drawio(src,out,edits,log) [set_label|set_style|set_geometry|add_cell|add_edge|remove_cell]
# CLI (python -B; S=/skills/weekly-skill/scripts):
#   $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#   $S/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--run-script P --diff-source IN --edit-log L --edited-drawio D --status partial --preview-checked]
import pathlib, sys; sys.path.insert(0, "/skills/weekly-skill/scripts"); import svg_kit as sk
NODES = [("s1","Sensor-S1",240,260,"receptor",None), ("k1","Kinase-K1",520,260,"kinase",2.1)]
def node(i, l, x, y, k, v):
    bg = sk.rdbu_r(v, 3.5) if v is not None else "#DCEBFA"; qa = f' data-log2fc="{v}"' if v is not None else ""
    return f'<g data-entity-id="{i}" data-kind="{k}"{qa}><rect x="{x-60}" y="{y-22}" width="120" height="44" fill="{bg}"/><text x="{x}" y="{y+5}" text-anchor="middle" fill="{sk.text_on(bg)}">{sk.fmt_chem(l,12.5)}</text></g>'
e = '<path data-edge-id="e1" data-src="s1" data-dst="k1" data-polarity="activation" data-directness="direct" d="M 300 260 L 454 260" stroke="#1E293B" marker-end="url(#mk-act)"/>'
svg = sk.wrap_svg(1400, 880, e + "".join(node(*n) for n in NODES), defs=sk.defs_bundle(3.5), meta={"design_decisions":["L->R"]}, data_case_id="ID", data_title="T", data_default_source_ref="p1")
pathlib.Path("work/fig.svg").write_text(svg, "utf-8", newline="\n")
```
