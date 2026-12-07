---
name: bio-pathway-figure
description: Create or surgically edit publication biological mechanism diagrams, pathway figures, and data charts (editable SVG, draw.io, 300 DPI PNG, 1-page PDF, edit_record.json, result.json) grounded in primary papers and source tables.
---

# Bio-Pathway Figure

## 1. Scientific Grounding & Clean Canvas
- **Ground Truth:** Read `case.json`, `task.md`, `figure-workorder.json`, papers & tables. Ignore wrong hints; never invent values, `n`, errors, KOs, or unstated tests (`p`/`padj`/`q` != "Welch t-test"/"ANOVA").
- **Status:** `complete` | `partial` (missing aux, conflict in `meta["conflict_notes"]`+note+`--status partial`, Tier-6) | `blocked` (missing primary->`BLOCKED_CMD`, stop).
- **Clean Canvas:** Keep filenames, `case_id`, `RdBu_r`, `vlim`, `endArrow=`, `300 DPI`, `E1–E4`, `status=partial`, `workorder`/`工单`, `snake_case`, `(p2)`/`[p2]`, meta-prose off canvas; put provenance in `data-*`/`<metadata>`.
- **Nomenclature:** Italicize genes (`*SLC7A11*`, `<i>GCLC</i>`); proteins/metabolites upright. Tag `species`, `aliases`, `ptm`, `sr`.

## 2. Visual Craft (*Nature Reviews / Cell*)
- **Topology:** `fg.header(title,subtitle)` on new figs. `sd.Fig` keeps exact coords + z-layers + auto-detour edges. Nest organelles in `Cytosol`. Use `fg.receptor(...,orient="auto")` for ALL membrane proteins (never `fg.node` along bilayers; `"dimer"` for RTK/TGFBR/PDGFR/TCR/PD-1, `"y"` ONLY for mAbs). Transport *through* channels (`>=24px` below h-membranes). Synapses: opposing v-bilayers + cleft + paired receptors + cleft binding edges + aligned dual panels (no ghosts).
- **Placement & Signs:** Use `sd.grid_slots` / `sd.row_xs` / `sd.col_ys` / `sd.ring_layout`; connect by ID (`fg.edge("e1","src","dst")`). Double negatives: `inh —| enz -> prod` (`sub ↑`). Rings: metabolites on ring, enzymes OUTSIDE (`fg.edge("c1","enz","r1","catalysis")`, never inline); cross-membrane rings use per-compartment metabolite nodes + antiporter (`2 in + 2 out`, `curve=±28`).
- **Charts & Legend:** Use `sd.bar_panel`/`grouped_bar_panel`/`line_scatter_panel` (`(fig,ax)`, CJK-safe, no baseline `ns`). **They ALREADY draw value/±err/stars & auto-xlim — NEVER add `ax.text()` or shrink `xlim`; ALWAYS use `grouped_bar_panel` for multi-series bars!** Map `log2FC` to `RdBu_r` (shared `vlim`); **NEVER `is_na=True` on nodes absent from table (`log2fc=None`->`#F8FAFC`); `is_na=True` ONLY for table `NA`!** `fg.legend(x,y)` (auto-lang/wrap); Unicode (`α β γ ± → µM –`) + `fmt_chem("CoQ10")`.

## 3. Fast Convergence (`python -B`, Zero-Probe & Anti-16K)
- **HARD Zero-Probe:** **NEVER `read`/`ls`/`glob` `/skills/weekly-skill/`**, `inspect.signature`/`--help`, `_probe*`/`_patch*`, or probe pkgs/fonts/Playwright (`intake.py` prints `ENV=`). Quick-Card suffices.
- **HARD Anti-16K (`>16,384` tok aborts!):** Reasoning **`<=100w/turn`**; **NEVER compute `(x,y)` in prose!** Pick rough coords in code, refine from `PREVIEW_PNG`. **1 file/turn (`<=95L`):**
  - **A (post-intake/PDF, OWN turn):** `write(work/plan.json)` (`<=25L`, entities/edges/values/conflicts, **0 coords/code**) -> end turn.
  - **B (if quant):** `write(work/charts.py)` via `sd.*_panel` — never run standalone before `CK=1`.
  - **C (`>=10` nodes/cyclic/dual-state):** `write(work/nodes.py)` -> next turn `write(work/build.py)`.
  - **Edits:** `work/edit_src.py` (`_svg_edit`+`ea.render_drawio_to_svg`, never hand-write drawio renderers), `--diff-source --edit-log --edited-drawio`.
