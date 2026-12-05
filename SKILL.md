---
name: bio-pathway-figure
description: Build or surgically edit biological pathway figures (editable SVG, draw.io XML, 300 DPI PNG, 1-page vector PDF, edit_record.json, result.json) from papers, tables, or existing diagrams using 3-axis visual grammar and automated audit.
---

# Bio-Pathway Figure

## Contract & Honesty
- **Sources:** Ground all entities, PTMs, compartments, edges, and values in `/input/` and `artifacts/figure-workorder.json`. Never fabricate from legacy metadata or wrong `domain`.
- **Status:** `complete` (all met); `partial` (missing auxiliary file, fallback renderer, or conflict—disclose via `add_conflict_callout` + `exceptions`); `blocked` (primary corrupt/missing—no fake figure).
- **Outputs (`/app/output/`):** `.svg` (+`.drawio` for draw.io edits), 300 DPI `.png`, 1-page vector `.pdf`, `edit_record.json`, `result.json` (`case.json` `output_contract` keys).
- **Text & CJK:** 1-3 word labels (`sublabel` for sites/aliases); no `case_id`, filenames, page refs, palette names, or `snake_case`. CJK/plots: `matplotlib.use("Agg")`, `axes.unicode_minus=False`, CJK sans fallback (`Noto Sans CJK SC`, `WenQuanYi Zen Hei`, `Microsoft YaHei`, `SimHei`).

## Workflow (7-12 Requests — Fast & Direct)
1. **Intake:** Run `intake.py` + read `case.json`, `task.md`, `figure-workorder.json` (in parallel). Corrupt/missing primary -> `audit_export.py --mode blocked` and stop.
2. **Inspect:** Read `intake_summary.json` text/OCR/tables + small raw inputs; call `read_image` on key `work/pdf_pages/*.png` for PDF figures/scans.
3. **Build directly:** Call the Inline API Quick-Card below (all `Canvas.add_*` ignore unknown `**_extra`). **Skip listing/reading `scripts/*.py`, `--help`, or refs unless a call throws an error** (or peek `layout_recipes.md` once for an unfamiliar topology). Keep planning brief—write `work/build_figure.py` (~80-150 LOC) promptly with approximate grid/polar coordinates instead of over-calculating exact pixels in one turn, then refine after seeing `PREVIEW_PNG` (never raw XML risking 16K truncation).
4. **Checkpoint:** `audit_export.py --mode checkpoint --run-script work/build_figure.py ...` (atomic save to `/app/output/` + `work/preview_inspect.png`). Do **not** write custom `verify_*.py`, diff, or crop scripts—`audit_export.py` already runs DOM geometry, `defs`, font glyphs, `edit_probe`, PDF round-trip, `diff_source_proof`, and badge-border checks.
5. **Verify & Seal:** Inspect `PREVIEW_PNG` (`work/preview_inspect.png`) once. Run <=1 polish (`--mode fast --preview-checked`) only if defects/visual glitches exist, else run the printed `<1s` fast-seal command (`--mode final --preview-checked`). **STOP immediately on `[SEALED]` / `[DONE_STOP_EDITING]`** (never raise `--max-attempts` after a 0-defect seal).

## Grammar
- **3-Axis:** *polarity* (marker+color) x *directness* (`direct` solid, `indirect` dashed, `hypothetical` dotted) x *PTM/LOF* (`ptm`, `lof`); unresolved=`unspecified`.
- **Reactions:** substrate->product=`conversion`; enzyme `catalysis`->edge midpoint (`add_catalysis_to_edge`); cofactors=`add_cofactor_arc`.
- **Membranes:** Transporters & ectoenzymes ON membrane (`add_receptor`); route substrates *through* transporters; `antibody_y` hits cognate antigen only.
- **Layout & Quant:** Align dual-state rows horizontally; merge synonyms; italicize genes (`kind="gene"`); keep WT polarity on `lof=True`. Zero-centered `RdBu_r` (`log2fc=`, `quant_vlim=`) + `is_na=True` (hatch, never `0`). Disclose conflicts/gaps via `add_conflict_callout` + `exceptions`.

