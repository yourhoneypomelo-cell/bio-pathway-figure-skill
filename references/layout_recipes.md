# Layout Recipes (`v5.2`)
Each block assumes `sys.path.insert(0, "<SKILL_DIR>/scripts")`.

## 1. Multi-Compartment Cascade

```python
import sys; sys.path.insert(0, "<SKILL_DIR>/scripts")
import bio_canvas as bc
c = bc.Canvas(1320,840,"Signaling & Metabolic Cascade",quant_vlim=3.0)
c.add_compartment("ex","Extracellular",40,72,1240,104,kind="extracellular")
c.add_membrane("pm",40,188,1280,188,label="Plasma Membrane")
c.add_compartment("cy","Cytosol",40,206,1240,380,kind="cytosol")
c.add_organelle("mi","Mitochondrion",850,255,390,260,kind="mitochondrion")
c.add_compartment("nu","Nucleus",40,602,1240,140,kind="nucleus",dashed=True)
c.add_node("la","Ligand-A",240,114,kind="cytokine",compartment="ex"); c.add_node("se","Solute-S",550,114,kind="metabolite",compartment="ex")
c.add_receptor("rr","Receptor-R",240,188,archetype="dimer",log2fc=1.4); c.add_receptor("tt","Transporter-T",550,188,archetype="channel")
c.add_node("kk","Kinase-K",240,330,kind="kinase",log2fc=2.1,ptm="P"); c.add_node("si","Solute-S",550,320,kind="metabolite")
c.add_node("pp","Product-P",550,490,kind="metabolite"); c.add_node("ee","Enz-E1",400,405,kind="enzyme",log2fc=1.9)
c.add_node("mm","Metab-M",1045,390,kind="metabolite",compartment="mi"); c.add_dna_tss("gg","GENE1",240,672,log2fc=2.4)
c.add_edge("la","rr",polarity="binding"); c.add_edge("rr","kk",polarity="activation",ptm="P")
c.add_edge("kk","gg",polarity="activation",directness="indirect")
c.add_edge("se","tt",polarity="translocation"); c.add_edge("tt","si",polarity="translocation")
eid,_ = c.add_edge("si","pp",polarity="conversion")
c.add_catalysis_to_edge("ee",eid); c.add_cofactor_arc(eid,"ATP","ADP",side="right")
c.add_edge("pp","mm",polarity="activation",directness="indirect")
c.add_auto_legend(40,760,1240); c.save("work/fig_cascade.svg","work/manifest.json")
```

## 2. Cyclic Metabolic Ring (`add_cycle_nodes` + `place_ring_enzymes`)

```python
import sys; sys.path.insert(0, "<SKILL_DIR>/scripts")
import bio_canvas as bc
c = bc.Canvas(width=1240,height=800,title="Metabolic Ring",quant_vlim=2.5)
c.add_compartment("cy","Cytosol",40,80,1160,620,kind="cytosol")
c.add_organelle("om","Organelle",280,110,680,190,kind="mitochondrion")
c.add_receptor("ac","Antiporter-C",620,300,archetype="channel",is_na=True)
items = [{"id":f"m{i}","label":f"Metab-{i}","kind":"metabolite"} for i in range(1,6)]
_,eids = c.add_cycle_nodes("cyc",items,620,415,245,170,start_deg=-90,clockwise=True)
c.place_ring_enzymes(eids,[
    {"id":"e1","label":"Enz-1","log2fc":1.8},
    {"id":"e2","label":"Enz-2","log2fc":1.2},
    {"id":"e3","label":"Enz-3","log2fc":-0.9},
    {"id":"e4","label":"Enz-4","log2fc":0.6},
],offset=84)
c.add_cofactor_arc(eids[1],"ATP","AMP"); c.add_node("ax","Allosteric-X",1075,180,kind="metabolite")
c.add_edge("ax","e1",polarity="activation",label="allosteric")
c.add_auto_legend(x=40,y=720,w=1160,show_italic_rule=False); c.save("work/fig_cycle.svg")
```

## 3. Dual-State Aligned Multi-Cell Comparison

