---
name: bio-pathway-figure
description: Create/edit bio pathway figures (SVG, draw.io, 300DPI PNG, 1p PDF, result.json) via layout helpers, charts, and DOM/pixel audit.
---

# Bio-Pathway Figure

## Contract
- Ground entities, PTMs, comps, polarities & values in `/input/` & `figure-workorder.json`; ignore wrong `domain`. Root: `/skills/weekly-skill`.
- Status: `complete`|`partial` (gap/conflict/Tier-6)|`blocked`. `audit_export.py` writes `.png`, 1p `.pdf`, `edit_record.json`, `result.json`.
- **Clean canvas:** No filenames, `case_id`, `RdBu_r`, `vlim`, `endArrow=`, `E1-E4`, `notes/Monograph §`, `(p2)`/`pp.3`, `status=partial`, `snake_case`; use `data-*`/`<metadata>`.
- **<=180w thought/turn; NEVER compute bbox/edge collisions or `(x,y)` math in thought (16K)!** Use rough `pack_zone`/`split_ring_layout` in v1 (`audit_export.py` checks overlap). **Split (1 file/turn, <=95L):** (1) **IMMEDIATELY** `write(work/plan.json)` (`<=40L`, 0 coords) & end turn; (2) `panel_b.py`; (3) `layout.py` (`>10` nodes); (4) `build.py`.

## Workflow
1. **Intake:** `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD`.
2. **Inspect:** `>=3p` PDF -> `paper_index.md` + `full_text.txt` + `read_image` key `pdf_pages/*.png` (`DOC_MEDIA` if listed).
3. **Plan & Build v1 (1 file/turn):**
   - **3a (OWN TURN):** `write(work/plan.json)` (0 coords). **3b:** `work/panel_b.py` (`plot_kit`). **3c (`>10` nodes):** `work/layout.py` ONLY (`pack_zone`/`split_ring_layout`).
   - **3d:** `work/build.py` (imports `layout`) via `sk.Scene(1460,920,vlim=3.5,default_sr=...,case_id=...)` (`<=1600x1800`): `.header(t,sub)`; `Cytosol` first; `mito()`/`nucleus()` inside; `receptor()` (`channel,label_side="inside"`); nodes off bilayers; `dna_locus` >=24px below genes; `node`/`receptor` ctr `(x,y)`; `is_na=True` only for `NA` (`#F8FAFC` unmeasured); `edge()` (`dst`=edge id for `catalysis`); `cofactor()`; `polarity_legend(x,y)` (no `kinds=`/prose); `sc.to_svg(meta=m)`.
   - **Rings:** Matrix top, cytosol bottom (`split_ring_layout`); per-comp metabolites; exchanger 2in+2out (`curve=±28`); `Sub->Prod`+`catalysis`.
   - Ckpt v1: `audit_export.py --mode checkpoint --run-script work/build.py --svg work/<stem>.svg --intake work/intake_summary.json --out-dir /app/output`.
4. **Inspect & Seal:** `read_image(PREVIEW_PNG)` (+ `ZOOM_CROPS` or `0.05s` `--zoom-region x,y,w,h`). Check: 0 clip/overlap, `α/β/γ`, upright metabolites, polarities (`ligand->receptor=binding`, `inhibitor-|enzyme`), double-negatives, headers, dual-state contrast, `log2FC`, matched `vlim`, `#F8FAFC` unquantified, `is_na` only for `NA`, legends, clean canvas. **If `def=0` & clean -> `SEAL_CMD` now!** Else 1 `edit()` (`<=2` ckpts), re-inspect, `SEAL_CMD`. **On `[SEALED]`/`[ALL_VERIFIED_STOP_NOW]`, STOP (0 extra cmds)!**
5. **Edit (`EDIT_EXISTING_*`):** `_svg_edit` (`--diff-source`,`--edit-log`,`--edited-drawio`); log conflicts in `conflict_notes`+note.

## Rules
- **`python -B` ALWAYS.** Only `svg_kit`,`plot_kit`,`_svg_edit` exist; never `ls`/`Get-ChildItem`/`glob` `SKILL_DIR`, read `scripts/*.py`/`references/*.md`, run `inspect.signature`/`dir()`/`--help`, write `_probe*`/`crop*`/`verify*`, run `msedge`/`chrome`/`playwright`, or `sk.marker()` outside `<defs>`.

