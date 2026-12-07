# Minimal Illustrative Examples (Synthetic)

> **Notice:** All inputs and outputs below are minimal synthetic examples illustrating the Skill interface and contract — never formal evaluation cases.

## Example 1: Create Quantitative Pathway + Embedded Matplotlib Panel

### Synthetic Input (`/input/`)
- `case.json`: `{"case_id": "SYN_DEMO_01", "output_contract": {"required_keys": ["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"]}}`
- `notes.md`: Receptor `R1` activates cytosolic kinase `K1` (`log2FC = +2.10, padj = 0.001`), which phosphorylates transcription factor `TF1` (`Ser45-P`) driving `*TargetA*` expression. Drug `Inh-X` inhibits `K1`.

### Minimal Generator (`work/build.py`)
```python
import pathlib, sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import svg_defs as sd

fig, ax = plt.subplots(figsize=(4.2, 3.0), dpi=150)
ax.barh(["K1", "TargetA"], [2.10, 1.65], color="#D55E00")
ax.set_xlabel("log2FC")
ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
fig.tight_layout()

bg_k1 = sd.rdbu_r(2.10, 3.5)
e1 = sd.dock_edge(220, 180, 120, 44, 460, 180, 130, 46)
body = (
    '<g id="layer-compartments"><g data-compartment-id="cyto" data-kind="cytosol" data-label="Cytosol" data-source-ref="notes.md">'
    '<rect x="40" y="90" width="660" height="320" rx="12" fill="#F4F7FA" stroke="#94A3B8" stroke-width="1.3"/>'
    '<text x="54" y="112" font-size="11.5" font-weight="700" fill="#334155">Cytosol</text></g></g>'
    f'<g id="layer-edges"><path id="edge-e1" data-edge-id="e1" data-src="r1" data-dst="k1" data-polarity="activation" data-directness="direct" data-source-ref="notes.md" d="{e1["d"]}" fill="none" stroke="#1E293B" stroke-width="1.8" marker-end="url(#mk-act)"/></g>'
    f'<g id="layer-nodes">'
    f'<g id="node-r1" data-entity-id="r1" data-kind="receptor" data-label="R1" data-source-ref="notes.md"><rect x="160" y="158" width="120" height="44" rx="10" fill="#F8FAFC" stroke="#4C1D95" stroke-width="1.4"/><text x="220" y="184" text-anchor="middle" font-size="12" font-weight="600" fill="#0F172A">R1</text></g>'
    f'<g id="node-k1" data-entity-id="k1" data-kind="kinase" data-label="K1" data-log2fc="2.1" data-source-ref="notes.md"><rect x="395" y="157" width="130" height="46" rx="10" fill="{bg_k1}" stroke="#334155" stroke-width="1.4"/><text x="460" y="178" text-anchor="middle" font-size="12" font-weight="600" fill="{sd.text_on(bg_k1)}">K1</text><text x="460" y="194" text-anchor="middle" font-size="9.5" fill="{sd.text_on(bg_k1)}">+2.10</text></g></g>'
    f'<g id="layer-charts">{sd.embed_mpl(fig, 730, 90, 420, 300, prefix="pb")}</g>'
)
svg = sd.wrap_svg(1200, 480, body, defs=sd.defs_bundle(3.5), case_id="SYN_DEMO_01", title="Synthetic R1-K1 Signaling", default_source_ref="notes.md", quant_label="log2FC", quant_vlim=3.5)
pathlib.Path("work/demo.svg").write_text(svg, "utf-8", newline="\n")
plt.close(fig)
```

### Illustrative Output (`/app/output/result.json`, Synthetic)
```json
{
  "case_id": "SYN_DEMO_01",
  "status": "complete",
  "editable_source": "output/demo.svg",
  "export_artifact": {"svg": "output/demo.svg", "png": "output/demo.png", "pdf": "output/demo.pdf", "edit_record": "output/edit_record.json"},
  "content_map": {"title": "Synthetic R1-K1 Signaling", "entities": [{"id": "r1", "label": "R1", "kind": "receptor", "source_ref": "notes.md"}, {"id": "k1", "label": "K1", "kind": "kinase", "log2fc": 2.1, "source_ref": "notes.md"}], "edges": [{"id": "e1", "src": "r1", "dst": "k1", "polarity": "activation", "directness": "direct", "source_ref": "notes.md"}], "compartments": [{"id": "cyto", "label": "Cytosol", "kind": "cytosol", "source_ref": "notes.md"}]},
  "compliance_checks": {"audit_mode": "final", "pixel_inspection_performed": true, "edit_probe": {"passed": true}, "pdf_roundtrip": {"pages": 1, "text_recall": 1.0}},
  "exceptions": []
}
```
