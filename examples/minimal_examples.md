# Minimal Synthetic Examples (Illustrative Only — Not Formal Case Outputs)

All entities (`Ligand-X`, `Sensor-S1`, `Kinase-K1`, `Target-T1`, `Enz-E1`, `Met-0..3`) and numbers below are synthetic examples demonstrating the complete API and output contract.

## 1. Synthetic Input & Create + Quantitative Composite (`sk.Scene` + `plot_kit`)

Synthetic `/input/quant.csv`:
```csv
entity,log2FC,qval
Kinase-K1,2.20,0.0004
Target-T1,-1.90,0.0021
Regulator-N,NA,NA
```

```python
import pathlib, sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import svg_kit as sk, plot_kit as pk

sc = sk.Scene(1400, 880, vlim=3.5, default_sr="notes.md", case_id="SYN-01")
sc.header("Synthetic Signaling & Metabolic Composite", "Example: inline log2FC, ring_layout, and vector bar panel")
sc.panel(24, 76, 860, 760, "A", "Mechanism")
sc.comp("cyt", 44, 130, 820, 680, "Cytosol", kind="cytosol")
sc.membrane(230, 130, 680, orient="v", label="Plasma membrane")
sc.receptor("s1", 240, 270, "dimer", label="Sensor-S1", label_side="right")
sc.node("lx", 120, 270, 110, 44, "Ligand-X", kind="cytokine")
sc.node("k1", 460, 270, 120, 46, "Kinase-K1", kind="kinase", log2fc=2.20, ptm="P", sr="quant.csv")
sc.node("t1", 690, 270, 120, 46, "Target-T1", log2fc=-1.90, lof=True, sr="quant.csv")
sc.node("rn", 690, 390, 120, 46, "Regulator-N", is_na=True, sr="quant.csv")
sc.edge("e1", "lx", "s1", "binding")
sc.edge("e2", "s1", "k1", "activation")
sc.edge("e3", "k1", "t1", "inhibition")

# Cyclic metabolic ring via declarative ring_layout:
rl = sk.ring_layout(440, 580, rx=150, ry=85, n=4)
for i, (px, py) in enumerate(rl["nodes"]):
    sc.node(f"m{i}", px, py, 108, 40, f"Met-{i}", kind="metabolite")
sc.node("e1n", *rl["enzymes"][0], 110, 46, "Enz-E1", kind="enzyme", log2fc=1.85, sr="quant.csv")
sc.edge("r0", "m0", "m1", "conversion")
sc.edge("cat0", "e1n", "r0", "catalysis")
sc.cofactor("cf0", "r0", "2 ATP -> 2 ADP + Pi", side=rl["cof_sides"][0])

# Panel B quantitative chart:
sc.panel(904, 76, 472, 460, "B", "Differential Expression")
sc.add("annotations", pk.diverging_bar(["Kinase-K1", "Target-T1"], [2.20, -1.90], 920, 134, 440, 360,
    vlim=3.5, qvals=[0.0004, 0.0021], show_q=True, xlabel="log2FC", prefix="pb"))

sc.colorbar(920, 620, 220, 13, 3.5, "log2FC")
sc.legend_badge("is_na", 920, 668, "NA (unmeasured)")
sc.polarity_legend(920, 710, cols=2)
pathlib.Path("work/fig.svg").write_text(
    sc.to_svg(meta={"design_decisions": ["Shared RdBu vlim=3.5 across Panels A and B."]}),
    "utf-8", newline="\n",
)
```

## 2. Lossless `.svg` / `.drawio` Edit, Honest `partial`, and `blocked` CLI

```python
import sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import _svg_edit as se

tree, root = se.load_svg("/input/orig.svg")
se.set_text(se.find_by_id(root, "lbl-k1"), "Kinase-K1 (P)")
se.set_edge_marker(root, se.find_by_id(root, "e-k1-t1"), marker_end="mk-inh", stroke="#B91C1C")
se.save_svg_and_diff(tree, "/input/orig.svg", "work/ed.svg", "work/edit_log.json", ["Phospho+inh"])

# Source-preserving .drawio edit:
se.edit_drawio("/input/src.drawio", "work/ed.drawio",
    [{"op": "set_label", "id": "c1", "label": "Updated Label"}], "work/edit_log.json")
```

```bash
S=/skills/weekly-skill/scripts
# Checkpoint -> visually inspect work/preview_inspect.png -> seal
python -B $S/audit_export.py --mode checkpoint --run-script work/build.py --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output
python -B $S/audit_export.py --mode final --svg work/fig.svg --intake work/intake_summary.json --out-dir /app/output --preview-checked

# Honest blocked delivery when primary inputs are missing/corrupt:
python -B $S/audit_export.py --mode blocked --intake work/intake_summary.json --out-dir /app/output
```

## 3. Illustrative Output (`result.json`, Synthetic Example)

```json
{
  "case_id": "SYN-01",
  "status": "complete",
  "editable_source": {"path": "/app/output/fig.svg", "format": "SVG", "version": 1, "canvas_px": [1400.0, 880.0], "edit_record": "/app/output/edit_record.json"},
  "export_artifact": {"render_tier": 1, "rendered": true, "png": {"path": "/app/output/fig.png", "dpi": 300}, "pdf": {"path": "/app/output/fig.pdf", "pages": 1}},
  "content_map": {"title": "Synthetic Signaling & Metabolic Composite", "entities": [{"id": "k1", "label": "Kinase-K1", "log2fc": 2.2, "source_ref": "quant.csv"}], "edges": [{"id": "e3", "src": "k1", "dst": "t1", "polarity": "inhibition"}], "design_decisions": ["Shared RdBu vlim=3.5 across Panels A and B."], "uncertainty": [], "human_confirmation_items": []},
  "compliance_checks": {"audit_mode": "final", "pixel_inspection_performed": true, "defect_score": 0, "hard_blockers": [], "pdf_roundtrip": {"pages": 1, "passed": true}},
  "exceptions": []
}
```
