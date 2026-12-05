# Synthetic Example: Create & Quantitative Mapping

> **Synthetic minimal walkthrough** (`SYN-EX-01`: `Ligand-A`, `Receptor-R1`, `Kinase-K1`, `Enzyme-E1`, `Regulator-N1`, `Substrate-S`, `Product-P`, `Gene-G1`). Paths use `/skills/weekly-skill/scripts` (replace with local `<SKILL_DIR>/scripts` when running outside `/skills/weekly-skill`).

## 1. Mock Input (`/input/quant.csv`)

```csv
entity,log2FC,compartment
Receptor-R1,1.35,Plasma Membrane
Kinase-K1,2.40,Cytosol
Enzyme-E1,-1.65,Cytosol
Gene-G1,2.80,Nucleus
Regulator-N1,NA,Cytosol
```

## 2. Intake (Parallel with Reading Metadata)

```bash
python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
```

In the same parallel turn, read `/input/case.json`, `/input/task.md`, `/input/artifacts/figure-workorder.json`, and `/input/quant.csv` (read `work/intake_summary.json` only if `intake.py` stdout shows `[TRUNC`; otherwise stdout already lists `MODE` and `TABLES`).

## 3. Compact Builder (`work/build_figure.py`)

```python
# Zones (1400x900 default canvas):
# - Top (y 84-180): Extracellular ligand
# - Membrane (y 196): Dimer receptor spanning plasma bilayer
# - Middle (y 214-534): Cytosolic kinase cascade + enzymatic conversion & cofactor arc
# - Bottom (y 550-690): Nuclear DNA TSS target; auto-legend placed below content
import csv, sys
sys.path.insert(0, "/skills/weekly-skill/scripts")  # or local <SKILL_DIR>/scripts
import bio_canvas as bc

q = {}
with open("/input/quant.csv", encoding="utf-8") as fh:
    for r in csv.DictReader(fh):
        v = r["log2FC"].strip()
        q[r["entity"]] = None if v.upper() == "NA" else float(v)

c = bc.Canvas(
    width=1400,
    height=900,
    title="Synthetic Receptor-Kinase Pathway",
    case_id="SYN-EX-01",
    quant_vlim=3.0,
    default_source_ref="p2 Fig1",
)
c.add_compartment("ex", "Extracellular", 40, 84, 1320, 96, kind="extracellular")
c.add_membrane("pm", 40, 196, 1360, 196, label="Plasma Membrane")
c.add_compartment("cy", "Cytosol", 40, 214, 1320, 320, kind="cytosol")
c.add_compartment("nu", "Nucleus", 40, 550, 1320, 140, kind="nucleus", dashed=True)

# Compartments auto-inferred from enclosing container/membrane when omitted; pass terse source_ref=
c.add_node("la", "Ligand-A", 300, 132, kind="cytokine", source_ref="p2 Fig1")
c.add_receptor("r1", "Receptor-R1", 300, 196, archetype="dimer", log2fc=q["Receptor-R1"], source_ref="quant.csv")
c.add_nodes([
    ("k1", "Kinase-K1", 300, 355, {"kind": "kinase", "log2fc": q["Kinase-K1"], "ptm": "P", "sublabel": "Ser110-P", "source_ref": "quant.csv"}),
    ("n1", "Regulator-N1", 560, 355, {"kind": "protein", "is_na": True, "source_ref": "quant.csv"}),
    ("ss", "Substrate-S", 1010, 290, {"kind": "metabolite", "source_ref": "p2 Fig1"}),
    ("pp", "Product-P", 1010, 458, {"kind": "metabolite", "source_ref": "p2 Fig1"}),
    ("e1", "Enzyme-E1", 790, 374, {"kind": "enzyme", "log2fc": q["Enzyme-E1"], "source_ref": "quant.csv"}),
])
c.add_dna_tss("g1", "GENE-G1", 300, 620, motif="Box-1", log2fc=q["Gene-G1"], species="human", source_ref="quant.csv")

c.add_edges([
    ("la", "r1", "binding", {"source_ref": "p2 Fig1"}),
    ("r1", "k1", "activation", {"ptm": "P", "weight": 1.3, "source_ref": "p2 Fig1"}),
    ("n1", "k1", "unspecified", {"directness": "hypothetical", "source_ref": "p2 Fig1"}),
    ("k1", "g1", "activation", {"directness": "indirect", "source_ref": "p2 Fig1"}),
    ("k1", "e1", "inhibition", {"ptm": "P", "source_ref": "p2 Fig1"}),
])
conv_id, _ = c.add_edge("ss", "pp", polarity="conversion", eid="conv1", source_ref="p2 Fig1")
c.add_catalysis_to_edge("e1", conv_id, source_ref="p2 Fig1")
c.add_cofactor_arc(conv_id, "Cofactor-Red", "Cofactor-Ox", side="right")
c.add_auto_legend(x=40, y=None, w=1320)
c.add_decision("Mapped quant.csv log2FC onto zero-centered RdBu_r (+/-3.0) with explicit NA hatch on Regulator-N1.")
c.save("work/fig.svg", manifest_path="work/manifest.json")
```

