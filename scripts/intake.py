#!/usr/bin/env python3
"""Standalone multi-format intake & env probe (domain-agnostic)."""
import argparse,base64 as _b64,csv,hashlib,html,importlib,io,json,os,re,shutil,signal,struct,subprocess as _sp,sys,tempfile,time,urllib.parse as _up,zipfile,zlib
import xml.etree.ElementTree as ET
from pathlib import Path
P=Path
sys.dont_write_bytecode=True
for _s in (sys.stdout,sys.stderr):
 if hasattr(_s,"reconfigure"):_s.reconfigure(encoding="utf-8",errors="replace")
_E,_W,_I=Exception,sys.platform=="win32",re.I
_rc,_rs,_rm,_xs,_jl=re.compile,re.search,re.match,ET.fromstring,json.loads
def _opt(m):
 try:return importlib.import_module(m)
 except _E:return None
fitz,openpyxl,_YAML,_LXML,_PIL=map(_opt,("fitz","openpyxl","yaml","lxml.etree","PIL.Image"))
SKILL_DIR=P(__file__).resolve().parent.parent
STDOUT_CAP,BUDGET_S,KEY_CAP,MAX_FONTS=3200,28.0,30_000,8
NA_SET=frozenset(" na n/a nan null none missing - #n/a nd n.d.".split(" "))
_SP,_EV,_AT=r"(?:Extended\s+Data\s+|Supplementary\s+|Supp\.?\s+)?",r"\b(edit|revise|modify|update|patch)\s+(the\s+)?",r"(?:existing|provided|source|original|attached)"
SCI_RE=_rc(r"\b(protein|gene|pathway|kinase|receptor|membrane|cytosol|nucleus|organelle|enzyme|ligand|substrate|metabolite|transcription|signaling|phospho|expression|regulation|inhibits?|activates?|translocat|promoter|cataly[sz]|cell|tissue|assay|cohort|mechanism|cascade|complex|domain|residue|binding|transport|flux)\b",_I)
FIG_RE=_rc(rf"(?:\b{_SP}(?:Fig(?:ure)?\.?|Scheme|Model|Schematic)[\s_]*(S?\d+[A-Za-z]?)|(?:补充|附)?图\s*(S?\d+[A-Za-z]?))",_I)
CAP_RE=_rc(rf"^\s*(?:{_SP}(?:Fig(?:ure)?\.?|Scheme|Model|Schematic)\s*S?\d+[A-Za-z]?(?:\s*[.:—\-|]|\s+[A-Z]|$)|(?:补充|附)?图\s*S?\d+[A-Za-z]?(?:\s*[.:：—\-|\s]|$))",_I)
TAB_RE=_rc(rf"^\s*(?:{_SP}Table\s*S?\d+[A-Za-z]?(?:\s*[.:—\-|]|\s+[A-Z]|$)|(?:补充|附)?表\s*S?\d+[A-Za-z]?(?:\s*[.:：—\-|\s]|$))",_I)
VIS_RE=_rc(r"\b(model|mechanism|pathway|schematic|signaling|working\s+model|graphical\s+abstract|cascade|workflow|overview)\b|机制|通路|模式图|示意图",_I)
REF_RE=_rc(r"(?:^|\n)\s*(?:references|bibliography|acknowledg?ements?|参考文献)\b",_I)
REFH_RE=_rc(r"(?:^|\n)\s*(?:\d+\.?\s+)?(?:references|bibliography|参考文献)\b",_I)
ID_RE=_rc(r"^(id|gene|symbol|gene_?id|gene_?symbol|protein|name|feature|metabolite|compound|sample|key|locus|accession|target)$",_I)
_SVG_K=tuple(f"{x}_svg" for x in "source input existing target base original".split())
_DIO_K=tuple(f"{x}_drawio" for x in "source input existing target base original".split())
_ESVG_RE=_rc(rf"{_EV}(?:{_AT}\s+(?:svg|vector|figure|diagram|pathway)|\.?svg\b)|source[- ]preserving\s+edit|修改现有|编辑现有|保留原图",_I)
_EDIO_RE=_rc(rf"{_EV}{_AT}?\s*(\.?drawio|mxfile|flowchart|diagram)\b|修改.*drawio|编辑.*drawio",_I)
_IMG_EXT,_TXT_EXT=frozenset(".png .jpg .jpeg .tif .tiff .webp".split()),frozenset(".txt .md .tex .rst".split())
_TESS_CACHE=None
_is,_wh,_isf,_now=isinstance,shutil.which,os.path.isfile,time.monotonic
_lt=lambda t:t.split("}",1)[1] if _is(t,str) and "}" in t else str(t)
_nc=lambda v:"" if (v is None or (_is(v,float) and v!=v)) else v
_rel=lambda p,inp:str(p.relative_to(inp)).replace("\\","/")
_wt=lambda p,s:p.write_text(s+"\n","utf-8",newline="\n")
_ab,_jd,_mk,_st,_uq=lambda p:os.path.abspath(str(p)),lambda o:json.dumps(o,ensure_ascii=False),lambda p:p.mkdir(parents=True,exist_ok=True),lambda x:str(x).strip(),lambda it:list(dict.fromkeys(it))
_ce=lambda r,e,t=None:{"file":r,**({"type":t} if t else {}),"corrupt":True,"error":str(e)}
_ok=lambda r,**k:{"file":r,"corrupt":False,**k}
def _kill(pr):
 try:_sp.run(["taskkill","/T","/F","/PID",str(pr.pid)],stdout=_sp.DEVNULL,stderr=_sp.DEVNULL,timeout=8) if _W else os.killpg(os.getpgid(pr.pid),signal.SIGKILL)
 except _E:
  try:pr.kill()
  except _E:pass
 try:pr.wait(timeout=2)
 except _E:pass
def _cmd(cmd,to=12.0):
 pr=_sp.Popen(cmd,stdout=_sp.PIPE,stderr=_sp.PIPE,text=True,encoding="utf-8",errors="replace",creationflags=(_sp.CREATE_NEW_PROCESS_GROUP if _W else 0),start_new_session=not _W)
 try:o,e=pr.communicate(timeout=to);return pr.returncode,o,e
 except _sp.TimeoutExpired:_kill(pr);return -9,"",f"TIMEOUT_{to:.1f}s"
def _rtxt(p,cap=2_000_000):
 raw=p.read_bytes()[:cap]
 for enc in ("utf-8-sig","utf-8","gb18030","latin-1"):
  try:return raw.decode(enc)
  except _E:pass
 return raw.decode("utf-8","replace")
def _wj(p,obj):_mk(p.parent);_wt(p,json.dumps(obj,ensure_ascii=False,indent=2))
def _uniq(base,name,src):
 _mk(base);c,ab=base/name,_ab(src)
 if not c.exists():return c
 try:
  if c.suffix==".json" and _jl(c.read_text("utf-8","replace")).get("source_path")==ab:return c
 except _E:pass
 return base/f"{c.stem}_{hashlib.sha1(ab.encode('utf-8','replace')).hexdigest()[:8]}{c.suffix}"
def _walk(root):
 if not root.exists():return []
 out,seen=[],{os.path.realpath(str(root))}
 for dp,dns,fns in os.walk(str(root),followlinks=True):
  dns[:]=[d for d in sorted(dns) if (rd:=os.path.realpath(os.path.join(dp,d))) not in seen and not seen.add(rd)]
  for fn in sorted(fns):
   fp=P(dp)/fn
   try:
    if fp.is_file():out.append(fp)
   except OSError:pass
 return sorted(out,key=str)
def _pyaml(txt):
 if _YAML:
  try:return _YAML.safe_load(txt)
  except _E:pass
 rt,ck={},None
 for rl in txt.splitlines():
  st=rl.split("#",1)[0].strip()
  if not st:continue
  if st.startswith("- "):(rt.setdefault(ck,[]) if ck else rt.setdefault("_items",[])).append(st[2:].strip().strip("\"'"))
  elif ":" in st:k,v=(x.strip().strip("\"'") for x in st.split(":",1));ck,rt[k]=(k,[]) if v=="" else (None,v)
 return rt
def _tess_langs():
 global _TESS_CACHE
 if _TESS_CACHE is not None:return _TESS_CACHE
 if not (ts:=_wh("tesseract")):_TESS_CACHE=[];return _TESS_CACHE
 rc,out,_=_cmd([ts,"--list-langs"],5.0)
 _TESS_CACHE=[l.strip() for l in out.splitlines() if l.strip() and not l.lower().startswith("list of")] if rc==0 else ["eng"]
 return _TESS_CACHE
