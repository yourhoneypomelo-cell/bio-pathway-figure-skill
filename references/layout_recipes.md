# Layout Recipes (`v5.6.6`)
Prepend `sys.path.insert(0, "/skills/weekly-skill/scripts")`. Compartments auto-infer; set `default_source_ref=`.

## 1. Multi-Compartment Cascade
```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts"); import bio_canvas as bc
c = bc.Canvas(1320,840,"Signaling & Metabolic Cascade",quant_vlim=3.0,default_source_ref="p2 Fig1")
c.add_compartment("ex","Extracellular",40,72,1240,104,"extracellular")
c.add_membrane("pm",40,188,1280,188,label="Plasma Membrane")
c.add_compartment("cy","Cytosol",40,206,1240,380,"cytosol")
c.add_organelle("mi","Mitochondrion",850,255,390,260,"mitochondrion")
c.add_compartment("nu","Nucleus",40,602,1240,140,"nucleus",dashed=True)
c.add_node("la","Ligand-A",240,114,kind="cytokine"); c.add_node("se","Solute-S",550,114,kind="metabolite")
c.add_receptor("rr","Receptor-R",240,188,archetype="dimer",log2fc=1.4,source_ref="quant.csv")
c.add_receptor("tt","Transporter-T",550,188,archetype="channel")
c.add_node("kk","Kinase-K",240,330,kind="kinase",log2fc=2.1,ptm="P",significance="**",source_ref="quant.csv")
c.add_node("si","Solute-S",550,320,kind="metabolite"); c.add_node("pp","Product-P",550,490,kind="metabolite")
c.add_node("ee","Enz-E1",400,405,kind="enzyme",log2fc=1.9,source_ref="quant.csv"); c.add_dna_tss("gg","GENE1",240,672,log2fc=2.4)
c.add_edge("la","rr","binding"); c.add_edge("rr","kk","activation",ptm="P",weight=1.3); c.add_edge("kk","gg","activation","indirect")
c.add_edge("se","tt","translocation"); c.add_edge("tt","si","translocation")
eid,_ = c.add_edge("si","pp","conversion"); c.add_catalysis_to_edge("ee",eid); c.add_cofactor_arc(eid,"ATP","ADP","right")
c.add_auto_legend(40,760,1240); c.save("work/fig.svg","work/manifest.json")
```

## 2. Cyclic Metabolic Ring
```python
c = bc.Canvas(1240,800,"Metabolic Ring",quant_vlim=2.5,default_source_ref="p3 Fig2")
c.add_compartment("cy","Cytosol",40,80,1160,620,"cytosol"); c.add_organelle("om","Organelle",280,110,680,190,"mitochondrion")
c.add_receptor("ac","Antiporter-C",620,300,archetype="channel",is_na=True,source_ref="quant.csv")
_,eids = c.add_cycle_nodes("cyc",[{"id":f"m{i}","label":f"Metab-{i}","kind":"metabolite"} for i in range(1,6)],620,415,245,170)
c.place_ring_enzymes(eids,[{"id":f"e{i}","label":f"Enz-{i}","log2fc":v} for i,v in enumerate([1.8,1.2,-0.9,0.6],1)],84)
c.add_cofactor_arc(eids[1],"ATP","AMP"); c.add_auto_legend(40,720,1160,show_italic_rule=False); c.save("work/fig_cycle.svg","work/manifest.json")
```

## 3. Dual-State Multi-Cell
```python
c = bc.Canvas(1320,840,"Dual-State",default_source_ref="p4 Fig3")
for i,(p,ltr,ttl,blk) in enumerate([("a","A","Baseline",False),("b","B","Blockade",True)]):
    rcx,rcy,rw,rh = bc.layout_grid(36,80,1248,660,1,2,12,18)[i][0]
    ix,iy,iw,ih = c.add_panel(f"p_{p}",ttl,rcx-rw/2,rcy-rh/2,rw,rh,ltr)
    c.add_cell(f"{p}1","Sender",ix+10,iy+12,300,ih-24,"donor",row_label=ltr); c.add_cell(f"{p}2","Effector",ix+500,iy+12,450,ih-24,"effector",row_label=ltr)
    y1,y2 = iy+92,iy+190
    c.add_receptor(f"{p}l1","Lig-1",ix+310,y1,40,74,"v"); c.add_receptor(f"{p}r1","Rec-1",ix+500,y1,40,74,"v","dimer")
    c.add_receptor(f"{p}l2","ChkLig",ix+310,y2,40,74,"v"); c.add_receptor(f"{p}r2","ChkRec",ix+500,y2,40,74,"v")
    c.add_node(f"{p}k","Kin-K",ix+680,y1,kind="kinase"); c.add_node(f"{p}p","Phos-P",ix+680,y2,kind="phosphatase")
    c.add_edge(f"{p}l1",f"{p}r1","binding"); c.add_edge(f"{p}r1",f"{p}k","activation")
    if not blk: c.add_edge(f"{p}l2",f"{p}r2","binding"); c.add_edge(f"{p}r2",f"{p}p","recruitment"); c.add_edge(f"{p}p",f"{p}k","inhibition")
    else: c.add_receptor(f"{p}ab","mAb",ix+405,y2-6,66,38,archetype="antibody_y"); c.add_edge(f"{p}ab",f"{p}r2","inhibition")
c.add_auto_legend(36,758,1248); c.save("work/fig.svg","work/manifest.json")
```

