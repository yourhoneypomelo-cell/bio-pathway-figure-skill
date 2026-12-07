---
name: bio-pathway-figure
description: Create/edit bio pathway diagrams & charts (SVG, draw.io, 300 DPI PNG, 1p PDF, result.json) via BioDiagram constraint solver, semantic svg_kit, chart_kit & audit.
---

# Bio-Pathway Figure
## Contract
- Ground entities, PTMs, compartments, polarities & values in `/input/` & `figure-workorder.json`; ignore wrong `domain`. Root: `/skills/weekly-skill`.
- Status (`/app/output/`): `complete`|`partial` (gap/conflict/Tier-6)|`blocked` (missing/corrupt input). `audit_export.py` writes `.png`/`.pdf`/`edit_record.json`/`result.json` (never hand-edit).
- **Clean canvas:** No filenames, `p3/p9`, `case_id`, `RdBu_r`, `vlim`, `endArrow=`, `300 DPI`, `E1-E4`, `mxCell`, `notes §`, `status=partial`, `状态: partial`, `详见 exceptions`, `源保真修订`, `本图状态`, `工单`, `文本-CSV`, `元数据`, `仅执行修订`, `same entity`, `snake_case`; use `sr=`/`data-*`/`meta`.
- **ZERO `(x,y)` CoT (`<=150w`/turn, `16K=0`):** Use `BioDiagram`+`chart_kit`. **1 file/turn (`<=120L`):** `work/plan.json` (`<=45L`, 0 coords) -> `work/charts.py` (`>=2` charts) -> `work/build.py` (edit: `work/edit_src.py`).

## Workflow
1. **Intake:** `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `BLOCKED_MISSING_INPUT`->`BLOCKED_CMD` & stop.
2. **Inspect:** `>=3p` PDFs: `paper_index.md`, slice `full_text.txt`, `read_image` key `PDF_PAGES`/`DOC_MEDIA`.
3. **Build v1 (1 file/turn, 0 manual coords):**
   - **3a (OWN TURN, <=150w CoT):** `write(work/plan.json)` ONLY (entities, `species`, `aliases`, compartments, polarities, values, conflicts; 0 coords).
   - **3b (`chart_kit`):** 8 builders->`(fig,ax)` (`line_or_dose` for curves, 0 legends over curves). Exact units, 0 `ns` on baseline `1.0`/control, `None` for `NA`, shared `vlim`, `plt.close(fig)` after `to_svg()`.
   - **3c (`BioDiagram`, PRIMARY):** Draw ALL source entities/genes/cues/endpoints. `.panel`->`.compartment` (`parent="cyto"` for `mito`/`nucleus`; multi-cell: side-by-side cells in ONE panel via `d.membrane("syn",(c1,c2),orient="v")`+`d.receptor(...,membrane="syn")`; lineage: NO membrane; `layout="flow|ring|grid|row|col"`)->`.membrane` (receptors/transporters on `membrane=`; antibodies/ATP in cleft)->`.node` (`#F8FAFC` unquant if any `log2fc`; `is_na=True` ONLY for `NA`; `species`/`aliases`/`lof`/`ptm`/`conflict`/`significance`/`sr`), `.dna`, `.domain`, `.chart`.
   - `.edge`: `Sub->Prod`=`conversion`; enzymes BESIDE arrows (`d.edge("c1","enz","rxn_id",polarity="catalysis")`); `.cofactor`; cross-membrane flux via antiporter (`A->ORNT1->B`, never bypass); rings=`layout="ring"`+`ring_idx`. Dual-state: REMOVE blocked edges in treated panel. `d.to_svg()` emits 9 `<g id="layer-*">`+1:1 legend.
   - Checkpoint: `audit_export.py --mode checkpoint --run-script work/build.py --svg work/<stem>.svg --intake work/intake_summary.json --out-dir /app/output --stem <stem>`.
4. **1-Round Audit->Seal (`pce=True`):** `read_image(PREVIEW_PNG)`+`<=2 ZOOM_CROPS` (`--zoom-region x,y,w,h`). Check: 0 clip/overlap, title, T-bars (`>=4px`), `α/β/γ`, `*Gene*` italic, upright proteins/metabolites, polarity (`ligand->receptor=binding`, LOF=`lof=True+catalysis`, 0 dead-end TFs/reversed arrows), values, shared `vlim`, `#F8FAFC` unquant, `NA` hatch, 1:1 legend, clean canvas. **Max 1 polish:** batch fixes in 1 turn, re-checkpoint+`read_image`, `SEAL_CMD`->**STOP on `[SEALED]`+`[CONTRACT_OK]` (never edit/read `result.json`).**
5. **Edit (`EDIT_EXISTING_*`):** `_svg_edit` (`load_svg`/`save_svg_and_diff` or `edit_drawio`+`render_drawio_to_svg`, NEVER hand-parse `.drawio`; `endArrow=dash`=T-bar). Composite: `sk.wrap_svg(meta=)`+`sk.embed_svg`+`sk.embed_mpl`. Pass `--diff-source`,`--edit-log`(+`--edited-drawio`). Conflicts: `meta["conflict_notes"]`+note & `--status partial`.