def _tess_lang(ls=None):
 av=set(_tess_langs() if ls is None else ls)
 return ("chi_sim+eng" if ("eng" in av or not av) else "chi_sim") if "chi_sim" in av else "eng"
def _ocr(img,to=7.0):
 if not (ts:=_wh("tesseract")) or not img.is_file():return "",""
 lg=_tess_lang();rc,o,_=_cmd([ts,str(img),"stdout","-l",lg,"--psm","6"],to)
 if rc==0 and o.strip():return o.strip(),lg
 if lg!="eng":
  rc2,o2,_=_cmd([ts,str(img),"stdout","-l","eng","--psm","6"],to)
  if rc2==0:return o2.strip(),"eng"
 return "",lg
def _parse_contract(case,wo):
 oc,keys,sts=case.get("output_contract"),"case_id status editable_source export_artifact content_map compliance_checks exceptions".split(),"complete partial blocked".split()
 _ms=lambda x:list(map(str,x))
 if _is(oc,list) and oc and all(_is(x,str) for x in oc):keys=list(oc)
 elif _is(oc,dict):
  pr=oc.get("properties") if _is(oc.get("properties"),dict) else None;st_=oc.get("status")
  for k in "required_fields required_keys required fields root_keys keys".split():
   if _is(oc.get(k),list) and oc[k]:keys=_ms(oc[k]);break
  else:
   if pr:keys=_ms(pr)
   elif "case_id" in oc or "status" in oc:keys=_ms(oc)
  ps=pr.get("status") if pr else None;pd_=ps if _is(ps,dict) else {}
  for v in (oc.get("allowed_statuses"),oc.get("status_enum"),oc.get("statuses"),pd_.get("enum"),st_ if _is(st_,list) else None):
   if _is(v,list) and v:sts=_ms(v);break
  else:
   ss=st_ if _is(st_,str) else (pd_.get("pattern") if _is(pd_.get("pattern"),str) else "")
   if hs:=(re.findall(r"\b(completed|complete|answered|partial_complete|partial|blocked|insufficient_evidence|input_error)\b",ss,_I) if ss else []):
    uq,ep=_uq(x.lower() for x in hs),[x.strip().strip("\"'`").lower() for x in re.split(r"[|/,]",ss)]
    if "completed" in uq and "complete" in uq and "completed" in ep and "complete" not in ep:uq.remove("complete")
    sts=uq
 sk="organizer_supplied_scope";sc=case.get(sk)
 return {"case_id":str(case.get("case_id") or wo.get("case_id") or "UNKNOWN_CASE"),"allowed_root_keys":keys,"allowed_statuses":sts,"output_contract_type":type(oc).__name__,"output_contract_raw":oc,sk:wo.get(sk) if sc is None else sc,"declared_domain":case.get("domain")}
def _col_idx(ref):
 if not (m:=_rm(r"^\$?([A-Za-z]+)",(ref or "").strip())):return None
 n=0
 for ch in m[1].upper():n=n*26+ord(ch)-64
 return n-1
def _is_num(s):
 try:float(s.replace(",","").rstrip("%"));return True
 except ValueError:return False
def _split_hdr(rw,ridxs=None):
 if not rw:return [],[],0,[]
 _vs=lambda r:[s for x in r if (s:=_st(x))]
 _ts=lambda vs:[v.lower() for v in vs if len(v)<=64 and v.lower() not in NA_SET and not _is_num(v)]
 mc,bi=max((len(_vs(r)) for r in rw[:5]),default=0),0
 for i in range(min(4,len(rw)-1)):
  vs,nv=_vs(rw[i]),_vs(rw[i+1]);ts,nt=_ts(vs),_ts(nv)
  grp=2<=len(vs)<len(nv) and len(nv)>len({x.lower() for x in nv}) and len(nt)>=2 and all(len(x)<=48 and not _is_num(x) for x in vs) and (len(vs)<0.5*mc or any(not _st(rw[i][c]) for c in range(min(len(rw[i]),len(rw[i+1])-1))))
  if grp or (len(vs)<=1 and mc>=2) or (len(vs)<0.5*mc and any(len(set(_ts(_vs(r))))>=len(set(ts))+2 for r in rw[i+1:min(len(rw),i+4)])):bi=i+1
  else:break
 hdr,pre=[_st(x) for x in rw[bi]],[]
 for r in rw[:bi][:3]:
  cr=[_st(x) for x in r]
  while cr and not cr[-1]:cr.pop()
  if cr:pre.append(cr)
 if bi>0:
  pv=[_st(x) for x in rw[bi-1]];pn,hn=_vs(pv),_vs(hdr)
  if 2<=len(pn)<len(hn) and len(hn)>len({x.lower() for x in hn}) and all(len(x)<=48 and not _is_num(x) for x in pn):
   cur,comb="",[]
   for ci,sub in enumerate(hdr):
    if ci<len(pv) and pv[ci]:cur=pv[ci]
    comb.append(f"{cur}:{sub}" if cur and sub and cur.lower()!=sub.lower() else (cur or sub))
   hdr=comb
 return hdr,rw[bi+1:],(ridxs[bi] if ridxs else bi),pre
def _parse_xlsx_stdlib(path):
 ns,ra={"s":"http://schemas.openxmlformats.org/spreadsheetml/2006/main"},"{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
 out,unc={},{}
 _tx=lambda e:"".join(t.text or "" for t in e.findall(".//s:t",ns))
 with zipfile.ZipFile(path) as zf:
  zn,xr=set(zf.namelist()),lambda n:_xs(zf.read(n))
  sh=[_tx(si) for si in xr("xl/sharedStrings.xml").findall(".//s:si",ns)] if "xl/sharedStrings.xml" in zn else []
  rm={r.get("Id",""):os.path.normpath(t if (t:=(r.get("Target") or "").lstrip("/")).startswith("xl/") else f"xl/{t}").replace("\\","/") for r in (xr("xl/_rels/workbook.xml.rels") if "xl/_rels/workbook.xml.rels" in zn else ()) if _lt(r.tag)=="Relationship" and r.get("Id")}
  ws=xr("xl/workbook.xml").findall(".//s:sheet",ns) if "xl/workbook.xml" in zn else []
  ord_s=[(s.get("name") or f"Sheet{i+1}",tgt) for i,s in enumerate(ws) if (tgt:=rm.get(s.get(ra) or s.get("id") or "","")) in zn]
  if not ord_s:
   sfs=sorted((n for n in zn if _rm(r"xl/worksheets/sheet\d+\.xml$",n)),key=lambda n:int(_rs(r"\d+",P(n).stem)[0]))
   ord_s=[(ws[i].get("name") if i<len(ws) and ws[i].get("name") else P(sf).stem,sf) for i,sf in enumerate(sfs)]
  for sn,sf in ord_s:
   srows,ridxs,mc,uc=[],[],-1,0
   for r_i,re_ in enumerate(xr(sf).findall(".//s:sheetData/s:row",ns)):
    row,nxt={},0
    for c in re_.findall("s:c",ns):
     ci=_col_idx(c.get("r"));ci=nxt if ci is None else ci;nxt=ci+1
     ta,ve,ise,fe=c.get("t",""),c.find("s:v",ns),c.find("s:is",ns),c.find("s:f",ns);vt=ve.text if ve is not None else None
     if fe is not None and not (vt or "").strip():uc+=1
     if ta=="s" and vt is not None:val=sh[int(vt)] if 0<=int(vt)<len(sh) else vt
     elif ta=="inlineStr" and ise is not None:val=_tx(ise)
     elif ta=="b" and vt is not None:val="TRUE" if vt.strip()=="1" else "FALSE"
     else:val=vt if vt is not None else ""
     if val!="":row[ci]=val;mc=max(mc,ci)
    if any(_st(v) for v in row.values()):srows.append(row);ridxs.append(int(ra_)-1 if (ra_:=re_.get("r")) and ra_.isdigit() else r_i)
   out[sn]=_split_hdr([[r.get(i,"") for i in range(mc+1)] for r in srows] if srows and mc>=0 else [],ridxs)
   if uc:unc[sn]=uc
 return out,unc
