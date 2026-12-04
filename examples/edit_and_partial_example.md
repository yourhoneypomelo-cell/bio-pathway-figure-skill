# Synthetic Example 2: Surgical Third-Party SVG Edit & Honest Partial/Blocked Handling

> **[SYNTHETIC EXAMPLE — ILLUSTRATIVE ONLY]**
> Uses purely synthetic toy inputs (`SYN-EDIT-DEMO` and `SYN-BLOCKED-DEMO`) solely to demonstrate surgical SVG editing (`--diff-source`) and honest `partial`/`blocked` status reporting. NOT a formal competition benchmark output.

## Part A: Source-Preserving Surgical SVG Edit (`SYN-EDIT-DEMO`)

### 1. Intake Detects Edit Mode & Broken Reference
```text
python -B /skills/weekly-skill/scripts/intake.py /input /app/work
# Output notes: MODE=EDIT_EXISTING_SVG, has_comments=True, has_cdata_style=True, broken_refs=[{'element_id':'e_legacy','missing_ref':'missing-arr'}]
```

### 2. Compact Surgical Edit Script (`/app/work/apply_edit.py`)
```python
import sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import bio_canvas as bc

doc = bc.load_svg("/input/legacy_diagram.svg")
bc.edit_text(doc, "lbl-node-1", "RenamedProtein (Alias)", preserve_tspans=True)
bc.ensure_marker(doc, "missing-arr", kind="activation", color="#334155")
bc.set_edge_polarity(doc, "edge-k-to-t", marker_end_id="tbar-inh", stroke="#B91C1C", auto_create_kind="inhibition")
bc.add_badge_near(doc, "edge-k-to-t", "P (Thr308)", dx=44, dy=0)
bc.save_svg(doc, "/app/work/cand_v1/legacy_edited.svg", edit_log_path="/app/work/cand_v1/edit_log.json")
```

### 3. Dual-Proof Audit & Atomic Export (`--diff-source`)
```text
python -B /app/work/apply_edit.py
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --work /app/work --out /app/output \
  --svg /app/work/cand_v1/legacy_edited.svg --diff-source /input/legacy_diagram.svg --edit-log /app/work/cand_v1/edit_log.json
# Verifies: untouched XML fingerprint conservation + dual getBoundingClientRect() outside_changed_pixel_ratio <= 0.001
# Untouched legacy <filter> in <defs> is preserved as info (never deadlocks Edit Mode).
```

---

## Part B: Honest `partial` (Missing Supplementary Data) vs `blocked` (Corrupt Primary Input)

### Case B1 — Missing Supplementary Table (`MODE=PARTIAL_CREATE`)
When primary text exists but a requested supplementary table is absent or narrative contradicts CSV values:
```text
python -B /skills/weekly-skill/scripts/audit_export.py --mode final --work /app/work --out /app/output \
  --svg /app/work/cand_v1/pathway.svg --status partial \
  --exception "Missing supplementary file supp_phospho.xlsx; phosphorylation stoichiometry omitted." \
  --exception "Narrative states GeneX up (+2.5) while quant.csv reports log2FC=-1.8."
```

### Case B2 — Corrupt/Unreadable Primary Sources (`MODE=BLOCKED`)
When `intake.py` reports `MODE=BLOCKED` (e.g., truncated PDF + absent data table), execute ONLY the blocked fast-path (zero fabricated SVGs, <= 3 calls):
```text
python -B /skills/weekly-skill/scripts/audit_export.py --mode blocked --work /app/work --out /app/output
```
Illustrative `result.json`:
```json
{
  "case_id": "SYN-BLOCKED-DEMO",
  "status": "blocked",
  "editable_source": null,
  "export_artifact": null,
  "content_map": {},
  "compliance_checks": { "mode": "blocked", "honesty_guard": "zero_fabricated_svg_or_biology" },
  "exceptions": [
    { "severity": "fatal", "code": "CORRUPT_PRIMARY_SOURCE", "file": "broken.pdf", "detail": "Truncated header" }
  ]
}
```
