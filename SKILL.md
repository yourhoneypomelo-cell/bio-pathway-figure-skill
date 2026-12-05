---
name: bio-pathway-figure
description: Build/edit bio pathway figures (SVG, draw.io, 300 DPI PNG, vector PDF, edit_record.json, result.json) from papers/tables/diagrams via 3-axis grammar & audit.
---

# Bio-Pathway Figure

## Rules (<=13 reqs; <=4 Blocked)
- Anti-Waste: <SKILL_DIR>=Base dir in <skill_resources>. NEVER ls <SKILL_DIR>, python --version, or read/grep scripts/*.py, palettes_and_motifs.json, --help via read/grep/pwsh/bash unless a call errors (add_* ignore **_extra). NEVER run python work/build_figure.py standalone (ALWAYS audit_export.py --run-script), pass --max-attempts>2, write finalize.py/verify_*.py, or ls/cat result.json/read_image after [FINAL_LOCKED_STOP_NOW] (metrics in [VERIFIED_OUTPUTS]).
- Honesty&Out(/app/output/): Ground in /input/+workorder; silently ignore wrong case.json domain. NEVER put rejected domains, OCR/pipeline notes, case_id, filenames, page refs, or snake_case on SVG/callouts (only in result.json exceptions/--decision). Status: complete|partial(missing aux/fallback/conflict)|blocked(corrupt/missing primary,no fake fig); emit .svg(+.drawio),300DPI .png,1p vector .pdf,edit_record.json,result.json(output_contract keys). 1-3 word labels; CJK/plots: Agg,unicode_minus=False,Noto Sans CJK SC/WenQuanYi Zen Hei/Microsoft YaHei/SimHei.

## Workflow (6 Steps)
1. Intake(parallel): intake.py + read case.json/task.md/figure-workorder.json/small .md/.csv; corrupt/missing primary->--mode blocked,stop.
2. Inspect(1 parallel turn): read FULL_TEXT/TABLES/PDF_PAGES from intake.py stdout (read_image key pages; skip intake_summary.json & ls work/intake).
3. Plan(>=10 nodes/rings/panels): 12-16 line work/plan.txt (rough zones only, NO pixel algebra).
4. Build(1 write): work/build_figure.py (Quick-Card; no raw XML; optional layout_recipes.md).
5. Checkpoint: audit_export.py --mode checkpoint --run-script work/build_figure.py ...
6. Verify&Seal: read_image(PREVIEW_PNG) ONCE->SEAL_CMD(<1s) or 1 polish+REPAIR_CMD->STOP on [FINAL_LOCKED_STOP_NOW].

## Grammar
- 3-Axis&Reactions: polarity x directness(direct solid/indirect dashed/hypothetical dotted) x PTM/LOF(ptm,lof); unresolved=unspecified. conversion=substrate->product only(NEVER enzyme/gene->metabolite); enzymes=add_catalysis_to_edge; cofactors=add_cofactor_arc. For coupled redox reactions catalyzed by one enzyme (A->B + C->D), attach the enzyme via add_catalysis_to_edge to the primary conversion and couple the co-reactant via add_cofactor_arc. Greek(α/β/γ).
- Membranes&Quant: Transporters/ectoenzymes ON membrane(add_receptor); archetype="peripheral"=inner-leaflet lipid-anchored; solutes through transporters; antibody_y=cognate antigen only. Panel B 60-75% height; align dual-state rows; merge synonyms; kind="gene" italic; WT polarity on lof=True; zero-centered RdBu_r(log2fc,quant_vlim)+is_na=True(hatch,not 0); add_conflict_callout=real conflicts only.

## Micro-Behaviors
- Canvas(1320,840)(content_top=72 w/ title+sub; fonts scale auto for 180mm print); add_panel hdr 30px->(x+12,y+42,w-24,h-54); add_compartment kind: extracellular|cytosol|nucleus|mitochondrion|er|golgi|vesicle|lysosome|generic.
- add_node: auto_size=True grows w(<=360)&h; log2fc auto-appends "{quant_label} ±x.xx" & is_na=True appends "NA"(no dup in sublabel). add_edge: auto-curves around intervening nodes; curve |c|<=1.2 frac or >1.2 px; polarity="unspecified"=gray arrowhead-free line.
- add_cofactor_arc(edge_id,"ATP","ADP",side="auto") takes label strings(not node IDs)&avoids overlaps; bc.distribute_row(ix,y,iw,n), bc.distribute_col(x,iy,ih,n), c.place_ring_enzymes(eids,specs,offset=76) avoid pixel/trig math.
- add_diverging_bar_panel=native SVG+<text>+SEM+NA hatch; add_text_note y=top edge; add_auto_legend auto-grows height, dedups neutralized swatches, hides colorbar w/o log2fc. Blockers=XML/defs,DOM clip/text-overlap,missing glyphs,edit badge-border,blank PNG/bad PDF,probe drift; ORPHAN_NODE/LOW_CONTRAST/EDGE_CROSSES_NODE/ENZYME_CONVERSION_MISUSE=+0 [WARN].

## Inline API Quick-Card
```python
import sys;sys.path.insert(0,"<SKILL_DIR>/scripts");import bio_canvas as bc,_svg_edit as se
# intake: python -B <SKILL_DIR>/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
# all add_*: compartment,species="human",source_ref=None
bc.layout_grid(x,y,w,h,cols,rows,pad_x=16,pad_y=16);bc.map_rdbu_r(val,vlim=3.5)#[r][c]=(cx,cy,cw,ch)
bc.distribute_row(ix,y,iw,n);bc.distribute_col(x,iy,ih,n)
c=bc.Canvas(width=1320,height=840,title="",subtitle="",case_id="",quant_vlim=3.5,quant_label="log2FC",lang="en")
c.add_panel(pid,title,x,y,w,h,letter=None);c.add_compartment(cid,label,x,y,w,h,kind="cytosol",dashed=0)
c.add_membrane(mid,x1,y1,x2,y2,thickness=20,label=None,style="bilayer")
c.add_cell(cid,label,x,y,w,h,kind="t_cell",membrane_thickness=11,row_label=None)
c.add_organelle(oid,label,x,y,w,h,kind="mitochondrion")#nucleus|er|golgi|vesicle
c.add_receptor(rid,label,cx,cy,w=130,h=46,orientation="h",archetype="single_pass",sublabel=None,log2fc=None,is_na=0,lof=0,ptm=None)
#h|v; single_pass|dimer|channel|gpcr|peripheral|antibody_y
c.add_node(nid,label,cx,cy,w=136,h=48,kind="protein",shape=None,sublabel=None,log2fc=None,is_na=0,lof=0,ptm=None,ptm_pos="ne",conflict=0,italic=None,auto_size=1)
#protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
c.add_dna_tss(did,gene_label,cx,cy,w=170,motif=None,log2fc=None,is_na=0)
c.add_domain_bar(bid,protein_label,x,y,w,length_aa,domains,sites=None,h=30)#(s,e,lbl,col);(pos,lbl,col)
nids,eids=c.add_cycle_nodes(prefix,items,cx,cy,rx,ry,start_deg=-90,clockwise=1,auto_edges=1,edge_polarity="conversion")#[{id,label,kind?,log2fc?,is_na?}]
c.place_ring_enzymes(eids,specs,offset=76)#[{id,label,log2fc?,is_na?}]|(i,dict)
eid,mid=c.add_edge(src,dst,polarity="activation",directness="direct",label=None,ptm=None,style="auto",port_src="auto",port_dst="auto",via=None,curve=0,eid=None)
#activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified
#direct|indirect|hypothetical; auto|straight|ortho|curve; auto|n|s|e|w
c.add_catalysis_to_edge(enz_id,edge_id,label=None,polarity="catalysis",style="curve",curve=0)
c.add_cofactor_arc(edge_id,sub_lbl,prod_lbl,side="auto",radius=26)
c.add_text_note(text,x,y,w=None,fs=11,color="#334155",bold=0,italic=0,align="start",bg=None,border=None)
c.add_conflict_callout(x,y,w,items,title="")
c.add_diverging_bar_panel(x,y,w,h,items,title,metric_label="NES",vlim=None,letter=None,show_balance=1,summary_bullets=None)#[{label,value,sem?,pval?,is_na?}]
c.add_matplotlib_panel(fig,x,y,w,h,panel_id="mpl",letter=None,title=None)
c.add_auto_legend(x=24,y=None,w=None,lang=None,extra_items=None,show_italic_rule=1)
c.add_decision("...");c.save("work/fig.svg","work/manifest.json")
t,r=se.load_svg(p);el=se.find_by_id(r,"id");se.find_text(r,"q")
se.set_text(el,"t");se.set_attr(el,stroke="#B91C1C");se.set_style_prop(el,"fill","#FFF")
se.ensure_marker(r,mid,kind);se.set_edge_marker(r,el,marker_end=mid,stroke="#B91C1C")
se.add_ptm_badge(r,par,bid,"P",x,y,avoid_borders=[y1,y2]);se.save_svg_and_diff(t,orig,out,rec,notes)
se.edit_drawio(src,out,edits,rec)#set_label|set_style|set_geometry|add_cell|add_edge|remove_cell
# export: python -B <SKILL_DIR>/scripts/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --out /app/output [--run-script f --manifest m --intake i --diff-source s --status partial --preview-checked --decision d --extra-json x]
```
Refs: references/{layout_recipes,bio_visual_grammar}.md, examples/*.md
