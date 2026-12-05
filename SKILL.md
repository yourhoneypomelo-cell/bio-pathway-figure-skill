---
name: bio-pathway-figure
description: Construct or surgically edit biological pathway diagrams (editable SVG, 300 DPI PNG, 1-page vector PDF, edit_record.json, result.json) from papers, tables, or third-party SVGs using 3-axis biological grammar, multi-tier renderer, and Text-First audit.
---

# Bio-Pathway Figure

## HARD CONTRACT
1. **BUDGET:** `<=16` reqs (`<=4` Blocked), `<=240s` (>20 FAILS).
2. **FORBIDDEN:** `import inspect`, read/grep `skills/`, probe renderers (`audit_export.py` has 5 tiers), micro-edit `build_figure.py` (1 `write`), `ls`/`Get-ChildItem`/read `result.json` after `[FINAL_LOCKED_STOP_NOW]`, or direct `playwright`/`chromium`/`PIL`/edit `result.json` on `[TIER6_ENVIRONMENT_LOCKED]` (STOP `status=partial`!).
3. **ZERO LAYOUT MATH:** ALWAYS `bc.AutoPathway` (NEVER `bc.Canvas(x,y)`; auto-layouts 30+ nodes/TME, 0 coords, 180mm fonts, collision-free edges/badges); **OMIT `col`/`row`**!
4. **CHAIN & AUTO-SEAL:** Run `audit_export.py --run-script <py>` in 1 `shell` (aborts on error). `checkpoint`/`fast` run `edit_probe`+PDF parity & **auto-seal 5 outputs** at `defects=0` or `attempt=2/2` -> `[FINAL_LOCKED_STOP_NOW]` STOP (NO `--mode final`/`read_image`/checks)!
5. **CLI/CJK/Grammar:** `python -B`; `<SKILL_DIR>`=Line 1 of `intake.py`. `audit_export.py`: `--status complete|partial`, repeatable `--exception`/`--uncertainty`/`--confirm-item`, prints `[VERIFIED_OUTPUTS]`. CJK: `matplotlib.use("Agg")`, `axes.unicode_minus=False`, `font.sans-serif=["Liberation Sans","Arial","DejaVu Sans","Noto Sans CJK SC","Noto Sans CJK JP","WenQuanYi Micro Hei","Microsoft YaHei","SimHei"]`. Up=`#B2182B`, down=`#2166AC`, edge `label<=2` words (`ptm="Ser79-P"`), merge synonyms (`PKB`/`AKT1`), `kind="gene"` italic (`Trp53`/`TP53`), WT polarity on LOF (`lof=True`), solid `translocation`, ignore wrong `domain`, never fabricate. **NEVER put `case_id`, file/page refs (p.2/xlsx), or meta-notes ("PKB merged","mouse gene") in titles/subtitles/nodes, or repeat auto arrow/T-bar/hatch swatches in `extra_legend()`!**

## Workflow (4T Blocked/8-13T Create/Edit)
1. **T1 Intake+Inputs (PARALLEL):** `python -B <SKILL_DIR>/scripts/intake.py <in> <work>` + read `case.json`, `task.md`, `figure-workorder.json`.
   - **`MODE=BLOCKED`**: `python -B <SKILL_DIR>/scripts/audit_export.py --mode blocked --work <work> --out <out>` -> **STOP `[DONE_STOP_NOW]`**.
2. **T2 Sources (PARALLEL, 1 turn):** Read `key_sections.txt` (else `full_text.txt`), `ocr_page_*.txt`, `tables/*.json`, `page_*.png`/`p*_img*.png`.
3. **T3 Biology Plan (Create -- SEPARATE turn; NEVER combine T3+T4 -> 16K crash!):** Write ONLY 12-18 line `/app/work/plan.txt` (ZERO Python/edge-counting!). Polarities: enzyme->product=`catalysis` (NEVER substrate->enzyme or down/LOF enzyme `--|` substrate!), inhibitor/detox/antioxidant->target=`inhibition`, biosynthesis/driver->product=`activation`, unresolved/undirected=`unspecified` (1 headless edge).
   - **Completeness & Localization:** Enzymatic reaction (`A->B` by `E`): ALWAYS draw BOTH `A->B` (substrate->product, `activation`/`reversible`) AND `E->B` (`catalysis`, +cosubstrate`->E` if coupled) -- NEVER disconnect `A` from `B`! Place membrane transporters/ectoenzymes ON plasma membrane (`receptor`/`synapse_receptor`), secreted/extracellular proteins & metabolites in `extracellular`/`ecm`/`cleft` (NEVER cytosol), exact antiporter polarity (import `extracellular->transporter->cytosol`; export `cytosol->transporter->extracellular`), attach PTMs (`Ser79-P`,`Ser473-P`) ONLY to the exact source-modified protein, and wire full upstream->downstream cascades (0 orphans, 0 dead-end intermediates).
