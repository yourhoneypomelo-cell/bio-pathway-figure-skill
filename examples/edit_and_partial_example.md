# Synthetic Example: Edit, Partial & Blocked

> **Synthetic minimal examples** using abstract IDs (`Kinase-K`, `Substrate-S`, `Gene-G`).

## A. Surgical Source-Preserving Edit (`complete`)

Never redraw an existing diagram from scratch. Patch only requested targets via `_svg_edit` so untouched IDs, comments, CDATA CSS, namespaces, and transforms stay intact:

```python
import sys
sys.path.insert(0, "<SKILL_DIR>/scripts")
import _svg_edit as se

orig = "/input/existing.svg"
tree, root = se.load_svg(orig)
se.set_text(se.find_by_id(root, "lbl-beta"), "Kinase-K (rev)")
edge = se.find_by_id(root, "edge-k-s")
se.set_edge_marker(root, edge, marker_end="tbar-inh", stroke="#B91C1C")
se.add_ptm_badge(root, edge.getparent(), "ptm-s42", "P (Ser42)", 260, 310, avoid_borders=[180, 420])
se.save_svg_and_diff(tree, orig, "work/edited.svg", "work/edit_record.json", ["Renamed lbl-beta; T-bar + Ser42"])
```

Run checkpoint with `--diff-source /input/existing.svg`, inspect `work/preview_inspect.png` once, then run `SEAL_CMD` (`--mode final --preview-checked`):

```bash
python -B <SKILL_DIR>/scripts/audit_export.py --mode checkpoint --run-script work/apply_edit.py \
  --svg work/edited.svg --diff-source /input/existing.svg --intake work/intake_summary.json --out-dir /app/output
# After visually inspecting work/preview_inspect.png, copy-paste SEAL_CMD printed by stdout:
python -B <SKILL_DIR>/scripts/audit_export.py --mode final --svg /app/output/edited.svg \
  --diff-source /input/existing.svg --intake work/intake_summary.json --out-dir /app/output --preview-checked
```

## B. Honest `partial` (Conflict + Missing Supplement)

If draft prose states `Gene-G` is `+2.2`, `quant.csv` reports `-1.80`, and `ptm_supp.xlsx` is missing:

1. Color `Gene-G` from `quant.csv` (`-1.80`), set `conflict=True`, and disclose the biological/data conflict on canvas (keep raw filenames and pipeline notes in `result.json` `exceptions`, never on the SVG):

```python
c.add_conflict_callout(
    40, 720, 540,
    [
        "Gene-G discordance: primary table −1.80 vs draft text +2.20 (primary table mapped).",
        "Supplementary phosphoproteomics dataset unavailable; PTM intensities omitted.",
    ],
)
```

2. Write `work/extra.json` with structured exceptions:

```json
{
  "status": "partial",
  "exceptions": [
    "Missing requested table: ptm_supp.xlsx absent from /input/.",
    "Conflict on Gene-G: quant.csv log2FC=-1.80 vs draft text +2.2; primary CSV plotted."
  ]
}
```

3. Run checkpoint passing **both** `--status partial` and `--extra-json work/extra.json`, inspect `work/preview_inspect.png`, and seal:

```bash
python -B <SKILL_DIR>/scripts/audit_export.py --mode checkpoint --run-script work/build_figure.py \
  --svg work/fig.svg --manifest work/manifest.json --intake work/intake_summary.json \
  --status partial --extra-json work/extra.json --out-dir /app/output
# Inspect work/preview_inspect.png once, then run SEAL_CMD (<1s):
python -B <SKILL_DIR>/scripts/audit_export.py --mode final --svg /app/output/fig.svg \
  --manifest work/manifest.json --intake work/intake_summary.json \
  --status partial --extra-json work/extra.json --out-dir /app/output --preview-checked
```

## C. Honest `blocked` (Corrupt / Missing Primary Inputs)

When the primary PDF is truncated/unreadable and no valid source data exist:

```bash
python -B <SKILL_DIR>/scripts/audit_export.py --mode blocked \
  --intake work/intake_summary.json --out-dir /app/output \
  --decision "Stopped without fabricating a figure due to unreadable primary sources."
```

Emits `"status": "blocked"` with exact file-level diagnostics in `result.json` `exceptions` and zero fabricated diagram artifacts.
