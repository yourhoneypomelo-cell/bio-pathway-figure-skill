import contextlib,html,importlib,importlib.util as _iu,math,os,re,shutil,signal,subprocess as _sp,sys,tempfile,time
from pathlib import Path as _P
sys.dont_write_bytecode=True
T,F,N=True,False,None
try:from PIL import Image
except ImportError:Image=N
try:import fitz
except ImportError:fitz=N
DEFAULT_TIMEOUT_S,MAX_VP,MAX_PNG,MAX_PX,MAX_FB=45.,8192,6400,36_000_000,4800
_X,_R,_W,_S,_wh,_ce,_hy,_ev,_U,_he,_rs,_rh=Exception,RuntimeError,sys.platform=="win32",str,shutil.which,math.ceil,math.hypot,os.environ.get,"utf-8",html.escape,re.sub,re.search
_CA="--no-sandbox --disable-setuid-sandbox --disable-dev-shm-usage --disable-gpu".split()
_AL={a:v for g in"pw,playwright_chromium:playwright;browser,chrome,chromium,edge,msedge:browser_cli;rsvg-convert,rsvg_convert:rsvg;inkscape_cli:inkscape".split(";")for ks,v in[g.split(":")]for a in ks.split(",")}
_PLEG={}
_F = (
  "Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', "
  "'Noto Sans CJK SC', 'Source Han Sans SC', 'WenQuanYi Micro Hei', "
  "'WenQuanYi Zen Hei', 'Noto Sans SC', 'Microsoft YaHei', sans-serif"
)
_rd=lambda p:_P(p).read_text(_U,"replace")
_mk=lambda p:p.parent.mkdir(parents=T,exist_ok=T)
_op=lambda v:_P(v)if v else N
_sc=lambda w,h,s:min(max(.5,s),MAX_FB/max(w,h,1.))
JS_DOM = r"""()=>{const s=document.querySelector('svg');if(!s)return{available:false,error:'no_svg'};
const B=e=>e.getBoundingClientRect(),G=getComputedStyle,F=parseFloat,H=Math.hypot,L=x=>(x||'').toLowerCase(),T=e=>(e.textContent||'').trim(),C=e=>e.getScreenCTM&&e.getScreenCTM(),A=(e,k)=>e.getAttribute(k)||'',Q=p=>s.querySelectorAll(p),J=r=>r.toJSON();
const sr=B(s),sm=C(s),ss=sm?H(sm.a,sm.b)||1:1,bad=e=>!!e.closest('defs,marker,clipPath,pattern,mask'),ok=e=>{if(bad(e))return 0;const c=G(e);return c.display!='none'&&c.visibility!='hidden'&&F(c.opacity||1)>.01;},fld=f=>!!(f&&f!='none'&&f!='transparent'&&f!='rgba(0, 0, 0, 0)');
const tb=[],sb=[],nb=[],eg=[],ir={},entRects={},vA=Math.max(1,sr.width*sr.height),Z=new Map();let _zi=0;Q('*').forEach(e=>Z.set(e,_zi++));
Q('text').forEach((t,i)=>{if(!ok(t))return;const cs=G(t),tz=Z.get(t)||0,inR=t.closest('svg')===s,haloG=t.closest('[data-halo]'),hh=!!haloG,ent=t.closest('g[data-entity-id]'),eid=ent?A(ent,'data-entity-id'):'',gg=t.closest('g[id]:not([id^="layer-"])'),gid=gg?gg.id:'',fe=t.closest('[data-for-edge]'),edg=t.closest('g[data-edge-id]');let ownEdgeId=fe?A(fe,'data-for-edge'):(edg?A(edg,'data-edge-id'):'');if(!ownEdgeId){const host=haloG||t,prev=host.previousElementSibling;if(prev){const direct=A(prev,'data-edge-id');if(direct)ownEdgeId=direct;else if(prev.querySelector){const sub=prev.querySelector('[data-edge-id]');if(sub)ownEdgeId=A(sub,'data-edge-id');}}}const ts=[...t.querySelectorAll('tspan')].filter(x=>!x.querySelector('tspan')&&T(x));(ts.length?ts:T(t)?[t]:[]).forEach(l=>{const r=B(l);if(r.width<=.2&&r.height<=.2)return;const lc=G(l),lm=C(l)||C(t),ls=lm?H(lm.a,lm.b)||ss:ss;tb.push({parentIdx:i,id:l.id||t.id||'',text:T(l),fontPx:F(lc.fontSize||cs.fontSize||12)*ls/ss,fontStyle:lc.fontStyle||cs.fontStyle||'normal',z:tz,inRoot:inR,hasHalo:hh,eid,gid,ownEdgeId,rect:J(r)});});});
Q('rect,ellipse,circle,path,polygon').forEach(sh=>{if(!ok(sh))return;const r=B(sh),{left:x,top:y,width:w,height:h}=r;if(w<=.1&&h<=.1)return;const tg=L(sh.tagName),cs=G(sh),fl=L(cs.fill),sk=L(cs.stroke),fa=(fl.match(/^rgba\([^,]+,[^,]+,[^,]+,\s*([\d.]+)\s*\)$/)||[])[1],eff=fld(fl)?F(cs.fillOpacity||1)*F(cs.opacity||1)*(fa?F(fa):1):0;if(eff<=.15&&!fld(sk))return;const inR=sh.closest('svg')===s,isH=!!sh.closest('[data-halo]'),cg=sh.closest('g[data-entity-id],g[data-compartment-id],g[data-legend-group],g[id]:not([id^="layer-"])'),sid=sh.id||A(sh,'data-entity-id')||(cg&&(A(cg,'data-entity-id')||A(cg,'data-compartment-id')||cg.id))||'';sb.push({tag:tg,id:sid,rect:J(r),fill:fl,stroke:sk,z:Z.get(sh)||0,fop:eff,inRoot:inR,isHalo:isH});if(tg!='path'&&fld(fl)&&w>=12&&h>=12&&w*h/vA<=.18&&inR&&!/pat-bilayer/i.test(fl)&&!sh.closest('[data-halo],[data-membrane]')&&!/^(comp|zone|panel)[-_]/i.test(sid)&&!sh.closest('g[data-entity-id]')&&!sh.closest('g[data-compartment-id],g[data-legend-group]'))nb.push({id:sid,tag:tg,x,y,w,h});});
Q('g[data-entity-id]').forEach(g=>{if(!ok(g)||g.closest('svg')!==s)return;const sid=A(g,'data-entity-id')||g.id||'',kind=A(g,'data-kind')||'entity';const shapes=[...g.querySelectorAll('path,polygon,circle,ellipse,rect')].filter(c=>!c.closest('[data-halo]')&&c.closest('g[data-entity-id]')===g&&ok(c));if(!shapes.length)return;let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;shapes.forEach(c=>{const r=B(c);if(r.width>0||r.height>0){x0=Math.min(x0,r.left);y0=Math.min(y0,r.top);x1=Math.max(x1,r.right);y1=Math.max(y1,r.bottom);}});const uw=x1-x0,uh=y1-y0;if(uw>6&&uh>6&&uw*uh/vA<=.28){const box={id:sid,tag:kind,x:x0,y:y0,w:uw,h:uh};nb.push(box);entRects[sid]={tag:kind,x:x0,y:y0,w:uw,h:uh};if(g.id)entRects[g.id]={tag:kind,x:x0,y:y0,w:uw,h:uh};}});
Q('path,line,polyline').forEach(ed=>{if(!ok(ed)||ed.closest('g[data-legend-group]')||ed.closest('svg')!==s)return;const cs=G(ed),me=A(ed,'marker-end')||cs.markerEnd||'',ms=A(ed,'marker-start')||cs.markerStart||'';if(fld(L(cs.fill))||L(ed.tagName)=='path'&&/[zZ]\s*$/.test(A(ed,'d').trim()))return;const eg_=ed.closest('g[data-edge-id]'),edgeId=A(ed,'data-edge-id')||(eg_&&A(eg_,'data-edge-id'))||'',eid=ed.id||edgeId||'';if(!(me&&me!='none'||ms&&ms!='none'||eid&&/edge|arrow|link/i.test(eid)||edgeId))return;try{const ln=ed.getTotalLength(),m=C(ed);if(!m)return;if(ln<12){if(edgeId){const p0=ed.getPointAtLength(0),p1=ed.getPointAtLength(ln);eg.push({id:eid,edgeId,z:Z.get(ed)||0,len:ln,samples:[[m.a*p0.x+m.c*p0.y+m.e,m.b*p0.x+m.d*p0.y+m.f],[m.a*p1.x+m.c*p1.y+m.e,m.b*p1.x+m.d*p1.y+m.f]],rect:J(B(ed))});}return;}const ps=[];for(let i=0;i<=10;i++){const p=ed.getPointAtLength(ln*i/10);ps.push([m.a*p.x+m.c*p.y+m.e,m.b*p.x+m.d*p.y+m.f]);}eg.push({id:eid,edgeId,z:Z.get(ed)||0,len:ln,samples:ps,rect:J(B(ed))});}catch{}});
Q('[id],[data-entity-id],[data-compartment-id]').forEach(e=>{if(!bad(e)){const{left:x,top:y,width:w,height:h}=B(e),k=e.id||A(e,'data-entity-id')||A(e,'data-compartment-id');if(k&&w+h>0)ir[k]={tag:L(e.tagName),x,y,w,h};const de=A(e,'data-entity-id');if(de&&entRects[de]){ir[de]=entRects[de];if(e.id)ir[e.id]=entRects[de];}}});
return{available:true,viewport:{x:sr.left,y:sr.top,w:sr.width,h:sr.height},textBoxes:tb,shapeBoxes:sb,nodeBoxes:nb,edges:eg,idRects:ir};}"""
def parse_svg_dimensions(svg_text):
 hd=(_rh(r"<svg\b[^>]*>",svg_text,re.I|re.S)or[svg_text[:4096]])[0]
 if m:=_rh(r'\bviewBox\s*=\s*["\']([^"\']+)["\']',hd,re.I):
  try:
   ps=[float(x)for x in re.split(r"[\s,]+",m[1].strip())]
   if len(ps)==4 and ps[2]>0 and ps[3]>0:return ps[2],ps[3]
  except ValueError:pass
 u={"px":1.,"pt":96/72,"in":96.,"cm":96/2.54,"mm":96/25.4}
 g=lambda a,d:max(1.,float(m[1])*u.get((m[2]or"px").lower(),1.)if(m:=_rh(rf'\b{a}\s*=\s*["\']([\d.]+)\s*(px|pt|mm|cm|in)?',hd,re.I))else d)
 return g("width",1280.),g("height",780.)
