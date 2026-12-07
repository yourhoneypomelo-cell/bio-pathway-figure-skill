---
name: bio-pathway-figure
description: Create/edit bio pathway diagrams & charts (SVG, draw.io, 300 DPI PNG, 1p PDF, result.json) via stateless svg_kit, native Matplotlib & audit.
---

# Bio-Pathway Figure

## Contract
- Ground entities, PTMs, compartments, polarities & values in `/input/` & `figure-workorder.json`; ignore wrong `domain`. Root: `/skills/weekly-skill`.
- Status (`/app/output/`): `complete`|`partial` (gap/conflict/Tier-6)|`blocked` (missing/corrupt input; no fake fig). `audit_export.py` writes `.png`/`.pdf`/`edit_record.json`/`result.json` (never hand-edit).
- **Clean canvas:** No filenames, `p3/p9`, `case_id`, `RdBu_r`, `vlim`, `endArrow=`, `300 DPI`, `E1-E4`, `Schematic S1`, `mxCell`, `notes §`, `status=partial`, `状态：部分完成`, `snake_case`; provenance in `data-*`/`<metadata>`.
- **<=150w thinking/turn; NEVER do pixel/crossing math in CoT (16K=0) — use `grid_pos()`+`auto_dock()`!** **HARD split (`<=100L/file`, 1/turn):** (1) IMMEDIATELY `write(work/plan.json)` (`<=45L`, **0 coords**) & end turn; (2) 1 file/turn (`panel_b.py`, `layout.py`, `build.py`; edits: `edit_src.py`).

## Workflow
1. **Intake:** `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD` & stop.
2. **Inspect:** For `>=3p` PDFs read `paper_index.md`, slice `full_text.txt`, `read_image` key `pdf_pages/*.png`.
3. **Plan & Build v1 (1 small file/turn):**
   - **3a (OWN TURN):** `write(work/plan.json)` ONLY (facts/values/polarities/conflicts; **0 coords**).
   - **3b (Charts):** `work/panel_b.py` via Matplotlib (`svg.fonttype="none"`, `axes.unicode_minus=False`, `sk.PALETTE["okabe_ito"]`, despine top/right, upright protein labels, exact units, **NO `ns` on baseline `1.0`/control bars**, no fake `NA` bars); `sk.embed_mpl(fig,x,y,w,h,prefix=...)` (`y>=panel_y+48`, transparent patch).
   - **3c (Pathways):** `work/layout.py` (`>10` nodes: `(col,row)` via `grid_pos()`, NOT raw pixels) + `work/build.py` (`<=100L`), layers `[bg,panels,comps,membs,dna,edges,nodes,annots,legend]` -> `sk.wrap_svg(w,h,body,defs=sk.defs_bundle(),meta=...,title=...,case_id=...,default_source_ref=...,quant_vlim=...)` (`<=1600x1900`):
     - `comp_box` at `panel_y+46`, `mito()` at `comp_y+32`; nest `mito()`/`nucleus()` in `Cytosol`; `receptor()` perp (`orient="h"` on v-bilayer, `"v"` on h-bilayer); nodes `>=18px` off bilayers; `dna_locus()` `>=24px` below genes; `is_na=True` ONLY for `NA` (`#F8FAFC` unmeasured); 1 cell + chart if quant table exists.
     - Wiring: `auto_dock(pos,src,dst)`+`edge_svg()` (`Sub->Prod` `conversion`, enzyme->`g` `catalysis`, `cofactor_svg()` `direction="in|out|pair"`); rings via `ring_pts()` (matrix top, cytosol bottom, per-comp metabolites — never transporter as substrate, `Cit_m->ORNT1->Cit_c->ArgSucc`, exchanger=2 in+2 out `curve=±28`); `polarity_legend` lists ONLY drawn polarities.
     - Checkpoint: `audit_export.py --mode checkpoint --run-script work/build.py --svg work/<stem>.svg --out-dir /app/output --stem <stem>`.
4. **1-Round Audit -> Seal:** `read_image(PREVIEW_PNG)` + `<=2 ZOOM_CROPS` (`--zoom-region x,y,w,h`). Check: 0 clipped/overlapped/occluded text, Unicode `α/β/γ`, `*Gene*` italic, upright metabolites/proteins, polarity (`ligand->receptor=binding`, `blocked!=inhibition`, LOF enzyme uses `lof=True+catalysis` NEVER `enzyme-|substrate`), double-negatives, no dead-end TFs, cell headers, 0 A-ghost in B, exact values, shared `vlim`, `#F8FAFC` unquantified, `NA` hatched only, 1:1 legend, clean canvas. **Max 1 polish round: batch `edit()`s in 1 turn**, re-checkpoint + `read_image`, `SEAL_CMD` -> **HARD STOP on `[SEALED]`+`[CONTRACT_OK]` (NEVER read `result.json`, edit, rename `.audit_context.json`, or run verify scripts after `[SEALED]`!).**
5. **Edit (`EDIT_EXISTING_*`):** `_svg_edit` (`--diff-source`,`--edit-log`,`--edited-drawio`; draw.io `endArrow=dash`=solid T-bar). Log conflicts in `conflict_notes`+callout.

