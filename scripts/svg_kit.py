import html,io,json,math,os,re,tempfile
os.environ["MPLBACKEND"]="Agg";S,R=re.sub,re.search
FONT_SANS="Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', 'Noto Sans CJK SC', 'Source Han Sans SC', 'WenQuanYi Micro Hei', 'WenQuanYi Zen Hei', 'Noto Sans SC', 'Microsoft YaHei', sans-serif"
FONT_MONO="Consolas,monospace"
_RB="2166AC 4393C3 92C5DE D1E5F0 F7F7F7 FDDBC7 F4A582 D6604D B2182B".split()
_p=lambda s:{k:"#"+v for k,v in(x.split(":")for x in s.split())}
PALETTE={"compartments":_p("extracellular:F8FAFC cytosol:F4F7FA nucleus:F1F3FA mito:FAF2F2 membrane:FDF6E3"),"nodes":_p("protein:DCEBFA enzyme:D8F0EA receptor:E8E2F8 tf:FBE5D6 metabolite:E0F2FE"),"edges":_p("activation:1E293B inhibition:B91C1C catalysis:0F766E binding:3730A3 translocation:0369A1 cleavage:B45309")}
def _rgb(c):
 s=str(c).lstrip("#");s=s[0]*2+s[1]*2+s[2]*2 if len(s)==3 else s
 try:assert len(s)==6;v=int(s,16);return v>>16,v>>8&255,v&255
 except:return 241,245,249
_lm=lambda c:sum(w*(v/3294.6 if v<11 else((v/255+.055)/1.055)**2.4)for w,v in zip((.2126,.7152,.0722),_rgb(c)))
contrast_ratio=lambda f,b:round((max(a:=_lm(f),c:=_lm(b))+.05)/(min(a,c)+.05),4)
text_on=lambda b:"#FFFFFF"if _lm(b)<=.27 else"#0F172A"
esc=lambda s:html.escape(str(s))
def rdbu_r(v,vlim=3.5):
 try:x=float("x"if type(v)is bool else str(v).replace("−","-"));s=(max(-1,min(1,x/(abs(vlim)or 1)))+1)*4;i=min(7,int(s));assert math.isfinite(x);return"#%02X%02X%02X"%tuple(round(a+(b-a)*(s-i))for a,b in zip(_rgb(_RB[i]),_rgb(_RB[i+1])))
 except:return"url(#pat-na-hatch)"
def defs_bundle(vlim=None,bilayer_h=20,extra=""):
 t=max(10,bilayer_h);r=round(min(3.4,t*.15),1);p=round(max(6.8,r*3),1);c,h,y,d=p/2,t/2,r+.6,r*.4
 q="".join(f"M{c+s*d:.1f},{a:.1f}Q{c},{a/2+b/2:.1f} {c+s*d:.1f},{b:.1f}"for a,b in((y+r,h-.5),(t-y-r,h+.5))for s in(-1,1))
 L=lambda d,k:f'<path d="{d}" fill="#{k}"/>';K=lambda d,k,w:f'<path d="{d}" fill="none" stroke="#{k}" stroke-width="{w}"/>'
 bi=f'<rect width="{p}" height="{t}" fill="#FDF6E3"/>{K(q,"D97706",.8)}'+"".join(f'<circle cx="{c}" cy="{z:.1f}" r="{r}" fill="#F59E0B" stroke="#B45309"/>'for z in(y,t-y))
 P=lambda i,b,g=0,e=p,j=t:f'<pattern id="pat-{i}" width="{e}" height="{j}" patternUnits="userSpaceOnUse" patternTransform="rotate({g})">{b}</pattern>'
 M=lambda i,b,x=5,e=10,j=10:f'<marker id="mk-{i}" markerWidth="{e}" markerHeight="{j}" refX="{x}" refY="{j/2:g}" markerUnits="userSpaceOnUse" orient="auto">{b}</marker>'
 ms="".join(M(i,L("M0,1 9,4 0,7 2,4Z",k),8.5,10,8)for i,k in(("act","1E293B"),("conv","0F766E"),("trans","0369A1")))+M("inh",K("M3,1V11","B91C1C",2.4),3,6,12)+M("cat",'<circle cx="5" cy="5" r="3.4" fill="#FFF" stroke="#0F766E" stroke-width="1.8"/>')+M("rev-s",L("M9,8 1,6H9Z","0F766E"),1.5)+M("rev-e",L("M1,2 9,4H1Z","0F766E"),8.5)+M("bind",'<circle cx="5" cy="5" r="3.2" fill="#3730A3"/>')+M("rec",K("M1,1 8,5 1,9","6D28D9",1.9),7.5)+M("cleave",K("M5,1V11M2,9 8,3","B45309",2),5,10,12)
 return"<defs>"+ms+P("bilayer-h",bi)+P("bilayer-v",bi,90)+P("na-hatch",'<rect width="8" height="8" fill="#F1F5F9"/><line y2="8" stroke="#CBD5E1" stroke-width="2.4"/>',45,8,8)+'<linearGradient id="grad-rdbu">'+"".join(f'<stop offset="{i/8:g}" stop-color="#{k}"/>'for i,k in enumerate(_RB))+f"</linearGradient>{extra}</defs>"
