"""Declarative biological topology constraint solver built on svg_kit."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
from typing import Any

import svg_kit as sk

_COMP_FILL = {
    "extracellular": "#F8FAFC",
    "cytosol": "#F4F7FA",
    "nucleus": "url(#grad-nuc)",
    "mito": "url(#grad-mito)",
    "ecm": "#F8FAFC",
    "matrix": "#FAF5F5",
    "cell": "#F8FAFC",
    "golgi": "#FEFCE8",
    "er": "#F0FDF4",
    "generic": "#F8FAFC",
}
_COMP_STROKE = {
    "extracellular": "#CBD5E1",
    "cytosol": "#94A3B8",
    "nucleus": "#6366F1",
    "mito": "#B97B7B",
    "ecm": "#CBD5E1",
    "matrix": "#D6A3A3",
    "cell": "#64748B",
    "golgi": "#CA8A04",
    "er": "#15803D",
    "generic": "#CBD5E1",
}
_SUBSCRIPT_HINT_RE = re.compile(
    r"(?:H2O2?|CO2|O2|N2|H2S?|NH3|CoQ10|FADH2|IP3|PIP[23]|[IELG]C50|[A-Z][a-z]?[23][+-]|[_^])"
)


@dataclass
class _PanelSpec:
    pid: str
    title: str = ""
    subtitle: str = ""
    letter: str = ""
    kind: str = "pathway"
    weight: float = 1.0
    row: int = 0
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0


@dataclass
class _CompSpec:
    cid: str
    label: str = ""
    kind: str = "generic"
    parent: str | None = None
    panel: str | None = None
    layout: str = "flow"
    membrane_after: Any = False
    membrane_label: str = ""
    side: str = "top"
    sr: str = ""
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    ring_center: tuple[float, float] | None = None


@dataclass
class _MembraneSpec:
    mid: str
    between: tuple[str, str] | None = None
    orient: str = "h"
    label: str = ""
    panel: str | None = None
    sr: str = ""
    x: float = 0.0
    y: float = 0.0
    length: float = 0.0
    thick: float = 20.0


@dataclass
class _NodeSpec:
    eid: str
    label: str
    sub: str = ""
    kind: str = "protein"
    comp: str | None = None
    membrane: str | None = None
    col: float | None = None
    row: float | None = None
    ring_idx: int | None = None
    log2fc: Any = None
    padj: Any = None
    is_na: bool = False
    lof: bool = False
    ptm: str = ""
    conflict: str = ""
    significance: str = ""
    species: str = ""
    aliases: Any = None
    authority_id: str = ""
    size_scale: float | None = None
    sr: str = ""
    italic: bool | None = None
    w: float = 136.0
    h: float = 42.0
    dx: float = 0.0
    dy: float = 0.0
    archetype: str = "dimer"
    side: str = "auto"
    is_receptor: bool = False
    is_transporter: bool = False
    is_dna: bool = False
    tss_label: str = ""
    near: str | None = None
    direction: int = 1
    cx: float = 0.0
    cy: float = 0.0
    is_satellite: bool = False
    sat_target_edge: str | None = None


@dataclass
class _EdgeSpec:
    eid: str
    src: str
    dst: str
    polarity: str = "activation"
    directness: str = "direct"
    label: str = ""
    weight: float | None = None
    evidence: str = ""
    sr: str = ""
    curve: float | None = None
    label_dx: float = 0.0
    label_dy: float = 0.0


@dataclass
class _CofactorSpec:
    eid: str
    reaction_edge_id: str
    label: str
    side: str = "auto"
    direction: str = "auto"
    sr: str = ""


@dataclass
class _ChartSpec:
    panel_id: str
    fig: Any
    prefix: str | None = None


@dataclass
class _DomainSpec:
    panel_id: str
    domains: list
    mutations: list | None = None
    label: str = ""
    eid: str = ""
    sr: str = ""
    bar_h: float = 24.0


@dataclass
class _NoteSpec:
    text: str
    panel: str | None = None
    comp: str | None = None
    color: str = "#334155"
    title: str = ""


def _rect_overlap_area(ax, ay, aw, ah, bx, by, bw, bh):
    ox = min(ax + aw, bx + bw) - max(ax, bx)
    if ox <= 0.0:
        return 0.0
    oy = min(ay + ah, by + bh) - max(ay, by)
    return ox * oy if oy > 0.0 else 0.0


def _wrap_text_lines(text, max_w, fs=10.2):
    """Wrap English and CJK text cleanly to stay inside max_w pixels without orphan punctuation."""
    _NO_START = frozenset("。，；：、！？）】》」』.,;:!?)")
    lines: list[str] = []
    usable = max(80.0, float(max_w))
    for para in str(text or "").splitlines():
        para = para.strip()
        if not para:
            continue
        tokens = re.findall(r"[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+|\s+", para)
        cur = ""
        for tok in tokens:
            cand = (cur + tok).lstrip() if cur else tok.lstrip()
            if not cand:
                continue
            if sk._text_w(cand, fs) <= usable or not cur.strip() or (len(tok.strip()) == 1 and tok.strip() in _NO_START):
                cur = cand
            else:
                lines.append(cur.rstrip())
                cur = tok.lstrip()
        if cur.strip():
            lines.append(cur.rstrip())
    return lines


class BioDiagram:
    """Declarative biological pathway & multi-panel constraint solver."""

    def __init__(
        self,
        title="",
        subtitle="",
        case_id="",
        lang="auto",
        vlim=None,
        quant_label="log2FC",
        default_source_ref="",
        meta=None,
        max_w=1460,
        pad=22,
    ):
        self.title = str(title or "")
        self.subtitle = str(subtitle or "")
        self.case_id = str(case_id or "")
        self.lang = str(lang or "auto")
        self.vlim = vlim
        self.quant_label = str(quant_label or "log2FC")
        self.default_source_ref = str(default_source_ref or "")
        self.meta = meta
        self.max_w = float(max_w)
        self.pad = float(pad)

        self._panels: dict[str, _PanelSpec] = {}
        self._panel_order: list[str] = []
        self._comps: dict[str, _CompSpec] = {}
        self._comp_order: list[str] = []
        self._membranes: dict[str, _MembraneSpec] = {}
        self._memb_order: list[str] = []
        self._nodes: dict[str, _NodeSpec] = {}
        self._node_order: list[str] = []
        self._edges: dict[str, _EdgeSpec] = {}
        self._edge_order: list[str] = []
        self._cofactors: list[_CofactorSpec] = []
        self._charts: list[_ChartSpec] = []
        self._domains: list[_DomainSpec] = []
        self._notes: list[_NoteSpec] = []

    def panel(self, pid, title="", subtitle="", letter="", kind="pathway", weight=1.0, row=0):
        """Declare a figure panel (pathway, chart, legend, or notes)."""
        spec = _PanelSpec(
            pid=str(pid),
            title=str(title or ""),
            subtitle=str(subtitle or ""),
            letter=str(letter or ""),
            kind=str(kind or "pathway").lower(),
            weight=max(0.1, float(weight)),
            row=int(row),
        )
        if spec.pid not in self._panels:
            self._panel_order.append(spec.pid)
        self._panels[spec.pid] = spec
        return spec.pid

    def compartment(
        self,
        cid,
        label="",
        kind="generic",
        parent=None,
        panel=None,
        layout="flow",
        membrane_after=False,
        membrane_label="",
        side="top",
        sr="",
    ):
        """Declare a biological compartment or nested organelle."""
        spec = _CompSpec(
            cid=str(cid),
            label=str(label or cid),
            kind=str(kind or "generic").lower(),
            parent=str(parent) if parent else None,
            panel=str(panel) if panel else None,
            layout=str(layout or "flow").lower(),
            membrane_after=membrane_after if isinstance(membrane_after, str) else bool(membrane_after),
            membrane_label=str(membrane_label or ""),
            side=str(side or "top").lower(),
            sr=str(sr or self.default_source_ref),
        )
        if spec.cid not in self._comps:
            self._comp_order.append(spec.cid)
        self._comps[spec.cid] = spec
        return spec.cid

    def membrane(self, mid, between=None, orient="h", label="", panel=None, sr=""):
        """Declare an explicit phospholipid bilayer between two compartments."""
        btw = (str(between[0]), str(between[1])) if (between and len(between) == 2) else None
        spec = _MembraneSpec(
            mid=str(mid),
            between=btw,
            orient="v" if str(orient or "h").lower() == "v" else "h",
            label=str(label or ""),
            panel=str(panel) if panel else None,
            sr=str(sr or self.default_source_ref),
        )
        if spec.mid not in self._membranes:
            self._memb_order.append(spec.mid)
        self._membranes[spec.mid] = spec
        return spec.mid

    def _auto_node_size(self, label, sub, kind, log2fc, is_na, size_scale, w, h):
        sub_disp = sk._fmt_fc_sub(label, sub, log2fc, not is_na)
        clean_l = re.sub(r"<[^>]+>|\*", "", str(label or "")).strip()
        clean_s = re.sub(r"<[^>]+>|\*", "", str(sub_disp or "")).strip()
        extra_w = 14.0 if kind in ("tf", "drug", "inhibitor", "agonist", "compound") else (6.0 if kind == "enzyme" else 0.0)
        lw = sk._text_w(clean_l, 12.0) + 28.0 + extra_w
        sw = (sk._text_w(clean_s, 9.4) + 24.0 + extra_w) if clean_s else 0.0
        auto_w = max(118.0, min(210.0, round(max(lw, sw), 1)))
        if clean_s:
            auto_h = 52.0 if _SUBSCRIPT_HINT_RE.search(clean_l) else 48.0
        else:
            auto_h = 40.0
        bw = float(w) if w is not None else auto_w
        bh = float(h) if h is not None else auto_h
        return bw, bh

    def node(
        self,
        eid,
        label,
        sub="",
        kind="protein",
        comp=None,
        membrane=None,
        col=None,
        row=None,
        ring_idx=None,
        log2fc=None,
        padj=None,
        is_na=False,
        lof=False,
        ptm="",
        conflict="",
        significance="",
        species="",
        aliases=None,
        authority_id="",
        size_scale=None,
        sr="",
        italic=None,
        w=None,
        h=None,
        dx=0.0,
        dy=0.0,
    ):
        """Declare a biological node inside a compartment or on a membrane."""
        k = str(kind or "protein").lower()
        bw, bh = self._auto_node_size(label, sub, k, log2fc, bool(is_na), size_scale, w, h)
        spec = _NodeSpec(
            eid=str(eid),
            label=str(label),
            sub=str(sub or ""),
            kind=k,
            comp=str(comp) if comp else None,
            membrane=str(membrane) if membrane else None,
            col=float(col) if col is not None else None,
            row=float(row) if row is not None else None,
            ring_idx=int(ring_idx) if ring_idx is not None else None,
            log2fc=log2fc,
            padj=padj,
            is_na=bool(is_na),
            lof=bool(lof),
            ptm=str(ptm or ""),
            conflict=str(conflict or ""),
            significance=str(significance or ""),
            species=str(species or ""),
            aliases=aliases,
            authority_id=str(authority_id or ""),
            size_scale=size_scale,
            sr=str(sr or self.default_source_ref),
            italic=italic,
            w=bw,
            h=bh,
            dx=float(dx),
            dy=float(dy),
            is_transporter=(k == "transporter" and bool(membrane)),
        )
        if spec.eid not in self._nodes:
            self._node_order.append(spec.eid)
        self._nodes[spec.eid] = spec
        return spec.eid

    def receptor(
        self,
        eid,
        label,
        membrane,
        archetype="dimer",
        side="auto",
        log2fc=None,
        sub="",
        sr="",
        col=None,
        dx=0.0,
        dy=0.0,
    ):
        """Declare a membrane-spanning receptor mounted perpendicular on a bilayer."""
        spec = _NodeSpec(
            eid=str(eid),
            label=str(label),
            sub=str(sub or ""),
            kind="receptor",
            membrane=str(membrane),
            col=float(col) if col is not None else None,
            log2fc=log2fc,
            sr=str(sr or self.default_source_ref),
            w=38.0,
            h=54.0,
            dx=float(dx),
            dy=float(dy),
            archetype=str(archetype or "dimer").lower(),
            side=str(side or "auto").lower(),
            is_receptor=True,
        )
        if spec.eid not in self._nodes:
            self._node_order.append(spec.eid)
        self._nodes[spec.eid] = spec
        return spec.eid

    def transporter(
        self,
        eid,
        label,
        membrane,
        sub="",
        is_na=False,
        log2fc=None,
        sr="",
        col=None,
        dx=0.0,
        dy=0.0,
    ):
        """Declare a transmembrane antiporter/channel spanning a lipid bilayer."""
        spec = _NodeSpec(
            eid=str(eid),
            label=str(label),
            sub=str(sub or ""),
            kind="transporter",
            membrane=str(membrane),
            col=float(col) if col is not None else None,
            is_na=bool(is_na),
            log2fc=log2fc,
            sr=str(sr or self.default_source_ref),
            w=60.0,
            h=46.0,
            dx=float(dx),
            dy=float(dy),
            is_transporter=True,
        )
        if spec.eid not in self._nodes:
            self._node_order.append(spec.eid)
        self._nodes[spec.eid] = spec
        return spec.eid

    def dna(self, eid, label, comp, tss_label="", near=None, sr="", direction=1):
        """Declare a DNA promoter locus + bent TSS arrow neatly inside a compartment."""
        clean_l = re.sub(r"<[^>]+>", "", str(tss_label or label or "")).strip()
        dna_w = max(132.0, min(260.0, round(sk._text_w(clean_l, 9.8) + 64.0, 1)))
        spec = _NodeSpec(
            eid=str(eid),
            label=str(label),
            kind="dna",
            comp=str(comp),
            sr=str(sr or self.default_source_ref),
            w=dna_w,
            h=30.0,
            is_dna=True,
            tss_label=str(tss_label or label),
            near=str(near) if near else None,
            direction=1 if int(direction) >= 0 else -1,
        )
        if spec.eid not in self._nodes:
            self._node_order.append(spec.eid)
        self._nodes[spec.eid] = spec
        return spec.eid

    def edge(
        self,
        eid,
        src,
        dst,
        polarity="activation",
        directness="direct",
        label="",
        weight=None,
        evidence="",
        sr="",
        curve=None,
        label_dx=0.0,
        label_dy=0.0,
    ):
        """Declare a directed biological edge (supports edge-id dst for catalysis)."""
        spec = _EdgeSpec(
            eid=str(eid),
            src=str(src),
            dst=str(dst),
            polarity=str(polarity or "activation").lower(),
            directness=str(directness or "direct").lower(),
            label=str(label or ""),
            weight=weight,
            evidence=str(evidence or ""),
            sr=str(sr or self.default_source_ref),
            curve=float(curve) if curve is not None else None,
            label_dx=float(label_dx),
            label_dy=float(label_dy),
        )
        if spec.eid not in self._edges:
            self._edge_order.append(spec.eid)
        self._edges[spec.eid] = spec
        return spec.eid

    def cofactor(self, eid, reaction_edge_id, label, side="auto", direction="auto", sr=""):
        """Attach a cofactor arc to a reaction edge on the side opposite any enzyme."""
        spec = _CofactorSpec(
            eid=str(eid),
            reaction_edge_id=str(reaction_edge_id),
            label=str(label),
            side=str(side or "auto").lower(),
            direction=str(direction or "auto").lower(),
            sr=str(sr or self.default_source_ref),
        )
        self._cofactors.append(spec)
        return spec.eid

    def chart(self, panel_id, fig, prefix=None):
        """Embed a Matplotlib figure proportionally inside panel_id."""
        self._charts.append(_ChartSpec(panel_id=str(panel_id), fig=fig, prefix=prefix))
        return str(panel_id)

    def domain(self, panel_id, domains, mutations=None, label="", eid="", sr="", bar_h=24.0):
        """Place a publication protein domain track with mutation lollipops inside panel_id."""
        self._domains.append(
            _DomainSpec(
                panel_id=str(panel_id),
                domains=list(domains or ()),
                mutations=list(mutations) if mutations else None,
                label=str(label or ""),
                eid=str(eid or ""),
                sr=str(sr or ""),
                bar_h=max(16.0, float(bar_h)),
            )
        )
        return str(panel_id)

    def note(self, text, panel=None, comp=None, color="#334155", title=""):
        """Attach a word-wrapped annotation note to a panel, compartment, or footer."""
        self._notes.append(
            _NoteSpec(
                text=str(text or ""),
                panel=str(panel) if panel else None,
                comp=str(comp) if comp else None,
                color=str(color or "#334155"),
                title=str(title or ""),
            )
        )

    # ------------------------------------------------------------------
    # Internal Constraint Solver Stages
    # ------------------------------------------------------------------

    def _effective_lang(self):
        if self.lang.lower() != "auto":
            return self.lang
        sample = " ".join(
            [self.title, self.subtitle]
            + [c.label for c in self._comps.values()]
            + [n.label for n in self._nodes.values()]
        )
        return "zh" if len(re.findall(r"[\u4e00-\u9fff]", sample)) >= 6 else "en"

    def _prepare_topology(self):
        # Ensure at least one pathway panel exists when compartments/nodes exist
        if not self._panels:
            self.panel("main", kind="pathway", weight=1.0, row=0)
        first_pathway = next(
            (pid for pid in self._panel_order if self._panels[pid].kind == "pathway"),
            self._panel_order[0],
        )

        # Assign compartments to panels (inheriting parent's panel if nested)
        for cid in self._comp_order:
            comp = self._comps[cid]
            if comp.parent and comp.parent in self._comps:
                comp.panel = self._comps[comp.parent].panel or first_pathway
            elif not comp.panel or comp.panel not in self._panels:
                comp.panel = first_pathway

        # Auto-nest orphan organelles (mito/nucleus/golgi/er) inside same-panel cytosol unless membrane-separated
        memb_pairs = set()
        for m in self._membranes.values():
            if m.between and len(m.between) == 2:
                memb_pairs.add(tuple(m.between))
                memb_pairs.add((m.between[1], m.between[0]))
        for pid in self._panel_order:
            cyto_cid = next(
                (c for c in self._comp_order if self._comps[c].panel == pid and self._comps[c].kind == "cytosol" and not self._comps[c].parent),
                None,
            )
            if not cyto_cid:
                continue
            for cid in self._comp_order:
                comp = self._comps[cid]
                if (
                    comp.panel == pid and not comp.parent and cid != cyto_cid
                    and comp.kind in ("mito", "nucleus", "golgi", "er")
                    and not comp.membrane_after
                    and (cid, cyto_cid) not in memb_pairs
                    and not any(cid in pair for pair in memb_pairs)
                ):
                    comp.parent = cyto_cid

        # Put orphan non-membrane nodes into an implicit compartment
        orphan_nodes = [
            nid for nid in self._node_order
            if not self._nodes[nid].comp and not self._nodes[nid].membrane
        ]
        if orphan_nodes:
            default_cid = next((c for c in self._comp_order if not self._comps[c].parent), None)
            if default_cid is None:
                default_cid = self.compartment("pathway_zone", label="Pathway", kind="generic", panel=first_pathway)
            for nid in orphan_nodes:
                self._nodes[nid].comp = default_cid

        # Convert compartment membrane_after flags into explicit membranes
        for pid in self._panel_order:
            top_comps = [
                cid for cid in self._comp_order
                if self._comps[cid].panel == pid and not self._comps[cid].parent
            ]
            for idx, cid in enumerate(top_comps):
                comp = self._comps[cid]
                if not comp.membrane_after or idx + 1 >= len(top_comps):
                    continue
                nxt = top_comps[idx + 1]
                exists = any(
                    m.between == (cid, nxt) or m.between == (nxt, cid)
                    for m in self._membranes.values()
                )
                if not exists:
                    mid = (
                        comp.membrane_after.strip()
                        if isinstance(comp.membrane_after, str) and comp.membrane_after.strip()
                        else f"memb_{cid}"
                    )
                    self.membrane(
                        mid,
                        between=(cid, nxt),
                        orient="h",
                        label=comp.membrane_label,
                        panel=pid,
                        sr=comp.sr,
                    )

        # Bind each membrane to a panel
        for mid in self._memb_order:
            memb = self._membranes[mid]
            if not memb.panel:
                if memb.between and memb.between[0] in self._comps:
                    memb.panel = self._comps[memb.between[0]].panel
                else:
                    memb.panel = first_pathway

        # Resolve membrane references on receptors / transporters / membrane nodes
        for nid in self._node_order:
            node = self._nodes[nid]
            if not node.membrane:
                continue
            node.membrane = self._resolve_membrane_id(node.membrane)

        # Mark auto-positioned catalysis satellite enzymes (src -> target_edge_id)
        for nid in self._node_order:
            self._nodes[nid].is_satellite = False
            self._nodes[nid].sat_target_edge = None

        for eid in self._edge_order:
            edge = self._edges[eid]
            if edge.dst in self._edges and edge.src in self._nodes:
                src_node = self._nodes[edge.src]
                explicit_pos = (
                    src_node.col is not None
                    or src_node.row is not None
                    or src_node.ring_idx is not None
                    or src_node.membrane is not None
                )
                if not explicit_pos and not src_node.is_satellite:
                    src_node.is_satellite = True
                    src_node.sat_target_edge = edge.dst

    def _resolve_membrane_id(self, mref):
        if mref in self._membranes:
            return mref
        if f"memb_{mref}" in self._membranes:
            return f"memb_{mref}"
        for mid in self._memb_order:
            memb = self._membranes[mid]
            if memb.between and mref in memb.between:
                return mid
        return self._memb_order[0] if self._memb_order else mref

    def _effective_box_dims(self, node: _NodeSpec):
        if node.is_receptor:
            memb = self._membranes.get(node.membrane or "")
            is_h_rec = memb is not None and memb.orient == "v"
            return (node.h, node.w) if is_h_rec else (node.w, node.h)
        if node.is_transporter:
            memb = self._membranes.get(node.membrane or "")
            is_v_tr = memb is not None and memb.orient == "v"
            return (node.h, node.w) if is_v_tr else (node.w, node.h)
        sub_disp = sk._fmt_fc_sub(node.label, node.sub, node.log2fc, not node.is_na)
        return sk.scaled_node_dims(node.w, node.h, size_scale=node.size_scale, has_sub=bool(sub_disp))

    def _layout_flow_nodes(self, nids, avail_w):
        """Topological longest-path DAG layering with cycle safety and barycenter ordering."""
        if not nids:
            return {}, 0.0, 0.0
        nid_set = set(nids)
        adj: dict[str, list[str]] = {n: [] for n in nids}
        rev: dict[str, list[str]] = {n: [] for n in nids}
        pair_dirs: dict[tuple[str, str], set[str]] = {}

        for eid in self._edge_order:
            e = self._edges[eid]
            if e.src in nid_set and e.dst in nid_set and e.src != e.dst:
                pair_key = tuple(sorted((e.src, e.dst)))
                pair_dirs.setdefault(pair_key, set()).add(e.src)
                if e.dst not in adj[e.src]:
                    adj[e.src].append(e.dst)
                    rev[e.dst].append(e.src)

        # Detect 2-node reciprocal redox/feedback pairs so they sit horizontally side-by-side
        mutual_pairs = {k for k, srcs in pair_dirs.items() if len(srcs) == 2}

        # Cycle-breaking DFS to identify back edges
        state: dict[str, int] = {}
        back_edges: set[tuple[str, str]] = set()

        def _dfs(u):
            state[u] = 1
            for v in adj[u]:
                if tuple(sorted((u, v))) in mutual_pairs:
                    back_edges.add((u, v))
                    continue
                if state.get(v, 0) == 1:
                    back_edges.add((u, v))
                elif state.get(v, 0) == 0:
                    _dfs(v)
            state[u] = 2

        for u in nids:
            if state.get(u, 0) == 0:
                _dfs(u)

        dag_adj = {u: [v for v in adj[u] if (u, v) not in back_edges] for u in nids}
        dag_rev = {u: [v for v in rev[u] if (v, u) not in back_edges] for u in nids}

        # Longest-path rank assignment
        rank: dict[str, int] = {}

        def _rank_of(u):
            if u in rank:
                return rank[u]
            preds = dag_rev[u]
            r = 0 if not preds else (1 + max(_rank_of(p) for p in preds))
            rank[u] = r
            return r

        for u in nids:
            _rank_of(u)

        # Align mutual pair members onto the same rank for horizontal redox loops
        for a, b in mutual_pairs:
            shared = min(rank[a], rank[b])
            rank[a] = shared
            rank[b] = shared

        # Respect explicit row hints if provided
        for u in nids:
            if self._nodes[u].row is not None:
                rank[u] = int(round(self._nodes[u].row))

        layers_map: dict[int, list[str]] = {}
        for u in nids:
            layers_map.setdefault(rank[u], []).append(u)
        sorted_ranks = sorted(layers_map)

        # Barycenter ordering (2 passes: top-down then bottom-up)
        pos_idx: dict[str, float] = {}
        for r in sorted_ranks:
            layers_map[r].sort(key=lambda u: (
                self._nodes[u].col if self._nodes[u].col is not None else float(nids.index(u))
            ))
            for idx, u in enumerate(layers_map[r]):
                pos_idx[u] = float(idx)

        for _ in range(2):
            for r in sorted_ranks[1:]:
                def _bc_up(u):
                    if self._nodes[u].col is not None:
                        return self._nodes[u].col
                    ps = [pos_idx[p] for p in dag_rev[u] if p in pos_idx]
                    return sum(ps) / len(ps) if ps else pos_idx[u]

                layers_map[r].sort(key=_bc_up)
                for idx, u in enumerate(layers_map[r]):
                    pos_idx[u] = float(idx)
            for r in reversed(sorted_ranks[:-1]):
                def _bc_dn(u):
                    if self._nodes[u].col is not None:
                        return self._nodes[u].col
                    ch = [pos_idx[c] for c in dag_adj[u] if c in pos_idx]
                    return sum(ch) / len(ch) if ch else pos_idx[u]

                layers_map[r].sort(key=_bc_dn)
                for idx, u in enumerate(layers_map[r]):
                    pos_idx[u] = float(idx)

        # Detect same-rank pairs that need extra span (mutual redox loops or catalyzed horizontal edges)
        sat_edges = {
            self._nodes[nid].sat_target_edge
            for nid in self._node_order
            if self._nodes[nid].is_satellite and self._nodes[nid].sat_target_edge in self._edges
        }
        wide_pairs: set[tuple[str, str]] = set(mutual_pairs)
        sat_on_rank: dict[int, int] = {}
        for eid in self._edge_order:
            e = self._edges[eid]
            if e.src in nid_set and e.dst in nid_set and rank.get(e.src) == rank.get(e.dst):
                if eid in sat_edges:
                    wide_pairs.add(tuple(sorted((e.src, e.dst))))
                    r_k = rank[e.src]
                    sat_on_rank[r_k] = sat_on_rank.get(r_k, 0) + 1

        # Check whether inter-layer edges have catalysis satellites or labels (extra vertical clearance)
        has_edge_labels = any(
            self._edges[eid].label and self._edges[eid].src in nid_set and self._edges[eid].dst in nid_set
            for eid in self._edge_order
        )
        has_cat_on_internal = any(
            eid in sat_edges
            and self._edges[eid].src in nid_set
            and self._edges[eid].dst in nid_set
            for eid in self._edge_order
        )
        base_gap_x = 42.0
        gap_y = 68.0 if (has_edge_labels or has_cat_on_internal) else 52.0

        def _pair_gap(u, v):
            return 128.0 if tuple(sorted((u, v))) in wide_pairs else base_gap_x

        # Compute row widths and positions centered horizontally
        row_widths: dict[int, float] = {}
        row_heights: dict[int, float] = {}
        for r in sorted_ranks:
            row_nodes = layers_map[r]
            dims = [self._effective_box_dims(self._nodes[u]) for u in row_nodes]
            gaps = sum(_pair_gap(row_nodes[i], row_nodes[i + 1]) for i in range(len(row_nodes) - 1))
            row_widths[r] = sum(d[0] for d in dims) + gaps
            row_heights[r] = max(d[1] for d in dims)

        content_w = max(row_widths.values()) if row_widths else 0.0
        target_w = max(content_w, min(avail_w, max(240.0, content_w)))

        top_sat_pad = 64.0 if (sorted_ranks and sat_on_rank.get(sorted_ranks[0], 0) >= 2) else 0.0
        bot_sat_pad = 68.0 if (sorted_ranks and sat_on_rank.get(sorted_ranks[-1], 0) >= 1) else 0.0

        rel_pos: dict[str, tuple[float, float]] = {}
        cur_y = top_sat_pad
        for r in sorted_ranks:
            row_nodes = layers_map[r]
            rw = row_widths[r]
            rh = row_heights[r]
            cur_x = (target_w - rw) / 2.0
            for idx, u in enumerate(row_nodes):
                nw, _ = self._effective_box_dims(self._nodes[u])
                rel_pos[u] = (cur_x + nw / 2.0, cur_y + rh / 2.0)
                cur_x += nw + (_pair_gap(u, row_nodes[idx + 1]) if idx + 1 < len(row_nodes) else 0.0)
            cur_y += rh + gap_y

        content_h = max(0.0, cur_y - gap_y + bot_sat_pad)
        return rel_pos, target_w, content_h

    def _layout_ring_nodes(self, nids, comp_cid, avail_w):
        """Circular metabolic ring layout with reserved outer margin and clean auxiliary node row."""
        if not nids:
            return {}, 0.0, 0.0, (0.0, 0.0)
        nid_set = set(nids)
        has_explicit = any(self._nodes[u].ring_idx is not None for u in nids)
        if has_explicit:
            ordered = sorted(
                [u for u in nids if self._nodes[u].ring_idx is not None],
                key=lambda u: (self._nodes[u].ring_idx, nids.index(u)),
            )
            aux_nodes = [u for u in nids if self._nodes[u].ring_idx is None]
        else:
            nxt_map: dict[str, str] = {}
            for eid in self._edge_order:
                e = self._edges[eid]
                if e.src in nid_set and e.dst in nid_set and e.src != e.dst and e.src not in nxt_map:
                    nxt_map[e.src] = e.dst
            ordered = []
            cur = nids[0]
            while cur and cur not in ordered:
                ordered.append(cur)
                cur = nxt_map.get(cur)
            for u in nids:
                if u not in ordered:
                    ordered.append(u)
            aux_nodes = []

        if not ordered:
            ordered, aux_nodes = list(nids), []

        dims = [self._effective_box_dims(self._nodes[u]) for u in ordered]
        max_w = max(d[0] for d in dims)
        max_h = max(d[1] for d in dims)
        n = len(ordered)

        # Check satellite enzymes targeting edges in this ring
        sat_nodes = [
            self._nodes[nid] for nid in self._node_order
            if self._nodes[nid].is_satellite
            and self._nodes[nid].sat_target_edge in self._edges
            and (
                self._edges[self._nodes[nid].sat_target_edge].src in nid_set
                or self._edges[self._nodes[nid].sat_target_edge].dst in nid_set
            )
        ]
        sat_w = max((self._effective_box_dims(s)[0] for s in sat_nodes), default=0.0)
        sat_h = max((self._effective_box_dims(s)[1] for s in sat_nodes), default=0.0)
        margin_x = (sat_w + 72.0) if sat_nodes else 38.0
        margin_y = (sat_h + 56.0) if sat_nodes else 34.0

        # Never crush adjacent ring nodes below box-clearance circumference
        min_rx = max(148.0, (n * (max_w + 46.0)) / (2.0 * math.pi))
        min_ry = max(122.0, (n * (max_h + 34.0)) / (2.0 * math.pi))
        avail_rx = (avail_w - 2.0 * margin_x - max_w) / 2.0
        rx = max(min_rx, min(min_rx * 1.18, max(min_rx, avail_rx)))
        ry = max(min_ry, min(rx * 0.76, 200.0))

        ring_w = 2.0 * (rx + max_w / 2.0 + margin_x)
        ring_h = 2.0 * (ry + max_h / 2.0 + margin_y)

        # Place non-ring auxiliary nodes (e.g., substrates, allosteric modulators, drugs) cleanly above ring
        aux_pos: dict[str, tuple[float, float]] = {}
        aux_w, aux_h, aux_band = 0.0, 0.0, 0.0
        if aux_nodes:
            aux_pos, aux_w, aux_h = self._layout_grid_nodes(aux_nodes, "row", max(avail_w, ring_w))
            aux_band = aux_h + 36.0

        total_w = max(ring_w, aux_w)
        rcx = total_w / 2.0
        rcy = aux_band + ry + max_h / 2.0 + margin_y
        pts = sk.ring_pts(rcx, rcy, rx, ry, n, start_deg=-90.0)
        rel_pos: dict[str, tuple[float, float]] = {}
        if aux_nodes:
            aux_shift = (total_w - aux_w) / 2.0
            for u, (ax, ay) in aux_pos.items():
                rel_pos[u] = (ax + aux_shift, ay + 6.0)
        for u, pt in zip(ordered, pts):
            rel_pos[u] = (pt[0], pt[1])
        total_h = aux_band + ring_h
        return rel_pos, total_w, total_h, (rcx, rcy)

    def _layout_grid_nodes(self, nids, layout_mode, avail_w):
        if not nids:
            return {}, 0.0, 0.0
        coords: dict[str, tuple[int, int]] = {}
        if layout_mode == "row":
            cur_w, r, c = 0.0, 0, 0
            for u in nids:
                nw, _ = self._effective_box_dims(self._nodes[u])
                if c > 0 and cur_w + nw + 34.0 > avail_w:
                    r += 1
                    c = 0
                    cur_w = 0.0
                coords[u] = (c, r)
                cur_w += nw + 34.0
                c += 1
        elif layout_mode == "col":
            for idx, u in enumerate(nids):
                coords[u] = (0, idx)
        else:
            auto_c = 0
            for u in nids:
                nd = self._nodes[u]
                if nd.col is not None and nd.row is not None:
                    coords[u] = (int(round(nd.col)), int(round(nd.row)))
                else:
                    coords[u] = (auto_c % 3, auto_c // 3)
                    auto_c += 1

        cols = sorted({c for c, _ in coords.values()})
        rows = sorted({r for _, r in coords.values()})
        col_w = {
            c: max(self._effective_box_dims(self._nodes[u])[0] for u, cr in coords.items() if cr[0] == c)
            for c in cols
        }
        row_h = {
            r: max(self._effective_box_dims(self._nodes[u])[1] for u, cr in coords.items() if cr[1] == r)
            for r in rows
        }
        gap_x, gap_y = 42.0, 54.0
        col_x: dict[int, float] = {}
        cx = 0.0
        for c in cols:
            col_x[c] = cx + col_w[c] / 2.0
            cx += col_w[c] + gap_x
        row_y: dict[int, float] = {}
        cy = 0.0
        for r in rows:
            row_y[r] = cy + row_h[r] / 2.0
            cy += row_h[r] + gap_y

        rel_pos = {u: (col_x[c], row_y[r]) for u, (c, r) in coords.items()}
        return rel_pos, max(0.0, cx - gap_x), max(0.0, cy - gap_y)

    def _solve_compartment_intrinsic(self, cid, avail_w):
        """Bottom-up solver returning relative positions for nodes, DNA, and child organelles."""
        comp = self._comps[cid]
        pad_x = 28.0 if comp.kind in ("mito", "nucleus", "cell") else 24.0
        top_pad = 38.0 if comp.kind in ("nucleus", "cell") else (34.0 if comp.label else 18.0)
        if comp.kind == "mito":
            top_pad = 34.0  # room for inner cristae; title sits above outer border
        bot_pad = 32.0 if comp.kind == "mito" else 24.0
        inner_avail = max(200.0, avail_w - 2.0 * pad_x)

        direct_nodes = [
            nid for nid in self._node_order
            if self._nodes[nid].comp == cid
            and not self._nodes[nid].is_dna
            and not self._nodes[nid].is_satellite
            and not self._nodes[nid].membrane
        ]
        dna_nodes = [
            nid for nid in self._node_order
            if self._nodes[nid].comp == cid and self._nodes[nid].is_dna
        ]
        child_comps = [
            ccid for ccid in self._comp_order if self._comps[ccid].parent == cid
        ]

        if comp.layout == "ring":
            rel_nodes, nodes_w, nodes_h, ring_ctr = self._layout_ring_nodes(direct_nodes, cid, inner_avail)
        elif comp.layout in ("grid", "row", "col"):
            rel_nodes, nodes_w, nodes_h = self._layout_grid_nodes(direct_nodes, comp.layout, inner_avail)
            ring_ctr = None
        else:
            rel_nodes, nodes_w, nodes_h = self._layout_flow_nodes(direct_nodes, inner_avail)
            ring_ctr = None

        # Solve child organelles bottom-up
        child_layouts = {}
        child_avail = (
            max(220.0, (inner_avail - 24.0 * (len(child_comps) - 1)) / max(1, len(child_comps)))
            if len(child_comps) >= 2 else inner_avail
        )
        for ccid in child_comps:
            child_layouts[ccid] = self._solve_compartment_intrinsic(ccid, child_avail)

        # Pack child organelles side-by-side if they fit, otherwise stack
        child_offsets: dict[str, tuple[float, float]] = {}
        children_w = 0.0
        children_h = 0.0
        if child_comps:
            gap_c = 24.0
            ordered_children = sorted(
                child_comps,
                key=lambda c: (
                    0 if self._comps[c].side == "left" else (2 if self._comps[c].side == "right" else 1),
                    child_comps.index(c),
                ),
            )
            sum_cw = sum(child_layouts[c]["w"] for c in ordered_children) + gap_c * (len(ordered_children) - 1)
            extra_top = max(
                (22.0 if self._comps[c].kind in ("mito", "golgi", "er") else 4.0)
                for c in ordered_children
            )
            if sum_cw <= inner_avail * 1.08:
                cx = 0.0
                max_ch = max(child_layouts[c]["h"] for c in ordered_children)
                for c in ordered_children:
                    c_extra = 22.0 if self._comps[c].kind in ("mito", "golgi", "er") else 4.0
                    child_offsets[c] = (cx, c_extra)
                    cx += child_layouts[c]["w"] + gap_c
                children_w = sum_cw
                children_h = max_ch + extra_top
            else:
                cy = 0.0
                for c in ordered_children:
                    c_extra = 22.0 if self._comps[c].kind in ("mito", "golgi", "er") else 4.0
                    child_offsets[c] = (0.0, cy + c_extra)
                    cy += c_extra + child_layouts[c]["h"] + 22.0
                    children_w = max(children_w, child_layouts[c]["w"])
                children_h = max(0.0, cy - 22.0)

        # Place DNA loci cleanly below direct nodes (never touching walls!)
        dna_rel: dict[str, tuple[float, float]] = {}
        dna_w_tot = 0.0
        dna_h_tot = 0.0
        if dna_nodes:
            dna_gap = 28.0
            dna_w_tot = sum(self._nodes[d].w for d in dna_nodes) + dna_gap * (len(dna_nodes) - 1)
            dna_h_tot = 52.0
            dna_y = (nodes_h + 64.0) if nodes_h > 0 else 36.0
            cur_dx = 0.0
            for did in dna_nodes:
                dn = self._nodes[did]
                if dn.near and dn.near in rel_nodes:
                    dna_rel[did] = (rel_nodes[dn.near][0], dna_y)
                else:
                    dna_rel[did] = (cur_dx + dn.w / 2.0, dna_y)
                cur_dx += dn.w + dna_gap

        # Assemble total inner width & height
        inner_w = max(
            nodes_w,
            children_w,
            dna_w_tot,
            sk._text_w(comp.label, 11.2) + 40.0 if comp.label else 140.0,
            180.0,
        )
        # Center direct nodes, DNA, and children horizontally inside inner_w
        nodes_shift_x = pad_x + (inner_w - nodes_w) / 2.0
        nodes_shift_y = top_pad
        placed_nodes: dict[str, tuple[float, float]] = {}
        for nid, (nx, ny) in rel_nodes.items():
            nd = self._nodes[nid]
            placed_nodes[nid] = (nx + nodes_shift_x + nd.dx, ny + nodes_shift_y + nd.dy)

        if ring_ctr is not None:
            ring_ctr = (ring_ctr[0] + nodes_shift_x, ring_ctr[1] + nodes_shift_y)

        cur_bottom = top_pad + nodes_h
        if dna_nodes:
            dna_shift_x = pad_x + (inner_w - dna_w_tot) / 2.0
            for did, (dx_p, dy_p) in dna_rel.items():
                dn = self._nodes[did]
                if dn.near and dn.near in placed_nodes:
                    cx_d = placed_nodes[dn.near][0]
                else:
                    cx_d = dx_p + dna_shift_x
                cx_d = max(pad_x + dn.w / 2.0 + 6.0, min(pad_x + inner_w - dn.w / 2.0 - 6.0, cx_d))
                placed_nodes[did] = (cx_d + dn.dx, top_pad + dy_p + dn.dy)
            cur_bottom = max(cur_bottom, top_pad + (nodes_h + 64.0 if nodes_h > 0 else 36.0) + 18.0)

        placed_children: dict[str, tuple[float, float, dict]] = {}
        if child_comps:
            child_top = cur_bottom + (30.0 if (direct_nodes or dna_nodes) else 4.0)
            child_shift_x = pad_x + (inner_w - children_w) / 2.0
            for c in child_comps:
                ox, oy = child_offsets[c]
                placed_children[c] = (child_shift_x + ox, child_top + oy, child_layouts[c])
            cur_bottom = child_top + children_h

        # Account for compartment notes
        comp_notes = [n for n in self._notes if n.comp == cid]
        notes_h = 0.0
        if comp_notes:
            for nt in comp_notes:
                lines = _wrap_text_lines(nt.text, inner_w - 8.0, fs=9.5)
                notes_h += (15.0 if nt.title else 0.0) + len(lines) * 13.5 + 10.0
            cur_bottom += notes_h + 8.0

        total_w = round(inner_w + 2.0 * pad_x, 1)
        total_h = round(max(cur_bottom + bot_pad, 84.0), 1)
        return {
            "w": total_w,
            "h": total_h,
            "nodes": placed_nodes,
            "children": placed_children,
            "ring_center": ring_ctr,
        }

    def _apply_comp_layout(self, cid, origin_x, origin_y, layout_info, stretch_w=None):
        """Stamp global coordinates onto a compartment, its nodes, and nested organelles."""
        comp = self._comps[cid]
        final_w = max(layout_info["w"], float(stretch_w)) if stretch_w else layout_info["w"]
        extra_x = (final_w - layout_info["w"]) / 2.0
        comp.x = round(origin_x, 1)
        comp.y = round(origin_y, 1)
        comp.w = round(final_w, 1)
        comp.h = round(layout_info["h"], 1)
        if layout_info["ring_center"] is not None:
            comp.ring_center = (
                round(origin_x + extra_x + layout_info["ring_center"][0], 1),
                round(origin_y + layout_info["ring_center"][1], 1),
            )
        for nid, (rx, ry) in layout_info["nodes"].items():
            self._nodes[nid].cx = round(origin_x + extra_x + rx, 1)
            self._nodes[nid].cy = round(origin_y + ry, 1)
        for ccid, (cx, cy, clayout) in layout_info["children"].items():
            self._apply_comp_layout(ccid, origin_x + extra_x + cx, origin_y + cy, clayout)

    def _translate_subtree(self, cid, dx, dy):
        comp = self._comps[cid]
        comp.x = round(comp.x + dx, 1)
        comp.y = round(comp.y + dy, 1)
        if comp.ring_center is not None:
            comp.ring_center = (round(comp.ring_center[0] + dx, 1), round(comp.ring_center[1] + dy, 1))
        for nid in self._node_order:
            nd = self._nodes[nid]
            if nd.comp == cid:
                nd.cx = round(nd.cx + dx, 1)
                nd.cy = round(nd.cy + dy, 1)
        for ccid in self._comp_order:
            if self._comps[ccid].parent == cid:
                self._translate_subtree(ccid, dx, dy)

    def _mount_membrane_nodes(self, pid):
        """Place receptors and transporters perpendicular on membrane midlines without overlap."""
        for mid in self._memb_order:
            memb = self._membranes[mid]
            if memb.panel != pid:
                continue
            m_nodes = [
                self._nodes[nid] for nid in self._node_order
                if self._nodes[nid].membrane == mid
            ]
            if not m_nodes:
                continue

            is_h = memb.orient == "h"
            axis_start = (memb.x + 56.0) if is_h else (memb.y + 52.0)
            axis_end = (memb.x + memb.length - 56.0) if is_h else (memb.y + memb.length - 52.0)
            mid_ortho = (memb.y + memb.thick / 2.0) if is_h else (memb.x + memb.thick / 2.0)

            # Determine preferred coordinate along membrane from connected neighbors or fractional col hint
            targets: list[tuple[float, float, _NodeSpec]] = []
            for idx, nd in enumerate(m_nodes):
                is_frac_col = nd.col is not None and 0.0 < nd.col < 1.0
                if is_frac_col:
                    frac = max(0.08, min(0.92, nd.col))
                    pref = axis_start + frac * max(10.0, axis_end - axis_start)
                else:
                    nbr_coords = []
                    for eid in self._edge_order:
                        e = self._edges[eid]
                        other_id = e.dst if e.src == nd.eid else (e.src if e.dst == nd.eid else None)
                        if other_id and other_id in self._nodes and not self._nodes[other_id].membrane and not self._nodes[other_id].is_satellite:
                            other = self._nodes[other_id]
                            nbr_coords.append(other.cx if is_h else other.cy)
                    if nbr_coords:
                        pref = sum(nbr_coords) / len(nbr_coords)
                    else:
                        pref = axis_start + (idx + 1.0) / (len(m_nodes) + 1.0) * max(10.0, axis_end - axis_start)
                order_key = nd.col if nd.col is not None else float(idx)
                targets.append((max(axis_start, min(axis_end, pref)), order_key, nd))

            # Deterministic 1D non-overlap spreading along membrane axis
            targets.sort(key=lambda item: (item[0], item[1]))
            positions = [t[0] for t in targets]
            widths = [
                (self._effective_box_dims(t[2])[0] if is_h else self._effective_box_dims(t[2])[1]) + 46.0
                for t in targets
            ]
            for _ in range(10):
                for i in range(len(positions) - 1):
                    min_sep = (widths[i] + widths[i + 1]) / 2.0
                    if positions[i + 1] - positions[i] < min_sep:
                        mid_p = (positions[i] + positions[i + 1]) / 2.0
                        positions[i] = mid_p - min_sep / 2.0
                        positions[i + 1] = mid_p + min_sep / 2.0
                for i in range(len(positions)):
                    positions[i] = max(axis_start, min(axis_end, positions[i]))

            for pos, (_, _, nd) in zip(positions, targets):
                if is_h:
                    nd.cx = round(pos + nd.dx, 1)
                    nd.cy = round(mid_ortho + nd.dy, 1)
                else:
                    nd.cx = round(mid_ortho + nd.dx, 1)
                    nd.cy = round(pos + nd.dy, 1)

    def _ordered_vert_comps(self, pid, top_comps):
        """Order side-by-side compartments so vertical-membrane pairs sit adjacent."""
        vert_membs = [
            m for m in self._membranes.values()
            if m.panel == pid and m.orient == "v" and m.between is not None
        ]
        if not vert_membs or len(top_comps) <= 2:
            return list(top_comps), vert_membs
        # Chain compartments linked by vertical membranes left-to-right
        top_set = set(top_comps)
        adj: dict[str, list[str]] = {c: [] for c in top_comps}
        for m in vert_membs:
            a, b = m.between
            if a in top_set and b in top_set:
                adj[a].append(b)
                adj[b].append(a)
        ordered: list[str] = []
        starts = [c for c in top_comps if len(adj[c]) == 1] or [c for c in top_comps if adj[c]]
        for st in starts:
            if st in ordered:
                continue
            cur = st
            while cur and cur not in ordered:
                ordered.append(cur)
                nxts = [nb for nb in adj[cur] if nb not in ordered]
                cur = nxts[0] if nxts else None
        for c in top_comps:
            if c not in ordered:
                ordered.append(c)
        return ordered, vert_membs

    def _estimate_pathway_panel_min_w(self, panel: _PanelSpec, hint_w: float) -> float:
        """Estimate minimum width needed so no compartment ever overflows panel borders."""
        pid = panel.pid
        top_comps = [
            cid for cid in self._comp_order
            if self._comps[cid].panel == pid and not self._comps[cid].parent
        ]
        if not top_comps:
            return 260.0
        pad_in = 14.0
        comp_avail_w = max(240.0, hint_w - 2.0 * pad_in)
        ordered, vert_membs = self._ordered_vert_comps(pid, top_comps)
        if vert_membs and len(ordered) >= 2:
            n_m = len(vert_membs)
            n_g = max(0, len(ordered) - 1 - n_m)
            col_hint = max(180.0, (comp_avail_w - n_m * 64.0 - n_g * 22.0) / len(ordered))
            ws = [self._solve_compartment_intrinsic(cid, col_hint)["w"] for cid in ordered]
            return round(sum(ws) + n_m * 64.0 + n_g * 22.0 + 2.0 * pad_in, 1)
        max_cw = max(self._solve_compartment_intrinsic(cid, comp_avail_w)["w"] for cid in top_comps)
        return round(max_cw + 2.0 * pad_in, 1)

    def _solve_pathway_panel(self, panel: _PanelSpec, inner_w: float):
        """Solve all compartments, membranes, and mounted TM nodes inside a pathway panel."""
        pid = panel.pid
        top_comps = [
            cid for cid in self._comp_order
            if self._comps[cid].panel == pid and not self._comps[cid].parent
        ]
        if not top_comps:
            return 140.0

        header_h = 46.0 if (panel.title and panel.subtitle) else (36.0 if (panel.title or panel.letter) else 14.0)
        pad_in = 14.0
        comp_avail_w = max(240.0, inner_w - 2.0 * pad_in)
        ordered, vert_membs = self._ordered_vert_comps(pid, top_comps)

        if vert_membs and len(ordered) >= 2:
            # Generalized k-compartment side-by-side layout with vertical membranes (k >= 2)
            memb_by_pair: dict[tuple[str, str], _MembraneSpec] = {}
            for m in vert_membs:
                a, b = m.between
                memb_by_pair[(a, b)] = m
                memb_by_pair[(b, a)] = m
            n_m = sum(1 for i in range(len(ordered) - 1) if (ordered[i], ordered[i + 1]) in memb_by_pair)
            n_g = max(0, len(ordered) - 1 - n_m)
            col_hint = max(180.0, (comp_avail_w - n_m * 64.0 - n_g * 22.0) / len(ordered))
            lay_list = [self._solve_compartment_intrinsic(cid, col_hint) for cid in ordered]
            shared_h = max(max(l["h"] for l in lay_list), 160.0)
            for l in lay_list:
                l["h"] = shared_h
            raw_sum = sum(l["w"] for l in lay_list) + n_m * 64.0 + n_g * 22.0
            extra_each = max(0.0, (comp_avail_w - raw_sum) / len(ordered))
            y0 = panel.y + header_h + 6.0
            cx = panel.x + pad_in
            for idx, (cid, lay) in enumerate(zip(ordered, lay_list)):
                cw = lay["w"] + extra_each
                self._apply_comp_layout(cid, cx, y0, lay, stretch_w=cw)
                cx += cw
                if idx + 1 < len(ordered):
                    pair = (cid, ordered[idx + 1])
                    if pair in memb_by_pair:
                        memb = memb_by_pair[pair]
                        memb.x = round(cx + 22.0, 1)
                        memb.y = round(y0, 1)
                        memb.length = round(shared_h, 1)
                        memb.thick = 20.0
                        cx += 22.0 + memb.thick + 22.0
                    else:
                        cx += 22.0
            self._mount_membrane_nodes(pid)
            return header_h + shared_h + 22.0

        # Standard vertical stack of compartments with horizontal bilayers between them
        cur_y = panel.y + header_h + 6.0
        layouts = {cid: self._solve_compartment_intrinsic(cid, comp_avail_w) for cid in top_comps}
        stack_w = max(comp_avail_w, max(l["w"] for l in layouts.values()))

        for idx, cid in enumerate(top_comps):
            comp = self._comps[cid]
            if comp.kind in ("mito", "golgi", "er") and idx > 0:
                cur_y += 18.0
            self._apply_comp_layout(cid, panel.x + pad_in, cur_y, layouts[cid], stretch_w=stack_w)
            cur_y += layouts[cid]["h"]

            if idx + 1 < len(top_comps):
                nxt = top_comps[idx + 1]
                memb = next(
                    (
                        m for m in self._membranes.values()
                        if m.panel == pid and m.between in ((cid, nxt), (nxt, cid))
                    ),
                    None,
                )
                if memb is not None:
                    # Tighter dock beside closed mito double-envelope; generous 24px elsewhere
                    is_mito_adj = (comp.kind == "mito" or self._comps[nxt].kind == "mito")
                    mgap = 12.0 if is_mito_adj else 24.0
                    memb.x = round(panel.x + pad_in, 1)
                    memb.y = round(cur_y + mgap, 1)
                    memb.length = round(stack_w, 1)
                    memb.thick = 20.0
                    cur_y += mgap + memb.thick + mgap
                else:
                    cur_y += 22.0

        self._mount_membrane_nodes(pid)
        return (cur_y - panel.y) + 16.0

    def _build_boxes_dict(self):
        boxes: dict[str, tuple[float, float, float, float]] = {}
        shapes: dict[str, str] = {}
        for nid in self._node_order:
            nd = self._nodes[nid]
            bw, bh = self._effective_box_dims(nd)
            boxes[nid] = (nd.cx, nd.cy, bw, bh)
            if nd.kind in ("metabolite", "ion", "cytokine", "ligand"):
                shapes[nid] = "rect"
            else:
                shapes[nid] = "rect"
        return boxes, shapes

    def _resolve_parallel_curves(self):
        """Automatically assign opposing curves to parallel or reciprocal edges."""
        groups: dict[tuple[str, str], list[_EdgeSpec]] = {}
        for eid in self._edge_order:
            e = self._edges[eid]
            if e.dst in self._edges:
                continue
            key = tuple(sorted((e.src, e.dst)))
            groups.setdefault(key, []).append(e)

        auto_curves: dict[str, float | None] = {}
        for _, elist in groups.items():
            if len(elist) == 1:
                e = elist[0]
                if e.curve is not None:
                    auto_curves[e.eid] = e.curve
                else:
                    # Gentle outward arc for adjacent nodes inside a ring compartment
                    s_nd = self._nodes.get(e.src)
                    d_nd = self._nodes.get(e.dst)
                    if (
                        s_nd and d_nd and s_nd.comp and s_nd.comp == d_nd.comp
                        and self._comps[s_nd.comp].layout == "ring"
                        and self._comps[s_nd.comp].ring_center is not None
                    ):
                        rcx, rcy = self._comps[s_nd.comp].ring_center
                        dx, dy = d_nd.cx - s_nd.cx, d_nd.cy - s_nd.cy
                        mx, my = (s_nd.cx + d_nd.cx) / 2.0, (s_nd.cy + d_nd.cy) / 2.0
                        # Normal (-dy, dx) dot outward (mx-rcx, my-rcy)
                        dot = (-dy) * (mx - rcx) + dx * (my - rcy)
                        auto_curves[e.eid] = 22.0 if dot >= 0 else -22.0
                    else:
                        auto_curves[e.eid] = None
            else:
                n = len(elist)
                for idx, e in enumerate(elist):
                    if e.curve is not None:
                        auto_curves[e.eid] = e.curve
                        continue
                    s_nd = self._nodes.get(e.src)
                    d_nd = self._nodes.get(e.dst)
                    if n == 2:
                        # Ensure opposing physical bulge even when directions are reversed (A->B and B->A)
                        same_dir = (elist[0].src == elist[1].src)
                        if idx == 0:
                            auto_curves[e.eid] = 36.0
                        else:
                            auto_curves[e.eid] = -36.0 if same_dir else 36.0
                    else:
                        spread = (idx - (n - 1) / 2.0) * 34.0
                        if s_nd and d_nd and e.src > e.dst:
                            spread = -spread
                        auto_curves[e.eid] = spread if abs(spread) > 1e-3 else 0.0
        return auto_curves

    def _place_catalysis_satellites(self, primary_geoms: dict[str, sk.EdgeGeom]):
        """Position catalysis enzyme satellites cleanly beside target reaction midpoints."""
        rxn_cat_normal: dict[str, tuple[float, float]] = {}
        placed_sats: list[tuple[float, float, float, float]] = []

        # Existing obstacle boxes for collision scoring
        static_boxes: list[tuple[float, float, float, float]] = []
        for nid in self._node_order:
            nd = self._nodes[nid]
            if nd.is_satellite:
                continue
            bw, bh = self._effective_box_dims(nd)
            static_boxes.append((nd.cx - bw / 2.0 - 6.0, nd.cy - bh / 2.0 - 6.0, bw + 12.0, bh + 12.0))
        for memb in self._membranes.values():
            if memb.orient == "h":
                static_boxes.append((memb.x, memb.y - 6.0, memb.length, memb.thick + 12.0))
            else:
                static_boxes.append((memb.x - 6.0, memb.y, memb.thick + 12.0, memb.length))

        # Group satellites by target reaction edge
        sats_by_rxn: dict[str, list[_NodeSpec]] = {}
        for nid in self._node_order:
            nd = self._nodes[nid]
            if nd.is_satellite and nd.sat_target_edge in primary_geoms:
                sats_by_rxn.setdefault(nd.sat_target_edge, []).append(nd)

        for rxn_id, sat_list in sats_by_rxn.items():
            geom = primary_geoms[rxn_id]
            dx, dy = geom.ex - geom.sx, geom.ey - geom.sy
            elen = math.hypot(dx, dy) or 1.0
            tx, ty = dx / elen, dy / elen
            n1 = (-ty, tx)
            n2 = (ty, -tx)

            # Check if reaction belongs to a ring compartment or is a curved parallel arc
            rxn_edge = self._edges[rxn_id]
            src_nd = self._nodes.get(rxn_edge.src)
            dst_nd = self._nodes.get(rxn_edge.dst)
            ring_ctr = None
            if src_nd and src_nd.comp and self._comps[src_nd.comp].layout == "ring":
                ring_ctr = self._comps[src_nd.comp].ring_center
            chord_ctr = None
            if "Q" in geom.d and src_nd and dst_nd:
                chord_ctr = ((src_nd.cx + dst_nd.cx) / 2.0, (src_nd.cy + dst_nd.cy) / 2.0)

            for s_idx, sat in enumerate(sat_list):
                sw, sh = self._effective_box_dims(sat)
                tang_shift = (s_idx - (len(sat_list) - 1) / 2.0) * (sw + 14.0) if len(sat_list) > 1 else 0.0
                # Include child organelle boxes that do not own this satellite so enzymes never clip organelles
                org_boxes = [
                    (
                        c.x - 6.0,
                        c.y - (22.0 if c.kind in ("mito", "golgi", "er") else 6.0),
                        c.w + 12.0,
                        c.h + (28.0 if c.kind in ("mito", "golgi", "er") else 12.0),
                    )
                    for c in self._comps.values()
                    if c.parent is not None and c.cid != sat.comp
                ]
                best_choice = None
                for nx, ny in (n1, n2):
                    base_off = max(56.0, abs(nx) * (sw / 2.0 + 26.0) + abs(ny) * (sh / 2.0 + 24.0))
                    for extra_off in (0.0, 14.0, 32.0, 52.0):
                        for t_extra in (0.0, 44.0, -44.0):
                            offset = base_off + extra_off
                            cand_x = geom.mx + nx * offset + tx * (tang_shift + t_extra) + sat.dx
                            cand_y = geom.my + ny * offset + ty * (tang_shift + t_extra) + sat.dy
                            bx, by = cand_x - sw / 2.0, cand_y - sh / 2.0
                            score = extra_off * 0.5 + abs(t_extra) * 0.35
                            for ox, oy, ow, oh in static_boxes + org_boxes + placed_sats:
                                score += _rect_overlap_area(bx - 4.0, by - 4.0, sw + 8.0, sh + 8.0, ox, oy, ow, oh) * 12.0
                            # Prefer staying inside satellite's compartment if assigned
                            if sat.comp and sat.comp in self._comps:
                                cp = self._comps[sat.comp]
                                if bx < cp.x + 8.0:
                                    score += (cp.x + 8.0 - bx) * 40.0
                                if bx + sw > cp.x + cp.w - 8.0:
                                    score += (bx + sw - (cp.x + cp.w - 8.0)) * 40.0
                                if by < cp.y + 24.0:
                                    score += (cp.y + 24.0 - by) * 40.0
                                if by + sh > cp.y + cp.h - 8.0:
                                    score += (by + sh - (cp.y + cp.h - 8.0)) * 40.0
                            if ring_ctr is not None:
                                out_vx, out_vy = geom.mx - ring_ctr[0], geom.my - ring_ctr[1]
                                if nx * out_vx + ny * out_vy < 0:
                                    score += 2500.0
                            elif chord_ctr is not None:
                                out_vx, out_vy = geom.mx - chord_ctr[0], geom.my - chord_ctr[1]
                                if nx * out_vx + ny * out_vy < -1.0:
                                    score += 1800.0
                            if best_choice is None or score < best_choice[0]:
                                best_choice = (score, cand_x, cand_y, (nx, ny))

                _, fx, fy, chosen_n = best_choice
                sat.cx = round(fx, 1)
                sat.cy = round(fy, 1)
                placed_sats.append((fx - sw / 2.0, fy - sh / 2.0, sw, sh))
                rxn_cat_normal[rxn_id] = chosen_n

        return rxn_cat_normal

    def _expand_comps_for_satellites(self, panel: _PanelSpec):
        """Ensure every placed catalysis satellite stays neatly enclosed inside its compartment."""
        for nid in self._node_order:
            nd = self._nodes[nid]
            if not nd.is_satellite or not nd.comp or nd.comp not in self._comps:
                continue
            comp = self._comps[nd.comp]
            if comp.panel != panel.pid:
                continue
            sw, sh = self._effective_box_dims(nd)
            pad_c = 16.0
            min_x = panel.x + 14.0
            max_x = panel.x + panel.w - 14.0
            if nd.cx - sw / 2.0 < comp.x + pad_c:
                shift = (comp.x + pad_c) - (nd.cx - sw / 2.0)
                if comp.x - shift >= min_x:
                    comp.w = round(comp.w + shift, 1)
                    comp.x = round(comp.x - shift, 1)
                else:
                    nd.cx = round(comp.x + pad_c + sw / 2.0, 1)
            if nd.cx + sw / 2.0 > comp.x + comp.w - pad_c:
                shift = (nd.cx + sw / 2.0) - (comp.x + comp.w - pad_c)
                if comp.x + comp.w + shift <= max_x:
                    comp.w = round(comp.w + shift, 1)
                else:
                    nd.cx = round(comp.x + comp.w - pad_c - sw / 2.0, 1)
            if nd.cy - sh / 2.0 < comp.y + 26.0:
                nd.cy = round(comp.y + 26.0 + sh / 2.0, 1)
            if nd.cy + sh / 2.0 > comp.y + comp.h - pad_c:
                extra_h = (nd.cy + sh / 2.0) - (comp.y + comp.h - pad_c)
                comp.h = round(comp.h + extra_h, 1)

    def _place_non_overlapping_label(
        self, lx0, ly0, ew, eh, tx, ty, obstacles, placed_labels, canvas_w, min_y, max_y,
        prefer_off_shaft=False,
    ):
        """Find a clean collision-free position for a haloed edge or cofactor label."""
        nx, ny = -ty, tx
        off1 = max(14.0, eh / 2.0 + 7.0)
        cands = [
            (nx * off1, ny * off1),
            (-nx * off1, -ny * off1),
            (nx * 24.0, ny * 24.0),
            (-nx * 24.0, -ny * 24.0),
            (tx * 16.0 + nx * 18.0, ty * 16.0 + ny * 18.0),
            (-tx * 16.0 + nx * 18.0, -ty * 16.0 + ny * 18.0),
            (tx * 16.0 - nx * 18.0, ty * 16.0 - ny * 18.0),
            (-tx * 16.0 - nx * 18.0, -ty * 16.0 - ny * 18.0),
            (nx * 34.0, ny * 34.0),
            (-nx * 34.0, -ny * 34.0),
            (0.0, -22.0),
            (0.0, 22.0),
            (26.0, 0.0),
            (-26.0, 0.0),
            (32.0, -20.0),
            (-32.0, -20.0),
            (32.0, 20.0),
            (-32.0, 20.0),
        ]
        if prefer_off_shaft:
            cands.append((0.0, 0.0))
        else:
            cands.insert(0, (0.0, 0.0))

        min_x = self.pad + ew / 2.0 + 4.0
        max_x = max(min_x, canvas_w - self.pad - ew / 2.0 - 4.0)
        lo_y = min_y + eh / 2.0 + 2.0
        hi_y = max(lo_y, max_y - eh / 2.0 - 2.0)

        best = None
        for dx, dy in cands:
            cx = max(min_x, min(max_x, lx0 + dx))
            cy = max(lo_y, min(hi_y, ly0 + dy))
            bx, by = cx - ew / 2.0, cy - eh / 2.0
            ov = 0.0
            for ox, oy, ow, oh in obstacles:
                ov += _rect_overlap_area(bx, by, ew, eh, ox, oy, ow, oh) * 20.0
            for px, py, pw, ph in placed_labels:
                ov += _rect_overlap_area(bx - 2.0, by - 2.0, ew + 4.0, eh + 4.0, px, py, pw, ph) * 25.0
            shaft_pen = 18.0 if (prefer_off_shaft and dx == 0.0 and dy == 0.0) else 0.0
            cost = ov + shaft_pen + 0.08 * math.hypot(cx - lx0, cy - ly0)
            if ov == 0.0 and not prefer_off_shaft and dx == 0.0 and dy == 0.0:
                best = (0.0, cx, cy)
                break
            if best is None or cost < best[0]:
                best = (cost, cx, cy)
        _, fx, fy = best
        placed_labels.append((fx - ew / 2.0, fy - eh / 2.0, ew, eh))
        return round(fx, 1), round(fy, 1)

    def _render_compartment(self, comp: _CompSpec, nuc_label_pos="tl"):
        fill = _COMP_FILL.get(comp.kind, "#F8FAFC")
        stroke = _COMP_STROKE.get(comp.kind, "#CBD5E1")
        has_explicit_memb = any(
            m.between and comp.cid in m.between for m in self._membranes.values()
        )
        if comp.kind == "mito" and not has_explicit_memb:
            base = sk.mito(comp.x, comp.y, comp.w, comp.h, cid=comp.cid, label=comp.label, sr=comp.sr)
        elif comp.kind == "mito" and has_explicit_memb:
            base = sk.comp_box(
                comp.cid, comp.x, comp.y, comp.w, comp.h, label=comp.label,
                kind="mito", fill="url(#grad-mito)", stroke="#B97B7B", rx=14, sr=comp.sr,
            )
        elif comp.kind == "nucleus":
            base = sk.nucleus(
                comp.x, comp.y, comp.w, comp.h, cid=comp.cid, label=comp.label,
                sr=comp.sr, label_pos=nuc_label_pos,
            )
        elif comp.kind == "golgi":
            base = sk.golgi(comp.x, comp.y, comp.w, comp.h, cid=comp.cid, label=comp.label, sr=comp.sr)
        elif comp.kind == "er":
            base = sk.er_mesh(comp.x, comp.y, comp.w, comp.h, cid=comp.cid, label=comp.label, sr=comp.sr)
        elif comp.kind == "cell":
            base = sk.cell_frame(comp.cid, comp.x, comp.y, comp.w, comp.h, label=comp.label, fill=fill, stroke=stroke, sr=comp.sr)
        else:
            base = sk.comp_box(comp.cid, comp.x, comp.y, comp.w, comp.h, label=comp.label, kind=comp.kind, fill=fill, stroke=stroke, sr=comp.sr)

        # Render any notes attached to this compartment
        comp_notes = [n for n in self._notes if n.comp == comp.cid]
        if not comp_notes:
            return base
        note_parts = []
        ny = comp.y + comp.h - 14.0
        for nt in reversed(comp_notes):
            lines = _wrap_text_lines(nt.text, comp.w - 36.0, fs=9.5)
            ny -= len(lines) * 13.5
            for idx, ln in enumerate(lines):
                note_parts.append(sk._txt(comp.x + 18.0, ny + idx * 13.5, sk.fmt_chem(ln, 9.5), 9.5, nt.color, anchor="start"))
            if nt.title:
                ny -= 15.0
                note_parts.append(sk._txt(comp.x + 18.0, ny, sk.fmt_chem(nt.title, 9.8), 9.8, "#0F172A", anchor="start", weight=700))
        return base + "".join(note_parts)

    def _render_notes_block(self, notes: list[_NoteSpec], x: float, y: float, max_w: float):
        parts = []
        cur_y = float(y)
        for nt in notes:
            if nt.title:
                parts.append(sk._txt(x, cur_y + 11.0, sk.fmt_chem(nt.title, 10.2), 10.2, "#0F172A", anchor="start", weight=700))
                cur_y += 16.0
            for ln in _wrap_text_lines(nt.text, max_w, fs=9.8):
                parts.append(sk._txt(x, cur_y + 10.0, sk.fmt_chem(ln, 9.8), 9.8, nt.color, anchor="start"))
                cur_y += 14.2
            cur_y += 6.0
        return "".join(parts), max(0.0, round(cur_y - y, 1))

    def to_svg(self):
        """Solve topology, geometry, labels, and synced legend, returning standalone SVG."""
        self._prepare_topology()
        eff_lang = self._effective_lang()

        # Detect quantitative channel & vlim
        fc_values = []
        for nd in self._nodes.values():
            if nd.log2fc is not None and not nd.is_na and not isinstance(nd.log2fc, bool):
                try:
                    fv = abs(float(str(nd.log2fc).strip().replace("\u2212", "-")))
                    if math.isfinite(fv):
                        fc_values.append(fv)
                except (TypeError, ValueError):
                    pass
        has_quant = bool(fc_values)
        qual_tint = not has_quant
        if has_quant:
            eff_vlim = float(self.vlim) if self.vlim is not None else max(1.0, math.ceil(max(fc_values) * 2.0) / 2.0)
        else:
            eff_vlim = float(self.vlim) if self.vlim is not None else 3.5

        # Canvas width (targeting 1280..1520px when max_w allows)
        canvas_w = max(1280.0, min(1520.0, self.max_w)) if self.max_w >= 1280.0 else self.max_w
        panel_gap = 18.0
        usable_w = canvas_w - 2.0 * self.pad

        # Header height
        header_h = 0.0
        if self.title:
            header_h = 62.0 if self.subtitle else 42.0

        # Group panels by row
        rows_map: dict[int, list[_PanelSpec]] = {}
        for pid in self._panel_order:
            p = self._panels[pid]
            rows_map.setdefault(p.row, []).append(p)
        sorted_rows = sorted(rows_map)

        # Pre-compute minimum required pathway panel widths so no compartment ever overflows its panel frame
        req_panel_w: dict[str, float] = {}
        max_needed_canvas_w = canvas_w
        for r_idx in sorted_rows:
            row_panels = rows_map[r_idx]
            tot_weight = sum(p.weight for p in row_panels) or 1.0
            init_avail = usable_w - panel_gap * max(0, len(row_panels) - 1)
            row_req_sum = 0.0
            for p in row_panels:
                init_w = init_avail * (p.weight / tot_weight)
                if p.kind == "pathway":
                    rw = self._estimate_pathway_panel_min_w(p, init_w)
                    req_panel_w[p.pid] = rw
                    row_req_sum += max(rw, min(init_w, rw))
                else:
                    min_other = (480.0 if p.kind == "chart" else 360.0) if len(row_panels) > 1 else init_w
                    req_panel_w[p.pid] = min_other
                    row_req_sum += max(min_other, init_w * 0.72)
            need_cw = row_req_sum + panel_gap * max(0, len(row_panels) - 1) + 2.0 * self.pad
            max_needed_canvas_w = max(max_needed_canvas_w, need_cw)

        if max_needed_canvas_w > canvas_w:
            canvas_w = round(min(1760.0, max_needed_canvas_w), 1)
            usable_w = canvas_w - 2.0 * self.pad

        # Solve panel rows top-down (deferring legend panel height until body is rendered)
        cur_y = self.pad + header_h
        legend_panels: list[_PanelSpec] = []

        for r_idx in sorted_rows:
            row_panels = rows_map[r_idx]
            tot_weight = sum(p.weight for p in row_panels) or 1.0
            avail_row_w = usable_w - panel_gap * max(0, len(row_panels) - 1)
            # Rebalance panel widths so every pathway panel fits its compartments cleanly inside p.w
            raw_ws = [avail_row_w * (p.weight / tot_weight) for p in row_panels]
            min_ws = [
                req_panel_w.get(p.pid, 240.0) if p.kind == "pathway"
                else (480.0 if p.kind == "chart" and len(row_panels) > 1 else 340.0)
                for p in row_panels
            ]
            ws = list(raw_ws)
            deficit = sum(max(0.0, mn - w) for w, mn in zip(ws, min_ws))
            if deficit > 0.5:
                slacks = [max(0.0, w - mn) for w, mn in zip(ws, min_ws)]
                tot_slack = sum(slacks)
                if tot_slack >= deficit:
                    for i, (w, mn) in enumerate(zip(ws, min_ws)):
                        if w < mn:
                            ws[i] = mn
                        elif tot_slack > 0:
                            ws[i] = w - deficit * (slacks[i] / tot_slack)
                else:
                    # Expand canvas_w for this row if still within hard ceiling, else proportional share
                    target_sum = sum(max(w, mn) for w, mn in zip(ws, min_ws))
                    if target_sum + panel_gap * max(0, len(row_panels) - 1) + 2.0 * self.pad <= 1760.0:
                        ws = [max(w, mn) for w, mn in zip(ws, min_ws)]
                    else:
                        scale = avail_row_w / max(1.0, target_sum)
                        ws = [max(w, mn) * scale for w, mn in zip(ws, min_ws)]
            cur_x = self.pad
            row_h = 0.0
            for p, pw in zip(row_panels, ws):
                p.w = round(pw, 1)
                p.x = round(cur_x, 1)
                p.y = round(cur_y, 1)
                cur_x += p.w + panel_gap

                if p.kind == "pathway":
                    ph = self._solve_pathway_panel(p, p.w)
                    # Guarantee frame encloses widest solved compartment (never overflows right border)
                    max_cr = max((c.x + c.w for c in self._comps.values() if c.panel == p.pid), default=p.x + p.w - 14.0)
                    if max_cr + 14.0 > p.x + p.w:
                        extra_pw = round((max_cr + 14.0) - (p.x + p.w), 1)
                        p.w = round(p.w + extra_pw, 1)
                        cur_x += extra_pw
                        canvas_w = max(canvas_w, round(cur_x - panel_gap + self.pad, 1))
                        usable_w = canvas_w - 2.0 * self.pad
                    p_notes = [n for n in self._notes if n.panel == p.pid]
                    if p_notes:
                        _, nh = self._render_notes_block(p_notes, p.x + 14.0, p.y + ph, p.w - 28.0)
                        ph += nh + 10.0
                    p.h = round(ph, 1)
                elif p.kind == "chart":
                    p_charts = [c for c in self._charts if c.panel_id == p.pid]
                    hdr = 46.0 if (p.title and p.subtitle) else (36.0 if (p.title or p.letter) else 14.0)
                    ch_total = hdr + 14.0
                    for ch in p_charts:
                        try:
                            fw, fh = ch.fig.get_size_inches()
                            aspect = float(fh) / max(0.2, float(fw))
                        except Exception:
                            aspect = 0.72
                        ch_total += max(180.0, min(420.0, (p.w - 28.0) * aspect)) + 12.0
                    if not p_charts:
                        ch_total = 260.0
                    p.h = round(ch_total, 1)
                elif p.kind == "domain":
                    p_doms = [dm for dm in self._domains if dm.panel_id == p.pid]
                    hdr = 46.0 if (p.title and p.subtitle) else (36.0 if (p.title or p.letter) else 14.0)
                    dh_total = hdr + 12.0
                    for dm in p_doms:
                        top_m = 68.0 if dm.mutations else 26.0
                        dh_total += top_m + dm.bar_h + 36.0
                    if not p_doms:
                        dh_total = 140.0
                    p.h = round(dh_total, 1)
                elif p.kind == "notes":
                    p_notes = [n for n in self._notes if n.panel == p.pid]
                    hdr = 42.0 if (p.title or p.letter) else 14.0
                    _, nh = self._render_notes_block(p_notes, p.x + 14.0, p.y + hdr, p.w - 28.0)
                    p.h = round(hdr + nh + 14.0, 1)
                elif p.kind == "legend":
                    p.h = 96.0
                    legend_panels.append(p)
                else:
                    p.h = 140.0
                row_h = max(row_h, p.h)

            # Equalize heights across side-by-side panels in the same row
            for p in row_panels:
                p.h = round(row_h, 1)
            cur_y += row_h + panel_gap

        content_bottom = cur_y - panel_gap

        # Primary edge docking, satellite enzyme positioning, and secondary edge docking
        boxes, shapes = self._build_boxes_dict()
        auto_curves = self._resolve_parallel_curves()

        def _scale_curve(raw_c, src_id, dst_id):
            if raw_c is None:
                return None
            val = float(raw_c)
            if 0.0 < abs(val) <= 1.2 and src_id in boxes and dst_id in boxes:
                dist = math.hypot(boxes[dst_id][0] - boxes[src_id][0], boxes[dst_id][1] - boxes[src_id][1])
                return max(-130.0, min(130.0, val * max(180.0, dist)))
            return val

        primary_geoms: dict[str, sk.EdgeGeom] = {}
        for eid in self._edge_order:
            e = self._edges[eid]
            if e.dst in self._edges:
                continue
            if e.src not in boxes or e.dst not in boxes:
                continue
            dst_nd = self._nodes.get(e.dst)
            has_top_badge = bool(dst_nd and (dst_nd.ptm or dst_nd.significance or dst_nd.lof))
            dock_pad = 7.5 if e.polarity == "inhibition" else (7.0 if has_top_badge else 5.0)
            eff_c = _scale_curve(auto_curves.get(eid), e.src, e.dst)
            primary_geoms[eid] = sk.auto_dock(
                boxes, e.src, e.dst, pad=dock_pad, curve=eff_c, shapes=shapes,
            )

        rxn_cat_normal = self._place_catalysis_satellites(primary_geoms)

        # Expand compartments & panels gently if any satellite nudged outward
        for p in self._panels.values():
            if p.kind == "pathway":
                self._expand_comps_for_satellites(p)
                max_comp_b = max(
                    (c.y + c.h for c in self._comps.values() if c.panel == p.pid),
                    default=p.y + p.h,
                )
                if max_comp_b + 16.0 > p.y + p.h:
                    p.h = round(max_comp_b + 16.0 - p.y, 1)
                    content_bottom = max(content_bottom, p.y + p.h)

        # Refresh boxes after satellite placement and run universal all-box + header/organelle obstacle avoidance
        boxes, shapes = self._build_boxes_dict()
        edge_avoid_boxes: dict[str, tuple[float, float, float, float]] = dict(boxes)
        for cid, comp in self._comps.items():
            if comp.label:
                lw = sk._text_w(comp.label, 11.2) + 22.0
                has_ex_m = any(m.between and cid in m.between for m in self._membranes.values())
                if comp.kind == "mito" and not has_ex_m:
                    edge_avoid_boxes[f"__chdr_{cid}"] = (comp.x + comp.w / 2.0, comp.y - 11.0, lw, 18.0)
                else:
                    edge_avoid_boxes[f"__chdr_{cid}"] = (comp.x + 10.0 + lw / 2.0, comp.y + 15.0, lw, 22.0)
            if comp.parent is not None and comp.kind in ("nucleus", "mito", "golgi", "er"):
                edge_avoid_boxes[f"__org_{cid}"] = (comp.x + comp.w / 2.0, comp.y + comp.h / 2.0, comp.w, comp.h)
        for mid, memb in self._membranes.items():
            if memb.orient == "h" and memb.label and memb.length > 0.0:
                hw = max(48.0, sk._text_w(memb.label, 9.8) + 12.0)
                edge_avoid_boxes[f"__mlbl_{mid}"] = (memb.x + memb.length / 2.0, memb.y - 11.0, hw, 16.0)

        for eid, geom in list(primary_geoms.items()):
            e = self._edges[eid]
            skip_ids = {e.src, e.dst}
            for end_id in (e.src, e.dst):
                ec = self._nodes[end_id].comp if end_id in self._nodes else None
                if ec:
                    skip_ids.add(f"__org_{ec}")
            cur_hits = sk._edge_hits_boxes(geom, edge_avoid_boxes, skip_ids)
            if cur_hits > 0:
                dst_nd = self._nodes.get(e.dst)
                has_top_badge = bool(dst_nd and (dst_nd.ptm or dst_nd.significance or dst_nd.lof))
                dock_pad = 7.5 if e.polarity == "inhibition" else (7.0 if has_top_badge else 5.0)
                dist = math.hypot(boxes[e.dst][0] - boxes[e.src][0], boxes[e.dst][1] - boxes[e.src][1])
                far1 = round(min(240.0, max(180.0, dist * 0.24)), 1)
                far2 = round(min(300.0, max(230.0, dist * 0.30)), 1)
                best_g, best_h = geom, cur_hits
                for c_try in (48.0, -48.0, 86.0, -86.0, 128.0, -128.0, far1, -far1, far2, -far2):
                    cand_g = sk.auto_dock(boxes, e.src, e.dst, pad=dock_pad, curve=c_try, shapes=shapes)
                    if not (self.pad + 6.0 <= cand_g.mx <= canvas_w - self.pad - 6.0):
                        continue
                    ch = sk._edge_hits_boxes(cand_g, edge_avoid_boxes, skip_ids)
                    if ch < best_h:
                        best_g, best_h = cand_g, ch
                        if best_h == 0:
                            break
                primary_geoms[eid] = best_g

        all_geoms: dict[str, sk.EdgeGeom] = dict(primary_geoms)
        for eid in self._edge_order:
            e = self._edges[eid]
            if e.dst in all_geoms and e.src in boxes:
                target_g = all_geoms[e.dst]
                rxn_e = self._edges.get(e.dst)
                ignore = {e.src} | ({rxn_e.src, rxn_e.dst} if rxn_e else set())
                src_ec = self._nodes[e.src].comp if e.src in self._nodes else None
                if src_ec:
                    ignore.add(f"__org_{src_ec}")
                g0 = sk.auto_dock(boxes, e.src, target_g, pad=5.0, curve=e.curve, shapes=shapes)
                h0 = sk._edge_hits_boxes(g0, edge_avoid_boxes, ignore)
                if h0 > 0 and e.curve is None:
                    best_g, best_h = g0, h0
                    for c_try in (40.0, -40.0, 74.0, -74.0, 112.0, -112.0, 160.0, -160.0):
                        cg = sk.auto_dock(boxes, e.src, target_g, pad=5.0, curve=c_try, shapes=shapes)
                        ch = sk._edge_hits_boxes(cg, edge_avoid_boxes, ignore)
                        if ch < best_h:
                            best_g, best_h = cg, ch
                            if best_h == 0:
                                break
                    g0 = best_g
                all_geoms[eid] = g0

        # Build obstacle list for global edge-label collision avoidance
        obstacles: list[tuple[float, float, float, float]] = []
        for nid in self._node_order:
            nd = self._nodes[nid]
            bw, bh = self._effective_box_dims(nd)
            if nd.is_dna:
                # Protect DNA double strand, bent TSS arrow, and TSS label halo
                obstacles.append((nd.cx - bw / 2.0 - 6.0, nd.cy - 38.0, bw + 12.0, 50.0))
            else:
                obstacles.append((nd.cx - bw / 2.0 - 5.0, nd.cy - bh / 2.0 - 5.0, bw + 10.0, bh + 10.0))
        for memb in self._membranes.values():
            if memb.orient == "h":
                obstacles.append((memb.x, memb.y - 14.0, memb.length, memb.thick + 20.0))
            else:
                obstacles.append((memb.x - 10.0, memb.y, memb.thick + 20.0, memb.length))
        for comp in self._comps.values():
            if comp.label:
                lw = sk._text_w(comp.label, 11.2) + 20.0
                if comp.kind == "mito":
                    obstacles.append((comp.x + comp.w / 2.0 - lw / 2.0, comp.y - 20.0, lw, 18.0))
                else:
                    obstacles.append((comp.x + 8.0, comp.y + 4.0, lw, 22.0))

        # Protect catalysis open-circle junctions from being covered by reaction edge labels
        for eid in self._edge_order:
            e = self._edges[eid]
            if e.dst in primary_geoms:
                rg = primary_geoms[e.dst]
                obstacles.append((rg.mx - 10.0, rg.my - 10.0, 20.0, 20.0))

        # Choose nuclear title corner to avoid incoming arrows crossing top-left title
        nuc_lpos: dict[str, str] = {}
        for cid, comp in self._comps.items():
            if comp.kind != "nucleus":
                continue
            tl_box = (comp.x + 12.0, comp.y + 4.0, min(comp.w * 0.55, sk._text_w(comp.label, 11.0) + 18.0), 24.0)
            tr_box = (comp.x + comp.w - tl_box[2] - 12.0, comp.y + 4.0, tl_box[2], 24.0)

            def _crosses(box):
                bx, by, bw, bh = box
                hits = 0
                for g in all_geoms.values():
                    nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", g.d)]
                    is_q = ("Q" in g.d and len(nums) >= 6)
                    for i in range(1, 20):
                        t = i / 20.0
                        if is_q:
                            x0, y0, cx, cy, x1, y1 = nums[:6]
                            px = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1
                            py = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1
                        else:
                            px = g.sx + (g.ex - g.sx) * t
                            py = g.sy + (g.ey - g.sy) * t
                        if bx <= px <= bx + bw and by <= py <= by + bh:
                            hits += 1
                            break
                return hits

            nuc_lpos[cid] = "tr" if (_crosses(tl_box) > _crosses(tr_box)) else "tl"

        # ------------------------------------------------------------------
        # Emit Semantic Layers
        # ------------------------------------------------------------------
        # Layer 2: Compartments (parents before children so organelles render cleanly on top!)
        comp_parts = []
        for cid in self._comp_order:
            if not self._comps[cid].parent:
                comp_parts.append(self._render_compartment(self._comps[cid], nuc_label_pos=nuc_lpos.get(cid, "tl")))
        for cid in self._comp_order:
            if self._comps[cid].parent:
                comp_parts.append(self._render_compartment(self._comps[cid], nuc_label_pos=nuc_lpos.get(cid, "tl")))
        layer_compartments = "".join(comp_parts)

        # Layer 3: Membranes (avoid placing bilayer label over centered receptors/transporters)
        memb_parts = []
        for mid in self._memb_order:
            m = self._membranes[mid]
            if m.length <= 0.0:
                continue
            m_lpos = "center"
            if m.orient == "h" and m.label:
                hw = max(48.0, sk._text_w(m.label, 9.8) + 12.0)
                ctr_x = m.x + m.length / 2.0
                mounted = [nd for nd in self._nodes.values() if nd.membrane == mid]
                if any(abs(nd.cx - ctr_x) < hw / 2.0 + 48.0 for nd in mounted):
                    left_x = m.x + hw / 2.0 + 10.0
                    m_lpos = "right" if any(abs(nd.cx - left_x) < hw / 2.0 + 44.0 for nd in mounted) else "left"
            memb_parts.append(
                sk.bilayer(m.x, m.y, m.length, orient=m.orient, h=m.thick, label=m.label, sr=m.sr, label_pos=m_lpos)
            )
        layer_membranes = "".join(memb_parts)

        # Layer 4 (Edge Paths) & Layer 6 (Topmost Haloed Edge Labels)
        edge_path_parts = []
        edge_label_parts = []
        placed_labels: list[tuple[float, float, float, float]] = []
        min_lbl_y = self.pad + header_h + 6.0

        for eid in self._edge_order:
            e = self._edges[eid]
            geom = all_geoms.get(eid)
            if geom is None:
                continue
            lpos = None
            if e.label:
                dx_e, dy_e = geom.ex - geom.sx, geom.ey - geom.sy
                elen = math.hypot(dx_e, dy_e) or 1.0
                tx, ty = dx_e / elen, dy_e / elen
                ew = max(18.0, sk._text_w(e.label, 9.8) + 8.0)
                eh = 14.8
                lx0 = geom.mx + e.label_dx
                ly0 = geom.my + e.label_dy
                lpos = self._place_non_overlapping_label(
                    lx0, ly0, ew, eh, tx, ty, obstacles, placed_labels,
                    canvas_w, min_lbl_y, content_bottom,
                    prefer_off_shaft=(elen < 110.0 or e.polarity == "inhibition"),
                )
            p_svg, l_svg = sk.edge_parts(
                e.eid, e.src, e.dst, geom,
                polarity=e.polarity,
                directness=e.directness,
                label=e.label,
                sr=e.sr,
                weight=e.weight,
                evidence=e.evidence,
                label_pos=lpos,
            )
            edge_path_parts.append(p_svg)
            if l_svg:
                edge_label_parts.append(l_svg)

        # Cofactor arcs (placed opposite any catalyzing enzyme, separated along shaft if >=2 share a reaction!)
        cf_counts: dict[str, int] = {}
        cf_seen: dict[str, int] = {}
        for cf in self._cofactors:
            cf_counts[cf.reaction_edge_id] = cf_counts.get(cf.reaction_edge_id, 0) + 1
        for cf in self._cofactors:
            r_geom = primary_geoms.get(cf.reaction_edge_id)
            if r_geom is None:
                continue
            dx_r, dy_r = r_geom.ex - r_geom.sx, r_geom.ey - r_geom.sy
            rlen = math.hypot(dx_r, dy_r) or 1.0
            tx, ty = dx_r / rlen, dy_r / rlen
            n_cf = cf_counts.get(cf.reaction_edge_id, 1)
            c_idx = cf_seen.get(cf.reaction_edge_id, 0)
            cf_seen[cf.reaction_edge_id] = c_idx + 1
            t_shift = 0.0
            if n_cf >= 2:
                step_t = min(24.0, max(10.0, rlen * 0.22))
                t_shift = round((c_idx - (n_cf - 1) / 2.0) * step_t, 1)
            if cf.side == "auto":
                if cf.reaction_edge_id in rxn_cat_normal:
                    cnx, cny = rxn_cat_normal[cf.reaction_edge_id]
                    cf_side: Any = (-cnx, -cny)
                else:
                    # Choose clearer normal side
                    n_a, n_b = (-ty, tx), (ty, -tx)
                    scores = []
                    for cand_n in (n_a, n_b):
                        px = r_geom.mx + cand_n[0] * 36.0
                        py = r_geom.my + cand_n[1] * 36.0
                        ov = sum(
                            _rect_overlap_area(px - 28.0, py - 10.0, 56.0, 20.0, ox, oy, ow, oh)
                            for ox, oy, ow, oh in obstacles
                        )
                        scores.append((ov, cand_n))
                    cf_side = min(scores, key=lambda item: item[0])[1]
            else:
                cf_side = cf.side

            cf_path, _, (clx, cly, cew, ceh) = sk.cofactor_parts(
                cf.eid, r_geom, cf.label, side=cf_side,
                direction=cf.direction, sr=cf.sr, target_edge=cf.reaction_edge_id,
                t_shift=t_shift,
            )
            nudged_pos = self._place_non_overlapping_label(
                clx, cly, cew, ceh, tx, ty, obstacles, placed_labels,
                canvas_w, min_lbl_y, content_bottom,
            )
            cf_path, cf_lbl, _ = sk.cofactor_parts(
                cf.eid, r_geom, cf.label, side=cf_side,
                direction=cf.direction, sr=cf.sr, target_edge=cf.reaction_edge_id,
                label_pos=nudged_pos, t_shift=t_shift,
            )
            edge_path_parts.append(cf_path)
            if cf_lbl:
                edge_label_parts.append(cf_lbl)

        layer_edges = "".join(edge_path_parts)
        layer_edge_labels = "".join(edge_label_parts)

        # Layer 5: Nodes, Receptors, Transporters, DNA
        node_parts = []
        for nid in self._node_order:
            nd = self._nodes[nid]
            if nd.is_receptor:
                memb = self._membranes.get(nd.membrane or "")
                ori = "h" if (memb is not None and memb.orient == "v") else "v"
                if nd.side == "auto":
                    l_side = "right" if ori == "v" else "top"
                else:
                    l_side = nd.side
                # Prevent opaque receptor label halos from occluding incoming ligand->receptor arrows
                if ori == "v" and l_side == "top":
                    has_top_edge = any(
                        (
                            (e.dst == nd.eid and e.src in self._nodes and self._nodes[e.src].cy < nd.cy - 10.0)
                            or (e.src == nd.eid and e.dst in self._nodes and self._nodes[e.dst].cy < nd.cy - 10.0)
                        )
                        for e in self._edges.values()
                    )
                    if has_top_edge:
                        l_side = "right"
                elif ori == "h" and l_side in ("left", "right"):
                    has_side_edge = any(
                        (
                            (e.dst == nd.eid and e.src in self._nodes and abs(self._nodes[e.src].cx - nd.cx) > 12.0)
                            or (e.src == nd.eid and e.dst in self._nodes and abs(self._nodes[e.dst].cx - nd.cx) > 12.0)
                        )
                        for e in self._edges.values()
                    )
                    if has_side_edge:
                        l_side = "top"
                node_parts.append(
                    sk.receptor(
                        nd.cx, nd.cy, kind=nd.archetype, orient=ori,
                        label=nd.label, label_side=l_side, eid=nd.eid, sr=nd.sr,
                        log2fc=nd.log2fc, vlim=eff_vlim, sub=nd.sub,
                    )
                )
            elif nd.is_transporter:
                memb = self._membranes.get(nd.membrane or "")
                ori = "v" if (memb is not None and memb.orient == "v") else "h"
                node_parts.append(
                    sk.transporter(
                        nd.cx, nd.cy, orient=ori, w=nd.w, h=nd.h,
                        label=nd.label, sub=nd.sub, eid=nd.eid,
                        is_na=nd.is_na, log2fc=nd.log2fc, vlim=eff_vlim,
                        sr=nd.sr, label_side="center",
                    )
                )
            elif nd.is_dna:
                x0 = nd.cx - nd.w / 2.0
                y0 = nd.cy + 4.0
                tss_x = x0 + nd.w * (0.28 if nd.direction >= 0 else 0.72)
                node_parts.append(
                    sk.dna_locus(
                        x0, y0, nd.w, tss_x=tss_x, direction=nd.direction,
                        label=nd.tss_label, eid=nd.eid, sr=nd.sr,
                    )
                )
            else:
                node_parts.append(
                    sk.node_box(
                        nd.eid, nd.cx, nd.cy, nd.w, nd.h, nd.label,
                        sub=nd.sub, kind=nd.kind, log2fc=nd.log2fc, vlim=eff_vlim,
                        padj=nd.padj, is_na=nd.is_na, lof=nd.lof, ptm=nd.ptm,
                        conflict=nd.conflict, sr=nd.sr, italic_label=nd.italic,
                        qual_tint=qual_tint, species=nd.species, aliases=nd.aliases,
                        authority_id=nd.authority_id, significance=nd.significance,
                        size_scale=nd.size_scale,
                    )
                )
        # Render domain tracks into layer_nodes so entities are indexed cleanly
        for pid in self._panel_order:
            p_doms = [dm for dm in self._domains if dm.panel_id == pid]
            if not p_doms:
                continue
            p = self._panels[pid]
            hdr = 46.0 if (p.title and p.subtitle) else (36.0 if (p.title or p.letter) else 14.0)
            dy_cur = p.y + hdr + 10.0
            for dm in p_doms:
                top_m = 66.0 if dm.mutations else 24.0
                node_parts.append(
                    sk.domain_bar(
                        p.x + 28.0, dy_cur + top_m, max(120.0, p.w - 56.0), dm.bar_h,
                        dm.domains, mutations=dm.mutations, label=dm.label,
                        eid=dm.eid, sr=dm.sr or self.default_source_ref,
                    )
                )
                dy_cur += top_m + dm.bar_h + 36.0
        layer_nodes = "".join(node_parts)

        # Layer 7: Embedded Matplotlib Charts
        chart_parts = []
        for ch in self._charts:
            p = self._panels.get(ch.panel_id)
            if p is None:
                continue
            hdr = 46.0 if (p.title and p.subtitle) else (36.0 if (p.title or p.letter) else 14.0)
            avail_cw = max(120.0, p.w - 28.0)
            avail_ch = max(120.0, p.h - hdr - 16.0)
            try:
                fw, fh = ch.fig.get_size_inches()
                aspect = float(fh) / max(0.2, float(fw))
            except Exception:
                aspect = 0.72
            fit_w = avail_cw
            fit_h = fit_w * aspect
            if fit_h > avail_ch:
                fit_h = avail_ch
                fit_w = fit_h / max(0.2, aspect)
            # Prevent severe downscaling (<0.88x) that crushes Matplotlib ticks/footnotes below readable print pt
            try:
                fw_cur, fh_cur = ch.fig.get_size_inches()
                if fw_cur > 0.5 and (fit_w / (fw_cur * 72.0)) < 0.88:
                    tgt_w_in = max(4.2, fit_w / 72.0)
                    tgt_h_in = max(2.9, min(avail_ch / 72.0, tgt_w_in * max(0.55, aspect)))
                    ch.fig.set_size_inches(tgt_w_in, tgt_h_in, forward=True)
                    try:
                        ch.fig.tight_layout()
                    except Exception:
                        pass
                    aspect = tgt_h_in / tgt_w_in
                    fit_w = avail_cw
                    fit_h = fit_w * aspect
                    if fit_h > avail_ch:
                        fit_h = avail_ch
                        fit_w = fit_h / max(0.2, aspect)
            except Exception:
                pass
            cx = p.x + (p.w - fit_w) / 2.0
            cy = p.y + hdr + (avail_ch - fit_h) / 2.0
            chart_parts.append(
                sk.embed_mpl(ch.fig, round(cx, 1), round(cy, 1), round(fit_w, 1), round(fit_h, 1), prefix=ch.prefix, lang=eff_lang)
            )
        layer_charts = "".join(chart_parts)

        # Layer 9: 1:1 Synced Auto-Legend
        scan_body = layer_compartments + layer_membranes + layer_edges + layer_nodes + layer_edge_labels
        layer_legend = ""
        if legend_panels:
            lp = legend_panels[0]
            hdr = 38.0 if (lp.title or lp.letter) else 12.0
            leg_svg, leg_h = sk.auto_legend_box(
                scan_body, lp.x + 16.0, lp.y + hdr, cols=3, lang=eff_lang,
                vlim=eff_vlim if has_quant else None, quant_label=self.quant_label,
                max_w=lp.w - 32.0,
            )
            layer_legend = leg_svg
            needed_h = round(hdr + leg_h + 14.0, 1)
            if needed_h > lp.h:
                lp.h = needed_h
                content_bottom = max(content_bottom, lp.y + lp.h)
        else:
            leg_y = content_bottom + 20.0
            leg_svg, leg_h = sk.auto_legend_box(
                scan_body, self.pad + 16.0, leg_y + 12.0, cols=4, lang=eff_lang,
                vlim=eff_vlim if has_quant else None, quant_label=self.quant_label,
                max_w=usable_w - 32.0,
            )
            if leg_svg:
                card = sk._rect(
                    self.pad, leg_y, usable_w, leg_h + 22.0,
                    "#F8FAFC", "#CBD5E1", 1.0, rx=10.0,
                )
                layer_legend = card + leg_svg
                content_bottom = leg_y + leg_h + 22.0

        # Layer 8: Annotations (Figure Header + Panel/Footer Notes)
        annot_parts = []
        if self.title:
            annot_parts.append(sk.header(self.title, self.subtitle, x=self.pad, y=self.pad + 20.0))
        for p in self._panels.values():
            p_notes = [n for n in self._notes if n.panel == p.pid]
            if not p_notes:
                continue
            if p.kind == "notes":
                hdr = 42.0 if (p.title or p.letter) else 14.0
                nsvg, _ = self._render_notes_block(p_notes, p.x + 14.0, p.y + hdr, p.w - 28.0)
                annot_parts.append(nsvg)
            else:
                _, nh = self._render_notes_block(p_notes, p.x + 14.0, 0.0, p.w - 28.0)
                nsvg, _ = self._render_notes_block(p_notes, p.x + 14.0, p.y + p.h - nh - 8.0, p.w - 28.0)
                annot_parts.append(nsvg)

        footer_notes = [n for n in self._notes if not n.panel and not n.comp]
        if footer_notes:
            ny = content_bottom + 14.0
            nsvg, nh = self._render_notes_block(footer_notes, self.pad + 4.0, ny, usable_w - 8.0)
            annot_parts.append(nsvg)
            content_bottom = ny + nh + 6.0
        layer_annotations = "".join(annot_parts)

        # Layer 1: Background panel frames (emitted after final panel heights are settled)
        show_frames = len(self._panels) > 1 or any(
            p.title or p.letter or p.subtitle for p in self._panels.values()
        )
        layer_background = ""
        if show_frames:
            layer_background = "".join(
                sk.panel_frame(
                    p.x, p.y, p.w, p.h, letter=p.letter, title=p.title, subtitle=p.subtitle,
                )
                for pid in self._panel_order
                for p in (self._panels[pid],)
            )

        canvas_h = round(content_bottom + self.pad, 1)
        layer_dict = {
            "background": layer_background,
            "compartments": layer_compartments,
            "membranes": layer_membranes,
            "edges": layer_edges,
            "nodes": layer_nodes,
            "edge-labels": layer_edge_labels,
            "charts": layer_charts,
            "annotations": layer_annotations,
            "legend": layer_legend,
        }
        return sk.wrap_svg(
            round(canvas_w, 1),
            canvas_h,
            layer_dict,
            defs=sk.defs_bundle(vlim=eff_vlim if has_quant else None),
            meta=self.meta,
            title=self.title,
            subtitle=self.subtitle,
            case_id=self.case_id,
            lang=eff_lang,
            default_source_ref=self.default_source_ref,
            quant_label=self.quant_label if has_quant else None,
            quant_vlim=eff_vlim if has_quant else None,
        )
