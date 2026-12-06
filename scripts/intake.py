#!/usr/bin/env python3
import argparse,csv,hashlib,html,importlib,io,json,os,re,shutil,struct,sys,time,zipfile,xml.etree.ElementTree as ET
from pathlib import Path as P
from os import path as _op
sys.dont_write_bytecode=True
for _s in(sys.stdout,sys.stderr):hasattr(_s,"reconfigure")and _s.reconfigure(encoding="utf-8",errors="replace")
_SD=str(P(__file__).resolve().parent);_SD in sys.path or sys.path.insert(0,_SD)
from _render_backends import _run as _cmd,probe_backends,fitz,Image as _PI
from _svg_edit import decode_drawio_models
_E,_I,_U,_S,_en=Exception,re.I,"utf-8",str.split,enumerate
SKILL_DIR,STDOUT_CAP,BUDGET_S=P(_SD).parent,3200,28.0
_rc,_rs,_rm,_xs,_jl,_is,_wh,_now=re.compile,re.search,re.match,ET.fromstring,json.loads,isinstance,shutil.which,time.monotonic
def _opt(m):
 try:return importlib.import_module(m)
 except _E:return None
openpyxl,_YL,_LX=map(_opt,_S("openpyxl yaml lxml.etree"))
NA_SET=frozenset(" na n/a nan null none missing - #n/a nd n.d.".split(" "))
_P,_F,_N=r"(?:Extended\s+Data\s+|Supplementary\s+|Supp\.?\s+)?",r"(?:Fig(?:ure)?\.?|Scheme|Model|Schematic)",r"S?\d+[A-Za-z]?"
_EV,_AT=r"\b(edit|revise|modify|update|patch)\s+(the\s+)?",r"(?:existing|provided|source|original|attached)"
_CS=lambda a,b:_rc(rf"^\s*(?:{_P}{a}\s*{_N}(?:\s*[.:—\-|]|\s+[A-Z]|$)|(?:补充|附)?{b}\s*{_N}(?:\s*[.:：—\-|\s]|$))",_I)
FIG_RE,CAP_RE,TAB_RE=_rc(rf"(?:\b{_P}{_F}[\s_]*({_N})|(?:补充|附)?图\s*({_N}))",_I),_CS(_F,"图"),_CS("Table","表")
VIS_RE=_rc(r"\b(model|mechanism|pathway|schematic|signaling|working\s+model|graphical\s+abstract|cascade|workflow|overview)\b|机制|通路|模式图|示意图",_I)
REF_RE=_rc(r"(?:^|\n)\s*(?:references|bibliography|acknowledg?ements?|参考文献)\b",_I)
_ESVG_RE=_rc(rf"{_EV}(?:{_AT}\s+(?:svg|vector|figure|diagram|pathway)|\.?svg\b)|source[- ]preserving\s+edit|修改现有|编辑现有|保留原图",_I)
_EDIO_RE=_rc(rf"{_EV}{_AT}?\s*(\.?drawio|mxfile|flowchart|diagram)\b|修改.*drawio|编辑.*drawio",_I)
_TC=None
_lt=lambda t:t.split("}",1)[-1]if _is(t,str)else str(t)
_nc=lambda v:""if v is None or(_is(v,float)and v!=v)else v
_rel=lambda p,i:p.relative_to(i).as_posix()
_wt=lambda p,s:p.write_text(s+"\n",_U,newline="\n")
_jd,_st,_uq,_lo=lambda o:json.dumps(o,ensure_ascii=False),lambda x:str(x).strip(),lambda it:[*dict.fromkeys(it)],str.lower
_mk=lambda p:p.mkdir(parents=1,exist_ok=1)
_ce=lambda r,e,t=None:{"file":r,**({"type":t}if t else{}),"corrupt":True,"error":f"{e}"}
_ok=lambda r,**k:{"file":r,"corrupt":False,**k}
_wj=lambda p,o:(_mk(p.parent),_wt(p,_jd(o)))
def _rt(p,cap=2_000_000):
 b=p.read_bytes()[:cap]
 for e in("utf-8-sig",_U,"gb18030","latin-1"):
  try:return b.decode(e)
  except _E:pass
 return b.decode(_U,"replace")
def _uqf(b,nm,src):
 _mk(b);c,ab=b/nm,_op.abspath(src)
 try:
  if not c.exists()or c.suffix==".json"and _jl(c.read_text(_U,"replace")).get("source_path")==ab:return c
 except _E:pass
 return b/f"{c.stem}_{hashlib.sha1(ab.encode()).hexdigest()[:8]}{c.suffix}"
def _walk(r):
 if not r.exists():return[]
 o,sn=[],{_op.realpath(r)}
 for dp,ds,fs in os.walk(r,followlinks=1):
  ds[:]=[d for d in sorted(ds)if(x:=_op.realpath(_op.join(dp,d)))not in sn and not sn.add(x)]
  o+=[q for f in sorted(fs)if(q:=P(dp)/f).is_file()]
 return sorted(o,key=str)
def _pyaml(t):
 if _YL:
  try:return _YL.safe_load(t)
  except _E:pass
 r,ck={},None
 for l in t.splitlines():
  if not(s:=l.split("#",1)[0].strip()):continue
  if s[:2]=="- ":r.setdefault(ck or"_items",[]).append(s[2:].strip(" \"'"))
  elif":"in s:k,v=(x.strip(" \"'")for x in s.split(":",1));ck,r[k]=(k,[])if not v else(None,v)
 return r
def _tlg():
 global _TC
 if _TC is None:t=_wh("tesseract");rc,o,_=_cmd([t,"--list-langs"],5)if t else(1,"","");_TC=[]if not t else([l.strip()for l in o.splitlines()if l.strip()and not _lo(l).startswith("list of")]if rc==0 else["eng"])
 return("chi_sim+eng"if"eng"in _TC or not _TC else"chi_sim")if"chi_sim"in _TC else"eng"
