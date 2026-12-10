import sys,re,math,json
from lxml import etree
ns='{http://www.w3.org/2000/svg}'
def mat(tr):
    if not tr: return (1,0,0,1,0,0)
    m=re.match(r'matrix\(([^)]*)\)',tr)
    return tuple(float(v) for v in re.split(r'[ ,]+',m.group(1).strip()))
def ap(m,x,y):
    a,b,c,d,e,f=m; return (a*x+c*y+e, b*x+d*y+f)
def pts(d):
    nums=[float(v) for v in re.findall(r'-?\d+\.?\d*(?:e-?\d+)?',d)]
    return list(zip(nums[0::2],nums[1::2]))
ZONES=[(484,264,620,305),(505,372,612,415)]
def process(src,dst,bbox,margin=4,keep_outside=False):
    t=etree.parse(src); r=t.getroot()
    for g in list(r.iter(ns+'g')):
        if g.get('id','').startswith('glyph'): g.getparent().remove(g)
    for u in list(r.iter(ns+'use')): u.getparent().remove(u)
    x0,y0,x1,y1=bbox
    def inside(p,m=margin): return x0-m<=p[0]<=x1+m and y0-m<=p[1]<=y1+m
    items=[]
    for p in list(r.iter(ns+'path')):
        par=p.getparent()
        if par.tag==ns+'clipPath': continue
        st=p.get('stroke'); fill=p.get('fill'); sw=p.get('stroke-width')
        black_s= st and st.startswith('rgb(0%, 0%, 0%')
        black_f= fill and fill.startswith('rgb(0%, 0%, 0%')
        stroked = st and st!='none'
        if (stroked and not black_s) or (not stroked and not black_f) or p.get('stroke-dasharray'):
            par.remove(p); continue
        m=mat(p.get('transform')); d=p.get('d','')
        P=[ap(m,*q) for q in pts(d)]
        if not P: par.remove(p); continue
        items.append((p,P,stroked,float(sw or 0),d))
    lines=[]  # removed infinite lines
    keep=[]
    for p,P,stroked,sw,d in items:
        ins=[inside(q) for q in P]
        if not any(ins): p.getparent().remove(p); continue
        is_line = stroked and re.fullmatch(r'\s*M[^MLCZ]*L[^MLCZ]*',d) is not None
        if is_line and sw<0.4 and not all(ins):
            (ax,ay),(bx,by)=P[0],P[-1]
            lines.append(((ax,ay),(bx,by))); p.getparent().remove(p); continue
        keep.append((p,P,stroked,sw,d,is_line))
    def collinear(a,b,L):
        (px,py),(qx,qy)=L; dx,dy=qx-px,qy-py; n=math.hypot(dx,dy)
        if n==0: return False
        for (x,y) in (a,b):
            if abs((x-px)*dy-(y-py)*dx)/n>0.3: return False
        return True
    removed=0
    groups={}
    for idx,(p,P,stroked,sw,d,is_line) in enumerate(keep):
        if is_line and sw<0.4:
            a,b=P[0],P[-1]
            if abs(a[0]-b[0])<0.05: key=('v',round(a[0]*4)/4)
            elif abs(a[1]-b[1])<0.05: key=('h',round(a[1]*4)/4)
            else: continue
            groups.setdefault(key,[]).append(idx)
    dashed=set()
    for key,ids in groups.items():
        if len(ids)<3: continue
        segs=[]
        for i in ids:
            P=keep[i][1]; a,b=P[0],P[-1]
            lo,hi=(min(a[1],b[1]),max(a[1],b[1])) if key[0]=='v' else (min(a[0],b[0]),max(a[0],b[0]))
            segs.append((lo,hi,i))
        segs.sort()
        # count gaps between consecutive segments
        gaps=sum(1 for (l1,h1,_),(l2,h2,_) in zip(segs,segs[1:]) if 0.4< l2-h1 <8)
        lens=[h-l for l,h,_ in segs]
        if gaps>=2 and sorted(lens)[len(lens)//2]<25:
            for l,h,i in segs:
                if h-l<25: dashed.add(i)
    # wall lines (0.48) as infinite axis lines for 'near wall' test
    wl=[]
    for (p,P,stroked,sw,d,is_line) in keep:
        if is_line and abs(sw-0.48)<0.01:
            a,b=P[0],P[-1]
            if abs(a[0]-b[0])<0.05: wl.append(('v',a[0],min(a[1],b[1]),max(a[1],b[1])))
            elif abs(a[1]-b[1])<0.05: wl.append(('h',a[1],min(a[0],b[0]),max(a[0],b[0])))
    def near_wall(a,b):
        if abs(a[0]-b[0])<0.05:
            x=a[0]; lo,hi=min(a[1],b[1]),max(a[1],b[1])
            return any(o=='v' and abs(c-x)<=4.2 and l-30<=hi and h+30>=lo for o,c,l,h in wl)
        if abs(a[1]-b[1])<0.05:
            y=a[1]; lo,hi=min(a[0],b[0]),max(a[0],b[0])
            return any(o=='h' and abs(c-y)<=4.2 and l-30<=hi and h+30>=lo for o,c,l,h in wl)
        return False
    zones=ZONES
    def in_zone(P):
        return any(all(zx0<=x<=zx1 and zy0<=y<=zy1 for x,y in P) for zx0,zy0,zx1,zy1 in zones)
    for idx,(p,P,stroked,sw,d,is_line) in enumerate(keep):
        if is_line and sw<0.4 and idx not in dashed and not in_zone(P):
            a,b=P[0],P[-1]
            if not near_wall(a,b):
                p.getparent().remove(p); removed+=1; continue
        if is_line and not in_zone(P):
            a,b=P[0],P[-1]
            if abs(a[0]-b[0])>0.05 and abs(a[1]-b[1])>0.05:
                p.getparent().remove(p); removed+=1; continue
        if (not is_line) and stroked and not in_zone(P):
            xs=[q[0] for q in P]; ys=[q[1] for q in P]
            closed = d.strip().endswith('Z') or math.hypot(P[0][0]-P[-1][0],P[0][1]-P[-1][1])<0.5
            if closed and max(xs)-min(xs)<12 and max(ys)-min(ys)<12:
                p.getparent().remove(p); removed+=1; continue
        if idx in dashed:
            p.getparent().remove(p); removed+=1; continue
        if is_line and sw<0.4:
            a,b=P[0],P[-1]; ln=math.hypot(b[0]-a[0],b[1]-a[1])
            if any(collinear(a,b,L) for L in lines) or ln<2.6:
                p.getparent().remove(p); removed+=1; continue
        if stroked:
            p.set('stroke','#2f2b26'); p.set('stroke-width',str({0.64:0.9,0.48:1.25,0.32:0.55,0.16:0.38}.get(round(sw,2),0.4)))
        else: p.set('fill','#2f2b26')
    m=6
    r.set('viewBox',f'{x0-m} {y0-m} {x1-x0+2*m} {y1-y0+2*m}')
    r.set('width',str((x1-x0+2*m)*3)); r.set('height',str((y1-y0+2*m)*3))
    t.write(dst)
    return removed
def wall_bbox(src):
    r=etree.parse(src).getroot(); X=[];Y=[]
    for p in r.iter(ns+'path'):
        if p.get('stroke-width')=='0.48' and (p.get('stroke') or '').startswith('rgb(0%, 0%, 0%'):
            for q in pts(p.get('d','')):
                x,y=ap(mat(p.get('transform')),*q)
                if 270<=x<=830 and 210<=y<=490: X.append(x);Y.append(y)
    return min(X),min(Y),max(X),max(Y)
if __name__=='__main__':
    srcs=sys.argv[1:]
    bbs=[wall_bbox(s) for s in srcs]; print(bbs)
    bb=(min(b[0] for b in bbs),min(b[1] for b in bbs),max(b[2] for b in bbs),max(b[3] for b in bbs))
    print('union',bb)
    for s in srcs:
        print(s,process(s,s.replace('.svg','_clean.svg'),bb))
