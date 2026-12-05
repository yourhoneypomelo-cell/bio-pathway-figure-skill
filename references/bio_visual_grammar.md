# Biological Visual Grammar & Semantic Standards (`bio_visual_grammar.md`)

## 1. Three-Axis Orthogonal Biological Edge Grammar
Every regulatory or physical edge decomposes cleanly along **three independent axes** (all markers use `markerUnits="userSpaceOnUse"` scaled at **`1.4×` publication size** with tangent endpoint pullback for crisp legibility at 180 mm print width):

| Axis | Canonical Values | Visual Encoding | Biological Semantics |
| --- | --- | --- | --- |
| **Axis 1: Polarity / Process** | `activation` | Solid `#1E293B` + filled triangle (`→`) | Promotes, induces, activates, transactivates |
| | `inhibition` | Solid `#B91C1C` + blunt T-bar (`⊣`) | Represses, inhibits, dephosphorylates-inactivates |
| | `catalysis` | Solid `#047857` + open circle (`○`) | Enzymatic / metabolic conversion directed to **product** |
| | `reversible` | Solid `#0369A1` + double half-arrow (`⇌`) | Bidirectional equilibrium / cycling |
| | `binding` | Solid `#4338CA` + ball-ended (`•—•`) | Physical complex formation / dimerization |
| | `recruitment` | Solid `#6D28D9` + double chevron (`↠`) | Spatial recruitment (e.g., PD-1 recruiting SHP2) |
| | `translocation` | **ALWAYS SOLID** `#0F766E` arrow (NEVER dashed!) | Membrane import/export or nuclear translocation |
| | `cleavage_degradation` | Solid `#9A3412` + slashed circle (`→ Ø`) | Proteolytic cleavage / proteasomal degradation |
| | `unspecified` | `#475569` plain headless line (`—`, no arrowhead) | Unresolved causal direction / ambiguous link |
| **Axis 2: PTM Badge** | `P`, `Ub`, `Ac`, `Me`, `SUMO`, `OH`, `Gly` (plus residue e.g. `Ser79-P`, `P (Ser253)`) | Colorblind-safe pill badge at curve midpoint | Orthogonal to polarity! Supports **inhibitory phosphorylation** (`AMPKα1 —[Ser79-P]—⊣ ACC1`, `AKT1 —[P (Ser253)]—⊣ FOXO3a`) |
| **Axis 3: Directness / Evidence** | `direct` / `indirect` / `hypothetical` | Solid / dashed (`6,4`) / dotted (`2,3`) + `?` pill | Distinguishes proven direct steps from multi-step or putative links (never dashes `translocation`) |

- **Marker Legibility (`1.4×` Scale)**: Keep arrowheads, T-bars, open circles, chevrons, and ball-ends at `1.4×` publication scale relative to the stroke baseline with matching legend glyphs (especially matching dotted/dashed `directness` and headless `unspecified` lines between canvas and legend).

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

