---
name: bio-pathway-figure
description: Build/edit bio pathway figures (SVG, draw.io, 300DPI PNG, PDF, edit_record.json, result.json) from papers/tables/diagrams with 3-axis grammar & 4-channel audit.
---

# Bio-Pathway Figure

## Contract
- **Sources:** `SKILL_DIR=/skills/weekly-skill` (or `Base dir`). Ground entities/PTMs/edges/values in `/input/` & workorder; ignore wrong `domain`. Pass `source_ref=` (`"p3 Fig2"`, `"quant.csv"`) or `default_source_ref=`.
- **Status (`/app/output/`):** `complete` | `partial` (missing aux/fallback/conflict -> `add_conflict_callout` + `--status partial` / `exceptions`) | `blocked` (corrupt/missing primary; no fake fig). Emit `.svg` (+ `.drawio`), 300DPI `.png`, 1p `.pdf`, `edit_record.json`, `result.json`.
- **Text/CJK:** 1-3w labels (`sublabel` = sites/aliases); no `case_id`/filenames/page refs/palettes/OCR/`snake_case` on SVG/callouts (use `exceptions` / `--decision`). Plots: `Agg`, `unicode_minus=False`, `figsize=(ew/96, eh/96)`, `Noto Sans CJK SC` / `SimHei`.