1. **Intake:** `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small files. `BLOCKED_MISSING_INPUT`->`BLOCKED_CMD` & stop. `>=3p` PDFs: `paper_index.md`, slice `full_text.txt`, `read_image` key `pdf_pages/*.png`/`doc_media/*`.
2. **1-Pass Gate (`CK<=3` auto-seals):** `export_audit.py --mode checkpoint --run-script work/build.py ...` -> `read_image(PREVIEW_PNG)` (+ `ZOOM_CROPS`; omit `--run-script` for `--zoom-region`). Fix science+pixels in **1 batched edit** -> `CK=2` + `read_image` -> `SEAL_CMD`; **STOP IMMEDIATELY on `[SEALED]`/`[EXPORT_READY]`** (never write `shot.py`/`patch*.py` or hand-edit `result.json`, `<=18` reqs). Keep `FONT_SANS`.

## Inline API Quick-Card (`S=/skills/weekly-skill/scripts`)
```python
import sys; sys.path.insert(0, S); import svg_defs as sd, _svg_edit, export_audit as ea
# Coords: [TL]=panel/header/comp/mito/nucleus/bilayer/dna/domain_bar/mpl/svg/colorbar/legend; [ctr]=node/receptor
# sd.Fig(w=1460,h=900,vlim=3.5,default_sr="",case_id="",title="",lang="auto",quant_label="log2FC"):
#  .panel(x,y,w,h,letter="",title="",subtitle="",badge_fill="#0F172A") | .header(title,subtitle="",x=28,y=34)
#  .comp(cid,x,y,w,h,label="",kind="cytosol",fill=None,stroke=None,rx=12,label_pos="tl|tc|tr|bl|br",dashed=False,sr="")
#  .mito(x,y,w,h,cid="mito",label="Mitochondrion",sr="",label_pos="bl") | .nucleus(x,y,w,h,cid="nucleus",label="Nucleus",shape="rect|ellipse",sr="",label_pos="tl")
#  .bilayer(x,y,length,orient="h|v",h=20,label="",sr="") | .dna(x,y,w,tss_x=None,direction=1,label="",genes=[(gx,"GENE",gw)])
#  .node(eid,x,y,w,h,label,sub="",kind="protein|kinase|enzyme|tf|gene|complex|metabolite|drug|transporter|outcome",fill=None,stroke=None,log2fc=None,is_na=False,lof=False,ptm="",conflict="",species="",aliases="",italic=False,fs=12.0,show_fc=True,sr="")
#  .receptor(eid,x,y,label="",kind="dimer|channel|gpcr|y|pill",orient="auto|v|h",w=None,h=None,fill="#EFF6FF",stroke="#0369A1",label_side="auto|top|bottom|left|right|inside",log2fc=None,is_na=False,lof=False,ptm="",conflict="",species="",aliases="",fs=10.2,sr="")
#  .domain_bar(eid,x,y,w,length,domains=[(s,e,name,col)],lollipops=[(pos,txt,col)],h=24,label="",unit="aa",sr="")
#  .register(eid,cx,cy,w,h,shape="rect") | .add("compartments|membranes|edges|nodes|charts|legend",svg)
#  .edge(eid,src,dst_or_edge_id,polarity="activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified",directness="direct|indirect|hypothetical|attenuated|secreted",label="",curve=0,pad=5,lw=1.8,color=None,label_dx=0,label_dy=0,pts=None,sr="")
#  .cofactor(target_edge,label,side="bottom|top|left|right",offset=26,span=36,sr="") | .note(x,y,txt,fs=10.0,anchor="start",halo=False)
#  .mpl(fig,x,y,w,h,prefix="mpl") | .svg(svg_src,x,y,w,h,prefix="emb") | .colorbar(x,y,w=200,h=12,label=None,na_swatch=None)
#  .legend(x,y,polarities=None,cols=5,col_w=168,title="",lang=None) | .to_svg(meta=None,extra_defs="")
# Slots/Charts: row_xs(x,w,n,pad=72), col_ys(y,h,n,pad=54), grid_slots(x,y,w,h,cols,rows), ring_layout(cx,cy,rx,ry,n,start_deg=-90,enz_offset=72)->{nodes,enzymes,cof_sides}
#  bar_panel(labels,vals,errs=None,stars=None,horizontal=True,vlim=None,xlabel="",title="",figsize=(5.2,3.6))->(fig,ax)
#  grouped_bar_panel(groups,series_dict,errs_dict=None,stars_dict=None,ylabel="",baseline=None,title="",colors=None)->(fig,ax)
#  line_scatter_panel(x,series_dict,errs_dict=None,xlabel="",ylabel="",xlog=False,title="",colors=None,markers=None)->(fig,ax)
# _svg_edit: load_svg,find_by_id,find_text,set_text,set_attr,set_style_prop,ensure_marker,set_edge_marker,add_ptm_badge,save_svg_and_diff
#  edit_drawio(src,out,edits,log): set_label|set_style|set_geometry|add_cell|remove_cell|add_edge | ea.render_drawio_to_svg
# CLI: $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#  $S/export_audit.py --mode checkpoint|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--stem S --run-script P --zoom-region x,y,w,h --diff-source IN --edit-log L --edited-drawio D --status partial --decision D --uncertainty U --preview-checked]
```