def _ocr(img,to=7):
 if not(t:=_wh("tesseract"))or not img.is_file():return"",""
 g=_tlg()
 for l in _uq((g,"eng")):
  rc,o,_=_cmd([t,str(img),"stdout","-l",l,"--psm","6"],to)
  if rc==0 and o.strip():return o.strip(),l
 return"",g
def _parse_contract(cs,wo):
 oc,ks,st,L=cs.get("output_contract"),_S("case_id status editable_source export_artifact content_map compliance_checks exceptions"),_S("complete partial blocked"),lambda x:[*map(str,x)]
 if _is(oc,list)and oc and all(_is(x,str)for x in oc):ks=L(oc)
 elif _is(oc,dict):
  g=oc.get;pr=g("properties")if _is(g("properties"),dict)else{};s_=g("status");pd=pr.get("status")if _is(pr.get("status"),dict)else{}
  ks=next((L(g(k))for k in _S("required_fields required_keys required fields root_keys keys")if _is(g(k),list)and g(k)),L(pr or(oc if"case_id"in oc or"status"in oc else ks)))
  if sv:=next((L(v)for v in(g("allowed_statuses"),g("status_enum"),g("statuses"),pd.get("enum"),s_)if _is(v,list)and v),0):st=sv
  elif _is(ss:=s_ if _is(s_,str)else pd.get("pattern"),str)and(hs:=re.findall(r"\b(completed|complete|answered|partial_complete|partial|blocked|insufficient_evidence|input_error)\b",ss,_I)):
   u,ep=_uq(map(_lo,hs)),[_lo(x.strip(" \"'`"))for x in re.split(r"[|/,]",ss)]
   if"completed"in u and"complete"in u and"completed"in ep and"complete"not in ep:u.remove("complete")
   st=u
 sk="organizer_supplied_scope";return{"case_id":f"{cs.get('case_id')or wo.get('case_id')or'UNKNOWN_CASE'}","allowed_root_keys":ks,"allowed_statuses":st,sk:wo.get(sk)if cs.get(sk)is None else cs[sk]}
def _flt(s):
 try:v=float(s.replace(",","").rstrip("%"));return v if v-v==0 else None
 except ValueError:return None
def _split_hdr(rw,ri=None):
 if not rw:return[],[],0,[]
 vs=lambda r:[s for x in r if(s:=_st(x))]
 ts=lambda a:[_lo(v)for v in a if len(v)<65 and _lo(v)not in NA_SET and _flt(v)is None]
 gh=lambda a,b:2<=len(a)<len(b)and len(b)>len({*map(_lo,b)})and all(len(x)<49 and _flt(x)is None for x in a)
 mc,bi=max((len(vs(r))for r in rw[:5]),default=0),0
 for i in range(min(4,len(rw)-1)):
  a,b=vs(rw[i]),vs(rw[i+1])
  if(gh(a,b)and len(ts(b))>1 and(len(a)<.5*mc or any(not _st(rw[i][c])for c in range(min(len(rw[i]),len(rw[i+1])-1)))))or(len(a)<2 and mc>1)or(len(a)<.5*mc and any(len({*ts(vs(r))})>=len({*ts(a)})+2 for r in rw[i+1:i+4])):bi=i+1
  else:break
 h,pre=[*map(_st,rw[bi])],[cr[:max(j for j,x in _en(cr)if x)+1]for r in rw[:min(bi,3)]if any(cr:=[*map(_st,r)])]
 if bi and gh(vs(pv:=[*map(_st,rw[bi-1])]),vs(h)):
  cur="";h=[(cur:=pv[i]if i<len(pv)and pv[i]else cur)and u and _lo(cur)!=_lo(u)and f"{cur}:{u}"or cur or u for i,u in _en(h)]
 return h,rw[bi+1:],ri[bi]if ri else bi,pre
def _parse_xlsx_stdlib(p):
 S="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}";o,uc,tx={},{},lambda e:"".join(t.text or""for t in e.iter(S+"t"))
 with zipfile.ZipFile(p)as z:
  zn,xr=set(z.namelist()),lambda n:_xs(z.read(n))
  sh=[tx(e)for e in xr("xl/sharedStrings.xml").iter(S+"si")]if"xl/sharedStrings.xml"in zn else[]
  rl="xl/_rels/workbook.xml.rels";rm={r.get("Id"):_op.normpath("xl/"+(r.get("Target")or"").lstrip("/").removeprefix("xl/")).replace("\\","/")for r in(xr(rl)if rl in zn else())}
  ws=[*xr("xl/workbook.xml").iter(S+"sheet")]if"xl/workbook.xml"in zn else[]
  os_=[(s.get("name")or f"S{i+1}",g)for i,s in _en(ws)if(g:=rm.get(next((v for k,v in s.attrib.items()if _lt(k)=="id"),"")))in zn]or[(P(f).stem,f)for f in sorted((n for n in zn if _rm(r"xl/worksheets/sheet\d+\.xml$",n)),key=lambda n:int(_rs(r"\d+",n)[0]))]
  for sn,f in os_:
   sr,ri,mc,u=[],[],-1,0
   for i,re_ in _en(xr(f).iter(S+"row")):
    row,nx={},0
    for c in re_:
     k=sum((ord(h)-64)*26**j for j,h in _en(m[1][::-1]))-1 if(m:=_rm(r"\$?([A-Z]+)",(c.get("r")or"").upper()))else nx;nx=k+1
     gf=c.find;ta,ve,ise=c.get("t"),gf(S+"v"),gf(S+"is");vt=(ve.text or"")if ve is not None else"";vs=vt.strip();u+=gf(S+"f")is not None and not vs
     v=sh[int(vs)]if ta=="s"and vs.isdigit()and int(vs)<len(sh)else tx(ise)if ta=="inlineStr"and ise is not None else("TRUE"if vs=="1"else"FALSE")if ta=="b"and vs else vt
     if v!="":row[k]=v;mc=max(mc,k)
    if any(map(_st,row.values())):sr+=[row];ri+=[int(rr)-1 if(rr:=re_.get("r"))and rr.isdigit()else i]
   o[sn]=_split_hdr([[r.get(i,"")for i in range(mc+1)]for r in sr],ri)if sr else([],[],0,[])
   if u:uc[sn]=u
 return o,uc