_dim=lambda p:parse_svg_dimensions(_rd(p))
def _dis(d=()):
 ts=_ev("BIO_SKILL_DISABLE_BACKENDS","").split(",")+(d.split(",")if isinstance(d,_S)else[x for i in d or()for x in _S(i).split(",")])
 return{_AL.get(k,k)for t in ts if(k:=t.strip().lower())}
def _vp(w,h,sc):vw,vh=max(16,min(MAX_VP,_ce(w))),max(16,min(MAX_VP,_ce(h)));return vw,vh,max(.5,round(min(max(.5,float(sc)),MAX_PNG/max(vw,vh),math.sqrt(MAX_PX/(vw*vh))),3))
def _ok(p,k):
 try:
  if(sz:=p.stat().st_size)<64:return F
  with p.open("rb")as f:hd=f.read(8);f.seek(max(0,sz-1024));tl=f.read(1024)
  return hd==b"\x89PNG\r\n\x1a\n"and b"IEND"in tl[-64:]if k=="png"else hd[:5]==b"%PDF-"and b"%%EOF"in tl
 except OSError:return F
def _kill(proc):
 try:_sp.run(["taskkill","/T","/F","/PID",_S(proc.pid)],stdout=_sp.DEVNULL,stderr=_sp.DEVNULL,timeout=10)if _W else os.killpg(os.getpgid(proc.pid),signal.SIGKILL)
 except _X:
  try:proc.kill()
  except _X:pass
 try:proc.wait(timeout=2)
 except _X:pass