def _prof(hdr,rows):
 nc=max(len(hdr),max((len(r) for r in rows),default=0))
 cols=[hdr[i] if i<len(hdr) and _st(hdr[i]) else f"col_{i+1}" for i in range(nc)]
 nr=[[_nc(r[i]) if i<len(r) else "" for i in range(nc)] for r in rows]
 nrng,nac,nas={},{},[]
 for ci,h in enumerate(cols):
  vs,na=[],0
  for r in nr:
   s=_st(r[ci])
   if s.lower() in NA_SET:
    na+=1
    if len(nas)<12 and _st(r[0]):nas.append(f"{r[0]}:{h}=NA")
   else:
    try:
     if (fv:=float(s.replace(",","")))==fv:vs.append(fv)
    except ValueError:pass
  nac[h]=na
  if vs:nrng[h]={"min":round(min(vs),4),"max":round(max(vs),4),"n":len(vs),"na":na}
 ici=next((i for i,h in enumerate(cols) if ID_RE.match(h.strip())),0)
 seen={}
 for r in nr:
  if ici<len(r) and (k:=_st(r[ici])) and k.lower() not in NA_SET:seen.setdefault(k,[]).append(tuple(_st(x) for x in r))
 dups=[k for k,v in seen.items() if len(v)>1];confs=[k for k in dups if len(set(seen[k]))>1]
 return {"dimensions":{"rows":len(nr),"cols":nc},"headers":hdr,"columns":cols,"row_count":len(nr),"numeric_ranges":nrng,"na_counts":nac,"total_na":sum(nac.values()),"na_cells_sample":nas,"sample_rows":nr[:12],"id_column":cols[ici] if cols else None,"duplicate_id_count":len(dups),"duplicate_ids":dups[:12],"conflict_count":len(confs),"conflicting_ids":confs[:12]}
def _parse_table(p,wd,rel,force_stdlib=False):
 ext=p.suffix.lower()
 if ext in (".csv",".tsv"):
  try:rows=[r for r in csv.reader(io.StringIO(_rtxt(p),newline=""),delimiter="\t" if ext==".tsv" else ",") if any(c.strip() for c in r)]
  except _E as e:return _ce(rel,e)
  if not rows:return _ce(rel,"Empty table")
  h,b,op=[c.strip() for c in rows[0]],rows[1:],_uniq(wd/"intake/tables",f"{p.stem}.json",p)
  _wj(op,{"file":rel,"source_path":_ab(p),"headers":h,"rows":b})
  return _ok(rel,backend="stdlib_csv",json_path=str(op),**_prof(h,b))
 data,unc,be,errs={},{},"",[]
 _sh=lambda ra:_split_hdr(*zip(*(([_nc(x) for x in r],ri) for ri,r in enumerate(ra) if any(_st(_nc(x)) for x in r)))) if any(any(_st(_nc(x)) for x in r) for r in ra) else ([],[],0,[])
 if ext==".xlsx" and openpyxl and not force_stdlib:
  wb=wbf=None;_lw=lambda d:openpyxl.load_workbook(str(p),data_only=d,read_only=True)
  try:
   wb,rv=_lw(True),{}
   for sn in wb.sheetnames:ra=list(wb[sn].iter_rows(values_only=True));rv[sn]=ra;data[sn]=_sh(ra)
   wb.close();wb=None;be="openpyxl"
   try:
    wbf=_lw(False)
    for sn in wbf.sheetnames:
     sr,uc=rv.get(sn,()),0
     for ri,fr in enumerate(wbf[sn].iter_rows(values_only=True)):
      if ri>=5000:break
      dr=sr[ri] if ri<len(sr) else ()
      for ci,fv in enumerate(fr):
       if _is(fv,str) and fv.startswith("=") and (ci>=len(dr) or dr[ci] is None):uc+=1
     if uc:unc[sn]=uc
   except _E:pass
  except _E as e:errs.append(f"openpyxl:{e}");data,unc={},{}
  finally:
   for x in (wb,wbf):
    if x:
     try:x.close()
     except _E:pass
 if not be and not force_stdlib and (pd:=_opt("pandas")):
  try:
   for sn,df in pd.read_excel(str(p),sheet_name=None,header=None,dtype=object).items():data[str(sn)]=_sh(df.values.tolist())
   be="pandas"
  except _E as e:errs.append(f"pandas:{e}");data={}
 if not be and ext==".xlsx":
  try:data,unc=_parse_xlsx_stdlib(p);be="stdlib_zip_xml"
  except _E as e:return _ce(rel,"; ".join(errs+[str(e)]))
 if not be and ext==".xls":
  if p.read_bytes()[:8]!=b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":return _ce(rel,"Invalid .xls header")
  return _ok(rel,backend="unavailable_xls",bytes=p.stat().st_size,note="; ".join(errs)[:140],sheet_names=[],sheets={})
 profs={sn:{**_prof(h,r),"header_row_idx":hi,**({"pre_header_rows":ph} if ph else {}),**({"uncached_formulas":unc[sn]} if unc.get(sn,0)>=3 else {})} for sn,(h,r,hi,ph) in data.items()}
 uc_tot,op=sum(unc.values()),_uniq(wd/"intake/tables",f"{p.stem}.json",p)
 _wj(op,{"file":rel,"source_path":_ab(p),"backend":be,**({"uncached_formulas":uc_tot} if uc_tot>=3 else {}),"sheets":{sn:{"header_row_idx":hi,"pre_header_rows":ph,"headers":h,"rows":r} for sn,(h,r,hi,ph) in data.items()}})
 return _ok(rel,backend=be,sheet_names=list(profs),sheets=profs,json_path=str(op),**({"uncached_formulas":uc_tot,"warning":f"{uc_tot} uncached Excel formulas returned None"} if uc_tot>=3 else {}))
def _ppm(pdf,pn,dst,dpi=160,to=10.0):
 if not (pm:=_wh("pdftoppm")):return False
 _mk(dst.parent)
 return _cmd([pm,"-png","-r",str(dpi),"-f",str(pn),"-l",str(pn),"-singlefile",str(pdf),str(dst.with_suffix(""))],to)[0]==0 and dst.is_file() and dst.stat().st_size>64
def _pdf_fb(pdf):
 err=""
 if pl:=_opt("pdfplumber"):
  try:
   with pl.open(str(pdf)) as d:return "pdfplumber",[pg.extract_text() or "" for pg in d.pages],""
  except _E as e:err=f"pdfplumber:{e}"
 for mn in ("pypdf","PyPDF2"):
  if mod:=_opt(mn):
   try:return mn,[pg.extract_text() or "" for pg in mod.PdfReader(str(pdf)).pages],""
   except _E as e:err=f"{mn}:{e}"
 pi=_wh("pdfinfo")
 ni=int(m[1]) if pi and (rc_o:=_cmd([pi,str(pdf)],6.0))[0]==0 and (m:=_rs(r"^Pages:\s*(\d+)",rc_o[1],re.M)) else None
 if pt:=_wh("pdftotext"):
  rc,o,e=_cmd([pt,str(pdf),"-"],12.0)
  if rc==0:
   ps=o.split("\f")
   if len(ps)>1 and not ps[-1]:ps.pop()
   if ni and ni>len(ps):ps.extend([""]*(ni-len(ps)))
   return "pdftotext",ps or [""]*(ni or 1),""
  err=f"pdftotext:{e.strip()[:80]}"
 return ("pdfinfo_only",[""]*ni,"") if ni and ni>0 else (None,[],err or "No PDF parser")
def _match_fig(txt,toks):
 if not toks or not txt:return False
 nt=" ".join(re.sub(r"[._]+"," ",txt.lower()).split())
 for t in toks:
  tl=" ".join(re.sub(r"[._]+"," ",str(t).lower()).split())
  if (m:=_rm(r"^(extended data fig(?:ure)?|supplementary fig(?:ure)?|supp fig(?:ure)?|fig(?:ure)?|scheme|model|schematic|(?:补充|附)?图)\s*(s?\d+)",tl)):
   k,num=m[1],m[2];d=re.sub(r"^s?0*(?=\d)","",num)
   if k.startswith(("supp","ext")) or (k.startswith("fig") and num.startswith("s")):pat=rf"\b(?:(?:supplementary|supp|extended data)\s+fig(?:ure)?\s*(?:s\s*)?|fig(?:ure)?(?:\s+s\s*|s))0*{d}(?!\d)"
   elif k.startswith("fig"):pat=rf"(?<!supplementary )(?<!supp )(?<!extended data )\bfig(?:ure)?\s*0*{d}(?!\d)"
   elif k.endswith("图"):pat=rf"(?:(?:补充|附)图\s*(?:s\s*)?|图\s*s\s*)0*{d}(?!\d)" if (k!="图" or num[0]=="s") else rf"(?<!补充)(?<!附)图\s*0*{d}(?!\d)"
   else:pat=rf"\b{re.escape(k)}\s*{'s' if num.startswith('s') else ''}0*{d}(?!\d)"
   if _rs(pat,nt):return True
  elif tl and (_rs(rf"(?<![a-z0-9]){re.escape(tl)}(?!\d)",nt) if tl[-1].isdigit() else tl in nt):return True
 return False
