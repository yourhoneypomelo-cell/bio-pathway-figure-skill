---
name: bio-pathway-figure
description: Create/edit bio pathway figures (SVG, draw.io, 300DPI PNG, PDF, result.json) via inline data-* SSOT & audit.
---

# Bio-Pathway Figure

## Contract
- Ground entities, PTMs, compartments, polarities & values in `/input/` & `figure-workorder.json`; ignore wrong `domain`. Root: `/skills/weekly-skill`.
- Status (`/app/output/`): `complete`|`partial` (gap/conflict/Tier-6)|`blocked` (no fake fig). `audit_export.py` writes 300DPI `.png`, 1p `.pdf`, `edit_record.json`, `result.json` (never edit `result.json`).
- **Clean canvas:** No filenames, `p3/p9`, `case_id`, `RdBu_r`, `vlim`, `endArrow=`, `E1-E4`, `notes §`, `status=partial`/`(partial)`, `snake_case`; provenance in `data-*`/`<metadata>`.
- **<=200w thinking/turn; NEVER debate coords** (16K=0). **HARD split (<=100L/file, 1/turn):** (1) IMMEDIATELY `write(work/plan.json)` (`<=60L`, **0 coords/code**) & end turn; (2) write 1 file/turn (`layout.py`/`panel_b.py`/`build.py`; edit+chart: `edit_src.py`, `build_fig.py`). Edits skip `references/`.

## Workflow
1. **Intake:** `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD` & stop.
2. **Inspect:** `paper_index.md` (`>=3p` PDF) + `full_text.txt` slices + `read_image` key `pdf_pages/*.png`.
3. **Plan & Build v1 (1 small file/turn):**
   - **3a (OWN TURN):** `write(work/plan.json)` ONLY (facts/values/conflicts, 0 coords/code). **3b:** Chart -> `work/panel_b.py` (`plot_kit`).
   - **3c:** `work/build.py` (`layout.py` first if `>10` nodes) via `sk.Scene(1460,920,vlim=3.5,default_sr=...)` (<=`1600x1900`): `.header(title,sub)` on new figs; `Cytosol` first; `mito()`/`nucleus()` inside `Cytosol`; `receptor()` (auto-perp); nodes off bilayers; `dna_locus` >=24px below genes; `node`/`receptor` `[ctr]`; `is_na=True` ONLY for table `NA` (`#F8FAFC` unmeasured); `edge()` (`dst`=edge id for `mk-cat`, 1/pair); `cofactor()`; `polarity_legend(x,y)` (omit `kinds=`; **NEVER prose key**). Save `work/<stem>.svg`.
   - **Cyclic rings:** Matrix top, cytosol bottom (`ring_pts`); per-compartment metabolite nodes (never transporter as substrate); exchanger: 2 in+2 out (`curve=±28`); `Sub->Prod`+`mk-cat`. **ALWAYS `plot_kit` (no raw `plt.barh`/inside-bar text/fake `NA` bars).**
   - Run `audit_export.py --mode checkpoint --run-script work/build.py --out-dir /app/output` on v1 (never `work/checkpoint*`)!
4. **Parallel Audit & Seal:** **In 1 turn**, `read_image(PREVIEW_PNG)` + <=2 `ZOOM_CROPS` (`--zoom-region x,y,w,h` if unclear). Check: (a) 0 clipped/occluded text, Unicode `α/β/γ`, metabolites upright, (b) arrow direction, polarity (`ligand->receptor=binding`, `blocked!=inhibition`, `inhibitor-|enzyme` not `enzyme-|substrate`), double-negatives, cofactor on own enzyme, no dead-end TFs/genes, cell headers, dual-state contrast (no A ghost in B), (c) inline `log2FC`, matched A&B scale, `#F8FAFC` unquantified, `pat-na-hatch` only for `NA`, (d) legends ONLY for drawn glyphs, (e) clean canvas. **Batch surgical `edit()`s (<=2 checkpoints, no rewrite)**, re-inspect, seal `--mode final --out-dir /app/output --preview-checked` -> **STOP on `[SEALED]`**.
5. **Edit (`EDIT_EXISTING_*`):** `_svg_edit` (`--diff-source`,`--edit-log`,`--edited-drawio`); ~10-14 reqs. Log conflicts in `conflict_notes`+callout.

## Rules
- **`python -B` ALWAYS.** Never `ls`/`glob` `SKILL_DIR`, read `scripts/*.py`, run `inspect.signature`/`--help`, write `_probe*`/`crop*`/`verify*`, or call `sk.marker()` outside `<defs>`. Refs: `references/{bio_visual_grammar,chart_recipes}.md`, `examples/minimal_examples.md`.

