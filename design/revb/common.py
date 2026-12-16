# SPDX-License-Identifier: MIT
# S1 original mechanical design: CERN-OHL-P-2.0. Vendor models are local only.
"""Shared datums, part metadata and geometric primitives for the B1 test unit."""
from pathlib import Path
from functools import lru_cache
from dataclasses import dataclass, replace
from math import pi, sin, cos, radians, tan, acos

import FreeCAD  # noqa: F401 - register the embedded application's base types
import Part
from parts import O,Y,Z,V,R,T,cyl,moved,socket

ROOT=Path(__file__).resolve().parents[2]
WORK=ROOT/'.build'/'revb'
OUT=ROOT/'RevB'
LOCAL=ROOT/'dist'/'S1-RevB'
VENDOR=ROOT/'dist'/'S1-选型'/'原厂STEP'
HX=-28.                 # retained front optics use the Rev A head datum
NOSE=164-HX
AXLE=60.                # all three gear axes are parallel to Y
WZ=-27.
PITCH_MAX=28.
MOD=.5
TEETH=(18,28,26)
EXTRA=.05               # radial centre-distance addition per pair
IDLER=WZ+MOD*sum(TEETH[1:])/2+EXTRA
DRIVER=IDLER+MOD*sum(TEETH[:2])/2+EXTRA
PIVOTS={'Head':O,'Pinion':V(AXLE,0,DRIVER),'Idler':V(AXLE,0,IDLER),'Wheels':V(AXLE,0,WZ)}
MOTION={'Pinion':-TEETH[2]/TEETH[0],'Idler':TEETH[2]/TEETH[1],'Wheels':-1.}


def pose(group, pitch=0., wheel=0., lift=0.):
    if group in MOTION:
        return T(O,R(Y,MOTION[group]*wheel),PIVOTS[group])
    if group in ('Head','HeadLid','Electronics'):
        rot=R(Y,pitch)
        factor={'Head':0,'HeadLid':1,'Electronics':.47}[group]
        return T(rot.multVec(Z*(lift*factor)),rot)
    if group=='WheelLid':return T(Z*lift,R())
    return T()


@dataclass(frozen=True)
class Piece:
    code:str
    label:str
    colour:str
    shape:Part.Shape
    group:str
    zone:str
    note:str
    qty:int=1
    source:str=''


class Assembly(list):
    def __init__(self,group,zone):
        super().__init__();self.group=group;self.zone=zone

    def add(self,code,label,colour,shape,note,qty=1,*,group=None,zone=None,source=''):
        if isinstance(shape,(list,tuple)):shape=Part.makeCompound(shape)
        if shape.isNull() or not shape.Solids or not shape.isValid() or shape.Volume<=0:
            raise ValueError(f'Invalid solid {code} / {label}')
        self.append(Piece(code,label,colour,shape,group or self.group,zone or self.zone,note,qty,source))
        return shape

    def at(self,pos):
        return [replace(p,shape=moved(p.shape,T(pos,R()))) for p in self]


@lru_cache(None)
def vendor(name):
    s=Part.read(str(VENDOR/(name+'.step')))
    if s.isNull() or not s.Solids or not s.isValid():raise ValueError(name)
    return s


def polar(radius,start,count):
    return [(radius*cos(radians(start+360*i/count)),radius*sin(radians(start+360*i/count)))
            for i in range(count)]


def screw(at,normal,length,diam=2,cap=None,depth=None,core=None):
    """Normal points towards the head. Simplified thread at core diameter."""
    r=cap or .875*diam
    h=depth or .64*diam
    rod=core or diam*.76
    a=socket(0,0,0,r,h).fuse(cyl(rod/2,-length,0))
    return moved(a,T(V(*at),R(Z,normal)))


def bolt_ring(coords,y,direction,length,diam=2,**kw):
    return [screw((x,y,z),direction,length,diam,**kw) for x,z in coords]


def rect_bore(s,coords,rad,a,b,ax='z'):
    return s.cut([cyl(rad,a,b,x,y,ax) for x,y in coords])


def elbow(points,bend,outer,inside):
    """Hollow constant-section tube, circular centreline bends tangent to both legs."""
    pts=[V(*v) for v in points]
    travel=[(b-a).normalize() for a,b in zip(pts,pts[1:])]
    bends=[bend]*(len(pts)-2) if isinstance(bend,(int,float)) else bend
    if min(bends)<=outer:raise ValueError('Bend radius smaller than section')
    edges=[];last=pts[0]
    for i,r in enumerate(bends):
        u,v=travel[i:i+2];p=pts[i+1];angle=acos(max(-1,min(1,u.dot(v))))
        inset=r*tan(angle/2)
        a,b=p-u*inset,p+v*inset
        center=a+(v-u*u.dot(v)).normalize()*r
        mid=center+((a+b)*.5-center).normalize()*r
        if (a-last).dot(u)<1e-5:raise ValueError(f'Overlapping bends at {p}')
        edges.extend([Part.makeLine(last,a),Part.Arc(a,mid,b).toShape()]);last=b
    if (pts[-1]-last).dot(travel[-1])<1e-5:raise ValueError('Short last leg')
    edges.append(Part.makeLine(last,pts[-1]));path=Part.Wire(edges)
    def swept(r):return path.makePipeShell([Part.Wire(Part.makeCircle(r,pts[0],travel[0]))],True,False)
    tube=swept(outer).cut(swept(inside))
    assert abs(tube.Volume-pi*(outer**2-inside**2)*path.Length)<.002
    return tube,path.Length
