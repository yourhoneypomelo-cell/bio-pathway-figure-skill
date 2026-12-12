---
name: bio-pathway-figure
description: Build or surgically edit bio pathway figures (SVG, draw.io, 300 DPI PNG, vector PDF, edit_record.json, result.json) from papers, tables, or diagrams using 3-axis grammar, 4-channel encoding, and audit.
---

# Bio-Pathway Figure

## Contract & Honesty
- **Sources & Scope:** `SKILL_DIR=/skills/weekly-skill` (or `<skill_resources>` base). Ground entities/PTMs/compartments/edges/values in `/input/` & `figure-workorder.json`; ignore wrong `domain`; pass terse `source_ref=` (`default_source_ref=`). Out-of-scope: no fabricated stats, experiment design, or aesthetic beautification; overcrowded (>30 nodes) -> core backbone/split panels. Budget: 64 reqs / 900s / 16,384 tokens.
- **Outputs (`/app/output/`):** `complete` | `partial` (missing aux/conflict -> `add_conflict_callout` + `--status partial`) | `blocked` (corrupt/missing primary -> `BLOCKED_CMD`). Emit `.svg` (+`.drawio`/`.pptx`), 300 DPI `.png`, 1p `.pdf`, `edit_record.json`, `result.json` (`output_contract` keys only).
- **Text & CJK:** 1-3w labels (`sublabel` for sites/aliases); keep `case_id`, filenames, page refs, palettes, wrong domains, draft-error quotes, OCR notes, `snake_case` off SVG/slides/callouts (`exceptions`/`--decision`). Plots/CJK: `Agg`, `unicode_minus=False`, `figsize=(ew/96,eh/96)`, `Noto Sans CJK SC`/`WenQuanYi Zen Hei`/`SimHei`.

## Workflow (7-12 Requests)
1. **Intake (parallel):** Run `intake.py` + read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `MODE=BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD` and stop.
2. **Inspect:** Read `PAPER_INDEX`/`FULL_TEXT`/`KEY_SECTIONS`/`TABLES`/`PDF_PAGES`/`PPTX_SLIDES` (`work/intake_summary.json` if `[TRUNC`); `read_image` key `work/pdf_pages/*.png`. Read <=4 key slices then write `work/pathway_data.py` by step <=8.
3. **Build:** Simple/edit (`<=12` nodes): write `work/build_figure.py` (~80-150 LOC) in 1 write. Dense/multi-panel (`>12` nodes, `>=2` panels, or matplotlib plot): split into **2 small writes** (`work/pathway_data.py` or `work/panel_b.py` first, then `work/build_figure.py` `<=100` LOC). **16,384 cap includes thinking:** NEVER ray-trace pixel/box intersections or rehearse code in thinking — place rough `layout_grid`/`distribute_row` slots fast and refine from `PREVIEW_PNG`. **NEVER** `ls`/`glob`/`read`/`grep`/`--help` `SKILL_DIR` (`scripts/`, `references/`, `examples/`) unless a call errors (`add_*` ignore `**_extra`).
4. **Checkpoint (FIRST Render):** ALWAYS `python -B`. Run `audit_export.py --mode checkpoint --run-script work/build_figure.py ...` FIRST to generate & render (ALL Edit tasks MUST pass `--diff-source /input/<orig> [--edited-drawio|--edited-pptx] --edit-log work/edit_record.json`; **NEVER** hand-write `output/result.json` or run standalone `build_figure.py`/`rsvg-convert`/crop/probe scripts; `.drawio` auto-renders PNG/PDF).
5. **Verify & Seal:** `read_image` `PREVIEW_PNG` once. Clean (`defects=0`) -> `SEAL_CMD` (`<1s`); else <=1 batched fix + `POLISH_CMD`/`REPAIR_CMD`, inspect, then `SEAL_CMD` (never >2 renders or switch `--out`). **STOP** on `[FINAL_LOCKED_STOP_NOW]` (**NEVER** edit `output/result.json` or `.audit_context.json`).

## Grammar
- **3-Axis & Reactions:** *polarity* (marker+color) x *directness* (solid/dashed/dotted) x *PTM/LOF* (`ptm`,`lof`); unresolved=`unspecified`. `conversion`=substrate->product only; enzymes via `add_catalysis_to_edge`; cofactors via `add_cofactor_arc(eid,sub,prod)` (`""` for 1-sided).
- **Membranes & Layout:** Transporters/ectoenzymes ON membrane (`add_receptor`); solutes *through* transporters; `antibody_y` -> cognate antigen only. Align dual-state rows; merge synonyms; italic genes (`kind="gene"`); `kind="family"` (`stacked_rect`); WT polarity on `lof=True`. Use `layout_grid`, `distribute_row`/`col`, `place_ring_enzymes`.
- **4-Channel & Auto:** `log2fc=` (`RdBu_r`, `quant_vlim=`), `weight=`/`size_scale=`, `significance=`, `is_na=True` (hatch). `compartment=None` auto-infers container. `add_auto_legend(y=None)` grows height; `add_diverging_bar_panel` auto-nests; `add_conflict_callout` (`is_conflict=0` for notes).

