---
name: bio-pathway-figure
description: Build or surgically edit bio pathway figures (SVG, draw.io, 300 DPI PNG, vector PDF, edit_record.json, result.json) from papers, tables, or diagrams using 3-axis grammar, 4-channel encoding, and audit.
---

# Bio-Pathway Figure

## Contract & Honesty
- **Sources:** `SKILL_DIR=/skills/weekly-skill` (or local `Base dir`). Ground entities/PTMs/compartments/edges/values in `/input/` & `figure-workorder.json`; ignore wrong `domain`. Pass `source_ref=` (`"p3 Fig2"`) or `default_source_ref=`.
- **Outputs (`/app/output/`):** `status`: `complete` | `partial` (missing aux/conflict -> `add_conflict_callout` + `--status partial`/`exceptions`) | `blocked` (corrupt/missing primary). Emit `.svg`(+`.drawio`), 300 DPI `.png`, 1p `.pdf`, `edit_record.json`, `result.json` (`output_contract` keys).
- **Text & Plots:** 1-3w labels (`sublabel` for sites/aliases); keep `case_id`, filenames (`.csv/.xlsx/.pdf`), `monograph pp.`, `RdBu_r`, `vlim=`, wrong domains, OCR notes, `snake_case` off SVG. Plots: `Agg`, `unicode_minus=False`, `figsize=(ew/96,eh/96)`.

## Workflow (7-12 Requests — Trust Quick-Card; NEVER read `SKILL_DIR`)
1. **Intake (parallel):** Run `intake.py` + read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `MODE=BLOCKED_MISSING_INPUT` -> run `BLOCKED_CMD` & stop.
2. **Inspect:** Read `PAPER_INDEX`/`FULL_TEXT`/`KEY_SECTIONS`/`TABLES`/`PDF_PAGES` (`intake_summary.json` if `[TRUNC`); `read_image` key `work/pdf_pages/*.png`.
3. **Build:** Any Matplotlib chart -> ALWAYS write `work/panel_b.py` FIRST (`<=60` LOC), then `work/build_figure.py` (`<=110` LOC) next turn (no raw XML/`plan.txt`). Plot `.xlsx`/`.csv` assays via `add_matplotlib_panel` (error bars, `n`/SD-vs-SEM, `p`/stars). Keep nodes inside returned `(ix,iy,iw,ih)`. **16,384 cap includes thinking:** `write()` within `<=400w` thinking; never rehearse coords/code. **NEVER** `ls`/`glob`/`read`/`grep`/`--help` `SKILL_DIR`/`scripts/*.py` unless an error occurs (`add_*` ignore `**_extra`).
4. **Checkpoint:** ALWAYS `python -B`. Run `audit_export.py --mode checkpoint --run-script work/build_figure.py ...` (**NEVER** standalone `build_figure.py`/custom renderers/`crop_*.png`/deleting `.audit_context.json` or creating `work2/`).
5. **Verify & Seal:** `read_image` `PREVIEW_PNG` once. Acceptable -> `SEAL_CMD` (`<1s`). Else max 1 targeted `edit_file` patch (`<=30` lines; **NEVER** rewrite `build_figure.py` from scratch!) + `POLISH_CMD`/`REPAIR_CMD`, inspect `PREVIEW_PNG`, then `SEAL_CMD` (`<=15` reqs). **STOP** on `[FINAL_LOCKED_STOP_NOW]` (**NEVER** read/edit `result.json` or re-run `audit_export`).

## Grammar
- **3-Axis:** *polarity* (marker+color) x *directness* (solid/dashed/dotted) x *PTM/LOF*; unresolved=`unspecified`. `conversion`=substrate->product only; enzymes=`add_catalysis_to_edge`; cofactors=`add_cofactor_arc(eid,sub,prod)` (`""` 1-sided).
- **Membranes:** Transporters ON membrane (`add_receptor`); solutes *through* them; `antibody_y`->cognate antigen. Align dual-state rows; merge synonyms; italic genes (`kind="gene"`); WT polarity on `lof=True`. Helpers: `layout_grid`, `distribute_row`/`col`, `place_ring_enzymes`.
- **4-Channel:** `log2fc=` (`RdBu_r`,`quant_vlim=`), `weight=` (quant edge weights only), `significance=`, `is_na=True` (hatch). `compartment=None` auto-infers. `add_auto_legend(y=None)` grows height; `add_diverging_bar_panel`/`add_matplotlib_panel` auto-nest; `add_conflict_callout` for conflicts only.

