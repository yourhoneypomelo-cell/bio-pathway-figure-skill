---
name: bio-pathway-figure
description: Build or surgically edit bio pathway figures (SVG, draw.io, PPTX, 300 DPI PNG, vector PDF, edit_record.json, result.json) from papers, tables, or diagrams using 3-axis grammar, 4-channel encoding, and audit.
---

# Bio-Pathway Figure

## Contract & Honesty
- **Sources:** `SKILL_DIR=/skills/weekly-skill` (or `Base dir`). Ground entities/PTMs/edges/values in `/input/`; ignore wrong `domain` (`DOMAIN_MISMATCH`); out-of-scope: stats/manuscript. Pass `source_ref=`/`default_source_ref=`.
- **Outputs (`/app/output/`):** `complete` | `partial` (missing aux/conflict -> `add_conflict_callout` + `--status partial`) | `blocked` (corrupt/missing primary, no fake fig). Emit `.svg` (+`.drawio`/`.pptx`), 300 DPI `.png`, 1p `.pdf`, `edit_record.json`, `result.json` (`output_contract`).
- **Text/CJK:** 1-3w labels (`sublabel` sites/aliases); NEVER quote wrong draft text or print `case_id`/filenames/page refs/wrong domains/`snake_case` on SVG. Plots: `Agg`, `unicode_minus=False`, `figsize=(ew/96,eh/96)`, `Noto Sans CJK SC`/`WenQuanYi Micro Hei`.

## Workflow (7-12 Reqs; 64/900s)
1. **Intake:** Run `intake.py` + read `case.json`, `task.md`, workorder. `MODE=BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD` & stop.
2. **Inspect:** Read `PAPER_INDEX`/`FULL_TEXT`/`KEY_SECTIONS`/`TABLES`/`PDF_PAGES` (`work/intake_summary.json` if `[TRUNC`); `read_image` key `work/pdf_pages/*.png`.
3. **Build:** Write final `work/build_figure.py` (no `smoke.py`; heavy mpl -> `work/panel_b.py`). **16,384 cap includes thinking:** brief thinking; no code/coord rehearsal (`write()` early; dense papers: `stack_zones`+`place_zone`). **NEVER** `ls`/`glob`/`read`/`grep`/`--help` `SKILL_DIR`/`scripts/*.py` unless error (`add_*` ignore `**_extra`).
4. **Checkpoint:** Finish edits (`edit_pptx`->`--edited-pptx`) BEFORE `python -B audit_export.py --mode checkpoint --out-dir /app/output --run-script ...` (**NEVER** standalone `build_figure.py`/`probe*.py`/`crop*.png`/`verify*.py`, temp `--out-dir /app/work/chk*`, or manual `result.json`).
5. **Verify & Seal:** `read_image` `PREVIEW_PNG` once. Clean -> `SEAL_CMD` (`<1s`); else 1 fix + `POLISH_CMD`/`REPAIR_CMD`, inspect `PREVIEW_PNG`, `SEAL_CMD`. **STOP** on `[FINAL_LOCKED_STOP_NOW]` (**NEVER** read/edit `output/result.json` or re-run `audit_export`).

## Grammar
- **3-Axis:** *polarity* x *directness* (solid/dashed/dotted) x *PTM/LOF*; unresolved=`unspecified`. `conversion`=substrate->product; enzymes via `add_catalysis_to_edge`; cofactors via `add_cofactor_arc(eid,sub,prod)`.
- **Topology:** Transporters/ectoenzymes ON membrane (`add_receptor`); solutes *through* transporters; `antibody_y` -> cognate antigen only. Merge synonyms; italicize genes (`kind="gene"`, 6-species casing); `shape="family"` vs `"complex"`; WT polarity on `lof=True`; triage `<=35` core nodes.
- **4-Channel:** `log2fc=` (`RdBu_r`, `quant_vlim=`), `weight=` (edge width), `size_scale=` (node size), `significance=` (stars), `is_na=True` (hatch). `compartment=None` auto-infers. `add_auto_legend(y=None)` grows height; `add_conflict_callout` for real conflicts only.

