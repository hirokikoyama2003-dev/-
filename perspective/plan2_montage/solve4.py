import numpy as np, json
from PIL import Image, ImageDraw
from scipy.optimize import least_squares
W,Hh=2336,1752
def inter(p1,p2,p3,p4):
    A=np.array([[p2[0]-p1[0],-(p4[0]-p3[0])],[p2[1]-p1[1],-(p4[1]-p3[1])]]); b=np.array([p3[0]-p1[0],p3[1]-p1[1]])
    t=np.linalg.solve(A,b)[0]; return np.array(p1)+t*(np.array(p2)-np.array(p1))
VN=inter((450,1030),(1600,1640),(1640,1005),(2000,1015))
VE=inter((820,1062),(1630,1012),(1785,1205),(2005,1018))
VU=inter((785,0),(732,1100),(1785,1205),(1825,1540))
print('VN',VN.round(0),'VE',VE.round(0),'VU',VU.round(0))
# orthocenter
def ortho(A,B,C):
    # solve (P-A).(B-C)=0, (P-B).(A-C)=0
    M=np.array([B-C,A-C]); b=np.array([A@(B-C),B@(A-C)]); return np.linalg.solve(M,b)
pp=ortho(VN,VE,VU); f=np.sqrt(-(VN-pp)@(VE-pp)); print('pp',pp.round(0),'f',round(f,1))
def cdir(v): d=np.array([v[0]-pp[0],-(v[1]-pp[1]),f]); return d/np.linalg.norm(d)
dN,dE,dU=cdir(VN),cdir(VE),cdir(VU)
if dU[1]<0: dU=-dU
# camera->world: columns are world axes expressed in camera coords; orthonormalize via SVD
Mw=np.stack([dE,dN,dU],axis=1)   # cam coords of world X(E),Y(N),Z(up)
U,S,Vt=np.linalg.svd(Mw); Rcw=U@Vt   # world->camera rotation (cam = Rcw @ world)
print('orth err',np.round(Mw-Rcw,3).max())
def proj(C,P):
    pc=Rcw@(np.array(P)-C); return pp[0]+f*pc[0]/pc[2], pp[1]-f*pc[1]/pc[2]
def bp(C,u,v,z):
    dc=np.array([u-pp[0],-(v-pp[1]),f]); dw=Rcw.T@dc; t=(z-C[2])/dw[2]; return C+t*dw
known=[((1825,1540),(0.25,0.0,0.0)),((800,1128),(0.0,7.07,0.0))]
def res(C):
    r=[]
    for (u,v),P in known: q=bp(C,u,v,P[2]); r+=[q[0]-P[0],q[1]-P[1]]
    return r
s=least_squares(res,[-2,-1,1.4]); C=s.x; print('cam',C.round(2),'res',np.round(s.fun,3))
fwd=Rcw.T@np.array([0,0,1]); print('look az',round(np.degrees(np.arctan2(fwd[0],fwd[1])),1),'pitch',round(np.degrees(np.arcsin(fwd[2])),1))
for nm,pts,z in [('curb',[(450,1030),(830,1225),(1200,1415),(1600,1640)],0),('east',[(1640,1005),(2000,1015)],0),('northfence',[(820,1062),(1630,1012)],0),('pole',[(732,1130)],0)]:
    print(nm,[bp(C,u,v,z).round(2)[:2].tolist() for u,v in pts])
# wall top height from near top pixel: vertical line above (0.25,0)
for h in (0.4,0.6,0.8,1.0): print('wall h',h,np.round(proj(C,(0.25,0,h)),0))
json.dump({'pp':pp.tolist(),'f':f,'R':Rcw.tolist(),'C':C.tolist()},open('cam4.json','w'))
im=Image.open('site.jpg').convert('RGB'); d=ImageDraw.Draw(im)
def line(a,b,c,w=4,n=40):
    d.line([proj(C,np.array(a)+(np.array(b)-np.array(a))*t/n) for t in range(n+1)],fill=c,width=w)
SD,SW=19.44,7.07
for a,b in [((0,0,0),(SD,0,0)),((SD,0,0),(SD,SW,0)),((SD,SW,0),(0,SW,0)),((0,SW,0),(0,0,0))]: line(a,b,(255,0,0))
for z in (0,5.2):
    for a,b in [((0.5,0.5,z),(18.94,0.5,z)),((18.94,0.5,z),(18.94,6.57,z)),((18.94,6.57,z),(0.5,6.57,z)),((0.5,6.57,z),(0.5,0.5,z))]: line(a,b,(255,255,0),3)
for x,y in [(0.5,0.5),(18.94,0.5),(0.5,6.57),(18.94,6.57)]: line((x,y,0),(x,y,6.5),(255,255,0),3)
for k in range(0,20,2): line((k,0,0),(k,SW,0),(0,255,255),1)
im.save('overlay.jpg')