def _prof(hdr,rows):
 nc=max(len(hdr),max(map(len,rows),default=0));cols=[hdr[i]if i<len(hdr)and _st(hdr[i])else f"col_{i+1}"for i in range(nc)];rg,tna={},0
 for i,h in _en(cols):
  cs=[_st(_nc(r[i]))if i<len(r)else""for r in rows];c=sum(_lo(s)in NA_SET for s in cs);tna+=c
  if vs:=[v for s in cs if _lo(s)not in NA_SET and s[-1:]!="%"and(v:=_flt(s))is not None]:rg[h]={"min":round(min(vs),4),"max":round(max(vs),4),"n":len(vs),"na":c}
 return{"columns":cols,"row_count":len(rows),"numeric_ranges":rg,"total_na":tna}
def _parse_table(p,wd,rel,force_stdlib=False):
 ex,td,ab=_lo(p.suffix),wd/"intake/tables",_op.abspath(p)
 if ex in(".csv",".tsv"):
  try:rs=[r for r in csv.reader(io.StringIO(_rt(p),newline=""),delimiter="\t"if ex==".tsv"else",")if any(map(str.strip,r))]
  except _E as e:return _ce(rel,e)
  if not rs:return _ce(rel,"Empty")
  h,b,op=[*map(str.strip,rs[0])],rs[1:],_uqf(td,f"{p.stem}.json",p);_wj(op,{"file":rel,"source_path":ab,"headers":h,"rows":b})
  return _ok(rel,backend="stdlib_csv",json_path=f"{op}",**_prof(h,b))
 da,uc,be={},{},""
 if openpyxl and not force_stdlib:
  wb=wf=None;lw=lambda d:openpyxl.load_workbook(p,data_only=d,read_only=True)
  try:
   wb,rv=lw(True),{}
   for s in wb.sheetnames:ra=[*wb[s].iter_rows(values_only=True)];rv[s]=ra;nz=[([*map(_nc,r)],i)for i,r in _en(ra)if any(_st(_nc(x))for x in r)];da[s]=_split_hdr(*zip(*nz))if nz else([],[],0,[])
   be="openpyxl";wf=lw(False)
   for s in wf.sheetnames:
    sr=rv[s]
    if u:=sum(1 for i,fr in _en(wf[s].iter_rows(values_only=True))if i<5000 for j,v in _en(fr)if _is(v,str)and v[:1]=="="and(i>=len(sr)or j>=len(sr[i])or sr[i][j]is None)):uc[s]=u
  except _E:da,uc=(da,uc)if be else({},{})
  finally:
   for x in(wb,wf):
    try:x and x.close()
    except _E:pass
 if not be:
  try:da,uc=_parse_xlsx_stdlib(p);be="stdlib_zip_xml"
  except _E as e:return _ce(rel,e)
 ut,op,sh,pf=sum(uc.values()),_uqf(td,f"{p.stem}.json",p),{},{};ux={"uncached_formulas":ut}if ut>2 else{}
 for s,(h,r,hi,ph)in da.items():sh[s]={"header_row_idx":hi,"pre_header_rows":ph,"headers":h,"rows":r};pf[s]={**_prof(h,r),"header_row_idx":hi,**({"pre_header_rows":ph}if ph else{}),**({"uncached_formulas":uc[s]}if uc.get(s,0)>2 else{})}
 _wj(op,{"file":rel,"source_path":ab,"backend":be,**ux,"sheets":sh});return _ok(rel,backend=be,sheets=pf,json_path=f"{op}",**ux)
def _match_fig(txt,toks):
 if not(toks and txt):return False
 nm=lambda s:" ".join(re.sub(r"[._]+"," ",_lo(s)).split());nt,fg,sx=nm(txt),"fig(?:ure)?","(?:supplementary|supp|extended data)"
 for t in toks:
  tl=nm(f"{t}")
  if m:=_rm(rf"^((?:{sx}\s+)?{fg}|scheme|model|schematic|(?:补充|附)?图)\s*(s?\d+)",tl):
   k,n=m[1],m[2];d=re.sub(r"^s?0*(?=\d)","",n)
   pt=rf"\b(?:{sx}\s+{fg}\s*(?:s\s*)?|{fg}(?:\s+s\s*|s))0*{d}(?!\d)"if k.startswith(("supp","ext"))or k[:3]=="fig"and n[0]=="s"else rf"(?<!supplementary )(?<!supp )(?<!extended data )\b{fg}\s*0*{d}(?!\d)"if k[:3]=="fig"else(rf"(?:(?:补充|附)图\s*(?:s\s*)?|图\s*s\s*)0*{d}(?!\d)"if k!="图"or n[0]=="s"else rf"(?<!补充)(?<!附)图\s*0*{d}(?!\d)")if k[-1]=="图"else rf"\b{re.escape(k)}\s*{'s'if n[0]=='s'else''}0*{d}(?!\d)"
   if _rs(pt,nt):return True
  elif tl and(_rs(rf"(?<![a-z0-9]){re.escape(tl)}(?!\d)",nt)if tl[-1].isdigit()else tl in nt):return True
 return False
def _caps(txt,ht=None,rx=CAP_RE):
 ls,o,sn,i=txt.splitlines(),[],set(),0
 while i<len(ls):
  if rx.match(ln:=ls[i].strip()):
   bf,j=[ln],i+1
   while j<len(ls)and len(bf)<7 and(s:=ls[j].strip())and not(CAP_RE.match(s)or TAB_RE.match(s)or REF_RE.match(s)):bf+=[s];j+=1
   c=" ".join(" ".join(bf).split())[:520]
   if(len(c)>11 or len(c)>5 and ht and _match_fig(c,ht))and(k:=_lo(c[:60]))not in sn:sn.add(k);o+=[c]
   i=j
  else:i+=1
 return o
