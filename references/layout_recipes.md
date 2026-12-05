# Layout Recipes (`v6.1`)
Prepend `sys.path.insert(0, "/skills/weekly-skill/scripts")`. Compartments auto-infer; set `default_source_ref=` on `Canvas` & `source_ref=` on quant rows.

## 1. Membrane-to-Nucleus
```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts"); import bio_canvas as bc
c = bc.Canvas(1400, 900, "Signaling Cascade", quant_vlim=3, default_source_ref="Fig1")
c.add_compartment("ex","Extracellular",40,76,1320,96,kind="extracellular"); c.add_membrane("pm",40,186,1360,186,label="Membrane")
c.add_compartment("cy","Cytosol",40,204,1320,384); c.add_compartment("nu","Nucleus",40,604,1320,144,kind="nucleus",dashed=1)
c.add_receptor("rr","Rec-R",280,186,archetype="dimer",log2fc=1.4,source_ref="quant.csv")
c.add_nodes([("la","Lig-A",280,122,{"kind":"cytokine"}),("ss","Sub-S",760,300),("pp","Prod-P",760,490)],kind="metabolite")
c.add_nodes([("kk","Kin-K",280,350,{"kind":"kinase","log2fc":2.1,"ptm":"P","significance":"**"}),("ee","Enz-E",580,395,{"kind":"enzyme","log2fc":1.9})],source_ref="quant.csv")
c.add_dna_tss("gg","GENE1",280,676,log2fc=2.4,source_ref="quant.csv")
c.add_edges([("la","rr","binding"),("rr","kk","activation",{"ptm":"P","weight":1.3}),("kk","gg","activation",{"directness":"indirect"})])
e1,_ = c.add_edge("ss","pp","conversion"); c.add_catalysis_to_edge("ee",e1); c.add_cofactor_arc(e1,"ATP","ADP",side="right")
c.add_auto_legend(); c.save("work/fig.svg","work/manifest.json")
```

## 2. Circular Metabolic Ring
```python
import bio_canvas as bc
c = bc.Canvas(1320, 820, "Metabolic Ring", quant_vlim=2.5, default_source_ref="Fig2")
c.add_compartment("cy","Cytosol",40,76,1240,636); c.add_organelle("om","Mito",310,108,700,190,kind="mitochondrion")
c.add_receptor("ac","Antiporter",660,298,archetype="channel",is_na=1,source_ref="quant.csv")
_, eids = c.add_cycle_nodes("cyc",[{"id":f"m{i}","label":f"Met-{i}"} for i in range(1,6)],660,420,250,172)
c.place_ring_enzymes(eids,[{"id":f"e{i}","label":f"Enz-{i}","log2fc":v,"source_ref":"quant.csv"} for i,v in enumerate([1.8,1.2,-0.9,0.6],1)],offset=84)
c.add_cofactor_arc(eids[1],"ATP","AMP"); c.add_auto_legend(show_italic_rule=0); c.save("work/fig.svg","work/manifest.json")
```

## 3. Dual-State Multi-Cell
```python
import bio_canvas as bc
c = bc.Canvas(1360, 860, "Dual-State", default_source_ref="Fig3")
rows = bc.layout_grid(36, 76, 1288, 670, 1, 2)
for i,(p,L,ttl,blk) in enumerate([("a","A","Baseline",0),("b","B","Blockade",1)]):
    cx,cy,rw,rh = rows[i][0]; ix,iy,iw,ih = c.add_panel(f"p{p}",ttl,cx-rw/2,cy-rh/2,rw,rh,letter=L)
    for k,lb,ox,cw,kd in [("1","Sender",10,290,"stromal_cell"),("2","Effector",480,390,"t_cell"),("3","Reg",1040,200,"treg_cell")]:
        c.add_cell(f"{p}{k}",lb,ix+ox,iy+34,cw,ih-42,kind=kd) # >=140px cleft
    y1,y2 = iy+106, iy+204
    for r,lb,rx,ry in [("l1","Lig1",300,y1),("r1","Rec1",480,y1),("r2","ChkR",480,y2),("rg","RegR",1040,y1)]:
        c.add_receptor(f"{p}{r}",lb,ix+rx,ry,w=84,h=44,orientation="auto")
    c.add_node(f"{p}k","Kin-K",ix+675,y1,kind="kinase"); c.add_edges([(f"{p}l1",f"{p}r1","binding"),(f"{p}r1",f"{p}k","activation")])
    c.add_edge(f"{p}rg",f"{p}l1","inhibition",style="ortho",port_src="n",port_dst="n",via=[(ix+1040,iy+14),(ix+300,iy+14)])
    if blk: c.add_receptor(f"{p}ab","mAb-M",ix+390,y2,archetype="antibody_y"); c.add_edge(f"{p}ab",f"{p}r2","inhibition")
    else: c.add_edge(f"{p}r2",f"{p}k","inhibition")
c.add_auto_legend(); c.save("work/fig.svg","work/manifest.json")
```

