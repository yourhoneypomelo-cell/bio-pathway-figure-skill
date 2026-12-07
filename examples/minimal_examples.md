# Minimal Synthetic Examples (`v9.0-bio-craft-solver`)

> **[ILLUSTRATIVE SYNTHETIC EXAMPLE — NOT A FORMAL TEST OUTPUT]**
> Inputs, placeholders (`Ligand-A`, `Receptor-R1`, `Kinase-A`, `Enzyme-E1`, `Metabolite-M1`, `Gene-X`), numbers, and JSON below demonstrate the `v9.0` contract—NOT formal test outputs.

## Example 1: Create Pathway Diagram + Quantitative Chart

### 1.1 Synthetic Inputs (`/input/case.json`, `notes.md`, `quant.csv`)
```json
{"case_id":"SYN-01","output_contract":{"required_root_keys":["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"],"allowed_statuses":["complete","partial","blocked"]}}
```
```text
# notes.md: Ligand-A binds Receptor-R1 -> Kinase-A (P) -> Enzyme-E1 (Metabolite-M1 -> M2; ATP -> ADP + Pi) & Factor-TF1 -> *Gene-X*.
```
```csv
entity,log2fc,sem,padj
Kinase-A,2.20,0.18,0.0004
Enzyme-E1,1.75,0.15,0.0021
Factor-TF1,-1.40,0.19,0.0110
Target-T2,NA,NA,NA
```

### 1.2 CLI & `BioDiagram` + `chart_kit` Script (`work/build.py`)
```bash
S=/skills/weekly-skill/scripts
python -B $S/intake.py --input-dir /input --out work/intake.json --render-pages-dir work/pdf_pages
python -B $S/audit_export.py --mode checkpoint --run-script work/build.py --svg work/fig.svg --intake work/intake.json --out-dir /app/output --stem pathway
python -B $S/audit_export.py --mode final --svg work/fig.svg --intake work/intake.json --out-dir /app/output --stem pathway --preview-checked
```

```python
import pathlib, sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import matplotlib.pyplot as plt, bio_layout as bl, chart_kit as ck

fig, _ = ck.diverging_bar(
  ["Kinase-A", "Enzyme-E1", "Factor-TF1", "Target-T2"], [2.20, 1.75, -1.40, None],
  err=[0.18, 0.15, 0.19, None], qvals=[0.0004, 0.0021, 0.0110, None], vlim=3.5, xlabel="log2FC ± SEM",
)
d = bl.BioDiagram(title="Synthetic Ligand-A Module", case_id="SYN-01", vlim=3.5, default_source_ref="notes.md")
d.panel("A", "Mechanism", letter="A", weight=1.5); d.panel("B", "Expression", letter="B", kind="chart")
d.compartment("ext", "Extracellular", "extracellular", panel="A")
d.compartment("cyt", "Cytosol", "cytosol", panel="A")
d.compartment("nuc", "Nucleus", "nucleus", parent="cyt")
d.membrane("pm", between=("ext", "cyt"), orient="h", label="Plasma membrane", panel="A")
d.node("lig", "Ligand-A", kind="cytokine", comp="ext", col=0, row=0)
d.receptor("r1", "Receptor-R1", membrane="pm", archetype="dimer", col=0)
d.node("ka", "Kinase-A", kind="kinase", comp="cyt", col=0, row=0, log2fc=2.20, ptm="P", sr="quant.csv")
d.node("e1", "Enzyme-E1", kind="enzyme", comp="cyt", col=1, row=0, log2fc=1.75, sr="quant.csv")
d.node("m1", "Metabolite-M1", kind="metabolite", comp="cyt", col=0, row=1)
d.node("m2", "Metabolite-M2", kind="metabolite", comp="cyt", col=1, row=1)
d.node("tf1", "Factor-TF1", kind="tf", comp="nuc", col=0, row=0, log2fc=-1.40, sr="quant.csv")
d.dna("gx", "*Gene-X*", comp="nuc", tss_label="TSS", near="tf1")
for eid, s, t, pol in [("e1","lig","r1","binding"),("e2","r1","ka","activation"),("e3","ka","e1","activation"),
  ("r12","m1","m2","conversion"),("c1","e1","r12","catalysis"),("e4","ka","tf1","translocation"),("e5","tf1","gx","activation")]:
  d.edge(eid, s, t, polarity=pol)
d.cofactor("cf1", "r12", "ATP -> ADP + Pi", direction="pair")
d.chart("B", fig, prefix="pb")
pathlib.Path("work/fig.svg").write_text(d.to_svg(), "utf-8", newline="\n")
plt.close(fig)
```

