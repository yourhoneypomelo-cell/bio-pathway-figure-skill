from base64 import b64decode, b64encode
from hashlib import sha256
from html import escape as _q
import json
from pathlib import Path
import re
from urllib.parse import quote, unquote
import zlib

SVG_NS, XLINK_NS = "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"
try:
    from lxml import etree as _E
except ImportError:
    import xml.etree.ElementTree as _E
USING_LXML = hasattr(_E, "XMLParser")
_S, _W = _E.SubElement, ("object", "UserObject")
_F = "Arial, 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"
_CSS = set("stroke fill stroke-width stroke-dasharray opacity marker-end marker-start font-family font-size font-weight font-style text-anchor".split())
_CAM = {k.lower(): k for k in "viewBox refX refY markerWidth markerHeight markerUnits preserveAspectRatio".split()}
_AL = dict(zip("set_text text rename add_node add_vertex delete_cell delete remove".split(), ["set_label"] * 3 + ["add_cell"] * 2 + ["remove_cell"] * 3))


def _tg(el):
    return el.tag.split("}", 1)[-1] if isinstance(el.tag, str) else ""


def _rt(o):
    return o.getroot() if hasattr(o, "getroot") else o


def _tx(el):
    return " ".join("".join(el.itertext()).split())


def _pd(el):
    return {k.strip().lower(): v.strip() for x in (el.get("style") or "").split(";") if ":" in x for k, v in [x.split(":", 1)] if k.strip()}


def _ch(p, t):
    return next((c for c in p if _tg(c) == t), None)


def _gp(el, p):
    return el.get(p) or _pd(el).get(p)


def _pb(raw):
    r = raw.removeprefix(b"\xef\xbb\xbf")
    return _E.fromstring(r, parser=_E.XMLParser(remove_comments=False, resolve_entities=False, huge_tree=True)) if USING_LXML else _E.fromstring(r)


def _add(p, x):
    p.append(e := _pb(f'<svg xmlns="{SVG_NS}">{x}</svg>'.encode())[0])
    return e


def _done(tree, ob, src, out, rp, kind, tot, pr, **kw):
    m = re.match(rb"\s*(<\?xml[^?]*\?>\s*)", ob.removeprefix(b"\xef\xbb\xbf"))
    d = ((m[1] if m else b"") + _E.tostring(tree if USING_LXML else _rt(tree), encoding="utf-8")).replace(b"\r\n", b"\n").rstrip(b"\n") + b"\n"
    rec = {"mode": f"EDIT_EXISTING_{kind.upper()}", f"source_{kind}": str(src), f"edited_{kind}": str(out), "sha256_before": sha256(ob).hexdigest(), "sha256_after": sha256(d).hexdigest(), "changed_bytes": ob != d, "preserved_count": pr, "preservation_ratio": round(pr / tot, 4) if tot else 1.0, **kw}
    for p, b in ((out, d), (rp, (json.dumps(rec, ensure_ascii=False) + "\n").encode())):
        if p:
            Path(p).parent.mkdir(parents=True, exist_ok=True)
            Path(p).write_bytes(b)
    return rec


def load_svg(path):
    r = _pb(Path(path).read_bytes())
    return _E.ElementTree(r), r


def find_by_id(root, eid):
    return next((e for e in _rt(root).iter() if _tg(e) and e.get("id") == eid), None)


def find_text(root, query, regex=False, case_sensitive=True):
    pat = re.compile(query if regex else re.escape(query), 0 if case_sensitive else re.I)
    out = []
    for e in _rt(root).iter():
        if _tg(e) == "text":
            ls = [c for c in e.iter() if c is not e and _tg(c) == "tspan" and not any(_tg(k) == "tspan" for k in c)]
            out += ([c for c in ls if pat.search(_tx(c))] if len(ls) > 1 else []) or ([e] if pat.search(_tx(e)) else [])
    return out


def set_style_prop(el, prop, val):
    d, p = _pd(el), prop.strip().lower()
    d.pop(p, None) if val is None else d.update({p: str(val)})
    el.set("style", ";".join(f"{k}:{v}" for k, v in d.items())) if d else el.attrib.pop("style", None)
    return el


