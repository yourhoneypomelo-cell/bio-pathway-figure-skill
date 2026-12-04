# Synthetic Example 1: Quantitative Mechanism + Right Barh Panel

> **[SYNTHETIC EXAMPLE — ILLUSTRATIVE ONLY]**
> This walkthrough uses a purely synthetic toy signaling pathway (`SYN-QUANT-DEMO`) solely to demonstrate CLI usage, `bc.AutoPathway` zero-pixel API calls, native `right_barh_panel(...)`, and output contract shape. It is NOT a formal competition benchmark output.

## 1. Synthetic Input (`case.json` + `toy_quant.csv`)
- `case.json`: `{"case_id": "SYN-QUANT-DEMO", "output_contract": ["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"]}`
- `toy_quant.csv`: `KinaseA (+2.40)`, `FactorB (-1.90)`, `EnzC (NA)`; enrichment summary `Pathway Alpha (+2.40 ± 0.18)`, `Pathway Beta (-1.90 ± 0.15)`.
- Mechanism: `KinaseA` inhibits `FactorB` via phosphorylation (`Ser12-P`); `FactorB` has an unresolved association (`unspecified`) with `EnzC`.

## 2. Step 1 — Intake (Call 1)
```text
python -B /skills/weekly-skill/scripts/intake.py /input /app/work
```

## 3. Step 3 — Compact Zero-Pixel Builder Script (`/app/work/build_figure.py`)
```python
import sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import bio_canvas as bc

p = bc.AutoPathway(
    title="KinaseA-FactorB Inhibitory Phosphorylation Signaling",
    subtitle="Differential protein abundance and pathway enrichment in treated versus control cells",
    case_id="SYN-QUANT-DEMO",
    source_refs=["toy_quant.csv"],
    quant_vlim=3.0,
    layout="vertical_cascade",
)
p.band("cyto", "Cytosol", kind="cytosol")
p.node("kina", "KinaseA", in_="cyto", kind="kinase", log2fc=2.40, source_ref="toy_quant.csv:row1")
p.node("facb", "FactorB", in_="cyto", kind="protein", log2fc=-1.90, source_ref="toy_quant.csv:row2")
p.node("enzc", "EnzC", in_="cyto", kind="protein", is_na=True, source_ref="toy_quant.csv:row3")

p.edge("kina", "facb", polarity="inhibition", ptm="Ser12-P", directness="direct", source_ref="synthetic")
p.edge("facb", "enzc", polarity="unspecified", directness="indirect", source_ref="synthetic")

# Panel B: Native horizontal bar panel (zero matplotlib collapse or text collision)
p.right_barh_panel(
    "b",
    labels=["Pathway Alpha", "Pathway Beta"],
    values=[2.40, -1.90],
    errors=[0.18, 0.15],
    title="Panel B: Pathway Enrichment",
    xlabel="NES ± SEM",
    source_ref="toy_quant.csv",
)
# Typography note only -- arrow, T-bar, and NA hatch swatches auto-generate in legend
p.extra_legend("#475569", "Italic = gene; Upright = protein")
p.save("/app/work/cand_v1/syn_quant.svg", "/app/work/cand_v1/content_manifest.json")
```

## 4. Step 4 — Chained Build, Audit & Auto-Seal
```text
python -B /skills/weekly-skill/scripts/audit_export.py --run-script /app/work/build_figure.py --mode checkpoint --work /app/work --out /app/output --svg /app/work/cand_v1/syn_quant.svg --preview
```
When `defects=0`, `audit_export.py` auto-seals all 5 deliverables and prints `[FINAL_LOCKED_STOP_NOW]` (no separate `--mode final` needed).

## 5. Illustrative Output (`result.json` — Exact 7 Root Keys)
```json
{
  "case_id": "SYN-QUANT-DEMO",
  "status": "complete",
  "editable_source": { "path": "output/syn_quant.svg", "format": "SVG", "version": 2, "edit_record": "output/edit_record.json" },
  "export_artifact": { "render_tier": 1, "rendered": true, "png": { "path": "output/syn_quant.png", "dpi": 300 }, "pdf": { "path": "output/syn_quant.pdf", "pages": 1 } },
  "content_map": { "source_refs": ["toy_quant.csv"], "entities": ["..."], "edges": ["..."], "data_mapping": {} },
  "compliance_checks": { "dom_geometry": { "overlaps": 0 }, "pdf_roundtrip": { "passed": true }, "edit_probe": { "passed": true } },
  "exceptions": []
}
```
