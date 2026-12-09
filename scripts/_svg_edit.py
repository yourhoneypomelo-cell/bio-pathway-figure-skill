import base64 as _b,hashlib,html,json,re,sys,urllib.parse as _u,zlib
from pathlib import Path as _P
sys.dont_write_bytecode=True
T,F,N=True,False,None
try:from lxml import etree as _E;USING_LXML=T
except ImportError:import xml.etree.ElementTree as _E;USING_LXML=F
SVG_NS,XLINK_NS="http://www.w3.org/2000/svg","http://www.w3.org/1999/xlink"
_X,_is,_S,_U,_W,_s=Exception,isinstance,_E.SubElement,"utf-8",("object","UserObject"),str
ET,SubElement=_E,_S
_F="Arial,Helvetica,'Liberation Sans','DejaVu Sans','Noto Sans CJK SC',sans-serif"
_CSS=set("stroke fill stroke-width stroke-dasharray opacity marker-end marker-start marker-mid font-family font-size font-weight font-style text-anchor display visibility".split())
_CAM={k.lower():k for k in"viewBox refX refY markerWidth markerHeight markerUnits preserveAspectRatio".split()}
_q=lambda s:html.escape(_s(s),T)
_st=lambda n:f"{{{SVG_NS}}}{n}"
_tg=lambda e:e.tag.split("}",1)[-1]if _is(e.tag,_s)else""
_ln=lambda s:s.strip().lower()
_rt=lambda o:o.getroot()if hasattr(o,"getroot")else o
_rb=lambda p:_P(p).read_bytes()
_sha=lambda b:hashlib.sha256(b).hexdigest()
_ws=lambda s:" ".join((s or"").split())
_tx=lambda e:_ws("".join(e.itertext()))
_pd=lambda e:{a.strip().lower():b.strip()for x in(e.get("style")or"").split(";")if":"in x for a,b in[x.split(":",1)]if a.strip()}
_ch=lambda p,t:next((c for c in p if _tg(c)==t),N)
_gp=lambda e,p:e.get(p)or _pd(e).get(p)
def _wb(p,d):q=_P(p);q.parent.mkdir(parents=T,exist_ok=T);q.write_bytes(d)
_wj=lambda p,o:p is not N and _wb(p,(json.dumps(o,ensure_ascii=F,indent=2)+"\n").encode(_U))
def _pb(r):
 r=r.removeprefix(b"\xef\xbb\xbf")
 if USING_LXML:return _E.fromstring(r,parser=_E.XMLParser(remove_comments=F,strip_cdata=F,resolve_entities=F,huge_tree=T))
 for m in re.finditer(r'xmlns(?::([\w.-]+))?=["\']([^"\']+)["\']',r[:16384].decode(_U,"ignore")):
  try:_E.register_namespace(m[1]or"",m[2])
  except _X:pass
 return _E.fromstring(r)
def _ser(t,o):
 m=re.match(rb"\s*(<\?xml[^?]*\?>\s*)",o.removeprefix(b"\xef\xbb\xbf"))
 b=_E.tostring(t if hasattr(t,"getroot")else _E.ElementTree(t),encoding=_U)if USING_LXML else _E.tostring(_rt(t),encoding=_U)
 return re.sub(rb"\r\n?",b"\n",m[1]+b if m else b).rstrip(b"\n")+b"\n"
def _dd(d):
 if ec:=[c for c in d if _tg(c)]:return(ec[0]if(m:=_ch(d,"mxGraphModel"))is N else m),F
 rw=(d.text or"").strip();cb=re.sub(r"\s+","",rw)
 for w in(-15,15,47,0)if cb else():
  try:
   rs=zlib.decompress(_b.b64decode(cb+"="*(-len(cb)%4)),w).decode(_U,"replace")if w else rw
   if"<"in(s:=rs if w and rs.lstrip()[:1]=="<"else _u.unquote(rs)):return _pb(s.encode(_U)),bool(w)
  except _X:pass
 return N,F
def decode_drawio_models(path_or_root):
 x=path_or_root
 if _is(x,_s):x=x.encode(_U)if x.lstrip("\ufeff \t\r\n")[:1]=="<"else _P(x)
 r=_pb(_rb(x)if _is(x,_P)else bytes(x))if _is(x,(_P,bytes,bytearray))else _rt(x)
 return[r]if _tg(r)=="mxGraphModel"else[m for d in r.iter()if _tg(d)=="diagram"and(m:=_dd(d)[0])is not N]