## Rules
- **`python -B` ALWAYS; keyword args for optional params (`sr=`,`fill=`,`kind=`).** NEVER `ls`/`glob` `SKILL_DIR`, read `README.md`/`examples/`/`scripts/*.py`, run `dir()`/`inspect`/`--help`, write `_probe*`/`crop*`/`verify*`, or `sk.marker()` outside `<defs>`.

## Inline API Quick-Card
```python
# svg data-*: case-id title subtitle lang default-source-ref quant-label quant-vlim | <metadata id="bio-meta">{design_decisions,conflict_notes,uncertainty,human_confirmation_items,panels}
# kind: protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
# polarity: activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified | directness: direct|indirect|hypothetical
# svg_kit (->str): FONT_SANS, PALETTE (okabe_ito), defs_bundle(bilayer_h=20), rdbu_r(v,vlim=3.5), text_on(bg), fmt_chem(s,fs=11)
#  header(title,sub="",x=24,y=32) | panel_frame(x,y,w,h,letter,title,subtitle="") | comp_box(cid,x,y,w,h,label,kind="compartment",fill,stroke,rx=10,sr,label_pos="tl") [TL]
#  bilayer(x,y,length,orient="h|v",h=20,label,sr) | mito/nucleus/golgi/er_mesh(x,y,w,h,cid,label,sr) [TL] | dna_locus(x,y,w,tss_x,direction=1,label)
#  node_box(eid,x,y,w,h,label,sub="",kind="protein",fill,log2fc,vlim=3.5,padj,is_na=False,lof=False,ptm,conflict,sr,italic_label=False,fs=12) [ctr]
#  receptor(x,y,kind="dimer|y|gpcr",orient="v|h",w=34,h=52,label,label_side="left|right|top|bottom",eid,sr) [ctr]
#  grid_pos(x,y,w,h,cols,rows,top_pad=42)->at(c,r) | ring_pts(x,y,rx,ry,n,start_deg=-90) | auto_dock(pos,src,dst_or_g,pad=3,curve=None)->EdgeGeom | dock_edge(x0,y0,w0,h0,x1,y1,w1,h1,pad=3,curve=0)
#  edge_svg(eid,src,dst,geom,polarity="activation",directness="direct",label,color,sr,label_dx=0,label_dy=0)
#  cofactor_svg(eid,target_geom,label,side="top|bottom|left|right",offset=28,span=40,sr,direction="auto|in|out|pair",target_edge) | edge_label(x,y,txt,fs=9.8)
#  polarity_legend(x,y,kinds,cols=2,title,lang="en|zh|zh-en",indirect=False) | colorbar(x,y,w,h,vlim=3.5,label) | legend_badge("lof|ptm|is_na|conflict",x,y,label,text)
#  embed_mpl(fig,x,y,w,h,prefix,lang,transparent=True) | wrap_svg(w,h,body,defs,meta,**kw)
# _svg_edit: load_svg(p)->(t,r), find_by_id(r,id), find_text(r,q,regex=0), set_text(el,t,italic_tokens), set_attr(el,**kw), set_style_prop(el,p,v)
#  ensure_marker(r,mid,k,c), set_edge_marker(r,el,marker_end,stroke), add_ptm_badge(r,par,bid,t,x,y), save_svg_and_diff(t,orig,out,log,notes)
#  edit_drawio(src,out,edits,log): [{"op":"set_label|set_style|set_geometry|add_cell|add_edge|remove_cell","id":..,"label":..,"style":..,"props":{},"x":0,"y":0,"w":120,"h":48,"source":..,"target":..}]
# CLI(S=/skills/weekly-skill/scripts): $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#  $S/audit_export.py --mode checkpoint|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--run-script P --zoom-region x,y,w,h --diff-source IN --edit-log L --edited-drawio D --status partial --preview-checked]
import pathlib,sys; sys.path.insert(0,"/skills/weekly-skill/scripts"); import svg_kit as sk
at=sk.grid_pos(20,60,560,260,3,2); p={"a":(*at(0,1),120,44),"b":(*at(2,1),120,44),"e":(*at(1,0),120,44)}
g=sk.auto_dock(p,"a","b"); b=sk.comp_box("c",20,60,560,260,"Cytosol",sr="n")+sk.edge_svg("r1","a","b",g,"conversion")+sk.edge_svg("c1","e","r1",sk.auto_dock(p,"e",g),"catalysis")+sk.node_box("a",*p["a"],"Sub-A")+sk.node_box("b",*p["b"],"Prod-B")+sk.node_box("e",*p["e"],"Enz1",log2fc=2.1)
pathlib.Path("work/fig.svg").write_text(sk.wrap_svg(600,360,b,defs=sk.defs_bundle(),title="Demo",case_id="ID",quant_vlim=3.5),"utf-8")
```
