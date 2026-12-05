# Synthetic Example: Create & Quantitative Mapping

> **Synthetic minimal walkthrough** (`Ligand-A`, `Receptor-R`, `Kinase-K`, `Substrate-S`, `Product-P`, `Gene-G`).

## 1. Mock Input (`/input/quant.csv`)

```csv
entity,log2FC,compartment
Receptor-R,1.35,Plasma Membrane
Kinase-K,2.40,Cytosol
Enzyme-E,-1.65,Cytosol
Gene-G,2.80,Nucleus
Regulator-N,NA,Cytosol
```

## 2. Intake

```bash
python -B /skills/weekly-skill/scripts/intake.py --input-dir /input --out work/intake_summary.json --render-pages-dir work/pdf_pages
```

Read `work/intake_summary.json`, `/input/case.json`, `/input/task.md`, and `/input/artifacts/figure-workorder.json`.

## 3. Compact Builder (`work/build_figure.py`)

```python
import csv, sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import bio_canvas as bc

q = {}
with open("/input/quant.csv", encoding="utf-8") as fh:
    for r in csv.DictReader(fh):
        v = r["log2FC"].strip()
        q[r["entity"]] = None if v.upper() == "NA" else float(v)

c = bc.Canvas(width=1200, height=740, title="Synthetic Receptor-Kinase Pathway", quant_vlim=3.0)
c.add_compartment("ex", "Extracellular", 40, 80, 1120, 88, kind="extracellular")
c.add_membrane("pm", 40, 180, 1160, 180, label="Plasma Membrane")
c.add_compartment("cy", "Cytosol", 40, 198, 1120, 298, kind="cytosol")
c.add_compartment("nu", "Nucleus", 40, 510, 1120, 128, kind="nucleus", dashed=True)

c.add_node("la", "Ligand-A", 260, 124, kind="cytokine", compartment="ex")
c.add_receptor("rr", "Receptor-R", 260, 180, archetype="dimer", log2fc=q["Receptor-R"])
c.add_node("kk", "Kinase-K", 260, 315, kind="kinase", log2fc=q["Kinase-K"], ptm="P", sublabel="Ser110-P")
c.add_node("rn", "Regulator-N", 495, 315, kind="protein", is_na=True, sublabel="NA")
c.add_node("ss", "Substrate-S", 820, 280, kind="metabolite")
c.add_node("pp", "Product-P", 820, 435, kind="metabolite")
c.add_node("ee", "Enzyme-E", 660, 358, kind="enzyme", log2fc=q["Enzyme-E"])
c.add_dna_tss("gg", "GENE-G", 260, 574, motif="Box-1", log2fc=q["Gene-G"], species="human")

c.add_edge("la", "rr", polarity="binding")
c.add_edge("rr", "kk", polarity="activation", ptm="P")
c.add_edge("rn", "kk", polarity="unspecified", directness="hypothetical")
c.add_edge("kk", "gg", polarity="activation", directness="indirect")
eid, _ = c.add_edge("ss", "pp", polarity="conversion")
c.add_catalysis_to_edge("ee", eid)
c.add_cofactor_arc(eid, "Cofactor-Red", "Cofactor-Ox", side="right")
c.add_edge("kk", "ee", polarity="inhibition", ptm="P")
c.add_auto_legend(x=40, y=656, w=1120)
c.save("work/fig.svg", manifest_path="work/manifest.json")
```

## 4. Checkpoint, Visual Inspect & Seal

```bash
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py \
  --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output
# Inspect work/preview_inspect.png (confirm zero overlaps & NA hatch on Regulator-N), then seal:
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --svg work/fig.svg \
  --manifest work/manifest.json --intake work/intake_summary.json --out-dir /app/output --preview-checked
```

`/app/output/result.json` reports `"status": "complete"` and `"exceptions": []`.
