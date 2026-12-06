# Minimal Synthetic Examples (`Ligand-X`, `Sensor-S1`, `Kinase-K1`, `Target-T1`, `Enz-E1`, `Met-0..3`)

> All inputs, identifiers, values, and outputs below are **synthetic illustrative examples** demonstrating the Skill interface — NOT formal test cases or prepared answers.

## 1. Synthetic Input Example (`case.json` + `figure-workorder.json`)

```json
// [Synthetic Input Example] /input/case.json & figure-workorder.json
{"case_id": "SYN-01", "output_contract": {"required_root_keys": ["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"], "allowed_statuses": ["complete","partial","blocked"]}}
{"case_id": "SYN-01", "mode": "create", "title": "Synthetic Signaling Cascade & Metabolic Ring", "language": "en", "outputs": ["pathway.svg","pathway.png","pathway.pdf"]}
```

## 2. Create Pathway + Cyclic Ring + Companion Chart (`sk.Scene` + `plot_kit`)

```python
import pathlib, sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
import svg_kit as sk, plot_kit as pk
sc = sk.Scene(1460, 880, vlim=3.5, default_sr="notes.md", case_id="SYN-01")
sc.header("Synthetic Signaling Cascade", "Auto-docked edges, inline log2FC & companion chart")
sc.panel(24, 76, 860, 740, "A", "Mechanism & Metabolic Ring")
sc.comp("cyt", 44, 130, 820, 666, "Cytosol")
sc.membrane(220, 130, 666, orient="v", label="Plasma membrane")
sc.receptor("s1", 230, 260, "dimer", label="Sensor-S1", label_side="right")
sc.node("lx", 118, 260, 108, 44, "Ligand-X", kind="cytokine")
sc.node("k1", 450, 260, 124, 46, "Kinase-K1", kind="kinase", log2fc=2.20, ptm="P", sr="quant.csv")
sc.node("t1", 690, 260, 124, 46, "Target-T1", log2fc=-1.90, lof=True, sr="quant.csv")
sc.edge("e1", "lx", "s1", "binding"); sc.edge("e2", "s1", "k1", "activation"); sc.edge("e3", "k1", "t1", "inhibition")
for i, (px, py, _) in enumerate(sk.ring_pts(520, 560, rx=165, ry=92, n=4)):
  sc.node(f"m{i}", px, py, 108, 40, f"Met-{i}", kind="metabolite")
sc.node("e1n", 520, 440, 112, 46, "Enz-E1", "EC 1.1.1.1", kind="enzyme", log2fc=1.85, sr="quant.csv")
sc.edge("r0", "m0", "m1", "conversion"); sc.edge("cat0", "e1n", "r0", "catalysis")
sc.cofactor("cf0", "r0", "2 ATP -> 2 ADP + Pi", side="top")
sc.panel(904, 76, 532, 440, "B", "Multi-Condition Expression")
sc.add("annotations", pk.grouped_bar(["Kinase-K1", "Target-T1", "Enz-E1"],
  {"Ctrl": [1.0, 1.0, 1.0], "Stim": [3.2, 0.42, 2.7], "Stim+Inh": [1.3, 0.91, 1.2]},
  918, 128, 504, 368, baseline="Ctrl", sig_labels={"Stim": ["***", "**", "***"], "Stim+Inh": ["*", "ns", "*"]},
  xlabel="Relative expression", ylabel="Entity", prefix="pb"))
sc.colorbar(924, 560, 220, 14, 3.5, "log2FC"); sc.polarity_legend(924, 620, cols=2, title="Interactions")
pathlib.Path("work/pathway.svg").write_text(sc.to_svg(meta={"design_decisions": ["Shared vlim=3.5."]}), "utf-8", newline="\n")
```

## 3. Lossless SVG / `.drawio` Edit & Audit CLI

```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts"); import _svg_edit as se, _render_backends as rb
tree, root = se.load_svg("/input/orig.svg")
se.set_text(se.find_by_id(root, "lbl-k1"), "Kinase-K1 (P)")
se.set_edge_marker(root, se.find_by_id(root, "e-k1-t1"), marker_end="mk-inh", stroke="#B91C1C")
se.save_svg_and_diff(tree, "/input/orig.svg", "work/ed.svg", "work/edit_log.json", ["Phospho+inhibition"])
se.edit_drawio("/input/src.drawio", "work/ed.drawio", [{"op": "set_label", "id": "c1", "label": "Kinase-K1"}], "work/edit_log.json")
rb.render_drawio_to_svg("work/ed.drawio", "work/ed_preview.svg")
```
```bash
S=/skills/weekly-skill/scripts
python -B $S/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
python -B $S/audit_export.py --mode checkpoint --run-script work/build.py --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway
python -B $S/audit_export.py --mode final --svg work/pathway.svg --intake work/intake_summary.json --out-dir /app/output --stem pathway --preview-checked
python -B $S/audit_export.py --mode blocked --out-dir /app/output --intake work/intake_summary.json
```

## 4. Illustrative Example Output (`result.json` — NOT a Formal Case Answer)

```json
{"case_id":"SYN-01","status":"complete","editable_source":{"path":"/app/output/pathway.svg","format":"SVG","version":1,"edit_record":"/app/output/edit_record.json"},"export_artifact":{"render_tier":1,"rendered":true,"png":{"path":"/app/output/pathway.png","dpi":300},"pdf":{"path":"/app/output/pathway.pdf","pages":1}},"content_map":{"title":"Synthetic Signaling Cascade","lang":"en","panels":[{"letter":"A","title":"Mechanism & Metabolic Ring"},{"letter":"B","title":"Multi-Condition Expression"}],"compartments":[{"id":"cyt","kind":"compartment","label":"Cytosol","source_ref":"notes.md"}],"entities":[{"id":"k1","label":"Kinase-K1","kind":"kinase","log2fc":2.2,"ptm":"P","source_ref":"quant.csv"}],"edges":[{"id":"e3","src":"k1","dst":"t1","polarity":"inhibition","directness":"direct","source_ref":"notes.md"}],"data_mapping":{"quant_label":"log2FC","quant_vlim":3.5},"design_decisions":["Shared vlim=3.5."]},"compliance_checks":{"audit_mode":"final","version":"v7.3.0","pixel_inspection_performed":true,"defect_score":0,"hard_blockers":[],"warnings":[]},"exceptions":[]}
```
- **`partial`**: `"status":"partial"` + `"exceptions":[{"code":"MISSING_SUPPLEMENTARY_INPUT","severity":"warning","detail":"Missing declared input: input/supp.xlsx"}]`.
- **`blocked`**: `"status":"blocked"`, `"editable_source":null`, `"export_artifact":null`, + `"MISSING_PRIMARY_INPUT"` / `"CORRUPT_PRIMARY_INPUT"` in `"exceptions"`.
