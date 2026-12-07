---
name: bio-pathway-figure
description: Create or surgically edit publication biological mechanism diagrams, pathway figures, and data charts (editable SVG, draw.io, 300 DPI PNG, 1-page PDF, edit_record.json, result.json) grounded in primary papers and source tables.
---

# Bio-Pathway Figure

Create or edit publication bio mechanism/pathway figures grounded in `/input/`.

## 1. Scientific Integrity & Clean Canvas
- **Ground Truth:** Read `/input/case.json`, `task.md`, `figure-workorder.json`, and sources. Ignore wrong hints; never invent values, `n`, tests, error bars, or knockouts.
- **Status (`export_audit.py`):** `complete` | `partial` (missing aux, conflict in `meta["conflict_notes"]` + note + `--status partial`, or Tier-6) | `blocked` (missing/corrupt primary — run `BLOCKED_CMD` and stop).
- **Clean Canvas:** Keep filenames (`.csv`/`.pdf`/`.drawio`), `case_id`, `RdBu_r`, `vlim`, `endArrow=`, `300 DPI`, `E1–E4`, `status=partial`, `source-preserving`, `Edited pathway`, `workorder`/`工单`, `snake_case`, and section/page refs (`§1–§8`, `p2`) off the figure; store provenance in `data-source-ref` and `<metadata id="bio-meta">`.
- **Nomenclature:** Italicize genes/promoters (`*SLC7A11*`, `<i>GCLC</i>`); keep proteins/complexes/metabolites upright. Tag `data-species`, `data-aliases`, `data-ptm`, `data-source-ref`.

## 2. Visual Craft & Bio Grammar (*Nature Reviews / Cell*)
- **Topology:** Add title & subtitle. Z-order: compartments -> bilayer (`bilayer_svg()`) -> edges -> nodes/transmembrane channels on top. Preserve hierarchy: extracellular -> plasma membrane -> cytosol -> nested organelles (mito + cristae, dashed nucleus + DNA/TSS, Golgi/ER). Mount receptors/transporters **perpendicular across** bilayers (`>=24px` clear below); route transport *through* channels. Synapses: opposing bilayers + cleft + paired receptors; align dual-state panels (no ghost labels).
- **Shapes & Edges:** Soft washes (`#F8FAFC`/`#F4F7FA`/`#EEF2FF`/`#FEF2F2`); distinct shapes (capsules: proteins/kinases; hexagons: drugs/TFs; pills: metabolites; stacked cards: complexes; double frames: outcomes; barrels: antiporters). Encode: *Polarity* (`mk-act|inh|cat|conv|rev|bind|rec|trans|cleave`, T-bar `>=5px` clear, `mk-cat` onto reaction midpoints); *Directness* (solid, dashed `"6,4"`, dotted `"2.6,3.4"`); *PTM/LOF* (keep WT polarity on genetic `lof=True`; never for drugs). Put enzymes beside reaction arrows (`mk-cat`), cofactors opposite, and edge labels on white `<rect data-halo="1" fill-opacity="0.93">` halos or offset off lines.
- **Charts & Legend:** Native **Matplotlib** (`Agg`, `svg.fonttype='none'`, open top/right spines, exact units/errors, `>=8pt` ticks, `plt.close(fig)` after `embed_mpl()`). Map signed `log2FC` onto `RdBu_r` (`rdbu_r(v,vlim)`, shared `vlim`, `text_on()`, `#F8FAFC` unquantified, `url(#pat-na-hatch)` + `"NA"` unmeasured — not `0`); `YlOrRd` from `0` for non-negative ratios. No `ns` on baseline `1.0`/control bars; no lines over stars; state `* <0.05, ** <0.01, *** <0.001, ns`. Match legend 1:1; Unicode (`α β γ ± → µM –`) + `fmt_chem()` (`>=9.5px` edges, `>=11.5px` nodes on `1320–1600px` canvas).