def load_svg(path):r=_pb(_rb(path));return _E.ElementTree(r),r
def find_by_id(root,eid):return next((e for e in _rt(root).iter()if _tg(e)and e.get("id")==eid),N)
def find_text(root,query,regex=F,case_sensitive=T):
 p=re.compile(query,0 if case_sensitive else re.I)if regex else N
 h=(lambda s:bool(p.search(s)))if p else(lambda s:query in s if case_sensitive else query.lower()in s.lower())
 o=[]
 for e in _rt(root).iter():
  if _tg(e)!="text":continue
  ls=[c for c in e.iter()if c is not e and _tg(c)=="tspan"and not any(_tg(k)=="tspan"for k in c)]
  if(len(ls)>1 or ls and(_ws(e.text)or _ws(ls[0].tail)))and(sh:=[c for c in ls if h("".join(c.itertext()))]):o+=sh
  elif h("".join(e.itertext()))or h(_tx(e)):o.append(e)
 return o
def set_style_prop(el,prop,val):
 d,p=_pd(el),_ln(prop);d.pop(p,0)if val is N else d.update({p:_s(val)})
 el.set("style",";".join(f"{k}:{v}"for k,v in d.items()))if d else el.attrib.pop("style",0);return el
def set_attr(el,**attrs):
 for rk,v in attrs.items():
  k=f"{{{XLINK_NS}}}{rk[6:]}"if rk[:6]=="xlink_"else _CAM.get(rk.lower(),rk.replace("_","-"))
  kl,sv=k.lower(),N if v is N else _s(v);el.attrib.pop(k,0)if sv is N else el.set(k,sv)
  if kl in _CSS:
   ov="none"if sv is N and kl in("stroke-dasharray","marker-end","marker-start")else sv
   if kl in _pd(el)or el.get("class")or sv is N and ov=="none":set_style_prop(el,k,ov)
 return el
def _fit(n,tx,tk):
 if not tk:n.text=tx;return
 p=re.split(rf"(?<!\w)({'|'.join(re.escape(t)for t in sorted(set(tk),key=len,reverse=T))})(?!\w)",tx);n.text=p[0]
 for i in range(1,len(p),2):s=_S(n,_st("tspan"),**{"font-style":"italic"});s.text,s.tail=p[i],p[i+1]
def set_text(el,new_text,italic_tokens=N):
 tk=[_s(t)for t in italic_tokens or()if _s(t).strip()];cs,ls=[c for c in el if _tg(c)=="tspan"],_s(new_text).split("\n")
 fx,fy=(cs[0].get("x"),cs[0].get("y"))if cs else(N,N)
 if len(ls)==1 and not tk and cs:
  for c in cs:c.text=c.tail=""
  if len(cs)==2 and(m:=re.match(r"^([^(]+?)(\s*\([^)]+\)\s*)$",ls[0])):cs[0].text,cs[1].text=m[1],m[2]
  else:cs[0].text=ls[0]
  if _ws(el.text):el.text=""
  return el
 [el.remove(c)for c in cs]
 [el.set(a,v)for a,v in(("x",fx),("y",fy))if v and not el.get(a)]
 if len(ls)==1:_fit(el,ls[0],tk);return el
 px,q,tt=N,getattr(el,"getparent",lambda:N)(),("text","tspan");pr=q if q is not N and _tg(q)in tt else N
 while q is not N and px is N and _tg(q)in tt:px,q=q.get("x"),q.getparent()
 el.text,xa=N,el.get("x")or px or fx or"0"
 mf=re.search(r"[\d.]+",_gp(el,"font-size")or(pr is not N and _gp(pr,"font-size"))or"12");lh=f"{float(mf[0])*1.25:.1f}"if mf else"15.0"
 [_fit(_S(el,_st("tspan"),x=xa,dy=lh if i else"0"),ln,tk)for i,ln in enumerate(ls)];return el
def _mk(s,sub=0):
 l=_ln(s)
 if sub and"unspec"in l or l in"u unspecified plain none headless".split():return"u"
 for g in"i:inh tbar blunt block repress inhibition;c:cat circ circle open_circle catalysis;b:bind dot filled_circle binding".split(";"):
  k,ts=g.split(":")
  if any(t in l and not(t=="cat"and"locat"in l)if sub else l in(k,t)for t in ts.split()):return k
 return"a"
