---
name: bio-pathway-figure
description: Build or surgically edit bio pathway figures (SVG, draw.io, 300DPI PNG, PDF, edit_record.json, result.json) from papers/tables/diagrams using 3-axis grammar, 4-channel encoding & audit.
---

# Bio-Pathway Figure

## Contract
- **Sources:** `SKILL_DIR=/skills/weekly-skill` (or local `Base dir`). Ground entities/PTMs/edges/values in `/input/` & `figure-workorder.json`; ignore wrong `domain`. Pass terse 2w `source_ref=` (`"p3 Fig2"`,`"quant.csv"`) on entities/edges or `default_source_ref=`.
- **Status (`/app/output/`):** `complete` | `partial` (missing aux/fallback/conflict -> `add_conflict_callout`+`--status partial`/`exceptions`) | `blocked` (corrupt/missing primary, no fake fig). Emit `.svg`(+`.drawio`), 300DPI `.png`, 1p `.pdf`, `edit_record.json`, `result.json` (`output_contract` keys).
- **Text/CJK:** 1-3w labels (`sublabel`=sites/aliases); keep `case_id`/filenames/page refs/palettes/wrong domains/OCR notes/`snake_case` off SVG/callouts (use `exceptions`/`--decision`). Plots: `Agg`, `unicode_minus=False`, `figsize=(ew/96,eh/96)`, `Noto Sans CJK SC`/`SimHei`.

## Workflow
1. **Intake (parallel, Create/Edit):** ALWAYS run `intake.py` + read `case.json`/`task.md`/`figure-workorder.json`/small `.md`/`.csv`. `MODE=BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD` & stop.
2. **Inspect:** Read stdout `FULL_TEXT`/`KEY_SECTIONS`/`TABLES`/`PDF_PAGES` (`intake_summary.json` if `[TRUNC`); `read_image` key `work/pdf_pages/*.png`.
3. **Draft-Fast:** Plan `<=15` lines (zones only) -- **NEVER** ray-trace pixel intersections before v1; use `distribute_row`/`add_nodes`/`add_edges` (~70-130 LOC, 1 write, no raw XML/`plan.txt`) & refine from `PREVIEW_PNG`. **NEVER** `ls`/`glob` `SKILL_DIR`, run `python -c inspect`, or read/grep `scripts/*.py` (incl. `pwsh`/`bash`), `palettes_and_motifs.json`, `--help` unless errored (`add_*` ignore `**_extra`). On errors, patch ONLY failing 1-5 lines -- **NEVER** rewrite `build_figure.py`!
4. **3-Call Seal (`ALWAYS python -B`):** `checkpoint` v1 (`--mode checkpoint --run-script work/build_figure.py ...`; **NEVER** standalone `build_figure`/`probe*`/`inspect*`/`crop*`/`verify*`) -> `read_image(PREVIEW_PNG)` -> `<=1` surgical polish + `POLISH_CMD`/`REPAIR_CMD` + `read_image` -> **ALWAYS** run printed `SEAL_CMD` (`--mode final --preview-checked`, `<1s`) -> **STOP** on `[SEALED]`. **NEVER** run `checkpoint` twice without `--mode final`, create `work2/`/`work3/`, or read/edit `output/result.json`.

## Grammar
- **3-Axis:** *polarity*(marker+color) x *directness*(solid/dashed/dotted) x *PTM/LOF*(`ptm`,`lof`); unresolved=`unspecified`. `conversion`=substrate->product only; enzymes via `add_catalysis_to_edge`; cofactors via `add_cofactor_arc(e1,sub,prod)` (`""` 1-sided).
- **Membranes/Layout:** Transporters/ectoenzymes ON membrane (`add_receptor`); solutes *through* them; `antibody_y`->cognate antigen only. Align dual-state rows; merge synonyms; italic genes (`kind="gene"`); WT polarity on `lof=True`. Use `layout_grid`,`distribute_row`/`col`,`place_ring_enzymes`.
- **4-Channel/Auto:** `log2fc=`(`RdBu_r`,`quant_vlim=`), `weight=`/`size_scale=`, `is_na=True`(hatch, not `0`). `compartment=None` auto-infers. `add_auto_legend(y=None)` grows height; `add_diverging_bar_panel` auto-nests; `add_conflict_callout` mirrors conflicts to `exceptions`/`uncertainty`/`human_confirmation_items`.