### 1.3 Illustrative 7-Key Output (`/app/output/result.json` — Synthetic)
```json
{"case_id":"SYN-01","status":"complete","editable_source":{"path":"/app/output/pathway.svg","format":"SVG","version":1,"edit_record":"/app/output/edit_record.json"},"export_artifact":{"render_tier":1,"rendered":true,"png":{"path":"/app/output/pathway.png","dpi":300},"pdf":{"path":"/app/output/pathway.pdf","pages":1}},"content_map":{"title":"Synthetic Ligand-A Module","lang":"en","panels":[{"letter":"A","title":"Mechanism"},{"letter":"B","title":"Expression"}],"entities":[{"id":"ka","label":"Kinase-A","kind":"kinase","log2fc":2.2,"ptm":"P","source_ref":"quant.csv"}],"edges":[{"id":"e1","src":"lig","dst":"r1","polarity":"binding","source_ref":"notes.md"}],"data_mapping":{"quant_label":"log2FC","quant_vlim":3.5}},"compliance_checks":{"audit_mode":"final","version":"v9.0.0","render_tier":1,"pixel_inspection_performed":true,"defect_score":0,"hard_blockers":[],"warnings":[]},"exceptions":[]}
```

## Example 2: Surgical `.drawio`/`.svg` Edit & `blocked` Control
```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
import _svg_edit as se, _render_backends as rb
ops = [{"op": "set_label", "id": "c-ka", "label": "Kinase-A (P)"}, {"op": "set_style", "id": "e-inh", "props": {"endArrow": "dash", "strokeColor": "#B91C1C"}}]
se.edit_drawio("/input/base.drawio", "work/ed.drawio", ops, "work/edit_log.json")
rb.render_drawio_to_svg("work/ed.drawio", "work/ed.svg")
```
```bash
S=/skills/weekly-skill/scripts
python -B $S/audit_export.py --mode final --svg work/ed.svg --diff-source /input/base.drawio --edited-drawio work/ed.drawio --edit-log work/edit_log.json --intake work/intake.json --out-dir /app/output --stem v2 --preview-checked
python -B $S/audit_export.py --mode blocked --out-dir /app/output --intake work/intake.json
```

**Illustrative `edit_record.json` & `blocked` `result.json` (Synthetic):**
```json
{"case_id":"SYN-02","mode":"edit_existing_drawio","output_file":"/app/output/v2.drawio","diff_source_proof":{"format":"drawio","orig_id_count":24,"preserved_count":22,"preservation_ratio":0.9167,"outside_changed_pixel_ratio":0.008}}
```
```json
{"case_id":"SYN-NEG","status":"blocked","editable_source":null,"export_artifact":null,"content_map":{"title":"","entities":[],"edges":[]},"compliance_checks":{"audit_mode":"blocked","version":"v9.0.0","hard_blockers":["MISSING_PRIMARY_INPUT"]},"exceptions":[{"code":"MISSING_PRIMARY_INPUT","severity":"error","detail":"Primary input missing/corrupt."}]}
```
- Supplementary gaps, conflicts, or Tier-6 emit `"status": "partial"` (`MISSING_SUPPLEMENTARY_INPUT`, `DATA_CONFLICT_DISCLOSED`, `RENDER_TIER6_HONEST_PARTIAL`).