## Inline API Quick-Card
```python
import sys;sys.path.insert(0,"/skills/weekly-skill/scripts");import bio_canvas as bc,_svg_edit as se
# intake: cd /app && python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
g=bc.layout_grid(x,y,w,h,cols,rows,pad_x=16,pad_y=16);fl,tx=bc.map_rdbu_r(val,vlim=3.5)#[r][c]=(cx,cy,cw,ch)
pts=bc.distribute_row(ix,y,iw,n);pts=bc.distribute_col(x,iy,ih,n)#[(x,y),...]
c=bc.Canvas(width=1320,height=840,title="",subtitle="",case_id="",quant_vlim=3.5,quant_label="log2FC",lang="en",default_source_ref=None)
r=c.add_panel(pid,title,x,y,w,h,letter=None)#->(ix,iy,iw,ih)
r=c.add_compartment(cid,label,x,y,w,h,kind="cytosol",dashed=False)#extracellular|cytosol|nucleus|er|golgi|vesicle|lysosome
c.add_membrane(mid,x1,y1,x2,y2,thickness=20,label=None,style="bilayer")
r=c.add_cell(cid,label,x,y,w,h,kind="t_cell",membrane_thickness=11,row_label=None)#t_cell|tumor|treg|stromal|epithelial|mac|myeloid
r=c.add_organelle(oid,label,x,y,w,h,kind="mitochondrion")#nucleus|er|golgi|vesicle
c.add_receptor(rid,label,cx,cy=None,w=130,h=46,orientation="h",archetype="dimer",sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,compartment=None,source_ref=None)
#h|v; single_pass|dimer|channel|gpcr|peripheral|antibody_y
c.add_node(nid,label,cx,cy=None,w=136,h=48,kind="protein",shape=None,sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,ptm_pos="ne",conflict=False,italic=None,auto_size=True,compartment=None,species="human",weight=None,significance=None,fill=None,stroke=None,source_ref=None)
#protein|family|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
c.add_dna_tss(did,gene_label,cx,cy=None,w=170,motif=None,log2fc=None,is_na=False,compartment=None,species="human",source_ref=None)
c.add_domain_bar(bid,protein_label,x,y,w,length_aa,domains,sites=None,h=30,source_ref=None)#(s,e,lbl,col);(pos,lbl,col)
nids,eids=c.add_cycle_nodes(prefix,items,cx,cy,rx,ry,start_deg=-90,clockwise=1,auto_edges=1,edge_polarity="conversion",compartment=None)
c.place_ring_enzymes(eids,specs,offset=76,compartment=None)# [{id,label,log2fc?,source_ref?}]|(i,dict)
eid,mid=c.add_edge(src,dst,polarity="activation",directness="direct",label=None,ptm=None,style="auto",port_src="auto",port_dst="auto",via=None,curve=0,weight=None,source_ref=None,eid=None)
#activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified
#direct|indirect|hypothetical; auto|straight|ortho|curve; auto|n|s|e|w
c.add_catalysis_to_edge(enz_id,edge_id,label=None,polarity="catalysis",style="curve",curve=0,source_ref=None)
c.add_cofactor_arc(edge_id,sub_lbl,prod_lbl,side="auto",radius=26)# "" for 1-sided
c.add_text_note(text,x,y=None,w=None,fs=11,color="#334155",bold=0,italic=0,align="start",bg=None,border=None)#start|center|end
c.add_conflict_callout(x,y,w,items,title="Notes & Data Conflicts",is_conflict=None)
c.add_diverging_bar_panel(x,y,w,h,items,title,metric_label="NES",vlim=None,letter=None,show_balance=0,summary_bullets=None)#dict|(lbl,val,sig?)
c.add_matplotlib_panel(fig,x,y,w,h,panel_id="mpl",letter=None,title=None)
c.add_auto_legend(x=24,y=None,w=None,lang=None,extra_items=None,show_italic_rule=1)
c.add_decision("...");c.save("work/fig.svg","work/manifest.json")
t,r=se.load_svg(p);el=se.find_by_id(r,"id");els=se.find_text(r,"q")
se.set_text(el,"t");se.set_attr(el,stroke="#B91C1C");se.set_style_prop(el,"fill","#FFF")
se.ensure_marker(r,mid,kind);se.set_edge_marker(r,el,marker_end=mid,stroke="#B91C1C")
se.add_ptm_badge(r,par,bid,"P",x,y,avoid_borders=[y1,y2]);se.save_svg_and_diff(t,orig,out,rec,notes)
se.edit_drawio(src,out,edits,rec)#page=opt;set_label(id,label)|set_style(id,props;T-bar:endArrow=dash;endFill=0)|set_geometry(id,x,y,width,height)|add_cell(id,label,x,y,w,h)|add_edge(id,source,target)|remove_cell(id)
se.edit_pptx(src,out,edits,rec)#replace_text(old,new,slide?)|italicize_genes(tokens,slide?); surgical only, never rebuild slides
# export: python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --out-dir /app/output [--run-script f --manifest m --intake i --diff-source s --edited-drawio d --edited-pptx p --edit-log work/edit_record.json --status partial --preview-checked --decision d --uncertainty u --confirm-item c --extra-json '@work/extra.json'] #merges content_map/exceptions/status w/ --edited-pptx/--edited-drawio
```
Refs: `references/{layout_recipes,bio_visual_grammar,palettes_and_motifs.json}`, `examples/*.md`.