def ensure_marker(root,mid,kind="activation",color=N):
 r=_rt(root)
 if(ex:=find_by_id(r,mid))is not N:return ex
 if(k:=_mk(kind))=="u":return
 c=_q(color or("#B91C1C"if k=="i"else"#1E293B"))
 if(df:=_ch(r,"defs"))is N:df=_E.Element(_st("defs"));r.insert(0,df)
 mh,rx,ry,b={"i":(14,5,7,f'path d="M5,1V13" stroke="{c}" stroke-width="2.6" stroke-linecap="round"'),"c":(10,5,5,f'circle cx="5" cy="5" r="3.8" fill="#FFF" stroke="{c}" stroke-width="1.8"'),"b":(10,5,5,f'polygon points="0,5 5,1.2 10,5 5,8.8" fill="{c}"'),"a":(10,9,5,f'path d="M0,1L10,5 0,9Z" fill="{c}"')}[k]
 return add_element(df,f'<marker id="{_q(mid)}" viewBox="0 0 10 {mh}" markerWidth="10" markerHeight="{mh}" refX="{rx}" refY="{ry}" orient="auto" markerUnits="userSpaceOnUse"><{b}/></marker>')
def set_edge_marker(root,el,marker_end=N,marker_start=N,stroke=N,dasharray=N):
 r,col,u=_rt(root),stroke or _gp(el,"stroke"),{}
 if stroke is not N:u["stroke"]=stroke
 if dasharray is not N:u["stroke-dasharray"]=N if _ln(_s(dasharray))in("","none")else dasharray
 for at,sp in(("marker-end",marker_end),("marker-start",marker_start)):
  if sp is N:continue
  s=sp.strip();mid=m[1]if(m:=re.match(r"^url\(\s*#([^)\s\"']+)\s*\)$",s))else s.lstrip("#")
  if not s or _mk(s)=="u"or(k:=_mk(mid,1))=="u":u[at]=N
  else:ensure_marker(r,mid,k,col);u[at]=f"url(#{mid})"
 return set_attr(el,**u)
def add_ptm_badge(root,parent,bid,label,x,y,w=N,h=22.,fill="#FEF3C7",stroke=N,text_color=N,avoid_borders=N,font_size=10.5,color=N):
 r,t,fs=_rt(root),_s(label),font_size;remove_by_id(r,bid)
 bw,bh,cx,cy=max(28.,round(sum(1 if ord(c)>11903 else .72 if c.isupper()else .36 if c in"ilI1.,:;|! "else .58 for c in t)*fs+16.,1))if w is N else float(w),float(h),float(x),float(y)
 hr=bh/2;ys=[float(b["y"]if _is(b,dict)else b[0]if _is(b,(tuple,list))else b)for b in avoid_borders or()]
 rq=hr+16.;ok=lambda v:all(abs(v-b)>=rq-1e-6 for b in ys)
 if ys and not ok(cy):
  try:ps=[float(z)for z in re.split(r"[\s,]+",(r.get("viewBox")or"").strip())];vb=(ps[1],ps[1]+ps[3])if len(ps)==4 else N
  except ValueError:vb=N
  cs=[b+d for b in ys for d in(-rq-.5,rq+.5)]
  cy=min([c for c in cs if ok(c)and(not vb or vb[0]<=c-hr and c+hr<=vb[1])]or[c for c in cs if ok(c)]or[cy],key=lambda c:abs(c-cy))
 q=_q(bid);g=add_element(r if parent is N else parent,f'<g id="{q}"><rect id="{q}-bg" x="{cx-bw/2:.1f}" y="{cy-hr:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="{hr:.1f}" fill="{_q(fill)}" stroke="{_q(stroke or color or"#D97706")}" stroke-width="1.3"/><text id="{q}-txt" x="{cx:.1f}" y="{cy+fs*.35:.1f}" text-anchor="middle" font-family="{_q(_F)}" font-size="{fs:.1f}" font-weight="700" fill="{_q(text_color or color or"#92400E")}"/></g>')
 g[1].text=t;return g
