# Example 2: Source-Preserving Vector Edit & Honest Partial / Conflict Disclosure

This synthetic example covers two high-value contract scenarios:
1. Surgically editing an existing third-party `.svg` or `.drawio` diagram without rebuilding unrelated elements;
2. Disclosing cross-source contradictions and missing supplementary inputs honestly (`status="partial"`).

## Scenario A: Surgical `.svg` Edit via `_svg_edit.py`

```python
import pathlib
import sys

sys.path.insert(0, "/skills/weekly-skill/scripts")
import _svg_edit as se

SRC = "/input/existing_pathway.svg"
OUT = "work/existing_pathway_edited.svg"
LOG = "work/edit_ops.json"

tree, root = se.load_svg(SRC)
ops = []

# 1. Update an entity label in place while keeping its original ID and coordinates
node_el = se.find_by_id(root, "node-target")
if node_el is not None:
    se.set_text(node_el, "MYC transcription", italic_tokens=["MYC"])
    ops.append({"op": "set_text", "id": "node-target", "detail": "Italicized MYC gene symbol"})

# 2. Switch an edge marker from activation to red inhibition T-bar
se.ensure_marker(root, "mk-inh-edit", kind="inhibition", color="#B91C1C")
edge_el = se.find_by_id(root, "edge-kin-target")
if edge_el is not None:
    se.set_edge_marker(root, edge_el, marker_end="url(#mk-inh-edit)", stroke="#B91C1C")
    ops.append({"op": "set_edge_marker", "id": "edge-kin-target", "detail": "Updated to inhibition T-bar"})

# 3. Attach a PTM badge adjacent to the regulated edge
parent = se.find_by_id(root, "layer-annotations") or root
se.add_ptm_badge(root, parent, "ptm-ser253", "P (Ser253)", x=320, y=410)
ops.append({"op": "add_ptm_badge", "id": "ptm-ser253", "detail": "Added Ser253 phosphorylation badge"})

se.save_svg_and_diff(tree, SRC, OUT, LOG, operations=ops)
```

Audit and export with `--diff-source` and `--edit-log` so `result.json` records the element-level preservation ratio:

```bash
python -B /skills/weekly-skill/scripts/audit_export.py \
  --mode checkpoint \
  --svg work/existing_pathway_edited.svg \
  --intake work/intake_summary.json \
  --diff-source /input/existing_pathway.svg \
  --edit-log work/edit_ops.json \
  --out-dir /app/output
```

## Scenario B: Surgical `.drawio` Edit via `se.edit_drawio`

```python
import sys

sys.path.insert(0, "/skills/weekly-skill/scripts")
import _svg_edit as se

edits = [
    {"op": "set_label", "id": "cell-kin", "label": "Kinase-X (active)"},
    {"op": "add_cell", "id": "cell-inh", "value": "Inhibitor-Y", "x": 420, "y": 40, "w": 130, "h": 48,
     "style": "rounded=1;fillColor=#FEF3C7;strokeColor=#B45309;"},
    {"op": "add_edge", "id": "edge-inh", "source": "cell-inh", "target": "cell-target",
     "value": "inhibition", "style": "endArrow=dash;strokeColor=#B91C1C;strokeWidth=2;"},
]
summary = se.edit_drawio(
    src_path="/input/pathway.drawio",
    out_path="work/pathway_edited.drawio",
    edits=edits,
    record_path="work/drawio_edit_log.json",
)
```

Pass `--diff-source /input/pathway.drawio --edited-drawio work/pathway_edited.drawio --edit-log work/drawio_edit_log.json` to `audit_export.py` so both the preserved `.drawio` and composite `.svg`/`.png`/`.pdf` are exported atomically.

## Scenario C: Honest Conflict Disclosure & Partial Delivery

When source documents disagree (e.g., narrative draft claims upregulation while primary assay table measures `log2FC = -2.40`) or a declared supplementary file is missing:

1. Mark the affected node with `conflict="narrative vs assay table"` and add a clean `sc.conflict_callout(x, y, w, title, body)` in Panel B/margin (never print raw filenames or `status=partial` on the canvas).
2. Add `sc.legend_badge("conflict", ...)` in the legend strip so the `⚠` marker is explicitly explained.
3. Put ONLY genuine contradictions in `meta["conflict_notes"]` (leave `[]` when sources agree).
4. `audit_export.py` automatically sets `status="partial"` when `intake_summary.json` records `missing_declared_files` or `corrupt_files`, and consolidates disclosed conflicts into `exceptions` and `human_confirmation_items`.