## Inline API Quick-Card
```python
import sys;sys.path.insert(0,"/skills/weekly-skill/scripts");import bio_canvas as bc,_svg_edit as se
# intake: python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
g=bc.layout_grid(x,y,w,h,cols,rows,pad_x=16,pad_y=16);fl,tx=bc.map_rdbu_r(v,vlim=3.5)#[r][c]=(cx,cy,cw,ch)
pts=bc.distribute_row(ix,y,iw,n);cpts=bc.distribute_col(x,iy,ih,n)#->[(x,y),...]
c=bc.Canvas(1400,900,title="",subtitle="",case_id="",quant_vlim=3.5,quant_label="log2FC",lang="en",default_source_ref=None)
r=c.add_panel(pid,title,x,y,w,h,letter=None)#->(ix,iy,iw,ih)
r=c.add_compartment(cid,lbl,x,y,w,h,kind="cytosol",dashed=0)#extracellular|cytosol|nucleus|er|golgi|vesicle|lysosome
c.add_membrane(mid,x1,y1,x2,y2,thickness=20,label=None,style="bilayer")
r=c.add_cell(cid,lbl,x,y,w,h,kind="t_cell",membrane_thickness=11,row_label=None,source_ref=None)#t_cell|treg_cell|macrophage|tumor_cell|stromal_cell|epithelial_cell
r=c.add_organelle(oid,lbl,x,y,w,h,kind="mitochondrion",source_ref=None)#mitochondrion|nucleus|er|golgi|vesicle|lysosome
c.add_receptor(rid,lbl,cx,cy,w=130,h=46,orientation="h",archetype="dimer",sublabel=None,log2fc=None,is_na=0,lof=0,ptm=None,compartment=None,source_ref=None)
#h|v; single_pass|dimer|channel|gpcr|peripheral|antibody_y
c.add_node(nid,lbl,cx,cy,w=136,h=48,kind="protein",shape=None,sublabel=None,log2fc=None,is_na=0,lof=0,ptm=None,ptm_pos="ne",conflict=0,italic=None,auto_size=1,compartment=None,species="human",weight=None,size_scale=None,source_ref=None)
#protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
c.add_nodes(specs,**defaults)#[(id,lbl,cx,cy,{kw})|(id,lbl,(x,y),{kw})|{id,label,cx,cy,...}]
c.add_dna_tss(did,gene,cx,cy,w=170,motif=None,log2fc=None,is_na=0,compartment=None,species="human",source_ref=None)
c.add_domain_bar(bid,lbl,x,y,w,len_aa,domains,sites=None,h=30,source_ref=None)#(s,e,lbl,col);(pos,lbl[,col])
nids,eids=c.add_cycle_nodes(pfx,items,cx,cy,rx,ry,start_deg=-90,clockwise=1,auto_edges=1,edge_polarity="conversion",compartment=None)#use eids[i]
c.place_ring_enzymes(eids,specs,offset=76,compartment=None)#[{id,label,log2fc?,source_ref?}]|(i,dict)
e1,_=c.add_edge(src,dst,polarity="activation",directness="direct",label=None,ptm=None,style="auto",port_src="auto",port_dst="auto",via=None,curve=0,weight=None,eid="e1",source_ref=None)
#activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified
#direct|indirect|hypothetical; auto|straight|ortho|curve; auto|n|s|e|w
c.add_edges(specs,**defaults)#[(src,dst,pol,{kw})|{src,dst,polarity,...}]
c.add_catalysis_to_edge(enz_id,e1,label=None,polarity="catalysis",style="curve",curve=0,source_ref=None)#pointer only; place enz at real cx,cy
c.add_cofactor_arc(e1,sub_lbl,prod_lbl,side="auto",radius=26)#"" 1-sided
c.add_text_note(txt,x,y,w=None,fs=11,color="#334155",bold=0,italic=0,align="start",bg=None,border=None)
c.add_conflict_callout(x,y,w,items,title="Notes & Data Conflicts")
c.add_diverging_bar_panel(x,y,w,h,items,title,metric_label="NES",vlim=None,letter=None,show_balance=1,summary_bullets=None,source_ref=None)
c.add_matplotlib_panel(fig,x,y,w,h,panel_id="mpl",letter=None,title=None)
c.add_auto_legend(x=24,y=None,w=None,lang=None,extra_items=None,show_italic_rule=1)
c.add_decision("...");c.save("work/fig.svg","work/manifest.json")
t,r=se.load_svg(p);el=se.find_by_id(r,"id");els=se.find_text(r,"q");se.set_text(el,"t");se.set_attr(el,stroke="#B91C1C");se.set_style_prop(el,"fill","#FFF")
se.ensure_marker(r,mid,k);se.set_edge_marker(r,el,marker_end=mid,stroke="#B91C1C");se.add_ptm_badge(r,par,bid,"P",x,y,avoid_borders=[y1,y2]);se.save_svg_and_diff(t,orig,out,rec,notes)
se.edit_drawio(src,out,edits,rec)#set_label|set_style|set_geometry|add_cell|add_edge|remove_cell
# export: python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --out-dir /app/output [--run-script f --manifest m --intake i --diff-source s --edited-drawio d --status partial --preview-checked --decision d --uncertainty u --confirm-item c --extra-json x]
```
Refs: `references/{layout_recipes,bio_visual_grammar}.md`, `examples/*.md`.
