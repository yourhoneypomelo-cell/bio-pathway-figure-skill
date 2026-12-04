# Biological Visual Grammar & Semantic Standards (`bio_visual_grammar.md`)

## 1. Three-Axis Orthogonal Biological Edge Grammar
Every regulatory or physical edge decomposes cleanly along **three independent axes** (all markers use `markerUnits="userSpaceOnUse"` with tangent endpoint pullback):

| Axis | Canonical Values | Visual Encoding | Biological Semantics |
| --- | --- | --- | --- |
| **Axis 1: Polarity / Process** | `activation` | Solid `#1E293B` + filled triangle (`→`) | Promotes, induces, activates, transactivates |
| | `inhibition` | Solid `#B91C1C` + blunt T-bar (`⊣`) | Represses, inhibits, dephosphorylates-inactivates |
| | `catalysis` | Solid `#047857` + open circle (`○`) | Enzymatic / metabolic substrate conversion |
| | `reversible` | Solid `#0369A1` + double half-arrow (`⇌`) | Bidirectional equilibrium / cycling |
| | `binding` | Solid `#4338CA` + ball-ended (`•—•`) | Physical complex formation / dimerization |
| | `recruitment` | Solid `#6D28D9` + double chevron (`↠`) | Spatial recruitment (e.g., PD-1 recruiting SHP2) |
| | `translocation` | **ALWAYS SOLID** `#0F766E` arrow (NEVER dashed!) | Membrane import/export or nuclear translocation |
| | `cleavage_degradation` | Solid `#9A3412` + slashed circle (`→ Ø`) | Proteolytic cleavage / proteasomal degradation |
| | `unspecified` | `#475569` + hollow diamond (`◇`) | Unresolved causal direction / ambiguous link |
| **Axis 2: PTM Badge** | `P`, `Ub`, `Ac`, `Me`, `SUMO`, `OH`, `Gly` (plus residue e.g. `Ser79-P`, `P (Ser253)`) | Colorblind-safe pill badge at curve midpoint | Orthogonal to polarity! Supports **inhibitory phosphorylation** (`AMPKα1 —[Ser79-P]—⊣ ACC1`, `AKT1 —[P (Ser253)]—⊣ FOXO3a`) |
| **Axis 3: Directness / Evidence** | `direct` / `indirect` / `hypothetical` | Solid / dashed (`6,4`) / dotted (`2,3`) + `?` pill | Distinguishes proven direct steps from multi-step or putative links (never dashes `translocation`) |

## 2. Six-Species Gene & Protein Nomenclature Matrix

| Organism | Gene Symbol (DNA / mRNA) | Protein Symbol | Example |
| --- | --- | --- | --- |
| **Human** (*Homo sapiens*) | *ITALIC ALL-CAPS* | UPRIGHT ALL-CAPS | *TP53*, *SLC7A11* vs TP53, SLC7A11 |
| **Mouse** (*Mus musculus*) | *Italic Title-Case* | UPRIGHT ALL-CAPS | *Trp53*, *Acod1* vs TRP53, ACOD1 |
| **Rat** (*Rattus norvegicus*) | *Italic Title-Case* | UPRIGHT ALL-CAPS | *Trp53* vs TRP53 |
| **Zebrafish** (*Danio rerio*) | *italic lowercase* | Upright Title-Case | *tp53* vs Tp53 |
| **Fruit fly** (*Drosophila*) | *italic (case preserved)* | Upright Title-Case | *Notch*, *dpp* vs Notch, Dpp |
| **Yeast / Bacteria** | *ITALIC* (*RAD51*, *lacZ*) | Upright Title-Case (Rad51p, LacZ) | *RAD51* vs Rad51p |

- **Synonym Deduplication**: When input sources mix official symbols and aliases (e.g., `PKB` and `AKT1`, `IRG1` and `ACOD1`, `iNOS` and `NOS2`), render **ONE canonical node** (e.g., `AKT1 (PKB)`) and record aliases in `content_map` — NEVER draw two separate boxes for the same molecule.
- **Complex vs Paralog Family**: Use `kind="complex"` (fused inner dashed pill) for obligate heterodimers/complexes (e.g., `SLC7A11–SLC3A2`, `TGFBR1/2`) and `kind="family"` (stacked shadow cards) for functionally redundant paralogs (`MEK1/2`, `ERK1/2`).

## 3. Loss-of-Function (LOF) Double-Negative Algebra
- Statement pattern: *"Knockout/inhibition of X (`SMAD4-/-`) abolishes TGF-β1-induced *COL1A1* expression."*
- **Rule**: Removing `SMAD4` removes activation -> wild-type `SMAD4` **ACTIVATES** `*COL1A1*` (`polarity="activation"`). Annotate the perturbation with `lof=True` (red `×` badge on `SMAD4`) or explicit perturbation sublabel; **NEVER invert the wild-type biochemical arrow into an inhibition T-bar (`⊣`)!**

## 4. Visual Encoding Mutex & Typography Standards
- **Fill-Color Mutex**: When node fill encodes continuous quantitative data (`log2FC` on zero-centered diverging `RdBu_r`), DO NOT assign categorical pathway fill colors to other nodes in the same panel. Missing data (`NA`) MUST use distinct diagonal hatching (`is_na=True`, `url(#na_hatch)`) explained in the legend — never impute `0` or omit the node.
- **Latin-First, CJK-Fallback Font Stack**: Always place Latin sans-serif (`Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans'`) BEFORE CJK fallback (`'Noto Sans CJK SC', 'Source Han Sans SC', 'Microsoft YaHei', 'SimHei', sans-serif`) so italic gene symbols render cleanly without synthetic CJK oblique distortion.
- **Readability & Spatial Hierarchy**: Charcoal ink `#1E293B` (avoid harsh `#000000`), compartment fill saturation `<= 12%`, `>= 4%` outer canvas margins, 180 mm print-equivalent font floor `>= 7.0 pt` primary / `>= 5.5 pt` secondary, transmembrane receptors explicitly spanning both sides of their membrane bilayer (`orientation="vertical"` for horizontal membranes, `orientation="horizontal"` for vertical TME membranes).
