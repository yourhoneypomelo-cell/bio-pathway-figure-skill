#!/usr/bin/env python3
"""Multimodal input intake and contract profiler."""

import argparse
import base64
from contextlib import closing, nullcontext, suppress
import csv
import html
import importlib
import importlib.util
import io
import json
import math
from re import I, compile as _re, findall, finditer, match, search, sub
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from urllib.parse import unquote

sys.dont_write_bytecode = True
with suppress(Exception):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SKIP_FILES = "skill.md resources.yaml resources.yml example-input.json output-contract.md".split()
SYS_FILES = "thumbs.db desktop.ini .ds_store".split()
NA_VALUES = {"", *"na n/a nan null none missing - #n/a nd n.d.".split()}


def _opt(n):
    with suppress(Exception):
        return importlib.import_module(n)


_rc = lambda p: _re(p, I)
_PFX = r"(?:Extended\s+Data\s+|Supp(?:lementary)?\.?\s+)?"
_FG = (
    rf"{_PFX}(?:Fig(?:ure)?\.?|Scheme|Model|Schematic)\s*S?\d+"
    r"(?:[a-z](?![a-z0-9])(?:(?:[-–—−]|,\s*)[a-z](?![a-z0-9]))*|\s*\([a-z,\-–—−\s]+\))?"
    r"|\bS\d+\s+Fig(?:ure)?\.?|\bGraphical\s+Abstract\b|(?:补充|附)?图\s*S?\d+|图文摘要"
)
FIG_RE = _rc(_FG)
CAP_RE = _rc(rf"^\s*(?:{_FG})(?:\s*[.:：|\-–—]|\s+(?-i:[A-Z\u4e00-\u9fff])|$)")
TAB_RE = _rc(rf"^\s*(?:{_PFX}Table\s*S?\d+|S\d+\s+Table|(?:补充|附)?表\s*S?\d+)")
NEG_RE = _rc(r"(?:\b(?:not|unlike|without|except|exclude|omit|ignore|skip|avoid)\w*\s+|(?:而非|不是|不要|排除)\s*)$")
EDIT_RE = _rc(r"\b(?:edit|revise|modify|update|patch)\b.{0,24}\b(?:svg|drawio|vector|figure|diagram|pathway)\b|source[- ]preserving|修改现有|编辑现有|保留原图")
BAD_FN_RE = _rc(r"[*?\r\n;]|\[[^\]/\\]+\]|\{[^}/\\]+,[^}/\\]+\}|^(?:see|from|use|using|plus|refer|optional|e\.g\.|i\.e\.|omit|note|when|if|or|and)\b[\s:,]")


def _tag(t):
    return t.rsplit("}", 1)[-1]