def _run(cmd,timeout=DEFAULT_TIMEOUT_S,env=N,cwd=N,watch=N):
 kw=dict(creationflags=_sp.CREATE_NEW_PROCESS_GROUP if _W else 0,start_new_session=not _W,env=env,cwd=cwd)
 if watch:
  op,k=watch;pr=_sp.Popen(cmd,stdout=_sp.DEVNULL,stderr=_sp.DEVNULL,**kw);tm=time.monotonic;t0,ls,st=tm(),-1,0.
  while 1:
   if(rc:=pr.poll())is not N:return(0,"","")if _ok(op,k)else(rc,"",f"EXIT_{rc}")
   if _ok(op,k):
    sz,nw=op.stat().st_size,tm()
    if sz>0 and sz==ls and nw-st>=.35:_kill(pr);return 0,"",""
    if sz!=ls:ls,st=sz,nw
   if tm()-t0>=timeout:ok=_ok(op,k);_kill(pr);return(0,"","")if ok else(-9,"",f"TIMEOUT_{timeout:.1f}s")
   time.sleep(.1)
 pr=_sp.Popen(cmd,stdout=_sp.PIPE,stderr=_sp.PIPE,text=T,encoding=_U,errors="replace",**kw)
 try:o,e=pr.communicate(timeout=timeout);return pr.returncode,o,e
 except _sp.TimeoutExpired:_kill(pr);return -9,"",f"TIMEOUT_{timeout:.1f}s"
@contextlib.contextmanager
def _tmp(pre):
 d=_P(tempfile.mkdtemp(prefix=pre))
 try:yield d
 finally:shutil.rmtree(_S(d),ignore_errors=T)
def _stamp(p):
 if Image is N or not p.exists():return
 try:
  with Image.open(p)as im:
   if im.mode in("RGBA","LA")or"transparency"in im.info:bg=Image.new("RGBA",im.size,(255,)*4);bg.alpha_composite(im.convert("RGBA"));r=bg.convert("RGB")
   else:r=im.convert("RGB")
   r.save(p,"PNG",dpi=(300,300));return[im.width,im.height]
 except _X:return
def _html(t,w,h):
 b=_rs(r"^\s*<\?xml[^>]*\?>\s*","",t.lstrip("\ufeff"))
 return f"<!doctype html><html><head><meta charset='utf-8'><style>@page{{size:{w*.75:.2f}pt {h*.75+.5:.2f}pt;margin:0}}html,body{{margin:0;width:{w}px;height:{h}px;background:#fff;overflow:hidden}}body>svg{{display:block;width:{w}px;height:{h}px}}</style></head><body>{b}</body></html>"
_res=lambda t,be,w,h,vw,vh,sc,pp,dp,ps,dom=N,ok=T:{"rendered":ok,"tier":t,"backend":be,"svg_w":w,"svg_h":h,"vp_w":vw,"vp_h":vh,"scale":sc,"png_path":_S(pp)if pp else N,"pdf_path":_S(dp)if dp else N,"png_size":ps,"pdf_is_vector":bool(dp),"dom":dom}
def find_playwright_browser():
 mp="ms-playwright";bs=[_P.home()/".cache"/mp,_P("/root/.cache")/mp,_P("/")/mp]
 if(ep:=_ev("PLAYWRIGHT_BROWSERS_PATH","").strip())and ep!="0":bs.insert(0,_P(ep))
 if la:=_ev("LOCALAPPDATA","").strip():bs.append(_P(la)/mp)
 ex=".exe"if _W else"";ps=(f"chromium-*/chrome-{'win'if _W else'linux'}*/chrome{ex}",f"chromium_headless_shell-*/chrome-*/*shell*{ex}")
 return next((_S(h)for b in dict.fromkeys(bs)if b.is_dir()for pt in ps for h in sorted(b.glob(pt),reverse=T)if h.is_file()and(_W or os.access(_S(h),os.X_OK))),N)
def find_system_browser():
 cs=[_wh(n)for n in"chromium chromium-browser google-chrome google-chrome-stable msedge".split()]+["/usr/bin/chromium","/usr/bin/google-chrome",*(rf"C:\Program Files{s}"for s in(r" (x86)\Microsoft\Edge\Application\msedge.exe",r"\Microsoft\Edge\Application\msedge.exe",r"\Google\Chrome\Application\chrome.exe"))]
 return next((c for c in cs if c and os.path.isfile(c)),N)or find_playwright_browser()
def _t1_pw(jobs,to):
 from playwright.sync_api import sync_playwright
 tms=int(max(5.,to)*1000);ltms,out=min(35000,tms),{}
 with _tmp("bpw_")as td,sync_playwright()as pw:
  ln=lambda**k:pw.chromium.launch(headless=T,args=[*_CA,"--font-render-hinting=none"],timeout=ltms,**k)
  try:br=ln()
  except _X:
   if not(exe:=find_playwright_browser()or find_system_browser()):raise
   br=ln(executable_path=exe)
  try:
   for i,j in enumerate(jobs):
    jg=j.get
    try:
     st=_rd(j["svg_path"]);w,h=parse_svg_dimensions(st);vw,vh,dpr=_vp(w,h,jg("scale",2.))
     hp=td/f"j{i}.html";hp.write_text(_html(st,vw,vh),_U);pp,dp=_op(jg("png_path")),_op(jg("pdf_path"))
     jtms=int(max(1.5,float(jg("timeout_s",to)))*1000)if jg("optional")else tms
     ctx=br.new_context(viewport={"width":vw,"height":vh},device_scale_factor=dpr)
     try:
      pg=ctx.new_page()
      pg.route("**/*",lambda r:r.continue_()if r.request.url.startswith(("file:","data:","about:"))else r.abort())
      pg.goto(hp.resolve().as_uri(),wait_until="load",timeout=jtms)
      try:pg.evaluate("()=>document.fonts&&document.fonts.ready")
      except _X:pass
      pg.wait_for_timeout(80);dom,ps=pg.evaluate(JS_DOM)if jg("want_dom")else N,N
      if isinstance(dom,dict)and dom.get("available"):dom["texts"]=dom["textBoxes"]
      if pp:
       _mk(pp);pg.screenshot(path=_S(pp),type="png",timeout=jtms)
       if not _ok(pp,"png"):raise _R("bad PNG")
       ps=_stamp(pp)
      if dp:
       _mk(dp);pg.pdf(path=_S(dp),print_background=T,prefer_css_page_size=T,page_ranges="1")
       if not _ok(dp,"pdf"):raise _R("bad PDF")
     finally:ctx.close()
     out[j["key"]]=_res(1,"playwright_chromium",w,h,vw,vh,dpr,pp,dp,ps,dom)
    except _X:
     if not jg("optional"):raise
     out[j["key"]]=_res(1,"playwright_chromium",0.,0.,0,0,0.,N,N,N,N,ok=F)
  finally:br.close()
 return out