## Inline API Quick-Card
```python
import pathlib,sys;sys.path.insert(0,"/skills/weekly-skill/scripts")
import svg_kit as sk,plot_kit as pk,_svg_edit as se
# data-*: case-id title default-source-ref quant-label quant-vlim | <metadata id="bio-meta">{design_decisions,conflict_notes,uncertainty,human_confirmation_items}
# kind: protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
# polarity: activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified | directness: direct|indirect|attenuated|hypothetical
# sk.Scene(w=1460,h=920,vlim=3.5,default_sr="",**svg_kw)
#  .header(title="",subtitle="",x=24,y=34)|.panel(x,y,w,h,letter="",title="",subtitle="") [TL]
#  .comp(cid,x,y,w,h,label="",fill="#F4F7FA",stroke="#CBD5E1",rx=10,sr="",label_pos="tl")|.dna_locus(x,y,w,tss_x=None,direction=1,label="")
#  .mito/.nucleus/.golgi/.er_mesh(x,y,w,h,cid="",label="",sr="")|.membrane(x,y,length=None,orient="h",h=20,label="",sr="")
#  .node(eid,x,y,w,h,label,sub="",kind="protein",fill=None,log2fc=None,vlim=3.5,padj=None,is_na=False,lof=False,ptm="",conflict="",sr="",italic_label=False,fs=12.0)
#  .receptor(eid,x,y,kind="dimer",orient="auto",fill="#E8E2F8",stroke="#4C1D95",w=34,h=52,label="",label_side="",sr="") [dimer|y|gpcr|channel]
#  .edge(eid,src,dst,polarity="activation",directness="direct",label="",curve=0.0,pad=3.0,width=None,color=None,sr="",label_dx=0.0,label_dy=0.0,weight=None)
#  .cofactor(eid,target_edge,label,side="top",offset=28.0,span=40.0)|.polarity_legend(x,y,kinds=None,cols=2,title="",lang="auto")|.colorbar(x,y,w=240,h=14,vlim=None,label="log2FC")
#  .legend_badge(kind,x,y,label="",text="") [lof|ptm|is_na|conflict]|.note(x,y,txt,fs=9.5,halo=True,anchor="start")|.add(layer,svg_str)|.to_svg(bilayer_h=20,extra_defs="",meta=None,**kw)
# Layout: sk.pack_zone(x,y,w,h,rows)->{id:(cx,cy)}|sk.row_xs(x,w,n)|sk.col_ys(y,h,n)|sk.grid_slots(x,y,w,h,cols,rows)
#  sk.split_ring_layout(cx,cy,rx,ry,top_n=2,bot_n=4)->{transporter:(cx,cy),top:[(x,y)..],bot:[(x,y)..],top_enzymes:..,bot_enzymes:..}|sk.ring_layout(cx,cy,rx,ry,n)->{nodes,enzymes,cof_sides}
# pk(->SVG; sc.add("annotations",pk.<fn>(...))): pk.diverging_bar(labels,values,x,y,w,h,vlim=None,qvals=None,xlabel="log2FC",title="",err=None,show_q=False)
#  pk.grouped_bar(categories,series,x,y,w,h,baseline=None,sig_labels=None,xlabel="",title="",horizontal=True,err=None,vlim=None,ylabel="")
#  pk.dose_response(conc,curves,x,y,w,h,ic50_line=50.0,title="",ylim=None) # [{"name":..,"y":[..],"yerr":[..],"ic50":..}]
#  pk.volcano_plot(log2fc,neglog10p,x,y,w,h,labels=None)|pk.heatmap_panel(matrix,row_labels,col_labels,x,y,w,h,vlim=None)|pk.box_strip_plot(groups,x,y,w,h,ylabel="")
# se: se.load_svg(path)->(t,r),se.find_by_id(root,eid),se.find_text(root,query,regex=False),se.set_text(el,new_text,italic_tokens=None),se.set_attr(el,**attrs),se.set_style_prop(el,prop,val),se.ensure_marker(root,mid,kind="activation",color=None),se.set_edge_marker(root,el,marker_end=None,stroke=None),se.add_ptm_badge(root,parent,bid,label,x,y),se.save_svg_and_diff(tree,orig_path,out_path,record_path=None)
#  se.edit_drawio(src_path,out_path,edits,record_path=None): [{"op":"set_label|set_style|set_geometry|add_cell|add_edge|remove_cell","id":..,"label":..,"style":..,"props":{},"x":0,"y":0,"w":120,"h":48,"source":..,"target":..}]
# CLI(S=/skills/weekly-skill/scripts): $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#  $S/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--run-script P --zoom-region x,y,w,h --diff-source IN --edit-log L --edited-drawio D --status partial --preview-checked]
pos=sk.pack_zone(40,120,820,400,[["s","e","p"]])
sc=sk.Scene(1400,880,vlim=3.5,default_sr="notes",case_id="ID").header("Pathway","Sub").comp("cy",30,80,860,720,"Cytosol")
sc.node("s",*pos["s"],120,44,"Sub-A",kind="metabolite");sc.node("p",*pos["p"],120,44,"Prod-B",kind="metabolite");sc.node("e",pos["e"][0],pos["e"][1]-75,120,46,"Enz1",kind="enzyme",log2fc=2.1)
sc.edge("r1","s","p","conversion");sc.edge("c1","e","r1","catalysis");sc.cofactor("cf1","r1","ATP->ADP","bottom");sc.polarity_legend(40,820)
pathlib.Path("work/fig.svg").write_text(sc.to_svg(meta={"design_decisions":["OK"]}),"utf-8")
```