def _parse_pdf(p,wd,rdir,hints,eocr,mp,t0,bud,rel):
 hd=p.read_bytes()[:65536];sz,sg=p.stat().st_size,f"{p.stem}_{hashlib.sha256(hd).hexdigest()[:8]}";od=wd/"intake/pdf"/sg;_mk(od);el=lambda:_now()-t0;pe=lambda e:{**_ce(rel,e),"is_scanned":False,"pages":0}
 if sz<64 or b"%PDF-"not in hd[:1024]:return pe(f"Invalid PDF ({sz}B)")
 fd=be=fe="";tx,im,dr,sd=[],[],[],0
 if fitz:
  try:
   fd,be=fitz.open(p),"pymupdf"
   for g in fd:
    tx+=[g.get_text("text")or""];ni=len(g.get_images(full=True));im+=[ni];nd=0
    if not(ni or sd)and el()<min(8,bud*.3):
     t1=_now()
     try:nd=len(g.get_drawings())
     except _E:pass
     sd=_now()-t1>.8
    dr+=[nd]
  except _E as e:fd and fd.close();fd=be="";fe=f"{e}; "
 if not be:
  f2=""
  if m:=_opt("pypdf"):
   try:be,tx="pypdf",[g.extract_text()or""for g in m.PdfReader(f"{p}").pages]
   except _E as e:f2=f"{e}"
  if not be:
   pi,pt=_wh("pdfinfo"),_wh("pdftotext");ni=int(m[1])if pi and(r:=_cmd([pi,f"{p}"],6))[0]==0 and(m:=_rs(r"^Pages:\s*(\d+)",r[1],re.M))else 0
   if pt:
    r=_cmd([pt,f"{p}","-"],12)
    if r[0]==0:ps=r[1].split("\f");ps=ps[:-1]if len(ps)>1 and not ps[-1]else ps;be,tx="pdftotext",(ps+[""]*max(0,ni-len(ps)))or[""]*(ni or 1)
    else:f2=r[2].strip()[:50]or"pdftotext"
   if not be and ni:be,tx="pdfinfo_only",[""]*ni
  if not be:return _ok(rel,backend="unavailable",is_scanned=False,pages=0,total_chars=0)if not(fe or f2)and b"%%EOF"in p.read_bytes()[-2048:]else pe(fe+(f2 or"No PDF parser"))
  im=dr=[0]*len(tx)
 try:
  if not(np:=len(tx)):return pe("0 pages")
  hp,ht,cps,ocm,ck,cd,sc={*hints["pages"]},hints["fig_tokens"],[],[""]*np,[],[],[]
  for i,t in _en(tx):
   pn,ni,nd,sl=i+1,im[i],dr[i],len(t.strip());isc=sl<160 or sl<360 and ni>0;isc and sc.append(pn);cp=_caps(t,ht);cps+=[cp]
   hf=bool(cp and _match_fig("\n".join(cp),ht)or ht and(ni or nd>24 or cp)and _match_fig(t,ht))
   rk=0 if pn in hp or hf else 1 if any(map(VIS_RE.search,cp))else 2 if cp else 3 if isc else 4 if ni or nd>24 else 5 if pn==1 and np<3 else 9
   rk<9 and cd.append((rk,pn));ck+=[f"=== PAGE {pn} ===\n{t}"]
  isc_=sum(len(t.strip())for t in tx)<max(80,np*40)or len(sc)==np
  ch=(_uq([n for n in eocr if 0<n<=np]+[n for _,n in sorted(cd)])or[1])[:mp]
  if np<3 and 1 not in ch and mp:ch=(ch+[1])if len(ch)<mp else[*ch[:-1],1]
  _mk(rdir);on,ol,rp,rpn,pm=0,"",[],[],_wh("pdftoppm")
  for pn in ch:
   if el()>bud:break
   pp,dpi,ok=rdir/f"{sg}_p{pn}.png",180 if pn in sc or pn in eocr else 150,0
   if fd:
    try:fd[pn-1].get_pixmap(dpi=dpi,alpha=False).save(pp);ok=pp.is_file()and pp.stat().st_size>64
    except _E:pass
   if not ok and not(pm and _cmd([pm,"-png","-r",f"{dpi}","-f",f"{pn}","-l",f"{pn}","-singlefile",f"{p}",f"{pp.with_suffix('')}"],min(10,max(3,bud-el())))[0]==0 and pp.is_file()and pp.stat().st_size>64):continue
   rp+=[f"{pp}"];rpn+=[f"p{pn}"]
   if(pn in sc or pn in eocr or isc_)and on<min(8,mp)and bud-el()>2:
    ot,lg=_ocr(pp,min(6,bud-el()-.5));ol=lg or ol
    if ot:on+=1;ocm[pn-1]=ot;ck+=[f"=== PAGE {pn} OCR ({lg}) ===\n{ot}"]
  ft="\n\n".join(ck);fp=od/"full_text.txt";_wt(fp,ft);ip=None
  if np>2:
   cur,rw=1,[]
   for i in range(np):
    c_,o_=ck[i],ocm[i];a,b=cur,cur+c_.rstrip("\n").count("\n");cur+=c_.count("\n")+2;src=tx[i]+(f"\n{o_}"if o_ else"")
    ls=[s for l in src.splitlines()if len(s:=" ".join(l.split()))>3 and any(map(str.isalpha,s))]
    rw+=[(i+1,a,b," — ".join(([s for s in ls if not(CAP_RE.match(s)or TAB_RE.match(s))]or ls)[:2])[:90]if ls else"(no text)",_uq([*cps[i],*(_caps(o_,ht)if o_ else()),*_caps(src,None,TAB_RE)]))]
   hr=f"# Paper Index: {rel} ({np}p, {ft.count(chr(10))+1}L)\nfull_text: {fp}"
   for s_,c_ in((90,180),(56,105),(32,60),(18,36)):
    if len(ca:="\n".join([hr]+[f"- p{n} (lines {a}-{b}): {sn[:s_]}"+"".join(f"\n  * {x[:c_]}"for x in cs)for n,a,b,sn,cs in rw]))<=5950:break
   ip_=od/"paper_index.md";_wt(ip_,ca if len(ca)<=5950 else ca[:5930]+"\n...[TRUNC<=6000]");ip=f"{ip_}"
  return _ok(rel,backend=be,pages=np,total_chars=sum(map(len,tx)),is_scanned=isc_,scan_pages=sc,rendered_pages=rpn,rendered_png_paths=rp,ocr_pages_done=on,ocr_lang_used=ol or None,full_text_path=f"{fp}",paper_index=ip)
 finally:fd and fd.close()
