# Synthetic Example: Edit, Partial & Blocked

> **Synthetic minimal examples** using abstract IDs (`Kinase-K`, `Substrate-S`, `Gene-G`).

## A. Surgical Source-Preserving Edit (`complete`)

Never redraw an existing diagram from scratch. Patch only requested targets via `_svg_edit` so untouched IDs, comments, CDATA CSS, namespaces, and transforms stay intact:

```python
import sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import _svg_edit as se

orig = "/input/existing.svg"
tree, root = se.load_svg(orig)
se.set_text(se.find_by_id(root, "lbl-beta"), "Kinase-K (rev)")
edge = se.find_by_id(root, "edge-k-s")
se.set_edge_marker(root, edge, marker_end="tbar-inh", stroke="#B91C1C")
se.add_ptm_badge(root, edge.getparent(), "ptm-s42", "P (Ser42)", 260, 310, avoid_borders=[180, 420])
se.save_svg_and_diff(tree, orig, "work/edited.svg", "work/edit_record.json", ["Renamed lbl-beta; T-bar + Ser42"])
```

Run checkpoint with `--diff-source /input/existing.svg`:

```bash
python -B /skills/weekly-skill/scripts/audit_export.py --mode checkpoint --run-script work/apply_edit.py \
  --svg work/edited.svg --diff-source /input/existing.svg --intake work/intake_summary.json --out-dir /app/output
```

## B. Honest `partial` (Conflict + Missing Supplement)

If draft prose states `Gene-G` is `+2.2`, `quant.csv` reports `-1.80`, and `ptm_supp.xlsx` is missing:

1. Color `Gene-G` from `quant.csv` (`-1.80`), set `conflict=True`, and place an on-canvas callout:

```python
c.add_conflict_callout(
    40, 720, 540,
    ["Gene-G conflict: CSV -1.80 vs text +2.2 (mapped CSV).", "Missing ptm_supp.xlsx; PTM intensities omitted."],
)
```

2. Pass `--extra-json work/extra.json`:

```json
{
  "status": "partial",
  "exceptions": [
    "Missing requested table: ptm_supp.xlsx absent from /input/.",
    "Conflict on Gene-G: quant.csv log2FC=-1.80 vs draft text +2.2; primary CSV plotted."
  ]
}
```

## C. Honest `blocked` (Corrupt / Missing Primary Inputs)

When the primary PDF is truncated/unreadable and no valid source data exist:

```bash
python -B /skills/weekly-skill/scripts/audit_export.py --mode blocked \
  --intake work/intake_summary.json --out-dir /app/output \
  --decision "Stopped without fabricating a figure due to unreadable primary sources."
```

Emits `"status": "blocked"` with exact file-level diagnostics in `result.json` `exceptions` and zero fabricated diagram artifacts.
