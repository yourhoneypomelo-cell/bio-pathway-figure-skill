---
name: bio-pathway-figure
description: Create/edit bio pathway figures, cycles & charts (SVG, draw.io, 300 DPI PNG, 1p PDF, result.json) via inline data-* SSOT & audit.
---

# Bio-Pathway Figure

## Contract & Anti-16K
- Ground entities, PTMs, compartments, polarities & values in `/input/` & `figure-workorder.json`; ignore wrong `domain`. Never invent values, `n`, errors, KOs, or unstated tests (`p`/`padj`/`q` != "Welch t-test"/"ANOVA"). Root: `/skills/weekly-skill`.
- Status (`/app/output/`): `complete` | `partial` (gap/conflict/Tier-6) | `blocked` (missing/corrupt primary -> `BLOCKED_CMD`, stop). `audit_export.py` writes `.png`/`.pdf`/`edit_record.json`/`result.json` (never hand-edit `result.json`).
- **Clean canvas:** No filenames, `p3/p9`, `case_id`, `RdBu_r`, `vlim`, `endArrow=`/`mxCell`, `E1-E4`, `notes §`, `status=partial`/`(partial)`, `workorder`/`工单`, `snake_case`, meta-prose; put provenance in `data-*`/`<metadata id="bio-meta">`.
- **<=160w thinking/turn; ZERO manual `(x,y)` arithmetic or crossing checks in prose (`16,384` tok cap!).** Compute ALL node coords in Python via `sk.pack_zone(x,y,w,h,rows)` (2D ID lists + `None` spacers) or `sk.split_ring_layout`, refine from `PREVIEW_PNG`. **HARD split (1 file/turn):** (1) `work/plan.json` (`<=45L`, facts ONLY, 0 coords); (2) `work/charts.py` (quant ONLY); (3) `work/build.py` (`<=115L`, `pack_zone` + loops).

## Workflow
1. **Intake:** `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD` & stop.
2. **Inspect:** `paper_index.md` (`>=3p` PDF) + `full_text.txt` slices + `read_image` key `pdf_pages/*.png` / `doc_media/*`.
3. **Plan & Build v1 (1 file/turn):**
   - **3a (OWN TURN):** Immediately `write(work/plan.json)` (entity/value/polarity/conflict bullets ONLY; **0 x/y or layout thoughts**).
   - **3b (quant ONLY):** `work/charts.py` — **ALWAYS** `plot_kit.grouped_bar`/`diverging_bar` (NEVER hand-code SVG bars; Matplotlib+`sk.embed_mpl` for kinetics/survival; no inside-bar text or fake `NA` bars). Don't run before `CK=1`.
   - **3c:** `work/build.py` (`<=115L`) via `sk.Scene(1460,920,vlim=3.5,default_sr="src_file")` (`default_sr`=input file, NEVER font!; <=`1600x1900`): `.header()`; `ECM` OUTSIDE `Cytosol`; `mito()`/`nucleus()` INSIDE `Cytosol`; coords via `sk.pack_zone(x,y,w,h,rows)`; `receptor(...,orient="auto")` for TM proteins (`dimer` RTK/TCR/PD-1, `channel` transporters, `y` mAbs only); non-TM nodes off bilayers; `dna_locus` >=24px below genes; `is_na=True` ONLY for table `NA` (`log2fc=None`->`#F8FAFC`); `edge()` (`dst`=edge id for `catalysis`, 1/pair); `cofactor()`; `polarity_legend(x,y)` (omit `kinds=`). Save `work/<stem>.svg`.
   - **Cycles:** Matrix top, cytosol bottom; `sk.split_ring_layout(cx,cy,rx,ry,top_n,bot_n)` for 2-comp cycles (antiporter at center, `curve=±22`, 0 crossings) or `sk.ring_layout` for 1-comp; per-comp metabolites; antiporter `2 in+2 out`; enzymes outside.
   - Run `audit_export.py --mode checkpoint --run-script work/build.py --out-dir /app/output` on v1 (never `work/checkpoint*`).
4. **Audit & Seal:** **In 1 turn**, `read_image(PREVIEW_PNG)` + `<=2 ZOOM_CROPS` (PIL `--zoom-region` w/o `--run-script` = 0 attempts). Check: (a) 0 clipped/occluded text, Unicode `α/β/γ/±/→/µM`, genes italic, proteins/metabolites upright; (b) sign/dir (`ligand->receptor=binding`, `blocked!=inhibition`, `inh-|enz->prod`, outward export, cofactor on own enzyme, no dead-end TFs/genes, cell headers, no A-ghost in B); (c) inline `log2FC`, matched A&B `vlim`, `#F8FAFC` unquantified, `pat-na-hatch` only for `NA`, no baseline `ns`; (d) 1:1 legends; (e) clean canvas & `<metadata id="bio-meta">`. **Batch `edit()`s (<=2 checkpoints)**, re-inspect `PREVIEW_PNG`, seal `--mode final --out-dir /app/output --preview-checked`. **On `[SEALED]`/`[HARD_STOP_FINAL_OUTPUTS_VERIFIED]`, run ZERO more tool calls & reply.**
5. **Edit (`EDIT_EXISTING_*`):** `_svg_edit` (`--diff-source`, `--edit-log`, `--edited-drawio`, `_render_backends.render_drawio_to_svg`) + `plot_kit` for added bar panels; ~10-14 reqs. Log conflicts in `meta["conflict_notes"]` + callout + `--status partial`.

