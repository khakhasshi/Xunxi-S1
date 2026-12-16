# SPDX-License-Identifier: MIT
# Mechanical design: CERN-OHL-P-2.0.
"""Three parallel shafts. Analytic involute, 20° full-depth, unmodified addenda.

Straight root extensions are a layout tool. A gear supplier must specify its
generated fillet, fit, finish and inspection tolerances before production.
"""
from math import pi,cos,sin,tan,atan,radians,sqrt
from functools import lru_cache
import Part
from parts import V,Z,T,R,moved,block,cyl
from .common import MOD,TEETH,AXLE,DRIVER,IDLER,WZ

ALPHA=radians(20)
THIN=.025                        # circular tooth-thickness reduction, each wheel
FACE=(6.1,10.1)                  # axial faces in the chassis Y datum
AXES=(DRIVER,IDLER,WZ)
PHASES=(-90.,90.+180./TEETH[1],90.)


@lru_cache(None)
def outline(n):
    r=MOD*n/2
    rb,ra,rf=r*cos(ALPHA),r+MOD,r-1.25*MOD
    root_theta=(pi/(2*n)-THIN/(2*r))+(tan(ALPHA)-ALPHA)
    rollmax=sqrt((ra/rb)**2-1)
    tip_theta=root_theta-(rollmax-atan(rollmax))
    def p(rr,a):return V(rr*cos(a),rr*sin(a),0)
    def arc(rr,a,b):return Part.Arc(p(rr,a),p(rr,(a+b)/2),p(rr,b)).toShape()
    edges=[]
    for j in range(n):
        center=j*2*pi/n
        def flank(sign):
            pts=[]
            for k in range(13):
                t=rollmax*k/12
                pts.append(p(rb*sqrt(1+t*t),center+sign*(root_theta-(t-atan(t)))))
            curve=Part.BSplineCurve();curve.interpolate(pts if sign<0 else pts[::-1])
            return curve.toShape()
        lo,hi=center-root_theta,center+root_theta
        edges.extend([Part.makeLine(p(rf,lo),p(rb,lo)),flank(-1),
                      arc(ra,center-tip_theta,center+tip_theta),flank(1),
                      Part.makeLine(p(rb,hi),p(rf,hi)),arc(rf,hi,lo+2*pi/n)])
    return Part.Wire(edges)


def gear(i):
    n,z,angle=TEETH[i],AXES[i],PHASES[i]
    part=Part.Face(outline(n)).extrude(Z*(FACE[1]-FACE[0]))
    rot=R(V(1,0,0),90)*R(Z,angle)
    part=moved(part,T(V(AXLE,FACE[1],z),rot))
    if i==0:
        part=part.fuse(cyl(2.85,10.1,11.2,AXLE,z,'y'))
        hole=cyl(1.535,5,12,AXLE,z,'y').common(block(AXLE-3,AXLE+3,4,13,z-1.035,z+2))
        return part.cut(hole)
    if i==1:
        return part.cut(cyl(1.525,5,12,AXLE,z,'y'))
    part=part.fuse(cyl(4,0.5,6.1,AXLE,z,'y'))
    return part.cut(cyl(2.02,0,11,AXLE,z,'y')).cut(cyl(.61,z-5,z+5,AXLE,3.3))


def mesh_metrics(i):
    from math import acos,degrees
    r1,r2=[v*MOD/2 for v in TEETH[i:i+2]]
    center=AXES[i]-AXES[i+1]
    beta=acos((r1+r2)*cos(ALPHA)/center)
    path=sum(sqrt((r+MOD)**2-(r*cos(ALPHA))**2) for r in (r1,r2))-center*sin(beta)
    return {'center_mm':round(center,4),'operating_pressure_deg':round(degrees(beta),3),
            'contact_ratio':round(path/(pi*MOD*cos(ALPHA)),4),
            'tip_root_mm':round(center-r1-r2+MOD*.25,4),
            'backlash_mm':round(2*THIN+2*(center-r1-r2)*tan(ALPHA),4)}
