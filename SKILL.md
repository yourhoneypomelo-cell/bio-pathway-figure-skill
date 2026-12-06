---
name: bio-pathway-figure
description: Create/edit bio pathway figures (SVG, draw.io, 300DPI PNG, PDF, result.json) via inline data-* SSOT & audit.
---

# Bio-Pathway Figure

## Contract
- Ground entities, PTMs, compartments, polarities & values in `/input/` & `figure-workorder.json`; ignore wrong `domain`. Root: `/skills/weekly-skill`.
- Status (`/app/output/`): `complete`|`partial` (gap/conflict/Tier-6)|`blocked` (no fake fig). `audit_export.py` writes 300DPI `.png`, 1p `.pdf`, `edit_record.json`, `result.json` (never hand-edit).
- **Clean canvas:** No filenames, `300 DPI`/`draw.io`/`SVG`/`PNG`/`PDF`/edit-chatter, `p3/p9`, `monograph/scanned`, `case_id`, `RdBu_r`, `vlim`, `endArrow=`, `E1-E4`, `notes §`, `partial`, `no values invented`, `snake_case`.
- **Fast (<=200w/turn; 14–22 reqs):** Only `>10`-entity new figs split: `write(work/plan.json)` (`<=60L`, 0 coords), then `layout.py`/`panel_b.py`/`build.py` (<=100L/file). Edits & `<=10`-entity skip `plan.json` & `references/`.

## Workflow
1. **Intake:** `intake.py`; read `case.json`, `task.md`, `figure-workorder.json`, small `.md`/`.csv`. `BLOCKED_MISSING_INPUT` -> `BLOCKED_CMD` & stop.
2. **Inspect:** `paper_index.md` (`>=3p` PDF) + `full_text.txt` slices + `read_image` key `pdf_pages/*.png`.
3. **Build v1:**
   - **3a (`>10` entities):** `write(work/plan.json)`. **3b:** `work/panel_b.py` (`plot_kit` presets or Matplotlib `svg.fonttype="none"` + `sk.embed_mpl(fig,x,y,w,h,prefix=..)`).
   - **3c:** `work/build.py` (`layout.py` if `>10` nodes) via `sk.Scene(1460,920,vlim=3.5,default_sr=..)` (<=`1600x1900`): `.header(t,sub)`; `panel(x,y)`->`comp` at `y+38`, `mito()`/`nucleus()` at `comp.y+32` (no `membrane()` on `mito()`; inset interior nodes); dock TM ligands & `receptor()` on bilayers; `dna_locus` >=24px below genes; `node`/`receptor` `[ctr]`; `is_na=True` only for `NA` (`#F8FAFC` unmeasured); `edge()` (`dst`=edge id for `mk-cat`, never `Sub->Enz->Prod`, 1/pair; blocking Ab=`inhibition`); `cofactor()`; `polarity_legend(x,y)`. Save `work/<stem>.svg`.
   - **Cycles & charts:** Matrix top, cytosol bottom (`ring_pts`); per-compartment antiporters (`sub_m->carrier->sub_c`, `prod_c->carrier->prod_m`, `curve=±28`, never `carrier->enzyme`); `Sub->Prod`+`mk-cat`. No raw `plt.barh`/fake `NA`/mixed units/RdBu colorbar under `grouped_bar`; dict `sig_labels`, numeric `xlabel`, category `ylabel`.
   - Run `audit_export.py --mode checkpoint --run-script work/build.py --out-dir /app/output` (no `work/checkpoint*`/raw `build.py`).
4. **Audit & Seal:** In 1 turn, `read_image(PREVIEW_PNG)` + <=2 `ZOOM_CROPS` (`--zoom-region x,y,w,h` if unclear). Check: (a) 0 clipped/occluded text, `α/β/γ`, upright metabolites, (b) arrow sign (`ligand->receptor=binding`, `Ab-|target=inhibition`), double-negatives, cofactor on own enzyme, no dead-end TFs/genes, cell headers, no Panel A ghosts in B, (c) inline `log2FC`, matched scale, `#F8FAFC` unquantified, `pat-na-hatch` only for `NA`, (d) legends match glyphs (`endArrow=dash`=solid T-bar, NOT dashed), (e) clean canvas. **Batch ALL edits/file in 1 turn** (<=2 checkpoints); once `def=0` & clean, seal `--mode final --out-dir /app/output --preview-checked` -> **HARD STOP on `[SEALED]`+`[CONTRACT_OK]` (0 re-seals)**.
5. **Edit (`EDIT_EXISTING_*`):** `_svg_edit` (`--diff-source`,`--edit-log`,`--edited-drawio`); `.drawio`+chart: `edit_drawio`+`_render_backends.render_drawio_to_svg()` (~10–16 reqs). Conflicts -> `conflict_notes`+callout.

## Rules
- **`python -B` ALWAYS.** Never `ls`/`glob` `SKILL_DIR`, read `scripts/*.py`, `inspect.signature`/`--help`, write `_probe*`/`crop*`/`verify*`, delete `.audit_context.json`/`result.json`, or `sk.marker()` outside `<defs>`. Refs: `references/{bio_visual_grammar,chart_recipes}.md`, `examples/minimal_examples.md`.

