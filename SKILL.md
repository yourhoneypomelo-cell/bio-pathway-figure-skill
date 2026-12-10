---
name: bio-pathway-figure
description: Build or edit biological pathway figures (SVG, draw.io, PPTX, 300DPI PNG, PDF, edit_record.json, result.json) from papers, tables, or diagrams.
---

# Bio-Pathway Figure (v5.6.6)

## Contract & Scope
- **Scope:** `SKILL_DIR=/skills/weekly-skill`. Ground entities/PTMs/edges/values in `/input/`&workorder; ignore wrong `domain`. **Out-of-scope:** beautification, stats re-analysis, experimental design, manuscript rewriting. `source_ref=`/`default_source_ref=`.
- **Budget & Triage:** Cap `64`/`900s`/`16,384` tok. **NEVER** pre-solve pixel coords/font/char-width in thinking (`bio_canvas` auto-floors `>=6.0pt`). Dense (`>12` nodes/PDF): `<=32` core (`--exception` deferred); **TURN A** ONLY `work/pathway_data.py` (`ROWS`,`RECEPTORS`,`EDGES`,`DEFERRED`,`DECISIONS`; charts in `work/panel_b.py` `make_panel_b(w,h)`); **TURN B** `work/build_figure.py` (`<=65 LOC`, `place_rows`/`place_receptors`+`add_edge(style="auto")`)->checkpoint `/app/output` **FIRST** (before chart test PNGs); refine via `PREVIEW_PNG`(`dx`/`dy`/`via`).
- **Outputs (`/app/output/`):** `complete`|`partial`(missing/corrupt; `add_conflict_callout`+`--status partial`/`--exception`)|`blocked`. `.svg`(+`.drawio`/`.pptx`), 300DPI `.png`, 1p `.pdf`, `edit_record.json`, `result.json`.
- **Clean Canvas:** 1-3w labels (`sublabel` 3-letter PTMs `Ser33/Thr41`); UTF-8 CJK (no `&#...;`). No filenames/`case_id`/`endArrow=`/`mxCell`/`RdBu_r`/`vlim=`/wrong domains/**superseded draft errors** (`exceptions` only). `width<=1440`,`auto_size=True`; mpl `Agg`,`unicode_minus=False`,`>=10pt`.

## Workflow (7-12 Reqs; **NEVER** inspect/read/grep/ls/--help `scripts/*.py` unless error)
1. **Intake (ALL modes incl. `.drawio`/`.svg`):** Run `intake.py` FIRST + read `case.json`,`task.md`,`figure-workorder.json`,`.md`/`.csv`. `BLOCKED_MISSING_INPUT`->`BLOCKED_CMD`&stop.
2. **Inspect:** Read `PAPER_INDEX`/`FULL_TEXT`/`TABLES`/`PDF_PAGES` & `read_image` `work/pdf_pages/*.png`.
3. **Build/Edit:** Create: TURN A `pathway_data.py`->TURN B `build_figure.py` (no raw XML/`post.py`/`plan.txt`; `>=6.0pt`+legend). `.svg`: `_svg_edit`->`work/*.svg` (never `/app/output/*.svg`), inline `style=`+legend, PTM **INSIDE** `node-*` `<g>`, edge labels in bbox. `.drawio`: `se.edit_drawio`(`page=`)->`work/edited.drawio`, `--svg work/edited.drawio --diff-source /input/<orig>.drawio` (**NEVER** rebuild). `.pptx`: `se.edit_pptx`+SVG.
4. **Checkpoint:** `python -B` `audit_export.py --mode checkpoint --out-dir /app/output` FIRST (no scratch dirs; works WITHOUT `--manifest`; `--edited-drawio`/`--edited-pptx`; 7-key `result.json`). **NEVER** custom export/`rsvg-convert`/`cairosvg`/`crop_*.png`.
5. **Verify&Seal:** `read_image` `PREVIEW_PNG`. Clean->`SEAL_CMD`(`<1s`); else fix+`POLISH_CMD`/`REPAIR_CMD`, recheck,`SEAL_CMD`. **STOP** on `[FINAL_LOCKED_STOP_NOW]` (never edit `result.json`/`edit_record.json`).

## Grammar
- **3-Axis&Anatomy:** *polarity* x *directness*(solid/dashed/dotted) x *PTM/LOF*; unresolved=`unspecified`; `conversion`=sub->prod; enzymes=`add_catalysis_to_edge`; cofactors=`add_cofactor_arc`. Organelles in `cytosol`; receptors ON membrane (`place_receptors`). `family` vs `complex`; italic `gene`; WT polarity on `lof=True`.
- **4-Channel:** `log2fc=`(`RdBu_r`,`quant_vlim=`),`weight=`/`confidence=`,`size_scale=`,`significance=`,`is_na=True`. `add_auto_legend(y=None)` grows height.

## Inline API Quick-Card
```python
import sys;sys.path.insert(0,"/skills/weekly-skill/scripts");import bio_canvas as bc,_svg_edit as se
#intake: python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
fl,tx=bc.map_rdbu_r(val,vlim=3.5)
c=bc.Canvas(width=1200,height=840,title="",subtitle="",case_id="",quant_vlim=3.5,quant_label="log2FC",lang="en",default_source_ref=None)
r=c.add_panel(pid,title,x,y,w,h,letter=None)#->(ix,iy,iw,ih)
r=c.add_compartment(cid,label,x,y,w,h,kind="cytosol",dashed=False)#extracellular|cytosol|nucleus|er|golgi|vesicle|lysosome
c.add_membrane(mid,x1,y1,x2,y2,thickness=20,label=None,style="bilayer")
r=c.add_cell(cid,label,x,y,w,h,kind="t_cell",membrane_thickness=11,row_label=None)#t_cell|tumor_cell|treg_cell|macrophage|stromal|epithelial
r=c.add_organelle(oid,label,x,y,w,h,kind="mitochondrion")#nucleus|er|golgi|vesicle|lysosome
pos=c.place_rows(rect,rows,h=46,gap_x=16,gap_y=18)#rows=[[(id,lbl,{kind,ptm,log2fc,dx,dy})|None]];dna_tss
pos=c.place_receptors(mid,items,pad=28)#items=[(id,lbl,{archetype,facing,log2fc})|None]
c.add_receptor(rid,label,cx,cy,w=130,h=46,orientation="h",archetype="dimer",sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,compartment=None,source_ref=None,facing=None)#single_pass|dimer|channel|gpcr|peripheral|antibody_y
c.add_node(nid,label,cx,cy,w=136,h=48,kind="protein",shape=None,sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,ptm_pos="ne",conflict=False,italic=None,auto_size=True,compartment=None,species="human",significance=None,size_scale=None,source_ref=None)
#protein|family|complex|receptor|kinase|enzyme|phosphatase|tf|gene|metabolite|drug|cytokine|process|cell
c.add_dna_tss(did,gene_label,cx,cy,w=170,motif=None,log2fc=None,is_na=False,compartment=None,species="human",source_ref=None)
c.add_domain_bar(bid,protein_label,x,y,w,length_aa,domains,sites=None,h=30,source_ref=None)
nids,eids=c.add_cycle_nodes(prefix,items,cx,cy,rx,ry,start_deg=-90,clockwise=1,auto_edges=1,edge_polarity="conversion",compartment=None)
c.place_ring_enzymes(eids,specs,offset=76,compartment=None)
eid,mid=c.add_edge(src,dst,polarity="activation",directness="direct",label=None,ptm=None,style="auto",port_src="auto",port_dst="auto",via=None,curve=0,weight=None,confidence=None,source_ref=None,eid=None)
#activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified;direct|indirect|hypothetical;auto|straight|ortho|curve;port:n|s|e|w;via=[]
c.add_catalysis_to_edge(enz_id,edge_id,label=None,polarity="catalysis",style="curve",curve=0,source_ref=None)
c.add_cofactor_arc(edge_id,sub_lbl,prod_lbl,side="auto",radius=26)
c.add_text_note(text,x,y=None,w=None,fs=11,color="#334155",bold=0,italic=0,align="start",bg=None,border=None,halo=0)
c.add_conflict_callout(x,y,w,items,title="Notes & Data Conflicts")
c.add_diverging_bar_panel(x,y,w,h,items,title,metric_label="NES",vlim=None,letter=None,show_balance=0,summary_bullets=None)
c.add_matplotlib_panel(fig,x,y,w,h,panel_id="mpl",letter=None,title=None)
c.add_auto_legend(x=24,y=None,w=None,lang=None,extra_items=None,show_italic_rule=None)
c.add_decision("...");c.save("work/fig.svg","work/manifest.json")
t,r=se.load_svg(p);el=se.find_by_id(r,"id");els=se.find_text(r,"q");se.set_text(el,"t");se.set_attr(el,stroke="#B91C1C");se.set_style_prop(el,"fill","#FFF")
se.ensure_marker(r,mid,kind);se.set_edge_marker(r,el,marker_end=mid,stroke="#B91C1C");se.add_ptm_badge(r,par,bid,"P",x,y,avoid_borders=[y1,y2]);se.save_svg_and_diff(t,orig,out,rec,notes)
se.edit_drawio(src,out,edits,record_path=None)#set_label|set_style|set_geometry|add_cell|add_edge|remove_cell:{page,id,label,props,x,y,width,height,source,target,waypoints}
se.edit_pptx(src,out,edits,record_path=None)#replace_text|replace_font|set_table_cell|set_connector|italicize_text:{slide,find,replace,table,row,col,text,shape,color,dash,arrow_end:"none",tokens}
#export: python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --out-dir /app/output [--stem --run-script --manifest --intake --diff-source --edited-drawio --edited-pptx --status --preview-checked --decision --uncertainty --exception --extra-json]
```