def _ol(rt):
 o,sn=[],set()
 tx=lambda e:" ".join("".join(c.text if _lt(c.tag)=="t"and c.text and id(c)not in sn and not sn.add(id(c))else(" "if _lt(c.tag)in("p","tab","br","cr")else"")for c in e.iter()).split())
 for e in rt.iter():
  t=_lt(e.tag)
  if t in("footnote","endnote")and next((v for k,v in e.attrib.items()if _lt(k)=="id"),"")in("-1","0"):sn.update(id(c)for c in e.iter()if _lt(c.tag)=="t")
  elif t=="tbl":o+=[" | ".join(cs)for tr in e if _lt(tr.tag)=="tr"and any(cs:=[tx(tc)for tc in tr if _lt(tc.tag)=="tc"])]
  elif t=="p"and(s:=tx(e)):o.append(s)
  elif t=="t"and id(e)not in sn and e.text and e.text.strip():sn.add(id(e));o.append(e.text.strip())
 return o
def _ooxml(p,wd,rel,px=0):
 n_,tp=0,"pptx"if px else"docx"
 try:
  with zipfile.ZipFile(p)as z:
   ns,xr=sorted(z.namelist()),lambda n:_xs(z.read(n))
   if px:
    se=sorted((int(m[1]),n)for n in ns if(m:=_rm(r"ppt/slides/slide(\d+)\.xml$",n)));n_=len(se)
    sc=[f"=== Slide {k} ===\n"+("\n".join(_ol(xr(nm))+(["[Notes] "+" ".join(nl)]if(nn:=f"ppt/notesSlides/notesSlide{k}.xml")in ns and(nl:=_ol(xr(nn)))else[]))or"(no text)")for k,nm in se]
   else:
    pts=[(n,P(n).name)for n in ns if _rm(r"word/header\d*\.xml$",n)]+[(f"word/{n}.xml",n)for n in _S("document footnotes endnotes")if f"word/{n}.xml"in ns]+[(n,P(n).name)for n in ns if _rm(r"word/footer\d*\.xml$",n)]
    sc=[f"=== {l} ===\n"+"\n".join(ls)for n,l in pts if(ls:=_ol(xr(n)))]
   md=[n for n in ns if n.startswith("ppt/media/"if px else"word/media/")and n[-1]!="/"]
 except _E as e:return _ce(rel,e,tp)
 t="\n\n".join(sc);op=_uqf(wd/"intake/docs",f"{p.stem}.txt",p);_wt(op,t)
 return _ok(rel,type=tp,chars=len(t),**({"slides_count":n_}if px else{}),media=md,text_path=str(op))
_parse_docx,_parse_pptx=lambda p,w,r:_ooxml(p,w,r,0),lambda p,w,r:_ooxml(p,w,r,1)
def _parse_drawio(p,wd,rel):
 nd,ed,pi=[],[],[]
 try:
  raw=_rt(p);ms=decode_drawio_models(raw.encode())
  if not ms and _rs(r"<diagram\b[^>]*>\s*\S",raw):raise ValueError("Corrupt diagram")
  for i,m in _en(ms):
   dn,mr=m if _is(m,tuple)else(f"Page-{i+1}",m);gr=r_ if(r_:=mr.find("root"))is not None else mr;pn=pe=0
   for ch in gr:
    ct=_is(ch.tag,str)and _lt(ch.tag);c=ch.find("mxCell")if ct in("object","UserObject")else ch if ct=="mxCell"else None
    if c is None:continue
    g=c.get;cid,rl=ch.get("id")or g("id")or"",(c is not ch and ch.get("label")or"")or g("value")or"";sr,tg,ge=g("source")or"",g("target")or"",c.find("mxGeometry")
    gm=ge is not None and{k:float(v)for k in _S("x y width height")if(v:=ge.get(k))and _rm(r"^-?\d+(\.\d+)?$",v)}or None
    cl=" ".join(html.unescape(re.sub(r"<[^>]+>"," ",rl)).split());bs={"id":cid,"label":cl,"geometry":gm}
    if g("edge")=="1"or sr or tg:ed+=[{**bs,"source":sr,"target":tg}];pe+=1
    elif g("vertex")=="1"or cid not in("0","1")and(cl or gm):nd+=[{**bs,"parent":g("parent")or""}];pn+=1
   pi+=[{"name":dn,"nodes":pn,"edges":pe}]
 except _E as e:return _ce(rel,e,"drawio")
 op=_uqf(wd/"intake",f"drawio_{p.stem}.json",p);_wj(op,{"file":rel,"source_path":_op.abspath(p),"pages":pi,"nodes":nd,"edges":ed})
 return _ok(rel,type="drawio",pages=pi,nodes_count=len(nd),edges_count=len(ed),cells_preview=[f"{x['id']}->{x['label'][:28]}"for x in(*nd,*ed)if x["label"]][:16],json_path=f"{op}")
def _inspect_svg(p,rel):
 b=_rt(p).encode()
 try:rt=_LX.fromstring(b,_LX.XMLParser(resolve_entities=False))if _LX else _xs(b)
 except _E as e:return _ce(rel,e)
 ids,ly,rf,ec,tc,top=set(),[],[],0,0,set(rt);ua=_S("marker-end marker-start marker-mid filter fill stroke clip-path mask style")
 for e in rt.iter():
  if not _is(e.tag,str):continue
  ec+=1;t,i=_lt(e.tag),e.get("id");tc+=t=="text"
  if i:ids.add(i);t=="g"and e in top and ly.append(i)
  rf+=[(i or t,m[1])for m in re.finditer(r"url\(\s*#([^)\s\"']+)\s*\)"," ".join(e.get(a)or""for a in ua))]
 return _ok(rel,viewBox=rt.get("viewBox"),layers=ly,element_count=ec,text_count=tc,broken_url_refs=[f"{k}->{v}"for k,v in rf if v not in ids][:30])