def _t2_cli(sp,pp,dp,sc,to):
 if not(exe:=find_system_browser()):raise _R("no browser CLI")
 st=_rd(sp);w,h=parse_svg_dimensions(st);vw,vh,dpr=_vp(w,h,sc);pl=_PLEG.get(exe,"headless"in _P(exe).name.lower())
 with _tmp("bcli_")as td:
  hp=td/"f.html";hp.write_text(_html(st,vw,vh),_U);uri=hp.resolve().as_uri()
  def _ex(k,op,fm,fl):
   nonlocal pl;_mk(op);op.unlink(missing_ok=T);es=[]
   for lg,tl,sf in((pl,to if pl else min(18.,to),"a"),(not pl,to,"b")):
    pf=td/f"p{k}{sf}"
    try:
     rc,_,e=_run([exe,"--headless"if lg else"--headless=new",*_CA,"--no-first-run","--disable-crash-reporter",f"--user-data-dir={pf}","--hide-scrollbars",*(fl if lg else fm),uri],tl,watch=(op,k))
     if rc==0 and _ok(op,k):pl=_PLEG[exe]=lg;return
     es.append(e[:60])
    finally:shutil.rmtree(_S(pf),ignore_errors=T)
   raise _R(f"cli {k}: {'|'.join(es)}")
  ps=N
  if pp:f_=[f"--window-size={vw},{vh}",f"--force-device-scale-factor={dpr:g}",f"--screenshot={pp.resolve()}"];_ex("png",pp,f_,f_);ps=_stamp(pp)
  if dp:pd=f"--print-to-pdf={dp.resolve()}";_ex("pdf",dp,["--no-pdf-header-footer",pd],["--print-to-pdf-no-header",pd])
 return _res(2,f"browser_cli:{_P(exe).name}",w,h,vw,vh,dpr,pp,dp,ps)
def _rx(cmd,op,k,to,env=N,tag="cli"):
 _mk(op);rc,_,e=_run(cmd,to,env)
 if rc!=0 or not _ok(op,k):raise _R(f"{tag} {k}: {e[:90]}")
 return _stamp(op)if k=="png"else N
def _t3_ink(sp,pp,dp,sc,to):
 if not(ik:=_wh("inkscape")):raise _R("no inkscape")
 w,h=_dim(sp);dpi=max(72,min(220 if abs(sc-2.)<.3 else round(96*max(1.,sc)),max(72,int(MAX_FB*96/max(w,h,1.)))))
 with _tmp("bink_")as td:
  for a in"ck":(td/a).mkdir()
  ev={**os.environ,"XDG_CONFIG_HOME":_S(td/"c"),"XDG_CACHE_HOME":_S(td/"k"),"NO_AT_BRIDGE":"1"};ex=lambda*a:[ik,_S(sp),*(f"--export-{x}"for x in a)]
  ps=_rx(ex("type=png",f"dpi={dpi}","background=#ffffff","background-opacity=1.0",f"filename={pp}"),pp,"png",to,ev,"ink")if pp else N
  if dp:_rx(ex("type=pdf",f"filename={dp}"),dp,"pdf",to,ev,"ink")
 return _res(3,"inkscape_cli",w,h,_ce(w),_ce(h),round(dpi/96,3),pp,dp,ps)
def _t4_rsvg(sp,pp,dp,sc,to):
 if not(rs:=_wh("rsvg-convert")):raise _R("no rsvg-convert")
 w,h=_dim(sp);es=_sc(w,h,sc)
 ps=_rx([rs,"-f","png","-b","white","-w"if w>=h else"-h",_S(max(16,min(MAX_FB,round(max(w,h)*es)))),"-o",_S(pp),_S(sp)],pp,"png",to,tag="rsvg")if pp else N
 if dp:_rx([rs,"-f","pdf","-d","96","-p","96","-b","white","-o",_S(dp),_S(sp)],dp,"pdf",to,tag="rsvg")
 return _res(4,"rsvg_convert",w,h,_ce(w),_ce(h),round(es,3),pp,dp,ps)
_CSC="import sys,cairosvg as c;from pathlib import Path;s,o,k,e=sys.argv[1:];r=Path(s).read_bytes();f,w=(c.svg2png,{'scale':float(e)})if k=='png'else(c.svg2pdf,{})\ntry:f(bytestring=r,write_to=o,background_color='white',**w)\nexcept TypeError:f(bytestring=r,write_to=o,**w)"
def _t5_cairo(sp,pp,dp,sc,to):
 w,h=_dim(sp);es,ps=round(_sc(w,h,sc),3),N
 for op,k in((pp,"png"),(dp,"pdf")):
  if op:r=_rx([sys.executable,"-B","-c",_CSC,_S(sp),_S(op),k,_S(es)],op,k,to,tag="cairosvg");ps=r if k=="png"else ps
 return _res(5,"cairosvg",w,h,_ce(w),_ce(h),es,pp,dp,ps)
def render_batch(jobs,timeout_s=DEFAULT_TIMEOUT_S,disable_backends=N,disabled=()):
 if not jobs:return{},[]
 dis,es=_dis(disable_backends)|_dis(disabled),[]
 if not dis&{"all","playwright"}:
  try:return _t1_pw(jobs,timeout_s),es
  except _X as e:es.append(f"T1_playwright: {e}")
 else:es.append("T1_playwright: disabled")
 for i,(nm,fn)in enumerate((("browser_cli",_t2_cli),("inkscape",_t3_ink),("rsvg",_t4_rsvg),("cairosvg",_t5_cairo)),2):
  if dis&{"all",nm}:es.append(f"T{i}_{nm}: disabled");continue
  try:
   res_map={}
   for j in jobs:
    try:res_map[j["key"]]=fn(_P(j["svg_path"]),_op(j.get("png_path")),_op(j.get("pdf_path")),float(j.get("scale",2.)),float(j.get("timeout_s",timeout_s)))
    except _X:
     if not j.get("optional"):raise
     res_map[j["key"]]=_res(i,nm,0.,0.,0,0,0.,N,N,N,N,ok=F)
   return res_map,es
  except _X as e:es.append(f"T{i}_{nm}: {e}")
 return{j["key"]:{**_res(6,"none_honest_partial",*(wh:=_dim(j["svg_path"])if _P(j["svg_path"]).is_file()else(0.,0.)),_ce(wh[0]),_ce(wh[1]),0.,N,N,N,ok=F),"errors":list(es)}for j in jobs},es
