# SPDX-License-Identifier: MIT
# Mechanical design: CERN-OHL-P-2.0 (see NOTICE.md).
"""B-rep building blocks for S1. All profiles and hardware are drawn here.

Each entry is a rigid, individually selectable FreeCAD feature. Repeated
fasteners, symmetric tyres, etc. are grouped by material and function.
"""
from dataclasses import dataclass, replace
from functools import lru_cache
from math import pi, sin, cos, sqrt

import FreeCAD as App
import Part

from spec import LAND, N, PALETTE, PATTERN, PITCH, DRIVES

V, R, T = App.Vector, App.Rotation, App.Placement
O, X, Y, Z = V(), V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)


@dataclass(frozen=True)
class Item:
    code: str
    label: str
    colour: str
    shape: Part.Shape
    note: str
    zone: str
    qty: int = 1


class Kit(list):
    def add(self, code, label, colour, shape, note, zone, qty=1):
        assert colour in PALETTE and not any(t.code == code for t in self)
        if isinstance(shape, (list, tuple)):
            shape = Part.makeCompound(shape)
        if not shape.Solids or not shape.isValid() or shape.Volume <= 0:
            raise ValueError(f'Invalid part: {code} {label}')
        self.append(Item(code, label, colour, shape, note, zone, qty))

    def at(self, pos=O, rot=None):
        t = T(pos, rot or R())
        return [replace(item, shape=moved(item.shape, t)) for item in self]


def moved(s, t):
    c = s.copy()
    c.Placement = t * c.Placement
    return c


def flip(s):
    return moved(s, T(O, R(X, 180)))


def pair(s):
    return [s, flip(s)]


def fillet(s, rad, edges=None):
    return s.makeFillet(rad, edges if edges is not None else s.Edges) if rad else s


def block(x0, x1, y0, y1, z0, z1, rad=0, ax='x', rim=0):
    """Rounded section with optional small edge return. Axis is the extrusion."""
    s = Part.makeBox(x1-x0, y1-y0, z1-z0, V(x0, y0, z0))
    if rad and ax == '*':
        return fillet(s, rad)
    u = 'xyz'.index(ax)
    axis = [X, Y, Z][u]
    if rad:
        s = fillet(s, rad, [e for e in s.Edges if abs(e.tangentAt(0).dot(axis)) > .99])
    if rim:
        s = fillet(s, rim, [e for e in s.Edges if abs(e.tangentAt(0).dot(axis)) < .01])
    return s


def cyl(radius, a, b, u=0, v=0, ax='z', rim=0):
    """Z: u=x v=y.  Y: u=x v=z.  X: u=y v=z."""
    base, axis = {'z': (V(u, v, a), Z), 'y': (V(u, a, v), Y), 'x': (V(a, u, v), X)}[ax]
    return fillet(Part.makeCylinder(radius, b-a, base, axis), rim)


def ring(outer, inner, a, b, u=0, v=0, ax='z', rim=0):
    return cyl(outer, a, b, u, v, ax, rim).cut(cyl(inner, a-1, b+1, u, v, ax))


def prism(points, a, b, ax='z'):
    f, norm = {'z': (lambda u,v: V(u, v, a), Z), 'x': (lambda u,v: V(a, u, v), X),
               'y': (lambda u,v: V(u, a, v), Y)}[ax]
    p = [f(*t) for t in points]
    return Part.Face(Part.makePolygon(p + [p[0]])).extrude(norm * (b-a))


def roundrect(x, width, height, r, z=0):
    """Four tangent arcs, four tangent lines. Constant edge count for lofts."""
    w, h, q = width/2, height/2, sqrt(.5)*r
    def p(y, v): return V(x, y, v+z)
    a,b,c,d,e,f,g,k = [p(*t) for t in ((-w+r,h), (w-r,h), (w,h-r), (w,r-h),
                                       (w-r,-h), (r-w,-h), (-w,r-h), (-w,h-r))]
    def arc(a,m,b): return Part.Arc(a, m, b).toShape()
    return Part.Wire([Part.makeLine(a,b), arc(b,p(w-r+q,h-r+q),c),
        Part.makeLine(c,d), arc(d,p(w-r+q,r-h-q),e), Part.makeLine(e,f),
        arc(f,p(r-w-q,r-h-q),g), Part.makeLine(g,k), arc(k,p(r-w-q,h-r+q),a)])


