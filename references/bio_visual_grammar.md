# Biological Visual Grammar (`svg_kit.Scene`)

## 1. Framing, Z-Order & Nesting
- **Canvas:** `1360x880`–`1600x1050` (side-by-side) or up to `1600x1900` (stacked; never cram), `#FFFFFF`, title `17–19px`, subtitle `11–12px`, uppercase panel badges (`A,B,C`). No blur/shadow filters, ZWSP, or raster `<image>`.
- **8-layer z-order:** `compartments -> membranes -> dna -> edges -> nodes -> edge_labels -> annotations -> legend`.
- **Washes:** Extracellular `#F8FAFC`, Cytosol `#F4F7FA`, Nucleus `#F1F3FA`/`#6366F1` (`sc.nucleus`), Mito `#FAF2F2`/`#B97B7B` (`sc.mito`), Golgi `#FEFCE8` (`sc.golgi`), ER `#F0FDF4` (`sc.er_mesh`), Bilayer `#FDF6E3`/`#D97706` (`sc.membrane`). Nest organelles inside `Cytosol`; NEVER add a detached flat `sc.membrane()` on a closed `sc.mito()` oval (keep all interior nodes inset inside curved organelle walls); dock transmembrane ligands/receptors perpendicular across membranes; bold cell headers; zero Panel A ghosts in B.

## 2. Three-Axis Interaction Grammar
| `data-polarity` | Marker | Stroke | Use |
| --- | --- | --- | --- |
| `activation` / `inhibition` | `mk-act` / `mk-inh` | `#1E293B` / `#B91C1C` | Pointed dart / flat T-bar |
| `catalysis` / `conversion` / `reversible` | `mk-cat` / `mk-conv` / `mk-rev-s/e` | `#0F766E` | Open circle on edge (`dst=edge_id`) / flux / half-harpoons |
| `binding`/`recruitment`/`translocation`/`cleavage` | `mk-bind/rec/trans/cleave` | `#3730A3/#6D28D9/#0369A1/#B45309` | Complex / recruit / cross-membrane / cleave |

- **Directness & wiring:** `direct` solid; `indirect` dashed (`6,4`); `hypothetical` dotted (`2.6,3.4`). Enzymes act via midpoint `catalysis` (`dst=edge_id`), NEVER as conversion intermediates (`Sub -> Enzyme -> Prod`). Blocking antibodies (`Anti-X`) use `inhibition` (`—|`), never bilateral `binding` bridging ligand-to-receptor.
- **Cycles & cofactors:** Separate antiparallel fluxes (`curve=±28`); matrix top, cytosol bottom (`sk.ring_pts`); keep per-compartment metabolite nodes and route antiport fluxes through a transporter sitting on the `mito()` wall (never enzyme substrate). Anchor cofactors via `sc.cofactor(eid, target_edge, lbl)`. Connect every TF/complex to a target or `sc.dna_locus()`.

## 3. Quantitative Encoding, Typography & Hygiene
- `sk.rdbu_r(v, vlim)` + `sk.text_on(bg)` + inline `log2FC` (`show_fc=True`); match `vlim` across Panel A, `sk.colorbar()`, and Panel B (`plot_kit`).
- Unquantified nodes stay `#F8FAFC` (never tinted pink/blue when `log2FC` active); `url(#pat-na-hatch)` strictly for table `NA`.
- `<tspan font-style="italic">` (never raw `<i>/<sub>/<sup>`), auto `sk.fmt_chem()`. Human gene italic ALL-CAPS (`GENE1`); mouse italic Title-case (`Gene1`); proteins/metabolites upright. Floors: nodes `12px`, sub/edges `9.5px`, sub/sup `>=9px`. Zero phantom legend glyphs or internal leaks.
