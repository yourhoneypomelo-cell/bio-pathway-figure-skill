---
name: bio-pathway-figure
description: Construct or surgically edit biological pathway diagrams (editable SVG, 300 DPI PNG, 1-page vector PDF, edit_record.json, result.json) from papers, tables, or third-party SVGs using 3-axis biological grammar, multi-tier renderer, and Text-First audit.
---

# Bio-Pathway Figure

## HARD CONTRACT
1. **BUDGET:** Target `8-14` reqs; max `24` (`<=4` Blocked; 64/900s cap); never skip sources/visual check.
2. **FORBIDDEN:** `import inspect`, read/grep `scripts/*.py`, probe renderers (5 built-in), micro-edit builder, post-seal `ls`/read after `[FINAL_LOCKED_STOP_NOW]`, fake `playwright`/`PIL`/edit `result.json` on `[TIER6_ENVIRONMENT_LOCKED]` (STOP `partial`). Read `references/*.md` only for rare species/non-cascade recipes.
3. **HYBRID LAYOUT:** Default `bc.AutoPathway` (`<=120 LOC`, 0 truncation) for cascades/synapses (2-state `>=3`-cell TME: ONE 6-cell `layout='multi_cell'` 2-row). Permit explicit 2D `bc.Canvas` (`add_compartment`/`add_node`/`add_edge`/`embed_matplotlib_panel`/`save(svg,manifest)`) for **non-cascade topologies** (cycle/ring, stacked wide A+B, timeline, CRISPR/genetic circuit, protein domains, 2x2 A/B/C/D).
4. **VISUAL CHECK & FAST SEAL:** After `checkpoint --preview`, inspect `preview_inspect.png` ONCE (`read_image`). Clean (`defect_score==0`): `--mode final --preview-checked` (auto-preserves `manifest`/`intake`, `<1s`, 0 re-render). Else `<=3` fixes (always pass `--manifest` when modifying). STOP on `[FINAL_LOCKED_STOP_NOW]`/`[TIER6_ENVIRONMENT_LOCKED]`.
5. **CLI/CJK/Grammar:** `python3 -B`; `<SKILL_DIR>`=`/skills/weekly-skill` (or `intake.py` L1). `audit_export.py`: `--status complete|partial`, `--exception`/`--uncertainty`/`--confirm-item`/`--decision`/`--extra-json` -> `[VERIFIED_OUTPUTS]`. CJK: `matplotlib.use("Agg")`, `axes.unicode_minus=False`, `font.sans-serif=["Liberation Sans","Arial","DejaVu Sans","Noto Sans CJK SC","WenQuanYi Zen Hei","WenQuanYi Micro Hei","Noto Sans CJK JP","Noto Sans SC","Droid Sans Fallback","Microsoft YaHei","SimHei"]`. Up=`#B2182B`, down=`#2166AC`, `label<=2`w (`ptm="Ser79-P"`), merge synonyms (`PKB`/`AKT1`), `kind="gene"` italic (`Trp53`/`TP53`), WT polarity on LOF (`lof=True`), solid `translocation`, ignore wrong `domain`, never fabricate. **No `case_id`/file/page/meta/`RdBu_r`/`snake_case` in figure text or duplicate `extra_legend()`!**

## Workflow (4T Blocked / 8-14T Create/Edit)
1. **T1 Intake (PARALLEL):** `python3 -B <SKILL_DIR>/scripts/intake.py <in> <w>` + read `case.json`, `task.md`, `figure-workorder.json`. `MODE=BLOCKED` -> `audit_export.py --mode blocked --work <w> --out <o>` -> **STOP `[DONE_STOP_NOW]`**.
2. **T2 Sources (1-2T):** Read `key_sections.txt` (else `full_text.txt`), `ocr_page_*.txt`, `tables/*.json`, `page_*.png`/`p*_img*.png`.
3. **T3 Plan (SEPARATE turn; never T3+T4 -> 16K crash):** Write 12-18 line `/app/work/plan.txt` (0 Py). Polarities: enzyme->product=`catalysis` (`GPX4`->`Lipid-OH`, not `Lipid-OOH`; never substrate->enzyme or LOF `--|` substrate), inhibitor/detox->target=`inhibition`, driver->product=`activation`, unresolved=`unspecified` (1 headless edge).
   - **Completeness & Localization:** `A->B` by `E`: `A->B` + `E->B` (`catalysis`, cosubstrate`->E`); ectonucleotidase (`ATP->AMP->Adenosine`) irreversible. Transporters/ectoenzymes ON membrane (`receptor`/`synapse_receptor`); secreted ECM (`MMP2`/`TIMP1`) in `extracellular`/`ecm` (genes in `nucleus`); soluble mAbs (`Anti-PD-1`) in `cleft`/`extracellular` inhibit surface receptors (never intracellular `SHP2`), severing `PD-1:PD-L1` in blockade; T-cell synapse always wires `TCR-CD3->ZAP70`; antiporter (`extra->T->cyto`; `cyto->T->extra`); PTM on target only; 0 orphans.