def loft(rows, ruled=False):
    return Part.makeLoft([roundrect(*row) for row in rows], True, ruled, False, 3)


def socket(x, y, z, radius=2.15, thick=1.30):
    s = cyl(radius, z, z+thick, x, y, rim=.14)
    h = [(x+radius*.51*cos(i*pi/3), y+radius*.51*sin(i*pi/3)) for i in range(6)]
    return s.cut(prism(h, z+thick*.42, z+thick+.4))


def chevron(x, half_width, travel, thick, z0, z1, y=0):
    p = [(x,y),(x+travel,y+half_width),(x+travel+thick,y+half_width),
         (x+thick,y),(x+travel+thick,y-half_width),(x+travel,y-half_width)]
    return prism(p, z0, z1)


def d_cheek(radius, z0, z1, toward, lip):
    """D-shaped ear, arc concentric to joint. 'toward' points to the bulkhead."""
    a,b,c,d = V(toward,-radius,z0),V(0,-radius,z0),V(0,radius,z0),V(toward,radius,z0)
    mid = V(radius if toward < 0 else -radius,0,z0)
    wire = Part.Wire([Part.makeLine(a,b),Part.Arc(b,mid,c).toShape(),
                      Part.makeLine(c,d),Part.makeLine(d,a)])
    s = Part.Face(wire).extrude(Z*(z1-z0))
    return fillet(s,lip,[e for e in s.Edges if abs(e.tangentAt(0).z)<.01
                         and abs(e.CenterOfMass.x-toward)>.01])


@lru_cache(None)
def fork():
    """Forward member owns the fork, output spindle and both end covers."""
    kit = Kit()
    bolt_xy = [(18.85*cos(pi/4+k*pi/2), 18.85*sin(pi/4+k*pi/2)) for k in range(4)]
    cheek = d_cheek(29,21.8,33.0,-LAND,1.35)
    cheek = cheek.cut([cyl(14,21,34), *[cyl(1.18,26,34,x,y) for x,y in bolt_xy]])
    # A lightening pocket between the centre bush and the rear mating face.
    cheek = cheek.cut(block(-33,-18,-17,17,24.4,30.4,2.7,'x'))
    kit.add('J01','双耳承力叉','graphite',pair(cheek),'纤维增强 PA · 夹持输出轴，双侧减重腔','fork',2)
    kit.add('J02','输出衬套','alloy',pair(ring(13.95,8.01,21.85,32.98)),
            '双端花键衬套包络 · 键齿省略','core',2)
    kit.add('J03','中空扭矩轴','steel',ring(7.99,4,-33,33,rim=.25),
            'OD 15.98 / ID 8 · 限角软线通道，键齿与引线弯头待定','core')
    cap = ring(24,12.15,33,35.45,rim=.65)
    cap = cap.cut([cyl(1.3,32.8,36,x,y) for x,y in bolt_xy])
    kit.add('J04','环形检修压盖','titan',pair(cap),'两侧可卸压盖 · 四点压紧','cap',2)
    kit.add('J05','防撞止口环','safety',pair(ring(26.3,24.1,33,34.9,rim=.46)),
            'TPU · 着色示位 / 轴盖边缘缓冲','cap',2)
    kit.add('J06','轴心盲盖','ink',pair(cyl(12.1,33,35.94,rim=.5)),
            '灌封检修塞 · 轴端封闭','cap',2)
    kit.add('J07','轴心对位环','aqua',pair(ring(9.65,8.22,35.94,36.18,rim=.09)),
            '非发光对位标记','cap',2)
    kit.add('J08','轴向刻线','chalk',pair(block(-5.7,3.8,-.86,.86,35.94,36.17,.72,'z')),
            '方向基线','cap',2)
    screws = [socket(x,y,35.45,2.17,1.25) for x,y in bolt_xy]
    kit.add('J09','压盖内六角螺钉','steel',screws+[flip(b) for b in screws],
            'M2.5 位置示意 · 仅建头部','cap',8)
    return kit