def _caps(txt,ht=None,rx=CAP_RE):
 ls,out,seen,i=txt.splitlines(),[],set(),0
 while i<len(ls):
  if rx.match(ln:=ls[i].strip()):
   buf,j=[ln],i+1
   while j<len(ls) and len(buf)<7 and ls[j].strip() and not CAP_RE.match(ls[j].strip()) and not TAB_RE.match(ls[j].strip()) and not REF_RE.match(ls[j].strip()):buf.append(ls[j].strip());j+=1
   c=" ".join(" ".join(buf).split())[:520]
   if (len(c)>=12 or (len(c)>=6 and ht and _match_fig(c,ht))) and c[:60].lower() not in seen:seen.add(c[:60].lower());out.append(c)
   i=j
  else:i+=1
 return out
def _parse_pdf(p,wd,rdir,hints,eocr,max_p,t0,bud,rel):
 sz,slug=p.stat().st_size,f"{p.stem}_{hashlib.sha256(p.read_bytes()[:65536]).hexdigest()[:8]}"
 odir=wd/"intake/pdf"/slug;_mk(odir)
 _pe=lambda e:{"file":rel,"slug":slug,"corrupt":True,"is_scanned":False,"error":e,"pages":0}
 _el=lambda:_now()-t0
 if sz<64 or b"%PDF-" not in p.read_bytes()[:1024]:return _pe(f"Invalid PDF ({sz}B)")
 fdoc,be,texts,imgs,draws,sd,fe=None,"",[],[],[],False,""
 if fitz:
  try:
   fdoc,be=fitz.open(str(p)),"pymupdf"
   for pg in fdoc:
    texts.append(pg.get_text("text") or "");ni=len(pg.get_images(full=True));imgs.append(ni);nd=0
    if not ni and not sd:
     td0=_now()
     if td0-t0>min(8.0,bud*0.3):sd=True
     else:
      try:nd=len(pg.get_drawings())
      except _E:pass
      sd=(_now()-td0)>0.8
    draws.append(nd)
  except _E as exc:
   if fdoc:fdoc.close();fdoc=None
   be,fe="",f"{exc}; "
 if not be:
  be,texts,f2=_pdf_fb(p)
  if not be:
   if not fe and b"%%EOF" in p.read_bytes()[-2048:] and f2=="No PDF parser":return _ok(rel,slug=slug,is_scanned=False,backend="unavailable",pages=0,total_chars=0)
   return _pe(f"{fe}{f2}")
  imgs=draws=[0]*len(texts)
 try:
  if not (np:=len(texts)):return _pe("0 pages")
  hp,ht,meta,chunks,cands,scans=set(hints["pages"]),hints["fig_tokens"],[],[],[],[]
  for i,txt in enumerate(texts):
   pn,ni,nd,sl=i+1,imgs[i],draws[i],len(txt.strip())
   isc=sl<160 or (sl<360 and ni>0)
   if isc:scans.append(pn)
   cp=_caps(txt,ht)
   hf=bool((cp and _match_fig("\n".join(cp),ht)) or (ht and (ni or nd>=25 or cp) and _match_fig(txt,ht)))
   rk=0 if (pn in hp or hf) else (1 if cp and any(VIS_RE.search(c) for c in cp) else (2 if cp else (3 if isc else (4 if ni or nd>=25 else (5 if pn==1 and np<=2 else 9)))))
   if rk<9:cands.append((rk,pn))
   meta.append({"page":pn,"chars":len(txt),"images":ni,"suspected_scan":isc,"captions":cp,"matches_hint_fig":hf,"text":txt,"ocr_text":"","rendered_png":None})
   chunks.append(f"=== PAGE {pn} ===\n{txt}")
  is_scanned=sum(len(m["text"].strip()) for m in meta)<max(80,np*40) or len(scans)==np
  chosen=(_uq([pn for pn in eocr if 1<=pn<=np]+[pn for _,pn in sorted(cands)]) or [1])[:max_p]
  _mk(rdir);oc_n,oc_lg,rpngs=0,"",[]
  for pn in chosen:
   if _el()>bud:break
   pp,dpi,ok=rdir/f"{slug}_p{pn}.png",(180 if pn in scans or pn in eocr else 150),False
   if fdoc:
    try:fdoc[pn-1].get_pixmap(dpi=dpi,alpha=False).save(str(pp));ok=pp.is_file() and pp.stat().st_size>64
    except _E:pass
   if not ok:ok=_ppm(p,pn,pp,dpi,min(10.0,max(3.0,bud-_el())))
   if not ok:continue
   pm=meta[pn-1];pm["rendered_png"]=str(pp);rpngs.append(str(pp))
   if (pn in scans or pn in eocr or is_scanned) and oc_n<min(8,max_p) and bud-_el()>2.0:
    ot,ol=_ocr(pp,min(6.0,bud-_el()-0.5))
    if ol:oc_lg=ol
    if ot:oc_n+=1;pm["ocr_text"]=ot;_wt(odir/f"ocr_page_{pn}.txt",ot);chunks.append(f"=== PAGE {pn} OCR ({ol}) ===\n{ot}")
  _wj(odir/"pages_text.json",meta)
  ftxt="\n\n".join(chunks);ftp=odir/"full_text.txt";_wt(ftp,ftxt);ksp=idxp=None
  if np>=3:
   ft_n,cur,rows=ftxt.count("\n")+1,1,[]
   for i,m in enumerate(meta):
    ch,tx,oc=chunks[i],m["text"],m["ocr_text"];l1,l2=cur,cur+ch.rstrip("\n").count("\n");cur+=ch.count("\n")+2
    src=tx+(f"\n{oc}" if oc else "")
    ls_=[s for l in src.splitlines() if len(s:=" ".join(l.split()))>=4 and not _rm(r"^[\d\s\-–—|/.,]+$",s)]
    nc_=[s for s in ls_ if not CAP_RE.match(s) and not TAB_RE.match(s)]
    sn=" — ".join((nc_ or ls_)[:2])[:90] if ls_ else "(no text)"
    ac=_uq([*m["captions"],*(_caps(oc,ht) if oc else ()),*_caps(src,None,TAB_RE)])
    rows.append((m["page"],l1,l2,sn,ac))
   hdr,idx_s=f"# Paper Index: {rel} ({np} pages, full_text.txt: {ft_n} lines)\nfull_text: {ftp}",""
   for sc_,cc_ in ((90,180),(70,130),(50,95),(35,65),(24,45)):
    cand="\n".join([hdr]+[f"- p{pn} (lines {a}-{b}): {sn[:sc_]}"+"".join(f"\n  * {c[:cc_]}" for c in cs) for pn,a,b,sn,cs in rows])
    if len(cand)<=5950:idx_s=cand;break
   ip=odir/"paper_index.md";_wt(ip,idx_s or cand[:5930]+"\n...[TRUNC<=6000]");idxp=str(ip)
  if np>4:
   sel,used=[],0
   rp=next((m["page"] if REFH_RE.search(m["text"][:800]) else m["page"]+1 for m in meta if m["page"]>np*0.5 and REFH_RE.search(m["text"])),np+1)
   sc_=lambda m:(18 if m["matches_hint_fig"] else 0)+(14 if m["page"]==1 else 0)+(12 if m["page"] in hp or m["ocr_text"] else 0)+(8 if m["rendered_png"] or m["images"] else 0)+(6 if m["captions"] else 0)-(14 if (REF_RE.search(m["text"][:400]) or m["page"]>=rp) and not (m["images"] or m["captions"] or m["page"] in hp) else 0)
   for sc,m in sorted(((sc_(m),m) for m in meta),key=lambda x:-x[0]):
    if sc<0 and sel:break
    b_=f"=== PAGE {m['page']} ===\n{m['text'][:6000]}"+(f"\n[OCR]\n{m['ocr_text'][:1600]}" if m["ocr_text"] else "")
    if used+len(b_)<=KEY_CAP or not sel:sel.append((m["page"],b_));used+=len(b_)
   ks=odir/"key_sections.txt";_wt(ks,"\n\n".join(b_ for _,b_ in sorted(sel)));ksp=str(ks)
  return _ok(rel,slug=slug,backend=be,pages=np,total_chars=sum(m["chars"] for m in meta),is_scanned=is_scanned,scan_pages=scans,rendered_pages=[f"p{pn}" for pn in chosen if meta[pn-1]["rendered_png"]],rendered_png_paths=rpngs,ocr_pages_done=oc_n,ocr_lang_used=oc_lg or None,full_text_path=str(ftp),paper_index=idxp,key_sections_path=ksp,text_dir=str(odir),sample_text=ftxt[:3000])
 finally:
  if fdoc:fdoc.close()
