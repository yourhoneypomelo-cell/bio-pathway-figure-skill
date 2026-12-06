import argparse,html,json,os,re,shutil,subprocess,sys
from math import hypot as hy
from pathlib import Path as P
sys.path.insert(0,str(P(__file__).resolve().parent))
import _render_backends as rb,_svg_edit as se,intake as ikm,svg_kit as sk
try:import numpy as np
except Exception:np=None
T,F,N,VERSION,DEF_ATT=True,False,None,"v7.0",3
S,I,D,X,R,M,U,L,B,G,H,O,Q,V,W,Y,E=str.split,isinstance,dict,Exception,re.search,re.findall,re.sub,str.lower,bool,len,set,sorted,re.split,sum,next,any,enumerate
Z=lambda k,v:D(zip(S(k),v))
DK,DS=S("case_id status editable_source export_artifact content_map compliance_checks exceptions"),S("complete partial blocked")
KD,KH,KU,KR,KA,KM,KX,KE,KC,KP,KL,KK,KPO,KDR,KPR,KED,KSL,KV,KDO,KFN,KBL,KWN,KCD,KDT,KNN,KPG=S("design_decisions human_confirmation_items uncertainty source_ref audit_mode content_map compliance_checks exceptions case_id compartment label kind polarity directness promoted [DONE_STOP_EDITING] [SEALED] available .drawio final blocked warnings code detail none pages")
KC_,KE_,KG_="id kind label source_ref","id label kind compartment is_na lof source_ref","id src dst polarity directness label source_ref"
SH,nn=H(S("rect ellipse circle")),lambda x:x is not N
tg,tx,gp,sh,sx,sz=lambda e:L(se._tg(e)or""),se._tx,se._gp,lambda p:se._sha(se._rb(p)),lambda p:L(p.suffix),lambda p:p.stat().st_size
uq=lambda a:list(D.fromkeys(s for x in a if(s:=f"{x or''}".strip())))
pf=lambda v:p if v and(p:=P(v)).is_file()else N
nm=lambda v:N if v is N or I(v,bool)or L(s:=f"{v}".strip())in ikm.NA_SET else ikm._flt(s)
dg=lambda e,k,d="":(e.get("data-"+k)or d).strip()
fn_=lambda x:x["file"]if I(x,D)else f"{x}"
def aw(p,b):q=P(p);q.parent.mkdir(parents=T,exist_ok=T);t=q.with_name(f"{q.name}.tmp.{os.getpid()}");t.write_bytes(b);os.replace(t,q)
wj,cp=lambda p,o:aw(p,(json.dumps(o,ensure_ascii=F)+"\n").encode()),lambda s,d:aw(d,se._rb(s))
def rj(p):
 try:return json.loads(ikm._rt(P(p)))if pf(p)else N
 except X:return N
def rl(p):
 try:return P(p).resolve().relative_to(P.cwd().resolve()).as_posix()
 except X:return P(p).as_posix()
def sp(s,ip=N,b=F):
 t=f"{s or''}".replace("\\","/")
 if ip:t=U(re.escape(P(ip).resolve().as_posix())+"/*","input/",t,0,2)
 t=U(r"(?:[A-Za-z]:/|/(?:tmp|var|private|home|Users|root|mnt|app)/)[^\s\"',;)\]]+",lambda m:f"{L(k[1])}/{k[2]}"if(k:=R("/(input|work|output)/(.+)",m[0],2))else("input/"if b else"")+P(m[0]).name,t)
 return t if not b or not(t:=t.strip())or t.startswith("input/")else"input/"+P(t).name
ms=lambda s,a:s if s in a else"completed"if s=="complete"and"completed"in a else"complete"if s=="completed"and"complete"in a else s
ax=lambda ex,c,d,sv="warning":Y(x[KCD]==c and x[KDT]==d for x in ex)or ex.append({KCD:c,"severity":sv,KDT:d})
def xt_(d,x,al):
 for k,v in(x.items()if I(x,D)else()):
  if k in d:xt_(d[k],v,al)if I(d[k],D)and I(v,D)else d.__setitem__(k,ms(v,al)if k=="status"else v)
def dc_(p):
 o={}
 for m in se.decode_drawio_models(p):
  for e in(r if nn(r:=se._ch(m,"root"))else m):
   t=tg(e);c=se._ch(e,"mxCell")if"object"in t else e if t=="mxcell"else N
   if nn(c)and(i:=e.get("id")or c.get("id"))and i not in"01":
    g=c.get;v=se._ws(html.unescape(U("<[^>]+>"," ",e.get(KL)or g("value",""))))
    ge=se._ch(c,"mxGeometry");gm=tuple(float(ge.get(k)or 0)for k in S("x y width height"))if nn(ge)else(0,)*4
    s,d=g("source",""),g("target","");ie=g("edge")=="1"or B(s or d)
    if ie or g("vertex")=="1"or v or gm[2]>0:o[i]=(v,g("style",""),gm,g("parent",""),s,d,ie)
 return o
def sb_(e,x=0,y=0):
 t,q=tg(e),lambda k:nm(e.get(k))or 0
 if t=="rect":w,h=q("width"),q("height");return(q("x")+x,q("y")+y,w,h)if w>0<h else N
 if t in("circle","ellipse"):r,p=(q("r"),)*2 if t=="circle"else(q("rx"),q("ry"));return(q("cx")-r+x,q("cy")-p+y,2*r,2*p)if r>0<p else N
 return W((z for c in e if(z:=sb_(c,x,y))),N)if t=="g"else N
