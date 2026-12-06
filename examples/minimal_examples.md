# Minimal Synthetic Examples (`Ligand-X`, `Sensor-S1`, `Kinase-K1`, `Enz-E1`, `Met-0..3`)

## 1. Pathway + Cyclic Ring (`sk.Scene`)
```python
import pathlib, sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
import svg_kit as sk
sc = sk.Scene(1400, 880, vlim=3.5, default_sr="p1 Fig1", case_id="SYN-01")
sc.header("Synthetic Signaling Cascade", "Auto-docked edges & inline log2FC")
sc.panel(24, 76, 860, 760, "A", "Mechanism")
sc.comp("cyt", 44, 130, 820, 680, "Cytosol")
sc.membrane(230, 130, 680, orient="v", label="Plasma membrane")
sc.receptor("s1", 240, 270, "dimer", label="Sensor-S1", label_side="right")
sc.node("lx", 120, 270, 110, 44, "Ligand-X", kind="cytokine")
sc.node("k1", 460, 270, 120, 46, "Kinase-K1", kind="kinase", log2fc=2.20, ptm="P", sr="Table 1")
sc.node("t1", 690, 270, 120, 46, "Target-T1", log2fc=-1.90, lof=True, sr="Table 1")
sc.edge("e1", "lx", "s1", "binding"); sc.edge("e2", "s1", "k1", "activation"); sc.edge("e3", "k1", "t1", "inhibition")
# Cyclic reaction-midpoint catalysis + cofactor:
pts = sk.ring_pts(440, 560, rx=160, ry=90, n=4)
for i, (px, py, _) in enumerate(pts): sc.node(f"m{i}", px, py, 108, 40, f"Met-{i}", kind="metabolite")
sc.node("e1n", 560, 460, 110, 46, "Enz-E1", "EC 1.1.1.1", kind="enzyme", log2fc=1.85)
sc.edge("r0", "m0", "m1", "conversion"); sc.edge("cat0", "e1n", "r0", "catalysis")
sc.cofactor("cf0", "r0", "2 ATP -> 2 ADP + Pi", side="top")
sc.colorbar(920, 680, 200, 13, 3.5, "log2FC"); sc.polarity_legend(920, 735)
pathlib.Path("work/fig.svg").write_text(sc.to_svg(meta={"design_decisions": ["Shared vlim=3.5."]}), "utf-8", newline="\n")
```

## 2. Lossless SVG / `.drawio` Edit & Audit CLI
```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts"); import _svg_edit as se
tree, root = se.load_svg("/input/orig.svg")
se.set_text(se.find_by_id(root, "lbl-k1"), "Kinase-K1 (P)")
se.set_edge_marker(root, se.find_by_id(root, "e-k1-t1"), marker_end="mk-inh", stroke="#B91C1C")
se.save_svg_and_diff(tree, "/input/orig.svg", "work/ed.svg", "work/log.json", ["Phospho+inh"])
# .drawio: se.edit_drawio("/input/src.drawio", "work/ed.drawio", [{"op":"set_label","id":"c1","label":"New"}], "work/log.json")
```
```bash
S=/skills/weekly-skill/scripts
python -B $S/audit_export.py --mode checkpoint --run-script work/build.py --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output
python -B $S/audit_export.py --mode final --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output --preview-checked
```
