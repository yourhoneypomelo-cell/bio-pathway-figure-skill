# Example 1: Multi-Compartment Mechanism + Quantitative Panel (`BandLayout` + `plot_kit`)

This synthetic example demonstrates the standard two-file split (`work/panel_b.py` + `work/build.py`) for a composite biological pathway paired with quantitative expression data. Splitting the chart module keeps each script compact (`<= 8 KB`) and avoids long single-turn generation.

## Step 1: Write Quantitative Panel Helper (`work/panel_b.py`)

```python
import plot_kit as pk


def render_panel_b(x: float, y: float, w: float, h: float) -> str:
    """Render Panel B diverging log2FC bar chart sharing Panel A's symmetric vlim."""
    labels = ["Kinase-A", "TF-B", "Gene-C", "Enzyme-D"]
    values = [2.40, 1.80, -1.40, -2.10]
    qvals = [0.0004, 0.003, 0.012, 0.0002]
    return pk.diverging_bar(
        labels,
        values,
        x,
        y,
        w,
        h,
        vlim=3.5,
        qvals=qvals,
        xlabel="log2FC (Treatment vs Control)",
        title="Differential Abundance",
        show_q=True,
    )
```

## Step 2: Write Mechanism Builder (`work/build.py`)

```python
import pathlib
import sys

sys.path.insert(0, "/skills/weekly-skill/scripts")
import svg_kit as sk
import panel_b  # work/ is auto-added to PYTHONPATH by audit_export.py --run-script

SR = "study summary & assay table"

bl = sk.BandLayout(
    w=1360,
    title="Stress-Responsive Signaling and Metabolic Reprogramming",
    subtitle="Transmembrane receptor cascade, nuclear transcription, and quantitative log2FC profile",
    vlim=3.5,
    default_sr=SR,
    case_id="SYNTH_QUANT_01",
    panel_a_title="Mechanism Pathway",
    right_panel_w=420,
    right_panel_title="Quantitative Profile",
)

bl.band("extra", "Extracellular Space", rows=[["lig", None, "sub_ext"]])
bl.membrane(
    "pm",
    "Plasma membrane",
    h=20,
    receptors=[
        ("rtk", "RTK-A", "dimer", 0.25, "right"),
        ("trans", "Transporter-X", "channel", 0.72, "right"),
    ],
)
bl.band(
    "cyto",
    "Cytosol",
    rows=[["kin", "enz"], ["met_a", "met_b"]],
    organelles=[
        ("mito", "Mitochondrion", "mito", "bl", [["ros", "ion"]]),
        ("nuc", "Nucleus", "nucleus", "r", [["tf"], ["gene_c"]]),
    ],
)

sc, pos = bl.build()

# Nodes: unmeasured stay #F8FAFC; measured map cleanly onto symmetric RdBu_r (±3.5); NA uses is_na=True
sc.node("lig", *pos["lig"], 124, 44, "Ligand-L", kind="cytokine")
sc.node("sub_ext", *pos["sub_ext"], 124, 44, "Substrate-S", kind="metabolite")
sc.node("kin", *pos["kin"], 136, 48, "Kinase-A", sub="Thr172-P", kind="kinase", log2fc=2.40, ptm="P-Thr172")
sc.node("enz", *pos["enz"], 136, 48, "Enzyme-D", kind="enzyme", log2fc=-2.10, lof=True)
sc.node("met_a", *pos["met_a"], 126, 44, "Precursor", kind="metabolite")
sc.node("met_b", *pos["met_b"], 126, 44, "Product", kind="metabolite")
sc.node("ros", *pos["ros"], 114, 42, "mtROS", kind="metabolite")
sc.node("ion", *pos["ion"], 114, 42, "Fe2+", kind="metabolite")
sc.node("tf", *pos["tf"], 126, 48, "TF-B", kind="tf", log2fc=1.80)
sc.node("gene_c", *pos["gene_c"], 126, 48, "GENE-C", kind="gene", italic_label=True, log2fc=-1.40)

# Edges: ligand->receptor = binding; catalysis docks onto reaction midpoint; cofactor attaches to reaction
sc.edge("e1", "lig", "rtk", "binding")
sc.edge("e2", "rtk", "kin", "activation")
sc.edge("e3", "kin", "tf", "translocation")
sc.edge("e4", "tf", "gene_c", "activation")
sc.edge("e5", "met_a", "met_b", "conversion")
sc.edge("e6", "enz", "e5", "catalysis")
sc.cofactor("cf1", "e5", "ATP -> ADP", side="bottom")
sc.edge("e7", "ion", "met_b", "activation", directness="indirect")

# Panel B quantitative chart + legends
sc.add("annotations", panel_b.render_panel_b(*pos["_panel_b"]))
sc.polarity_legend(*pos["_legend"])
sc.colorbar(*pos["_colorbar"], vlim=3.5, label="log2FC")
sc.legend_badge("ptm", pos["_legend"][0] + 340, pos["_legend"][1] + 18, "P-Thr172", "Activating phosphorylation")
sc.legend_badge("lof", pos["_legend"][0] + 340, pos["_legend"][1] + 44, "", "Loss-of-function perturbation")
sc.note(*pos["_note"], "Node fill encodes log2FC on a shared symmetric ±3.5 scale; italic symbols denote genes.")

meta = {
    "design_decisions": [
        "Used BandLayout with nested mitochondrion and nucleus inside Cytosol",
        "Split Panel B diverging bar into work/panel_b.py sharing symmetric vlim=3.5",
    ],
    "conflict_notes": [],
    "uncertainty": [],
    "human_confirmation_items": [],
}
pathlib.Path("work/mechanism_composite.svg").write_text(sc.to_svg(meta=meta), encoding="utf-8")
```

## Step 3: Checkpoint, Visual Inspect, and Seal

```bash
python -B /skills/weekly-skill/scripts/audit_export.py \
  --mode checkpoint \
  --run-script work/build.py \
  --svg work/mechanism_composite.svg \
  --intake work/intake_summary.json \
  --out-dir /app/output
```

Inspect `work/preview_inspect.png` (and any `ZOOM_CROPS`) with `read_image`, apply at most one batched edit if any defect appears, re-checkpoint, re-inspect, and execute the emitted `SEAL_CMD`.
