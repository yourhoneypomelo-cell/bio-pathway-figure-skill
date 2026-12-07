# Minimal Synthetic Examples (`Ligand-X`, `Sensor-S1`, `Kinase-K1`, `Target-T1`, `Enz-E1`, `Met-0..3`)

> All inputs, identifiers, numeric values, and outputs below are **synthetic illustrative examples** demonstrating the `v8.0.2` Skill interface — NOT formal test cases or prepared answers.

## 1. Synthetic Input Example (`case.json` + `figure-workorder.json`)

```json
// [Synthetic Input Example] /input/case.json & figure-workorder.json
{"case_id": "SYN-01", "output_contract": {"required_root_keys": ["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"], "allowed_statuses": ["complete","partial","blocked"]}}
{"case_id": "SYN-01", "mode": "create", "title": "Synthetic Signaling Cascade & Metabolic Ring", "language": "en", "outputs": ["pathway.svg","pathway.png","pathway.pdf"]}
```

## 2. Create Pathway + Metabolic Ring + Native Matplotlib Chart (`svg_kit` + `matplotlib`)

```python
import pathlib, sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import matplotlib.pyplot as plt
import numpy as np
import svg_kit as sk

# Panel B: Native Matplotlib grouped bar chart (zero preset lock-in, transparent figure patch)
fig, ax = plt.subplots(figsize=(5.1, 3.6), dpi=150)
cats = ["Kinase-K1", "Target-T1", "Enz-E1"]
y = np.arange(len(cats))
h = 0.24
pal = sk.PALETTE["okabe_ito"]
ax.barh(y - h, [1.0, 1.0, 1.0], height=h, color=pal[6], label="Ctrl")
ax.barh(y, [3.2, 0.42, 2.7], height=h, color=pal[0], label="Stim")
ax.barh(y + h, [1.3, 0.91, 1.2], height=h, color=pal[1], label="Stim+Inh")
ax.set_yticks(y, cats)
ax.set_xlabel("Relative expression (fold)")
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, fontsize=8.5)
fig.tight_layout()
chart_svg = sk.embed_mpl(fig, 918, 128, 504, 368, prefix="pb")
plt.close(fig)

# Panel A: Stateless biological mechanism + cyclic metabolic ring
ring = sk.ring_pts(520, 560, rx=165, ry=92, n=4)
g_lx = sk.dock_edge(118, 260, 108, 44, 230, 260, 52, 34)
g_s1 = sk.dock_edge(230, 260, 52, 34, 450, 260, 124, 46)
g_k1 = sk.dock_edge(450, 260, 124, 46, 690, 260, 124, 46)
g_r0 = sk.dock_edge(ring[0][0], ring[0][1], 108, 40, ring[1][0], ring[1][1], 108, 40, curve=-18)
g_cat = sk.dock_edge(645, 430, 112, 46, g_r0.mx, g_r0.my, 0, 0)

layers = [
  '<rect width="1460" height="880" fill="#FFFFFF"/>',
  sk.header("Synthetic Signaling Cascade", "Stateless SVG primitives & native Matplotlib companion chart"),
  sk.panel_frame(24, 76, 860, 740, "A", "Mechanism & Metabolic Ring"),
  sk.panel_frame(904, 76, 532, 440, "B", "Multi-Condition Expression"),
  sk.comp_box("cyt", 44, 124, 820, 672, "Cytosol", sr="notes.md"),
  sk.bilayer(220, 124, 672, orient="v", label="Plasma membrane", sr="notes.md"),
  sk.edge_svg("e1", "lx", "s1", g_lx, "binding", sr="notes.md"),
  sk.edge_svg("e2", "s1", "k1", g_s1, "activation", sr="notes.md"),
  sk.edge_svg("e3", "k1", "t1", g_k1, "inhibition", sr="notes.md"),
  sk.edge_svg("r0", "m0", "m1", g_r0, "conversion", sr="notes.md"),
  sk.edge_svg("cat0", "e1n", "r0", g_cat, "catalysis", sr="notes.md"),
  sk.cofactor_svg("cf0", g_r0, "2 ATP -> 2 ADP + Pi", side="top", sr="notes.md", target_edge="r0"),
  sk.receptor(230, 260, "dimer", orient="h", label="Sensor-S1", label_side="right", eid="s1", sr="notes.md"),
  sk.node_box("lx", 118, 260, 108, 44, "Ligand-X", kind="cytokine", sr="notes.md"),
  sk.node_box("k1", 450, 260, 124, 46, "Kinase-K1", kind="kinase", log2fc=2.20, ptm="P", sr="quant.csv"),
  sk.node_box("t1", 690, 260, 124, 46, "Target-T1", log2fc=-1.90, lof=True, sr="quant.csv"),
  *(sk.node_box(f"m{i}", px, py, 108, 40, f"Met-{i}", kind="metabolite", sr="notes.md") for i, (px, py, _) in enumerate(ring)),
  sk.node_box("e1n", 645, 430, 112, 46, "Enz-E1", "EC 1.1.1.1", kind="enzyme", log2fc=1.85, sr="quant.csv"),
  chart_svg,
  sk.colorbar(924, 560, 220, 14, 3.5, "log2FC"),
  sk.polarity_legend(924, 620, ["binding", "activation", "inhibition", "conversion", "catalysis"], cols=2, title="Interactions"),
  sk.legend_badge("ptm", 924, 710, "Phosphorylation", text="P"),
  sk.legend_badge("lof", 1110, 710, "Loss of function"),
]
svg_out = sk.wrap_svg(
  1460, 880, "\n".join(layers), defs=sk.defs_bundle(),
  meta={"design_decisions": ["Shared vlim=3.5; native Matplotlib grouped bar with transparent figure patch."]},
  case_id="SYN-01", title="Synthetic Signaling Cascade", default_source_ref="notes.md", quant_vlim=3.5,
)
pathlib.Path("work/pathway.svg").write_text(svg_out, "utf-8", newline="\n")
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
{"case_id":"SYN-01","status":"complete","editable_source":{"path":"/app/output/pathway.svg","format":"SVG","version":1,"edit_record":"/app/output/edit_record.json"},"export_artifact":{"render_tier":1,"rendered":true,"png":{"path":"/app/output/pathway.png","dpi":300},"pdf":{"path":"/app/output/pathway.pdf","pages":1}},"content_map":{"title":"Synthetic Signaling Cascade","lang":"en","panels":[{"letter":"A","title":"Mechanism & Metabolic Ring"},{"letter":"B","title":"Multi-Condition Expression"}],"compartments":[{"id":"cyt","kind":"compartment","label":"Cytosol","source_ref":"notes.md"}],"entities":[{"id":"k1","label":"Kinase-K1","kind":"kinase","log2fc":2.2,"ptm":"P","source_ref":"quant.csv"}],"edges":[{"id":"e3","src":"k1","dst":"t1","polarity":"inhibition","directness":"direct","source_ref":"notes.md"}],"data_mapping":{"quant_label":"log2FC","quant_vlim":3.5},"design_decisions":["Shared vlim=3.5; native Matplotlib grouped bar with transparent figure patch."]},"compliance_checks":{"audit_mode":"final","version":"v8.0.2","pixel_inspection_performed":true,"defect_score":0,"hard_blockers":[],"warnings":[]},"exceptions":[]}
```
- **`partial`**: `"status":"partial"` + `"exceptions":[{"code":"MISSING_SUPPLEMENTARY_INPUT","severity":"warning","detail":"Missing declared input: input/supp.xlsx"}]`.
- **`blocked`**: `"status":"blocked"`, `"editable_source":null`, `"export_artifact":null`, + `"MISSING_PRIMARY_INPUT"` / `"CORRUPT_PRIMARY_INPUT"` in `"exceptions"`.