def _wt(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(v) if isinstance(v, bytes) else p.write_text(v, encoding="utf-8", newline="\n")


def _rt(p, cap=2_000_000):
    raw = Path(p).read_bytes()[:cap]
    for enc in ("utf-8-sig", "gb18030", "latin-1"):
        with suppress(UnicodeDecodeError):
            return raw.decode(enc)


def _flt(val):
    with suppress(ValueError, TypeError):
        n = float(str(val).replace(",", "").rstrip("%"))
        return n if math.isfinite(n) else None


def _parse_contract(cs, wo):
    oc, ls = cs.get("output_contract"), lambda v: [*map(str, v)] if isinstance(v, list) and v else None
    ks = ls(oc) or "case_id status editable_source export_artifact content_map compliance_checks exceptions".split()
    st = ["complete", "partial", "blocked"]
    if isinstance(oc, dict):
        og = oc.get
        ks = next((v for k in "required_fields required_keys required fields".split() if (v := ls(og(k)))), ks)
        st = ls(og("allowed_statuses") or og("statuses")) or st
    return {"case_id": str(cs.get("case_id") or wo.get("case_id") or "UNKNOWN_CASE"), "allowed_root_keys": ks, "allowed_statuses": st}


def _fvals(obj, inp=None):
    if isinstance(obj, str):
        s = obj.strip()
        if len(s) > 180 or "://" in s or BAD_FN_RE.search(s) or not search(r"[^/\\\s]\.[a-z][a-z0-9]{1,6}$", s, I):
            return []
        return [s] if not search(r"\s", s) or (inp and not Path(s).is_absolute() and (inp / s).is_file()) else []
    if isinstance(obj, list):
        return [v for x in obj for v in _fvals(x, inp)]
    if isinstance(obj, dict):
        return [v for k, x in obj.items() for v in (_fvals(x, inp) if isinstance(x, (str, list, dict)) else _fvals(k, inp) if x is not False else ())]
    return []


def _split_hdr(rows):
    if not rows:
        return [], []
    top = [[str(x).strip() for x in r] for r in rows[:5]]
    nes = [[x for x in r if x] for r in top]
    grp = lambda u, l: 2 <= len(u) < len(l) and len(l) > len({v.lower() for v in l}) and all(len(x) < 49 and _flt(x) is None for x in u)
    mc, bi = max(map(len, nes), default=0), 0
    for i in range(len(nes) - 1):
        c, n = nes[i], nes[i + 1]
        lc = len(c)
        if not ((lc < 2 and mc > 1) or (lc < 0.5 * mc and len(n) > lc) or grp(c, n)):
            break
        bi = i + 1
    hdr = top[bi]
    if bi and grp(nes[bi - 1], nes[bi]):
        prev, g = top[bi - 1], ""
        for i, u in enumerate(hdr):
            g = prev[i] if i < len(prev) and prev[i] else g
            hdr[i] = f"{g}:{u}" if g and u and g.lower() != u.lower() else g or u
    return hdr, rows[bi + 1 :]


def _profile_table(rows):
    hdr, body = _split_hdr(rows)
    nc = max(len(hdr), 0, *(len(r) for r in body))
    cols = [hdr[i] if i < len(hdr) and hdr[i] else f"col_{i + 1}" for i in range(nc)]
    ranges, tna = {}, 0
    for i, col in enumerate(cols):
        ok = [s for r in body if (s := str(r[i]).strip() if i < len(r) else "").lower() not in NA_VALUES]
        na = len(body) - len(ok)
        tna += na
        if nums := [v for s in ok if not s.endswith("%") and (v := _flt(s)) is not None]:
            ranges[col] = {"min": round(min(nums), 4), "max": round(max(nums), 4), "n": len(nums), "na": na}
    return {"columns": cols, "row_count": len(body), "numeric_ranges": ranges, "total_na": tna, "sample_rows": [[r[i] if i < len(r) else "" for i in range(nc)] for r in body[:12]]}


def _parse_table(p):
    ex = p.suffix.lower()
    if ex in (".csv", ".tsv"):
        rows = [r for r in csv.reader(io.StringIO(_rt(p, 20_000_000), newline=""), delimiter="\t" if ex == ".tsv" else ",") if any(c.strip() for c in r)]
        if not rows:
            raise ValueError("Empty")
        return {"backend": "csv", **_profile_table(rows)}
    if ex == ".xls":
        pd = _opt("pandas")
        if pd is not None:
            with suppress(Exception):
                dfs = pd.read_excel(p, sheet_name=None)
                sheets = {str(sn): _profile_table([list(df.columns)] + df.fillna("").astype(str).values.tolist()) for sn, df in dfs.items()}
                return {"backend": "pandas_xls", "sheets": sheets}
        return {"backend": "xls_legacy_unparsed", "sheets": {}, "note": "Legacy .xls skipped (install xlrd or export .xlsx/.csv to profile)"}
    ox = _opt("openpyxl")
    if ox is None:
        return {"backend": "openpyxl_missing", "sheets": {}, "note": "openpyxl not installed"}
    wv, wf = (ox.load_workbook(p, data_only=d, read_only=True) for d in (True, False))
    sheets, uc_t, cl = {}, 0, lambda x: "" if x is None or x != x else x
    with closing(wv), closing(wf):
        for sn in wv.sheetnames:
            ir = lambda wb, n: zip(range(n), wb[sn].iter_rows(values_only=True))
            raw = [r for _, r in ir(wv, 10_050)]
            kept = [r for r in ([cl(x) for x in row] for row in raw) if any(str(x).strip() for x in r)]
            prof = _profile_table(kept)
            uc = sum(1 for ri, fr in ir(wf, 500) for ci, v in enumerate(fr) if str(v).startswith("=") and (ri >= len(raw) or ci >= len(raw[ri]) or raw[ri][ci] is None))
            if uc > 2:
                prof["uncached_formulas"], uc_t = uc, uc_t + uc
            sheets[sn] = prof
    return {"backend": "openpyxl", "sheets": sheets, **({"uncached_formulas": uc_t} if uc_t else {})}


def _fig_keys(text, skip_neg=False):
    out = set()
    for m in FIG_RE.finditer(text or ""):
        if skip_neg and NEG_RE.search(text[max(0, m.start() - 35) : m.start()]):
            continue
        t = m[0].lower()
        if "abstract" in t or "摘要" in t:
            out.add("ga")
        elif dm := search(r"s?(\d+)", t):
            out.add(("s" if search(r"supp|ext|附|补充|\bs\d", t) else "f") + str(int(dm[1])))
    return out


def _caps(text, rx=CAP_RE):
    ls, out, i = [l.strip() for l in text.splitlines()], {}, 0
    while i < len(ls):
        if not rx.match(ls[i]):
            i += 1
            continue
        buf, j = [ls[i]], i + 1
        while j < len(ls) and len(buf) < 5 and (s := ls[j]) and not (CAP_RE.match(s) or TAB_RE.match(s)):
            buf.append(s)
            j += 1
        cap = " ".join(" ".join(buf).split())[:180]
        if len(cap) > 8:
            out.setdefault(cap[:40].lower(), cap)
        i = j
    return [*out.values()]


def _read_pdf(p):
    if p.stat().st_size < 64 or b"%PDF-" not in p.read_bytes()[:1024]:
        raise ValueError("Invalid PDF")
    et = lambda ps: [x.extract_text() or "" for x in ps]
    with suppress(Exception), _opt("fitz").open(p) as d:
        if ts := [x.get_text("text") or "" for x in d]:
            return "pymupdf", ts, [len(x.get_images()) for x in d]
    with suppress(Exception), _opt("pdfplumber").open(str(p)) as d:
        if ts := et(d.pages):
            return "pdfplumber", ts, []
    with suppress(Exception):
        if ts := et(_opt("pypdf").PdfReader(str(p)).pages):
            return "pypdf", ts, []
    with suppress(Exception):
        r = subprocess.run([shutil.which("pdftotext"), str(p), "-"], capture_output=True, timeout=12)
        if r.returncode == 0 and (s := r.stdout.decode(errors="replace")):
            return "pdftotext", s.split("\f")[:-1] or [s], []
    raise ValueError("Unreadable PDF")


def _parse_pdf(p, wd, rdir, hp, hk, max_p, t0, bud, rel, primary):
    be, texts, imgs = _read_pdf(p)
    np, chunks, cands, chits, ilines, cur = len(texts), [], [], [], [], 1
    for pn, txt in enumerate(texts, 1):
        cp = _caps(txt)
        hit = bool(cp and hk and _fig_keys("\n".join(cp)) & hk)
        if hit:
            chits.append(pn)
        ment = not hit and hk and _fig_keys(txt, True) & hk
        rk = 0 if pn in hp or hit else 1 if ment else 2 if cp else 3 if len(txt.strip()) < 160 or (imgs and imgs[pn - 1]) else 4 if pn == 1 and np < 3 else 9
        if rk < 9:
            cands.append((rk, pn))
        chk = f"=== PAGE {pn} ===\n{txt.rstrip()}"
        chunks.append(chk)
        end = cur + chk.count("\n")
        if np >= 3:
            hd = next((s for l in txt.splitlines() if search(r"[a-z\u4e00-\u9fff]{2}", s := " ".join(l.split()), I) and not (CAP_RE.match(s) or TAB_RE.match(s))), "(no text)")
            ilines.append(f"- p{pn} (L{cur}-L{end}){' [FIG-HIT]' if hit else ''}: {hd[:56]}" + "".join(f"\n  * {c[:140]}" for c in dict.fromkeys([*cp, *_caps(txt, TAB_RE)])))
        cur = end + 2
    rdir.mkdir(parents=True, exist_ok=True)
    rp, ppm, stem = [], shutil.which("pdftoppm"), sub(r"\W+", "_", p.stem).strip("_") or "pdf"
    with (_opt("fitz").open(p) if be == "pymupdf" else nullcontext()) as fdoc:
        for pn in [x for _, x in sorted(cands)][:max_p] or [1]:
            if time.monotonic() - t0 > bud:
                break
            dpi, png = 200 if pn in chits else 150, rdir / f"{stem}_p{pn}.png"
            with suppress(Exception):
                if fdoc:
                    fdoc[pn - 1].get_pixmap(dpi=dpi, alpha=False).save(png)
                elif ppm:
                    sp = str(pn)
                    subprocess.run([ppm, "-png", "-r", str(dpi), "-f", sp, "-l", sp, "-singlefile", str(p), str(png.with_suffix(""))], capture_output=True, timeout=10)
                if png.is_file():
                    rp.append(str(png))
    sfx, ip = "" if primary else f"_{stem}", None
    ft, fp = "\n\n".join(chunks), wd / f"full_text{sfx}.txt"
    _wt(fp, ft + "\n")
    if np >= 3:
        idx = f"# Paper Index: {rel} ({np}p, {len(ft.splitlines())}L)\nfull_text: {fp}\n" + "\n".join(ilines)
        _wt(p_idx := wd / f"paper_index{sfx}.md", (idx if len(idx) < 6000 else idx[:5978] + "\n...[TRUNC<=6000]") + "\n")
        ip = str(p_idx)
    return {"backend": be, "pages": np, "total_chars": sum(map(len, texts)), "caption_hit_pages": chits, "rendered_png_paths": rp, "full_text_path": str(fp), "paper_index": ip}


def _parse_ooxml(p, wd, typ):
    pat = r"ppt/(?:slides|notesSlides)/.+\.xml$" if typ == "pptx" else r"word/(?:document|header|footer|(?:foot|end)notes)\d*\.xml$"
    parts, media = [], []
    with zipfile.ZipFile(p) as zf:
        for n in sorted(zf.namelist()):
            if match(pat, n):
                if ls := [s for x in ET.fromstring(zf.read(n)).iter() if _tag(x.tag) == "p" and (s := " ".join("".join(c.text or "" for c in x.iter() if _tag(c.tag) == "t").split()))]:
                    parts.append("\n".join(ls))
            elif "/media/" in n and n.lower().endswith((".png", ".jpg", ".jpeg")) and len(media) < 12 and 0 < zf.getinfo(n).file_size <= 4 << 20:
                _wt(dst := wd / "doc_media" / f"{p.stem}_{n.rsplit('/', 1)[-1]}", zf.read(n))
                media.append(str(dst))
    _wt(out := wd / "intake/docs" / f"{p.stem}.txt", (txt := "\n\n".join(parts)) + "\n")
    return {"type": typ, "chars": len(txt), "extracted_media": media, "text_path": str(out)}


def _parse_drawio(p):
    rt = ET.fromstring(_rt(p))
    mods = [("Page-1", rt)] if _tag(rt.tag) == "mxGraphModel" else []
    for i, dg in enumerate(() if mods else (e for e in rt.iter() if _tag(e.tag) == "diagram"), 1):
        dn, ch = dg.get("name") or f"Page-{i}", next((c for c in dg if _tag(c.tag) == "mxGraphModel"), None)
        if ch is not None:
            mods.append((dn, ch))
        elif b64 := (dg.text or "").strip():
            for wb in (-15, 15):
                with suppress(Exception):
                    s = zlib.decompress(base64.b64decode(b64 + "==="), wb).decode(errors="replace")
                    mods.append((dn, ET.fromstring(s if s.lstrip().startswith("<") else unquote(s))))
                    break
    if not mods:
        raise ValueError("No diagram")
    tids, lbls, stys = [], [], {}
    for _, mr in mods:
        for el in (mr if (r := mr.find("root")) is None else r):
            c = el if _tag(el.tag) == "mxCell" else el.find("mxCell")
            if c is None:
                continue
            g = c.get
            cid = el.get("id") or g("id") or ""
            if st := g("style"):
                stys[st[:64]] = 1
            if cid not in ("", "0", "1") and (g("parent") or "0") in ("0", "1"):
                tids.append(cid)
            if lb := " ".join(html.unescape(sub(r"<[^>]+>", " ", el.get("label") or g("value") or "")).split()):
                lbls.append(f"{cid}->{lb[:26]}")
    mg = mods[0][1].get
    dim = {"name": mods[0][0], "width": _flt(mg("pageWidth") or mg("dx")), "height": _flt(mg("pageHeight") or mg("dy"))}
    return {"type": "drawio", "page_names": [d for d, _ in mods], "dimensions": dim, "top_ids": tids[:20], "text_labels": lbls[:14], "styles": [*stys][:8]}


def _inspect_svg(p):
    rt = ET.fromstring(_rt(p))
    els = [(e, _tag(e.tag)) for e in rt.iter()]
    ts = [e for e, t in els if t == "text"]
    return {
        "dimensions": {k: rt.get(k) for k in ("width", "height", "viewBox")}, "top_ids": [i for e in rt if (i := e.get("id"))][:20],
        "element_count": len(els), "text_count": len(ts), "text_labels": [s[:48] for e in ts if (s := " ".join("".join(e.itertext()).split()))][:14],
        "styles": {"has_style": any(t == "style" for _, t in els), "classes": sorted({w for e, _ in els for w in (e.get("class") or "").split()})[:10]},
    }


def run_intake(input_dir, out_path, render_pages_dir=None, max_pages=12, pdf_budget_s=22.0):
    inp, out_p = Path(input_dir), Path(out_path)
    wd, rdir, errs = out_p.parent, Path(render_pages_dir or out_p.parent / "pdf_pages"), []
    fmap = [
        (p, r) for p in sorted(inp.rglob("*"))
        if p.is_file() and p.name.lower() not in SYS_FILES and (r := p.relative_to(inp).as_posix())
        and not any(x.startswith((".", "~$")) or x == "__pycache__" for x in r.split("/"))
    ]

    def rjson(rel):
        try:
            return o if rel and (p := inp / rel).is_file() and isinstance(o := json.loads(_rt(p)), dict) else {}
        except Exception as e:
            errs.append({"file": rel, "error": str(e)})
            return {}

    res = {k: [] for k in "pdfs tables svgs drawios docs images".split()}
    ok = lambda k: [x["file"] for x in res[k] if not x["corrupt"]]

    def run(k, rel, fn, *a):
        try:
            res[k].append({"file": rel, "corrupt": False, **fn(*a)})
        except Exception as e:
            err = {"file": rel, "error": str(e)}
            res[k].append({"corrupt": True, **err})
            errs.append(err)

    cs, task = rjson("case.json"), _rt(t) if (t := inp / "task.md").is_file() else ""
    wo_rel = next((r for p, r in fmap if r.lower().endswith(".json") and "workorder" in p.name.lower()), None)
    wo = rjson(wo_rel)

    items = [wo, *(x for x in (wo.get("outputs") or wo.get("figures") or ()) if isinstance(x, dict))]
    dl = lambda ks: [v for i in items for k, x in i.items() if (k.endswith(ks) if isinstance(ks, str) else k in ks) for v in _fvals(x, inp)]
    svg_d, dio_d, req = dl("_svg"), dl("_drawio"), dl(("required_sources", "required_tables"))

    have = {r for _, r in fmap} | {p.name for p, _ in fmap}
    miss = [d for d in dict.fromkeys(_fvals(cs.get("runtime_files"), inp) + req + svg_d + dio_d) if d.replace("\\", "/").lstrip("./") not in have and Path(d).name not in have]

    blob = f"{task}\n{json.dumps(wo, ensure_ascii=False)}"
    hp = {n for m in findall(r"\b(?:page|p\.?|pg\.?)\s*(\d{1,3})\b", blob, I) if 0 < (n := int(m)) < 501}
    hk, bl = _fig_keys(blob, True), blob.lower()

    pt0, bud = time.monotonic(), max(5.0, pdf_budget_s)
    for p, rel in sorted(
        ((p, r) for p, r in fmap if r not in {"case.json", "task.md", wo_rel} and (nl := p.name.lower()) not in SKIP_FILES and not nl.startswith("scientific-tools-provenance")),
        key=lambda x: x[0].suffix.lower() != ".pdf",
    ):
        ex = p.suffix.lower()[1:]
        if ex == "pdf":
            run("pdfs", rel, _parse_pdf, p, wd, rdir, hp, hk, max_pages, pt0, bud, rel, not ok("pdfs"))
        elif ex in "csv tsv xlsx xlsm xls".split():
            run("tables", rel, _parse_table, p)
        elif ex in ("docx", "pptx"):
            run("docs", rel, _parse_ooxml, p, wd, ex)
        elif ex == "drawio" or (ex == "xml" and b"<mx" in p.read_bytes()[:512]):
            run("drawios", rel, _parse_drawio, p)
        elif ex == "svg":
            run("svgs", rel, _inspect_svg, p)
        elif ex in "png jpg jpeg tif tiff webp".split():
            res["images"].append(rel)
        elif ex == "json":
            run("docs", rel, lambda q: (json.loads(_rt(q)), {"type": "json"})[1], p)
        else:
            run("docs", rel, lambda: {"type": ex or "file"})

    u_svg, u_dio, u_pdf = map(ok, "svgs drawios pdfs".split())
    refs = u_pdf + ok("tables") + u_svg + u_dio + ok("docs") + res["images"]
    modes = " ".join(f"{i.get('mode','')} {i.get('action','')}" for i in items).lower()
    wo_ed = bool(search(r"edit|revise|modify|update|patch|fix", modes))
    can_ed = not (
        (not wo_ed and search(r"create|new|generate|scratch", modes))
        or search(r"(?<![不勿])(?:从头|从零|重新)绘制", task)
        or any(not search(r"\b(?:not|don't|never|avoid)\b", task[max(0, m.start() - 40) : m.start()], I) for m in finditer(r"\bfrom\s+scratch\b", task, I))
    )
    bn = lambda s: Path(s).name.lower()
    bad = {bn(x) for x in miss} | {bn(c["file"]) for c in errs}
    pick = lambda xs: next((f for f in xs if bn(f) in bl), None)
    p_dio, p_svg, ev = pick(u_dio), pick(u_svg), bool(EDIT_RE.search(task))
    mode, esrc = "CREATE_FROM_SOURCE", None
    if (svg_d and not u_svg) or (dio_d and not u_dio) or (req and all(bn(r) in bad for r in req)) or (not refs and (errs or miss or not (task.strip() or wo))):
        mode = "BLOCKED_MISSING_INPUT"
    elif u_dio and can_ed and (dio_d or p_dio or "drawio" in modes or ((not u_pdf or wo_ed or ev) and not u_svg)):
        mode, esrc = "EDIT_EXISTING_DRAWIO", p_dio or u_dio[0]
    elif u_svg and can_ed and (not u_pdf or p_svg or svg_d or wo_ed or ev):
        mode, esrc = "EDIT_EXISTING_SVG", p_svg or u_svg[0]

    bcmd = None
    if mode == "BLOCKED_MISSING_INPUT":
        q = lambda v: f'"{v}"' if " " in str(v) else str(v)
        od = "/app/output" if str(inp).startswith("/input") or (sys.platform != "win32" and Path("/app").is_dir()) else "output"
        bcmd = f"python -B {q(Path(__file__).resolve().with_name('export_audit.py').as_posix())} --mode blocked --out-dir {od} --intake {q(out_p.as_posix())}"
    out = {
        "input_dir": str(inp), "summary_path": str(out_p), "recommended_mode": mode, "edit_source": esrc,
        "blocked_cmd": bcmd, "contract": _parse_contract(cs, wo), "workorder": wo, "source_refs": refs,
        "missing_declared_files": miss, "corrupt_files": errs,
        "doc_media": [m for d in res["docs"] for m in d.get("extracted_media", ())], **res,
    }
    _wt(out_p, json.dumps(out, ensure_ascii=False, default=str) + "\n")
    return out


def format_stdout(s):
    ts = " ; ".join(
        t["file"] + (":CORRUPT" if t["corrupt"] else f":{[*t['sheets']][:5]}" if "sheets" in t else f"({t['row_count']}r,NA={t['total_na']})")
        for t in s["tables"]
    )
    env_pkgs = ",".join(f"{k}:{'y' if importlib.util.find_spec(k) else 'n'}" for k in ("matplotlib", "playwright", "lxml", "PIL", "numpy", "pandas"))
    ls = [
        f"CASE_ID={s['contract']['case_id']} | MODE={s['recommended_mode']} | EDIT_SOURCE={s['edit_source'] or 'none'}",
        f"FILES={','.join(s['source_refs']) or 'none'}",
        f"ENV={env_pkgs} (export_audit handles render+CJK fonts)",
        *(f"{k}={v}" for k, v in (("MISSING_DECLARED", s["missing_declared_files"]), ("CORRUPT", s["corrupt_files"][:4]), ("TABLES", ts), ("DOC_MEDIA", ",".join(s["doc_media"][:12]))) if v),
    ]
    for p in s["pdfs"]:
        ls.append(f"PDF {p['file']}: {'CORRUPT' if p['corrupt'] else str(p['pages']) + 'p ' + str(p['total_chars']) + 'c'}")
        ls += [f"{k}={v}" for k, v in (("PDF_INDEX", p.get("paper_index")), ("PDF_PAGES", ",".join(p.get("rendered_png_paths", ())[:12]))) if v]
    for k, fld in (("svgs", "dimensions"), ("drawios", "page_names")):
        ls += [f"{k[:-1].upper()} {x['file']}: {'CORRUPT' if x['corrupt'] else x[fld]}" for x in s[k]]
    nxt = (
        "NEXT_STEP=write work/plan.json ONLY (<=25L entities/edges/values/conflicts, ZERO x/y coords or code, <=100w thinking) -> end turn"
        if s["recommended_mode"] == "CREATE_FROM_SOURCE"
        else (
            "NEXT_STEP=write work/edit_src.py using _svg_edit.edit_drawio + ea.render_drawio_to_svg (keeps data-* provenance) -> export_audit --diff-source --edited-drawio"
            if s["recommended_mode"] == "EDIT_EXISTING_DRAWIO"
            else ("NEXT_STEP=write work/edit_src.py via _svg_edit (<=95L, <=100w thinking) -> export_audit --diff-source" if s["recommended_mode"].startswith("EDIT_") else "")
        )
    )
    ft = (f"BLOCKED_CMD: {s['blocked_cmd']}\n" if s["blocked_cmd"] else (f"{nxt}\n" if nxt else "")) + f"SUMMARY_JSON={s['summary_path']}"
    bd = "\n".join(ls)
    return f"{bd}\n{ft}" if len(bd) + len(ft) + 1 <= 2500 else bd[: max(0, 2480 - len(ft))] + "\n...[TRUNC<=2500]\n" + ft


def main(argv=None):
    ap = argparse.ArgumentParser()
    a = ap.add_argument
    for f in ("--input-dir", "--out"):
        a(f, type=Path, required=True)
    a("--render-pages-dir", type=Path)
    a("--max-pages", type=int, default=12)
    a("--pdf-budget-s", type=float, default=22.0)
    o = ap.parse_args(argv)
    print(format_stdout(run_intake(o.input_dir, o.out, o.render_pages_dir, max(1, o.max_pages), o.pdf_budget_s)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