def set_attr(el, **attrs):
    for rk, v in attrs.items():
        k = f"{{{XLINK_NS}}}{rk[6:]}" if rk[:6] == "xlink_" else _CAM.get(rk.lower(), rk.replace("_", "-"))
        kl, sv = k.lower(), None if v is None else str(v)
        el.attrib.pop(k, None) if sv is None else el.set(k, sv)
        nc = sv is None and kl in ("stroke-dasharray", "marker-end", "marker-start")
        if kl in _CSS and (kl in _pd(el) or el.get("class") or nc):
            set_style_prop(el, k, "none" if nc else sv)
    return el


def set_text(el, new_text, italic_tokens=None):
    tks = sorted({str(t) for t in (italic_tokens or ()) if str(t).strip()}, key=len, reverse=True)
    cs, ls = [c for c in el if _tg(c) == "tspan"], str(new_text).split("\n")
    if len(ls) == 1 and not tks and cs:
        for c in cs:
            c.text = c.tail = ""
        m = len(cs) == 2 and re.match(r"^([^(]+?)(\s*\([^)]+\)\s*)$", ls[0])
        cs[0].text, el.text = (m[1] if m else ls[0]), ""
        if m:
            cs[1].text = m[2]
        return el
    el.attrib.update({a: v for a in ("x", "y") if cs and (v := cs[0].get(a)) and not el.get(a)})
    el[:] = [c for c in el if _tg(c) != "tspan"]
    pat = rf"(?<!\w)({'|'.join(re.escape(t) for t in tks)})(?!\w)" if tks else ""
    lh = f"{float(m[0]) * 1.25:.1f}" if (m := re.search(r"[\d.]+", _gp(el, "font-size") or "12")) else "15.0"
    el.text, xa, tag = (None if len(ls) > 1 else ""), el.get("x") or "0", f"{{{SVG_NS}}}tspan"
    for i, ln in enumerate(ls):
        nd = el if len(ls) == 1 else _S(el, tag, x=xa, dy=lh if i else "0")
        ps = re.split(pat, ln) if pat else [ln]
        nd.text = ps[0]
        for j in range(1, len(ps), 2):
            sp = _S(nd, tag, **{"font-style": "italic"})
            sp.text, sp.tail = ps[j], ps[j + 1]
    return el


def _mk(s):
    lo = s.strip().lower()
    if "unspec" in lo or lo in "u plain none headless".split():
        return "u"
    return next((k for k, ts in (("i", "inh tbar blunt block repress"), ("b", "bind dot filled"), ("c", "cat circ")) if lo == k or any(t in lo and not (t == "cat" and "locat" in lo) for t in ts.split())), "a")


def ensure_marker(root, mid, kind="activation", color=None):
    r = _rt(root)
    if (ex := find_by_id(r, mid)) is not None or (k := _mk(kind)) == "u":
        return ex
    c = _q(str(color or ("#B91C1C" if k == "i" else "#1E293B")))
    if (df := _ch(r, "defs")) is None:
        r.insert(0, df := _E.Element(f"{{{SVG_NS}}}defs"))
    rx, b = {"i": (5, f'path d="M5,1V9" stroke="{c}" stroke-width="2.4"'), "c": (5, f'circle cx="5" cy="5" r="3.6" fill="#FFF" stroke="{c}" stroke-width="1.8"'), "b": (5, f'path d="M0,5L5,1 10,5 5,9Z" fill="{c}"'), "a": (9, f'path d="M0,1L10,5 0,9Z" fill="{c}"')}[k]
    return _add(df, f'<marker id="{_q(str(mid))}" markerWidth="10" markerHeight="10" refX="{rx}" refY="5" orient="auto" markerUnits="userSpaceOnUse"><{b}/></marker>')


def set_edge_marker(root, el, marker_end=None, marker_start=None, stroke=None, dasharray=None):
    r, col, u = _rt(root), stroke or _gp(el, "stroke"), ({} if stroke is None else {"stroke": stroke})
    if dasharray is not None:
        u["stroke-dasharray"] = None if str(dasharray).strip().lower() in ("", "none") else dasharray
    for a, sp in (("marker-end", marker_end), ("marker-start", marker_start)):
        if sp is not None:
            mid = m[1] if (m := re.match(r"^url\(\s*#([^)\s\"']+)\s*\)$", s := sp.strip())) else s.lstrip("#")
            k = "u" if not s or _mk(s) == "u" else _mk(mid)
            u[a] = None if k == "u" else f"url(#{mid})"
            if k != "u":
                ensure_marker(r, mid, k, col)
    return set_attr(el, **u)


