# Biological Visual Grammar (`svg_kit.Scene` `v7.4`)

## 1. Framing, Z-Order & Nesting
- **Canvas:** `1360x880`–`1600x1050` (side-by-side) or up to `1600x1900` (stacked; never cram), `#FFFFFF`, title `18–19px`, subtitle `11px`, uppercase panel badges (`A,B,C`). No blur/shadow filters, ZWSP, or raster `<image>`.
- **8-layer z-order:** `compartments -> membranes -> dna -> edges -> nodes -> edge_labels -> annotations -> legend`.
- **Washes & Nesting:** Extracellular `#F8FAFC` (ALWAYS outside Cytosol), Cytosol `#F4F7FA`, Nucleus `#F1F3FA`/`#6366F1` (`sc.nucleus`), Mito `#FAF2F2`/`#B97B7B` (`sc.mito`), Golgi `#FEFCE8` (`sc.golgi`), ER `#F0FDF4` (`sc.er_mesh`), Bilayer `#FDF6E3`/`#D97706` (`sc.membrane`). Nest organelles strictly inside `Cytosol`; use `sc.receptor(..., orient="auto")` (`dimer`, `channel`, `gpcr`, `y` for mAbs only) perpendicular across membranes; bold cell headers; zero Panel A ghosts in Panel B.
- **Declarative Placement Helpers:** Use `sk.row_xs(x,w,n)`, `sk.col_ys(y,h,n)`, `sk.grid_slots(x,y,w,h,cols,rows)`, and `sk.ring_layout(cx,cy,rx,ry,n)` in Python instead of manual pixel arithmetic.

## 2. Three-Axis Interaction Grammar
| `data-polarity` | Marker | Stroke | Use |
| --- | --- | --- | --- |
| `activation` / `inhibition` | `mk-act` / `mk-inh` | `#1E293B` / `#B91C1C` | Pointed dart / flat T-bar |
| `catalysis` / `conversion` / `reversible` | `mk-cat` / `mk-conv` / `mk-rev-s/e` | `#0F766E` | Open circle on reaction midpoint (`dst=edge_id`) / flux / half-harpoons |
| `binding`/`recruitment`/`translocation`/`cleavage` | `mk-bind/rec/trans/cleave` | `#3730A3/#6D28D9/#0369A1/#B45309` | Diamond complex / recruit / cross-membrane / cleave |

- **Directness:** `direct` solid; `indirect` dashed (`7,4`); `attenuated` short-dash (`3,3`); `hypothetical` dotted (`2.6,3.4`).
- **Cycles & cofactors:** Separate antiparallel fluxes (`curve=±28`); matrix top, cytosol bottom (`sk.ring_layout`); per-compartment metabolite nodes (antiporter = 2 in + 2 out, never enzyme substrate). Anchor cofactors via `sc.cofactor(eid, target_edge, lbl)` (supports both `A -> B` paired arcs and 1-sided donor/product arcs). Connect every TF/complex to a target or `sc.dna_locus()`.

## 3. Quantitative Encoding, Typography & Hygiene
- `sk.rdbu_r(v, vlim)` + `sk.text_on(bg)` + inline `log2FC` (`show_fc=True`); match `vlim` across Panel A, `sk.colorbar()`, and Panel B (`plot_kit`).
- Unquantified nodes stay `#F8FAFC` when `log2FC` is active (never tinted pink/blue); `url(#pat-na-hatch)` strictly for explicit table `NA`.
- `<tspan font-style="italic">` (never raw `<i>/<sub>/<sup>`), auto `sk.fmt_chem()`. Human gene italic ALL-CAPS (`GENE1`); mouse italic Title-case (`Gene1`); proteins/metabolites upright. Floors: nodes `12px`, sub/edges `9.5px`, sub/sup `>=9px`. Zero phantom legend glyphs or internal leaks.