4. **T4 Builder (1 `write`):** Translate `plan.txt` 1:1 to `/app/work/build_figure.py` (OMIT `col`/`row`) or `/app/work/apply_edit.py` (`EDIT_EXISTING_SVG`: NEVER redraw).
5. **T5 Checkpoint (1 `shell`):** `python -B <SKILL_DIR>/scripts/audit_export.py --run-script /app/work/build_figure.py --mode checkpoint --work <work> --out <out> --svg <cand_svg> [--diff-source <orig_svg> --edit-log <log>] [--status partial] [--exception "..."] --preview` -> **STOP `[FINAL_LOCKED_STOP_NOW]`/`[TIER6_ENVIRONMENT_LOCKED]`!**
6. **T6-7 Repair (`[ONE_REPAIR_ALLOWED]`, max 1):** Read `<work>/preview_inspect.png` ONCE -> rewrite `build_figure.py` (1 `write`) -> rerun T5 with `--mode fast --svg <cand_v2_svg> --preview-checked` (1 `shell`) -> **STOP `[FINAL_LOCKED_STOP_NOW]`!**

## Inline API Quick-Card (accepts `**_extra`; NEVER read `scripts/*.py`!)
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
# directness: direct|indirect|hypothetical | ptm: P|Ub|Ac|Me|SUMO|OH|Gly or "Ser79-P"
p.right_barh_panel("b",labels=["PathA",...],values=[2.4,-1.9],errors=[0.2,0.1],title="Panel B",xlabel="NES±SEM",source_ref="xlsx") # prefer barh
p.right_matplotlib("b",fig,title="Panel B",data_records=[{"pathway":"...","NES":2.41}],source_ref="xlsx")
p.extra_legend("#475569","Italic=gene; Upright=protein")
p.save("/app/work/cand_v1/figure.svg","/app/work/cand_v1/content_manifest.json")

# B. MULTI-CELL TME (auto-pairs synapses)
t=bc.AutoPathway(title="...",subtitle="...",case_id="...",layout="multi_cell")
t.cell("tumor","Tumor",kind="tumor_cell",has_nucleus=False)
t.cell("cd8","CD8+ T",kind="t_cell",has_nucleus=True,nucleus_label="CD8+ Nuc") # nucleus="cd8_nucleus"
t.cell("treg","Treg",kind="treg_cell",has_nucleus=False) # clefts:"cleft_0","cleft_1"; drugs:in_="cleft_0"
t.synapse_receptor("pdl1","PD-L1",cell_id="tumor",side="right",kind="tcr_mhc") # ectoenzymes(CD39/CD73)
t.synapse_receptor("pd1","PD-1",cell_id="cd8",side="left",kind="tcr_mhc")
t.node("shp2","SHP2",in_="cd8")
t.dna_tss("ifng","IFNG",in_="cd8_nucleus",promoter="NFAT/AP-1") # nuc genes
t.state_card("Untreated",["PD-1->SHP2","SHP2--|CD28->TOX"],kind="untreated")
t.state_card("Anti-PD-1",["Anti-PD-1--|PD-1","->IFNG"],kind="treated")
t.save("/app/work/cand_v1/tme.svg","/app/work/cand_v1/content_manifest.json")

# C. EDIT SVG (lxml; keeps comments/CDATA/ns/matrix)
doc=bc.load_svg("/input/existing.svg")
bc.edit_text(doc,"lbl-erk","ERK2 (MAPK1)",preserve_tspans=True)
bc.ensure_marker(doc,"old-arrow",kind="activation",color="#334155")
bc.set_edge_polarity(doc,"edge-akt-foxo",marker_end_id="tbar-inh",stroke="#B91C1C")
bc.add_badge_near(doc,"edge-akt-foxo","P (Ser253)",dx=44,dy=0)
bc.save_svg(doc,"/app/work/cand_v1/edited.svg",edit_log_path="/app/work/cand_v1/edit_log.json")
```
