# SPDX-License-Identifier: MIT
# Mechanical design: CERN-OHL-P-2.0.
"""Constant-length *routing envelope*. One free leg takes up arc-length change.

No cable is bent into the WHJ03 through-hole. This shows space and stroke for a
sliding loop on the dry bench, not a pressure-tight electrical feedthrough.
"""
from math import atan2,degrees,radians,sqrt,sin,cos
import Part
from parts import V,T,R,X,Z,O,moved,cyl,prism
from .common import Assembly

TRACK=26.
RETURN=12.
RADIUS=1.70
SIDE=-24.55
BORE_Z=14.
UP=BORE_Z+RETURN
FOOT=sqrt((TRACK+RETURN)**2-UP**2)
BETA=degrees(atan2(UP,FOOT))
SPAN=180-2*BETA
START=16.


def torus_pose():
    return T(V(0,SIDE,0),R(X,90)*R(Z,BETA))


def slider_pose():
    return T(V(-32,SIDE,BORE_Z),R(Z,-X))


def middle(angle):
    return moved(Part.makeTorus(TRACK,RADIUS,O,Z,-180,180,SPAN-angle),torus_pose())


def sliding(angle):
    return moved(cyl(RADIUS,0,START+TRACK*radians(angle)),slider_pose())


def side_bend(sign):
    start=V(sign*FOOT,SIDE,BORE_Z)
    center=V(sign*FOOT,SIDE,UP)
    def point(a):return center+V(-sign*RETURN*sin(a),0,-RETURN*cos(a))
    span=radians(SPAN*.5)
    end=point(span)
    base=V(-32 if sign<0 else 37,SIDE,BORE_Z)
    path=Part.Wire([Part.makeLine(base,start),Part.Arc(start,point(span/2),end).toShape()])
    return path.makePipeShell([Part.Wire(Part.makeCircle(RADIUS,base,X*(-sign)))],True,False)


def route(angle=0.):
    k=Assembly('Joint','cable')
    info='Ø3.4 信号束空间。仅几何路径；非选定线缆，不穿过 Ø4 轴心孔'
    k.add('J41','活动端导弯 · R12','aqua',side_bend(-1),info,group='Head')
    k.add('J42','定端导弯 · R12','aqua',side_bend(1),info)
    k.add('J43','跨轴弧段 · R26','aqua',middle(angle),info)
    k.add('J44','头内自由滑移段','aqua',sliding(angle),'台架允许自由端滑移；连接器及密封套须另作动弯试验',group='Head')
    k.add('J45','执行器后出线保留段','orange',cyl(1.95,0,39,25.5,0,'x'),
          'WHJ 接插件后方至轮舱；只占用直出空间，实际插头及尾部折弯待样件复核')
    k.add('J46','固定零位指针','signal',prism([(24.98,0),(29,-2.9),(32,-2.9),(32,2.9),(29,2.9)],-34.5,-31,'y'),
          '与动臂刻度对齐，大致指示角度，台架测角另用量具',zone='hinge')
    return k