def _ooxml_lines(root,pptx=False):
 pt=lambda el:" ".join("".join(c.text if (_lt(c.tag)=="t" and c.text) else (" " if _lt(c.tag) in ("tab","br","cr") else "") for c in el.iter()).split())
 out,seen=[],set()
 if pptx:
  for tb in (e for e in root.iter() if _lt(e.tag)=="tbl"):
   for tr in (c for c in tb if _lt(c.tag)=="tr"):
    if any(cs:=[" ".join(te.text.strip() for te in tc.iter() if _lt(te.tag)=="t" and te.text and not seen.add(id(te))) for tc in tr if _lt(tc.tag)=="tc"]):out.append(" | ".join(cs))
  for pe in (e for e in root.iter() if _lt(e.tag)=="p"):
   if t:=" ".join("".join(te.text for te in pe.iter() if _lt(te.tag)=="t" and te.text and id(te) not in seen and not seen.add(id(te))).split()):out.append(t)
  if ex:=[e.text.strip() for e in root.iter() if _lt(e.tag)=="t" and e.text and e.text.strip() and id(e) not in seen]:out.append(" ".join(ex))
  return out
 for ch in next((e for e in root.iter() if _lt(e.tag)=="body"),root):
  lt=_lt(ch.tag)
  if lt=="p" and (t:=pt(ch)):out.append(t)
  elif lt=="tbl":
   for tr in (e for e in ch.iter() if _lt(e.tag)=="tr"):
    if any(cs:=["; ".join(filter(None,(pt(p) for p in tc.iter() if _lt(p.tag)=="p"))) for tc in tr if _lt(tc.tag)=="tc"]):out.append(" | ".join(cs))
  elif lt in ("footnote","endnote") and (ch.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}id") or ch.get("id") or "") not in ("-1","0"):
   if ft:=" ".join(filter(None,(pt(p) for p in ch.iter() if _lt(p.tag)=="p"))):out.append(f"[{lt}] {ft}")
 return out
def _parse_docx(p,wd,rel):
 secs,media,hc,fc,fnc,tc=[],[],0,0,0,0
 try:
  with zipfile.ZipFile(p) as zf:
   ns,xr=sorted(zf.namelist()),lambda n:_xs(zf.read(n))
   for n in ns:
    if _rm(r"word/header\d*\.xml$",n) and (ls:=_ooxml_lines(xr(n))):hc+=1;secs.append(f"=== {P(n).name} ===\n"+"\n".join(ls))
   if "word/document.xml" in ns:
    dr=xr("word/document.xml");tc=sum(1 for e in dr.iter() if _lt(e.tag)=="tbl")
    if ls:=_ooxml_lines(dr):secs.append("=== Body ===\n"+"\n".join(ls))
   for fn in ("word/footnotes.xml","word/endnotes.xml"):
    if fn in ns and (ls:=_ooxml_lines(xr(fn))):fnc+=len(ls);secs.append(f"=== {P(fn).stem} ===\n"+"\n".join(ls))
   for n in ns:
    if _rm(r"word/footer\d*\.xml$",n) and (ls:=_ooxml_lines(xr(n))):fc+=1;secs.append(f"=== {P(n).name} ===\n"+"\n".join(ls))
    elif n.startswith("word/media/") and not n.endswith("/"):media.append({"name":n,"ext":P(n).suffix.lower(),"bytes":zf.getinfo(n).file_size})
 except _E as e:return _ce(rel,e,"docx")
 txt="\n\n".join(secs);op=_uniq(wd/"intake/docs",f"{p.stem}.txt",p);_wt(op,txt)
 return _ok(rel,type="docx",chars=len(txt),tables_count=tc,headers_count=hc,footers_count=fc,footnotes_count=fnc,media_inventory=media,text_path=str(op),preview=txt[:300])
def _parse_pptx(p,wd,max_p,t0,bud,rel):
 stxt,media,spngs,scnt=[],[],[],0
 try:
  with zipfile.ZipFile(p) as zf:
   ns,xr=zf.namelist(),lambda n:_xs(zf.read(n));se=sorted((int(m[1]),n) for n in ns if (m:=_rm(r"ppt/slides/slide(\d+)\.xml$",n)));scnt=len(se)
   for sn,sname in se:
    ls=_ooxml_lines(xr(sname),True)
    if (nn:=f"ppt/notesSlides/notesSlide{sn}.xml") in ns and (nl:=_ooxml_lines(xr(nn),True)):ls.append("[Notes] "+" ".join(nl))
    stxt.append(f"=== Slide {sn} ===\n"+("\n".join(ls) or "(no text)"))
   media=[{"name":mn,"ext":P(mn).suffix.lower(),"bytes":zf.getinfo(mn).file_size} for mn in sorted(ns) if mn.startswith("ppt/media/") and not mn.endswith("/")]
 except _E as e:return _ce(rel,e,"pptx")
 if (so:=_wh("soffice") or _wh("libreoffice")) and bud-(_now()-t0)>6.0:
  cdir,pid=wd/"intake/pptx_slides"/p.stem,os.getpid();_mk(cdir)
  lo_p=P("/tmp" if os.name=="posix" else tempfile.gettempdir())/f"lo_profile_{pid}"
  lo_u=f"file://{lo_p}" if os.name=="posix" else lo_p.resolve().as_uri()
  try:
   _mk(lo_p)
   if _cmd([so,f"-env:UserInstallation={lo_u}","--headless","--norestore","--nolockcheck","--convert-to","pdf","--outdir",str(cdir),str(p)],min(15.0,bud-(_now()-t0)-1.5))[0]==0 and (pc:=cdir/f"{p.stem}.pdf").is_file():
    if fitz:
     with fitz.open(str(pc)) as sd:
      for si in range(min(len(sd),max_p)):sp=cdir/f"slide_{si+1}.png";sd[si].get_pixmap(dpi=150,alpha=False).save(str(sp));spngs.append(str(sp))
    else:
     for si in range(min(scnt or 1,max_p)):
      if _ppm(pc,si+1,sp:=cdir/f"slide_{si+1}.png",150):spngs.append(str(sp))
  except _E:pass
  finally:shutil.rmtree(str(lo_p),ignore_errors=True)
 txt="\n\n".join(stxt);op=_uniq(wd/"intake/docs",f"{p.stem}.txt",p);_wt(op,txt)
 return _ok(rel,type="pptx",chars=len(txt),slides_count=scnt,media_inventory=media,slide_pngs=spngs,text_path=str(op),preview=txt[:300])
def _parse_drawio(p,wd,rel,pre=None):
 labels,nodes,edges,pinfo=[],[],[],[]
 try:
  root=_xs(_rtxt(p).encode()) if pre is None else pre
  models=[("Page-1",root)] if _lt(root.tag)=="mxGraphModel" else []
  for i,d in enumerate([] if models else root.findall(".//diagram")):
   dn=d.get("name") or f"Page-{i+1}"
   if len(d):models.append((dn,d[0]))
   elif td:=(d.text or "").strip():
    try:inner=_up.unquote(zlib.decompress(_b64.b64decode(td),-15).decode("utf-8","replace"))
    except _E:inner=_up.unquote(td)
    models.append((dn,_xs(inner.encode())))
  for dn,mr in models:
   gr=mr if (r_:=mr.find("root")) is None else r_;pn=pe=0
   for ch in gr:
    ct=_lt(ch.tag)
    if ct in ("object","UserObject"):cell=ch.find("mxCell");cid,rlbl=ch.get("id") or (cell.get("id") if cell is not None else ""),ch.get("label") or (cell.get("value") if cell is not None else "")
    elif ct=="mxCell":cell,cid,rlbl=ch,ch.get("id") or "",ch.get("value") or ""
    else:continue
    if cell is None:continue
    cg=cell.get;st,par,src,tgt=(cg(k) or "" for k in ("style","parent","source","target"));ge=cell.find("mxGeometry")
    gm={k:float(v) if _rm(r"^-?\d+(?:\.\d+)?$",v) else v for k in ("x","y","width","height") if (v:=ge.get(k)) is not None} if ge is not None else None
    cl=" ".join(html.unescape(re.sub(r"<[^>]+>"," ",rlbl)).split())
    if cl:labels.append(cl)
    bs={"page":dn,"id":cid,"label":cl,"geometry":gm or None}
    if cg("edge")=="1" or src or tgt:edges.append({**bs,"source":src,"target":tgt,"style":st[:200]});pe+=1
    elif cg("vertex")=="1" or (cid not in ("0","1") and (cl or gm)):nodes.append({**bs,"parent":par,"style":st[:180]});pn+=1
   pinfo.append({"name":dn,"nodes":pn,"edges":pe})
 except _E as e:return _ce(rel,e,"drawio")
 op=_uniq(wd/"intake",f"drawio_{p.stem}.json",p)
 _wj(op,{"file":rel,"source_path":_ab(p),"pages":pinfo,"nodes":nodes,"edges":edges})
 return _ok(rel,type="drawio",pages=pinfo,nodes_count=len(nodes),edges_count=len(edges),sample_labels=labels[:12],cells_preview=[f"{x['id']}->{x['label'][:28]}" for x in (*nodes,*edges) if x["label"]][:16],json_path=str(op))
