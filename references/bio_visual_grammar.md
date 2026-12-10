# Biological Visual Grammar Reference

*Nature Reviews*-style conventions for unambiguous, colorblind-aware 2D mechanistic diagrams in `bio_canvas.py`.

## 1. Three-Axis Orthogonal Encoding

Separate **polarity**, **directness**, and **PTM/LOF** onto independent visual axes so color alone is never overloaded.

| Polarity (`polarity=`) | Marker | Meaning |
| --- | --- | --- |
| `activation` | Solid pointed arrow | Positive regulation, stimulation, induction |
| `inhibition` | Blunt T-bar | Repression, blockade, detoxification |
| `catalysis` | Open circle / dot | Enzyme action aimed at reaction edge midpoint |
| `conversion` | Solid reaction head | Stoichiometric substrate-to-product step (never enzyme/gene -> metabolite) |
| `reversible` | Double-headed arrow | Bidirectional equilibrium or exchange |
| `binding` | Filled circle / dot contact | Non-covalent assembly or receptor engagement |
| `recruitment` | Open chevron | Relocation of a partner to a motif/scaffold |
| `translocation` | Chevron-bar transport arrow (`mk-translocation`) | Movement of an unchanged entity across boundaries |
| `cleavage` | Split break | Proteolytic or nucleolytic processing |
| `unspecified` | Headless line | Associated pair with unresolved causal direction |

- **Directness (`directness=`):** `direct` (solid) = single physical/enzymatic step; `indirect` (dashed) = multi-step summary; `hypothetical` (dotted) = proposed/weak link.
- **PTM & Perturbation:** Compact badges (`P`, `Ub`, `Ac`, `Me`, `SUMO`, `OH`, `Gly`; site tags like `Ser120-P` in `sublabel`) on the modified target or beside the edge midpoint, clear of borders.
  - *Inhibitory phosphorylation:* pair `polarity="inhibition"` (T-bar) with `ptm="P"`, never an activation arrow.
  - *LOF double-negative rule:* when knockout of *X* abolishes gene *Y*, wild-type *X* **activates** *Y*. Keep `polarity="activation"` and mark *X* `lof=True`.

## 2. Conversion vs. Reaction-Midpoint Catalysis

1. Draw **substrate -> product** first with `polarity="conversion"`: `eid, _ = c.add_edge("sub", "prod", polarity="conversion")`. **Never** draw `enzyme -> metabolite` or `gene -> metabolite` with `polarity="conversion"`.
2. Anchor the enzyme onto `eid`'s **midpoint** via `c.add_catalysis_to_edge("enz", eid)`. Never draw `substrate -> enzyme -> product`.
3. Draw sequential irreversible steps (`M1 -> M2 -> M3`) in series with one enzyme per step, not fanned in parallel.
4. For coupled redox reactions catalyzed by one enzyme (`A -> B` + `C -> D`), attach the enzyme via `add_catalysis_to_edge` to the primary conversion (`A -> B`) and couple the co-reactant via `add_cofactor_arc(eid, "C", "D", side="auto")`.

## 3. Coupled Cofactor Semi-Loops

Attach stoichiometric cofactors/co-reactants (e.g., `ATP -> ADP`, `NADH -> NAD+`, `Cosubstrate -> Coproduct`) tangent to the reaction midpoint via `add_cofactor_arc(eid, substrate_label, product_label, side="auto", radius=26.0)` (passing label strings, not node IDs; `side="auto"` avoids overlaps) to keep cofactors visually subordinate to the core backbone.

## 4. Species Nomenclature & Italicization

`kind="gene"` italicizes automatically; proteins remain upright (generic placeholder templates):

| Organism | Gene / Locus (Italic) | Protein (Upright) |
| --- | --- | --- |
| Human | *GENE1* (ALL-CAPS italic) | GENE1 (ALL-CAPS) |
| Mouse / Rat | *Gene1* (Title-case italic) | GENE1 (ALL-CAPS) |
| Zebrafish | *gene1* (lowercase italic) | Gene1 (Title-case) |
| Fruit fly | *gene1* / *Gene1* (italic) | Gene1 / GENE1 |
| Budding yeast | *GENE1* / *gene1* (italic) | Gene1p (Title + `p`) |
| Fission yeast | *gene1+* (lowercase + `+`) | Gene1 (Title-case) |
| Bacteria | *geneA* (lowercase + locus) | GeneA (Title-case) |

Preserve exact case across species orthologs. Merge protein synonyms into ONE canonical node (`Canonical (Alias)` or `sublabel`).

## 5. Quantitative `RdBu_r` Scale & Explicit `NA`