## Workflow
1. **Intake (parallel):** ALWAYS run `intake.py` + read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD` & stop.
2. **Inspect:** Read `PAPER_INDEX` (`>=3p` PDFs), `FULL_TEXT` / `KEY_SECTIONS` / `TABLES` / `PDF_PAGES` (`intake_summary.json` if `[TRUNC`); `read_image` key `work/pdf_pages/*.png`.
3. **Draft-Fast:** Plan `<=15` lines (zones; `1320-1520px` canvas, avoid sparse `2000px` for crisp text) - **NEVER** ray-trace before v1; use `distribute_row` / `add_nodes` / `add_edges` (~70-130 LOC, 1 write; `c.raw(layer, xml)` ok for custom/anatomical accents; no `plan.txt`) & refine via `PREVIEW_PNG`. **NEVER** `ls`/`glob` `SKILL_DIR`, `python -c inspect`, or read/grep `scripts/*.py` (incl. `pwsh`/`bash`), `palettes_and_motifs.json`, `--help` unless errored (`add_*` ignore `**_extra`). On errors, patch ONLY 1-5 lines - **NEVER** rewrite `build_figure.py`!
4. **3-Call Seal (`ALWAYS python -B`):** `checkpoint` v1 (`--mode checkpoint --run-script work/build_figure.py`; Edit: `--diff-source`, `--edit-log`; **NEVER** standalone `build_figure` / `probe*` / `inspect*` / `crop*` / `verify*`) -> `read_image(PREVIEW_PNG)` -> batch polish in `1 write` or `<=2 edits` (NEVER 10-15 sequential 1-hunk edits) + `POLISH_CMD` / `REPAIR_CMD` + `read_image` -> **ALWAYS** run `SEAL_CMD` (`--mode final --preview-checked`, `<1s`) -> **STOP** on `[SEALED]`. **NEVER** double-`checkpoint` w/o `--mode final`, create `work2/`, or read/edit `output/result.json`.

## Grammar
- **3-Axis:** *polarity* (marker + color) × *directness* (solid/dashed/dotted) × *PTM/LOF* (`ptm`, `lof`); unresolved = `unspecified`. `conversion` = substrate -> product; enzymes = `add_catalysis_to_edge`; cofactors = `add_cofactor_arc` (`""` 1-sided).
- **Membranes/Layout:** Transporters/ectoenzymes ON membrane (`add_receptor`); solutes *through* them; `antibody_y` in cleft -> cognate edge/antigen (`>=140px` cleft, `>=36px` gap); antiparallel toggle (`0` X-crossings). Align dual-state rows; merge synonyms; italic `kind="gene"`; WT polarity if `lof=True`; use `layout_grid` / `place_ring_enzymes`.
- **4-Channel/Auto:** `log2fc=` (`RdBu_r`, `quant_vlim=`), `weight=` / `size_scale=` / `significance=`, `is_na=True` (hatch, not `0`); `compartment=None` auto-infers; `add_auto_legend(y=None)` grows; `add_diverging_bar_panel` auto-nests; `add_conflict_callout` -> `exceptions` / `uncertainty` / `human_confirmation_items`.

## Inline API Quick-Card
```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts"); import bio_canvas as bc, _svg_edit as se
# intake: python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
bc.layout_grid(x,y,w,h,cols,rows,pad_x=16,pad_y=16) # [r][c]=(cx,cy,cw,ch); bc.map_rdbu_r(v,vlim=3.5)
bc.distribute_row(ix,y,iw,n); bc.distribute_col(x,iy,ih,n) # -> [(x,y)]
c = bc.Canvas(1400,900,title="",subtitle="",case_id="",quant_vlim=3.5,quant_label="log2FC",lang="en",default_source_ref=None) # c.content_top (float prop, NOT method)
c.add_panel(pid,title,x,y,w,h,letter=None) # -> (ix,iy,iw,ih)
c.add_compartment(cid,lbl,x,y,w,h,kind="cytosol",dashed=0) # extracellular | cytosol | nucleus | er | golgi | vesicle | lysosome
c.add_membrane(mid,x1,y1,x2,y2,thickness=20,label=None)
c.add_cell(cid,lbl,x,y,w,h,kind="t_cell",row_label=None,source_ref=None) # t_cell | treg_cell | macrophage | tumor_cell | stromal_cell | epithelial_cell
c.add_organelle(oid,lbl,x,y,w,h,kind="mitochondrion",source_ref=None) # mitochondrion | nucleus | er | golgi | vesicle | lysosome
c.add_receptor(rid,lbl,cx,cy,w=130,h=46,orientation="auto",archetype="dimer",sublabel=None,log2fc=None,is_na=0,lof=0,ptm=None,source_ref=None)
# auto | h | v | v_left | h_down; single_pass | dimer | channel | gpcr | peripheral | antibody_y
c.add_node(nid,lbl,cx,cy,w=136,h=48,kind="protein",sublabel=None,log2fc=None,is_na=0,lof=0,ptm=None,conflict=0,size_scale=None,significance=None,source_ref=None)
# protein | receptor | kinase | enzyme | phosphatase | tf | gene | complex | metabolite | drug | cytokine | process | cell
c.add_nodes(specs,**defaults) # [(id,lbl,cx,cy,{kw}) | (id,lbl,(x,y),{kw}) | {id,label,cx,cy,...}]
c.add_dna_tss(did,gene,cx,cy,w=170,motif=None,log2fc=None,is_na=0,species="human",source_ref=None)
c.add_domain_bar(bid,lbl,x,y,w,len_aa,domains,sites=None,h=30,source_ref=None) # (s,e,lbl,col); (pos,lbl[,col])
_,eids = c.add_cycle_nodes(pfx,items,cx,cy,rx,ry,start_deg=-90,clockwise=1,edge_polarity="conversion") # eids[i]
c.place_ring_enzymes(eids,specs,offset=76) # [{id,label,log2fc?,source_ref?}] | (i,dict)
e1,_ = c.add_edge(src,dst,polarity="activation",directness="direct",label=None,ptm=None,style="auto",port_src="auto",port_dst="auto",via=None,curve=0,weight=None,eid="e1",source_ref=None) # dst = nid | eid
# activation | inhibition | catalysis | conversion | reversible | binding | recruitment | translocation | cleavage | unspecified
# direct | indirect | hypothetical; auto | straight | ortho | curve; auto | n | s | e | w
c.add_edges(specs,**defaults) # [(src,dst,pol,{kw}) | {src,dst,polarity,...}]
c.add_catalysis_to_edge(enz_id,e1,label=None,polarity="catalysis",source_ref=None)
c.add_cofactor_arc(e1,sub,prod,side="auto",radius=26) # "" 1-sided
c.add_text_note(txt,x,y,w=None,fs=11,bold=0,bg=None)
c.add_conflict_callout(x,y,w,items,title="Conflicts")
c.add_diverging_bar_panel(x,y,w,h,items,title,metric_label="NES",vlim=None,letter=None,summary_bullets=None,source_ref=None) # items=[{label,value,sem?,pval?,is_na?}]
c.add_matplotlib_panel(fig,x,y,w,h,panel_id="mpl",letter=None,title=None)
c.add_auto_legend(x=24,y=None,w=None,lang=None,extra_items=None)
c.raw(layer,xml); c.add_decision("..."); c.save("work/fig.svg","work/manifest.json")
t,r = se.load_svg(p); el = se.find_by_id(r,"id"); se.find_text(r,"q"); se.set_text(el,"t"); se.set_attr(el,stroke=c); se.set_style_prop(el,"fill",c)
se.ensure_marker(r,mid,k); se.set_edge_marker(r,el,marker_end=mid,stroke=c); se.add_ptm_badge(r,par,bid,"P",x,y,avoid_borders=[y1]); se.save_svg_and_diff(t,orig,out,rec,notes)
se.edit_drawio(src,out,edits,rec) # set_label | set_style | set_geometry | add_cell | add_edge | remove_cell
# export: python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --out-dir /app/output [--run-script --manifest --intake --diff-source --edit-log --edited-drawio --status partial --preview-checked --decision --uncertainty --confirm-item --extra-json]
```
Refs: `references/{layout_recipes,bio_visual_grammar}.md`, `examples/*.md`.