def probe_backends():
 def _c(m,i=0):
  try:return bool(importlib.import_module(m)if i else _iu.find_spec(m))
  except _X:return F
 pw,cr,pwe,sb,ik,rs,dis=_c("playwright"),_c("cairosvg",1),find_playwright_browser(),find_system_browser(),_wh("inkscape"),_wh("rsvg-convert"),_dis()
 av=[{"tier":t,"name":n}for t,n,ok in((1,"playwright",pw and bool(pwe or sb)),(2,"browser_cli",bool(sb)),(3,"inkscape",bool(ik)),(4,"rsvg",bool(rs)),(5,"cairosvg",cr))if ok and not dis&{"all",n}]
 return{"playwright_pkg":pw,"playwright_browser":pwe,"browser_cli":sb,"inkscape":ik,"rsvg_convert":rs,"cairosvg":cr,"pil":Image is not N,"pymupdf":fitz is not N,"pdftoppm":_wh("pdftoppm"),"pdffonts":_wh("pdffonts"),"disabled_env":sorted(dis),"available_tiers":av,"best_tier":av[0]["tier"]if av else 6}
def rasterize_pdf_roundtrip(pdf_path,out_png_path,dpi=120):
 pp,op=_P(pdf_path),_P(out_png_path);_mk(op)
 if fitz is not N:
  try:
   with fitz.open(_S(pp))as d:
    if len(d):d[0].get_pixmap(dpi=dpi,alpha=F).save(_S(op));return _ok(op,"png")
  except _X:pass
 return bool((pm:=_wh("pdftoppm"))and _run([pm,"-png","-r",_S(dpi),"-f","1","-l","1","-singlefile",_S(pp),_S(op.with_suffix(""))])[0]==0 and _ok(op,"png"))
def make_compact_preview(src_png,out_png,max_w=1600,max_bytes=450_000):
 sp,dp=_P(src_png),_P(out_png)
 if Image is N or not sp.exists():return
 _mk(dp);rs=getattr(Image,"Resampling",Image).LANCZOS
 with Image.open(sp)as im:
  r=im.convert("RGB");sv=lambda k,mn=1:r.resize((max(mn,int(r.width*k)),max(mn,int(r.height*k))),rs)
  if max(r.size)>max_w:r=sv(max_w/max(r.size))
  r.save(dp,"PNG",optimize=T)
  for f in(.8,.65,.5):
   if dp.stat().st_size<=max_bytes:break
   sv(f,160).save(dp,"PNG",optimize=T)
 return dp
_dq=lambda s:_he(_S(s),T)
_dl=lambda e:e.tag.rsplit("}",1)[-1]if isinstance(e.tag,_S)else""
_ch=lambda e,t:next((c for c in e if _dl(c)==t),N)
_ew=lambda t,fs:sum(fs*(1 if ord(c)>11903 else .56)for c in t)
def _df(v,d=0.):
 try:x=float(v);return x if math.isfinite(x)else d
 except _X:return d
def _dcol(v,d):
 s=(v or"").strip();l=s.lower()
 return"none"if l in("none","transparent")else d if not s or l=="default"else f"#{s}"if re.fullmatch(r"([0-9a-f]{3}){1,2}",l)else s
def _db(inf,tx,ty,xy=N):
 x,y,w,h,k=inf
 if xy:return x+xy[0]*w,y+xy[1]*h
 cx,cy=x+w/2,y+h/2;dx,dy=tx-cx,ty-cy;ux,uy=abs(dx)/max(w/2,1e-3),abs(dy)/max(h/2,1e-3)
 d=_hy(ux,uy)if k=="ellipse"else ux+uy if k=="rhombus"else max(ux,uy)
 return(cx+dx/d,cy+dy/d)if d>1e-6 else(cx,cy)
def _dm(defs,kd,col,fl,st):
 k=(kd or"").strip().lower()
 if not k or k=="none":return
 nk="bar"if k in("dash","bar","erone","ermandone","tee")else next((x for x in("diamond","block","open","oval")if k.startswith(x)),"classic")
 mid=f"dm_{nk}_{'es'[st]}{'hf'[fl]}_{_rs(r'[^0-9A-Za-z]','',col)[:6]or'c'}"
 if mid not in defs:
  c=_dq(col);s=f'fill="{c if fl else"#fff"}" stroke="{c}"'
  w,h,rx,ry,d,ex={"bar":(8,12,4,6,"4,1V11",f'stroke="{c}" stroke-width="2.2" stroke-linecap="round"'),"diamond":(10,9,(9,1)[st],4.5,"0,4.5L5,1 10,4.5 5,8Z",s),"oval":(9,9,(7.5,1.5)[st],4.5,"",s),"open":(9,8,(8,1)[st],4,("1,1L8,4 1,7","8,1L1,4 8,7")[st],f'fill="none" stroke="{c}" stroke-width="1.5"'),"block":(10,8,(8.5,1)[st],4,(".5,1L9,4 .5,7Z","9,1L.5,4 9,7Z")[st],s),"classic":(10,8,(8.5,1)[st],4,(".5,1L9,4 .5,7 2.7,4Z","9,1L.5,4 9,7 6.8,4Z")[st],s)}[nk]
  b=f'<path d="M{d}" {ex}/>'if d else f'<circle cx="4.5" cy="4.5" r="3" {ex}/>'
  defs[mid]=f'<marker id="{mid}" markerUnits="userSpaceOnUse" markerWidth="{w}" markerHeight="{h}" refX="{rx}" refY="{ry}" orient="auto">{b}</marker>'
 return mid
def _dr(v):
 o=[]
 for rl in _rs(r"(?i)<br\s*/?>|</?(?:div|p|li|tr|h[1-6])[^>]*>","\n",_S(v or"")).splitlines():
  b=i=0;rs=[]
  for tk in re.split(r"(<[^>]+>)",rl):
   if tk[:1]=="<"and tk[-1:]==">":t=(tk[1:-1].lower().split()or[""])[0];b+=(t in("b","strong"))-(t in("/b","/strong")and b>0);i+=(t in("i","em"))-(t in("/i","/em")and i>0)
   elif t:=_rs(r"[ \t]+"," ",html.unescape(tk).replace("\xa0"," ")):
    st=(b>0,i>0)
    if rs and rs[-1][1:]==st:rs[-1]=(rs[-1][0]+t,*st)
    else:rs.append((t,*st))
  if rs:
   rs[0],rs[-1]=(rs[0][0].lstrip(),*rs[0][1:]),(rs[-1][0].rstrip(),*rs[-1][1:])
   if rs:=[r for r in rs if r[0]]:o.append(rs)
 return o
