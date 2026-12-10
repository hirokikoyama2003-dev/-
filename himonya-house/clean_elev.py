import sys,re,math
sys.path.insert(0,'/tmp/claude-0/s/556794429897/scratchpad/tools')
from clean_plan2 import mat,ap,pts,ns
from lxml import etree
src,dst=sys.argv[1],sys.argv[2]; x0,y0,x1,y1=map(float,sys.argv[3].split(','))
t=etree.parse(src); r=t.getroot()
for g in list(r.iter(ns+'g')):
    if g.get('id','').startswith('glyph'): g.getparent().remove(g)
for u in list(r.iter(ns+'use')): u.getparent().remove(u)
M=3
for p in list(r.iter(ns+'path')):
    par=p.getparent()
    if par.tag==ns+'clipPath': continue
    st=p.get('stroke') or 'none'; fill=p.get('fill') or 'none'; sw=float(p.get('stroke-width') or 0)
    P=[ap(mat(p.get('transform')),*q) for q in pts(p.get('d',''))]
    ins=[x0-M<=x<=x1+M and y0-M<=y<=y1+M for x,y in P]
    if not P or not all(ins): par.remove(p); continue
    if st!='none':
        black=st.startswith('rgb(0%, 0%, 0%')
        is_line=re.fullmatch(r'\s*M[^MLCZ]*L[^MLCZ]*',p.get('d',''))
        if st.startswith('rgb(100%, 0%'): par.remove(p); continue
        if is_line:
            a,b=P[0],P[-1]; ln=math.hypot(b[0]-a[0],b[1]-a[1])
            axis=abs(a[0]-b[0])<0.05 or abs(a[1]-b[1])<0.05
            if ln<4.5: par.remove(p); continue
            if not axis and not (black and sw>=0.45): par.remove(p); continue
        if sw<0.3 and black: par.remove(p); continue
        p.set('stroke','#2f2b26'); p.set('stroke-width',str({0.32:0.45,0.48:0.7,0.5:0.5,0.64:0.9,0.8:1.2}.get(round(sw,2),0.6)))
    else:
        if fill.startswith('rgb(0%, 0%, 0%'): p.set('fill','#2f2b26')
        else: par.remove(p)
# remove dashed/dash-dot axis lines
groups={}
for p in list(r.iter(ns+'path')):
    d=p.get('d','')
    if not re.fullmatch(r'\s*M[^MLCZ]*L[^MLCZ]*',d): continue
    P=[ap(mat(p.get('transform')),*q) for q in pts(d)]
    a,b=P[0],P[-1]
    if abs(a[0]-b[0])<0.05: key=('v',round(a[0]*2)/2); lo,hi=sorted((a[1],b[1]))
    elif abs(a[1]-b[1])<0.05: key=('h',round(a[1]*2)/2); lo,hi=sorted((a[0],b[0]))
    else: continue
    groups.setdefault(key,[]).append((lo,hi,p))
for key,L in groups.items():
    L.sort(key=lambda t:t[0])
    gaps=sum(1 for (l1,h1,_),(l2,h2,_) in zip(L,L[1:]) if 0.8<l2-h1<12)
    span=L[-1][1]-L[0][0]; full=(x1-x0) if key[0]=='h' else (y1-y0)
    if len(L)>=3 and gaps>=2 and span>0.6*full:
        for lo,hi,p in L:
            if hi-lo<36 and p.getparent() is not None: p.getparent().remove(p)
m=4
r.set('viewBox',f'{x0-m} {y0-m} {x1-x0+2*m} {y1-y0+2*m}'); r.set('width',str((x1-x0+2*m)*3)); r.set('height',str((y1-y0+2*m)*3))
t.write(dst)
