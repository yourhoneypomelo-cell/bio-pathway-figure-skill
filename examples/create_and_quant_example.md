# Synthetic Example: Create & Quantitative Mapping

> Synthetic walkthrough (`SYN-EX-01`: `Ligand-A`, `Receptor-R1`, `Kinase-K1`, `Enzyme-E1`, `Regulator-N1`, `Substrate-S`, `Product-P`, `Gene-G1`). Replace `/skills/weekly-skill/scripts` with `<SKILL_DIR>/scripts` if needed.

## 1. Mock Input (`/input/quant.csv`)
```csv
entity,log2FC,compartment
Receptor-R1,1.35,Plasma Membrane
Kinase-K1,2.40,Cytosol
Enzyme-E1,-1.65,Cytosol
Gene-G1,2.80,Nucleus
Regulator-N1,NA,Cytosol
```

## 2. Intake (Parallel with Metadata Reads)
```bash
python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
```
In parallel, read `case.json`, `task.md`, `figure-workorder.json`, `quant.csv` (read `intake_summary.json` only if `[TRUNC`).

## 3. Compact Builder (`work/build_figure.py`)
```python
import csv, sys; sys.path.insert(0, "/skills/weekly-skill/scripts"); import bio_canvas as bc

with open("/input/quant.csv", encoding="utf-8") as fh:
    q = {r["entity"]: (None if r["log2FC"].strip().upper() == "NA" else float(r["log2FC"])) for r in csv.DictReader(fh)}

c = bc.Canvas(1400, 900, "Synthetic Receptor-Kinase Pathway", case_id="SYN-EX-01", quant_vlim=3.0, default_source_ref="p2 Fig1")
c.add_compartment("ex", "Extracellular", 40, 80, 880, 96, kind="extracellular"); c.add_membrane("pm", 40, 192, 920, 192, label="Plasma Membrane")
c.add_compartment("cy", "Cytosol", 40, 210, 880, 324); c.add_compartment("nu", "Nucleus", 40, 550, 880, 140, kind="nucleus", dashed=True)

c.add_node("la", "Ligand-A", 220, 128, kind="cytokine")
c.add_receptor("r1", "Receptor-R1", 220, 192, archetype="dimer", log2fc=q["Receptor-R1"], source_ref="quant.csv")
c.add_nodes([
    ("k1", "Kinase-K1", 220, 355, {"kind": "kinase", "log2fc": q["Kinase-K1"], "ptm": "P", "sublabel": "Ser110-P"}),
    ("n1", "Regulator-N1", 430, 355, {"kind": "protein", "is_na": True}),
    ("e1", "Enzyme-E1", 610, 374, {"kind": "enzyme", "log2fc": q["Enzyme-E1"]}),
], source_ref="quant.csv")
c.add_nodes([("ss", "Substrate-S", 790, 290), ("pp", "Product-P", 790, 458)], kind="metabolite")
c.add_dna_tss("g1", "GENE-G1", 220, 620, motif="Box-1", log2fc=q["Gene-G1"], source_ref="quant.csv")

c.add_edges([
    ("la", "r1", "binding"), ("r1", "k1", "activation", {"ptm": "P", "weight": 1.3}),
    ("n1", "k1", "unspecified", {"directness": "hypothetical"}),
    ("k1", "g1", "activation", {"directness": "indirect"}), ("k1", "e1", "inhibition", {"ptm": "P"}),
])
conv_id, _ = c.add_edge("ss", "pp", polarity="conversion", eid="conv1")
c.add_catalysis_to_edge("e1", conv_id); c.add_cofactor_arc(conv_id, "Cof-Red", "Cof-Ox", side="right")
c.add_diverging_bar_panel(940, 80, 420, 320, [
    {"label": "Gene-G1", "value": q["Gene-G1"]}, {"label": "Kinase-K1", "value": q["Kinase-K1"]},
    {"label": "Enzyme-E1", "value": q["Enzyme-E1"]}, {"label": "Regulator-N1", "is_na": True},
], "Quantitative Summary", metric_label="log2FC", vlim=3.0, letter="B", source_ref="quant.csv")
c.add_auto_legend(); c.add_decision("Mapped quant.csv log2FC (+/-3.0 RdBu_r) with NA hatch on Regulator-N1.")
c.save("work/fig.svg", "work/manifest.json")
```

## 4. Checkpoint, Visual Inspect & Seal
```bash
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py \
  --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output
# Inspect work/preview_inspect.png ONCE; if needed batch polish in 1 write or <=2 edits, then run SEAL_CMD:
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --svg /app/output/fig.svg \
  --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output --preview-checked
```

## 5. Expected Output Schemas (Synthetic Example Output)

### `result.json` (Synthetic Example Output — 7-Key Root Contract)
```json
{
  "case_id": "SYN-EX-01",
  "status": "complete",
  "editable_source": {"path":"fig.svg","format":"SVG","version":1,"sha256":"<64-hex>","bytes":24810,"canvas_px":[1400.0,900.0],"edit_record":"edit_record.json"},
  "export_artifact": {"render_tier":1,"render_backend":"playwright_chromium","rendered":true,"png":{"path":"fig.png","size_px":[2800,1800],"dpi":300,"bytes":182400},"pdf":{"path":"fig.pdf","pages":1,"bytes":46200}},
  "content_map": {
    "title": "Synthetic Receptor-Kinase Pathway", "subtitle": "", "source_refs": ["p2 Fig1", "quant.csv"],
    "entities": [
      {"id":"r1","label":"Receptor-R1","kind":"receptor","compartment":"membrane","log2fc":1.35,"is_na":false,"source_ref":"quant.csv"},
      {"id":"n1","label":"Regulator-N1","kind":"protein","compartment":"cytosol","log2fc":null,"is_na":true,"source_ref":"quant.csv"}
    ],
    "edges": [{"id":"e1","src":"la","dst":"r1","polarity":"binding","directness":"direct","source_ref":"p2 Fig1"}],
    "compartments": ["extracellular","membrane","cytosol","nucleus"], "uncertainty": [], "human_confirmation_items": []
  },
  "compliance_checks": {
    "audit_mode":"final","render_tier":1,"pixel_inspection_performed":true,"multimodal_preview_checked":true,"defect_score":0,"hard_blockers":[],"warnings":[],
    "repair_delta":{"version":1,"mode":"final","defects_before":0,"defects_after":0,"promoted":true,"reason":"fast_seal_metadata_only"}
  },
  "exceptions": []
}
```

### `edit_record.json` (Synthetic Example Output)
```json
{
  "schema_version": "bio-edit-record/v5.0", "case_id": "SYN-EX-01", "version": 1, "timestamp_utc": "2026-01-01T00:00:00+00:00",
  "mode": "create", "source_file": null, "output_file": "fig.svg", "output_sha256": "<64-hex>",
  "operations": [{"op":"create_figure","version":1,"mode":"checkpoint","entities":8,"edges":7,"defect_score":0,"promoted":true},{"op":"fast_seal_preview_verified","version":1,"attempt":2,"preview_checked":true}],
  "design_decisions": ["Mapped quant.csv log2FC (+/-3.0 RdBu_r) with NA hatch on Regulator-N1."],
  "iteration_history": [{"version":1,"attempt":1,"mode":"checkpoint","defect_score":0,"promoted":true,"preview_checked":false},{"version":1,"attempt":2,"mode":"final","defect_score":0,"promoted":true,"preview_checked":true}],
  "diff_source_proof": null, "edit_probe": {"passed":true,"outside_ratio":0.0},
  "repair_delta": {"version":1,"mode":"final","defects_before":0,"defects_after":0,"promoted":true}
}
```