## 4. 4-Panel Composite + Matplotlib
```python
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt, bio_canvas as bc
c = bc.Canvas(1320,880,"Composite",default_source_ref="p5 Fig4"); g = bc.layout_grid(36,80,1248,650,2,2,20,20)
cx,cy,w,h = g[0][0]; ix,iy,iw,ih = c.add_panel("pA","Domains",cx-w/2,cy-h/2,w,h,"A")
c.add_domain_bar("pq","Prot-Q",ix+24,iy+92,iw-48,650,[(20,140,"NTD","#BFDBFE"),(180,420,"Kinase","#FDE68A")],[(215,"K215R","#B91C1C")])
cx,cy,w,h = g[0][1]; ix,iy,iw,ih = c.add_panel("pB","Toggle",cx-w/2,cy-h/2,w,h,"B")
c.add_node("ra","Rep-A",ix+150,iy+145,kind="tf"); c.add_node("rb","Rep-B",ix+iw-150,iy+145,kind="tf")
c.add_edge("ra","rb","inhibition",style="curve",curve=-0.25); c.add_edge("rb","ra","inhibition",style="curve",curve=-0.25)
cx,cy,w,h = g[1][0]; c.add_diverging_bar_panel(cx-w/2,cy-h/2,w,h,[{"label":"M1","value":2.3,"sem":0.16},{"label":"M2","value":-1.8,"sem":0.19}],"Enrich",letter="C")
cx,cy,w,h = g[1][1]; fig,ax = plt.subplots(figsize=((w-32)/96,(h-62)/96),dpi=150)
ax.semilogx([1e-3,1e-2,0.1,1,10],[99,93,58,15,3],"o-",lw=2,label="Drug"); ax.set(xlabel="Dose",ylabel="%",ylim=(0,108)); ax.legend(frameon=False); fig.tight_layout()
c.add_matplotlib_panel(fig,cx-w/2,cy-h/2,w,h,"pD","D","Dose"); plt.close(fig)
c.add_conflict_callout(36,750,490,["Primary table over draft."]); c.add_auto_legend(546,750,738); c.save("work/fig.svg","work/manifest.json")
```

## 5. Surgical `.svg` & `.drawio` Edit
```python
import _svg_edit as se
tree,root = se.load_svg("/input/source.svg"); se.set_text(se.find_by_id(root,"lbl-b"),"Kin-B")
ed = se.find_by_id(root,"e1"); se.set_edge_marker(root,ed,marker_end="tbar-inh",stroke="#B91C1C")
se.add_ptm_badge(root,ed.getparent(),"ptm1","P",240,320,avoid_borders=[180,420])
se.save_svg_and_diff(tree,"/input/source.svg","work/ed.svg","work/edit_record.json",["Updated"])
se.edit_drawio("/input/s.drawio","/app/output/o.drawio",[{"op":"set_label","id":"c0","label":"New"},{"op":"add_edge","id":"e1","source":"c1","target":"c2","style":"endArrow=dash;"}],"work/diff.json")
```

## 6. Source-Data `.xlsx`/`.csv` Bar Chart
```python
import json, numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt, bio_canvas as bc
from pathlib import Path
plt.rcParams.update({"axes.unicode_minus":False,"font.sans-serif":["Noto Sans CJK SC","WenQuanYi Zen Hei","Microsoft YaHei","SimHei","DejaVu Sans"]})
obj = json.loads(sorted(Path("work/intake/tables").glob("*.json"))[0].read_text("utf-8"))
tbl = next(iter(obj["sheets"].values())) if "sheets" in obj else obj
rows = [dict(zip(tbl["headers"],r)) for r in tbl["rows"] if any(str(v).strip() for v in r)]
x,bw,pw,ph = np.arange(len(rows)),0.36,620,480; fig,ax = plt.subplots(figsize=((pw-32)/96,(ph-62)/96),dpi=150)
ax.bar(x-bw/2,[float(r["ctrl_mean"]) for r in rows],bw,yerr=[float(r["ctrl_sem"]) for r in rows],capsize=3,color="#94A3B8",label="Ctrl")
ax.bar(x+bw/2,[float(r["treat_mean"]) for r in rows],bw,yerr=[float(r["treat_sem"]) for r in rows],capsize=3,color="#2563EB",label="Treat")
ax.set_xticks(x,[str(r["target"]) for r in rows]); ax.set_ylabel("Relative level (mean ± SEM, n=3)")
ax.spines[["top","right"]].set_visible(False); ax.legend(frameon=False)
for i,r in enumerate(rows):
    if r.get("sig"): ax.text(i,max(float(r["ctrl_mean"])+float(r["ctrl_sem"]),float(r["treat_mean"])+float(r["treat_sem"]))*1.08,str(r["sig"]),ha="center",fontsize=9,fontweight="bold")
fig.tight_layout()
c = bc.Canvas(1320,620,"Assay",lang="zh",default_source_ref="data.xlsx")
c.add_matplotlib_panel(fig,36,76,pw,ph,"pBar","A","Mean ± SEM"); plt.close(fig); c.save("work/fig.svg","work/manifest.json")
```