```python
import sys; sys.path.insert(0, "<SKILL_DIR>/scripts")
import bio_canvas as bc
c = bc.Canvas(1320,840,"Dual-State: Baseline vs. Blockade")
rows = bc.layout_grid(36,80,1248,660,1,2,pad_x=12,pad_y=18)
for i,(p,ltr,ttl,blk) in enumerate([("a","A","Baseline",False),("b","B","Antibody-M",True)]):
    rcx,rcy,rw,rh = rows[i][0]
    ix,iy,iw,ih = c.add_panel(f"p_{p}",ttl,rcx-rw/2,rcy-rh/2,rw,rh,letter=ltr)
    c.add_cell(f"{p}1","Sender",ix+10,iy+12,300,ih-24,kind="donor",row_label=ltr)
    c.add_cell(f"{p}2","Effector",ix+500,iy+12,450,ih-24,kind="effector",row_label=ltr)
    y1,y2 = iy+92,iy+190
    c.add_receptor(f"{p}l1","Lig-1",ix+310,y1,w=40,h=74,orientation="v"); c.add_receptor(f"{p}r1","Rec-1",ix+500,y1,w=40,h=74,orientation="v",archetype="dimer")
    c.add_receptor(f"{p}l2","ChkLig",ix+310,y2,w=40,h=74,orientation="v"); c.add_receptor(f"{p}r2","ChkRec",ix+500,y2,w=40,h=74,orientation="v")
    c.add_node(f"{p}k","Kin-K",ix+680,y1,kind="kinase"); c.add_node(f"{p}p","Phos-P",ix+680,y2,kind="phosphatase")
    c.add_edge(f"{p}l1",f"{p}r1",polarity="binding"); c.add_edge(f"{p}r1",f"{p}k",polarity="activation")
    if not blk:
        c.add_edge(f"{p}l2",f"{p}r2",polarity="binding"); c.add_edge(f"{p}r2",f"{p}p",polarity="recruitment"); c.add_edge(f"{p}p",f"{p}k",polarity="inhibition")
    else:
        c.add_receptor(f"{p}ab","mAb-M",ix+405,y2-6,w=66,h=38,archetype="antibody_y"); c.add_edge(f"{p}ab",f"{p}r2",polarity="inhibition")
c.add_auto_legend(x=36,y=758,w=1248); c.save("work/fig_dual.svg")
```

## 4. 4-Panel `A/B/C/D` Composite (Domain Bar + Matplotlib + Callout)

```python
import sys; sys.path.insert(0, "<SKILL_DIR>/scripts")
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np, bio_canvas as bc
c = bc.Canvas(1320,880,"Multi-Panel Composite")
g = bc.layout_grid(36,80,1248,650,2,2,pad_x=20,pad_y=20)
cx,cy,w,h = g[0][0]
ix,iy,iw,ih = c.add_panel("pA","Domains (aa 1-650)",cx-w/2,cy-h/2,w,h,letter="A")
c.add_domain_bar("pq","Protein-Q",ix+24,iy+92,iw-48,650,[(20,140,"NTD","#BFDBFE"),(180,420,"Kinase","#FDE68A")],sites=[(215,"K215R","#B91C1C"),(360,"Y360F","#0369A1")])
cx,cy,w,h = g[0][1]
ix,iy,iw,ih = c.add_panel("pB","Toggle Switch",cx-w/2,cy-h/2,w,h,letter="B")
c.add_node("ra","Rep-A",ix+150,iy+145,kind="tf"); c.add_node("rb","Rep-B",ix+iw-150,iy+145,kind="tf")
c.add_edge("ra","rb",polarity="inhibition",style="curve",curve=-0.25); c.add_edge("rb","ra",polarity="inhibition",style="curve",curve=-0.25)
cx,cy,w,h = g[1][0]
c.add_diverging_bar_panel(cx-w/2,cy-h/2,w,h,[{"label":"Mod-1","value":2.3,"sem":0.16},{"label":"Mod-2","value":-1.8,"sem":0.19}],"Enrichment",letter="C")
cx,cy,w,h = g[1][1]
fig,ax = plt.subplots(figsize=(5.2,2.8),dpi=150)
ax.semilogx(np.array([0.001,0.01,0.1,1,10]),np.array([99,93,58,15,3]),"o-",lw=2,label="Drug-1")
ax.set(xlabel="Dose (uM)",ylabel="Viability (%)",ylim=(0,108)); ax.legend(frameon=False); fig.tight_layout()
c.add_matplotlib_panel(fig,cx-w/2,cy-h/2,w,h,panel_id="pD",letter="D",title="Dose-Response"); plt.close(fig)
c.add_conflict_callout(36,750,490,["Primary table plotted over conflicting draft note for Mod-2."])
c.add_auto_legend(x=546,y=750,w=738); c.save("work/fig_4panel.svg")
```

