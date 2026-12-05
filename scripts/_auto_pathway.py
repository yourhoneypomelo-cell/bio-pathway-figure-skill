#!/usr/bin/env python3
"""Internal module: Zero-Pixel Declarative Topological Auto-Layout (AutoPathway)."""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape as _xml_escape

sys.dont_write_bytecode = True

import bio_canvas as _bc

_estimate_text_px = _bc._estimate_text_px
_wrap_plain_lines = _bc._wrap_plain_lines
_rect_intersects = _bc._rect_intersects
auto_wrap_box = _bc.auto_wrap_box
Canvas = _bc.Canvas


class AutoPathway:
    """Declarative zero-pixel biological pathway builder (vertical_cascade & multi_cell)."""

    def __init__(
        self, title: str = "", subtitle: str = "", case_id: str = "",
        source_refs: Optional[List[str]] = None, quant_vlim: Optional[float] = None,
        layout: str = "vertical_cascade",
    ) -> None:
        self.title, self.subtitle, self.case_id = title, subtitle, case_id
        self.source_refs = list(source_refs or [])
        self.quant_vlim, self.layout = quant_vlim, layout
        self._bands: List[Dict[str, Any]] = []
        self._membranes, self._organelles, self._cells = [], [], []
        self._synapse_receptors, self._receptors, self._nodes = [], [], []
        self._dna_loci, self._cofactors, self._edges = [], [], []
        self._right_panel: Optional[Dict[str, Any]] = None
        self._right_barh_panels, self._state_cards, self._extra_legend = [], [], []

    def band(self, bid: str, label: str, kind: str = "cytosol", dashed: bool = False, **_extra: Any) -> str:
        self._bands.append({"id": bid, "label": label, "kind": kind, "dashed": dashed, "after_membranes": []})
        return bid

    def membrane(self, mid: str, label: str = "Plasma Membrane", **_extra: Any) -> str:
        self._membranes.append({"id": mid, "label": label, "after_band": self._bands[-1]["id"] if self._bands else None})
        return mid

    def organelle(self, oid: str, label: str, in_band: str, kind: str = "mitochondrion", **_extra: Any) -> str:
        self._organelles.append({"id": oid, "label": label, "in_band": in_band, "kind": kind})
        return oid

    def cell(self, cid: str, label: str, kind: str = "t_cell", has_nucleus: bool = False, nucleus_label: str = "Nucleus", **_extra: Any) -> str:
        self._cells.append({"id": cid, "label": label, "kind": kind, "has_nucleus": has_nucleus, "nucleus_label": nucleus_label})
        return cid

    def receptor(self, rid: str, label: str, on: str, kind: str = "rtk", col: Optional[int] = None, log2fc: Optional[float] = None, is_na: bool = False, sublabel: Optional[str] = None, lof: bool = False, aliases: Optional[List[str]] = None, source_ref: str = "", **_extra: Any) -> str:
        self._receptors.append({"id": rid, "label": label, "on": on, "kind": kind, "col": col, "log2fc": log2fc, "is_na": is_na, "sublabel": sublabel, "lof": lof, "aliases": aliases, "source_ref": source_ref})
        return rid

    def synapse_receptor(self, rid: str, label: str, cell_id: str, side: str = "right", row: Optional[int] = None, kind: str = "tcr_mhc", log2fc: Optional[float] = None, is_na: bool = False, sublabel: Optional[str] = None, lof: bool = False, aliases: Optional[List[str]] = None, source_ref: str = "", **_extra: Any) -> str:
        self._synapse_receptors.append({"id": rid, "label": label, "cell_id": cell_id, "side": side, "row": row, "kind": kind, "log2fc": log2fc, "is_na": is_na, "sublabel": sublabel, "lof": lof, "aliases": aliases, "source_ref": source_ref})
        return rid

    def node(self, nid: str, label: str, in_: str, kind: str = "protein", col: Optional[int] = None, row: Optional[int] = None, log2fc: Optional[float] = None, is_na: bool = False, species: Optional[str] = None, sublabel: Optional[str] = None, lof: bool = False, aliases: Optional[List[str]] = None, source_ref: str = "", **_extra: Any) -> str:
        self._nodes.append({"id": nid, "label": label, "in_": in_, "kind": kind, "col": col, "row": row, "log2fc": log2fc, "is_na": is_na, "species": species, "sublabel": sublabel, "lof": lof, "aliases": aliases, "source_ref": source_ref})
        return nid

    def dna_tss(self, gid: str, gene_label: str, in_: str, promoter: Optional[str] = None, col: Optional[int] = None, row: Optional[int] = None, species: str = "human", log2fc: Optional[float] = None, source_ref: str = "", **_extra: Any) -> str:
        self._dna_loci.append({"id": gid, "gene_label": gene_label, "in_": in_, "promoter": promoter, "col": col, "row": row, "species": species, "log2fc": log2fc, "source_ref": source_ref})
        return gid

    def cofactor(self, cid: str, near_node: str, from_label: str, to_label: str, side: str = "right", **_extra: Any) -> str:
        self._cofactors.append({"id": cid, "near_node": near_node, "from_label": from_label, "to_label": to_label, "side": side})
        return cid

    def edge(self, src: str, dst: str, polarity: str = "activation", ptm: Optional[str] = None, directness: str = "direct", label: Optional[str] = None, curve: float = 0.0, source_ref: str = "", **_extra: Any) -> None:
        is_unspec = (polarity == "unspecified") or any(k in str(label or "").lower() for k in ("?", "unresolved", "undirected", "uncertain", "unknown"))
        pair = frozenset((src, dst))
        if is_unspec:
            new_ed = {"src": src, "dst": dst, "polarity": "unspecified", "ptm": ptm, "directness": directness, "label": label, "curve": curve, "source_ref": source_ref}
            replaced, kept = False, []
            for ex in self._edges:
                if frozenset((ex["src"], ex["dst"])) == pair:
                    if not replaced:
                        if not new_ed["source_ref"] and ex.get("source_ref"):
                            new_ed["source_ref"] = ex["source_ref"]
                        kept.append(new_ed)
                        replaced = True
                else:
                    kept.append(ex)
            if not replaced:
                kept.append(new_ed)
            self._edges = kept
            return
        if any(frozenset((ex["src"], ex["dst"])) == pair and ex.get("polarity") == "unspecified" for ex in self._edges):
            return
        self._edges.append({"src": src, "dst": dst, "polarity": polarity, "ptm": ptm, "directness": directness, "label": label, "curve": curve, "source_ref": source_ref})

    def right_matplotlib(self, pid: str, fig_or_svg: Any, title: str = "Panel B: Quantitative Data", data_records: Optional[List[Dict[str, Any]]] = None, source_ref: str = "", width_px: float = 520.0) -> None:
        self._right_panel = {"pid": pid, "fig": fig_or_svg, "title": title, "data_records": data_records, "source_ref": source_ref, "width_px": width_px}

    @staticmethod
    def _norm_panel_b_title(title: str) -> str:
        t = str(title or "").strip()
        if not t:
            return "Panel B"
        return t if (t.startswith(("Panel B", "B:", "B ")) or t.lower().startswith("panel b")) else f"Panel B: {t}"

    def right_barh_panel(self, pid: str, labels: Sequence[str], values: Sequence[float], errors: Optional[Sequence[float]] = None, title: str = "Panel B: Pathway Enrichment", xlabel: str = "NES ± SEM", data_records: Optional[List[Dict[str, Any]]] = None, source_ref: str = "", **_extra: Any) -> str:
        lbls, vals = [str(x) for x in labels], [float(v) for v in values]
        n = min(len(lbls), len(vals))
        lbls, vals = lbls[:n], vals[:n]
        errs = [abs(float(errors[i])) if i < len(errors) and errors[i] is not None else 0.0 for i in range(n)] if errors is not None else None
        self._right_barh_panels.append({
            "pid": pid, "labels": lbls, "values": vals, "errors": errs, "title": self._norm_panel_b_title(title), "xlabel": xlabel,
            "data_records": list(data_records) if data_records is not None else None,
            "source_ref": source_ref, "width_px": max(480.0, min(660.0, float(_extra.get("width_px", 590.0)))),
        })
        return pid

    def state_card(self, title: str, bullets: List[str], kind: str = "untreated") -> None:
        self._state_cards.append({"title": title, "bullets": list(bullets), "kind": kind})

    def extra_legend(self, color_hex: str, label: str) -> None:
        self._extra_legend.append((color_hex, label))

    @staticmethod
    def _grid_w(cws: Sequence[float], lofs: Sequence[float], gap: float) -> float:
        return sum(cws) + sum(lofs) + max(0, len(cws) - 1) * gap

    def _graph_topo_comps(self, ids: set[str], d_ord: Dict[str, int]) -> Tuple[List[str], Dict[str, List[str]], Dict[str, List[str]], List[List[str]]]:
        ao, ai, au = {u: [] for u in ids}, {u: [] for u in ids}, {u: [] for u in ids}
        for ed in self._edges:
            s, d = ed["src"], ed["dst"]
            if s in ids and d in ids and s != d and d not in ao[s]:
                ao[s].append(d); ai[d].append(s)
                if d not in au[s]:
                    au[s].append(d); au[d].append(s)
        rem, inc, topo = set(ids), {u: len(ai[u]) for u in ids}, []
        while rem:
            pk = min(rem, key=lambda u: (inc[u], d_ord[u]))
            topo.append(pk); rem.remove(pk)
            for v in ao[pk]:
                if v in rem:
                    inc[v] = max(0, inc[v] - 1)
        vis, comps = set(), []
        for u0 in topo:
            if u0 in vis:
                continue
            stk, cp = [u0], []
            vis.add(u0)
            while stk:
                cur = stk.pop(); cp.append(cur)
                for nb in au[cur]:
                    if nb not in vis:
                        vis.add(nb); stk.append(nb)
            comps.append(cp)
        return topo, ai, au, comps

    def _assign_grid_items(self, items: List[Dict[str, Any]], max_cols: int = 4) -> Tuple[int, int, Dict[str, Tuple[int, int]]]:
        """Assign collision-free (col, row) slots via edge-driven topological auto-layout + barycenter ordering."""
        occupied: set[Tuple[int, int]] = set()
        assigned: Dict[str, Tuple[int, int]] = {}
        decl_order = {it["id"]: i for i, it in enumerate(items)}
        for it in items:
            if it.get("col") is not None and it.get("row") is not None:
                c, r = max(0, int(it["col"])), max(0, int(it["row"]))
                while (c, r) in occupied:
                    c += 1
                occupied.add((c, r))
                assigned[it["id"]] = (c, r)
        for it in items:
            if it["id"] in assigned or (it.get("col") is None and it.get("row") is None):
                continue
            c, r = max(0, int(it["col"]) if it.get("col") is not None else 0), max(0, int(it["row"]) if it.get("row") is not None else 0)
            while (c, r) in occupied:
                c += 1
                if c >= max_cols and it.get("col") is None:
                    c, r = 0, r + 1
            occupied.add((c, r))
            assigned[it["id"]] = (c, r)
        auto_items = [it for it in items if it["id"] not in assigned]
        if auto_items:
            topo, adj_in, undir, comps = self._graph_topo_comps({it["id"] for it in auto_items}, decl_order)
            tpos = {u: i for i, u in enumerate(topo)}
            depth = {}
            for u in topo:
                ps = [p for p in adj_in[u] if tpos[p] < tpos[u]]
                depth[u] = (max(depth[p] for p in ps) + 1) if ps else 0
            row_buckets: List[List[str]] = []
            if max(depth.values(), default=0) >= 4 and len(auto_items) >= 6 and max_cols >= 3:
                for cp in comps:
                    cp.sort(key=lambda x: (depth[x], decl_order[x]))
                comps.sort(key=lambda cp: min(decl_order[x] for x in cp))
                for cp in comps:
                    for k in range(0, len(cp), max_cols):
                        row_buckets.append(cp[k : k + max_cols])
            else:
                by_d: Dict[int, List[str]] = {}
                for u in topo:
                    by_d.setdefault(depth[u], []).append(u)
                for d_k in sorted(by_d):
                    for k in range(0, len(by_d[d_k]), max_cols):
                        row_buckets.append(by_d[d_k][k : k + max_cols])
            x_rank = {u: float(ci) for bkt in row_buckets for ci, u in enumerate(bkt)}
            for _ in range(2):
                for bkt in row_buckets:
                    if len(bkt) <= 1:
                        continue
                    bkt.sort(key=lambda u: (sum(nbs) / len(nbs) if (nbs := [x_rank[v] for v in undir[u] if v in x_rank and v not in bkt]) else x_rank[u], decl_order[u]))
                    for ci, u in enumerate(bkt):
                        x_rank[u] = float(ci)
            base_r = (max((cr[1] for cr in occupied), default=-1) + 1) if occupied else 0
            for ro, bkt in enumerate(row_buckets):
                r = base_r + ro
                for ci, u in enumerate(bkt):
                    c = ci
                    while (c, r) in occupied:
                        c += 1
                    occupied.add((c, r)); assigned[u] = (c, r)
        return max((cr[0] + 1 for cr in assigned.values()), default=1), max((cr[1] + 1 for cr in assigned.values()), default=1), assigned

    def _measure_item(self, it: Dict[str, Any], n_fs: float, sub_fs: float, max_box_w: float) -> Tuple[float, float]:
        if it.get("_is_dna"):
            pw = max(42.0, _estimate_text_px(it["promoter"], sub_fs) + 14.0) if it.get("promoter") else 0.0
            gw_t = _estimate_text_px(it["gene_label"], n_fs)
            gw = max(46.0, gw_t + 22.0) if it.get("log2fc") is not None else (gw_t + 16.0)
            w = max(160.0, (pw + 18.0 if it.get("promoter") else 18.0) + 38.0 + gw + 12.0)
            arrow_h = max(24.0, n_fs * 1.55)
            h = max(96.0, arrow_h + max(24.0, sub_fs * 1.9) + 24.0)
            return round(w, 1), round(h, 1)
        lbl = it["label"]
        if isinstance(lbl, str) and len(lbl) > 2 and lbl.startswith("*") and lbl.endswith("*") and lbl.count("*") == 2:
            lbl = lbl[1:-1].strip()
        bw, bh, _, _ = auto_wrap_box(lbl, min_w=max(92.0, n_fs * 6.0), max_w=max(max_box_w, 230.0, n_fs * 14.8), font_size=n_fs, sublabel=it.get("sublabel"), sub_font_size=max(sub_fs, round(n_fs * 0.86, 1)))
        return bw, bh

    @staticmethod
    def _measure_synapse_receptor(sr: Dict[str, Any], r_fs: float, sub_fs: float) -> Tuple[float, float]:
        bw, bh, _, _ = auto_wrap_box(sr["label"], min_w=max(88.0, r_fs * 5.8), max_w=max(205.0, r_fs * 13.5), font_size=r_fs, sublabel=sr.get("sublabel"), sub_font_size=sub_fs)
        bw = 96.0 if 96.0 >= bw * 0.92 else max(bw, 96.0)
        bh = 42.0 if 42.0 >= bh * 0.92 else max(bh, 42.0)
        return max(bw, 60.0), bh

    @staticmethod
    def _col_lof_margins(items: List[Dict[str, Any]], slot_map: Dict[str, Tuple[int, int]], ncols: int) -> List[float]:
        lofs = [0.0] * max(1, ncols)
        for it in items:
            if it.get("lof") and it["id"] in slot_map:
                c_i = slot_map[it["id"]][0]
                if 0 <= c_i < len(lofs):
                    lofs[c_i] = 14.0
        return lofs

    def _measure_container_grid(
        self, items: List[Dict[str, Any]], max_cols: int, n_fs: float, sub_fs: float,
        max_box_w: float, row_gap: float = 34.0, col_gap: float = 34.0,
    ) -> Tuple[int, int, Dict[str, Tuple[int, int]], List[float], List[float]]:
        if not items:
            return 1, 1, {}, [120.0], [56.0]
        ncols, nrows, slot_map = self._assign_grid_items(items, max_cols=max_cols)
        col_ws, row_hs = [96.0] * ncols, [52.0] * nrows
        for it in items:
            c, r = slot_map[it["id"]]
            bw, bh = self._measure_item(it, n_fs, sub_fs, max_box_w)
            col_ws[c] = max(col_ws[c], bw)
            row_hs[r] = max(row_hs[r], bh)
        return ncols, nrows, slot_map, col_ws, row_hs

    def _place_container_items(
        self, canvas: Canvas, zone: Tuple[float, float, float, float], items: List[Dict[str, Any]],
        max_cols: int = 4, pad_left: float = 26.0, pad_right: float = 26.0,
        top_hdr: float = 38.0, row_gap: float = 32.0, min_col_gap: float = 32.0,
    ) -> List[str]:
        if not items:
            return []
        n_fs = canvas._px(6.8)
        sub_fs = max(canvas._px(6.1), round(n_fs * 0.86, 1))
        ncols, nrows, slot_map, col_ws, row_hs = self._measure_container_grid(items, max_cols, n_fs, sub_fs, max(230.0, n_fs * 14.8), row_gap)
        lof_r = self._col_lof_margins(items, slot_map, ncols)
        zx, zy, zw, zh = zone
        usable_w, usable_h = max(80.0, zw - pad_left - pad_right), max(56.0, zh - top_hdr - 18.0)

        sum_cw, sum_lof = sum(col_ws), sum(lof_r)
        need_min_w = sum_cw + sum_lof + max(0, ncols - 1) * min_col_gap
        col_centers: List[float] = []
        if ncols == 1:
            col_centers.append(zx + pad_left + max(0.0, usable_w - lof_r[0]) * 0.5)
        elif usable_w >= sum_cw + sum_lof:
            extra = max(0.0, usable_w - need_min_w)
            outer_pad = extra / (2.0 * ncols) if usable_w >= need_min_w else 0.0
            gap_c = (min_col_gap + extra / ncols) if usable_w >= need_min_w else (usable_w - sum_cw - sum_lof) / max(1, ncols - 1)
            cx_acc = zx + pad_left + outer_pad
            for c in range(ncols):
                col_centers.append(cx_acc + col_ws[c] * 0.5)
                cx_acc += col_ws[c] + lof_r[c] + gap_c
        else:
            sc = usable_w / max(1.0, sum_cw + sum_lof)
            cx_acc = zx + pad_left
            for c in range(ncols):
                col_centers.append(cx_acc + col_ws[c] * sc * 0.5)
                cx_acc += (col_ws[c] + lof_r[c]) * sc

        has_dna = any(it.get("_is_dna") for it in items)
        row_gap_eff = max(24.0 if has_dna else 0.0, (usable_h - sum(row_hs)) / max(1, nrows))
        row_centers: List[float] = []
        cy_acc = zy + top_hdr + row_gap_eff * 0.5
        for r in range(nrows):
            row_centers.append(cy_acc + row_hs[r] * 0.5)
            cy_acc += row_hs[r] + row_gap_eff

        placed: List[List[Any]] = []
        max_bw = max(230.0, n_fs * 14.8)
        for it in items:
            c, r = slot_map[it["id"]]
            bw_i, bh_i = self._measure_item(it, n_fs, sub_fs, max_bw)
            if it.get("_is_dna"):
                bw_i = max(bw_i, min(max(180.0, col_ws[c]), max(150.0, usable_w / ncols - 18.0)))
            lof_i = 14.0 if it.get("lof") else 0.0
            cx, cy = col_centers[c], row_centers[r]
            lo_x, hi_x = zx + pad_left + bw_i * 0.5, zx + zw - pad_right - bw_i * 0.5 - lof_i
            if lo_x <= hi_x:
                cx = max(lo_x, min(hi_x, cx))
            placed.append([it, cx, cy, bw_i, bh_i, lof_i])

        for _ in range(3):
            moved = False
            for i in range(len(placed)):
                for j in range(i + 1, len(placed)):
                    it_i, xi, yi, wi, hi, li = placed[i]
                    it_j, xj, yj, wj, hj, lj = placed[j]
                    v_sep = 24.0 if (it_i.get("_is_dna") or it_j.get("_is_dna")) else 18.0
                    if abs(xi - xj) < (wi + wj) * 0.5 + (li if xi <= xj else lj) + 14.0 and abs(yi - yj) < (hi + hj) * 0.5 + (24.0 if v_sep > 18.0 else 14.0):
                        moved = True
                        if abs(yi - yj) < min(hi, hj) * 0.65:
                            l_i, r_i = (i, j) if xi <= xj else (j, i)
                            _, xl, yl, wl, hl, ll = placed[l_i]
                            _, xr, _, wr, hr, lr = placed[r_i]
                            gap_n = (wl + wr) * 0.5 + ll + 16.0
                            sh = (gap_n - (xr - xl)) * 0.5
                            n_xl, n_xr = max(zx + pad_left + wl * 0.5, xl - sh), min(zx + zw - pad_right - wr * 0.5 - lr, xr + sh)
                            if n_xr - n_xl >= gap_n - 1.0:
                                placed[l_i][1], placed[r_i][1] = n_xl, n_xr
                            else:
                                placed[r_i][2] = yl + (hl + hr) * 0.5 + v_sep
                        else:
                            t_i, b_i = (i, j) if yi <= yj else (j, i)
                            placed[b_i][2] = placed[t_i][2] + (placed[t_i][4] + placed[b_i][4]) * 0.5 + v_sep
            if not moved:
                break

        eids: List[str] = []
        for it, cx, cy, bw_i, _, _ in placed:
            if it.get("_is_dna"):
                eids.append(canvas.add_dna_tss(it["id"], it["gene_label"], cx, cy, w=bw_i, species=it["species"], promoter=it["promoter"], log2fc=it.get("log2fc"), source_ref=it["source_ref"]))
            else:
                eids.append(canvas.add_node(it["id"], it["label"], cx, cy, kind=it["kind"], log2fc=it["log2fc"], is_na=it["is_na"], species=it["species"], sublabel=it["sublabel"], lof=it["lof"], aliases=it["aliases"], source_ref=it["source_ref"]))
        return eids

    def _estimate_barh_min_h(self, bp: Dict[str, Any], panel_w: float, total_w: float) -> float:
        lbls = bp["labels"]
        n = max(1, min(len(lbls), len(bp["values"])))
        t_fs, max_tw = round(max(13.98, 6.5 * total_w / 510.24), 1), max(80.0, panel_w - 28.0)
        full_title = self._norm_panel_b_title(bp["title"])
        est_tw = _estimate_text_px(full_title, t_fs) * 1.10
        if est_tw > max_tw:
            t_fs = round(max(round(max(13.12, 6.1 * total_w / 510.24), 1), t_fs * (max_tw / max(1.0, est_tw))), 1)
            est_tw = _estimate_text_px(full_title, t_fs) * 1.10
        n_tl = len(_wrap_plain_lines(full_title, t_fs, max(80.0, max_tw / 1.10))) if est_tw > max_tw else 1
        title_h = (t_fs + 26.0) + max(0, n_tl - 1) * round(t_fs * 1.25, 1)
        lbl_fs = round(max(13.22, 6.15 * total_w / 510.24), 1)
        iw = max(240.0, panel_w - 16.0)
        raw_lbl = max((_estimate_text_px(lb, lbl_fs) * 1.08 for lb in lbls[:n]), default=80.0)
        wrap_lim = max(68.0, (min(iw * 0.38, raw_lbl + 12.0) - 8.0) / 1.08)
        max_lines = max((len(_wrap_plain_lines(lb, lbl_fs, wrap_lim)) for lb in lbls[:n]), default=1)
        leg_w = 58.0 + (_estimate_text_px("Positive (Up)", lbl_fs) + _estimate_text_px("Negative (Down)", lbl_fs)) * 1.1
        if bp.get("errors") is not None:
            leg_w += 46.0 + _estimate_text_px("± SEM", lbl_fs) * 1.1
        leg_h = (2 if leg_w > iw - 14.0 else 1) * max(24.0, lbl_fs * 1.38) + 20.0
        row_h = max(lbl_fs * 1.75, max_lines * (lbl_fs * 1.26) + 12.0)
        return round(title_h + leg_h + n * row_h + (30.0 + 2.35 * lbl_fs) + 12.0, 1)

    def _render_barh_panel(
        self, canvas: Canvas, bp: Dict[str, Any],
        frame_bbox: Tuple[float, float, float, float], inner_bbox: Tuple[float, float, float, float],
    ) -> str:
        pid = bp["pid"]
        panel_id = f"panel-{pid}"
        bp_title = self._norm_panel_b_title(bp["title"])
        labels, values = list(bp["labels"]), list(bp["values"])
        n = min(len(labels), len(values))
        errs: Optional[List[float]] = bp.get("errors")
        ix, iy, iw, ih = inner_bbox
        fx, fy, fw, fh = frame_bbox
        if n == 0:
            canvas.panels.append({"id": panel_id, "kind": "pure_svg_barh", "title": bp_title, "bbox": [round(fx, 1), round(fy, 1), round(fw, 1), round(fh, 1)], "data_records": list(bp.get("data_records") or []), "source_ref": bp["source_ref"]})
            return panel_id

        lbl_fs, parts = canvas._px(6.15), []
        leg_specs = [("swatch", "#B2182B", "#7F1D1D", "Positive (Up)", f"{panel_id}-leg-pos"), ("swatch", "#2166AC", "#1E3A8A", "Negative (Down)", f"{panel_id}-leg-neg")]
        if errs is not None:
            leg_specs.append(("errbar", "#1E293B", "#1E293B", "± SEM", f"{panel_id}-leg-err"))
        leg_row_h = max(24.0, lbl_fs * 1.38)
        cur_lx, leg_row = ix + 8.0, 0
        for kind_l, col_f, col_s, ltxt, lid in leg_specs:
            icon_w = 22.0 if kind_l == "errbar" else 14.0
            item_w = icon_w + 6.0 + _estimate_text_px(ltxt, lbl_fs) * 1.10 + 18.0
            if cur_lx + item_w - 18.0 > ix + iw - 6.0 and cur_lx > ix + 10.0:
                cur_lx, leg_row = ix + 8.0, leg_row + 1
            cy_l = iy + 6.0 + leg_row * leg_row_h + leg_row_h * 0.5
            if kind_l == "swatch":
                parts.append(f'<rect x="{cur_lx:.1f}" y="{cy_l - 7:.1f}" width="14" height="14" rx="3" fill="{col_f}" stroke="{col_s}" stroke-width="0.9"/>')
            else:
                parts.append(f'<path d="M {cur_lx + 1:.1f} {cy_l:.1f} L {cur_lx + 21:.1f} {cy_l:.1f} M {cur_lx + 1:.1f} {cy_l - 5:.1f} L {cur_lx + 1:.1f} {cy_l + 5:.1f} M {cur_lx + 21:.1f} {cy_l - 5:.1f} L {cur_lx + 21:.1f} {cy_l + 5:.1f}" fill="none" stroke="{col_s}" stroke-width="1.8" stroke-linecap="round"/>')
            parts.append(f'<text id="{lid}" x="{cur_lx + icon_w + 6:.1f}" y="{cy_l + lbl_fs * 0.35:.1f}" font-size="{lbl_fs:.1f}" font-weight="600" fill="#1E293B">{_xml_escape(ltxt)}</text>')
            cur_lx += item_w

        leg_bottom = iy + 10.0 + (leg_row + 1) * leg_row_h
        parts.append(f'<line x1="{ix + 6:.1f}" y1="{leg_bottom:.1f}" x2="{ix + iw - 6:.1f}" y2="{leg_bottom:.1f}" stroke="#E2E8F0" stroke-width="1.0"/>')
        plot_top = leg_bottom + 12.0

        raw_max_lbl = max(_estimate_text_px(lb, lbl_fs) * 1.08 for lb in labels)
        max_lbl_w = min(iw * 0.38, raw_max_lbl + 12.0)
        wrapped_lbls = [_wrap_plain_lines(lb, lbl_fs, max(68.0, (max_lbl_w - 8.0) / 1.08)) for lb in labels]
        actual_lbl_w = max(_estimate_text_px(ln, lbl_fs) * 1.08 for wls in wrapped_lbls for ln in wls)
        lbl_right_x = ix + 6.0 + min(iw * 0.40, max(64.0, actual_lbl_w + 8.0))
        plot_left = lbl_right_x + 16.0

        val_strs = [f"{('0.00' if abs(values[i]) < 1e-9 else f'{values[i]:+.2f}')}" + (f" ± {errs[i]:.2f}" if errs is not None else "") for i in range(n)]
        val_ws = [_estimate_text_px(s, lbl_fs) * 1.04 for s in val_strs]
        avail_w = max(140.0, (ix + iw - 8.0) - plot_left)
        max_pos_w = max((val_ws[i] for i in range(n) if values[i] >= 0.0), default=0.0)
        max_neg_w = max((val_ws[i] for i in range(n) if values[i] < 0.0), default=0.0)
        right_val_pad = min((max_pos_w + 18.0) if max_pos_w > 0.0 else max(18.0, 2.0 * (max_neg_w + 14.0) - avail_w + 8.0), max(18.0, avail_w - 142.0))
        plot_x_max = ix + iw - 8.0 - right_val_pad
        axis_span = max(120.0, plot_x_max - plot_left)
        half_span = axis_span / 2.0
        x_zero = plot_left + half_span

        # 4. Vertical axis & centered xlabel (>= 10px below ticks, zero bottom clip!)
        tick_h = lbl_fs * 1.15
        bottom_axis_h = 28.0 + 2.30 * lbl_fs
        plot_bottom = max(plot_top + n * 34.0, iy + ih - bottom_axis_h)
        row_h = max(40.0, plot_bottom - plot_top) / n
        bar_h = min(40.0, max(16.0, row_h * 0.54))

        # 5. Symmetric diverging x-axis & clean integer ticks
        max_abs = max(0.4, max(abs(values[i]) + (errs[i] if errs is not None else 0.0) for i in range(n)))
        xlim = math.ceil((max_abs * 1.15) * 2.0) / 2.0
        if xlim < 1.0:
            ticks = [-xlim, 0.0, xlim]
        else:
            max_int = int(math.floor(xlim + 1e-9))
            chosen_step = 1
            for cand_step in (1, 2, 5, 10, 20, 50, 100):
                cticks = [float(t) for t in range(-max_int, max_int + 1) if t % cand_step == 0]
                max_tw = max((len(f"{t:g}") * lbl_fs * 0.54 for t in cticks), default=lbl_fs)
                chosen_step = cand_step
                if (cand_step / (2.0 * xlim)) * axis_span >= (max_tw + 10.0):
                    break
            ticks = [float(t) for t in range(-max_int, max_int + 1) if t % chosen_step == 0]

        def _x(val: float) -> float:
            return x_zero + (val / xlim) * half_span

        for k, tv in enumerate(ticks):
            if abs(tv) >= 1e-9:
                tx_g = _x(tv)
                parts.append(f'<line id="{panel_id}-grid-{k}" x1="{tx_g:.1f}" y1="{plot_top:.1f}" x2="{tx_g:.1f}" y2="{plot_bottom:.1f}" stroke="#E2E8F0" stroke-width="1.0" stroke-dasharray="3,3"/>')
        parts.append(f'<line id="{panel_id}-zero-axis" x1="{x_zero:.1f}" y1="{plot_top:.1f}" x2="{x_zero:.1f}" y2="{plot_bottom:.1f}" stroke="#475569" stroke-width="1.8"/>')
        parts.append(f'<line id="{panel_id}-xaxis" x1="{plot_left:.1f}" y1="{plot_bottom:.1f}" x2="{plot_x_max:.1f}" y2="{plot_bottom:.1f}" stroke="#64748B" stroke-width="1.4"/>')

        tick_lbl_y = plot_bottom + 6.0 + lbl_fs * 0.92
        for k, tv in enumerate(ticks):
            tx_g = _x(tv)
            t_txt = "0" if abs(tv) < 1e-9 else f"{tv:g}"
            parts.append(f'<line x1="{tx_g:.1f}" y1="{plot_bottom:.1f}" x2="{tx_g:.1f}" y2="{plot_bottom + 5:.1f}" stroke="#64748B" stroke-width="1.3"/>')
            parts.append(f'<text id="{panel_id}-xtick-{k}" x="{tx_g:.1f}" y="{tick_lbl_y:.1f}" text-anchor="middle" font-size="{lbl_fs:.1f}" fill="#334155">{_xml_escape(t_txt)}</text>')

        raw_xl = str(bp.get("xlabel") or "").strip()
        if raw_xl:
            if errs is None and ("±" in raw_xl or "+/-" in raw_xl):
                raw_xl = re.sub(r"\s*\(?\s*(?:±|\+/-)\s*.*$", "", raw_xl).strip() or "log2FC"
            xlabel_y = plot_bottom + 18.0 + tick_h + lbl_fs * 0.92
            parts.append(f'<text id="{panel_id}-xlabel" x="{x_zero:.1f}" y="{xlabel_y:.1f}" text-anchor="middle" font-size="{lbl_fs:.1f}" font-weight="600" fill="#0F172A">{_xml_escape(raw_xl)}</text>')

        # 6. Bars, error bars, right-aligned y-labels, and zero-collision value annotations
        line_h = lbl_fs * 1.24
        cap_h = min(10.0, bar_h * 0.42)
        for i in range(n):
            cy = plot_top + (i + 0.5) * row_h
            v, e = values[i], (errs[i] if errs is not None else 0.0)
            x_val, err_px = _x(v), (e / xlim) * half_span

            wlines = wrapped_lbls[i]
            fy_l = cy - (len(wlines) - 1) * line_h / 2.0 + lbl_fs * 0.35
            tspans = "".join(f'<tspan x="{lbl_right_x:.1f}" y="{fy_l + li * line_h:.1f}">{_xml_escape(ls)}</tspan>' for li, ls in enumerate(wlines))
            parts.append(f'<text id="{panel_id}-ylbl-{i}" text-anchor="end" font-size="{lbl_fs:.1f}" font-weight="600" fill="#0F172A">{tspans}</text>')

            if v >= 0.0:
                bx, bw, bfill, bstroke, vcol = x_zero, max(1.5, x_val - x_zero), "#B2182B", "#7F1D1D", "#7F1D1D"
            else:
                bx, bw, bfill, bstroke, vcol = x_val, max(1.5, x_zero - x_val), "#2166AC", "#1E3A8A", "#1E3A8A"
            parts.append(f'<rect id="{panel_id}-bar-{i}" x="{bx:.1f}" y="{cy - bar_h / 2:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" rx="3" fill="{bfill}" stroke="{bstroke}" stroke-width="0.9"/>')

            if errs is not None and e > 1e-9:
                x_lo, x_hi = x_val - err_px, x_val + err_px
                d_err = (
                    f"M {x_lo:.1f} {cy:.1f} L {x_hi:.1f} {cy:.1f} "
                    f"M {x_lo:.1f} {cy - cap_h / 2:.1f} L {x_lo:.1f} {cy + cap_h / 2:.1f} "
                    f"M {x_hi:.1f} {cy - cap_h / 2:.1f} L {x_hi:.1f} {cy + cap_h / 2:.1f}"
                )
                parts.append(f'<path d="{d_err}" fill="none" stroke="#FFFFFF" stroke-width="3.2" stroke-linecap="round" opacity="0.65"/>')
                parts.append(f'<path id="{panel_id}-err-{i}" d="{d_err}" fill="none" stroke="#0F172A" stroke-width="1.6" stroke-linecap="round"/>')

            if v >= 0.0:
                v_tx, v_anch = x_val + err_px + 12.0, "start"
                if v_tx + val_ws[i] > (ix + iw - 4.0) and (x_zero - 8.0 - val_ws[i]) >= plot_left:
                    v_tx, v_anch = x_zero - 8.0, "end"
            else:
                v_tx, v_anch = max(x_zero + 8.0, x_val + err_px + 12.0), "start"
            parts.append(f'<text id="{panel_id}-val-{i}" x="{v_tx:.1f}" y="{cy + lbl_fs * 0.35:.1f}" text-anchor="{v_anch}" font-size="{lbl_fs:.1f}" font-weight="600" fill="{vcol}">{_xml_escape(val_strs[i])}</text>')

        canvas.raw("layer-panels", f'<g id="{panel_id}">{"".join(parts)}</g>')
        records = bp.get("data_records")
        if records is None:
            records = [
                ({"label": labels[i], "value": values[i], "error": errs[i]} if errs is not None else {"label": labels[i], "value": values[i]})
                for i in range(n)
            ]
        canvas.panels.append({"id": panel_id, "kind": "pure_svg_barh", "title": bp_title, "bbox": [round(fx, 1), round(fy, 1), round(fw, 1), round(fh, 1)], "data_records": records, "source_ref": bp["source_ref"]})
        return panel_id

    def _order_cleft_items(self, ci: List[Dict[str, Any]]) -> None:
        auto = [it for it in ci if it.get("row") is None]
        if len(auto) <= 1:
            return
        rk = {"metabolite": 0, "protein": 1, "enzyme": 1, "complex": 1, "kinase": 1, "cytokine": 2, "drug": 3}
        by_id, d_ord = {it["id"]: it for it in auto}, {it["id"]: i for i, it in enumerate(auto)}
        topo, _, _, comps = self._graph_topo_comps(set(by_id), d_ord)
        tpos = {u: i for i, u in enumerate(topo)}
        blocks = sorted((min(rk.get(str(by_id[u].get("kind", "")), 4) for u in cp), min(d_ord[u] for u in cp), sorted(cp, key=tpos.__getitem__)) for cp in comps)
        used_r, nr = {int(it["row"]) for it in ci if it.get("row") is not None}, 0
        for _, _, oc in blocks:
            for u in oc:
                while nr in used_r:
                    nr += 1
                by_id[u]["row"] = nr
                if by_id[u].get("col") is None:
                    by_id[u]["col"] = 0
                used_r.add(nr); nr += 1

    def build_canvas(self) -> Canvas:
        all_items = list(self._nodes) + [dict(d, _is_dna=True) for d in self._dna_loci]
        by_container: Dict[str, List[Dict[str, Any]]] = {}
        for it in all_items:
            by_container.setdefault(it["in_"], []).append(it)

        margin = 44.0 if self.layout == "multi_cell" else 36.0
        has_right_panel = bool(self._right_panel or self._right_barh_panels)
        right_panel_w = max([float(self._right_panel["width_px"])] if self._right_panel else [0.0], default=0.0)
        for bp in self._right_barh_panels:
            right_panel_w = max(right_panel_w, float(bp["width_px"]))
        right_w = (right_panel_w + 22.0) if has_right_panel else 0.0

        def _px_est(pt: float, w_est: float) -> float:
            return round(max(pt * 2.15, pt * w_est / 510.24), 1)

        band_heights, band_org_widths, band_left_widths, cell_idx_map = {}, {}, {}, {}
        arch_edge_indices: set[int] = set()
        arch_corridor_h, syn_top_off, syn_stride = 0.0, 82.0, 92.0
        pl_cell, pr_cell, cleft_items_map, cleft_widths, cleft_tops_rel = {}, {}, [], [], []
        if self.layout == "multi_cell" and self._cells:
            n_cells = len(self._cells)
            for idx, cell in enumerate(self._cells):
                cid = cell["id"]
                for it in by_container.get(cid, []) + by_container.get(f"{cid}_nucleus", []):
                    cell_idx_map[it["id"]] = float(idx)
                for sr in self._synapse_receptors:
                    if sr["cell_id"] == cid:
                        cell_idx_map[sr["id"]] = float(idx)
                if idx < n_cells - 1:
                    ci = [dict(it) for it in list(by_container.get(f"cleft_{idx}", [])) + (list(by_container.get("extracellular", [])) + list(by_container.get("synapse", [])) if idx == 0 else [])]
                    self._order_cleft_items(ci)
                    cleft_items_map.append(ci)
                    for it in ci:
                        cell_idx_map[it["id"]] = idx + 0.5
            arch_edge_indices = {i for i, ed in enumerate(self._edges) if ed["src"] in cell_idx_map and ed["dst"] in cell_idx_map and abs(cell_idx_map[ed["src"]] - cell_idx_map[ed["dst"]]) >= 1.5}

            syn_by_id = {sr["id"]: sr for sr in self._synapse_receptors}
            used_side_rows: Dict[Tuple[str, str], set[int]] = {}
            for sr in self._synapse_receptors:
                if sr.get("row") is not None:
                    used_side_rows.setdefault((sr["cell_id"], sr["side"]), set()).add(int(sr["row"]))
            for sr in self._synapse_receptors:
                if sr.get("row") is not None:
                    continue
                taken, paired_r = used_side_rows.setdefault((sr["cell_id"], sr["side"]), set()), None
                for ed in self._edges:
                    other = ed["dst"] if ed["src"] == sr["id"] else (ed["src"] if ed["dst"] == sr["id"] else None)
                    if other in syn_by_id and syn_by_id[other].get("row") is not None and int(syn_by_id[other]["row"]) not in taken:
                        paired_r = int(syn_by_id[other]["row"])
                        break
                if paired_r is None:
                    paired_r = 0
                    while paired_r in taken:
                        paired_r += 1
                sr["row"] = paired_r
                taken.add(paired_r)

            cleft_srs_map = [[sr for sr in self._synapse_receptors if (sr["cell_id"] == self._cells[i]["id"] and sr["side"] == "right") or (sr["cell_id"] == self._cells[i + 1]["id"] and sr["side"] == "left")] for i in range(max(0, n_cells - 1))]
            total_w = max(1360.0, 2 * margin + n_cells * 420.0 + max(0, n_cells - 1) * 230.0 + right_w)
            cell_widths: List[float] = []
            max_cyto_h, max_nuc_h, body_h, main_w = 260.0, 0.0, 460.0, 1200.0
            for _pass in range(18):
                n_fs = _px_est(6.8, total_w)
                sub_fs = max(_px_est(6.1, total_w), round(n_fs * 0.86, 1))
                r_fs, r_sub_fs, c_fs = _px_est(6.2, total_w), _px_est(6.0, total_w), _px_est(6.4, total_w)
                max_box_w = max(230.0, n_fs * 14.8)
                rec_dims = {sr["id"]: self._measure_synapse_receptor(sr, r_fs, r_sub_fs) for sr in self._synapse_receptors}
                max_rec_h = max((d[1] for d in rec_dims.values()), default=42.0)
                syn_top_off = round(max(82.0, _px_est(6.2, total_w) + 18.0 + max_rec_h * 0.5 + 16.0), 1)
                syn_stride = round(max(92.0, max_rec_h + 26.0), 1)

                cell_widths, pl_cell, pr_cell = [], {}, {}
                max_cyto_h, max_nuc_h = 260.0, 0.0
                for cell in self._cells:
                    cid = cell["id"]
                    lsrs = [sr for sr in self._synapse_receptors if sr["cell_id"] == cid and sr["side"] == "left"]
                    rsrs = [sr for sr in self._synapse_receptors if sr["cell_id"] == cid and sr["side"] == "right"]
                    pl = round(max(72.0, max(rec_dims[sr["id"]][0] * 0.5 for sr in lsrs) + 14.0), 1) if lsrs else 26.0
                    pr = round(max(72.0, max(rec_dims[sr["id"]][0] * 0.5 for sr in rsrs) + 14.0), 1) if rsrs else 26.0
                    pl_cell[cid], pr_cell[cid] = pl, pr
                    c_items = by_container.get(cid, [])
                    _, _, c_smap, cws, rhs = self._measure_container_grid(c_items, 2, n_fs, sub_fs, max_box_w)
                    c_lofs = self._col_lof_margins(c_items, c_smap, len(cws))
                    cw_need = max(340.0, self._grid_w(cws, c_lofs, 32.0) + pl + pr + 36.0, _estimate_text_px(cell["label"], c_fs) * 1.10 + 56.0)
                    cyto_h_need = 46.0 + sum(rhs) + len(rhs) * 34.0 + 24.0
                    if cell["has_nucleus"]:
                        n_items = by_container.get(f"{cid}_nucleus", [])
                        _, _, n_smap, ncws, nrhs = self._measure_container_grid(n_items, 3, n_fs, sub_fs, max_box_w)
                        n_lofs = self._col_lof_margins(n_items, n_smap, len(ncws))
                        cw_need = max(cw_need, self._grid_w(ncws, n_lofs, 32.0) + 104.0)
                        max_nuc_h = max(max_nuc_h, max(150.0, (_px_est(6.0, total_w) + 56.0) + sum(nrhs) + max(1, len(nrhs)) * 28.0 + 20.0))
                        if lsrs or rsrs:
                            sr_bot = max(syn_top_off + int(sr["row"]) * syn_stride + rec_dims[sr["id"]][1] * 0.5 for sr in lsrs + rsrs)
                            cyto_h_need = max(cyto_h_need, sr_bot + 16.0)
                    cell_widths.append(round(cw_need, 1))
                    max_cyto_h = max(max_cyto_h, cyto_h_need)

                cleft_widths, cleft_tops_rel, max_cleft_h = [], [], 0.0
                for ci_idx in range(max(0, n_cells - 1)):
                    c_srs, c_its = cleft_srs_map[ci_idx], cleft_items_map[ci_idx]
                    l_hw = max((rec_dims[sr["id"]][0] * 0.5 for sr in c_srs if sr["side"] == "right"), default=0.0)
                    r_hw = max((rec_dims[sr["id"]][0] * 0.5 for sr in c_srs if sr["side"] == "left"), default=0.0)
                    rec_cl = (max(0.0, l_hw - 6.0) + max(0.0, r_hw - 6.0) + 52.0) if (l_hw > 0 or r_hw > 0) else 0.0
                    if c_its:
                        _, _, cl_sm, cl_cws, cl_rhs = self._measure_container_grid(c_its, 1, n_fs, sub_fs, max_box_w)
                        cl_lofs = self._col_lof_margins(c_its, cl_sm, len(cl_cws))
                        it_cl = max(cl_cws) + max(cl_lofs) + 48.0
                    else:
                        cl_rhs, it_cl = [], 0.0
                    base_cl = 230.0 if (c_its or c_srs) else 140.0
                    cleft_widths.append(round(max(base_cl, rec_cl, it_cl), 1))
                    if c_srs:
                        max_sr_bot = max(syn_top_off + int(sr["row"]) * syn_stride + rec_dims[sr["id"]][1] * 0.5 for sr in c_srs)
                        cl_top = round(max_sr_bot + 38.0, 1)  # + top_hdr 14 -> node top >= max_sr_bot + 52px!
                    else:
                        cl_top = 24.0
                    cleft_tops_rel.append(cl_top)
                    if c_its:
                        max_cleft_h = max(max_cleft_h, cl_top + 14.0 + sum(cl_rhs) + max(0, len(cl_rhs) - 1) * 30.0 + 30.0)

                syn_rows = max((int(sr["row"]) + 1 for sr in self._synapse_receptors), default=1)
                syn_h_need = syn_top_off + max(0, syn_rows - 1) * syn_stride + max_rec_h * 0.5 + 32.0
                body_h = max(460.0, max_cyto_h + (max_nuc_h + 18.0 if max_nuc_h > 0 else 28.0), syn_h_need, max_cleft_h)
                main_w = sum(cell_widths) + sum(cleft_widths)
                if self._right_barh_panels:
                    t_fs_p = _px_est(6.5, max(1240.0, 2 * margin + main_w + right_w))
                    for bp in self._right_barh_panels:
                        right_panel_w = max(right_panel_w, min(660.0, round(_estimate_text_px(bp["title"], t_fs_p) * 1.08 + 34.0, 1)))
                    right_w = right_panel_w + 22.0
                new_w = max(1240.0, round(2 * margin + main_w + right_w, 1))
                if abs(new_w - total_w) < 1.5 or new_w >= 3400.0:
                    total_w = min(3400.0, new_w)
                    break
                total_w = new_w
            if arch_edge_indices:
                arch_badge_h = round(_px_est(6.1, total_w) * 1.62, 1)
                arch_corridor_h = round(max(64.0, 24.0 + 16.0 * (len(arch_edge_indices) - 1) + arch_badge_h * 0.65 + 16.0), 1)
        else:
            if not self._bands:
                self.band("main", "Pathway", kind="cytosol")
            orgs_by_band: Dict[str, List[Dict[str, Any]]] = {}
            for org in self._organelles:
                orgs_by_band.setdefault(org["in_band"], []).append(org)

            # 2-pass exact width & band-height convergence using real wrapped box sizes + LOF badge margins!
            est_cols = 3
            for b in self._bands:
                nc, _, _ = self._assign_grid_items(by_container.get(b["id"], []), max_cols=4)
                est_cols = max(est_cols, nc + (1 if orgs_by_band.get(b["id"]) else 0))
            est_main_w = max(860.0 if has_right_panel else 1160.0, min(1160.0 if has_right_panel else 1360.0, est_cols * 255.0))
            main_w = est_main_w
            total_w = 2 * margin + main_w + right_w
            for _pass in range(2):
                n_fs = _px_est(6.8, total_w)
                sub_fs = max(_px_est(6.1, total_w), round(n_fs * 0.86, 1))
                max_box_w = max(230.0, n_fs * 14.8)
                o_fs = _px_est(6.0, total_w)
                needed_main_w = est_main_w
                band_heights, band_org_widths, band_left_widths = {}, {}, {}
                for b in self._bands:
                    bid = b["id"]
                    band_orgs = orgs_by_band.get(bid, [])
                    b_items = by_container.get(bid, [])
                    _, _, b_smap, cws, rhs = self._measure_container_grid(b_items, 3 if band_orgs else 4, n_fs, sub_fs, max_box_w)
                    b_lofs = self._col_lof_margins(b_items, b_smap, len(cws))
                    left_w_need = self._grid_w(cws, b_lofs, 40.0) + 68.0
                    org_w_need, org_h_total = 0.0, 0.0
                    for org in band_orgs:
                        o_items = by_container.get(org["id"], [])
                        _, _, o_smap, ocws, orhs = self._measure_container_grid(o_items, 2, n_fs, sub_fs, max_box_w)
                        o_lofs = self._col_lof_margins(o_items, o_smap, len(ocws))
                        ow_i = max(265.0, self._grid_w(ocws, o_lofs, 34.0) + 56.0, _estimate_text_px(org["label"], o_fs) * 1.08 + 38.0)
                        org_w_need = max(org_w_need, ow_i)
                        org_h_total += max(116.0, (o_fs + 26.0) + sum(orhs) + len(orhs) * 36.0 + 18.0)
                    if band_orgs:
                        band_org_widths[bid] = org_w_need
                        band_left_widths[bid] = self._grid_w(cws, b_lofs, 32.0) + 56.0
                        org_h_total += 10.0 * (len(band_orgs) - 1) + 46.0
                        needed_main_w = max(needed_main_w, left_w_need + org_w_need + 26.0)
                    else:
                        needed_main_w = max(needed_main_w, left_w_need)
                    hdr_pad = (o_fs + 56.0) if b["kind"] == "nucleus" else (_px_est(6.2, total_w) + 38.0)
                    band_heights[bid] = max(116.0, hdr_pad + sum(rhs) + len(rhs) * 36.0 + 20.0, org_h_total)
                main_w = max(920.0 if has_right_panel else 1160.0, min(1320.0 if has_right_panel else 1520.0, needed_main_w))
                if self._right_barh_panels:
                    t_fs_p = _px_est(6.5, 2 * margin + main_w + right_w)
                    for bp in self._right_barh_panels:
                        right_panel_w = max(right_panel_w, min(660.0, round(_estimate_text_px(bp["title"], t_fs_p) * 1.08 + 34.0, 1)))
                    right_w = right_panel_w + 22.0
                total_w = 2 * margin + main_w + right_w

        # Exact pre-measured header_h, right-panel minimum height, state_h, and generous legend_h
        probe_canvas = Canvas(width=total_w, height=800.0, title=self.title, subtitle=self.subtitle, case_id=self.case_id)
        header_h = probe_canvas.header_bottom_y

        right_specs: List[Tuple[str, Dict[str, Any]]] = [("barh", bp) for bp in self._right_barh_panels]
        if self._right_panel:
            right_specs.append(("mpl", self._right_panel))
        min_right_h = 0.0
        if right_specs:
            min_hs_r = [
                (self._estimate_barh_min_h(spec, right_panel_w, total_w) if rkind == "barh" else 360.0)
                for rkind, spec in right_specs
            ]
            min_right_h = sum(min_hs_r) + 14.0 * max(0, len(min_hs_r) - 1)

        state_h = 0.0
        sc_wrapped: List[Tuple[Dict[str, Any], List[str]]] = []
        if self._state_cards:
            n_sc = len(self._state_cards)
            sc_w = (total_w - 2 * margin - 18.0 * (n_sc - 1)) / n_sc
            sc_t_fs = probe_canvas._px(6.5)
            sc_b_fs = probe_canvas._px(6.1)
            max_lines = 1
            for sc in self._state_cards:
                lines_all: List[str] = []
                for bul in sc["bullets"][:4]:
                    wls = _wrap_plain_lines(f"• {bul}", sc_b_fs, max(80.0, (sc_w - 40.0) / 1.06))
                    lines_all.extend(wls)
                max_lines = max(max_lines, len(lines_all))
                sc_wrapped.append((sc, lines_all))
            state_h = round(sc_t_fs + 24.0 + max_lines * (sc_b_fs * 1.45) + 16.0, 1)

        leg_row_h = max(28.0, round(probe_canvas._px(5.6) * 1.95, 1))
        legend_reserve_h = round(26.0 + 2.0 * leg_row_h, 1)

        if self.layout == "multi_cell" and self._cells:
            main_body_h = max(arch_corridor_h + body_h, min_right_h)
            total_h = header_h + main_body_h + (state_h + 20.0 if state_h else 0.0) + legend_reserve_h + 36.0
        else:
            mem_map = {m["after_band"]: m for m in self._membranes}
            mem_gap = max(36.0, probe_canvas._px(5.6) + 24.0)
            panel_a_hdr_h = round(max(22.0, probe_canvas._px(6.5) + 20.0), 1) if has_right_panel else 0.0
            total_bands_h = panel_a_hdr_h + sum(band_heights.values()) + len(self._membranes) * mem_gap + max(0, len(self._bands) - 1) * 16.0
            total_h = header_h + max(total_bands_h, min_right_h) + (state_h + 20.0 if state_h else 0.0) + legend_reserve_h + 36.0

        canvas = Canvas(width=total_w, height=total_h, title=self.title, subtitle=self.subtitle, case_id=self.case_id, source_refs=self.source_refs, quant_vlim=self.quant_vlim)
        if self.layout == "multi_cell":
            canvas._is_multi_cell = True
        if has_right_panel:
            setattr(canvas, "_panel_a_right", round(margin + main_w, 1))
        header_h = canvas.header_bottom_y
        top_hdr_comp = canvas._px(6.2) + 18.0
        panel_a_bottom_y = header_h + 360.0
        cells_top_y = header_h + arch_corridor_h

        if self.layout == "multi_cell" and self._cells:
            cell_rects: Dict[str, Tuple[float, float, float, float]] = {}
            cur_x = margin
            for idx, cell in enumerate(self._cells):
                cid = cell["id"]
                cw = cell_widths[idx]
                outer_x = cur_x
                inner = canvas.add_cell(cid, cell["label"], outer_x, cells_top_y, cw, body_h, kind=cell["kind"])
                cell_rects[cid] = (outer_x, cells_top_y, cw, body_h)
                pl, pr = pl_cell[cid], pr_cell[cid]
                if cell["has_nucleus"]:
                    nuc_h = max_nuc_h if max_nuc_h > 0 else 155.0
                    cyto_zone = (inner[0], inner[1], inner[2], inner[3] - nuc_h - 14.0)
                    nuc_id = f"{cid}_nucleus"
                    nuc_zone = canvas.add_organelle(nuc_id, cell["nucleus_label"], inner[0] + 8, inner[1] + inner[3] - nuc_h, inner[2] - 16, nuc_h - 4, kind="nucleus")
                    self._place_container_items(canvas, cyto_zone, by_container.get(cid, []), max_cols=2, pad_left=pl, pad_right=pr, top_hdr=top_hdr_comp)
                    self._place_container_items(canvas, nuc_zone, by_container.get(nuc_id, []), max_cols=3, pad_left=20.0, pad_right=20.0, top_hdr=12.0)
                else:
                    self._place_container_items(canvas, inner, by_container.get(cid, []), max_cols=2, pad_left=pl, pad_right=pr, top_hdr=top_hdr_comp)
                if idx < n_cells - 1:
                    cl_w = cleft_widths[idx]
                    cl_top = cleft_tops_rel[idx]
                    cleft_zone = (outer_x + cw + 4.0, cells_top_y + cl_top, cl_w - 8.0, max(64.0, body_h - cl_top - 12.0))
                    self._place_container_items(canvas, cleft_zone, cleft_items_map[idx], max_cols=1, pad_left=8.0, pad_right=8.0, top_hdr=14.0)
                    cur_x += cw + cl_w
                else:
                    cur_x += cw

            # Place vertical-membrane straddling synapse receptors!
            for sr in self._synapse_receptors:
                cr = cell_rects.get(sr["cell_id"])
                if not cr:
                    continue
                ox, oy, ow, oh = cr
                rx = (ox + ow - 6.0) if sr["side"] == "right" else (ox + 6.0)
                ry = oy + syn_top_off + int(sr["row"]) * syn_stride
                canvas.add_receptor(
                    sr["id"], sr["label"], rx, ry, kind=sr["kind"], orientation="horizontal", w=96.0, h=42.0,
                    log2fc=sr.get("log2fc"), is_na=sr.get("is_na", False), sublabel=sr.get("sublabel"),
                    lof=sr.get("lof", False), aliases=sr.get("aliases"), source_ref=sr["source_ref"],
                )

            panel_a_bottom_y = cells_top_y + body_h
            cur_y = cells_top_y + body_h + 18.0
        else:
            cur_y = header_h
            if has_right_panel:
                pa_fs = canvas._px(6.5)
                has_cjk_t = any("\u4e00" <= ch <= "\u9fff" for ch in (self.title or ""))
                pa_title = "Panel A: 机制通路 / Mechanism" if has_cjk_t else "Panel A: Pathway Mechanism"
                canvas.raw(
                    "layer-panels",
                    f'<text id="lbl-panel-a" x="{margin + 2:.1f}" y="{header_h + pa_fs + 9.0:.1f}" font-size="{pa_fs:.1f}" font-weight="700" fill="#0F172A">{_xml_escape(pa_title)}</text>',
                )
                canvas._placed_badges.append((margin, header_h + 5.0, _estimate_text_px(pa_title, pa_fs) + 10.0, pa_fs * 1.45))
                cur_y = header_h + round(max(22.0, pa_fs + 20.0), 1)
            mem_y_map: Dict[str, Tuple[float, float, float, str]] = {}
            mem_gap = max(36.0, canvas._px(5.6) + 24.0)

            o_fs_v = canvas._px(6.0)
            top_pad_n = o_fs_v + 16.0
            for b in self._bands:
                bid = b["id"]
                bh = band_heights[bid]
                if b["kind"] == "nucleus":
                    th_in, z_eff = 12.0, (margin + 10.0, cur_y + top_pad_n, max(20.0, main_w - 20.0), max(20.0, bh - top_pad_n - 8.0))
                else:
                    th_in, z_eff = top_hdr_comp, (margin, cur_y, main_w, bh)

                band_orgs = orgs_by_band.get(bid, [])
                if band_orgs:
                    org_w_need = max(265.0, band_org_widths.get(bid, 265.0))
                    left_min_w = band_left_widths.get(bid, 180.0)
                    org_w = min(max(org_w_need, main_w - left_min_w - 20.0), max(org_w_need, main_w * 0.31), max(265.0, main_w - 180.0))
                    left_zone = (z_eff[0], z_eff[1], z_eff[2] - org_w - 18.0, z_eff[3])
                    band_eids = self._place_container_items(canvas, left_zone, by_container.get(bid, []), max_cols=3, top_hdr=th_in, min_col_gap=32.0)
                    ox = margin + main_w - org_w - 10.0
                    oh_each = (bh - top_hdr_comp - 14.0 - 10.0 * (len(band_orgs) - 1)) / len(band_orgs)
                    oy = cur_y + top_hdr_comp + 4.0
                    for org in band_orgs:
                        oh_i = max(104.0, oh_each)
                        oz = (ox + 10.0, oy + top_pad_n, max(20.0, org_w - 20.0), max(20.0, oh_i - top_pad_n - 8.0))
                        oeids = self._place_container_items(canvas, oz, by_container.get(org["id"], []), max_cols=2, pad_left=16.0, pad_right=16.0, top_hdr=10.0, min_col_gap=34.0)
                        max_ob = max((canvas.entities[e]["bbox"][1] + canvas.entities[e]["bbox"][3] for e in oeids if e in canvas.entities), default=0.0)
                        if max_ob > oy + oh_i - 16.0:
                            oh_i = round(max_ob - oy + 16.0, 1)
                        canvas.add_organelle(org["id"], org["label"], ox, oy, org_w, oh_i, kind=org["kind"])
                        band_eids.extend(oeids)
                        oy += oh_i + 10.0
                    bh = max(bh, round((oy - 10.0) - cur_y + 14.0, 1))
                else:
                    band_eids = self._place_container_items(canvas, z_eff, by_container.get(bid, []), max_cols=4, top_hdr=th_in, min_col_gap=32.0)

                max_eb = max((canvas.entities[e]["bbox"][1] + canvas.entities[e]["bbox"][3] for e in band_eids if e in canvas.entities), default=0.0)
                if max_eb > cur_y + bh - 20.0:
                    bh = round(max_eb - cur_y + 20.0, 1)
                if b["kind"] == "nucleus":
                    canvas.add_organelle(bid, b["label"], margin, cur_y, main_w, bh, kind="nucleus")
                else:
                    canvas.add_compartment(bid, b["label"], margin, cur_y, main_w, bh, kind=b["kind"], dashed=b["dashed"])

                panel_a_bottom_y = cur_y + bh
                cur_y += bh + 8.0
                if bid in mem_map:
                    mm = mem_map[bid]
                    my = cur_y + mem_gap * 0.45
                    canvas.add_membrane(mm["id"], margin, my, margin + main_w, my, thickness=20.0, label=None)
                    mem_y_map[mm["id"]] = (margin, main_w, my, mm["label"])
                    cur_y += mem_gap
                else:
                    cur_y += 8.0

            by_mem: Dict[str, List[Dict[str, Any]]] = {}
            for r in self._receptors:
                by_mem.setdefault(r["on"], []).append(r)
            for mid, (mx, mw, my, mlabel) in mem_y_map.items():
                rlist = by_mem.get(mid, [])
                if rlist and all(r.get("col") is None for r in rlist):
                    def _rec_x(rec_obj: Dict[str, Any]) -> float:
                        rid0 = rec_obj["id"]
                        xs = [canvas.entities[nb]["center"][0] for ed in self._edges for nb in ([ed["dst"]] if ed["src"] == rid0 else ([ed["src"]] if ed["dst"] == rid0 else [])) if nb in canvas.entities]
                        return sum(xs) / len(xs) if xs else mx + mw / 2.0
                    rlist = sorted(rlist, key=_rec_x)
                n_r, rec_spans = len(rlist), []
                for idx, rec in enumerate(rlist):
                    c_idx = rec["col"] if rec.get("col") is not None else idx
                    denom = max(n_r, max((x["col"] for x in rlist if x.get("col") is not None), default=0) + 1)
                    rcx = mx + 64.0 + max(60.0, mw - 128.0) * ((c_idx + 0.5) / max(1, denom))
                    rid = canvas.add_receptor(rec["id"], rec["label"], rcx, my, kind=rec["kind"], orientation="vertical", log2fc=rec.get("log2fc"), is_na=rec.get("is_na", False), sublabel=rec.get("sublabel"), lof=rec.get("lof", False), aliases=rec.get("aliases"), source_ref=rec["source_ref"])
                    rb = canvas.entities[rid]["bbox"]
                    rec_spans.append((rb[0] - 8.0, rb[0] + rb[2] + 8.0))
                if mlabel:
                    m_fs = canvas._px(6.1)
                    lw_m, ly_m = _estimate_text_px(mlabel, m_fs) + 10.0, my - 15.0
                    cands = [(mx + 12.0, mx + 12.0 + lw_m, mx + 12.0, "start"), (mx + mw - 12.0 - lw_m, mx + mw - 12.0, mx + mw - 12.0, "end")]
                    pts_x = sorted([mx + 8.0] + [v for sp in rec_spans for v in sp] + [mx + mw - 8.0])
                    for gi in range(0, len(pts_x) - 1, 2):
                        if pts_x[gi + 1] - pts_x[gi] >= lw_m + 6.0:
                            gc = (pts_x[gi] + pts_x[gi + 1]) / 2.0
                            cands.append((gc - lw_m / 2.0, gc + lw_m / 2.0, gc, "middle"))
                    for x0_c, x1_c, tx_c, anch in cands:
                        crect = (x0_c, ly_m - m_fs, x1_c - x0_c, m_fs * 1.3)
                        if not any(not (x1_c <= rs[0] or x0_c >= rs[1]) for rs in rec_spans) and not any(_rect_intersects(crect, tuple(e["bbox"]), pad=4.0) for e in canvas.entities.values()):
                            canvas.raw("layer-membrane", f'<text id="lbl-membrane-{mid}" x="{tx_c:.1f}" y="{ly_m:.1f}" text-anchor="{anch}" font-size="{m_fs:.1f}" font-weight="600" fill="#92400E">{_xml_escape(mlabel)}</text>')
                            canvas._placed_badges.append(crect)
                            break

        if right_specs:
            px, avail_ph = margin + main_w + 20.0, max(min_right_h, panel_a_bottom_y - header_h)
            if len(right_specs) == 1:
                heights_r = [avail_ph]
            else:
                base_hs = [(self._estimate_barh_min_h(spec, right_panel_w, total_w) if rkind == "barh" else 360.0) for rkind, spec in right_specs]
                extra_ph = max(0.0, avail_ph - sum(base_hs) - 14.0 * (len(base_hs) - 1))
                heights_r = [bh_r + extra_ph / len(base_hs) for bh_r in base_hs]
            py_cur = header_h
            for (rkind, spec), ph_i in zip(right_specs, heights_r):
                p_title = self._norm_panel_b_title(spec["title"]) if rkind == "barh" else spec["title"]
                inner_p = canvas.add_panel_frame(spec["pid"], p_title, px, py_cur, right_panel_w, ph_i)
                if rkind == "barh":
                    self._render_barh_panel(canvas, spec, (px, py_cur, right_panel_w, ph_i), inner_p)
                else:
                    canvas.embed_matplotlib_panel(spec["pid"], spec["fig"], inner_p[0], inner_p[1], inner_p[2], inner_p[3], data_records=spec["data_records"], source_ref=spec["source_ref"])
                canvas._placed_badges.append((px - 4.0, py_cur, right_panel_w + 8.0, ph_i))
                py_cur += ph_i + 14.0
            cur_y = max(cur_y, header_h + avail_ph + 16.0)

        if sc_wrapped:
            n_sc = len(sc_wrapped)
            sc_w, sc_t_fs, sc_b_fs, sx = (total_w - 2 * margin - 18.0 * (n_sc - 1)) / n_sc, canvas._px(6.5), canvas._px(6.1), margin
            for idx, (sc, lines_all) in enumerate(sc_wrapped):
                is_tr = sc["kind"] != "untreated"
                fill, stroke, tcol = ("#ECFDF5", "#047857", "#065F46") if is_tr else ("#FEF2F2", "#B91C1C", "#991B1B")
                lines_xml = [f'<rect x="{sx:.1f}" y="{cur_y:.1f}" width="{sc_w:.1f}" height="{state_h:.1f}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>', f'<text x="{sx + 14:.1f}" y="{cur_y + sc_t_fs + 10:.1f}" font-size="{sc_t_fs:.1f}" font-weight="700" fill="{tcol}">{_xml_escape(sc["title"])}</text>']
                by = cur_y + sc_t_fs + 24.0 + sc_b_fs * 0.9
                for bln in lines_all:
                    lines_xml.append(f'<text x="{sx + 16:.1f}" y="{by:.1f}" font-size="{sc_b_fs:.1f}" fill="#1E293B">{_xml_escape(bln)}</text>')
                    by += sc_b_fs * 1.45
                canvas.raw("layer-panels", f'<g id="state-card-{idx}">{"".join(lines_xml)}</g>')
                sx += sc_w + 18.0
            cur_y += state_h + 18.0

        for cf in self._cofactors:
            ent = canvas.entities.get(cf["near_node"])
            if ent:
                ex, ey, ew, eh = ent["bbox"]
                side = cf["side"]
                if has_right_panel and side == "right":
                    cf_est = max(_estimate_text_px(cf["from_label"], canvas._px(6.1)), _estimate_text_px(cf["to_label"], canvas._px(6.1))) + 46.0
                    if (ex + ew + cf_est) > (margin + main_w - 4.0) and (ex - cf_est) > (margin + 4.0):
                        side = "left"
                canvas.add_cofactor_arc(cf["id"], (ex + ew + 18.0) if side == "right" else (ex - 18.0), ey + eh / 2.0, cf["from_label"], cf["to_label"], side=side, radius=22.0)

        arch_slot = 0
        for ed_i, ed in enumerate(self._edges):
            if ed["src"] in canvas.entities and ed["dst"] in canvas.entities:
                if ed_i in arch_edge_indices:
                    canvas.add_arch_edge(ed["src"], ed["dst"], arch_y=cells_top_y - 24.0 - 16.0 * arch_slot, polarity=ed["polarity"], ptm=ed["ptm"], directness=ed["directness"], label=ed["label"], source_ref=ed["source_ref"])
                    arch_slot += 1
                else:
                    canvas.add_edge(ed["src"], ed["dst"], polarity=ed["polarity"], ptm=ed["ptm"], directness=ed["directness"], label=ed["label"], curve=ed["curve"], source_ref=ed["source_ref"])

        leg_y = cur_y + 10.0
        leg_h = canvas.add_legend(y=leg_y, extra_items=self._extra_legend)
        final_h = round(leg_y + leg_h + 22.0, 1)
        if abs(final_h - canvas.height) > 2.0:
            canvas.height = final_h
            canvas._layers["layer-bg"][0] = f'<rect id="bg-canvas" x="0" y="0" width="{canvas.width:.1f}" height="{canvas.height:.1f}" fill="#FFFFFF"/>'
        return canvas

    def save(self, svg_path: str | Path, manifest_path: Optional[str | Path] = None) -> Tuple[Path, Optional[Path]]:
        canvas = self.build_canvas()
        return canvas.save(svg_path, manifest_path)