## Rules
- **`python -B` ALWAYS.** **Zero-Probe:** Never `ls`/`glob` `SKILL_DIR`, read `scripts/*.py`/`references/*`/`examples/*`, run `inspect.signature`/`--help`, write `_probe*`/`crop*`/`verify*`/`inspect_out*`/`final_check*`, or put `sk.marker()` outside `<defs>`.

## Inline API Quick-Card (`S=/skills/weekly-skill/scripts`)
```python
# Coords: [TL]=header/panel/comp/mito/nucleus/golgi/er_mesh/membrane/dna_locus/colorbar/polarity_legend/plot_kit; [ctr]=node/receptor
# data-*: case-id title default-source-ref quant-label quant-vlim | <metadata id="bio-meta">{design_decisions,conflict_notes,uncertainty,human_confirmation_items,panels}
# kind: protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
# polarity: activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified | direct: direct|indirect|attenuated|hypothetical
# sk.Scene(w=1460,h=920,vlim=3.5,default_sr="",**kw): [compartments->membranes->dna->edges->nodes->edge_labels->annotations->legend]
#  .header(t,sub="",x=24,y=34)|.panel(x,y,w,h,letter,title,subtitle)|.comp(cid,x,y,w,h,label,kind,fill,stroke,rx=10,sr,label_pos="tl|tc|tr")
#  .mito/.nucleus/.golgi/.er_mesh(x,y,w,h,cid,label,sr)|.membrane(x,y,len,orient="h|v",h=20,label,sr)|.dna_locus(x,y,w,tss_x,direction=1,label,color,sr)
#  .node(eid,x,y,w,h,label,sub,kind,fill,log2fc,vlim,padj,is_na,lof,ptm,conflict,species,aliases,sr,italic_label,fs=12,auto_fit=True,show_fc=True) [ctr]
#  .receptor(eid,x,y,kind="dimer|channel|y|gpcr",orient="auto|v|h",fill,stroke,w=34,h=52,label,label_side="left|right|top|bottom|inside",log2fc,is_na,lof,ptm,sr) [ctr]
#  .edge(eid,src,dst,polarity,directness,label,curve=0,pad=3,width,color,sr,label_dx=0,label_dy=0,weight)
#  .cofactor(eid,target_edge,label,side="top|bottom|left|right",offset=28,span=40)|.polarity_legend(x,y,kinds,cols=2,title,lang="auto|en|zh|zh-en")
#  .colorbar(x,y,w=240,h=14,vlim,label="log2FC")|.legend_badge("lof|ptm|is_na|conflict",x,y,label,text)|.note(x,y,txt,fs=9.5,halo=True,anchor="start")|.add(layer,s)|.to_svg(meta,**kw)
# sk: pack_zone(x,y,w,h,rows,pad_x=78,pad_y=42)->{id:(cx,cy)}, split_ring_layout(cx,cy,rx,ry,top_n=2,bot_n=4,split_y=None,enz_offset=86), ring_layout(cx,cy,rx,ry,n), row_xs, col_ys, dock_edge, rdbu_r, fmt_chem, embed_mpl, wrap_svg
# plot_kit(->str,+title,prefix): diverging_bar(labels,vals,x,y,w,h,vlim,qvals,xlabel="log2FC",err,show_q=False)
#  grouped_bar(cats,series={"A":[..],"B":[..]},x,y,w,h,baseline,sig_labels,xlabel,ylabel,horizontal=True,err,show_values=True,vlim)
#  dose_response(conc,curves,x,y,w,h,ic50_line=50)|volcano_plot(lfc,nlp,x,y,w,h,labels)|heatmap_panel(mat,rows,cols,x,y,w,h,vlim)|box_strip_plot(groups,x,y,w,h)
# _svg_edit: load_svg(p)->(t,r),find_by_id,find_text,set_text(el,t,italic_tokens),set_attr,set_style_prop,ensure_marker(r,mid,k,c),set_edge_marker,add_ptm_badge,save_svg_and_diff
#  edit_drawio(src,out,edits,log): [{"op":"set_label|set_style|set_geometry|add_cell|add_edge|remove_cell","id":..,"label":..,"style":..,"props":{},"x":0,"y":0,"w":120,"h":48,"source":..,"target":..}]
# CLI: $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#  $S/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--run-script P --zoom-region x,y,w,h --diff-source IN --edit-log L --edited-drawio D --status partial --preview-checked]
```