def _probe_img(p,rel):
 w=h=None;fm=p.suffix[1:].upper()
 if _PI:
  try:
   with _PI.open(p)as im:w,h,fm=im.width,im.height,str(im.format or fm)
  except _E:pass
 if w is None and len(hd:=p.read_bytes()[:24])==24 and hd[:8]==b"\x89PNG\r\n\x1a\n":w,h,fm=(*struct.unpack(">II",hd[16:]),"PNG")
 return{"file":rel,"format":fm,"width":w,"height":h,"bytes":p.stat().st_size}
def _probe_fonts(need_cjk=True):
 lf,cf,lt,cj=[],[],_S("dejavusans liberationsans notosans arial helvetica freesans carlito calibri roboto ubuntu"),_S("notosanscjk notosanssc sourcehansans wqy droidsansfallback notoserifcjk uming ukai msyh simhei simsun pingfang")
 def add(p,zh=0):
  n=_lo(p.name)
  if not n.endswith((".ttf",".otf",".ttc")):return
  s,k=f"{p}",n.translate({45:"",95:"",32:""});ic=zh or any(x in k for x in cj)
  ic and s not in cf and len(cf)<8 and cf.append(s);not ic and"mono"not in n and s not in lf and any(x in k for x in lt)and lf.append(s)
 if os.name=="posix"and(fc:=_wh("fc-list")):
  for pt,zh in((":lang=zh",1),(":",0)):
   rc,o,_=_cmd([fc,pt,"file"],5);rc==0 and[add(P(r),zh)for l in o.splitlines()if(r:=l.rsplit(":",1)[0].strip())and _op.isfile(r)]
 if not lf or need_cjk and not cf:
  for d in _S("/usr/share/fonts /usr/local/share/fonts ~/.local/share/fonts ~/.fonts")+[r"C:\Windows\Fonts"]:
   q=P(_op.expanduser(d))
   if q.is_dir():[add(P(e.path))for e in os.scandir(q)if e.is_file()]if os.name=="nt"else[add(f)for f in _walk(q)]
 lf.sort(key=lambda x:(not any(t in _lo(P(x).name)for t in _S("dejavusans.ttf liberationsans-regular notosans-regular arial.ttf helvetica")),x))
 return lf[:8],cf[:8]
def _probe_res(inp=None):
 ip=P(inp)if inp else None;ds=[d/"environment"for d in(*((ip,ip.parent,ip.resolve().parent)if ip else()),P("/app"),P("/input"))]
 if not(p:=next((c for c in[d/f"resources.{e}"for d in ds for e in("yaml","yml")]+([ip/"resources.yaml"]if ip else[])if c.is_file()),0)):return None
 r=_rt(p,99999);y=_pyaml(r);it=[]
 for k,v in([*y.items()][:12]if _is(y,dict)else()):
  if _is(v,list):s=",".join(_st(next((x[f]for f in _S("name tool id package command path")if x.get(f)),next(iter(x.values()),""))if _is(x,dict)else x)for x in v[:10]if x not in(None,""));s and it.append(f"{k}=[{s}]")
  elif _is(v,dict):s=",".join(f"{a}"if _is(b,(dict,list))else f"{a}:{b}"for a,b in[*v.items()][:8]if b not in(None,"",[],{}));s and it.append(f"{k}={{{s}}}")
  elif v not in(None,""):it+=[f"{k}={v}"]
 return{"path":f"{p}","summary":"; ".join(it)[:260]or" ".join(r.split())[:200]}
def _probe_env(inp=None,need_cjk=True):
 pb,ts=probe_backends(),_wh("tesseract");lf,cf=_probe_fonts(need_cjk)
 return{"renderers":pb,"tools":{**{k:pb.get(k)or _wh(k)for k in _S("pdftoppm pdffonts pdftotext pdfinfo")},"tesseract":ts,"tesseract_default_lang":_tlg()if ts else None},"latin_font_files":lf,"cjk_font_files":cf,"resources_yaml":_probe_res(inp)}
def _fvals(x,inp=None):
 if _is(x,str):
  s=x.strip()
  if not s or len(s)>180 or"://"in s or s[-1]in"/\\"or _rs(r"[*?\n;]",s)or not _rs(r"[^/\\\s]\.[A-Za-z0-9]{2,6}$",s):return[]
  if not _rs(r"\s",s)or(("/"in s or"\\"in s)and s.count(" ")<3 and not _rs(r"[^\S ]",s)):return[s]
  try:return[s]if _is(inp,(str,os.PathLike))and not P(s).is_absolute()and(P(inp)/s).is_file()else[]
  except OSError:return[]
 if _is(x,list):return[v for i in x for v in _fvals(i,inp)]
 return[z for k,v in x.items()for z in(_fvals(v,inp)if _is(v,(str,list))else(([y for f in _S("path file filename src")for y in _fvals(v.get(f),inp)]or _fvals(k,inp))if _is(v,dict)else(_fvals(k,inp)if _is(k,str)and v is not False else())))]if _is(x,dict)else[]