## Inline API Quick-Card
```python
# svg data-*: case-id title default-source-ref quant-label quant-vlim | <metadata id="bio-meta">{design_decisions,conflict_notes,uncertainty,human_confirmation_items}
# kind: protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
# polarity: activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified
# directness: direct|indirect|hypothetical | data-legend-group: polarity|kind|quant|is_na|lof|weight|significance|size_scale|ptm|conflict
# sk.Scene(w=1460,h=920,vlim=3.5,default_sr="",**kw): [z: compartments->membranes->dna->edges->nodes->edge_labels->annotations->legend]
#  .header(title,subtitle="",x=24,y=34) | .panel(x,y,w,h,letter="",title="",subtitle="") [TL]
#  .comp(cid,x,y,w,h,label="",fill="#F4F7FA",stroke="#CBD5E1",rx=10,sr="",label_pos="tl|tc|tr") [TL]
#  .mito/.nucleus/.golgi/.er_mesh(x,y,w,h,cid="",label="",sr="") [TL] | .membrane(x,y,length,orient="h|v",h=20,label="",sr="") [TL]
#  .dna_locus(x,y,w,tss_x=None,direction=1,label="",color="#6366F1") [UNDER nodes]
#  .node(eid,x,y,w,h,label,sub="",kind="protein",fill=None,log2fc=None,vlim=3.5,padj=None,is_na=False,lof=False,ptm="",conflict="",sr="",italic_label=False,fs=12,auto_fit=True,show_fc=True) [ctr]
#  .receptor(eid,x,y,kind="dimer|y|gpcr",orient="auto|v|h",fill,stroke,w=34,h=52,label="",label_side="left|right|top|bottom",sr="") [ctr,auto-perp]
#  .edge(eid,src,dst,polarity="activation",directness="direct",label="",curve=0,pad=3,width=None,color=None,sr="",label_dx=0,label_dy=0,weight=None)
#  .cofactor(eid,target_edge,label,side="top|bottom|left|right",offset=30,span=38) | .polarity_legend(x,y,kinds=None,cols=2,title="",lang="auto|en|zh|zh-en")
#  .colorbar(x,y,w=240,h=14,vlim=None,label="log2FC") | .legend_badge("lof|ptm|is_na|conflict",x,y,label="",text="") | .note(x,y,txt,fs=9.5,halo=True,anchor="start") | .add(layer,s) | .to_svg(meta=None,**kw)
# sk stateless: FONT_SANS,PALETTE,defs_bundle(),ring_pts(x,y,rx,ry,n,start_deg=-90),dock_edge(x0,y0,w0,h0,x1,y1,w1,h1,pad=3,curve=0),node_box,edge_label,promoter_tss,rdbu_r,fmt_chem,embed_mpl,wrap_svg
# plot_kit(->str,+title,prefix): diverging_bar(labels,vals,x,y,w,h,vlim=None,qvals=None,xlabel="log2FC",err=None,show_q=False)
#  grouped_bar(cats,series={"A":[v1,..],"B":[v2,..]},x,y,w,h,baseline=None,sig_labels=None,xlabel="",err={"A":[e1,..]},show_values=True,vlim=None)
#  dose_response(conc,curves=[{"name":..,"y":[..],"yerr":[..],"ic50":..}],x,y,w,h,ic50_line=50)|volcano_plot(lfc,nlp,x,y,w,h,labels=None)|heatmap_panel(mat,rows,cols,x,y,w,h,vlim=None)|box_strip_plot(groups,x,y,w,h)
# _svg_edit: load_svg(p)->(t,r),find_by_id(r,id),find_text(r,q,regex=0),set_text(el,t,italic_tokens=None),set_attr(el,**kw),set_style_prop(el,p,v)
#  ensure_marker(r,mid,k,c),set_edge_marker(r,el,marker_end,stroke),add_ptm_badge(r,par,bid,t,x,y,avoid_borders=[]),save_svg_and_diff(t,orig,out,log,notes)
#  edit_drawio(src,out,edits,log): [{"op":"set_label|set_style|set_geometry|add_cell|add_edge|remove_cell","id":..,"label":..,"style":..,"props":{},"x":0,"y":0,"w":120,"h":48,"source":..,"target":..}]
# CLI(S=/skills/weekly-skill/scripts): $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#  $S/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--run-script P --zoom-region x,y,w,h --diff-source IN --edit-log L --edited-drawio D --status partial --preview-checked]
import pathlib,sys;sys.path.insert(0,"/skills/weekly-skill/scripts");import svg_kit as sk
sc=sk.Scene(1400,880,vlim=3.5,default_sr="notes",case_id="ID");sc.comp("cy",30,80,860,760,"Cytosol")
sc.node("s",220,260,120,44,"Sub-A");sc.node("p",480,260,120,44,"Prod-B");sc.node("e",350,170,120,46,"Enz1",log2fc=2.1)
sc.edge("r1","s","p","conversion");sc.edge("c1","e","r1","catalysis");sc.cofactor("cf1","r1","ATP -> ADP+Pi","bottom")
pathlib.Path("work/fig.svg").write_text(sc.to_svg(),"utf-8")
```
