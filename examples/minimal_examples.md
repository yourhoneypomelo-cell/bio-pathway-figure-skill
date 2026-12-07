# Minimal Illustrative Examples (Synthetic)

> **Notice:** All inputs and outputs below are minimal synthetic examples illustrating the Skill interface and contract — never formal evaluation cases.

## Example 1: Create Quantitative Pathway + Embedded Matplotlib Panel

### Synthetic Input (`/input/`)
- `case.json`: `{"case_id": "SYN_DEMO_01", "output_contract": {"required_keys": ["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"]}}`
- `notes.md`: Transmembrane receptor `R1` activates cytosolic kinase `K1` (`log2FC = +2.10, padj = 0.001`), which phosphorylates transcription factor `TF1` (`Ser45-P`) driving `*TargetA*` expression. Drug `Inh-X` inhibits `K1`.

### Minimal Generator (`work/build.py`)
```python
import pathlib, sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import svg_defs as sd

fig, ax = sd.bar_panel(
    ["K1", "TargetA"], [2.10, 1.65], errs=[0.18, 0.15],
    stars=["***", "**"], vlim=3.5, xlabel="log2FC", title="Synthetic Response", figsize=(4.2, 3.0),
)
fg = sd.Fig(1200, 495, vlim=3.5, default_sr="notes.md", case_id="SYN_DEMO_01")
fg.header("Synthetic R1\u2013K1 Signaling", "Illustrative example with quantitative panel")
fg.comp("cyto", 40, 110, 660, 310, "Cytosol", "cytosol")
fg.nucleus(440, 240, 230, 150, "nuc", "Nucleus", label_pos="tr")
fg.bilayer(40, 100, 660, "h", 20)
fg.receptor("r1", 160, 110, "R1", kind="dimer")
fg.node("k1", 300, 200, 124, 52, "K1", kind="kinase", log2fc=2.10)
fg.node("inhx", 160, 275, 108, 42, "Inh-X", kind="drug")
fg.node("tf1", 555, 295, 116, 46, "TF1", kind="tf", ptm="P")
fg.dna(465, 360, 180, genes=[(585, "TargetA", 72)])
fg.edge("e1", "r1", "k1", "activation")
fg.edge("e2", "inhx", "k1", "inhibition")
fg.edge("e3", "k1", "tf1", "activation", label="Ser45-P")
fg.mpl(fig, 730, 105, 430, 300, prefix="pb")
fg.colorbar(740, 436, 180, 11)
fg.legend(40, 456, cols=4)
pathlib.Path("work/demo.svg").write_text(fg.to_svg(), "utf-8", newline="\n")
```

### Illustrative Output (`/app/output/result.json`, Synthetic)
```json
{
  "case_id": "SYN_DEMO_01",
  "status": "complete",
  "editable_source": {"path": "output/demo.svg", "format": "SVG", "version": 2, "canvas_px": [1200.0, 495.0], "edit_record": "output/edit_record.json"},
  "export_artifact": {"render_tier": 1, "render_backend": "playwright", "rendered": true, "svg": "output/demo.svg", "png": {"path": "output/demo.png", "dpi": 300}, "pdf": {"path": "output/demo.pdf", "pages": 1}, "edit_record": "output/edit_record.json"},
  "content_map": {"title": "Synthetic R1-K1 Signaling", "source_refs": ["notes.md"], "entities": [{"id": "r1", "label": "R1", "kind": "receptor", "source_ref": "notes.md"}, {"id": "k1", "label": "K1", "kind": "kinase", "log2fc": 2.1, "source_ref": "notes.md"}], "edges": [{"id": "e1", "src": "r1", "dst": "k1", "polarity": "activation", "directness": "direct", "source_ref": "notes.md"}], "compartments": [{"id": "cyto", "label": "Cytosol", "kind": "cytosol", "source_ref": "notes.md"}]},
  "compliance_checks": {"audit_mode": "final", "pixel_inspection_performed": true, "topology": {"checked": true, "passed": true}, "edit_probe": {"passed": true}, "pdf_roundtrip": {"pages": 1, "text_recall": 1.0}},
  "exceptions": []
}
```

## Example 2: Source-Preserving SVG / `.drawio` Edit & Partial / Blocked Modes

### Surgical In-Place Edit (`work/edit_src.py`, Synthetic)
```python
import sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import _svg_edit as se

tree, root = se.load_svg("/input/source_pathway.svg")
se.set_text(se.find_by_id(root, "lbl-kinase"), "Kinase-A (Alias1)")
se.set_edge_marker(root, se.find_by_id(root, "edge-k-tf"), marker_end="url(#tbar-inh)", stroke="#B91C1C")
se.save_svg_and_diff(tree, "/input/source_pathway.svg", "work/edited.svg", "work/edit_log.json")
```
```bash
# Audit with element-level diff proof and outside-changed-pixel verification
python -B "$S/export_audit.py" --mode checkpoint --run-script work/edit_src.py \
  --svg work/edited.svg --intake work/intake_summary.json --out-dir /app/output \
  --stem source_pathway_edited --diff-source /input/source_pathway.svg --edit-log work/edit_log.json

# Honest blocked exit when primary input is missing or corrupt (no fabricated figure)
python -B "$S/export_audit.py" --mode blocked --intake work/intake_summary.json --out-dir /app/output
```
- **Partial / Conflict Disclosure:** When a supplementary table is absent or two sources conflict, tag affected nodes with `conflict="!"`, pass `meta={"conflict_notes": ["Table 1 (+1.8) vs Note B (-0.4) on TargetA"]}` to `fg.to_svg()`, and pass `--status partial` so `result.json["exceptions"]` records `DATA_CONFLICT_DISCLOSED` honestly.