def add_ptm_badge(root, parent, bid, label, x, y, w=None, h=22.0, fill="#FEF3C7", stroke=None, text_color=None, avoid_borders=None, font_size=10.5, color=None):
    r, t, fs = _rt(root), str(label), font_size
    if (old := find_by_id(r, bid)) is not None and (p := getattr(old, "getparent", lambda: None)()) is not None:
        p.remove(old)
    bw = float(w) if w is not None else max(28.0, round(sum(1 if ord(c) > 11903 else .62 for c in t) * fs + 16, 1))
    hr, rq, cy = h / 2, h / 2 + 16, float(y)
    ys = [float(b["y"] if isinstance(b, dict) else b[0] if isinstance(b, (tuple, list)) else b) for b in (avoid_borders or ())]
    if ys and any(abs(cy - b) < rq for b in ys):
        cy = min([b + d for b in ys for d in (-rq - .5, rq + .5) if all(abs(b + d - y0) >= rq for y0 in ys)] or [cy], key=lambda c: abs(c - cy))
    q, sc, tc = _q(str(bid)), _q(str(stroke or color or "#D97706")), _q(str(text_color or color or "#92400E"))
    g = _add(r if parent is None else parent, f'<g id="{q}"><rect id="{q}-bg" x="{x - bw / 2:.1f}" y="{cy - hr:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="{hr:.1f}" fill="{_q(str(fill))}" stroke="{sc}" stroke-width="1.3"/><text id="{q}-txt" x="{x:.1f}" y="{cy + fs * .35:.1f}" text-anchor="middle" font-family="{_q(_F)}" font-size="{fs:.1f}" font-weight="700" fill="{tc}"/></g>')
    g[1].text = t
    return g


def save_svg_and_diff(tree, orig_path, out_path, record_path=None, notes=None, edit_record_path=None):
    ob = Path(orig_path).read_bytes()
    o, e = _pb(ob), _rt(tree)
    def _fp(n):
        return (_tg(n), sorted(n.attrib.items()), _tx(n), tuple(_fp(c) for c in n if _tg(c)))
    oi, ei = ({i: x for x in r.iter() if x is not r and _tg(x) and (i := x.get("id"))} for r in (o, e))
    ad, rm, cm = sorted(set(ei) - set(oi)), sorted(set(oi) - set(ei)), sorted(set(oi) & set(ei))
    md = [i for i in cm if _fp(oi[i]) != _fp(ei[i])]
    return _done(tree, ob, orig_path, out_path, record_path or edit_record_path, "svg", len(oi), len(cm) - len(md), lxml_used=USING_LXML, notes=notes, non_empty_diff=bool(md or ad or rm or _fp(o) != _fp(e)), orig_id_count=len(oi), edited_id_count=len(ei), modified_count=len(md), modified=md[:50], added=ad[:50], removed=rm[:50])


def _dd(d):
    if ks := [c for c in d if _tg(c)]:
        return (m if (m := _ch(d, "mxGraphModel")) is not None else ks[0]), False
    b64 = re.sub(r"\s+", "", raw := (d.text or "").strip())
    for wb in (-15, 47, 0) if b64 else ():
        try:
            s = zlib.decompress(b64decode(b64 + "=" * (-len(b64) % 4)), wb).decode("utf-8", "replace") if wb else raw
            if "<" in (s := s if wb and s.lstrip()[:1] == "<" else unquote(s)):
                return _pb(s.encode()), bool(wb)
        except Exception:
            pass
    return None, False