## Rules
- **`python -B`; kwargs for optional params.** NEVER `ls`/`glob` `SKILL_DIR`, read `README.md`/`references/*`/`examples/*`/`scripts/*.py`, run `dir()`/`inspect`/`--help`, write `_probe*`/`crop*`/`verify*`, or `sk.marker()` outside `<defs>`.

## Inline API Quick-Card
```python
# kind: protein|kinase|phosphatase|enzyme|tf|gene|promoter|metabolite|ion|drug|inhibitor|complex|family|cytokine|ligand|process|cell
# polarity: activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified | directness: direct|indirect|hypothetical
# comp: extracellular|cytosol|nucleus|mito|ecm|matrix|cell|golgi|er|generic | meta={design_decisions,conflict_notes,uncertainty,human_confirmation_items}
# BioDiagram(title,subtitle,case_id,lang,vlim,quant_label,default_source_ref,meta,max_w=1460) [bio_layout]
#  .panel(pid,title,subtitle,letter,kind="pathway|chart|domain|legend|notes",weight=1,row=0) | .membrane(mid,between,orient="h|v",label,panel,sr)
#  .compartment(cid,label,kind,parent,panel,layout="flow|ring|grid|row|col",membrane_after,membrane_label,sr)
#  .node(eid,label,sub,kind,comp,col,row,ring_idx,log2fc,padj,is_na,lof,ptm,conflict,significance,species,aliases,authority_id,size_scale,sr,italic,dx,dy)
#  .receptor(eid,label,membrane,archetype="dimer|gpcr|y",side,log2fc,sub,sr,col,dx,dy) | .transporter(eid,label,membrane,sub,is_na,log2fc,sr,col,dx,dy)
#  .dna(eid,label,comp,tss_label,near,sr,direction=1) | .domain(panel_id,domains,mutations,label,eid,sr) | .chart(panel_id,fig,prefix) | .note(text,panel,comp,title)
#  .edge(eid,src,dst,polarity,directness,label,weight,evidence,sr,curve,label_dx,label_dy) | .cofactor(eid,rxn_id,label,side,direction="auto|in|out|pair",sr) | .to_svg()
# chart_kit->(fig,ax) [all take title,lang,figsize]: style_pub_ax(ax,xlabel,ylabel,title,grid,lang) | diverging_bar(labels,values,err,qvals,vlim,xlabel,highlight)
#  grouped_bar(groups,series,err,sig,baseline,ylabel,horizontal,na_groups,sig_note) | volcano_plot(log2fc,neg_log10_p,labels,highlight,fc_cut,p_cut)
#  heatmap(matrix,row_labels,col_labels,vlim,cbar_label,annotate) | line_or_dose(x,series,err,log_x,xlabel,ylabel,vlines,hlines,sig_note,step)
#  dotplot(terms,sizes,colors,size_label,color_label,x,xlabel) | violin_box(groups,values_list,ylabel,sig,sig_note)
# svg_kit (custom): defs_bundle,rdbu_r,fmt_chem,node_box,vesicle,domain_bar,cell_frame,auto_dock,edge_svg,embed_svg,embed_mpl,wrap_svg
# _svg_edit: load_svg,find_by_id,find_text,set_text,set_attr,set_style_prop,ensure_marker,set_edge_marker,add_ptm_badge,save_svg_and_diff | edit_drawio(src,out,edits,log),render_drawio_to_svg(src,out_svg)
# CLI(S=/skills/weekly-skill/scripts): $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#  $S/audit_export.py --mode checkpoint|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--run-script P --zoom-region x,y,w,h --diff-source IN --edit-log L --edited-drawio D --status partial --preview-checked]
import pathlib,sys; sys.path.insert(0,"/skills/weekly-skill/scripts"); import matplotlib.pyplot as plt,bio_layout as bl,chart_kit as ck
fig,_=ck.diverging_bar(["E1","S1"],[2.1,-1.4],qvals=[1e-3,0.02],vlim=3.5)
d=bl.BioDiagram(title="Demo",case_id="ID",vlim=3.5,default_source_ref="notes"); d.panel("A","Mech",letter="A",weight=1.5); d.panel("B","Quant",letter="B",kind="chart")
d.compartment("c","Cytosol","cytosol",panel="A"); d.node("a","Sub-A",kind="metabolite",comp="c",col=0,row=0); d.node("b","Prod-B",kind="metabolite",comp="c",col=1,row=0)
d.node("e","Enz1",kind="enzyme",comp="c",log2fc=2.1,padj=1e-3); d.edge("r1","a","b",polarity="conversion"); d.edge("c1","e","r1",polarity="catalysis"); d.chart("B",fig,prefix="pb")
pathlib.Path("work/fig.svg").write_text(d.to_svg(),"utf-8",newline="\n"); plt.close(fig)
```
