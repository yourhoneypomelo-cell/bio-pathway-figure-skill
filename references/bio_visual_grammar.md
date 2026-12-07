# Biological Visual Grammar (`v9.0-bio-craft-solver`)

Encoding rules for 2D biological mechanism diagrams. Tokens live in `references/palettes_and_motifs.json`.

## 1. Entity Silhouettes & Qualitative-vs-Quantitative Palette

| `kind` | Silhouette (`svg_kit.py`) | Qualitative Top-Lit Fill | Quantitative (`log2FC` Active) |
| --- | --- | --- | --- |
| `protein`/`phosphatase` | Specular capsule (`rx<=14`) | `grad-protein` (blue) | `RdBu_r` if quant; `#F8FAFC` else |
| `kinase` | Specular capsule (`#3730A3`) | `grad-kinase` (indigo) | `RdBu_r` if quant; `#F8FAFC` else |
| `enzyme` | Rect + teal left accent bar | `grad-enzyme` (mint) | `RdBu_r` if quant; `#F8FAFC` else |
| `tf` / `drug` | Chamfered hex (`10`/`12px`) | `grad-tf` / `grad-drug` | `RdBu_r` if quant; `#F8FAFC` else |
| `gene` | Locus rect + top exon bar | `grad-gene` (amber) | `RdBu_r` if quant; `#F8FAFC` else |
| `metabolite`/`cytokine` | Pill (`rx<=22`) / Full oval | `grad-metabolite`/`cytokine` | `RdBu_r` if quant; `#F8FAFC` else |
| `complex` | Offset stacked twin cards | `grad-complex` (violet) | `RdBu_r` if quant; `#F8FAFC` else |
| `process` / `cell` | Double-border pill / oval | `grad-process` (slate) | Neutral wash (no `RdBu_r`) |
| `transporter`/`receptor` | Channel barrel / `dimer`/`y`/`gpcr` | Aqua / violet motif | Motif tint unless `log2fc` given |

- **Palette discipline:** Set `qual_tint=False` on unquantified nodes when `RdBu_r` is active so neutral `#F8FAFC` nodes never mimic fold-change.
- **1:1 legend parity:** Every drawn polarity, badge, hatch, and scale must appear in the legend (`auto_legend()`); zero phantom entries.

## 2. Species, Gene, Protein & Chemical Typography

- **Human:** gene italic ALL-CAPS (*GENE1*); protein upright ALL-CAPS (GENE1). **Mouse/Rat:** gene italic Title-case (*Gene1*); protein upright ALL-CAPS (GENE1).
- **Metabolites, ions, cofactors, processes, cells:** ALWAYS upright (`ATP`, `H₂O₂`, `Fe²⁺`, `Ca²⁺`, `O₂•⁻`). `kind="gene"` auto-italicizes symbols while keeping `"promoter"` upright.
- **SVG text:** Emit `<tspan font-style="italic">` and `dy` sub/superscripts via `fmt_chem()` (no raw `<i>`/`<sub>`/`<sup>`); Unicode Greek (`α/β/γ`), minus (`−`), `µM`, `±`. Floors: nodes `>=12 px`, sublabels/edges `>=9.5 px`, sub/sup `>=9 px` (~`3.6–4.3 pt`).

## 3. Interaction Polarities & Directness

| `polarity` | Marker | Stroke | Semantic Usage |
| --- | --- | --- | --- |
| `activation` / `inhibition` | `mk-act` / `mk-inh` (T-bar) | `#1E293B`/`#B91C1C` | Activation vs. blockade (`>=4 px` gap) |
| `catalysis` / `conversion` | `mk-cat` (circle) / `mk-conv` | `#0F766E` | Enzyme → edge (`dst=<eid>`) / `Sub→Prod` |
| `reversible` | `mk-rev-s` + `mk-rev-e` | `#0F766E` | Bidirectional equilibrium (`⇌`) |
| `binding` / `recruitment` | `mk-bind` (dot) / `mk-rec` | `#3730A3`/`#6D28D9` | Complex, `Ligand→Receptor` / recruitment |
| `translocation` / `cleavage` | `mk-trans` / `mk-cleave` | `#0369A1`/`#B45309` | Cross-compartment transport / cleavage |
| `unspecified` | None (`dash="5,4"`) | `#64748B` | Association without confirmed sign |

- **Directness:** `direct` solid; `indirect` dashed (`6,4`); `hypothetical` dotted (`2.6,3.4`).
- **Guardrails:** `Ligand→Receptor` = `binding`; blocking antibodies = `inhibition` on target (never bridging ligand-receptor); LoF = `lof=True` (`×`) + `catalysis` (never `enzyme—|substrate`/`enzyme→metabolite`); absent recruitment = dashed arm (never red T-bar); check double-inhibition (`A—|B—|C`) verb signs.

## 4. Multi-Channel Data Mapping

- **Diverging `log2FC`/NES:** Centered at `0.0` (`RdBu_r`) with one shared `vlim` across nodes, `colorbar()`, and charts; text auto-contrasts via WCAG luminance (`text_on()`, threshold `0.20`, ratio `>=4.5` primary / `>=4.0` sublabel).
- **Missing data (`NA`):** Diagonal hatch (`url(#pat-na-hatch)` + white halo) ONLY for explicit table `NA` rows; never impute `0` and never hatch entities absent from tables.
- **Weight, significance & badges:** `weight` scales edge width (`1.2–3.4 px`); `significance`/`padj` maps to `*` (`<0.05`), `**` (`<0.01`), `***` (`<0.001`)—never `ns` on baseline `1.0`. Annotate PTMs (`P`, `Ub`, `Ac`, `Me`, `SUMO`), LoF (`×`), and conflicts (`⚠` + `conflict_notes`).

## 5. Compartments, Membranes, Catalysis & Canvas Hygiene

- **8-layer z-order:** `panels → comps → membs → dna → edges → nodes → chart → legend` on `#FFFFFF` (`<=1600×1900 px`). Nest `mito`/`nucleus`/`golgi`/`er_mesh`/`vesicle` in `Cytosol`; put `bilayer()` ONLY on plasma/cell membranes (never over ECM or curved `mito`); keep nodes `>=18 px` off bilayers and `dna_locus()` `>=24 px` below nuclear genes; connect every TF/complex.
- **Membrane perpendicularity:** Orient `receptor()`/`transporter()` perpendicular to host bilayer (`orient="h"` on vertical, `"v"` on horizontal) with ligand cups outward.
- **Catalysis & cycles:** Flux runs `Substrate → Product` (`conversion`); enzymes sit BESIDE arrows via `catalysis` (`dst=<edge_id>`). Attach cofactors via `cofactor_svg()` (`direction="pair|in|out"`). Cycles separate matrix (top) vs. cytosol (bottom) pools, curve antiparallel fluxes (`curve=±28`), and route exchange via wall-embedded `transporter()`.
- **Zero-leak canvas:** Never print filenames, `p3/p9`, `case_id`, `RdBu_r`, `vlim`, `endArrow=`, `mxCell`, `300 DPI`, `status=partial`, revision text, or `snake_case` on canvas; store provenance (`species`, `aliases`, `source_ref`) in SVG `data-*` and `<metadata id="bio-meta">`.