## 3. Workflow (`python -B`, Fast Draft -> Inspect -> Seal)
- **Zero-Probe:** **Do NOT read `/skills/weekly-skill/`** (`scripts/`, `examples/`, `README.md`) — Quick-Card is complete. **Do NOT probe packages/fonts/Playwright** (`intake.py` prints `ENV=`; `export_audit.py` handles render + CJK).
- **Anti-16K:** Keep reasoning concise (`<=120` words/turn); **never** ray-trace every coord in one turn (Harbor hard-truncates `>16,384` tokens). Draft rough coords fast (`1` file/turn, `<=200` lines), skip standalone chart previews before first `checkpoint`, apply targeted `edit` patches after `PREVIEW_PNG`, seal in `1–2` passes (`<=22` reqs). Keep formulas searchable via `fmt_chem("CoQ10")` (not `₁₀`).
1. **Intake:** Run `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. If `BLOCKED_MISSING_INPUT`, run `BLOCKED_CMD` and stop. For `>=3p` PDFs: read `work/paper_index.md`, slice `work/full_text.txt`, `read_image` key `work/pdf_pages/*.png` / `work/doc_media/*`.
2. **Build (`1` file/turn):** Compact `work/plan.json` (entities, species/aliases, compartments, polarities, values, conflicts — no coords). Plots in `work/charts.py`; SVG in `work/build.py` via `svg_defs` (custom `id`s in `defs_bundle(extra=...)` override defaults). Edits in `work/edit_src.py` via `_svg_edit` + `ea.render_drawio_to_svg`, embed via `sd.embed_svg`/`embed_mpl`, pass `--diff-source --edit-log --edited-drawio`.
3. **Inspect & Seal:** `export_audit.py --mode checkpoint --run-script work/build.py ...` -> `read_image(PREVIEW_PNG)` (`--zoom-region x,y,w,h` if dense). Batch fixes, re-checkpoint + `read_image`, run `SEAL_CMD` (`--mode final --preview-checked`), stop on `[SEALED]` + `[CONTRACT_OK]`. Never hand-edit `result.json`.

## Inline API Quick-Card (`S=/skills/weekly-skill/scripts`)
```python
import pathlib, sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
import svg_defs as sd, _svg_edit as se, export_audit as ea

# SVG data-* provenance -> result.json content_map:
# <g data-compartment-id="cyto" data-kind="cytosol" data-label="Cytosol" data-source-ref="p2">
# <g id="node-gpx4" data-entity-id="gpx4" data-kind="enzyme" data-label="GPX4" data-log2fc="-1.4" data-species="human" data-aliases="PHGPx" data-ptm="Ser79-P" data-source-ref="p3">
# <path id="edge-e1" data-edge-id="e1" data-src="gpx4" data-dst="r1" data-polarity="catalysis" data-directness="direct" data-source-ref="p3"/>
# <g data-legend-group="polarity|quant|is_na|lof|ptm|conflict|significance|weight|size_scale">

# svg_defs (stateless boilerplate):
#   FONT_SANS, PALETTE, esc(s), rdbu_r(v,vlim=3.5), text_on(bg), fmt_chem(s,fs=11.0), bilayer_svg(x,y,length,orient="h",h=20,label="",sr="")
#   defs_bundle(vlim=None,extra="")  # mk-act|inh|cat|conv|rev-s|rev-e|bind|rec|trans|cleave; pat-na-hatch; grad-rdbu|nuc|mito
#   dock_edge(x0,y0,w0,h0,x1,y1,w1,h1,pad=5.0,curve=0.0,shape0="rect",shape1="rect") -> {sx,sy,ex,ey,mx,my,d}
#   embed_mpl(fig,x,y,w,h,prefix="mpl",lang="auto") | embed_svg(svg_source,x,y,w,h,prefix="emb")
#   wrap_svg(w,h,body,defs=None,meta=None,case_id="",title="",subtitle="",lang="auto",default_source_ref="",quant_label=None,quant_vlim=None)

# _svg_edit & draw.io:
#   load_svg(p)->(t,r), find_by_id(r,id), find_text(r,q,regex=0), set_text(el,txt,italic_tokens=None), set_attr(el,**kw), set_style_prop(el,k,v)
#   ensure_marker(r,mid,kind,color), set_edge_marker(r,el,marker_end,stroke), add_ptm_badge(r,par,bid,txt,x,y,avoid_borders=()), save_svg_and_diff(t,orig,out,log,notes)
#   edit_drawio(src,out,edits,log)  # ops:
#     {"op":"set_label","id":"..","label":".."} | {"op":"set_style","id":"..","props":{"strokeColor":"#B91C1C"}} | {"op":"set_geometry","id":"..","x":0,"y":0,"width":120,"height":44}
#     {"op":"add_cell","id":"..","label":"..","x":0,"y":0,"width":120,"height":40,"style":"..","parent":"1"} | {"op":"remove_cell","id":".."}
#     {"op":"add_edge","id":"..","source":"..","target":"..","label":"..","style":"endArrow=dash;strokeColor=#B91C1C;exitX=1;exitY=0.5;entryX=1;entryY=0.5;"}
#   ea.render_drawio_to_svg(src_drawio, out_svg)

# CLI (python -B):
#   $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#   $S/export_audit.py --mode checkpoint|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--stem S --run-script P --zoom-region x,y,w,h --diff-source IN --edit-log L --edited-drawio D --status partial --preview-checked]
```