## 5. Surgical `.svg` & `.drawio` Edit

```python
import sys; sys.path.insert(0, "<SKILL_DIR>/scripts")
import _svg_edit as se
tree,root = se.load_svg("/input/source.svg")
se.set_text(se.find_by_id(root,"lbl-beta"),"Kinase-B (rev)")
ed = se.find_by_id(root,"edge-k-s")
se.set_edge_marker(root,ed,marker_end="tbar-inh",stroke="#B91C1C")
se.add_ptm_badge(root,ed.getparent(),"ptm-s120","P (Ser120)",240,320,avoid_borders=[180,420])
se.save_svg_and_diff(tree,"/input/source.svg","work/edited.svg","work/edit_record.json",["Updated"])
se.edit_drawio("/input/src.drawio","/app/output/out.drawio",[
    {"op":"set_label","id":"cell-title","label":"Updated Title"},
    {"op":"add_edge","id":"edge-new","source":"cell-drug","target":"cell-tgt","style":"endArrow=dash;strokeColor=#B91C1C;"},
    {"op":"add_cell","id":"cell-ptm","label":"P (Ser120)","x":380,"y":290,"width":72,"height":22},
],"work/drawio_diff.json")
```

## 6. Real Source-Data `.csv` / `.xlsx` Grouped Bar Chart

```python
import csv, sys; sys.path.insert(0, "<SKILL_DIR>/scripts")
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np, bio_canvas as bc

plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC","WenQuanYi Zen Hei","Microsoft YaHei","SimHei","DejaVu Sans"]

def load_rows(src_path, sheet=None):
    p = Path(src_path)
    if p.suffix.lower() == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
        ws = wb[sheet] if sheet else wb.active
        raw = [list(r) for r in ws.iter_rows(values_only=True) if any(x is not None and str(x).strip() for x in r)]
        wb.close()
        hdr = [str(x).strip() for x in raw[0]]
        return [dict(zip(hdr, r)) for r in raw[1:]]
    with p.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))

rows = load_rows("/input/source_data.csv") # cols: target, ctrl_mean, ctrl_sem, treat_mean, treat_sem
labels = [r["target"] for r in rows]
x = np.arange(len(labels)); bw = 0.36
fig, ax = plt.subplots(figsize=(5.6, 3.2), dpi=150)
ax.bar(x - bw/2, [float(r["ctrl_mean"]) for r in rows], bw, yerr=[float(r["ctrl_sem"]) for r in rows], capsize=3, color="#94A3B8", label="Control / 对照")
ax.bar(x + bw/2, [float(r["treat_mean"]) for r in rows], bw, yerr=[float(r["treat_sem"]) for r in rows], capsize=3, color="#2563EB", label="Treatment / 处理")
ax.set_xticks(x, labels); ax.set_ylabel("Relative Activity (a.u.)"); ax.spines[["top","right"]].set_visible(False)
ax.legend(frameon=False, loc="upper left"); fig.tight_layout()

c = bc.Canvas(1320, 620, "Source-Data Quantitative Comparison", lang="zh") # lang="zh" prioritizes CJK sans in SVG/PDF
c.add_matplotlib_panel(fig, 36, 76, 620, 480, panel_id="pBar", letter="A", title="Grouped Assay (mean ± SEM)")
plt.close(fig); c.save("work/fig_source_bar.svg", "work/manifest.json")
```