@lru_cache(None)
def drum():
    """Aft member owns actuator stator, drum and rotating sealing rings."""
    kit = Kit()
    s = d_cheek(29.7,-21.2,21.2,LAND,1.50).cut(cyl(23.2,-22,22))
    s = s.cut(cyl(4.0,21,33,0,0,'x'))
    kit.add('D01','旋转筒 · 舌座','ink',s,'Ø46.4 执行器孔 · Ø8 后出线','drum')
    kit.add('D02','空心减速执行器','alloy',ring(23.05,8.08,-18.3,12.4,rim=.4),
            '定制无刷电机＋减速器占位 · 与编码环共 Ø46.1 × 36.6','core')
    kit.add('D03','磁编码及制动环','gold',ring(23.05,8.08,12.4,18.3,rim=.35),
            '绝对角反馈 · 概念包络','core')
    kit.add('D04','轴端密封盒','rubber',pair(ring(23.15,8.03,18.3,21.2,rim=.25)),
            '轴封＋薄壁轴承界面 · 预压待样件确定','core',2)
    kit.add('D05','端面挡砂唇','tread',pair(ring(27.95,24.6,21.2,21.72,rim=.19)),
            'TPU 非接触挡砂环 · 轴向余隙 0.08；独立轴封承水','drum',2)
    # Narrow wear strips sit on the exposed, straight portions of the tongue.
    rails = [block(3,29,y0,y1,k-1.2,k+1.2,1.1,'y',.28)
             for y0,y1 in ((-30.95,-29.7),(29.7,30.95)) for k in (-11,-4,3,10)]
    kit.add('D06','舌侧耐磨筋','tread',rails,'聚氨酯包胶 · 两侧各四道','drum',8)
    return kit


def wheel_set(kit, at):
    z = -31.5
    kit.add('W01','贯穿轮轴','steel',cyl(1.98,-29,29,at,z,'y',.2),
            'Ø3.96 × 58 · 可拆轮组，轴端固持待定','wheel')
    hubs, tyres, bezels = [], [], []
    for sign in (-1, 1):
        y = 19*sign
        hubs.append(ring(7.18,2.02,y-5.35,y+5.35,at,z,'y',.36))
        for lo,hi in [(-5.45,-.42),(.42,5.45)]:
            tyres.append(ring(11.5,7.2,y+lo,y+hi,at,z,'y',.62))
        for yy in (y-5.72,y+5.35):
            bezels.append(ring(6.24,4,yy,yy+.37,at,z,'y',.1))
    kit.add('W02','被动轮芯','alloy',hubs,'自润滑衬套 · 左右独立','wheel',2)
    kit.add('W03','分体被动胎','rubber',tyres,'硅橡胶 Ø23 · 每轮双胎，纵向滚动、侧向抗滑','wheel',4)
    kit.add('W04','轮侧防尘圈','orange',bezels,'轮芯两端挡尘','wheel',4)