- Map fold-change/enrichment with zero-centered symmetric `RdBu_r` (`map_rdbu_r(val, vlim)`): crimson (`#B2182B`) = positive, off-white = zero, steel blue (`#2166AC`) = negative, with auto-contrasted text.
- Display symmetric bounds `[-vlim, +vlim]` and units in the legend colorbar.
- **Missing values (`NA`):** Set `is_na=True` for a distinct neutral gray **diagonal hatch** and `NA` legend swatch. Never impute `0` or omit unmeasured nodes.

## 6. Conflict & Uncertainty Disclosure

- Prefer primary quantitative tables over draft prose for colors, and primary assays over secondary review notes for polarity.
- Mark disputed nodes `conflict=True`, place an on-canvas `add_conflict_callout(...)` citing both claims, and mirror conflicts or missing required inputs in `result.json` `exceptions` (status `partial` when auxiliary inputs are missing).

## 7. Membrane & Organelle Topology

- Use horizontal bilayers (`orientation="h"`) for vertical cascades and vertical bilayers (`orientation="v"`) for side-by-side cells (`add_cell`).
- Archetypes: `single_pass`, `dimer`, `channel`, `gpcr`, `peripheral`, `antibody_y`.
- Route solutes **through** their transporter (`extra -> transporter -> cyto`); anchor surface ectoenzymes **on** the membrane; soluble antibodies inhibit **only** their exact cognate antigen.
- Render `mitochondrion` with double membrane + cristae, `nucleus` with envelope + `add_dna_tss`; place secreted ECM proteins outside the cell and their genes inside the nucleus.

## 8. 60-30-10 Color Restraint & Zero-Crossing Layout

- **60%** white background & light tinted compartments; **30%** muted structural strokes, membranes & resting nodes; **10%** high-contrast regulatory strokes, T-bars (`#B91C1C`), PTMs & quantitative fills.
- Plan with `bc.layout_grid(...)`, `bc.distribute_row(...)`, `bc.distribute_col(...)`, `c.place_ring_enzymes(...)`, margins `>= 24 px`, and one bottom `add_auto_legend`. Align paired dual-state rows at matching `y` coordinates; `add_edge` auto-curves around intervening nodes, and `port_src`/`port_dst`, `curve`, or `via` waypoints handle tight custom routes.

## Failure Modes & Deterministic Recovery

1. **Missing or Corrupt Primary vs. Supplementary Inputs (`blocked` vs. `partial`):** Corrupt/missing primary sources -> emit zero fabricated figures and exit via `audit_export.py --mode blocked`. Missing auxiliary table/asset -> draw source-grounded entities only, mark unmeasured entries `is_na=True`, set `status="partial"`, and disclose in `exceptions` (`MISSING_SUPPLEMENTARY_INPUT`, `UNDETERMINED_EVIDENCE`, `EXPORT_OR_MOTIF_BOUNDARY`).
2. **Unresolved Causal Direction (`unspecified`):** Render headless undirected edges (`polarity="unspecified"`, `directness="indirect"`/`"hypothetical"`); never fabricate activation/inhibition arrows. Record in `content_map.uncertainty` and `human_confirmation_items`.
3. **Data-vs.-Diagram & Draft Conflicts:** Prefer primary quantitative tables over draft prose for color/significance and primary assays over draft schematics for polarity. Mark disputed nodes `conflict=True` paired with `add_conflict_callout`; never quote superseded erroneous draft wording on canvas.
4. **Same-Name Gene vs. Protein & Cross-Species Homonyms:** Italicize genes (`kind="gene"`, `add_dna_tss`) per 6-species casing (`references/palettes_and_motifs.json` `nomenclature`); keep proteins/complexes/metabolites upright; separate `shape="complex"` vs `shape="family"`.
5. **High-Density Overcrowding Triage (`<= 35` Core Nodes):** Group peripheral branches into modular summaries and disclose deferred items in `exceptions` (`OVERCROWDING_TRIAGE_DEFERRED`).
6. **Source-Preserving Edits (`.svg`, Multi-Page `.drawio`, `.pptx`):** Preserve namespaces, comments, `<style>`, transforms, tables, and notes; override CSS classes via inline `style`; target `.drawio` pages via `page=`; patch `.pptx` in place via `_svg_edit.edit_pptx`.
7. **Budget & Readability Guard (`64 reqs / 900s / 16,384 tokens`):** Use `stack_zones` + `place_zone` on dense papers to skip manual `(x,y)` arithmetic in thinking; split heavy Matplotlib charts into `work/panel_b.py`; keep canvas `<= 1440 px` (`>= 4.75 pt` floor); never print filenames/rubric jargon on canvas.