## Inline API Quick-Card
```python
import sys;sys.path.insert(0,"/skills/weekly-skill/scripts");import bio_canvas as bc,_svg_edit as se
# intake: python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
g=bc.layout_grid(x,y,w,h,cols,rows,pad_x=16,pad_y=16);fl,tx=bc.map_rdbu_r(val,vlim=3.5);pts=bc.distribute_row(ix,y,iw,n);ys=bc.distribute_col(x,iy,ih,n)#[(cx,cy),...]
c=bc.Canvas(width=1320,height=840,title="",subtitle="",case_id="",quant_vlim=3.5,quant_label="log2FC",lang="en",default_source_ref=None)
z=c.stack_zones(x,y,w,h,[("ec","Extracellular","extracellular",1),("pm","Membrane","membrane",20),("cy","Cytosol","cytosol",2.5),("nu","Nucleus","nucleus",1.3)],gap=12)#->{id:(ix,iy,iw,ih)}
pos=c.place_zone(z["cy"],[[dict(id="a",label="A",kind="kinase"),dict(id="b",label="B")]])#->{id:(cx,cy)}
r=c.add_panel(pid,title,x,y,w,h,letter=None);r=c.add_compartment(cid,label,x,y,w,h,kind="cytosol",dashed=False)#extracellular|cytosol|nucleus|er|golgi|vesicle|lysosome
c.add_membrane(mid,x1,y1,x2,y2,thickness=20,label=None,style="bilayer");r=c.add_cell(cid,label,x,y,w,h,kind="t_cell",membrane_thickness=11,row_label=None)
r=c.add_organelle(oid,label,x,y,w,h,kind="mitochondrion")#nucleus|er|golgi|vesicle|lysosome
c.add_receptor(rid,label,cx,cy,w=130,h=46,orientation="h",archetype="dimer",sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,compartment=None,source_ref=None)#h|v; single_pass|dimer|channel|gpcr|peripheral|antibody_y
c.add_node(nid,label,cx,cy,w=136,h=48,kind="protein",shape=None,sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,ptm_pos="ne",conflict=False,italic=None,auto_size=True,compartment=None,species="human",size_scale=None,significance=None,source_ref=None)#protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|family|metabolite|drug|cytokine|process|cell
c.add_dna_tss(did,gene_label,cx,cy,w=170,motif=None,log2fc=None,is_na=False,compartment=None,species="human",source_ref=None)
c.add_domain_bar(bid,protein_label,x,y,w,length_aa,domains,sites=None,h=30,source_ref=None)#(s,e,lbl,col);(pos,lbl,col)
nids,eids=c.add_cycle_nodes(prefix,items,cx,cy,rx,ry,start_deg=-90,clockwise=1,auto_edges=1,edge_polarity="conversion",compartment=None);c.place_ring_enzymes(eids,specs,offset=76,compartment=None)
eid,mid=c.add_edge(src,dst,polarity="activation",directness="direct",label=None,ptm=None,style="auto",port_src="auto",port_dst="auto",via=None,curve=0,weight=None,source_ref=None,eid=None)#activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified; direct|indirect|hypothetical; auto|straight|ortho|curve
c.add_catalysis_to_edge(enz_id,edge_id,label=None,polarity="catalysis",style="curve",curve=0,source_ref=None);c.add_cofactor_arc(edge_id,sub_lbl,prod_lbl,side="auto",radius=26)
c.add_text_note(text,x,y,w=None,fs=11,color="#334155",bold=0,italic=0,align="start",bg=None,border=None);c.add_conflict_callout(x,y,w,items,title="Notes & Data Conflicts")
c.add_diverging_bar_panel(x,y,w,h,items,title,metric_label="NES",vlim=None,letter=None,show_balance=1,summary_bullets=None)#items:[(lbl,val,sig?)]
c.add_matplotlib_panel(fig,x,y,w,h,panel_id="mpl",letter=None,title=None);c.add_auto_legend(x=24,y=None,w=None,lang=None,extra_items=None,show_italic_rule=None);c.add_decision("...");c.save("work/fig.svg","work/manifest.json")
t,r=se.load_svg(p);el=se.find_by_id(r,"id");els=se.find_text(r,"q");se.set_text(el,"t");se.set_attr(el,stroke="#B91C1C");se.set_style_prop(el,"fill","#FFF");se.ensure_marker(r,mid,kind);se.set_edge_marker(r,el,marker_end=mid,stroke="#B91C1C");se.add_ptm_badge(r,par,bid,"P",x,y,avoid_borders=[y1,y2]);se.save_svg_and_diff(t,orig,out,rec,notes)
se.edit_drawio(src,out,edits,rec)#page?;set_label(id,label)|set_style(id,props|style)|set_geometry(id,x,y,width,height)|add_cell(id,label,x,y,w,h)|add_edge(id,source,target)|remove_cell(id)
se.edit_pptx(src,out,edits,rec)#replace_text(slide,find,replace)|replace_font(find,replace)|set_table_cell(slide,row,col,text)|set_connector(slide,shape,color,dash,arrow_end)|italicize_text(slide,tokens)
# export: python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --out-dir /app/output [--run-script f --manifest m --intake i --diff-source s --edited-drawio d --edited-pptx p --status partial --preview-checked --decision d --uncertainty u --confirm-item c --extra-json @f]
```
Refs: `references/{layout_recipes,bio_visual_grammar}.md`, `examples/*.md` (on err).