4. **T4 Builder (1 `write`):** `/app/work/build_figure.py` or `apply_edit.py` (`EDIT_EXISTING_SVG`: never redraw; added badges inside compartment, `>=8px` from borders).
5. **T5 Checkpoint:** `python3 -B <SKILL_DIR>/scripts/audit_export.py --run-script /app/work/build_figure.py --mode checkpoint --work <w> --out <o> --svg <svg> --manifest <m> [--diff-source <orig> --edit-log <log>] [--status partial] [--decision/--extra-json] --preview`.
6. **T6-8 Inspect & Seal (`<=3` tries):** `read_image` `preview_inspect.png` ONCE -> clean (`defect_score==0`): `--mode final --svg <svg> --preview-checked` (`<1s`); else `--mode fast --svg <v2> --manifest <m> --preview-checked` (then `--mode final --manifest <m>` if unsealed) -> **STOP `[FINAL_LOCKED_STOP_NOW]`**.

## Inline API Quick-Card (`**_extra` ok; never read `scripts/*.py`)
```python
import sys; sys.path.insert(0,"<SKILL_DIR>/scripts")
import bio_canvas as bc

# A. CREATE: Vertical Cascade
p=bc.AutoPathway(title="...",subtitle="...",case_id="...",source_refs=["..."],quant_vlim=3.5,layout="vertical_cascade")
p.band("extra","Extracellular",kind="extracellular") # extracellular|cytosol|nucleus|panel
p.membrane("pm",label="Plasma Membrane")
p.band("cyto","Cytosol",kind="cytosol")
p.organelle("mito","Mitochondrion",in_band="cyto",kind="mitochondrion") # mitochondrion|er|golgi
p.band("nuc","Nucleus",kind="nucleus")
p.receptor("slc","SLC7A11-SLC3A2",on="pm",kind="channel",log2fc=None,sublabel=None,source_ref="p1") # rtk|gpcr|channel|tcr_mhc
p.node("akt","AKT1 (PKB)",in_="cyto",kind="kinase",log2fc=1.8,is_na=False,sublabel="Ser473-P",lof=False,aliases=["PKB"],source_ref="csv")
# kinds: protein|receptor|kinase|tf|gene(italic)|complex|family|metabolite|drug|cytokine|process
p.dna_tss("gclc","GCLC",in_="nuc",promoter="ARE",species="human",source_ref="p2")
p.cofactor("nadph",near_node="gpx4",from_label="NADPH",to_label="NADP+",side="right")
p.edge("src","dst",polarity="inhibition",ptm="Ser79-P",directness="direct",label=None,curve=0.0,source_ref="p3")
# polarities: activation|inhibition|catalysis|reversible|binding|recruitment|translocation(solid)|cleavage_degradation|unspecified
# directness: direct|indirect|hypothetical | ptm: P|Ub|Ac|Me|SUMO|OH|Gly|"Ser79-P"
p.right_barh_panel("b",labels=["A"],values=[2.4],errors=[0.2],title="B",xlabel="NES",source_ref="xlsx")
p.right_matplotlib("b",fig,title="B",data_records=[{"pathway":"A","NES":2.4}],source_ref="xlsx")
p.extra_legend("#475569","Italic=gene; Upright=protein")
p.save("/app/work/v1/fig.svg","/app/work/v1/manifest.json")

# B. MULTI-CELL TME (auto-pairs synapses; 6 cells auto 2-row)
t=bc.AutoPathway(title="...",subtitle="...",case_id="...",layout="multi_cell")
t.cell("tumor","Tumor",kind="tumor_cell",has_nucleus=False)
t.cell("cd8","CD8+ T",kind="t_cell",has_nucleus=True,nucleus_label="CD8+ Nuc") # nuc="cd8_nucleus"
t.cell("treg","Treg",kind="treg_cell",has_nucleus=False) # clefts:"cleft_0","cleft_1"; drugs:in_="cleft_0"
t.synapse_receptor("pdl1","PD-L1",cell_id="tumor",side="right",kind="tcr_mhc")
t.synapse_receptor("pd1","PD-1",cell_id="cd8",side="left",kind="tcr_mhc")
t.node("shp2","SHP2",in_="cd8")
t.dna_tss("ifng","IFNG",in_="cd8_nucleus",promoter="NFAT/AP-1")
t.state_card("Untreated",["PD-1->SHP2","SHP2--|CD28->TOX"],kind="untreated")
t.state_card("Anti-PD-1",["Anti-PD-1--|PD-1","->IFNG"],kind="treated")
t.save("/app/work/v1/tme.svg","/app/work/v1/manifest.json")

# C. EDIT SVG (lxml; id-less _svg_edit: find/edit_text_by_content, recolor, add_node/edge, remove_element)
doc=bc.load_svg("/input/in.svg")
bc.edit_text(doc,"lbl-erk","ERK2 (MAPK1)",preserve_tspans=True)
bc.ensure_marker(doc,"old-arrow",kind="activation",color="#334155")
bc.set_edge_polarity(doc,"edge-akt-foxo",marker_end_id="tbar-inh",stroke="#B91C1C")
bc.add_badge_near(doc,"edge-akt-foxo","P (Ser253)",dx=44,dy=0)
bc.save_svg(doc,"/app/work/v1/ed.svg",edit_log_path="/app/work/v1/edit_log.json")
```