## 4. Checkpoint, Visual Inspect & Seal

```bash
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py \
  --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output
# Inspect work/preview_inspect.png ONCE (confirm zero overlaps & auto NA hatch on Regulator-N1).
# If a visual tweak is needed, run <=1 surgical polish (POLISH_CMD) + view v2 preview;
# then ALWAYS run the printed SEAL_CMD (<1s) and stop on [SEALED]:
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --svg /app/output/fig.svg \
  --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output --preview-checked
```

## 5. Expected Output Schemas (Synthetic Example Output)

### `result.json` (Synthetic Example Output — 7-Key Root Contract)

```json
{
  "case_id": "SYN-EX-01",
  "status": "complete",
  "editable_source": {
    "path": "fig.svg",
    "format": "SVG",
    "version": 1,
    "sha256": "<64-hex-sha256>",
    "bytes": 24810,
    "canvas_px": [1400.0, 900.0],
    "edit_record": "edit_record.json"
  },
  "export_artifact": {
    "render_tier": 1,
    "render_backend": "playwright_chromium",
    "rendered": true,
    "png": {"path": "fig.png", "size_px": [2800, 1800], "dpi": 300, "bytes": 182400},
    "pdf": {"path": "fig.pdf", "pages": 1, "bytes": 46200}
  },
  "content_map": {
    "title": "Synthetic Receptor-Kinase Pathway",
    "subtitle": "",
    "source_refs": ["p2 Fig1", "quant.csv"],
    "entities": [
      {"id": "la", "label": "Ligand-A", "kind": "cytokine", "compartment": "extracellular", "log2fc": null, "is_na": false, "source_ref": "p2 Fig1"},
      {"id": "r1", "label": "Receptor-R1", "kind": "receptor", "compartment": "membrane", "log2fc": 1.35, "is_na": false, "source_ref": "quant.csv"},
      {"id": "n1", "label": "Regulator-N1", "kind": "protein", "compartment": "cytosol", "log2fc": null, "is_na": true, "source_ref": "quant.csv"}
    ],
    "edges": [
      {"id": "e1", "src": "la", "dst": "r1", "polarity": "binding", "directness": "direct", "source_ref": "p2 Fig1"},
      {"id": "conv1", "src": "ss", "dst": "pp", "polarity": "conversion", "directness": "direct", "source_ref": "p2 Fig1"}
    ],
    "compartments": ["extracellular", "membrane", "cytosol", "nucleus"],
    "uncertainty": [],
    "human_confirmation_items": []
  },
  "compliance_checks": {
    "audit_mode": "final",
    "render_tier": 1,
    "pixel_inspection_performed": true,
    "multimodal_preview_checked": true,
    "defect_score": 0,
    "hard_blockers": [],
    "warnings": [],
    "repair_delta": {
      "version": 1,
      "mode": "final",
      "defects_before": 0,
      "defects_after": 0,
      "promoted": true,
      "reason": "fast_seal_metadata_only"
    }
  },
  "exceptions": []
}
```

### `edit_record.json` (Synthetic Example Output)

```json
{
  "schema_version": "bio-edit-record/v5.0",
  "case_id": "SYN-EX-01",
  "version": 1,
  "timestamp_utc": "2026-01-01T00:00:00+00:00",
  "mode": "create",
  "source_file": null,
  "output_file": "fig.svg",
  "output_sha256": "<64-hex-sha256>",
  "operations": [
    {"op": "create_figure", "version": 1, "mode": "checkpoint", "entities": 8, "edges": 7, "defect_score": 0, "promoted": true},
    {"op": "fast_seal_preview_verified", "version": 1, "attempt": 2, "preview_checked": true}
  ],
  "design_decisions": [
    "Mapped quant.csv log2FC onto zero-centered RdBu_r (+/-3.0) with explicit NA hatch on Regulator-N1."
  ],
  "iteration_history": [
    {"version": 1, "attempt": 1, "mode": "checkpoint", "defect_score": 0, "promoted": true, "preview_checked": false},
    {"version": 1, "attempt": 2, "mode": "final", "defect_score": 0, "promoted": true, "preview_checked": true}
  ],
  "diff_source_proof": null,
  "edit_probe": {"passed": true, "outside_ratio": 0.0},
  "repair_delta": {"version": 1, "mode": "final", "defects_before": 0, "defects_after": 0, "promoted": true}
}
```