def render_drawio_to_svg(drawio_path,out_svg_path,page_index=0):
 sp,op=_P(drawio_path),_P(out_svg_path)
 if not sp.is_file():return
 _mk(op)
 if not page_index and(cli:=_wh("drawio")or _wh("diagrams.net")):
  xv=N if _ev("DISPLAY")else _wh("xvfb-run")
  if _ev("DISPLAY")or xv:
   with _tmp("bdio_")as td:
    ts=td/"o.svg"
    if _run(([xv,"-a",cli]if xv else[cli])+["-x","-f","svg","-o",_S(ts),_S(sp)],15.)[0]==0 and ts.is_file()and ts.stat().st_size>120 and"<svg"in(st:=_rd(ts))and"<text"in st and not _rh(r"<foreignObject|<[f]ilter|paint[-]order|&#[8]203;|\u200b",st,re.I):
     op.write_text(st,_U,newline="\n");return{"ok":T,"svg_path":_S(op),"backend":"drawio_cli",**dict(zip(("width","height"),parse_svg_dimensions(st)))}
 try:
  try:import _svg_edit as _se
  except ImportError:sm=_iu.spec_from_file_location("_svg_edit",_P(__file__).with_name("_svg_edit.py"));_se=_iu.module_from_spec(sm);sm.loader.exec_module(_se)
  if not(ms:=_se.decode_drawio_models(sp)):return
  mr=ms[max(0,min(int(page_index),len(ms)-1))]
 except _X:return
 gr=mr if(r_:=_ch(mr,"root"))is N else r_;cs,od,Z={},[],("0","1")
 for ch in gr:
  ct=_dl(ch)
  if ct in("object","UserObject"):
   if(cl:=_ch(ch,"mxCell"))is N:continue
   val=cl.get("value")or""if ch.get("label")is N else ch.get("label")
  elif ct=="mxCell":cl,val=ch,ch.get("value")or""
  else:continue
  cid=ch.get("id")or cl.get("id")or f"c{len(od)}";ps_=[p.strip()for p in(cl.get("style")or"").split(";")if p.strip()]
  kv={k.strip():v.strip()for p in ps_ if"="in p for k,v in[p.split("=",1)]};tk=[p for p in ps_ if"="not in p]
  ge=_ch(cl,"mxGeometry");gm=[_df(ge.get(k))for k in("x","y","width","height")]if ge is not N else[0.]*4
  pm,wp={},[]
  for gc in()if ge is N else ge:
   gt,ga=_dl(gc),gc.get("as")or""
   if gt=="mxPoint"and ga:pm[ga]=(_df(gc.get("x")),_df(gc.get("y")))
   elif gt=="Array"and ga=="points":wp=[(_df(m.get("x")),_df(m.get("y")))for m in gc if _dl(m)=="mxPoint"]
  sr,tg,pa=cl.get("source")or"",cl.get("target")or"",cl.get("parent")or""
  ie=cl.get("edge")=="1"or bool(sr or tg);iv=not ie and(cl.get("vertex")=="1"or cid not in Z and ge is not N)
  cs[cid]=(cid,val,set(tk),kv,(kv.get("shape")or(tk[0]if tk else"")).lower(),pa,sr,tg,ie,iv,gm,ge is not N and ge.get("relative")=="1",pm.get("sourcePoint"),pm.get("targetPoint"),pm.get("offset",(0.,0.)),wp);od.append(cs[cid])
 rc={}
 def _ar(i,sn=()):
  if i not in rc:
   c=cs[i];p,(x,y,w,h)=c[5],c[10]
   if p in cs and p not in Z and p not in sn and not cs[p][8]:
    px,py,pw,ph=_ar(p,(*sn,i));x,y=(px+x*pw+c[14][0],py+y*ph+c[14][1])if c[11]else(px+x,py+y)
   rc[i]=(x,y,w,h)
  return rc[i]
 ao=lambda p:_ar(p)[:2]if p in cs and p not in Z and not cs[p][8]else(0.,0.)
 elbs,pids={},set()
 for c in od:
  if c[9]and(p:=c[5])in cs:
   if cs[p][8]and c[1].strip():elbs.setdefault(p,c)
   elif not cs[p][8]and p not in Z:pids.add(p)
 vs,rts,xs,ys=[],{},[],[]
 for c in od:
  if c[8]:ox,oy=ao(c[5]);[(xs.append(a+ox),ys.append(b+oy))for a,b in(*(p for p in(c[12],c[13])if p),*c[15])]
  elif c[9]and not(c[5]in cs and cs[c[5]][8]):
   ax,ay,w,h=_ar(c[0])
   if w<=0 and h<=0 and not c[1].strip():continue
   g=c[3].get;kd=next((k for k in("ellipse","rhombus","hexagon","swimlane")if k in c[4]or k in c[2]),"text"if"text"in c[2]and g("fillColor","none")=="none"and g("strokeColor","none")=="none"else"rect")
   rts[c[0]]=(ax,ay,max(1.,w),max(1.,h),kd);vs.append((c,ax,ay,w,h,kd,kd=="swimlane"or g("container")=="1"or"group"in c[2]or c[0]in pids or g("verticalAlign")=="top"and w*h>=25000));xs+=[ax,ax+w];ys+=[ay,ay+h]
 pw_,ph_,pd=_df(mr.get("pageWidth")),_df(mr.get("pageHeight")),24.
 _o=lambda a,s:0 if a and s>0 and min(a)>=0 else math.floor(min(a)-pd)if a else 0
 vx,vy=_o(xs,pw_),_o(ys,ph_)
 vw,vh=max(200,_ce(max(pw_,max(xs)-vx+pd if xs else pw_ or 960))),max(120,_ce(max(ph_,max(ys)-vy+pd if ys else ph_ or 640)))
 uids=set()
 def _sid(i):
  s=_rs(r"[^A-Za-z0-9_.-]+","_",_S(i or"c"));s=s if s[:1].isalpha()else"c_"+s;o,n=s,2
  while o in uids:o=f"{s}_{n}";n+=1
  uids.add(o);return o
 da_=lambda g:f' stroke-dasharray="{_dq(g("dashPattern")or"6,4")}"'if g("dashed")=="1"else""
 rc_=lambda x,y,w,h,ex:f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"{ex}/>'
 def _dt(rl,x,y,w,h,kv,dc="#0F172A",dfs=12.):
  if not rl:return[]
  g=kv.get;fs,fy=max(7.5,_df(g("fontSize"),dfs)),int(_df(g("fontStyle")));lh=fs*1.28
  bi=lambda b,i:(' font-weight="700"'if fy&1 or b else"")+(' font-style="italic"'if fy&2 or i else"")
  fc=_dcol(g("fontColor"),dc);fc,al,va=_dq(dc if fc=="none"else fc),(g("align")or"center").lower(),(g("verticalAlign")or"middle").lower()
  if g("whiteSpace")=="wrap"and w>24 and(mn:=max(1,int(h/lh)))>1:
   mw,wl=max(24.,w-10),[]
   for r in rl:
    pl="".join(z[0]for z in r)
    if len(r)>1 or _ew(pl,fs)<=mw:wl.append(r);continue
    cu=""
    for tk in re.findall(r"[\u2E80-\u9FFF]|\S+\s*",pl):
     if cu and _ew(cu+tk,fs)>mw and len(wl)+1<mn:wl.append([(cu.rstrip(),*r[0][1:])]);cu=tk
     else:cu+=tk
    if cu.strip():wl.append([(cu.strip(),*r[0][1:])])
   rl=wl
  tx,an=(x+5,"start")if al=="left"else(x+w-5,"end")if al=="right"else(x+w/2,"middle")
  y0=y+5+fs*.95 if va=="top"else y+h-5-(len(rl)-1)*lh-fs*.2 if va=="bottom"else y+h/2-(len(rl)-1)*lh/2+fs*.35
  return[f'<text x="{tx:.1f}" y="{y0+li*lh:.1f}" text-anchor="{an}" font-size="{fs:.1f}" fill="{fc}"'+(f'{bi(*rs[0][1:])}>{_he(rs[0][0])}</text>'if len(rs)==1 else f'>{"".join(f"<tspan{bi(b,i)}>{_he(t)}</tspan>"for t,b,i in rs)}</text>')for li,rs in enumerate(rl)]
 ct_,nd_=sorted([v for v in vs if v[6]],key=lambda v:-v[3]*v[4]),[v for v in vs if not v[6]]
 defs,gc,gn,ge_,gl_={},[],[],[],[]
 id_m={}
 for bk,tgt,is_c in((ct_,gc,1),(nd_,gn,0)):
  for c,x,y,w,h,kd,_ in bk:
   kv=c[3];g=kv.get;ig="group"in c[2]and"fillColor"not in kv and"strokeColor"not in kv
   fl,sk=("none","none")if ig or kd=="text"else(_dcol(g("fillColor"),"#FFFFFF"),_dcol(g("strokeColor"),"#334155"))
   sw,da,rn=max(.5,_df(g("strokeWidth"),1.2)),da_(g),g("rounded")=="1";rl=_dr(c[1])
   oa=lambda a,k:f' {a}="{v:.2f}"'if(v:=(z/100 if(z:=_df(g(k),100))>1 else z))<.99 else""
   sa=f' fill="{_dq(fl)}"{oa("fill-opacity","fillOpacity")} stroke="{_dq(sk)}" stroke-width="{sw:.2f}"{da}';cx,cy=x+w/2,y+h/2
   if kd=="swimlane":ss=max(20.,min(h*.45,_df(g("startSize"),26)));ra=f' rx="{min(6.,h*.15):.1f}"'if rn else"";els=[rc_(x,y,w,h,f'{ra} fill="#fff" stroke="{_dq(sk)}" stroke-width="{sw:.2f}"{da}'),rc_(x,y,w,ss,ra+sa),*_dt(rl,x,y,w,ss,{**kv,"fontStyle":g("fontStyle","1")})]
   elif kd=="ellipse":els=[f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{w/2:.1f}" ry="{h/2:.1f}"{sa}/>',*_dt(rl,x,y,w,h,kv)]
   elif kd=="rhombus":els=[f'<polygon points="{cx:.1f},{y:.1f} {x+w:.1f},{cy:.1f} {cx:.1f},{y+h:.1f} {x:.1f},{cy:.1f}"{sa}/>',*_dt(rl,x,y,w,h,kv)]
   elif kd=="hexagon":hx=min(w*.22,h*.45);els=[f'<polygon points="{x+hx:.1f},{y:.1f} {x+w-hx:.1f},{y:.1f} {x+w:.1f},{cy:.1f} {x+w-hx:.1f},{y+h:.1f} {x+hx:.1f},{y+h:.1f} {x:.1f},{cy:.1f}"{sa}/>',*_dt(rl,x,y,w,h,kv)]
   else:els=([rc_(x,y,w,h,(f' rx="{min(8.,h*.25,w*.25):.1f}"'if rn else"")+sa)]if not ig and kd!="text"else[])+_dt(rl,x,y,w,h,kv)
   if els:
    sid=_sid(c[0]);id_m[c[0]]=sid;pt_=" ".join("".join(z[0]for z in r)for r in rl).strip()
    da_a=(f' data-compartment-id="{sid}"'if is_c else f' data-entity-id="{sid}"')+(f' data-label="{_dq(pt_)}"'if pt_ else"")+f' data-source-ref="{_dq(sp.name)}"'
    tgt.append(f'<g id="{sid}"{da_a}{oa("opacity","opacity")}>{"".join(els)}</g>')
 for c in od:
  if not c[8]:continue
  kv=c[3];g=kv.get;ox,oy=ao(c[5]);wp=[(a+ox,b+oy)for a,b in c[15]];si,ti=rts.get(c[6]),rts.get(c[7])
  pt=lambda p:(p[0]+ox,p[1]+oy)if p else N
  ep=lambda a,b,w_,pa,pb,k:_db(a,*rf,(_df(kv[k+"X"]),_df(kv[k+"Y"]))if k+"X"in kv and k+"Y"in kv else N)if a and(rf:=w_ or((b[0]+b[2]/2,b[1]+b[3]/2)if b else pt(pb)))else pt(pa)
  p0,p1=ep(si,ti,wp[0]if wp else N,c[12],c[13],"exit"),ep(ti,si,wp[-1]if wp else N,c[13],c[12],"entry")
  if not(p0 and p1):continue
  ps=[p0,*wp,p1]
  if not wp and"orthogonal"in(g("edgeStyle")or"").lower()and abs(p0[0]-p1[0])>14 and abs(p0[1]-p1[1])>14:
   dx=(ti[0]+ti[2]/2.0)-(si[0]+si[2]/2.0)if(si and ti)else(p1[0]-p0[0])
   dy=(ti[1]+ti[3]/2.0)-(si[1]+si[3]/2.0)if(si and ti)else(p1[1]-p0[1])
   ex_v=_df(kv["exitX"],-1.0)if"exitX"in kv else N
   ey_v=_df(kv["exitY"],-1.0)if"exitY"in kv else N
   nx_v=_df(kv["entryX"],-1.0)if"entryX"in kv else N
   ny_v=_df(kv["entryY"],-1.0)if"entryY"in kv else N
   exit_h=ex_v is not N and(abs(ex_v)<=.05 or abs(ex_v-1.0)<=.05)
   exit_v=ey_v is not N and(abs(ey_v)<=.05 or abs(ey_v-1.0)<=.05)and not exit_h
   entry_h=nx_v is not N and(abs(nx_v)<=.05 or abs(nx_v-1.0)<=.05)
   entry_v=ny_v is not N and(abs(ny_v)<=.05 or abs(ny_v-1.0)<=.05)and not entry_h
   if exit_h and entry_v:
    ps=[p0,(p1[0],p0[1]),p1]
   elif exit_v and entry_h:
    ps=[p0,(p0[0],p1[1]),p1]
   elif exit_h or(not exit_v and(entry_h or abs(dx)>abs(dy))):
    mx_b=(p0[0]+p1[0])/2.0
    ps=[p0,(mx_b,p0[1]),(mx_b,p1[1]),p1]
   else:
    my_b=(p0[1]+p1[1])/2.0
    ps=[p0,(p0[0],my_b),(p1[0],my_b),p1]
  sc=_dcol(g("strokeColor"),"#334155");sc="#334155"if sc=="none"else sc;sw=max(.8,_df(g("strokeWidth"),1.6))
  em,sm=_dm(defs,g("endArrow","classic"),sc,g("endFill","1")!="0",0),_dm(defs,g("startArrow","none"),sc,g("startFill","1")!="0",1)
  for end_i,prev_i,mk_id in((-1,-2,em),(0,1,sm)):
   ax,ay=ps[end_i];bx,by=ps[prev_i]
   seg_len=_hy(ax-bx,ay-by)
   if mk_id and seg_len>10.0:
    pb=5.5 if(len(ps)>2 or not(em and sm)or seg_len>13.0)else seg_len*.4
    ps[end_i]=(ax-(ax-bx)/seg_len*pb,ay-(ay-by)/seg_len*pb)
  ma=(f' marker-end="url(#{em})"'if em else"")+(f' marker-start="url(#{sm})"'if sm else"")
  path_el=f'<path d="M{" L".join(f"{a:.1f},{b:.1f}"for a,b in ps)}" fill="none" stroke="{_dq(sc)}" stroke-width="{sw:.2f}"{da_(g)}{ma}/>'
  lc=elbs.get(c[0]);lr,lkv=(_dr(c[1]),kv)if c[1].strip()else((_dr(lc[1]),{**kv,**lc[3]})if lc else([],kv))
  ea_=(g("endArrow","classic")or"").strip().lower();epol="inhibition"if ea_ in("dash","bar","erone","ermandone","tee")else("binding"if ea_.startswith("diamond")else("catalysis"if ea_.startswith("oval")else("activation"if ea_ and ea_!="none"else"unspecified")))
  esid=_sid(c[0]);el_s=" ".join("".join(z[0]for z in r)for r in lr).strip();sa_=(f' data-src="{_dq(id_m.get(c[6],c[6]))}"'if c[6]else"")+(f' data-dst="{_dq(id_m.get(c[7],c[7]))}"'if c[7]else"")+(f' data-label="{_dq(el_s)}"'if el_s else"")+f' data-source-ref="{_dq(sp.name)}"'
  ge_.append(f'<g id="{esid}" data-edge-id="{esid}" data-polarity="{epol}"{sa_}>{path_el}</g>')
  if lr:
   seg_i=max(range(len(ps)-1),key=lambda j:_hy(ps[j+1][0]-ps[j][0],ps[j+1][1]-ps[j][1]));fs=max(8.5,_df(lkv.get("fontSize"),10.5))
   lw,lh=max(_ew("".join(z[0]for z in ln),fs)for ln in lr)+10,len(lr)*fs*1.28+4;dx_l,dy_l=ps[seg_i+1][0]-ps[seg_i][0],ps[seg_i+1][1]-ps[seg_i][1];mx,my=(ps[seg_i][0]+ps[seg_i+1][0])/2,(ps[seg_i][1]+ps[seg_i+1][1])/2
   bx,by=(mx+8,my-lh/2)if abs(dx_l)<abs(dy_l)*.7 else(mx-lw/2,my-lh-6)
   lbl_id=_sid(f"{esid}_label")
   halo_r=f'<rect data-halo="1" x="{bx:.1f}" y="{by:.1f}" width="{lw:.1f}" height="{lh:.1f}" rx="3" fill="#fff" fill-opacity="0.93"/>'
   gl_.append(f'<g id="{lbl_id}" data-for-edge="{esid}" data-halo="1">{halo_r}{"".join(_dt(lr,bx,by,lw,lh,lkv,sc,10.5))}</g>')
 layers_xml="\n".join(f'<g id="layer-{n}">{"".join(a)}</g>'for n,a in(("compartments",gc),("edges",ge_),("nodes",gn),("edge-labels",gl_))if a)
 meta_xml=f'<metadata id="bio-meta" type="application/json"><![CDATA[{{"source_drawio":"{sp.name}"}}]]></metadata>\n'
 op.write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="{vw}" height="{vh}" viewBox="{vx} {vy} {vw} {vh}" font-family="{_dq(_F)}">\n'+meta_xml+((f'<defs>{"".join(defs.values())}</defs>\n')if defs else"")+f'<rect id="drawio-bg" x="{vx}" y="{vy}" width="{vw}" height="{vh}" fill="#FFFFFF"/>\n'+layers_xml+"\n</svg>\n",_U,newline="\n")
 return{"ok":T,"svg_path":_S(op),"backend":"stdlib_mxgraph","width":float(vw),"height":float(vh),"nodes":len(ct_)+len(nd_),"edges":len(ge_)}