def add_element(parent,tag,**attrs):
 s=_s(tag).strip()
 if s[:1]=="<"and not attrs:
  if not(ks:=list(_pb(f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}">{s}</svg>'.encode()))):raise ValueError("Empty XML")
  [parent.append(c)for c in ks];return ks[-1]
 tx,el=attrs.pop("text",N),_S(parent,_st(s))
 if tx is not N:el.text=_s(tx)
 return set_attr(el,**attrs)if attrs else el
def remove_by_id(root,eid):
 r=_rt(root);e=find_by_id(r,eid)
 p=N if e is N else(e.getparent()if USING_LXML else next((q for q in r.iter()if _tg(q)and any(c is e for c in q)),N))
 return F if p is N else(p.remove(e)or T)
def _fp(n):return(_tg(n),tuple(sorted((k,_ws(v))for k,v in n.attrib.items())),_ws(n.text),_ws(n.tail),tuple(_fp(c)for c in n if _tg(c)))
def _db(ob,eb):
 o,e=_pb(ob),_pb(eb);im=lambda r:{i:x for x in r.iter()if _tg(x)and(i:=x.get("id"))}
 oi,ei,tp=im(o),im(e),{i for x in(o,*o)if _tg(x)and(i:=x.get("id"))}
 k=set(oi)-tp;os_,es_=(k,set(ei)-tp)if k else(set(oi),set(ei))
 ad,rm,cm,md=sorted(es_-os_),sorted(os_-es_),sorted(os_&es_),[]
 for i in cm:
  oe,ne=oi[i],ei[i]
  if _fp(oe)!=_fp(ne):ot,nt=_tx(oe),_tx(ne);ac={k:{"before":oe.get(k),"after":ne.get(k)}for k in sorted({*oe.attrib,*ne.attrib})if oe.get(k)!=ne.get(k)};md.append({"id":i,"tag":_tg(ne),**({"text_before":ot[:160],"text_after":nt[:160]}if ot!=nt else{}),**({"attrs_changed":ac}if ac else{})})
 pr,pt,sb,sa=len(cm)-len(md),len(os_),_sha(ob),_sha(eb)
 return{"sha256_before":sb,"sha256_after":sa,"changed_bytes":sb!=sa,"non_empty_diff":bool(md or ad or rm or _fp(o)!=_fp(e)),"orig_id_count":pt,"edited_id_count":len(es_),"preserved_count":pr,"preservation_ratio":round(pr/pt,4)if pt else 1.,"modified_count":len(md),"modified":md[:50],"added":ad[:50],"removed":rm[:50]}
def compute_svg_diff(orig_path,edited_path):return _db(_rb(orig_path),_rb(edited_path))
def save_svg_and_diff(tree,orig_path,out_path,record_path=N,notes=N,edit_record_path=N,meta=N):
 r=_rt(tree)
 if not r.get("data-default-source-ref"):r.set("data-default-source-ref","source")
 if find_by_id(r,"bio-meta")is N:
  mo=dict(meta)if _is(meta,dict)else{"design_decisions":[_s(notes)]if _is(notes,_s)and notes.strip()else["Source-preserving edit keeping untouched IDs, layers, filters, and transforms."],"conflict_notes":[],"uncertainty":[],"human_confirmation_items":[]}
  md=_E.Element(_st("metadata"),id="bio-meta",type="application/json");md.text=json.dumps(mo,ensure_ascii=F)
  df=_ch(r,"defs");r.insert((list(r).index(df)+1)if df is not N else 0,md)
 ob=_rb(orig_path);d=_ser(tree,ob);_wb(out_path,d)
 res={"mode":"EDIT_EXISTING_SVG","source_svg":_s(orig_path),"edited_svg":_s(out_path),"lxml_used":USING_LXML,"notes":notes,**_db(ob,d)}
 _wj(edit_record_path if record_path is N else record_path,res);return res
def edit_drawio(src_path,out_path,edits,record_path=N):
 ob=_rb(src_path);rt=_pb(ob);M,G,A="mxCell","mxGeometry",{"as":"geometry"}
 gr=lambda m:m if(r:=_ch(m,"root"))is N else r
 df=lambda g,i:next(((h,c)for h in g if(c:=_ch(h,M)if _tg(h)in _W else h if _tg(h)==M else N)is not N and i in(h.get("id"),c.get("id"))),(N,N))
 pgs=[(N,"Page-1",rt,F)]if _tg(rt)=="mxGraphModel"else[(d,d.get("name")or f"P{i+1}",m,cp)for i,d in enumerate(e for e in rt.iter()if _tg(e)=="diagram")for m,cp in[_dd(d)]if m is not N]
 if not pgs:raise ValueError(f"No diagram in {src_path}")
 oc=sum(sum(1 for c in gr(m)if _tg(c)in(M,*_W))for _,_,m,_ in pgs);ap,sk,ad,rm,md,sq=[],[],[],[],set(),1
 for i,ed in enumerate(edits or ()):
  eg=ed.get;ra,ps,cid=_s(eg("op","")).lower(),eg("page"),_s(eg("id",""))
  a={"set_text":"set_label","text":"set_label","rename":"set_label","add_node":"add_cell","add_vertex":"add_cell","delete_cell":"remove_cell","delete":"remove_cell","remove":"remove_cell"}.get(ra,ra)
  g=gr((pgs[ps]if _is(ps,int)and 0<=ps<len(pgs)else next((p for p in pgs if ps is not N and p[1]==_s(ps)),pgs[0]))[2])
  _lv=next((eg(k)for k in("label","text","value")if eg(k)is not N),"")
  lb,pa=_s(_lv),_s(eg("parent")or"1")
  if a in("add_cell","add_edge"):
   while not cid or df(g,cid)[0]is not N:cid,sq=f"edit-{a[4:]}-{sq}",sq+1
   ie=a=="add_edge";pol=_s(eg("polarity","")).lower();st=_s(eg("style")or"")
   if ie:
    is_inh=pol in("inhibition","inhibit","inh","block","repress","tbar","blunt")or bool(re.search(r"inhibit|repress|block|tbar|阻断|抑制",f"{cid} {lb}",re.I))or bool(re.search(r"strokeColor=#(?:B91C1C|DC2626|C62828|991B1B)",st,re.I))
    if not st:
     st="edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;jettySize=auto;html=1;endArrow=dash;endSize=10;endFill=0;strokeColor=#B91C1C;strokeWidth=2;"if is_inh else("edgeStyle=orthogonalEdgeStyle;html=1;endArrow=oval;endFill=0;"if pol=="catalysis"else("edgeStyle=orthogonalEdgeStyle;html=1;endArrow=oval;endFill=1;"if pol=="binding"else"edgeStyle=orthogonalEdgeStyle;html=1;endArrow=classic;"))
    else:
     if is_inh and re.search(r"endArrow=block\b",st,re.I):
      st=re.sub(r"endArrow=block\b","endArrow=dash;endSize=10",st,flags=re.I)
      st=re.sub(r"endFill=1\b","endFill=0",st,flags=re.I)if"endFill="in st else(st.rstrip(";")+";endFill=0;")
     if"edgeStyle="not in st:st="edgeStyle=orthogonalEdgeStyle;"+st
   elif not st:st="rounded=1;whiteSpace=wrap;html=1;"
   gm=_S(_S(g,M,id=cid,value=lb,style=st,parent=pa,**({"edge":"1",**{k:_s(ed[k])for k in("source","target")if eg(k)}}if ie else{"vertex":"1"})),G,**({"relative":"1"}if ie else{k:_s(eg(k,eg(ak,dv)))for k,ak,dv in(("x","x",0),("y","y",0),("width","w",120),("height","h",48))}),**A)
   if ie and eg("waypoints"):ar=_S(gm,"Array",**{"as":"points"});[_S(ar,"mxPoint",x=_s(x),y=_s(y))for x,y in ed["waypoints"]]
   ad.append(cid)
  else:
   w,c=df(g,cid);ok=c is not N
   if ok and a=="set_label":(w.set("label",lb)if _tg(w)in _W else c.set("value",lb));md.add(cid)
   elif ok and a=="set_style":
    if _is(pr:=eg("props"),dict):ts=(c.get("style")or"").split(";");kv=dict(t.split("=",1)for t in ts if"="in t);[kv.pop(k,0)if v is N else kv.update({k:_s(v)})for k,v in pr.items()];c.set("style",";".join([t for t in ts if t.strip()and"="not in t and t not in pr]+[f"{k}={v}"for k,v in kv.items()])+";")
    else:c.set("style",_s(eg("style","")))
    md.add(cid)
   elif ok and a=="set_geometry":gm=_S(c,G,**A)if(c_:=_ch(c,G))is N else c_;[gm.set(k,_s(gv))for k,ak in zip(("x","y","width","height"),"xywh")if(gv:=eg(k,eg(ak)))is not N];md.add(cid)
   elif ok and a=="remove_cell":g.remove(w);rm.append(cid)
   else:sk.append({"i":i,"op":a,"id":cid});continue
  ap.append({"op":a,"id":cid})
 for d,_,m,cp in pgs:
  if d is N:continue
  if cp:[d.remove(h)for h in list(d)];d.text=_b.b64encode(zlib.compress(_u.quote(_E.tostring(m,encoding=_U).decode(),safe="~()*!.'").encode(),9)[2:-4]).decode()
  elif not any(_tg(c)for c in d):d.text=N;d.append(m)
 d=_ser(_E.ElementTree(rt),ob);_wb(out_path,d);pr=max(0,oc-len(md)-len(rm))
 r={"mode":"EDIT_EXISTING_DRAWIO","source_drawio":_s(src_path),"edited_drawio":_s(out_path),"sha256_before":_sha(ob),"sha256_after":_sha(d),"orig_cell_count":oc,"preserved_count":pr,"preservation_ratio":round(pr/oc,4)if oc else 1.,"applied_count":len(ap),"skipped_count":len(sk),"modified_ids":sorted(md),"added_ids":ad,"removed_ids":rm,"applied":ap,"skipped":sk}
 _wj(record_path,r);return r