def fmt_chem(s,fs=11.):
 B,E,t=r"(?<!\w)",r"(?![\w+-])",str(s or"").replace("+/-","±").replace(" -> "," → ")
 for a,b in((r"(?<![A-Za-z_])u(M|g|L|mol)\b","µ\\1"),(r"\^(\d*[+-]|[A-Za-z\d]+)",r"^{\1}"),(B+r"(O|NH|NO|SO|PO|HCO)([234])(\d?[+-])"+E,r"\1_{\2}^{\3}"),(B+r"(?:H2O2?|CO2|O2|N2|H2S?|NH3|CoQ10H2|FADH2|IP3|PIP[23]|[IELG]C50|[EL]D50)"+E,lambda m:S(r"\d+",r"_{\g<0>}",m[0])),(B+r"([A-Z][a-z]?)([2-6][+-])"+E,r"\1^{\2}"),(B+r"([A-Z][A-Za-z\d]{0,9})([+-]{1,2})(?=$|[\s/,;:)\]}])",r"\1^{\2}"),(B+r"P_([a-z][A-Za-z\d]{1,7})\b",lambda m:m[0]if m[1]in"val value adj min max id ref".split()else f"P_{{{m[1]}}}")):t=S(a,b,t)
 sf,o,r=max(8.8,round(fs*.78,1)),0,[]
 for k in re.split(r"([_^]\{[^}]+\})",t):
  if k:q=k[:2]in("^{","_{");g=-fs*.26 if q and k[0]=="^"else fs*.19 if q else 0;z=round(g-o,1);o=g;a=(f' font-size="{sf:g}"'if q else"")+(f' dy="{z:g}"'if z else"");c=esc(k[2:-1]if q else k);r+=[f"<tspan{a}>{c}</tspan>"if a else c]
 return"".join(r)
def embed_mpl(fig,x,y,w,h,prefix="mpl",lang="en"):
 os.environ.setdefault("MPLCONFIGDIR",tempfile.gettempdir()+"/mpl");import matplotlib as mpl
 for t in fig.findobj(mpl.text.Text):
  if"\n"in t.get_text():t.set_linespacing(max(t._linespacing,1.48))
 p="m_"+S(r"\W","_",prefix)+"_";b=io.BytesIO();f=[i.strip(" '")for i in FONT_SANS.split(",")]
 with mpl.rc_context({"svg.fonttype":"none","axes.unicode_minus":False,"font.sans-serif":f[4:]+f[:4]if"zh"in lang else f}):fig.savefig(b,format="svg",bbox_inches="tight")
 m=R(r"<svg([^>]*)>(.*)</svg>",b.getvalue().decode(),18);vb=R(r'viewBox="([^"]+)"',m[1])[1];n=m[2];im={i:p+i for i in re.findall(r'\bid="([^"]+)"',n)}
 n=S(r'(\bid="|\b(?:xlink:)?href="#|url\([\'"]?#)([^)"\']+)',lambda g:g[1]+im.get(g[2],g[2]),n)
 n=S(r"<style[^>]*>(.*?)</style>",lambda g:"<style>"+S(r"([^{}]+)(\{[^}]*\})",lambda r:r[0]if"@"in r[1]else",".join(f"#{p}r "+S(r"#([\w-]+)",lambda c:"#"+im.get(c[1],c[1]),i.strip())for i in r[1].split(","))+r[2],g[1])+"</style>",n,flags=18)
 return f'<svg id="{p}r" xmlns:xlink="http://www.w3.org/1999/xlink" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" viewBox="{vb}">{n}</svg>'
_D="case_id title subtitle lang default_source_ref quant_label quant_vlim source_refs".split()
def wrap_svg(w,h,body,defs=None,meta=None,**kw):
 a="".join(f' {"data-"if k in _D else""}{k.replace("_","-")}="{esc(";".join(v)if type(v)in(list,tuple)else v)}"'for k,v in kw.items()if v not in(None,""))
 m=f'\n<metadata id="bio-meta" type="application/json"><![CDATA[{json.dumps(meta,ensure_ascii=False).replace("]]>","]]]]><![CDATA[>")}]]></metadata>'if meta else""
 return f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}" height="{h:g}" viewBox="0 0 {w:g} {h:g}"{a}>{m}\n{defs or""}\n{body}\n</svg>\n'.replace("\r","")