def drive_set(kit,m):
    """A serviceable T-drive occupying a dry well between two wet wheel arches.

    The motor, right-angle reduction and output seal carriers are packaging
    solids. The Ø4 through axle and both tyres are modelled on their true axes.
    """
    z=-27
    gearbox=block(m-7.8,m+7.8,-12.9,12.9,-34.55,-19.45,2,'y',.65)
    gearbox=gearbox.cut(cyl(2.02,-14,14,m,z,'y'))
    kit.add('K02','直角减速输出盒','titan',gearbox,
            '双端出轴 · 15.6 × 25.8 × 15.1 布置空间，齿轮和键槽省略','wheel')
    kit.add('K03','轮驱立式电机','alloy',cyl(6.5,-19.45,4.5,m,0,rim=.42),
            'Ø13 立式微型减速电机占位 · 与横向输出盒配套选型','wheel')
    kit.add('K04','轮驱测速环','orange',cyl(6.45,4.5,7.7,m,0,rim=.33),
            '转速反馈 · 侧摆时应随动并限制扭矩','wheel')
    kit.add('K05','贯通驱动轴','steel',cyl(1.98,-32.2,32.2,m,z,'y',.18),
            'Ø3.96 · 左右同轴联动，端部固持与传扭平面待定','wheel')
    kit.add('K06','主动轴密封衬套','gold',
            [ring(4.06,2.01,a,b,m,z,'y',.15) for a,b in
             ((-32.35,-28.55),(-15.45,-13.25),(13.25,15.45),(28.55,32.35))],
            '内侧轴封、外侧支承 · 干湿分界，唇口预压与耐沙待定','wheel',4)
    hubs,tyres,flanges=[],[],[]
    for y in (-22,22):
        hubs.append(ring(9.56,2.0,y-5.4,y+5.4,m,z,'y',.4))
        for lo,hi,phase in [(-5.45,-.46,pi/24),(.46,5.45,-pi/24)]:
            s=ring(16,9.58,y+lo,y+hi,m,z,'y',.74)
            grooves=[cyl(.96,y+lo-1,y+hi+1,m+16.28*cos(t+phase),z+16.28*sin(t+phase),'y')
                     for t in (k*pi/6 for k in range(12))]
            tyres.append(s.cut(grooves))
        for edge in (y-5.83,y+5.4):
            plate=ring(8.36,3.42,edge,edge+.43,m,z,'y',.14)
            flanges.append(plate.cut([cyl(1,edge-1,edge+1,m+5.8*cos(a),z+5.8*sin(a),'y')
                                      for a in (0,2*pi/3,4*pi/3)]))
    kit.add('K07','主动轮芯','graphite',hubs,'低速牵引 · 共用横向扭矩轴','wheel',2)
    kit.add('K08','主动轮双胎','tread',tyres,'软质胎面 Ø32 · 与被动轮同一接地面','wheel',4)
    kit.add('K09','主动轮挡片','orange',flanges,'辨识环及侧面防尘','wheel',4)
    kit.add('K10','双路控制板','pcb',
            [block(m-13,m+13,y-9,y+9,-4.95,-3.35,1.6,'z') for y in (-18,18)],
            '左右分板 · 避让中央竖置轮驱，一路关节一路轮驱','inside',2)
    kit.add('K11','双路驱动器','ink',
            [block(m-9,m+9,y-6,y+6,-3.35,3.6,.8,'*') for y in (-18,18)],
            '转速反馈与堵转限流 · 电机功率级占位','inside',2)