def run_intake(input_dir,out_path,render_pages_dir=None,max_pages=8,explicit_ocr=None,time_budget_s=BUDGET_S):
 t0,inp,op=_now(),P(input_dir),P(out_path);wd,rd=op.parent,P(render_pages_dir or op.parent/"pdf_pages");_mk(wd/"intake")
 fs,cr,cjp=_walk(inp),[],inp/"case.json"
 def rj(p,n):
  try:return _jl(_rt(p))
  except _E as e:cr+=[{"file":n,"error":f"{e}"}];return{}
 cs,tk=rj(cjp,"case.json")if cjp.is_file()else{},_rt(inp/"task.md")if(inp/"task.md").is_file()else""
 wp=next((inp/f"{d}{n}"for n in _S("figure-workorder.json workorder.json")for d in("artifacts/","")if(inp/f"{d}{n}").is_file()),None)or min((p for p in fs if _lo(p.suffix)==".json"and"workorder"in _lo(p.name)),key=lambda p:(len(p.parts),f"{p}"),default=None)
 wr=_rel(wp,inp)if wp else None;wo=rj(wp,wr)if wp else{};ct,hx=_parse_contract(cs,wo),tk+"\n"+_jd(wo)
 fr=_uq(" ".join(m[0].split())for m in FIG_RE.finditer(hx))[:20]
 ht={"pages":_uq(int(m[1])for m in re.finditer(r"\b(?:page|p\.?|pg\.?)\s*(\d{1,3})\b",hx,_I)if 0<int(m[1])<501),"fig_tokens":_uq(_lo(r).replace(".","")for r in fr)}
 kp=_S("source input existing target base original");sk_,dk_=[f"{x}_svg"for x in kp],[f"{x}_drawio"for x in kp]
 wi=[wo]+[x for k in("outputs","figures")for x in(wo.get(k)if _is(wo.get(k),list)else())if _is(x,dict)]
 rs,nm={_rel(p,inp).lstrip("./")for p in fs},{p.name for p in fs}
 ms=[d for d in _uq(_fvals(cs.get("runtime_files"),inp)+[v for i in wi for k in("required_sources","required_tables",*sk_,*dk_)for v in _fvals(i.get(k),inp)])if d.replace("\\","/").lstrip("./")not in rs and P(d).name not in nm and not(inp/d).exists()]
 pf,tb,sv,di,dc,jf,im,ot=[],[],[],[],[],[],[],[];sk={"case.json","task.md",wr}
 def put(g,r):g+=[r];r["corrupt"]and cr.append({"file":r["file"],"error":r["error"]})
 for p in fs:
  rl,ex,nl=_rel(p,inp),_lo(p.suffix)[1:],_lo(p.name)
  if rl in sk or nl in("resources.yaml","resources.yml")or nl.startswith("scientific-tools-provenance"):continue
  if ex=="pdf":put(pf,_parse_pdf(p,wd,rd,ht,explicit_ocr or[],max_pages,t0,time_budget_s,rl))
  elif ex in _S("csv tsv xlsx"):put(tb,_parse_table(p,wd,rl))
  elif ex in("docx","pptx"):put(dc,_ooxml(p,wd,rl,ex=="pptx"))
  elif ex=="drawio":put(di,_parse_drawio(p,wd,rl))
  elif ex=="svg":put(sv,_inspect_svg(p,rl))
  elif ex in _S("png jpg jpeg tif tiff webp"):im+=[_probe_img(p,rl)]
  elif ex=="xml":
   try:isd=_lt(_xs(_rt(p).encode()).tag)in("mxfile","mxGraphModel");put(di if isd else dc,_parse_drawio(p,wd,rl)if isd else _ok(rl,type="xml",bytes=p.stat().st_size))
   except _E as e:put(dc,_ce(rl,e,"xml"))
  elif ex=="json":
   s_=_rt(p)
   try:_jl(s_);jf+=[_ok(rl,chars=len(s_))]
   except _E as e:put(jf,_ce(rl,e))
  elif ex in _S("yaml yml txt md tex rst"):dc+=[_ok(rl,type=ex,chars=len(_rt(p,500_000)))]
  else:ot+=[{"file":rl,"bytes":p.stat().st_size}]
 ua=sum(not x["corrupt"]for g in(pf,tb,sv,di,dc,jf)for x in g)+len(im)
 wm,wa=" ".join(_lo(f"{i.get('mode')or''}")for i in wi),{_lo(_st(i.get("action")or""))for i in wi}
 es=_S("edit revise modify update patch");we=any(t in wm for t in(*es,"fix"))or bool(wa&{*es})
 wc=not we and(any(t in wm for t in _S("create new generate scratch"))or bool(wa&{*"create new generate".split()}))
 hs,hd_=(any(i.get(k)for i in wi for k in ks)for ks in(sk_,dk_))
 sc=any(not _rs(r"\b(?:do\s+not|don't|never|not|avoid)\s*$",_lo(tk[max(0,m.start()-20):m.start()]))for m in re.finditer(r"\b(?:create|build|draw|redraw|generate)\b[^.\n]{0,40}\bfrom\s+scratch\b",tk,_I))or bool(_rs(r"(?<!不)(?<!勿)(?:从头绘制|从零绘制|重新绘制)",tk))
 us,ud,up=([x for x in g if not x["corrupt"]]for g in(sv,di,pf));hl=_lo(hx);hr=lambda xs:any(_lo(P(x["file"]).name)in hl or _lo(x["file"])in hl for x in xs)
 sr,dr,ev,ed_=hr(us),hr(ud),bool(_ESVG_RE.search(tk)),bool(_EDIO_RE.search(tk))
 md="BLOCKED_MISSING_INPUT"if not ua and(hs or hd_ or cr or ms or not(tk.strip()or wo))else"EDIT_EXISTING_DRAWIO"if ud and(hd_ or dr or"drawio"in wm or((not up or we or ed_ or ev)and not us)or ed_ and not(us and(hs or sr)))and not(sc or wc)else"EDIT_EXISTING_SVG"if us and(not up or sr or hs or we or ev)and not(sc or wc)else"CREATE_FROM_SOURCE"
 sm={"input_dir":f"{inp}","case_json_path":f"{cjp}"if cjp.is_file()else None,"summary_path":f"{op}","elapsed_s":round(_now()-t0,2),"recommended_mode":md,"contract":ct,"workorder":wo,"missing_declared_files":ms,"corrupt_files":cr,"material_counts":dict(zip(_S("pdfs tables svgs drawios docs json images other usable_total"),[*map(len,(pf,tb,sv,di,dc,jf,im,ot)),ua])),"pdfs":pf,"tables":tb,"svgs":sv,"drawios":di,"docs":dc,"json_files":jf,"images":im,"other_files":ot,"environment":_probe_env(inp,bool(pf or _rs(r"[\u4e00-\u9fff]",hx)))}
 _wj(op,sm);return sm