def _inspect_svg(p,rel):
 raw=_rtxt(p)
 try:root=_LXML.fromstring(raw.encode(),_LXML.XMLParser(remove_comments=False,strip_cdata=False,resolve_entities=False)) if _LXML else _xs(raw.encode())
 except _E as e:return _ce(rel,e)
 ids,layers,ffs,ec,tc,top=set(),[],set(),0,0,set(root)
 for el in root.iter():
  if not _is(el.tag,str):continue
  ec+=1;t,eid=_lt(el.tag),el.get("id")
  if t=="text":tc+=1
  if eid:ids.add(eid)
  if t=="g" and eid and el in top:layers.append(eid)
  if ff:=(el.get("font-family") or ((m:=_rs(r"font-family\s*:\s*([^;]+)",el.get("style") or "",_I)) and m[1]) or ""):ffs.add(ff.split(",")[0].strip().strip("'\""))
 broken=[{"element_id":el.get("id") or _lt(el.tag),"missing_ref":m[1]} for el in root.iter() if _is(el.tag,str) for m in re.finditer(r"url\(\s*#([^)\s\"']+)\s*\)"," ".join(str(el.get(a) or "") for a in "marker-end marker-start marker-mid filter fill stroke clip-path mask style".split())) if m[1] not in ids]
 hd=raw[:8192].lower()
 return _ok(rel,viewBox=root.get("viewBox"),width=root.get("width"),height=root.get("height"),layers=layers,element_count=ec,text_count=tc,id_count=len(ids),broken_url_refs=broken[:30],font_families=sorted(filter(None,ffs))[:16],embedded_font_faces=[x.strip() for x in re.findall(r"@font-face\s*\{[^}]*font-family\s*:\s*['\"]?([^;'\"}\n]+)",raw,_I)[:10]],xmlns_dialects=[k for k,c in (("inkscape","inkscape"),("sodipodi","sodipodi"),("illustrator","adobe illustrator"),("adobe_ns","ns.adobe.com"),("biorender","biorender"),("matplotlib","matplotlib")) if c in hd],has_comments="<!--" in raw,has_cdata_style="<![CDATA[" in raw)
def _probe_img(p,rel,t0,bud):
 sz,w,h,fmt=p.stat().st_size,None,None,p.suffix[1:].upper()
 if _PIL:
  try:
   with _PIL.open(p) as im:w,h,fmt=im.width,im.height,str(im.format or fmt)
  except _E:pass
 if w is None and (hd:=p.read_bytes()[:32])[:8]==b"\x89PNG\r\n\x1a\n" and len(hd)>=24:w,h,fmt=(*struct.unpack(">II",hd[16:24]),"PNG")
 rec={"file":rel,"format":fmt,"width":w,"height":h,"bytes":sz}
 if sz<=4_000_000 and (w is None or max(w,h or 0)<=3600) and _wh("tesseract") and bud-(_now()-t0)>3.0:
  ot,ol=_ocr(p,4.0)
  if ot:rec["ocr_lang"],rec["ocr_preview"]=ol,ot[:360]
 return rec
def _probe_fonts():
 lp,lo,cz,cn,sl,sc=[],[],[],[],set(),set()
 prio="dejavusans.ttf liberationsans-regular.ttf notosans-regular arial.ttf helvetica".split()
 oth="dejavusans liberationsans notosans freesans carlito calibri roboto ubuntu".split()
 cjk="notosanscjk notosanssc sourcehansans wqy-microhei wqy-zenhei droidsansfallback notoserifcjk uming ukai msyh simhei simsun pingfang".split()
 def _add(fp,zh=False):
  if fp.suffix.lower() not in (".ttf",".otf",".ttc"):return
  sp,nl=str(fp),fp.name.lower();nc=re.sub(r"[\s_-]+","",nl)
  if zh:
   if sp not in sc and len(cz)<MAX_FONTS:sc.add(sp);cz.append(sp)
   return
  if sp not in sl and "mono" not in nl:
   if any(x in nl or (x.isalnum() and x in nc) for x in prio):sl.add(sp);lp.append(sp)
   elif len(lo)<MAX_FONTS and any(x in nl or x in nc for x in oth):sl.add(sp);lo.append(sp)
  if sp not in sc and len(cn)<MAX_FONTS and any(x in nl or x in nc for x in cjk):sc.add(sp);cn.append(sp)
 if os.name=="posix" and (fc:=_wh("fc-list")):
  for pat,zh in ((":lang=zh",True),(":",False)):
   rc,out,_=_cmd([fc,pat,"file"],5.0)
   if rc==0:
    for l in out.splitlines():
     if (rp:=(l.rsplit(":",1)[0] if ":" in l else l).strip()) and _isf(rp):_add(P(rp),zh)
 if not (lp or lo) or not (cz or cn):
  hm=P.home()
  for fd in (P("/usr/share/fonts"),P("/usr/local/share/fonts"),hm/".local/share/fonts",hm/".fonts",P(r"C:\Windows\Fonts")):
   if fd.is_dir():
    for fp in _walk(fd):_add(fp)
 return (lp+lo)[:MAX_FONTS],(cz+cn)[:MAX_FONTS]
def _probe_res(inp=None):
 ip=P(inp) if inp is not None else None
 ds=([ip/"environment",ip.parent/"environment",ip.resolve().parent/"environment"] if ip else [])+[P("/app/environment"),P("/input/environment")]
 cs=[d/n for d in ds for n in ("resources.yaml","resources.yml")]+([ip/"resources.yaml"] if ip else [])
 if not (p:=next((c for c in cs if c.is_file()),None)):return None
 raw=_rtxt(p,100_000);py=_pyaml(raw);it=[]
 for k,v in (list(py.items())[:12] if _is(py,dict) else ([("items",py)] if _is(py,list) else [])):
  if _is(v,list):
   ns=[s for x in v[:16] if x not in (None,"") and (s:=str(next((x[f] for f in "name tool id package command path".split() if x.get(f)),next(iter(x.values()),"")) if _is(x,dict) else x).strip())]
   if ns:it.append(f"{k}=[{','.join(ns[:10])}]")
  elif _is(v,dict):
   ks=[f"{a}:{b}" if not _is(b,(dict,list)) else str(a) for a,b in list(v.items())[:10] if b not in (None,"",[],{})]
   if ks:it.append(f"{k}={{{','.join(ks[:8])}}}")
  elif v not in (None,""):it.append(f"{k}={v}")
 try:da=_jl(json.dumps(py,default=str)) if _is(py,(dict,list)) else None
 except _E:da=None
 return {"path":str(p),"top_keys":list(map(str,py))[:16] if _is(py,dict) else [],"summary":"; ".join(it)[:260] or " ".join(raw.split())[:200],"data":da if da is not None and len(_jd(da))<=4000 else None}
def _probe_env(inp=None):
 mw="ms-playwright";bs=[P.home()/".cache"/mw,P("/root/.cache")/mw,P("/")/mw]
 if (ep:=os.environ.get("PLAYWRIGHT_BROWSERS_PATH","").strip()) and ep!="0":bs.insert(0,P(ep))
 if la:=os.environ.get("LOCALAPPDATA","").strip():bs.append(P(la)/mw)
 gp=("chromium-*/chrome-win*/chrome.exe","chromium_headless_shell-*/chrome-*/*shell*.exe") if _W else ("chromium-*/chrome-linux*/chrome","chromium_headless_shell-*/chrome-*/*shell*")
 pwb=next((str(h) for b in dict.fromkeys(bs) if b.is_dir() for g in gp for h in sorted(b.glob(g),reverse=True) if h.is_file() and (_W or os.access(str(h),os.X_OK))),None)
 pf,uc,em=r"C:\Program Files","/usr/bin/chromium",r"\Microsoft\Edge\Application\msedge.exe"
 chm=_wh("chromium") or _wh("chromium-browser") or (uc if _isf(uc) else None)
 chr_=_wh("google-chrome") or _wh("google-chrome-stable") or next((x for x in ("/usr/bin/google-chrome","/opt/google/chrome/chrome",pf+r"\Google\Chrome\Application\chrome.exe") if _isf(x)),None)
 edge=_wh("msedge") or next((x for x in (pf+" (x86)"+em,pf+em) if _isf(x)),None)
 ts=_wh("tesseract");tl=_tess_langs() if ts else [];lf,cf=_probe_fonts()
 return {"renderers":{"playwright_pkg":bool(_opt("playwright")),"playwright_browser":pwb,"chromium":chm,"google_chrome":chr_,"msedge":edge,"system_browser":chm or chr_ or edge or pwb,"inkscape":_wh("inkscape"),"rsvg_convert":_wh("rsvg-convert"),"cairosvg":bool(_opt("cairosvg"))},"tools":{**{k:_wh(k) for k in "pdftoppm pdftotext pdfinfo pdffonts".split()},"soffice":_wh("soffice") or _wh("libreoffice"),"tesseract":ts,"tesseract_langs":tl[:20],"tesseract_default_lang":_tess_lang(tl) if ts else None},"latin_font_files":lf,"cjk_font_files":cf,"resources_yaml":_probe_res(inp)}
