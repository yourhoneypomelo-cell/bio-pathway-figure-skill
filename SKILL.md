---
name: bio-pathway-figure
description: Create or source-preservingly edit publication biological mechanism and pathway figures (SVG, draw.io, 300DPI PNG, 1-page PDF, result.json) via BandLayout, plot_kit, and DOM/pixel audit.
---

# Bio-Pathway Figure (`v11.7.2`)

## Contract & Standards
- Ground entities, PTMs, compartments, polarities, numbers in `/input/` + `figure-workorder.json` (ignore mismatched `domain`). Skill: `/skills/weekly-skill`.
- Status: `complete`|`partial` (missing/corrupt/conflict/Tier-6)|`blocked` (`BLOCKED_MISSING_INPUT`). Only real conflicts in `conflict_notes` (`[]` if none).
- **Clean canvas:** Never print file exts, `case_id`, `RdBu_r`, `vlim`, `endArrow=`, `E1-E4`, `§`, `(p2)`/`pp.3`, `synonyms merged`, `partial`, `工单`, `等比放大`, `editable vector`, `snake_case`; use `data-*`+`<metadata>`.
- **16,384 cap (INCLUDES thinking!):** Overflow kills run (0 files). Think briefly — **NEVER rehearse code/tables**; `write()` early, fix from PNG.

## Workflow (12-18 Reqs, <=2 CKs)
1. **Intake:** Run `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. On `BLOCKED_MISSING_INPUT` run `BLOCKED_CMD`.
2. **PDF/media:** `>=3p` PDF: read `paper_index.md` + `full_text.txt`; `read_image` key `pdf_pages/*.png` (+ `DOC_MEDIA`).
3. **Build & Checkpoint:**
   - Check: italic *GENE*/*Mouse Gene* (`italic_label=True`), upright proteins/metabolites, `α/β/γ/µM`, `ptm="Ser79-P"`; `Mito`/`Nucleus` inside `Cytosol`; `ligand->receptor=binding`; **no `enzyme-|substrate` on downreg** or `A-|B-|C` flip; verify states (exhausted drops effectors; bilayer faces synapse; `TSS` in `Nucleus`; ectoenzymes in cleft; `IPTG-|LacI`, `aTc-|TetR`; translation=`activation`; `cell->myelin`; closed rings via antiporter both ways; TFs wired; no ghost text); `lof=True` keeps WT arrow; `cofactor()` on catalysis; ONLY used badges in `legend_badge()`; quant table `>=4` rows -> MUST add Panel B (`pk.*`, 2D/dict `sig_labels` matching stars); `log2fc` on quantified receptors (`vlim=3.5`, `#F8FAFC` unmeasured, `is_na=True` only if `NA`).
   - **Keep `.py` `<=8 KB`:** Composites (`>=2` panels/Dual-State): **write `work/panel_b.py` (`<=5 KB`, `sys.path.insert(0,"/skills/weekly-skill/scripts")`, use `pk.*`, never raw SVG bars) FIRST, then `work/build.py` (`<=8 KB`).** No `layout_check*.py`/raw membrane rects. Use `BandLayout(w=1360)`, `split_ring_layout`, `sc.cell(membrane_side="left"|"right"|"both")`, `domain_bar()`, `conflict_callout()`.
   - Run `audit_export.py --mode checkpoint --run-script work/build.py --svg work/<stem>.svg --intake work/intake_summary.json --out-dir /app/output` (prints `SEAL_CMD`).
4. **Inspect & Seal:** `read_image(PREVIEW_PNG)` (+`ZOOM_CROPS`). Clean & `def=0` -> `SEAL_CMD`; else **1 batched `edit()`**, re-checkpoint, `read_image`, `SEAL_CMD`. **Stop on `[ALL_VERIFIED_STOP_NOW]`.**
5. **Edit (SVG/DRAWIO):** Use `_svg_edit` (`se.load_svg`, `se.ET.SubElement`, `se.ensure_marker`, `se.add_ptm_badge`, **always `se.save_svg_and_diff()`**; `se.edit_drawio` `polarity="inhibition"`+`waypoints=[(x,y)]`, never `endArrow=block`). Keep `.drawio` `w=1360-1560`; pass `--diff-source`,`--edit-log`,`--edited-drawio`.

## Rules
- Always `python -B`. **NEVER read/grep/Select-String/Get-Content/inspect on `SKILL_DIR`** — trust Quick-Card; no `_probe*`/`crop*`/`verify*`/browsers/`marker()` outside `<defs>`.