## Inline API Quick-Card
```python
import sys; sys.path.insert(0,"/skills/weekly-skill/scripts")
import bio_canvas as bc, _svg_edit as se
# intake: python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
g=bc.layout_grid(x,y,w,h,cols,rows,pad_x=16,pad_y=16) # [r][c]=(cx,cy,cw,ch)
fl,tx=bc.map_rdbu_r(val,vlim=3.5)
c=bc.Canvas(width=1400,height=900,title="",subtitle="",case_id="",quant_vlim=3.5,quant_label="log2FC",lang="en")
r=c.add_panel(pid,title,x,y,w,h,letter=None) # ->(ix,iy,iw,ih)
r=c.add_compartment(cid,label,x,y,w,h,kind="cytosol",dashed=False) # ->(ix,iy,iw,ih)
c.add_membrane(mid,x1,y1,x2,y2,thickness=20,label=None,style="bilayer")
r=c.add_cell(cid,label,x,y,w,h,kind="t_cell",membrane_thickness=11,row_label=None)
r=c.add_organelle(oid,label,x,y,w,h,kind="mitochondrion") # nucleus|er|golgi|vesicle
c.add_receptor(rid,label,cx,cy,w=130,h=46,orientation="h",archetype="single_pass",sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,source_ref=None)
# orient: h|v; archetype: single_pass|dimer|channel|gpcr|peripheral|antibody_y
c.add_node(nid,label,cx,cy,w=136,h=48,kind="protein",shape=None,sublabel=None,log2fc=None,is_na=False,lof=False,ptm=None,ptm_pos="ne",conflict=False,italic=None,auto_size=True,compartment="cytosol",species="human",source_ref=None)
# kind: protein|receptor|kinase|enzyme|phosphatase|tf|gene|complex|metabolite|drug|cytokine|process|cell
c.add_dna_tss(did,gene_label,cx,cy,w=170,motif=None,log2fc=None,is_na=False,compartment="nucleus",species="human",source_ref=None)
c.add_domain_bar(bid,protein_label,x,y,w,length_aa,domains,sites=None,h=30,source_ref=None) # (s,e,lbl,col);(pos,lbl,col)
nids,eids=c.add_cycle_nodes(prefix,items,cx,cy,rx,ry,start_deg=-90,clockwise=True,auto_edges=True,edge_polarity="conversion",compartment="cytosol") # [{id,label,kind?,log2fc?,is_na?}]
eid,mid_xy=c.add_edge(src,dst,polarity="activation",directness="direct",label=None,ptm=None,style="auto",port_src="auto",port_dst="auto",via=None,curve=0,source_ref=None,eid=None)
# polarity: activation|inhibition|catalysis|conversion|reversible|binding|recruitment|translocation|cleavage|unspecified
# directness: direct|indirect|hypothetical; style: auto|straight|ortho|curve; port: auto|n|s|e|w
c.add_catalysis_to_edge(enz_id,edge_id,label=None,polarity="catalysis",style="curve",curve=0,source_ref=None)
c.add_cofactor_arc(edge_id,substrate,product,side="auto",radius=26)
c.add_text_note(text,x,y,w=None,fs=11,color="#334155",bold=False,italic=False,align="start",bg=None,border=None)
c.add_conflict_callout(x,y,w,items,title="Notes & Data Conflicts")
c.add_diverging_bar_panel(x,y,w,h,items,title,metric_label="NES",vlim=None,letter=None,show_balance=True,summary_bullets=None) # [{label,value,sem?,pval?,is_na?}]
c.add_matplotlib_panel(fig,x,y,w,h,panel_id="mpl",letter=None,title=None)
c.add_auto_legend(x=24,y=None,w=None,lang=None,extra_items=None,show_italic_rule=True)
c.add_decision("..."); c.save("work/fig.svg",manifest_path="work/manifest.json")
tree,root=se.load_svg(p); el=se.find_by_id(root,"id"); els=se.find_text(root,"q")
se.set_text(el,"t"); se.set_attr(el,stroke="#B91C1C"); se.set_style_prop(el,"fill","#FFF")
se.ensure_marker(root,mid,kind); se.set_edge_marker(root,el,marker_end=mid,stroke="#B91C1C")
se.add_ptm_badge(root,parent,bid,"P",x,y,avoid_borders=[y1,y2])
se.save_svg_and_diff(tree,orig,out_svg,rec_path,notes)
se.edit_drawio(src,out,edits,rec_path) # set_label|set_style|set_geometry|add_cell|add_edge|remove_cell
# export: python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint|fast|final|blocked --svg work/fig.svg --out-dir /app/output [--run-script work/build_figure.py] [--manifest work/manifest.json] [--intake work/intake_summary.json] [--diff-source /input/orig.svg] [--preview-checked] [--max-attempts 2] [--decision "..."] [--extra-json work/extra.json]
```

Optional refs (only if needed): `references/layout_recipes.md`, `references/bio_visual_grammar.md`, `examples/*.md`.