@lru_cache(None)
def body(powered=False):
    kit = Kit()
    l, r, m = LAND, PITCH-LAND, PITCH/2
    blank = block(l,r,-37.5,37.5,-36,36,14,'x',2.8)
    cavity = block(l+3,r-3,-34.35,34.35,-7.1 if powered else -16.3,32.8,10.8,'x',1.1)
    base = blank.cut(cavity)
    bolt_xy = [(m+i*13.25,j*18.25) for i in [-1,1] for j in [-1,1]]
    lower = base.common(Part.makeBox(PITCH,100,48.5,V(0,-50,-40)))
    lower = lower.cut(cyl(4.0,l-1,l+5,0,0,'x'))
    if powered:
        pockets=[block(m-17.25,m+17.25,y-6.5,y+6.5,-41,-9.75,3,'y') for y in (-22,22)]
        well=block(m-8.3,m+8.3,-13.2,13.2,-34.55,0,1.45,'y')
        lower=lower.cut(pockets).cut(well).cut(cyl(4.1,-32.4,32.4,m,-27,'y'))
        kit.add('K01','轮驱腹腔 · 独立干井','graphite',lower,
                'GF-PA12 · 两侧开式轮窝，中间干式传动井，内侧隔壁厚 2.3 mm','shell')
    else:
        pockets=[block(m-12.75,m+12.75,y-6.5,y+6.5,-40,-18.7,2,'y') for y in (-19,19)]
        lower=lower.cut(pockets).cut(cyl(2.02,-31,31,m,-31.5,'y'))
        kit.add('B01','腹腔 · 轮窝隔舱','graphite',lower,
                'GF-PA12 · 湿式轮窝与干腔之间保留实体隔壁','shell')
    upper = base.common(Part.makeBox(PITCH,100,40,V(0,-50,9.7)))
    upper = upper.cut([cyl(1.1,31,38,x,y) for x,y in bolt_xy])
    kit.add('B02','圆肩背甲','safety',upper,'抗冲击复材 · 主壳名义壁厚约 3.2 mm','top')
    gasket = base.common(Part.makeBox(PITCH,100,1.2,V(0,-50,8.5)))
    kit.add('B03','水平分舱垫','rubber',gasket,'连续硅胶垫 · 原始厚度 1.2，压缩槽待定','shell')
    kit.add('B04','背甲紧固件','titan',[socket(x,y,36,2.03,1.22) for x,y in bolt_xy],
            '四点压盖布置 · 仅建螺钉头','top',4)
    kit.add('B05','背脊护片','ink',block(m-10,m+10,-20,20,36,38.2,4.2,'z',.82),
            '可更换耐磨背鳞','top')
    kit.add('B06','前向反光箭羽','chalk',chevron(m-7.4,14,5.6,3.7,38.2,39),
            '白色反光 TPU · 尖端指向探头','top')
    kit.add('K12' if powered else 'B07','次级箭羽','aqua' if powered else 'orange',chevron(m-.8,14,5.6,2.65,38.2,39),
            '触觉方向标识','top')
    skids, tread = [], []
    for sign in (-1,1):
        a,b = sorted([37.5*sign,40.8*sign])
        skids.append(block(m-16.3,m+16.3,a,b,-12.5,5.9,5,'y',1.05))
        a,b = sorted([40.8*sign,42*sign])
        for x in (m-11.8,m-5.5,m+.8,m+7.1):
            tread.append(fillet(prism([(x,-9.7),(x+3.2,-9.7),(x+5.5,3.2),(x+2.3,3.2)],a,b,'y'),.42))
    kit.add('B08','侧向摩擦垫','rubber',skids,'可更换侧向缓冲垫 · 限制石缝磕碰','shell',2)
    kit.add('K13' if powered else 'B09','斜向防滑肋','safety' if powered else 'titan',tread,
            '橙色标识主动轮节' if powered else '包胶耐磨斜肋 · 最大外宽 84 mm','shell',8)
    kit.add('B10','腹鳞滑靴','tread',[chevron(m+o,10.8,3.8,4.5,-39,-36) for o in (-14,-4.5,5)],
            '硬质 TPU · 轮面比滑靴低 4 mm，越脊时保护舱底','shell',3)
    if powered:
        drive_set(kit,m)
    else:
        kit.add('B11','驱动与总线板','pcb',block(l+5,r-5,-26,26,-12,-10.4,2.2,'z'),
                '关节节点 · CAN-FD / 电流与温度监测板占位','inside')
        kit.add('B12','驱动功率级','ink',
                [block(m-10,m+10,cy-6,cy+6,-10.4,-3,.8,'*') for cy in (-11,11)],
                '额定电流及散热界面待选型','inside',2)
        wheel_set(kit,m)
    kit.add('B13','闭孔浮材','foam',block(l+4.5,r-4.5,-29,29,10.5,30,5.2,'x',1),
            '上置闭孔泡沫 · 分舱进水时保留部分排水体积','inside')
    # A separate, removable water trim kit; it clears both ends of each joint.
    outer = block(l+.6,r-.6,-56,56,6,58,15,'x',4.5)
    inner = block(l-1,r+1,-39,39,-20,40,13,'x')
    saddle = outer.cut(inner)
    kit.add('F01','水用 · 浮力鞍','signal',saddle,
            '可卸闭孔发泡鞍 · 装配后另校吃水、纵倾与回正力矩','float')
    pads = [block(x-2.25,x+2.25,-13,13,36,40,1,'z') for x in (m-13.4,m+13.4)]
    kit.add('F02','水用 · 鞍脚','rubber',pads,'柔性贴合面 · 锁扣与预压待细化','float',2)
    kit.add('F03','水用 · 背部标识','ink',
            [chevron(m+u,30,9,5,58,59) for u in (-12,-2)],'水面识别箭羽','float',2)
    return kit


def oriented(kit, pivot, axis):
    return kit.at(V(pivot,0,0), R(X,-90 if axis == 'P' else 0))


@lru_cache(None)
def module(kind):
    """Shared geometry keyed by the pair of adjacent hinge directions."""
    if kind == 'H':
        from payload import head
        return list(head()) + oriented(fork(),0,PATTERN[0])
    if kind == 'T':
        from payload import tail
        return oriented(drum(),0,PATTERN[-1]) + list(tail())
    return oriented(drum(),0,kind[0]) + list(body(kind.endswith('+'))) + oriented(fork(),PITCH,kind[1])


def key(i):
    return 'H' if i == 0 else 'T' if i == N else PATTERN[i-1:i+1]+('+' if i in DRIVES else '')