## Inline API Quick-Card
```python
import pathlib, sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
import svg_kit as sk, plot_kit as pk, _svg_edit as se
# meta={design_decisions,conflict_notes,uncertainty,human_confirmation_items}
# kind: protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
# polarity: activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified | directness: direct|indirect|attenuated|hypothetical
# sk.BandLayout(w,title,subtitle,vlim,default_sr,case_id,right_panel_w,right_panel_title,panel_a_title,legend_h,note_h) # w=1360,vlim=3.5
#  .band(cid,label,rows,organelles,fill,stroke,kind,sr,min_h) # orgs:[(oid,lbl,"mito"|"nucleus"|"golgi"|"er_mesh","bl"|"r"|"b",orows:[["e1"]])]
#  .membrane(mid,label,receptors,h,sr) # h=20; recs:[(eid,lbl,kind,col_frac,side)] or [{"id":..,"label":..,"kind":..,"col":..,"log2fc":..}]
#  .build()->(sc,pos) # pos[eid]=(cx,cy), _panel_b=(x,y,w,h), _legend/_colorbar/_note=(x,y), sc.sizes[eid]=(w,h)
# sk.Scene(w,h,vlim,default_sr,**svg_kw) # TOP-LEFT (x,y): comp/panel/cell/mito/nucleus/membrane/domain_bar/callout; CENTER (x,y): node/receptor!
#  .header(title,subtitle,x,y)|.panel(x,y,w,h,letter,title,subtitle)|.comp(cid,x,y,w,h,label,kind,fill,stroke,rx,sr,label_pos)
#  .cell(cid,x,y,w,h,label,fill,stroke,membrane_side,membrane_label,sr)|.mito/.nucleus/.golgi/.er_mesh(x,y,w,h,cid,label,sr)
#  .membrane(x,y,length,orient,h,label,sr)|.dna_locus(x,y,w,tss_x,direction,label)|.domain_bar(x,y,w,total_aa,domains,hotspots,title,sr)|.conflict_callout(x,y,w,title,body,sr)
#  .node(eid,x,y,w,h,label,sub,kind,fill,log2fc,vlim,padj,is_na,lof,ptm,conflict,sr,italic_label,fs) # x,y=CENTER; auto-fits
#  .receptor(eid,x,y,kind,orient,fill,stroke,w,h,label,label_side,sr,log2fc,vlim)|.edge(eid,src,dst,polarity,directness,label,curve,pad,width,color,sr,label_dx,label_dy,weight,fs)
#  .cofactor(eid,target_edge,label,side,offset,span)|.polarity_legend(x,y,kinds,cols,title,lang)|.colorbar(x,y,w,h,vlim,label)
#  .legend_badge(kind,x,y,label,text)|.note(x,y,txt,fs,color,halo,anchor)|.add(layer,svg_str)|.to_svg(bilayer_h,extra_defs,meta,**kw)
# sk.pack_zone(x,y,w,h,rows)|sk.row_xs(x,w,n)|sk.col_ys(y,h,n)|sk.grid_slots(x,y,w,h,cols,rows)|sk.embed_mpl(fig,x,y,w,h,prefix)
# sk.split_ring_layout(cx,cy,rx,ry,top_n,bot_n) # transporter@(cx,cy), top=matrix, bot=cytosol -> {transporter,top,bot,top_enzymes,bot_enzymes,pos}
# pk(sc.add("annotations",pk.<fn>(...))): pk.diverging_bar(labels,values,x,y,w,h,vlim,qvals,xlabel,title,err,show_q)
#  pk.grouped_bar(categories,series,x,y,w,h,baseline,sig_labels,xlabel,title,horizontal,err,vlim,ylabel)|pk.dose_response(conc,curves,x,y,w,h,xlabel,ylabel,ic50_line,title,ylim)
#  pk.volcano_plot(log2fc,neglog10p,x,y,w,h,labels)|pk.heatmap_panel(matrix,row_labels,col_labels,x,y,w,h,vlim)|pk.box_strip_plot(groups,x,y,w,h,ylabel)
# se: se.load_svg(path)->(tree,root),se.ET.SubElement,se.find_by_id,se.find_text,se.set_text,se.set_attr,se.set_style_prop,se.ensure_marker,se.set_edge_marker,se.add_ptm_badge,se.save_svg_and_diff
#  se.edit_drawio(src_path,out_path,edits,record_path)->dict # op:set_label|set_style|set_geometry|add_cell|add_edge|remove_cell
# CLI(S=/skills/weekly-skill/scripts): $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#  $S/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--run-script P --zoom-region x,y,w,h --diff-source IN --edit-log L --edited-drawio D --status partial --preview-checked]
bl = sk.BandLayout(w=1360, title="Pathway", subtitle="Sub", default_sr="notes", case_id="ID")
bl.band("cy", "Cytosol", rows=[["e"], ["s", None, "p"]])
sc, pos = bl.build()
sc.node("s",*pos["s"],130,46,"Sub-A",kind="metabolite"); sc.node("p",*pos["p"],130,46,"Prod-B",kind="metabolite"); sc.node("e",*pos["e"],130,46,"Enz1",kind="enzyme",log2fc=2.1)
sc.edge("r1","s","p","conversion"); sc.edge("c1","e","r1","catalysis"); sc.cofactor("cf1","r1","ATP->ADP","bottom"); sc.polarity_legend(*pos["_legend"])
pathlib.Path("work/fig.svg").write_text(sc.to_svg(meta={"design_decisions":["OK"]}), "utf-8")
```