def format_stdout(s):
 c,wo=s["contract"],s.get("workorder")or{};ls=[f"CASE_ID={c['case_id']} | MODE={s['recommended_mode']} | ELAPSED={s['elapsed_s']}s",f"CONTRACT_KEYS={','.join(c['allowed_root_keys'])} | STATUS_ENUM={','.join(c['allowed_statuses'])}"]
 A,cl=ls.append,lambda xs:"|".join(f"{x}"[:16]for x in(xs or())[:5])
 (sc:=c.get("organizer_supplied_scope"))is not None and A("SCOPE="+(_jd(sc)if _is(sc,(dict,list))else f"{sc}")[:220])
 wo and A("WORKORDER: "+_jd({k:wo[k]for k in _S("title mode action figure_type language source_svg source_drawio outputs figures panels")if wo.get(k)not in(None,"",[])}or{k:wo[k]for k in[*wo][:5]})[:340])
 for k,t in(("missing_declared_files","MISSING"),("corrupt_files","CORRUPT")):s[k]and A(f"{t}={s[k][:4]if t[0]=='C'else s[k]}")
 if s["recommended_mode"]=="BLOCKED_MISSING_INPUT":
  q=lambda x:f'"{x}"'if" "in f"{x}"else x;sd=f"{s.get('skill_dir')or SKILL_DIR}".rstrip("/\\")
  od="/app/output"if f"{s['input_dir']}".replace("\\","/").startswith("/input")or(os.name!="nt"and P("/app").is_dir())else"output"
  A(f"BLOCKED_CMD: python -B {q(sd+'/scripts/audit_export.py')} --mode blocked --out-dir {od} --intake {q(s['summary_path'])}")
 for p in s["pdfs"]:
  if p["corrupt"]:A(f"PDF {p['file']}: CORRUPT");continue
  A(f"PDF {p['file']}: {p['pages']}p {p['total_chars']}c{' SCANNED'if p['is_scanned']else''} ren={len(p.get('rendered_pages',()))} ocr={p.get('ocr_pages_done',0)}({p.get('ocr_lang_used')or'-'})")
  for k,t in(("full_text_path","FULL_TEXT"),("paper_index","PAPER_INDEX")):p.get(k)and A(f"{t}={p[k]}")
  p.get("rendered_png_paths")and A("PDF_PAGES="+",".join(p["rendered_png_paths"][:8]))
 ft=lambda t:f"{t['file']}:CORRUPT"if t["corrupt"]else(f"{t['file']}[{t['backend']}]:"+",".join(f"{n}({v['row_count']}r:[{cl(v['columns'])}])"for n,v in[*t["sheets"].items()][:12])+(f"!uncached={t['uncached_formulas']}"if t.get("uncached_formulas")else"")+f"->{t['json_path']}"if"sheets"in t else f"{t['file']}({t['row_count']}r,NA={t['total_na']}:[{cl(t['columns'])}])-> {t['json_path']}")
 s["tables"]and A("TABLES="+" ; ".join(map(ft,s["tables"])))
 for x in s["svgs"]:A(f"SVG {x['file']}: CORRUPT"if x["corrupt"]else f"SVG {x['file']}: vb={x['viewBox']} el={x['element_count']} broken={len(x['broken_url_refs'])}")
 for d in s["drawios"]:A(f"DRAWIO {d['file']}: CORRUPT"if d["corrupt"]else f"DRAWIO {d['file']}: n={d['nodes_count']} e={d['edges_count']} -> {d['json_path']}");not d["corrupt"]and d["cells_preview"]and A("DRAWIO_CELLS="+", ".join(d["cells_preview"][:14]))
 s["docs"]and A("DOCS="+",".join(f"{d['file']}({d.get('chars',d.get('bytes',0))})"+(f"->{d['text_path']}"if d.get("text_path")else"")for d in s["docs"][:6]))
 s["images"]and A("IMAGES="+",".join(f"{i['file']}({i['width']}x{i['height']})"for i in s["images"][:8]))
 e=s["environment"];ti,rn=e["tools"],e["renderers"];rk=[k for k in _S("playwright_pkg playwright_browser browser_cli inkscape rsvg_convert cairosvg")if rn.get(k)]
 tl=[f"ENV: rend={rk} lat={len(e['latin_font_files'])} cjk={len(e['cjk_font_files'])} ppm={bool(ti['pdftoppm'])} pf={bool(ti['pdffonts'])} tess={ti['tesseract_default_lang']or 0}"]
 e["resources_yaml"]and tl.append(f"ENV_RESOURCES={e['resources_yaml']['summary'][:220]}")
 tl+=[f"SUMMARY_JSON={s['summary_path']}"];bd,ta,mk="\n".join(ls),"\n".join(tl),f"\n...[TRUNC<={STDOUT_CAP}]\n"
 return f"{bd}\n{ta}"if len(bd)+len(ta)+1<=STDOUT_CAP else bd[:av]+mk+ta if(av:=STDOUT_CAP-len(ta)-len(mk))>=200 else bd[:max(0,STDOUT_CAP-len(tl[-1])-len(mk))]+mk+tl[-1]
def main(argv=None):
 ap=argparse.ArgumentParser()
 for k,t,d in(("--input-dir",P,1),("--out",P,1),("--render-pages-dir",P,None),("--max-pages",int,8),("--ocr",str,""),("--time-budget",float,BUDGET_S)):ap.add_argument(k,type=t,**({"required":1}if d==1 else{"default":d}))
 a=ap.parse_args(argv);print(format_stdout(run_intake(a.input_dir,a.out,a.render_pages_dir,max(1,a.max_pages),[int(x)for x in a.ocr.split(",")if x.strip().isdigit()],max(5.0,a.time_budget))));return 0
if __name__=="__main__":raise SystemExit(main())