## 4. Visual Encoding Mutex, Optimal WCAG Contrast & Typography Standards
- **Fill-Color Mutex & Continuous Diverging Panels**: When node fill encodes continuous quantitative data (`log2FC` on a zero-centered diverging blue-white-red scale, internally `RdBu_r`), DO NOT assign categorical pathway fill colors to other nodes in the same panel. Pair native quantitative sub-panels (`right_barh_panel`) with the same continuous diverging blue-white-red color mapping so Panel A and Panel B stay visually synchronized.
- **Optimal WCAG Contrast (`max(cr_white, cr_dark)`)**: On every filled quantitative or categorical node, dynamically choose light (`#FFFFFF`) vs dark (`#0F172A` / `#1E293B`) foreground text by maximizing WCAG 2.1 relative-luminance contrast ratio (`max(cr_white, cr_dark)`), preventing washed-out labels on saturated red (`#B2182B`), deep blue (`#2166AC`), or mid-tone diverging stops.
- **Auto Inline `log2FC` / `NA` & Unmasked Hatching**: Display concise numeric `log2FC` (e.g., `+2.40`, `-1.94`) or explicit `NA` inline inside quantitative nodes so readers never have to guess magnitude from color alone. Missing data (`is_na=True`) MUST use **unmasked** diagonal hatching (`url(#na_hatch)`) visible across the full node interior (never covered by an opaque inner box) and matched in the legend — never impute `0` or omit the node.
- **Conflict Footnotes & On-Canvas Callouts**: When narrative text and primary quantitative tables disagree on numeric sign or regulatory polarity, render an explicit, self-contained **footnote or on-canvas callout** summarizing the conflict (synchronized with `--exception` / `--uncertainty` in `result.json`), keeping any referenced warning markers visibly rendered on-canvas and NEVER printing dangling internal notes such as `(see exceptions)`.
- **Publication-Clean Labels**: Never print raw colormap tokens (e.g., literal `RdBu_r`), raw `snake_case` filenames, `case_id`, page references, or meta-notes in figure titles, subtitles, axis labels, node text, or legends; use descriptive, reader-facing wording (e.g., `"log2FC (Down -> Up)"`).
- **Latin-First, CJK-Fallback Font Stack**: Always place Latin sans-serif (`Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans'`) BEFORE CJK fallback (`'Noto Sans CJK SC', 'Source Han Sans SC', 'Microsoft YaHei', 'SimHei', sans-serif`) so italic gene symbols render cleanly without synthetic CJK oblique distortion.
- **Readability & Spatial Hierarchy**: Charcoal ink `#1E293B` (avoid harsh `#000000`), compartment fill saturation `<= 12%`, `>= 4%` outer canvas margins, 180 mm print-equivalent font floor `>= 7.0 pt` primary / `>= 5.5 pt` secondary, transmembrane receptors explicitly spanning both sides of their membrane bilayer (`orientation="vertical"` for horizontal membranes, `orientation="horizontal"` for vertical TME membranes).

## 5. Compartment Localization, Biochemical Fidelity & Edit Placement (v4.2)
- **Product-Targeted Enzyme Catalysis (`GPX4 -> Lipid-OH`)**: Always direct enzymatic `catalysis` (`○`) from enzyme to **reaction product**, paired with the substrate-to-product arrow and cosubstrate coupling (e.g., `Lipid-OOH -> Lipid-OH`, `GPX4 -o Lipid-OH`, `GSH -> GPX4`). NEVER aim `GPX4` `catalysis` onto the substrate `Lipid-OOH` where it visually mimics pro-peroxidation drivers.
- **Secreted ECM Compartment Placement**: Place secreted extracellular matrix enzymes and regulators (e.g., `MMP2`, `TIMP1`) in `extracellular`/`ecm` (never cytosol), while keeping their encoding genes (*MMP2*, *TIMP1*) inside `nucleus`.
- **Irreversible Ectonucleotidase Hydrolysis**: Extracellular purine hydrolysis (`ATP -> AMP -> Adenosine` via membrane-anchored `CD39`/`CD73`) is physiologically **irreversible** — represent each step with directional conversion (`activation`) plus enzymatic `catalysis`, NEVER `reversible`.
- **KEAP1–NRF2 Redox vs Ubiquitination Labeling**: Separate redox sensing from E3 ligase turnover — label `ROS/electrophile -> KEAP1` as **Cys-oxidation** (inactivating KEAP1's substrate-adaptor activity), and reserve **Cul3-mediated ubiquitination (`Ub`)** / `cleavage_degradation` strictly for the basal `KEAP1–Cul3 -> NRF2` proteasomal targeting edge.
- **Antibody Blockade & T-Cell Synapse Topology**: Soluble therapeutic mAbs (e.g., `Anti-PD-1`) MUST reside strictly inside `cleft`/`extracellular` (never straddling a plasma membrane) and inhibit **extracellular surface receptors** — NEVER draw a soluble mAb crossing the membrane to inhibit intracellular `SHP2`. In the blockade state, sever/block the targeted `PD-1:PD-L1` binding edge. In every T-cell immune synapse, always wire proximal **`TCR-CD3 -> ZAP70`** activation (`activation`).
- **Edit-Mode Badge Interior Clearance**: In `EDIT_EXISTING_SVG` mode, every newly added PTM or edge badge MUST sit strictly INSIDE a compartment with `>= 8 px` clearance from compartment borders — never straddling compartment walls.