def pol_(e,cs=""):
 m=L(gp(e,"marker-end")or"")
 return W((p for z in S("inh|tbar|blunt|bar|tee:inhibition cat:catalysis conv:conversion rev:reversible bind|dot:binding rec|chev:recruitment trans:translocation cleave:cleavage")for k,p in[z.split(":")]if R(k,m)),"inhibition"if L(gp(e,"stroke")or cs)in S("#b91c1c #dc2626 red")and not m else"activation"if m not in("",KNN)else"unspecified")
def run_audit_export(a):
 wk,out=P(a.work),P(a.out_dir);wk.mkdir(parents=T,exist_ok=T);out.mkdir(parents=T,exist_ok=T)
 op_="/app/output/"if out.resolve().as_posix()=="/app/output"else"output/";of=lambda f:op_+f;erj="edit_record.json";ep_=of(erj)
 vo=lambda:"[VERIFIED_OUTPUTS] "+(", ".join(f"{p.name}({sz(p)}B)"for p in O(out.iterdir())if p.is_file()and".tmp."not in p.name)or KNN)
 def em(h,m,t):
  x,y,z=("\n".join(filter(N,q))for q in(h,m,t));f="\n".join(filter(N,(x,y,z)))
  if G(f)>2500:r=max(80,2480-G(x)-G(z));f=f"{x}\n{y[:r//2]}\n...[cut]...\n{y[-r//2:]}\n{z}"[:2500]
  print(f)
 ik=rj(a.intake)or{};ip,wo,rf,ef,cf,mdf=ik.get("input_dir"),ik.get("workorder")or{},out/"result.json",out/erj,ik.get("corrupt_files")or(),ik.get("missing_declared_files")or();ct=D(ik.get("contract")or{})
 ar_="allowed_root_keys"
 if cj:=rj(a.case_json):pc=ikm._parse_contract(cj,wo);ct.update(pc,**{ar_:pc[ar_]if G(pc[ar_])>1 else DK})
 cid=f"{a.case_id or ct.get(KC)or wo.get(KC)or'UNKNOWN_CASE'}".strip()or"UNKNOWN_CASE"
 rk,al=ct.get(ar_)or DK,[L(x)for x in ct.get("allowed_statuses")or DS]
 try:xt=rj(a.extra_json)if pf(a.extra_json)else json.loads(a.extra_json)if a.extra_json else N
 except X:xt=N
 EK="case_id version audit_mode mode source_file output_file output_sha256 operations design_decisions iteration_history diff_source_proof repair_delta"
 sp_,s1=lambda a_:uq(sp(x,ip)for x in a_),lambda x:sp(x,ip,T);dd_=lambda df,sw,sh_,ne,ng:[f"{'Edit '+df.name if df else f'SVG {round(sw)}x{round(sh_)}'}: {ne}E/{ng}G."]
 def px(ex,sv="warning",df="USER_EXCEPTION"):
  for t in sp_(a.exception):c,d=t.split(":",1)if R("^[A-Z0-9_]{3,}:",t)else(df,t);ax(ex,c,d.strip(),sv)
 def mir(cm,ex):
  cn=sp_([*cm.get("conflict_notes",()),*(f"{e[KL]}: {e['conflict']}"for e in cm.get("entities",())if e.get("conflict"))])
  cm.update(conflict_notes=cn,**{KD:uq([*cm[KD],*sp_(a.decision)]),KU:uq([*cm[KU],*cn,*sp_(a.uncertainty)]),KH:uq([*cm[KH],*(f"Resolve: {x}"for x in cn),*sp_(a.confirm_item)])})
  for n in cn:ax(ex,"DATA_CONFLICT_DISCLOSED",n)
  px(ex)
 def mkr(st,es,ea,cm,cc,ex,er):
  pl=Z("case_id status editable_source export_artifact content_map compliance_checks exceptions edit_record change_records sources uncertainty organizer_supplied_scope",(cid,ms(st,al),es,ea,cm,cc,ex,ep_,{"path":ep_,**er},cm["source_refs"],cm[KU],ct.get("organizer_supplied_scope")));xt_(pl,xt,al);return{k:pl.get(k)for k in rk}
 def seal(res,er,ctx,sw=0,sh_=0,df=N,pce=N):
  cc,cm,ex=res.get(KX)or{},res.get(KM)or{},list(res.get(KE)or());cc[KA]=KFN
  if nn(pce):cc["multimodal_preview_checked"]=B(pce)
  if I(cm,D):
   for k in(KD,KU,KH):cm.setdefault(k,[])
   mir(cm,ex);cm[KD]=cm[KD]or dd_(df,sw,sh_,G(cm.get("entities",())),G(cm.get("edges",())))
  cc[KWN]=[w for w in cc.get(KWN,())if"EMPTY_DESIGN_DECISIONS"not in w]
  if s_:=a.status or ctx["e"]:res["status"]=ms(s_,al)
  if KE in res:res[KE]=ex
  xt_(res,xt,al)
  if I(er,D):er.update({KD:list(cm.get(KD,())),KA:KFN});wj(ef,er);I(cr:=res.get("change_records"),D)and cr.update({KD:er[KD]})
  wj(rf,res)
 if a.run_script:
  pr=subprocess.run([sys.executable,"-B",a.run_script],capture_output=T,text=T,timeout=120)
  if pr.returncode:
   er=f"{pr.stderr}\n{pr.stdout}";ls=M(r'File "([^"]+)", line (\d+)',er);e_=R(r"(Syntax|Indentation|Type|Key|Attribute|Value|Index)Error\b",er)
   print(f"[RUN_SCRIPT_FAILED rc={pr.returncode}]\n{(er.strip().splitlines()or[''])[-1][:160]}"+(f"\n[SURGICAL_PATCH_HINT] {e_[0]} at {P(ls[-1][0]).name if ls else P(a.run_script).name}:{ls[-1][1]if ls else'?'}. Patch only the failing 1-5 lines; do not rewrite the whole script."if e_ else""));return pr.returncode,{KPR:F}
 if a.mode==KBL:
  ex=[{KCD:c,"severity":"error",KDT:p+s1(fn_(x))}for c,p,q in(("CORRUPT_PRIMARY_INPUT","",cf),("MISSING_PRIMARY_INPUT","Missing ",mdf))for x in q]
  px(ex,"error","BLOCKED_INPUT");ex or ax(ex,"BLOCKED_MISSING_INPUT","Missing input","error")
  dc,dt=sp_(a.decision)or["Blocked"],[x[KDT]for x in ex[:3]]
  er=Z(EK,(cid,0,KBL,KBL,s1(a.diff_source)if a.diff_source else N,N,N,[],dc,[],N,{}));wj(ef,er)
  res=mkr(KBL,N,N,Z("case_id compartments entities edges source_refs design_decisions uncertainty human_confirmation_items",(cid,[],[],[],[],dc,uq([*sp_(a.uncertainty),*dt]),uq([*sp_(a.confirm_item),*(f"Provide: {x}"for x in dt)]))),{KA:KBL,"version":VERSION,"hard_blockers":[x[KCD]for x in ex],KWN:[]},ex,er);wj(rf,res)
  em([f"[STATUS] status={res['status']} mode={KBL}"],[vo()],[KSL,KED]);return 0,{"result":res,KPR:T}
 sg=P(a.svg)if a.svg else N;dio=pf(a.edited_drawio)or(sg if pf(sg)and sx(sg)==KDO else N)
 if dio and(not pf(sg)or sx(sg)==KDO):ds=wk/"drawio_preview.svg";rb.render_drawio_to_svg(dio,ds);sg=ds
 stxt=ikm._rt(sg)if pf(sg)else"";df,elp=pf(a.diff_source),pf(a.edit_log)
 pk=lambda k:W((q for it in ik.get(k,())if(w:=it.get("source_path")or fn_(it)if I(it,D)else f"{it}")and(q:=pf(w)or(ip and pf(P(ip)/w)))),W(iter(O(P(ip).glob("*"+(KDO if k=="drawios"else".svg")))),N)if ip and P(ip).is_dir()else N)
 if df and sx(df)==".json":elp,df=elp or df,pk("drawios"if dio else"svgs")or pk("drawios")
 elif not df and(dio or"data-entity-id"not in stxt)and"EDIT_EXISTING_"in(rm_:=ik.get("recommended_mode","")):df=pk("drawios"if dio or"DRAWIO"in rm_ else"svgs")
 id_=B(dio and(not a.svg or sx(P(a.svg))==KDO or sg==wk/"drawio_preview.svg"or(df and sx(df)==KDO)));d2=B(dio and not id_)
 stem=U(r"[^\w.-]+","_",a.stem or(dio.stem if id_ else sg.stem if sg else"figure")).strip("_")or"figure"
 bcx=rj(bcp:=wk/".audit_context.json")or{};cfp=wk/f".audit_context_{stem}.json"if a.stem and bcx.get("s")and bcx["s"]!=stem else bcp
 ctx=rj(cfp)or{"s":stem,"a":0,"v":0,"f":F,"p":F,"b":N,"i":N,"h":[],"e":N}
 if a.status:ctx["e"]=a.status
 ic,ifn,ma=a.mode in S("checkpoint fast"),a.mode==KFN,max(1,int(a.max_attempts or DEF_ATT));ecap=max(4,ma+1)
 if ic and((ld:=ctx["f"]and ctx["p"])or ctx["a"]>=ecap):
  pr=rj(rf)or{}
  if not ld and pr and(pr.get(KX)or{}).get(KA)!=KFN:seal(pr,rj(ef),ctx);ctx["f"]=T;wj(cfp,ctx)
  em(["[ALREADY_SEALED_STOP_NOW]"if ld else"[FINAL_LOCKED_STOP_NOW]",vo()],[],([]if ld else[KSL])+[KED]);return 0,{"result":pr,KPR:F}
 if not pf(sg):print(f"[ERROR] missing SVG: {sg}");return 2,{KPR:F}
 sf,ext=(dio,KDO)if id_ else(sg,".svg");hs,fnm,ssv=sh(sf),f"{stem}{ext}",f"{stem}.svg";osrc,osr=out/fnm,of(fnm);sw,sh_=rb.parse_svg_dimensions(stxt)
 if ifn and a.preview_checked and not a.run_script and pf(osrc)and pf(rf)and sh(osrc)==hs and I(pr:=rj(rf),D):
  seal(pr,rj(ef),ctx,sw,sh_,df,T);ctx.update(f=T,p=T);wj(cfp,ctx);em([f"[FAST_SEALED_PREVIEW_VERIFIED] status={pr['status']}",vo()],[],[KSL,KED]);return 0,{"result":pr,KPR:T}
 try:rt,perr=se._pb(stxt.encode()),""
 except X as e_:rt,perr=N,f"{e_}"
 eo,tc,ops,gi=rj(elp),H(),[],lambda a_:{f"{x['id']if I(x,D)else x}"for x in a_ or()}
 if I(eo,D):ops=[x for x in eo.get("edits")or eo.get("operations")or()if I(x,D)];tc=(gi(eo.get("modified"))|gi(eo.get("added"))|{f"{v}"for x in ops if(v:=x.get("id")or x.get("cell_id"))and"rem"not in f"{x.get('op','')}"})-gi(eo.get("removed"));ops=ops or([eo["notes"]]if I(eo.get("notes"),str)else list(eo.get("notes")or()))
 elif I(eo,list):ops,tc=eo,gi(x for x in eo if I(x,D)and x.get("id"))
 gv=lambda k,d="":dg(rt,k,d)if nn(rt)else d;dsr,ql,qv,ttl,mt=gv("default-source-ref"),gv("quant-label","log2FC"),nm(gv("quant-vlim")),gv("title"),{}
 els=[e for e in rt.iter()if I(e.tag,str)]if nn(rt)else[]
 for e in els:
  if tg(e)=="metadata"and e.text:
   try:
    if I(o:=json.loads(e.text),D):mt=o;break
   except X:pass
 ttl=ttl or(nn(rt)and W((tx(x)for x in rt if tg(x)=="title"and tx(x)),""))or""
 co,es,gs,li,lc,sid,xb,an=[],[],[],[],H(),{},{},{}
 rn_=df.name if df else""
 sr=lambda o,i,r=rn_:o or dsr or(f"{r} (edited)"if r and i in tc else r)
 rg=lambda p,i,e,x=0,y=0:(e.get("id")and sid.update({p+i:e.get("id")}),(b:=sb_(e,x,y))and xb.update({p+i:b}))
 ig=H(S("defs marker pattern clippath mask metadata style"))
 def wk_(e,ac,st_,x,y):
  if not I(e.tag,str)or tg(e)in ig:return
  if m:=R(r"translate\(\s*([-\d.]+)(?:[\s,]+([-\d.]+))?",e.get("transform")or""):x+=float(m[1]);y+=float(m[2]or 0)
  ns=st_+tuple(filter(N,(e.get("id"),e.get("data-entity-id"))))
  for k in ns[G(st_):]:an[k]=ns
  d=lambda k,v="":dg(e,k.replace("_","-"),v);na=ac
  if i:=d("compartment-id"):co.append(Z(KC_,(i,L(d("compartment-kind")or d(KK,KP)),d(KL,i),sr(d(KR),i))));rg("c:",i,e,x,y);na=i
  if i:=d("entity-id"):es.append({**{k:d(k)for k in S("species significance ptm conflict")},**{k:nm(d(k))for k in S("log2fc pval size_scale")},**{k:L(d(k))in S("true 1 yes")for k in("is_na","lof")},**Z("id label kind compartment aliases source_ref",(i,d(KL)or tx(e)or i,L(d(KK,"protein")),d(KP)or na,[w.strip()for w in Q("[;|,]",d("aliases"))if w.strip()],sr(d(KR),i)))});rg("e:",i,e,x,y)
  if i:=d("edge-id"):gs.append(Z(KG_+" weight ptm",(i,d("src"),d("dst"),L(d(KPO)or pol_(e)),d(KDR)or("indirect"if"dash"in e.get("stroke-dasharray","")+e.get("style","")else"direct"),d(KL),sr(d(KR),i),nm(d("weight")),d("ptm"))));e.get("id")and sid.update({"g:"+i:e.get("id")})
  for k in Q(r"[;,\s|]+",L(d("legend-group"))):
   if k:lc.add(k);li.append({"group":k,KL:d("legend-label")or tx(e)or k})
  for c in e:wk_(c,na,ns,x,y)
 nn(rt)and wk_(rt,"",(),0,0);hd,un=B(es),F
 if not hd and I(mo:=rj(a.manifest),D)and mo.get("entities"):es,gs,co,hd=mo["entities"],mo.get("edges",[]),mo.get("compartments",[]),T
 elif not hd and id_:
  rn,cm_=(df or dio).name,H()
  for i,(l,st,gm,pa,s,d,ie)in dc_(dio).items():
   r=sr("",i,rn)
   if ie:ea=m[1]if(m:=R("endarrow=([^;]+)",L(st)))else"";gs+=[Z(KG_,(i,s,d,"inhibition"if ea in S("bar tee erone ermandone")else"catalysis"if ea in("oval","circle")else"binding"if"diamond"in ea or ea in("",KNN)else"activation","indirect"if"dashed=1"in st else"direct",l,r))]
   elif l and not R("legend|title",i,2):
    if R("swimlane|container",st,2)or(gm[2]>=240 and gm[3]>=140 and"text;"not in st):co+=[Z(KC_,(i,KP,l,r))];cm_.add(i)
    elif"text"in L(st)and gm[1]<60 and not ttl:ttl=l
    else:es+=[Z(KE_,(i,l,"protein",pa if pa in cm_ else"",F,F,r))]
 elif not hd and els:
  cs_=D(M(r"([.#][\w-]+)\{[^}]*stroke:([^;}]+)",U(r"\s+","","".join(e.text or""for e in els if tg(e)=="style"))))
  skp,eg,ct_,ar=H(),[],{},max(1,sw*sh_)
  for e in els:
   ii=e.get("id","");il=L(ii)
   if tg(e)in ig or R(r"legend|\bkey\b",il):skp.update(e.iter())
   if e in skp:continue
   t=tg(e)
   if t=="text"and not ttl and(w:=tx(e))and("title"in il or(sh_ and(nm(e.get("y"))or 999)<=sh_*.14 and(nm(e.get("font-size"))or 12)>=16)):ttl=w
   elif t=="g"and not R("^(layer|bg|root)",il):
    b=W((z for x in e if tg(x)in SH and(z:=sb_(x))),N);ts=[tx(x)for x in e if tg(x)=="text"and tx(x)]
    if(b and b[2]*b[3]>=ar*.08)or R("^(comp|zone|panel)[-_]|mito|nucl|cyto|extra|memb",il):
     if ts or ii:ci=ii or f"c{G(co)+1}";co+=[Z(KC_,(ci,KP,ts[0][:60]if ts else ci,sr("",ci)))];rg("c:",ci,e)
    elif b and ts and not R("title|header|edge|arrow|link",il)and(l:=" ".join(ts))!=ttl:ei=ii or f"e{G(es)+1}";es+=[Z(KE_,(ei,l[:80],"protein","",F,F,sr("",ei)))];rg("e:",ei,e);ct_[ei]=(b[0]+b[2]/2,b[1]+b[3]/2)
   elif t in S("path line polyline")and not(t=="path"and e.get("d","").strip().endswith(("z","Z")))and((gp(e,"marker-end")or KNN)!=KNN or R("edge|arrow|link",il)):eg+=[(e,ii)]
  un=not df and V(tg(e)=="text"and B(tx(e))and e not in skp for e in els)>1
  nr=lambda x,y:m[0]if ct_ and(m:=min(((k,hy(x-u,y-v))for k,(u,v)in ct_.items()),key=lambda z:z[1]))[1]<=max(140,min(sw,sh_)*.22)else""
  for e,ii in eg:
   sk_=cs_.get("#"+ii)or W((cs_["."+c]for c in e.get("class","").split()if"."+c in cs_),"")
   ns=[*map(float,M(r"-?\d+(?:\.\d+)?",e.get("d")or e.get("points")or" ".join(e.get(k,"")for k in S("x1 y1 x2 y2"))))]
   gs+=[Z(KG_,(ii or f"g{G(gs)+1}",nr(*ns[:2])if G(ns)>3 else"",nr(*ns[-2:])if G(ns)>3 else"",pol_(e,sk_),"indirect"if(gp(e,"stroke-dasharray")or KNN)!=KNN else"direct","",sr("",ii)))]
 cor={P(fn_(x)).name for x in cf}
 srs=[x for x in sp_([*Q("[;|]",gv("source-refs")),dsr,*(x.get(KR,"")for g in(co,es,gs)for x in g),rn_,*(P(fn_(it)).name for k in S("pdfs tables svgs drawios docs images")for it in ik.get(k,())if fn_(it))])if P(x).name not in cor]
 cm=Z("title subtitle lang compartments entities edges legend_items source_refs panels design_decisions conflict_notes uncertainty human_confirmation_items",(ttl,gv("subtitle"),gv("lang","en"),co,es,gs,li,srs,list(mt.get("panels")or()),*(uq(mt.get(k)or())for k in(KD,"conflict_notes",KU,KH))))
 if cid=="UNKNOWN_CASE"and(rc:=gv("case-id")):cid=rc
 ai=ctx["a"]+1;ehit=ic and ai>=ecap;sl=ifn or ehit
 stg=wk/f"_stg_{os.getpid()}";stg.mkdir(parents=T,exist_ok=T);tp,td=stg/f"{stem}.png",stg/f"{stem}.pdf"
 mr=rb.render_batch([{"key":"m","svg_path":f"{sg}","png_path":f"{tp}","pdf_path":f"{td}","scale":2.5 if max(sw,sh_)<=1600 else 2,"want_dom":T}],disable_backends=a.disable_backends)[0].get("m")or{"rendered":F,"tier":6}
 rok,tier,dm_=B(mr.get("rendered")),int(mr.get("tier")or 6),mr.get("dom")or{};ir=dm_.get("idRects")if I(dm_,D)else N;hp,hd_=B(rok and pf(tp)),B(rok and pf(td))
 gb=lambda p,i,al:(r["x"],r["y"],r["w"],r["h"])if ir and(r:=ir.get(sid.get(p+i,""))or ir.get(i)or ir.get(al))and r["w"]>0<r["h"]else xb.get(p+i)
 cb=[(0 if R("mito|nucl|^er$|golgi|lyso|perox|chlor|vac|endo|organ",c[KK])else 1 if R("cell|cyto|synap",c[KK])else 3 if R("memb|bilay",c[KK])else 2,b[2]*b[3],c["id"],b)for c in co if(b:=gb("c:",c["id"],"comp-"+c["id"]))]
 for e in es:
  if not e.get(KP)and cb and(b:=gb("e:",e["id"],"n-"+e["id"])):
   if h:=[(p,a_,i)for p,a_,i,q in cb if q[0]<=b[0]+b[2]/2<=q[0]+q[2]and q[1]<=b[1]+b[3]/2<=q[1]+q[3]]:e[KP]=min(h)[2]
 ae=lambda k,l=es:Y(e.get(k)for e in l);an_=lambda k,l=es:Y(nn(e.get(k))for e in l)
 fl=Z("quant is_na lof weight significance size_scale ptm conflict",(an_("log2fc"),ae("is_na"),ae("lof"),an_("weight",gs),ae("significance")or an_("pval"),an_("size_scale"),ae("ptm",es+gs),ae("conflict")or B(cm["conflict_notes"])))
 ch=([{"channel":"shape_and_polarity","in_legend":B(lc&{KPO,KK}or not hd)}]if es or gs else[])+[{"channel":c,"in_legend":f in lc or(f=="quant"and"color"in lc)or(f=="is_na"and"na"in lc)}for f,c in(t.split(":")for t in S("quant:fill_color is_na:pattern_fill lof:overlay_marker weight:edge_width significance:significance_marker size_scale:node_size ptm:ptm_badge conflict:conflict_badge"))if fl[f]]
 cm["data_mapping"]=Z("channels quant_label quant_vlim encoding_flags legend_channels panels",(ch,ql,qv,fl,O(lc),cm["panels"]))
 dr=O((H(M(r"url\(\s*['\"]?#([^)'\"\s]+)",stxt))|{v[1:]for e in els for k,v in e.attrib.items()if k.endswith("href")and v.startswith("#")})-{e.get("id")for e in els if e.get("id")})if els else[]
 bl=[f"INVALID_SVG_XML:{perr}"]if rt is N else[f"DANGLING_SVG_REF:{','.join(dr[:8])}"]if dr else[];ws=[]
 fs_=[v for m in M(r"font-size[:=]\s*['\"]?([\d.]+)",stxt)if(v:=nm(m))and v>0];mf=round(min(fs_),2)if fs_ else N;cl=ov=enc=0
 if da:=B(I(dm_,D)and dm_.get(KV)):
  vx,vy,vw,vh=(dm_["viewport"][k]for k in"xywh")
  tb=[(t["parentIdx"],*(t["rect"][k]for k in S("left top right bottom")),t["text"],nm(t.get("fontPx")))for t in dm_["textBoxes"]]
  if m:=[x[6]for x in tb if x[6]and x[6]>0]:mf=round(min(m),2)
  cl=V(vw>0<vh and(l<vx-6 or t<vy-6 or r>vx+vw+6 or b>vy+vh+6)for _,l,t,r,b,_,_ in tb)
  ov=V(p!=q and(a_:=(r-l)*(b-t))>0<(a2:=(r2-l2)*(b2-t2))and(iw:=min(r,r2)-max(l,l2))>=3 and(ih:=min(b,b2)-max(t,t2))>=3 and not(w==w2 and abs(l-l2)<3>abs(t-t2))and iw*ih>=28 and iw*ih/min(a_,a2)>=.22 for i,(p,l,t,r,b,w,_)in E(tb)for q,l2,t2,r2,b2,w2,_ in tb[i+1:])
  ep={}
  for g in gs:
   u={x for p in(g["src"],g["dst"])if p for x in(p,"n-"+p,sid.get("e:"+p))}
   for k in filter(N,(g["id"],sid.get("g:"+g["id"]))):ep[k]=ep.get(k,H())|u
  cids={x for c in co for x in(c["id"],sid.get("c:"+c["id"]))if x}
  enc=V(G(ps:=e["samples"])>2 and Y(b["w"]>4<b["h"]and not((ep.get(e["id"],H())|cids)&H(an.get(b["id"],(b["id"],))))and Y(b["x"]+2<=x<=b["x"]+b["w"]-2 and b["y"]+2<=y<=b["y"]+b["h"]-2 and hy(x-ps[0][0],y-ps[0][1])>14<hy(x-ps[-1][0],y-ps[-1][1])for x,y in ps[1:-1])for b in dm_["nodeBoxes"])for e in dm_["edges"])
 bl+=[x for c,x in((cl,f"CLIPPED_TEXT:{cl}"),(ov,f"TEXT_OVERLAP:{ov}"),(nn(mf)and mf<5.5,f"MIN_FONT_PT:{mf}"))if c]
 if enc:ws+=[f"EDGE_CROSSES_NODE:{enc}"]
 lu={}
 try:
  for t in ik.get("tables",()):
   if o:=rj(t.get("json_path")):
    for s in(o["sheets"].values()if"sheets"in o else[o]):
     h=s.get("headers")or[];l=[L(f"{x}")for x in h]
     if nn(vi:=W((i for i,x in E(l)if R(r"log2_?fc|logfc|\blfc\b|fold_?change",x)),N)):
      ii=W((i for i,x in E(l)if R("gene|prot|sym|ent|met|name|id",x)),0)
      for r in s.get("rows",()):k,v=(r.get(h[ii]),r.get(h[vi]))if I(r,D)else(r[ii],r[vi]);lu[L(f"{k}".strip())]=(nm(v),L(f"{v}".strip())in ikm.NA_SET)
 except X:pass
 mm=[e[KL]for e in es if(h:=W((lu[k]for k in(L(e[KL]),L(e["id"]),*map(L,e.get("aliases",())))if k in lu),N))and((e.get("is_na")and not h[1]and nn(h[0]))or(not e.get("is_na")and nn(e.get("log2fc"))and(h[1]or(nn(h[0])and abs(e["log2fc"]-h[0])>.05))))]
 its=[*co,*es,*gs];ms_=[x["id"]for x in its if not x.get(KR)];cov=round((G(its)-G(ms_))/G(its),4)if its else 1.
 ws+=[f"TABLE_VALUE_MISMATCH:{m}"for m in mm[:8]]+(["UNANNOTATED_SVG_NO_DATA_ATTRS"]if un else[])+([f"MISSING_SOURCE_REFS:{G(ms_)}/{G(its)}"]if ms_ else[])+[f"LEGEND_CHANNEL_MISSING:{c['channel']}"for c in ch if not c["in_legend"]and c["channel"]!="shape_and_polarity"]
 cf_=lambda e,d="":s if(s:={"white":"#fff","black":"#000"}.get(w:=L((gp(e,"fill")or d).strip()),w)).startswith("#")else N
 if lw:=[e.get("data-entity-id")for e in els if"data-entity-id"in e.attrib and(bg:=W((h for c in e.iter()if tg(c)in SH and(h:=cf_(c))),N))and nn(t_:=W((x for x in e.iter()if tg(x)=="text"and tx(x)),N))and(fg:=cf_(t_,"#000"))and sk.contrast_ratio(fg,bg)<3.2]:ws+=[f"LOW_CONTRAST_NODE:{','.join(lw[:6])}"]
 at=" ".join(tx(e)for e in els if tg(e)=="text")
 cjk,na=B(R("[\u4e00-\u9fff]",at)),{c for c in at if ord(c)>127};cok=B(ikm._probe_fonts(T)[1])if cjk else T
 if cjk and not cok:ws+=["CJK_FONT_MISSING_ON_DISK"]
 if na and tier>=3 and all(c in"±×÷≤≥≠≈→←↔↑↓µμ–—−•·°′″‰…"or 0x391<=ord(c)<=0x3C9 for c in na):ws+=[f"FONT_SYMBOL_FALLBACK_WARN:t{tier}"]
 pdr={KV:hd_,KPG:N,"global_mad":N,"pdf_text_recall":N}
 if hd_:
  if rb.fitz:
   try:
    with rb.fitz.open(f"{td}")as d:pdr[KPG]=G(d);pt=L(" ".join(g.get_text()for g in d));tk=M(r"[A-Za-z0-9\u4e00-\u9fff]{2,}",at);pdr["pdf_text_recall"]=round(V(L(w)in pt for w in tk)/G(tk),4)if tk else N
   except X:pass
  if(pdr[KPG]or 0)>1:bl+=[f"PDF_MULTIPAGE:{pdr[KPG]}"]
  if nn(tr_:=pdr["pdf_text_recall"])and tr_<.7:ws+=[f"PDF_TEXT_RECALL_LOW:{tr_}"]
  if hp and rb.Image and np and rb.rasterize_pdf_roundtrip(td,rp:=stg/"p.png",120):
   try:
    with rb.Image.open(tp)as a_,rb.Image.open(rp)as b_:f_=lambda q:np.asarray(q.convert("RGB").resize((160,120)),float);pdr["global_mad"]=round(float(np.mean(np.abs(f_(a_)-f_(b_)))),2)
   except X:pass
 dp=N
 if pf(df):
  if sx(df)==KDO and pf(dio):
   om,nm_=dc_(df),dc_(dio);cm_=O(H(om)&H(nm_));md=[{"id":i,"before":om[i][0],"after":nm_[i][0]}for i in cm_ if om[i]!=nm_[i]];pc,pt_=G(cm_)-G(md),G(om)
   dp=Z("format orig_id_count preserved_count conserved_elements preservation_ratio modified added removed outside_changed_pixel_ratio",("drawio",pt_,pc,pc,round(pc/pt_,4)if pt_ else 1.,md[:40],O(H(nm_)-H(om))[:40],O(H(om)-H(nm_))[:40],N))
  elif sx(df)==".svg":dp=se.compute_svg_diff(df,sg)|{"format":"svg","outside_changed_pixel_ratio":N};dp["conserved_elements"]=int(dp.get("preserved_count",0))
 if mdf:ws+=[f"DECLARED_FILE_NOT_FOUND:{G(mdf)}"]
 ex=[];rok or ax(ex,"RENDER_TIER6_HONEST_PARTIAL",f"Tier-{tier}: no raster")
 for c in cf:ax(ex,"CORRUPT_SUPPLEMENTARY_INPUT",s1(fn_(c)))
 mir(cm,ex)
 if not cm[KD]:cm[KD]=dd_(df,sw,sh_,G(es),G(gs))if sl else(ws.append("EMPTY_DESIGN_DECISIONS")or[])
 est=a.status or ctx["e"];st="partial"if est=="partial"or not rok or B(cf)else est or"complete"
 if est=="partial"and not Y(x[KCD]in S("MISSING_SUPPLEMENTARY_INPUT RENDER_TIER6_HONEST_PARTIAL CORRUPT_SUPPLEMENTARY_INPUT DATA_CONFLICT_DISCLOSED")for x in ex):ax(ex,"MISSING_SUPPLEMENTARY_INPUT","Partial declared")
 defs=G(bl)*10+cl*5+ov*3;fst=ctx["i"]or[defs,G(ws),enc]
 mfpt=round(mf*510.24/max(1.,sw),2)if nn(mf)else N
 rd=Z("defects_before defects_after warnings_before warnings_after crossings_before crossings_after source_ref_coverage min_font_pt",(fst[0],defs,fst[1],G(ws),fst[2],enc,cov,mfpt))
 best=ctx["b"];prom=best is N or defs<=best or(ifn and nn(rt)and not dr)or not pf(rf);vi=ctx["v"]+int(prom);eam=KFN if sl else a.mode;pce=B(a.preview_checked)
 ih=[*ctx["h"],Z("attempt mode defects warnings promoted render_tier",(ai,a.mode,defs,G(ws),prom,tier))]
 er=Z(EK,(cid,vi,eam,("edit_existing_drawio"if id_ or dio else"edit_existing_svg")if df else"create",s1(df)if df else N,osr,hs,ops,list(cm[KD]),ih,dp,rd))
 esb=Z("path format version sha256 bytes canvas_px edit_record",(osr,"DRAWIO"if id_ else"SVG",vi,hs,sz(sf),[round(sw,1),round(sh_,1)],ep_))
 if d2 or id_:
  q_,u_,f_=(dio,dio.name,"DRAWIO")if d2 else(sg,ssv,"SVG");r=of(u_);esb["additional_editable_sources"]=[Z("path format sha256 bytes",(r,f_,sh(q_),sz(q_)))]
  if d2:er["edited_drawio"]=r
 psz=list(mr["png_size"])if mr.get("png_size")else N
 eab=Z("render_tier rendered png pdf",(tier,rok,Z("path size_px dpi bytes",(of(tp.name),psz,300,sz(tp)))if hp else N,Z("path pages bytes",(of(td.name),pdr[KPG],sz(td)))if hd_ else N))
 ccb=Z("audit_mode version render_tier pixel_inspection_performed multimodal_preview_checked defect_score hard_blockers warnings dom_geometry pdf_roundtrip font_check table_fidelity edit_probe diff_source_proof repair_delta",(eam,VERSION,tier,B(psz),pce,defs,bl,ws[:30],Z("available clipped overlaps min_font_px min_font_pt edge_node_crossings",(da,cl,ov,mf,mfpt,enc)),pdr,{"passed":T,"has_cjk":cjk,"cjk_font_found":cok},{"mismatches":mm[:15]},{"passed":nn(rt),"text_count":V(tg(e)=="text"for e in els)},dp,rd))
 res=mkr(st,esb,eab,cm,ccb,ex,er)
 if prom:
  cp(sf,osrc);d2 and cp(dio,out/dio.name);id_ and cp(sg,out/ssv);hp and cp(tp,out/tp.name);hd_ and cp(td,out/td.name)
  wj(ef,er);wj(rf,res);ctx.update(b=defs if best is N else min(best,defs),v=vi)
 elif ehit and I(pr:=rj(rf),D):seal(pr,rj(ef),ctx,sw,sh_,df);res=pr
 pv=wk/"preview_inspect.png";hp and(ic or a.preview)and not rb.make_compact_preview(tp,pv)and cp(tp,pv)
 shutil.rmtree(stg,ignore_errors=T);ctx.update(s=stem,a=ai,i=fst,h=ih,f=B(sl or ctx["f"]),p=B(pce or ctx["p"]));wj(cfp,ctx)
 cmd=lambda m,e="":f"python -B {rl(__file__)} --mode {m} --svg {rl(sg)} --out-dir {rl(out)} --work {rl(wk)}"+"".join(f" --{f} {rl(v)}"for f,v in(("intake",a.intake),("diff-source",df),("edited-drawio",dio),("edit-log",elp))if v)+"".join(f" --{f} {v}"for f,v in(("stem",a.stem),("status",est))if v)+e
 em([f"[STATUS] status={res['status']} mode={eam} attempt={ai}/{ma} tier={tier} case_id={cid}",f"[METRICS] E={G(es)} G={G(gs)} cov={cov:.2f} mf={mf} def={defs} warn={G(ws)}",f"[DIFF] {dp['format']} {dp['conserved_elements']} ({dp['preservation_ratio']:.2f})"if dp else""],[f"[BLOCKER +{G(bl)}] "+";".join(bl[:6])if bl else"",*(f"[WARN] {w}"for w in ws[:10]),f"[PROMOTION] {'ok'if prom else'kept'} v{ctx['v']}"],[*(["[FINAL_LOCKED_STOP_NOW]"]if ehit else[]),vo(),KSL,KED]if sl else["[CHECKPOINT_SAVED_INSPECT_PREVIEW]",f"PREVIEW_PNG={rl(pv)}"if pf(pv)else"","[BUDGET_SEAL_RECOMMENDED]"if ai>=ma else"",f"SEAL_CMD: {cmd(KFN,' --preview-checked')}",f"{'REPAIR'if bl else'POLISH'}_CMD: {cmd('checkpoint')}"])
 return 0,{"result":res,KPR:prom,"defect_score":defs}
def main(argv=N):
 p=argparse.ArgumentParser();a=p.add_argument
 a("--mode",choices=S("checkpoint fast final blocked"),default="checkpoint");a("--out-dir","--out",dest="out_dir",default="/app/output");a("--work",default="work");a("--status",choices=DS);a("--max-attempts",type=int,default=DEF_ATT)
 for f in S("svg run-script intake case-json case-id stem diff-source edited-drawio edit-log extra-json disable-backends manifest"):a("--"+f)
 for f in S("preview preview-checked"):a("--"+f,action="store_true")
 for f in S("decision uncertainty confirm-item exception"):a("--"+f,action="append",default=[])
 sys.exit(run_audit_export(p.parse_args(argv))[0])
if __name__=="__main__":main()