## Inline API Quick-Card
```python
import sys;sys.path.insert(0,"/skills/weekly-skill/scripts");import bio_canvas as bc,_svg_edit as se
# intake: python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
g=bc.layout_grid(x,y,w,h,cols,rows,pad_x=16,pad_y=16);fl,tx=bc.map_rdbu_r(val,vlim=3.5)#[r][c]=(cx,cy,cw,ch)
xs=bc.distribute_row(ix,y,iw,n);ys=bc.distribute_col(x,iy,ih,n)
c=bc.Canvas(width=1320,height=840,title="",subtitle="",case_id="",quant_vlim=3.5,quant_label="log2FC",lang="en",default_source_ref=None)
r=c.add_panel(pid,title,x,y,w,h,letter=None)#->(ix,iy,iw,ih)
r=c.add_compartment(cid,label,x,y,w,h,kind="cytosol",dashed=False)#extracellular|cytosol|nucleus|er|golgi|vesicle|lysosome
c.add_membrane(mid,x1,y1,x2,y2,thickness=20,label=None,style="bilayer")
r=c.add_cell(cid,label,x,y,w,h,kind="t_cell",membrane_thickness=11,row_label=None)#t_cell|tumor|treg|donor|effector
r=c.add_organelle(oid,label,x,y,w,h,kind="mitochondrion")#nucleus|er|golgi|vesicle
c.add_receptor(rid,label,cx,cy,w=130,h=46,orientation="h",archetype="dimer",sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,compartment=None,source_ref=None)
#h|v; single_pass|dimer|channel|gpcr|peripheral|antibody_y
c.add_node(nid,label,cx,cy,w=136,h=48,kind="protein",shape=None,sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,ptm_pos="ne",conflict=False,italic=None,auto_size=True,compartment=None,species="human",weight=None,significance=None,source_ref=None)
#protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
c.add_dna_tss(did,gene_label,cx,cy,w=170,motif=None,log2fc=None,is_na=False,compartment=None,species="human",source_ref=None)
c.add_domain_bar(bid,protein_label,x,y,w,length_aa,domains,sites=None,h=30,source_ref=None)#(s,e,lbl,col);(pos,lbl,col)
nids,eids=c.add_cycle_nodes(prefix,items,cx,cy,rx,ry,start_deg=-90,clockwise=1,auto_edges=1,edge_polarity="conversion",compartment=None)
c.place_ring_enzymes(eids,specs,offset=76,compartment=None)# [{id,label,log2fc?,source_ref?}]|(i,dict)
eid,mid=c.add_edge(src,dst,polarity="activation",directness="direct",label=None,ptm=None,style="auto",port_src="auto",port_dst="auto",via=None,curve=0,weight=None,source_ref=None,eid=None)
#activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified
#direct|indirect|hypothetical; auto|straight|ortho|curve; auto|n|s|e|w
c.add_catalysis_to_edge(enz_id,edge_id,label=None,polarity="catalysis",style="curve",curve=0,source_ref=None)#pointer only; place enz at real cx,cy
c.add_cofactor_arc(edge_id,sub_lbl,prod_lbl,side="auto",radius=26)# "" for 1-sided
c.add_text_note(text,x,y,w=None,fs=11,color="#334155",bold=0,italic=0,align="start",bg=None,border=None)
c.add_conflict_callout(x,y,w,items,title="Notes & Data Conflicts")
c.add_diverging_bar_panel(x,y,w,h,items,title,metric_label="NES",vlim=None,letter=None,show_balance=0,summary_bullets=None)
c.add_matplotlib_panel(fig,x,y,w,h,panel_id="mpl",letter=None,title=None)
c.add_auto_legend(x=24,y=None,w=None,lang=None,extra_items=None,show_italic_rule=1)
c.add_decision("...");c.save("work/fig.svg","work/manifest.json")
t,r=se.load_svg(p);el=se.find_by_id(r,"id");els=se.find_text(r,"q")#lxml lossless
se.set_text(el,"t");se.set_attr(el,stroke="#B91C1C");se.set_style_prop(el,"fill","#FFF")
se.ensure_marker(r,mid,kind);se.set_edge_marker(r,el,marker_end=mid,stroke="#B91C1C")
se.add_ptm_badge(r,par,bid,"P",x,y,avoid_borders=[y1,y2]);se.save_svg_and_diff(t,orig,out,rec,notes)
se.edit_drawio(src,out,edits,rec)#set_label(id,label)|set_style(id,props|style)|set_geometry(id,x,y,width,height)|add_cell(id,label,x,y,w,h)|add_edge(id,source,target)|remove_cell(id)
# export: python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --out-dir /app/output [--stem s --run-script f --manifest m --intake i --diff-source s --edited-drawio d --status partial --preview-checked --decision d --uncertainty u --confirm-item c --extra-json x]
```
Self-contained Quick-Card (never read `SKILL_DIR` at runtime).
