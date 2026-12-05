#!/usr/bin/env python3
"""Self-contained synthetic 6-scenario verifier for bio-pathway-figure v6.1."""
import json, re, subprocess, sys, tempfile
from pathlib import Path
sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
import bio_canvas as bc, intake, _svg_edit as se

_RJ = lambda p: json.loads(Path(p).read_text("utf-8"))
_WJ = lambda p, o: (p.parent.mkdir(parents=True, exist_ok=True), p.write_text(json.dumps(o, indent=2) + "\n", "utf-8", newline="\n"))

def _run(script, args):
  pr = subprocess.run([sys.executable, "-B", str(SCRIPT_DIR / script), *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
  if pr.returncode != 0: raise RuntimeError(f"{script} rc={pr.returncode}: {(pr.stdout + chr(10) + pr.stderr).strip()[-600:]}")
  return pr.stdout

def _s1_create_quant(tmp):
  b = tmp / "s1"; inp, wk, out = b / "input", b / "work", b / "output"
  _WJ(inp / "case.json", {"case_id": "SYN-CHK-01", "output_contract": {"required_root_keys": ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]}})
  (inp / "quant.csv").write_text("entity,log2FC\nKinase-K1,2.20\nTarget-T1,-1.90\nProduct-M2,NA\n", "utf-8", newline="\n")
  _run("intake.py", ["--input-dir", inp, "--out", wk / "intake_summary.json"])
  c = bc.Canvas(1400, 900, title="Synthetic Cascade", case_id="SYN-CHK-01", quant_vlim=3.0, default_source_ref="p1 Fig1")
  c.add_compartment("ex", "Extracellular", 36, 80, 180, 420, kind="extracellular")
  c.add_membrane("pm", 232, 80, 232, 500, label="Membrane")
  c.add_compartment("cy", "Cytosol", 248, 80, 620, 420, kind="cytosol")
  c.add_receptor("s1", "Sensor-S1", 232, 220, orientation="auto", archetype="dimer", source_ref="p1 Fig1")
  c.add_nodes([("lx", "Ligand-X", 126, 220, {"kind": "cytokine"}), ("k1", "Kinase-K1", 430, 190, {"kind": "kinase", "log2fc": 2.20, "ptm": "P", "source_ref": "quant.csv"}), ("t1", "Target-T1", 700, 190, {"kind": "protein", "log2fc": -1.90, "conflict": True, "source_ref": "quant.csv"}), ("m1", "Substrate-M1", 430, 380, {"kind": "metabolite"}), ("m2", "Product-M2", 700, 380, {"kind": "metabolite", "is_na": True, "source_ref": "quant.csv"})])
  c.add_edges([("lx", "s1", "binding"), ("s1", "k1", "activation", {"ptm": "P"}), ("k1", "t1", "inhibition"), ("m1", "m2", "conversion")])
  c.add_cell("cell1", "Effector Cell", 260, 524, 340, 160, kind="t_cell", source_ref="p1 Fig1")
  c.add_receptor("s2", "Check-R2", 260, 610, orientation="auto", archetype="single_pass", source_ref="p1 Fig1")
  c.add_receptor("ab1", "mAb-A1", 104, 610, w=82, h=42, archetype="antibody_y", source_ref="p1 Fig1")
  c.add_edge("ab1", "s2", polarity="inhibition", source_ref="p1 Fig1")
  c.add_decision("Synthetic cascade with auto-oriented cell receptor and extracellular antibody.")
  c.add_diverging_bar_panel(900, 80, 464, 300, [{"label": "Kinase-K1", "value": 2.20}, {"label": "Target-T1", "value": -1.90}, {"label": "Product-M2", "is_na": True}], "Synthetic Panel", metric_label="log2FC", vlim=3.0, letter="B", source_ref="quant.csv")
  c.add_conflict_callout(900, 396, 464, ["Target-T1 discordance: table -1.90 vs note +1.40"], title="Notes & Data Conflicts")
  c.add_auto_legend(x=36, y=None, w=1328); c.save(wk / "fig.svg", wk / "manifest.json")
  svg_txt = (wk / "fig.svg").read_text("utf-8")
  assert re.search(r'id="s2"[^>]*><g transform="rotate\(-90\b', svg_txt), "vertical add_cell receptor not auto-oriented"
  ab_e = next(e for e in _RJ(wk / "manifest.json")["entities"] if e["id"] == "ab1")
  assert ab_e["kind"] == "drug" and ab_e["compartment"] == "extracellular", ab_e
  _run("audit_export.py", ["--mode", "checkpoint", "--svg", wk / "fig.svg", "--manifest", wk / "manifest.json", "--intake", wk / "intake_summary.json", "--work", wk, "--out-dir", out])
  _run("audit_export.py", ["--mode", "final", "--svg", out / "fig.svg", "--manifest", wk / "manifest.json", "--intake", wk / "intake_summary.json", "--work", wk, "--out-dir", out, "--preview-checked"])
  res = _RJ(out / "result.json"); cc, cm = res["compliance_checks"], res["content_map"]
  its = (cm.get("entities") or []) + (cm.get("edges") or [])
  assert res["case_id"] == "SYN-CHK-01" and len(res) == 7 and res["status"] == "complete" and cc.get("multimodal_preview_checked") is True, res
  assert its and all(str(x.get("source_ref") or "").strip() for x in its), "source_ref<100%"
  assert any("Target-T1 discordance" in str(x) for x in (cm.get("uncertainty") or [])) and any("Target-T1 discordance" in str(x) for x in (res.get("exceptions") or [])), "conflict_notes not mirrored"
  return wk / "fig.svg", wk / "manifest.json", wk / "intake_summary.json"

def _s2_edit_svg(tmp):
  b = tmp / "s2"; inp, wk, out = b / "input", b / "work", b / "output"; inp.mkdir(parents=True)
  orig = inp / "orig.svg"
  orig.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="640" height="240" viewBox="0 0 640 240"><rect id="bg" x="0" y="0" width="640" height="240" fill="#FFFFFF"/><g id="n-k1"><rect id="r-k1" x="60" y="90" width="140" height="52" rx="6" fill="#CFFAFE" stroke="#0E7490" stroke-width="1.6"/><text id="lbl-k1" x="130" y="121" text-anchor="middle" font-family="Arial,sans-serif" font-size="13" fill="#0F172A">Kinase-K1</text></g><g id="n-t1"><rect id="r-t1" x="420" y="90" width="140" height="52" rx="6" fill="#DCEBFA" stroke="#1D4ED8" stroke-width="1.6"/><text id="lbl-t1" x="490" y="121" text-anchor="middle" font-family="Arial,sans-serif" font-size="13" fill="#0F172A">Target-T1</text></g><path id="e-k1-t1" d="M 200 116 L 414 116" fill="none" stroke="#1E293B" stroke-width="2"/></svg>\n', "utf-8", newline="\n")
  t, r = se.load_svg(orig); se.set_text(se.find_by_id(r, "lbl-k1"), "Kinase-K1 (P)"); se.set_edge_marker(r, se.find_by_id(r, "e-k1-t1"), marker_end="mk-inh", stroke="#B91C1C")
  se.save_svg_and_diff(t, orig, wk / "edited.svg", wk / "edit_log.json", ["Updated Kinase-K1 and edge polarity"])
  _run("audit_export.py", ["--mode", "final", "--svg", wk / "edited.svg", "--diff-source", orig, "--edit-log", wk / "edit_log.json", "--case-id", "SYN-CHK-02", "--work", wk, "--out-dir", out, "--preview-checked"])
  er, cm = _RJ(out / "edit_record.json"), _RJ(out / "result.json")["content_map"]
  its = (cm.get("entities") or []) + (cm.get("edges") or [])
  assert (er.get("diff_source_proof") or {}).get("conserved_elements", 0) > 0 and its and all(str(x.get("source_ref") or "").strip() for x in its)

def _s3_edit_drawio(tmp):
  b = tmp / "s3"; inp, wk, out = b / "input", b / "work", b / "output"; inp.mkdir(parents=True)
  orig = inp / "orig.drawio"
  orig.write_text('<mxfile><diagram id="d1" name="P1"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/><mxCell id="c-s1" value="Sensor-S1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#C7DDF7;strokeColor=#1E40AF;" vertex="1" parent="1"><mxGeometry x="60" y="80" width="130" height="48" as="geometry"/></mxCell><mxCell id="c-k1" value="Kinase-K1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#CFFAFE;strokeColor=#0E7490;" vertex="1" parent="1"><mxGeometry x="300" y="80" width="130" height="48" as="geometry"/></mxCell><mxCell id="c-t1" value="Target-T1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#DCEBFA;strokeColor=#1D4ED8;" vertex="1" parent="1"><mxGeometry x="540" y="80" width="130" height="48" as="geometry"/></mxCell><mxCell id="e-1" value="" style="endArrow=classic;html=1;strokeColor=#1E293B;" edge="1" parent="1" source="c-s1" target="c-k1"><mxGeometry relative="1" as="geometry"/></mxCell><mxCell id="e-2" value="" style="endArrow=classic;html=1;strokeColor=#1E293B;" edge="1" parent="1" source="c-k1" target="c-t1"><mxGeometry relative="1" as="geometry"/></mxCell></root></mxGraphModel></diagram></mxfile>\n', "utf-8", newline="\n")
  se.edit_drawio(orig, wk / "edited.drawio", [{"op": "set_label", "id": "c-k1", "label": "Kinase-K1 (P)"}], wk / "drawio_log.json")
  _run("audit_export.py", ["--mode", "final", "--svg", wk / "edited.drawio", "--diff-source", orig, "--edited-drawio", wk / "edited.drawio", "--edit-log", wk / "drawio_log.json", "--case-id", "SYN-CHK-03", "--work", wk, "--out-dir", out, "--preview-checked"])
  dp = _RJ(out / "edit_record.json").get("diff_source_proof") or {}
  assert (wk / "drawio_preview.svg").is_file() and (wk / "drawio_preview.svg").stat().st_size > 100 and dp.get("passed") and dp.get("conserved_elements", 0) > 0 and "c-k1" in (dp.get("modified") or []), dp

def _s4_partial(tmp, refs):
  b = tmp / "s4"; wk, out = b / "work", b / "output"; svg, man, itk = refs
  _run("audit_export.py", ["--mode", "checkpoint", "--svg", svg, "--manifest", man, "--intake", itk, "--status", "partial", "--case-id", "SYN-CHK-04", "--work", wk, "--out-dir", out])
  _run("audit_export.py", ["--mode", "final", "--svg", out / "fig.svg", "--manifest", man, "--intake", itk, "--work", wk, "--out-dir", out, "--preview-checked"])
  assert _RJ(out / "result.json")["status"] == "partial"

def _s5_blocked(tmp):
  b = tmp / "s5"; inp, wk, out = b / "input", b / "work", b / "output"; inp.mkdir(parents=True)
  _WJ(wk / "intake_summary.json", {"input_dir": str(inp), "mode": "BLOCKED_MISSING_INPUT", "missing_declared_files": ["missing_primary.pdf"], "corrupt_files": [{"file": "corrupt.pdf", "error": f"Truncated PDF at {inp / 'corrupt.pdf'}"}]})
  _run("audit_export.py", ["--mode", "blocked", "--intake", wk / "intake_summary.json", "--case-id", "SYN-CHK-05", "--work", wk, "--out-dir", out])
  res = _RJ(out / "result.json"); cm, dump = res.get("content_map") or {}, json.dumps(res)
  assert res["status"] == "blocked" and cm.get("entities") == [] and cm.get("edges") == [] and isinstance(cm.get("source_refs"), list) and cm.get("uncertainty")
  assert str(tmp) not in dump and str(inp) not in dump, "temp path leaked"

def _s6_hygiene():
  raw = (SKILL_ROOT / "SKILL.md").read_bytes(); txt = raw.decode("utf-8"); ls = txt.splitlines()
  desc = next(l.split("description:", 1)[1].strip() for l in ls if l.startswith("description:"))
  qi = ls.index("## Inline API Quick-Card")
  assert len(raw) <= 7680 and b"\r" not in raw and desc.isascii() and len(desc) <= 460 and len(ls) - qi <= 42
  assert not any(bad in txt for bad in ("paint" + "-order", "<" + "filter", "&#" + "8203;"))
  for rel, cap in (("references/layout_recipes.md", 7200), ("examples/create_and_quant_example.md", 6800)):
    rb = (SKILL_ROOT / rel).read_bytes()
    assert len(rb) <= cap and b"\r" not in rb, f"{rel} size={len(rb)}>{cap} or CRLF"
  prose = "Actual source plus artifacts/workorder.json and data when relevant; omit unrelated tables."
  assert intake._fvals(prose) == [] and intake._fvals([prose, "data/quant.csv"]) == ["data/quant.csv"], "intake._fvals prose leak"
  assert intake._fvals("data/*.csv") == [] and intake._fvals("See paper.pdf") == [], "intake._fvals glob/prose leak"
  tsvg = bc.Canvas(640, 200, title="IC50 10 uM", subtitle="P_tet vs P_value Prot_R100A").to_svg()
  assert ">50</tspan>" in tsvg and ">tet</tspan>" in tsvg and any(m in tsvg for m in ("10 \u00b5M", "10 \u03bcM")), "typography render missing"
  assert "P_tet" not in tsvg and "10 uM" not in tsvg and "P_value" in tsvg and "Prot_R100A" in tsvg, "typography guard failed"
  sc = bc.Canvas(640, 260, title="Legend Channels")
  sc.add_node("n1", "Kinase-A", 200, 120, significance="*", size_scale=1.15, source_ref="quant.csv")
  sc.add_auto_legend()
  lsvg, lman = sc.to_svg(), sc.to_manifest()
  leg = lsvg.split('<g id="auto-legend">', 1)[1].split("</g>", 1)[0]
  assert "p&lt;0.05" in leg and "Node size" in leg, "significance/size_scale legend entries missing"
  ef, lch = lman["encoding_flags"], lman.get("legend_channels") or []
  assert ef.get("significance") is True and ef.get("size_scale") is True and {"significance", "size_scale"} <= set(lch), (ef, lch)

def main():
  results, failed = [], 0
  with tempfile.TemporaryDirectory(prefix="bio_v6_chk_") as td:
    tmp, s1_refs = Path(td), None
    for name, fn in [("1_create_quant", lambda: _s1_create_quant(tmp)), ("2_edit_svg", lambda: _s2_edit_svg(tmp)), ("3_edit_drawio", lambda: _s3_edit_drawio(tmp)), ("4_partial_status", lambda: _s4_partial(tmp, s1_refs)), ("5_blocked_status", lambda: _s5_blocked(tmp)), ("6_preflight_hygiene", _s6_hygiene)]:
      try:
        rv = fn()
        if name == "1_create_quant": s1_refs = rv
        results.append((name, "PASS", ""))
      except Exception as e:
        failed += 1; results.append((name, "FAIL", str(e)[:180]))
  for n, st, msg in results: print(f"[{st}] {n}" + (f" :: {msg}" if msg else ""))
  print(f"SUMMARY: {len(results) - failed}/{len(results)} passed")
  return 1 if failed else 0

if __name__ == "__main__":
  raise SystemExit(main())