def _fvals(x,inp=None):
 if _is(x,str):
  s=x.strip()
  if not s or len(s)>180 or s.endswith(("/","\\")) or _rs(r"[*?\n;]",s) or not _rs(r"[^/\\\s]\.[A-Za-z0-9]{2,6}$",s):return []
  if _rs(r"\s",s):
   if ("/" in s or "\\" in s) and s.count(" ")<=2 and not _rs(r"[^\S ]",s):return [s]
   if _is(inp,(str,os.PathLike)):
    try:
     if not P(s).is_absolute() and (P(inp)/s).is_file():return [s]
    except OSError:pass
   return []
  return [s]
 if _is(x,list):return [v for it in x for v in _fvals(it,inp)]
 if _is(x,dict):
  o=[]
  for k,v in x.items():
   if _is(v,(str,list)):o.extend(_fvals(v,inp))
   elif _is(v,dict):o.extend([z for fk in ("path","file","filename","src") for z in _fvals(v.get(fk),inp)] or _fvals(k,inp))
   elif _is(k,str) and v is not False:o.extend(_fvals(k,inp))
  return o
 return []
def run_intake(input_dir,out_path,render_pages_dir=None,max_pages=8,explicit_ocr=None,time_budget_s=BUDGET_S):
 t0,inp,outp=_now(),P(input_dir),P(out_path)
 wd,rdir=outp.parent,(P(render_pages_dir) if render_pages_dir else outp.parent/"pdf_pages")
 _mk(wd/"intake")
 files,corrupt,case=_walk(inp),[],{}
 cjp=inp/"case.json"
 if cjp.is_file():
  try:case=_jl(_rtxt(cjp))
  except _E as e:corrupt.append({"file":"case.json","error":str(e)})
 task=_rtxt(inp/"task.md") if (inp/"task.md").is_file() else ""
 wo_p=next((inp/n for n in "artifacts/figure-workorder.json figure-workorder.json artifacts/workorder.json workorder.json".split() if (inp/n).is_file()),None) or next(iter(sorted((p for p in files if p.suffix.lower()==".json" and "workorder" in p.name.lower()),key=lambda p:(len(p.relative_to(inp).parts),str(p)))),None)
 wo,wo_rel={},(_rel(wo_p,inp) if wo_p else None)
 if wo_p:
  try:wo=_jl(_rtxt(wo_p))
  except _E as e:corrupt.append({"file":wo_rel,"error":str(e)})
 contract=_parse_contract(case,wo)
 htxt=task+"\n"+_jd(wo)
 frefs=_uq(" ".join(m[0].split()) for m in FIG_RE.finditer(htxt))[:20]
 hints={"pages":_uq(int(m[1]) for m in re.finditer(r"\b(?:page|p\.?|pg\.?)\s*(\d{1,3})\b",htxt,_I) if 1<=int(m[1])<=500),"fig_refs":frefs,"fig_tokens":_uq(r.lower().replace(".","") for r in frefs)}
 witems=[wo]+[x for k in ("outputs","figures") for x in (wo.get(k) if _is(wo.get(k),list) else ()) if _is(x,dict)]
 decl=_uq(_fvals(case.get("runtime_files"),inp)+[v for it in witems for k in ("required_sources","required_tables",*_SVG_K,*_DIO_K) for v in _fvals(it.get(k),inp)])
 rels,names={_rel(p,inp).lstrip("./") for p in files},{p.name for p in files}
 missing=[d for d in decl if d.replace("\\","/").lstrip("./") not in rels and P(d).name not in names and not (inp/d).exists()]
 pdfs,tables,svgs,dios,docs,jfs,imgs,other,corpus=[],[],[],[],[],[],[],[],[htxt];ca=corpus.append
 skip={"case.json","task.md"}|({wo_rel} if wo_rel else set())
 for p in files:
  rel,ext,nl=_rel(p,inp),p.suffix.lower(),p.name.lower()
  if rel in skip or nl in ("resources.yaml","resources.yml") or nl.startswith("scientific-tools-provenance"):continue
  if ext==".pdf":r=_parse_pdf(p,wd,rdir,hints,explicit_ocr or [],max_pages,t0,time_budget_s,rel);pdfs.append(r)
  elif ext in (".csv",".tsv",".xlsx",".xls"):r=_parse_table(p,wd,rel);tables.append(r)
  elif ext==".docx":r=_parse_docx(p,wd,rel);docs.append(r)
  elif ext==".pptx":r=_parse_pptx(p,wd,max_pages,t0,time_budget_s,rel);docs.append(r)
  elif ext==".drawio":r=_parse_drawio(p,wd,rel);dios.append(r)
  elif ext==".svg":r=_inspect_svg(p,rel);svgs.append(r)
  elif ext in _IMG_EXT:imgs.append(_probe_img(p,rel,t0,time_budget_s));continue
  elif ext==".xml":
   try:
    xr=_xs(_rtxt(p).encode())
    r=_parse_drawio(p,wd,rel,xr) if _lt(xr.tag) in ("mxfile","mxGraphModel") else _ok(rel,type="xml",root_tag=_lt(xr.tag),elements=sum(1 for _ in xr.iter()),bytes=p.stat().st_size)
    (dios if r.get("type")=="drawio" else docs).append(r)
   except _E as e:r=_ce(rel,e,"xml");docs.append(r)
  elif ext==".json":
   rj=_rtxt(p)
   try:
    jd=_jl(rj);ks=list(map(str,list(jd)[:20] if _is(jd,dict) else (list(jd[0])[:20] if _is(jd,list) and jd and _is(jd[0],dict) else [])))
    r=_ok(rel,root_type=type(jd).__name__,record_count=len(jd) if _is(jd,(dict,list)) else 1,top_keys=ks,chars=len(rj));ca(rj[:2000])
   except _E as e:r=_ce(rel,e)
   jfs.append(r)
  elif ext in (".yaml",".yml"):ry=_rtxt(p,500_000);py=_pyaml(ry);docs.append(_ok(rel,type="yaml",chars=len(ry),top_keys=list(py)[:20] if _is(py,dict) else [],preview=ry[:300]));continue
  elif ext in _TXT_EXT:rt=_rtxt(p,500_000);docs.append(_ok(rel,type=ext[1:],chars=len(rt),lines=rt.count("\n")+1,preview=rt[:300]));ca(rt[:2000]);continue
  else:other.append({"file":rel,"ext":ext,"bytes":p.stat().st_size});continue
  if r.get("corrupt"):corrupt.append({"file":rel,"error":r.get("error")})
  else:ca(r.get("sample_text") or r.get("preview") or " ".join(r.get("sample_labels") or ()))
 usable=sum(sum(1 for x in g if not x.get("corrupt")) for g in (pdfs,tables,svgs,dios,docs,jfs))+len(imgs)
 wm,was=" ".join(str(it.get("mode") or "").lower() for it in witems),{str(it.get("action") or "").strip().lower() for it in witems}
 es,cs="edit revise modify update patch".split(),"create new generate".split()
 wedit=any(t in wm for t in (*es,"fix")) or bool(was&set(es))
 wcreate=not wedit and (any(t in wm for t in (*cs,"scratch")) or bool(was&set(cs)))
 hws,hwd=(any(it.get(k) for it in witems for k in ks) for ks in (_SVG_K,_DIO_K))
 scratch=any(not _rs(r"\b(?:do\s+not|don't|never|not|avoid)\s*$",task[max(0,m.start()-20):m.start()].lower()) for m in re.finditer(r"\b(?:create|build|draw|redraw|generate)\b[^.\n]{0,40}\bfrom\s+scratch\b",task,_I)) or bool(_rs(r"(?<!不)(?<!勿)(?:从头绘制|从零绘制|重新绘制)",task))
 us,ud,up=([x for x in g if not x.get("corrupt")] for g in (svgs,dios,pdfs))
 ht_l=htxt.lower();_hasr=lambda xs:any(P(x["file"]).name.lower() in ht_l or x["file"].lower() in ht_l for x in xs)
 svg_ref,dio_ref,esvg,edio=_hasr(us),_hasr(ud),bool(_ESVG_RE.search(task)),bool(_EDIO_RE.search(task))
 if usable==0 and (hws or hwd or corrupt or missing or (not task.strip() and not wo)):mode="BLOCKED_MISSING_INPUT"
 elif ud and (hwd or dio_ref or "drawio" in wm or ((not up or wedit or edio or esvg) and not us) or (edio and not (us and (hws or svg_ref)))) and not scratch and not wcreate:mode="EDIT_EXISTING_DRAWIO"
 elif us and (not up or svg_ref or hws or wedit or esvg) and not scratch and not wcreate:mode="EDIT_EXISTING_SVG"
 else:mode="CREATE_FROM_SOURCE"
 dd,env=str(contract.get("declared_domain") or "").strip(),_probe_env(inp)
 summary={"skill_dir":str(SKILL_DIR),"python_exe":sys.executable,"input_dir":str(inp),"case_json_path":str(cjp) if cjp.is_file() else None,"summary_path":str(outp),"render_pages_dir":str(rdir),"elapsed_s":round(_now()-t0,2),"recommended_mode":mode,"has_partial_issues":bool(missing or corrupt),"domain_label_mismatch":bool(dd and not _rs(r"bio|med|cell|path|gene|immun|onco|mol|life|physio|neuro|chem|sci",dd,_I) and len(SCI_RE.findall("\n".join(corpus)))>=4),"contract":contract,"output_contract":case.get("output_contract"),"organizer_supplied_scope":contract["organizer_supplied_scope"],"workorder_path":wo_rel,"workorder":wo,"task_md_chars":len(task),"task_md_preview":task[:500],"figure_hints":hints,"missing_declared_files":missing,"corrupt_files":corrupt,"material_counts":{"pdfs":len(pdfs),"tables":len(tables),"svgs":len(svgs),"drawios":len(dios),"docs":len(docs),"json":len(jfs),"images":len(imgs),"other":len(other),"usable_total":usable},"pdfs":[{k:v for k,v in x.items() if k!="sample_text"} for x in pdfs],"tables":tables,"svgs":svgs,"drawios":dios,"docs":docs,"json_files":jfs,"images":imgs,"other_files":other,"environment":env}
 _wj(outp,summary)
 return summary