## Inline API Quick-Card
```python
# svg data-*: case-id title default-source-ref quant-label quant-vlim | <metadata id="bio-meta">{design_decisions,conflict_notes,uncertainty,human_confirmation_items}
# kind: protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
# polarity: activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified | directness: direct|indirect|hypothetical
# sk.Scene(w=1460,h=920,vlim=3.5,default_sr="",**kw): [compartments->membranes->dna->edges->nodes->edge_labels->annotations->legend]
#  .header(t,sub="",x=24,y=34)|.panel(x,y,w,h,letter="",title="",subtitle="")|.comp(cid,x,y,w,h,label="",fill="#F4F7FA",stroke="#CBD5E1",rx=10,sr="",label_pos="tl|tc|tr")
#  .mito/.nucleus/.golgi/.er_mesh(x,y,w,h,cid="",label="",sr="")|.membrane(x,y,length,orient="h|v",h=20,label="",sr="")|.dna_locus(x,y,w,tss_x=None,direction=1,label="",color="#6366F1",sr="")
#  .node(eid,x,y,w,h,label,sub="",kind="protein",fill=None,log2fc=None,vlim=3.5,padj=None,is_na=False,lof=False,ptm="",conflict="",sr="",italic_label=False,fs=12,auto_fit=True,show_fc=True)[ctr]
#  .receptor(eid,x,y,kind="dimer|y|gpcr",orient="auto|v|h",fill,stroke,w=34,h=52,label="",label_side="left|right|top|bottom",sr="")[ctr]
#  .edge(eid,src,dst,polarity="activation",directness="direct",label="",curve=0,pad=3,width=None,color=None,sr="",label_dx=0,label_dy=0,weight=None)
#  .cofactor(eid,target_edge,label,side="top|bottom|left|right",offset=30,span=38)|.polarity_legend(x,y,kinds=None,cols=2,title="",lang="auto|en|zh|zh-en")
#  .colorbar(x,y,w=240,h=14,vlim=None,label="log2FC")|.legend_badge("lof|ptm|is_na|conflict",x,y,label="",text="")|.note(x,y,txt,fs=9.5,halo=True,anchor="start")|.add(layer,s)|.to_svg(meta=None,**kw)
# sk: FONT_SANS,PALETTE,defs_bundle(),ring_pts(x,y,rx,ry,n,start_deg=-90),dock_edge(x0,y0,w0,h0,x1,y1,w1,h1,pad=3,curve=0),node_box,edge_label,promoter_tss,rdbu_r,fmt_chem,embed_mpl,wrap_svg
# plot_kit(->str,+title,prefix): diverging_bar(labels,vals,x,y,w,h,vlim=None,qvals=None,xlabel="log2FC",err=None,show_q=False)
#  grouped_bar(cats,series={"A":[..],"B":[..]},x,y,w,h,baseline=None,sig_labels={"B":[..]},xlabel="",ylabel="",err=None,show_values=True,vlim=None)
#  dose_response(conc,curves,x,y,w,h,ic50_line=50)|volcano_plot(lfc,nlp,x,y,w,h,labels=None)|heatmap_panel(mat,rows,cols,x,y,w,h,vlim=None)|box_strip_plot(groups,x,y,w,h)
# _svg_edit: load_svg(p)->(t,r),find_by_id(r,id),find_text(r,q,regex=0),set_text(el,t,italic_tokens=None),set_attr(el,**kw),set_style_prop(el,p,v),ensure_marker(r,mid,k,c),set_edge_marker(r,el,marker_end,stroke),add_ptm_badge(r,par,bid,t,x,y,avoid_borders=[]),save_svg_and_diff(t,orig,out,log,notes)
#  edit_drawio(src,out,edits,record_path=None) # [{"op":"set_label","id":..,"label":..},{"op":"add_cell","id":..,"x":0,"y":0,"w":80,"h":24,"label":..},{"op":"add_edge","source":..,"target":..,"waypoints":[[x,y]]}|set_style|set_geometry|remove_cell]
# CLI(S=/skills/weekly-skill/scripts): $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
#  $S/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output [--run-script P --zoom-region x,y,w,h --diff-source IN --edit-log L --edited-drawio D --status partial --preview-checked]
import pathlib,sys;sys.path.insert(0,"/skills/weekly-skill/scripts");import svg_kit as sk
sc=sk.Scene(1400,880,vlim=3.5,default_sr="notes",case_id="ID");sc.comp("cy",30,80,860,760,"Cytosol")
sc.node("s",220,260,120,44,"Sub-A");sc.node("p",480,260,120,44,"Prod-B");sc.node("e",350,170,120,46,"Enz1",log2fc=2.1);sc.edge("r1","s","p","conversion");sc.edge("c1","e","r1","catalysis");sc.cofactor("cf1","r1","ATP->ADP+Pi","bottom");pathlib.Path("work/fig.svg").write_text(sc.to_svg(),"utf-8")
```