## 4. Domain + Antiparallel Toggle
```python
import bio_canvas as bc
c = bc.Canvas(1360, 860, "Multi-Panel", default_source_ref="Fig4")
g = bc.layout_grid(36, 76, 1288, 640, 2, 2)
b = lambda r,k: (g[r][k][0]-g[r][k][2]/2,g[r][k][1]-g[r][k][3]/2,*g[r][k][2:])
ix,iy,iw,ih = c.add_panel("pA","Domains",*b(0,0),letter="A")
c.add_domain_bar("pq","Prot-Q",ix+24,iy+92,iw-48,650,[(20,140,"NTD","#BFDBFE"),(180,420,"Kin","#FDE68A")],[(215,"K215R","#B91C1C")])
ix,iy,iw,ih = c.add_panel("pB","Toggle",*b(0,1),letter="B") # Top L->R, bottom R->L: 0 X-crossings, >=36px gap
c.add_nodes([("pa","Prom-A",ix+145,iy+74),("ra","Rep-A",ix+iw-145,iy+74,{"kind":"tf"}),("pb","Prom-B",ix+iw-145,iy+196),("rb","Rep-B",ix+145,iy+196,{"kind":"tf"})],kind="gene")
c.add_edges([("pa","ra","activation"),("pb","rb","activation"),("ra","pb","inhibition"),("rb","pa","inhibition")])
c.add_diverging_bar_panel(*b(1,0),[{"label":"Mod-1","value":2.3,"sem":0.16},{"label":"Mod-2","value":-1.8,"sem":0.19}],"Enrich",letter="C")
c.add_conflict_callout(*b(1,1)[:3],["Table plotted over draft note."]); c.add_auto_legend(); c.save("work/fig.svg","work/manifest.json")
```

## 5. Surgical SVG & `.drawio` Edit
```python
import _svg_edit as se
t,r = se.load_svg("/input/src.svg"); se.set_text(se.find_by_id(r,"lbl-b"),"Kin-B")
ed = se.find_by_id(r,"edge-1"); se.set_edge_marker(r,ed,marker_end="tbar-inh",stroke="#B91C1C")
se.add_ptm_badge(r,ed.getparent(),"ptm-1","P (S120)",240,320,avoid_borders=[180,420])
se.save_svg_and_diff(t,"/input/src.svg","work/ed.svg","work/edit.json",["Rev"])
# audit_export.py --mode checkpoint --svg work/ed.svg --diff-source /input/src.svg --edit-log work/edit.json --out-dir /app/output
se.edit_drawio("/input/src.drawio","/app/output/out.drawio",[{"op":"set_label","id":"c-ttl","label":"Updated"},
 {"op":"add_edge","id":"e-new","source":"c-d","target":"c-t","style":"endArrow=dash;strokeColor=#B91C1C;"},
 {"op":"add_cell","id":"c-p","label":"P","x":380,"y":290,"width":48,"height":22}],"work/dio.json")
# .drawio: same + --svg /app/output/out.drawio --diff-source /input/src.drawio --edited-drawio /app/output/out.drawio --edit-log work/dio.json
```

## 6. Source-Data Matplotlib Panel
```python
import csv; from pathlib import Path; import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np, bio_canvas as bc
plt.rcParams.update({"axes.unicode_minus":False,"font.sans-serif":["Noto Sans CJK SC","SimHei","DejaVu Sans"]})
rows = list(csv.DictReader(Path("/input/data.csv").open(encoding="utf-8-sig"))) # or intake tables/*.json
cm,cs,tm,ts = zip(*[(float(r[k]) for k in ("ctrl","c_sem","treat","t_sem")) for r in rows])
x,bw,pw,ph = np.arange(len(rows)), 0.36, 620, 480; fig,ax = plt.subplots(figsize=((pw-32)/96,(ph-62)/96),dpi=150)
ax.bar(x-bw/2,cm,bw,yerr=cs,capsize=3,color="#94A3B8",label="Ctrl/对照"); ax.bar(x+bw/2,tm,bw,yerr=ts,capsize=3,color="#2563EB",label="Treat/处理")
ym = max(m+s for m,s in zip(cm+tm,cs+ts))
[ax.text(x[i],max(cm[i]+cs[i],tm[i]+ts[i])+ym*0.05,sg,ha="center",weight="bold") for i,r in enumerate(rows) if (sg:=r.get("sig","").strip()) and sg!="ns"]
ax.set(xticks=x,xticklabels=[r["target"] for r in rows],ylim=(0,ym*1.22)); ax.legend(frameon=False,ncol=2); fig.tight_layout()
c = bc.Canvas(1320,620,"Assay",lang="zh",default_source_ref="data.csv")
c.add_matplotlib_panel(fig,36,76,pw,ph,letter="A",title="Assay (mean ± SEM)"); plt.close(fig); c.save("work/fig.svg","work/manifest.json")
```