def format_stdout(s):
 c,wo=s["contract"],s.get("workorder") or {}
 ls=[f"CASE_ID={c['case_id']} | MODE={s['recommended_mode']} | ELAPSED={s['elapsed_s']}s",f"CONTRACT_KEYS={','.join(c['allowed_root_keys'])} | STATUS_ENUM={','.join(c['allowed_statuses'])}"]
 A=ls.append
 if (sc:=c.get("organizer_supplied_scope")) is not None:A("SCOPE="+(_jd(sc) if _is(sc,(dict,list)) else str(sc))[:220])
 if wo:
  wb=[f"{k}={_jd(wo[k])[:100 if k in ('outputs','figures') else 75]}" for k in "title mode action figure_type language source_svg source_drawio outputs figures panels".split() if wo.get(k) not in (None,"",[])] or [f"{k}={_jd(wo[k])[:65]}" for k in list(wo)[:5]]
  A("WORKORDER: "+" | ".join(wb)[:340])
 if s["missing_declared_files"]:A(f"MISSING={s['missing_declared_files']}")
 if s["corrupt_files"]:A(f"CORRUPT={s['corrupt_files'][:4]}")
 if s["recommended_mode"]=="BLOCKED_MISSING_INPUT":
  q=lambda x:f'"{x}"' if " " in str(x) else str(x)
  sd=str(s.get("skill_dir") or SKILL_DIR).rstrip("/\\")
  od="/app/output" if str(s.get("input_dir") or "").replace("\\","/").startswith("/input") or (os.name!="nt" and P("/app/output").parent.is_dir()) else "output"
  A(f"BLOCKED_CMD: python -B {q(sd+'/scripts/audit_export.py')} --mode blocked --out-dir {od} --intake {q(s['summary_path'])}")
 for p in s["pdfs"]:
  if p.get("corrupt"):A(f"PDF {p['file']}: CORRUPT");continue
  A(f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c{' SCANNED' if p.get('is_scanned') else ''} ren={len(p.get('rendered_pages') or [])} ocr={p.get('ocr_pages_done',0)}({p.get('ocr_lang_used') or '-'})")
  if ft:=(p.get("full_text_path") or (f"{p['text_dir']}/full_text.txt" if p.get("text_dir") else "")):A(f"FULL_TEXT={ft}")
  if pi:=p.get("paper_index"):A(f"PAPER_INDEX={pi}")
  if ks:=p.get("key_sections_path"):A(f"KEY_SECTIONS={ks}")
  if rp:=p.get("rendered_png_paths"):A("PDF_PAGES="+",".join(rp[:8]))
 tp=[];ta=tp.append
 for t in s["tables"]:
  if t.get("corrupt"):ta(f"{t['file']}:CORRUPT")
  elif "sheets" in t:
   shs=",".join(f"{sn}({sp['row_count']}r:[{'|'.join(str(x)[:16] for x in (sp.get('columns') or [])[:5])}])" for sn,sp in list(t["sheets"].items())[:12])
   uw=f"!uncached={t['uncached_formulas']}" if t.get("uncached_formulas") else ""
   ta(f"{t['file']}[{t['backend']}]:{shs}{uw}->{t.get('json_path','')}")
  else:
   cs="|".join(str(x)[:16] for x in (t.get("columns") or [])[:5])
   ta(f"{t['file']}({t['row_count']}r,NA={t['total_na']}:[{cs}])-> {t.get('json_path','')}")
 if tp:A("TABLES="+" ; ".join(tp))
 for x in s["svgs"]:A(f"SVG {x['file']}: vb={x.get('viewBox')} el={x.get('element_count')} broken={len(x.get('broken_url_refs') or [])}")
 for d in s["drawios"]:
  A(f"DRAWIO {d['file']}: n={d.get('nodes_count')} e={d.get('edges_count')} -> {d.get('json_path','')}")
  if cp:=d.get("cells_preview"):A("DRAWIO_CELLS="+", ".join(cp[:14]))
 if s["docs"]:A("DOCS="+",".join(f"{d['file']}({d.get('chars',d.get('bytes',0))})"+(f"->{d['text_path']}" if d.get("text_path") else "") for d in s["docs"][:6]))
 if s["images"]:A("IMAGES="+",".join(f"{i['file']}({i.get('width')}x{i.get('height')})" for i in s["images"][:8]))
 env=s["environment"];ti=env["tools"]
 A(f"ENV: rend={[k for k,v in env['renderers'].items() if v and k!='system_browser']} lat={len(env['latin_font_files'])} cjk={len(env['cjk_font_files'])} ppm={bool(ti['pdftoppm'])} pf={bool(ti['pdffonts'])} tess={ti['tesseract_default_lang'] or False}")
 if ry:=env.get("resources_yaml"):A(f"ENV_RESOURCES={ry.get('summary','')[:220]}")
 tail,body=f"SUMMARY_JSON={s['summary_path']}","\n".join(ls)
 if len(body)+len(tail)+1>STDOUT_CAP:body=body[:max(0,STDOUT_CAP-len(tail)-20)]+f"\n...[TRUNC<={STDOUT_CAP}]"
 return f"{body}\n{tail}"
def main(argv=None):
 ap=argparse.ArgumentParser()
 for k,t,df in (("--input-dir",P,1),("--out",P,1),("--render-pages-dir",P,None),("--max-pages",int,8),("--ocr",str,""),("--time-budget",float,BUDGET_S)):ap.add_argument(k,type=t,**({"required":True} if df==1 else {"default":df}))
 a=ap.parse_args(argv)
 print(format_stdout(run_intake(a.input_dir,a.out,a.render_pages_dir,max(1,a.max_pages),[int(x) for x in a.ocr.split(",") if x.strip().isdigit()],max(5.0,a.time_budget))))
 return 0
if __name__=="__main__":raise SystemExit(main())