def edit_drawio(src_path, out_path, edits, record_path=None):
    ob, M, G, A = Path(src_path).read_bytes(), "mxCell", "mxGeometry", {"as": "geometry"}
    rt = _pb(ob)
    def _df(g, i):
        return next(((h, c) for h in g if (c := _ch(h, M) if _tg(h) in _W else h if _tg(h) == M else None) is not None and i in (h.get("id"), c.get("id"))), (None, None))
    raw_pgs = [(None, "Page-1", rt, False)] if _tg(rt) == "mxGraphModel" else [(d, d.get("name") or f"P{i}", m, cp) for i, d in enumerate((e for e in rt.iter() if _tg(e) == "diagram"), 1) for m, cp in [_dd(d)] if m is not None]
    if not raw_pgs:
        raise ValueError(f"No diagram in {src_path}")
    pgs = [(d, nm, m, cp, r if (r := _ch(m, "root")) is not None else m) for d, nm, m, cp in raw_pgs]
    oc = sum(sum(1 for c in g if _tg(c) in (M, *_W)) for _, _, _, _, g in pgs)
    ap, sk, ad, rm, md, sq = [], [], [], [], set(), 1
    for i, ed in enumerate(edits or ()):
        eg = ed.get
        a, ps, cid = _AL.get(ra := str(eg("op", "")).lower(), ra), eg("page"), str(eg("id", ""))
        g = pgs[ps][4] if isinstance(ps, int) and 0 <= ps < len(pgs) else next((p[4] for p in pgs if p[1] == ps), pgs[0][4])
        raw_lb = eg("label", eg("text", eg("value", "")))
        lb, pa = ("" if raw_lb is None else str(raw_lb)), str(eg("parent") or "1")
        if a in ("add_cell", "add_edge"):
            while not cid or _df(g, cid)[0] is not None:
                cid, sq = f"edit-{a[4:]}-{sq}", sq + 1
            ie = a == "add_edge"
            st = str(eg("style") or ("edgeStyle=orthogonalEdgeStyle;html=1;endArrow=classic;" if ie else "rounded=1;whiteSpace=wrap;html=1;"))
            ca = {"edge": "1", **{k: str(ed[k]) for k in ("source", "target") if eg(k)}} if ie else {"vertex": "1"}
            ga = {"relative": "1"} if ie else {k: str(eg(k, eg(k[0], dv))) for k, dv in (("x", 0), ("y", 0), ("width", 120), ("height", 48))}
            gm = _S(_S(g, M, id=cid, value=lb, style=st, parent=pa, **ca), G, **ga, **A)
            if ie and (wps := eg("waypoints")):
                ar = _S(gm, "Array", **{"as": "points"})
                for pt in wps:
                    _S(ar, "mxPoint", x=str(pt["x"] if isinstance(pt, dict) else pt[0]), y=str(pt["y"] if isinstance(pt, dict) else pt[1]))
            ad.append(cid)
            ap.append({"op": a, "id": cid})
            continue
        w, c = _df(g, cid)
        if c is None or a not in ("set_label", "set_style", "set_geometry", "remove_cell"):
            sk.append({"i": i, "op": a, "id": cid})
            continue
        if a == "remove_cell":
            g.remove(w)
            rm.append(cid)
        elif a == "set_label":
            w.set("label", lb) if _tg(w) in _W else c.set("value", lb)
            md.add(cid)
        elif a == "set_style":
            if isinstance(pr := eg("props"), dict):
                kv = dict(t.split("=", 1) if "=" in t else (t, None) for t in (c.get("style") or "").split(";") if t.strip())
                for k, v in pr.items():
                    kv.pop(k, None) if v is None else kv.update({k: str(v)})
                c.set("style", ";".join(k if v is None else f"{k}={v}" for k, v in kv.items()) + ";")
            else:
                c.set("style", str(eg("style", "")))
            md.add(cid)
        else:
            gm = g0 if (g0 := _ch(c, G)) is not None else _S(c, G, **A)
            for k in ("x", "y", "width", "height"):
                if (v := eg(k, eg(k[0]))) is not None:
                    gm.set(k, str(v))
            md.add(cid)
        ap.append({"op": a, "id": cid})
    for d, _, m, cp, _ in pgs:
        if d is not None and cp:
            d[:] = []
            d.text = b64encode(zlib.compress(quote(_E.tostring(m, encoding="utf-8").decode(), safe="~()*!.'").encode(), 9)[2:-4]).decode()
        elif d is not None and not any(_tg(c) for c in d):
            d.text = None
            d.append(m)
    return _done(_E.ElementTree(rt), ob, src_path, out_path, record_path, "drawio", oc, max(0, oc - len(md) - len(rm)), orig_cell_count=oc, applied_count=len(ap), skipped_count=len(sk), modified_ids=sorted(md), added_ids=ad, removed_ids=rm, applied=ap, ops=ap, skipped=sk)
