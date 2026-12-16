# SPDX-License-Identifier: MIT
# Mechanical design: CERN-OHL-P-2.0. Vendor models are for local checks only.
"""B1 sensing head: retained nose, forward optical sleds and rear pressure well."""
import Part
from parts import V,T,R,X,Z,block,cyl,ring,moved,prism
import payload
from .joint import FRONT
from .common import Assembly,HX,rect_bore,screw,vendor
from .air import VALVES,EXHAUST

POSTS=[(x,y) for x in (-124,-94,-46) for y in (-21,21)]
DECK=[(x,y) for x in (-124,-46) for y in (-13,13)]
BAR=(-28,-7.2)
SEAT=29.6
OPTIC_FACE=-159.2
WINDOW=-162.14


def instruments(kit):
    # Reuse the Rev A mask, separate windows, membrane positions and skids.
    # Remove the second objective previously in front of the integrated core.
    keep={'H04','H05','H06','H07','H08','H10','H11','H12','H13','H14',
          'H20','H21','H22','H23','H24','H25','H26',
          'A01','A02','A03','A04','A05','G01','G02','G03',
          'V01','V02','V03','V04','I01','I02','I03','I04'}
    for f in payload.head():
        if f.code not in keep:continue
        s=f.shape;note=f.note
        if f.code=='H23':s=rect_bore(s,[(y,20) for y in (-22.5,22.5)],.66,-162,-156,'x')
        if f.code=='A04':note='水听声窗预留，非 S1n 实物；水听测试用外置对照'
        zone={'cover':'hood','ports':'port','sniff':'air','housing':'headcase'}.get(f.zone,f.zone)
        kit.add(f.code,f.label,f.colour,s,note,f.qty,group='HeadLid' if zone=='hood' else 'Head',zone=zone)
    kit.add('H27','鼻板试制螺钉','alloy',
            [screw((-161.5,y,20),-X,4,1.6,cap=1.5,depth=1.6) for y in (-22.5,22.5)],
            'M1.6×4，头部仍落在缓冲唇后，未定防松',2,zone='mask',source='P16')
    kit.add('I16','Lepton 3.5 · 一体镜头','ir',block(OPTIC_FACE,-152,6.65,19.35,-.4,11.4,.72,'x'),
            '12.7×11.8×7.2 装配外廓，光轴 Y+13，实际入瞳须按机芯版本复核',zone='optics',source='P30 外廓')
    kit.add('I17','32 针插座位','black',block(-152,-150.4,7,19,-.45,11.45,1,'x'),
            '热像机芯转接插座预留，焊盘及高度待样件确认',zone='optics',source='P31 外廓')
    kit.add('V16','可见光一体模组位','blue',block(OPTIC_FACE,-154.2,-18.75,-7.25,-.25,11.25,.8,'x'),
            '按模组头端预留，补光另控。60 mm 排线需复核折弯余量',zone='optics',source='P32 估算')
    kit.add('V17','可见光定距座','ink',ring(8.45,4.3,-154.2,-150.4,-13,5.5,'x'),
            '定距衬环，避让柔性连接',zone='optics')
    kit.add('H31','前置双转接盘','pcb',[cyl(9.18,-150.4,-149.2,y,5.5,'x') for y in (-13,13)],
            'Ø18.36 小板，前移到窗后。紧贴插座，接口详细布线另设',2,zone='optics')
    kit.add('H32','镜筒内挡肩','ink',[ring(9.5,8.15,-149.2,-147.3,y,5.5,'x') for y in (-13,13)],
            '板后压环，镜筒通径 19',2,zone='optics')
    # The bend is a keep-out volume, not a PCB artwork or a routed cable.
    ribbons=[prism([(-149.2,5.2),(-132.8,5.2),(-129,11.4),(-118,11.4),(-118,11.8),
                    (-129.2,11.8),(-133,5.6),(-149.2,5.6)],y-3,y+3,'y') for y in (-13,13)]
    kit.add('H33','双光排线走廊','gold',ribbons,'示意弯折方向及 6 mm 宽空间，连接器实装前再次核查',2,zone='optics')


def pressure(kit,detail):
    if detail:
        raw=vendor('BR_Bar02_R2')
        rigid=Part.makeCompound([q for q in raw.Solids if q.optimalBoundingBox(False).YMin>=-20.01])
    else:
        # 16 is across flats. The supplier's rounded hex reaches R9.
        from math import cos,sin,pi
        pts=[(16/(3**.5)*cos(i*pi/3+pi/6),16/(3**.5)*sin(i*pi/3+pi/6)) for i in range(6)]
        hexagon=prism(pts,0,11,'y').common(cyl(9,-1,12,0,0,'y'))
        rigid=Part.makeCompound([cyl(5,-20,0,0,0,'y'),hexagon,cyl(7,11,12,0,0,'y',.24)])
    x,z=BAR
    kit.add('A16','Bar02 · 入口朝右','titan',moved(rigid,T(V(x,SEAT,z),R())),
            'R2 刚体，不含软引线。装入 Ø10.2，法兰下沉 10.4；须核实交付代次',zone='port',
            source='P35 STEP 刚体' if detail else 'P35 外廓')
    kit.add('A17','压力口内侧螺母位','alloy',ring(8.4,5.12,20,24,x,z,'y',.29),
            'M10×1.5 锁母工具位待核，螺纹简化',zone='port')
    kit.add('A18','压力插口标识环','aqua',ring(12,11.35,40,41,x,z,'y',.15),
            '不遮挡感压面，压平圈随压力件另计',zone='port')


def housing(kit):
    stock=block(-142,-12,-40,40,-36,36,16,'x',2.85)
    dry=block(-144,-18,-36.6,36.6,-32.6,32.6,12.7,'x')
    skin=stock.cut(dry)
    lower=skin.common(block(-150,-10,-45,45,-40,5))
    hood=skin.common(block(-150,-10,-45,45,6.4,40))
    lip=skin.common(block(-150,-10,-45,45,5,6.4))
    for x,y in POSTS:
        a,b=sorted((11*(y/21),38*(y/21)))
        lower=lower.fuse(block(x-3.8,x+3.8,a,b,-2,5,.7,'z'))
        hood=hood.fuse(cyl(3.7,6.4,33,x,y))
        lip=lip.fuse(cyl(3.7,5,6.4,x,y))
    lower=rect_bore(lower.removeSplitter(),POSTS,1.28,-1.2,5.4)
    lower=rect_bore(lower,DECK,.83,-1.25,5.4)
    hood=rect_bore(hood.removeSplitter(),POSTS,1.68,6,37).cut(cyl(3.05,-20,-11,-24,14,'x'))
    lip=rect_bore(lip,POSTS,1.72,4,7)
    lower=rect_bore(lower,FRONT,1.27,-17.55,-11,'x')
    lower=lower.cut([cyl(7.5,-42,42,-114,-6,'y'),cyl(9.8,-42,-30,-81,-7,'y'),
                     cyl(4.69,30,42,EXHAUST,-16,'y')])
    # A recessed land replaces the oversized Ø19.6 hole. Leave a continuous
    # 5.6 mm wall at the M10 port and clearance around the hex corners.
    lower=lower.fuse(block(-40.3,-15.7,24,38,-19.5,4.98,2.25,'y'))
    lower=lower.cut(cyl(11.2,SEAT,42,*BAR,'y')).cut(cyl(5.1,22,42,*BAR,'y'))
    lower=rect_bore(lower,[(x+sg*9.4,sg*22.5) for sg,x in VALVES],1.1,-38,-31)
    kit.add('H40','传感下舱 · 后置压力井','graphite',lower.removeSplitter(),
            '长 130；屏蔽缆与气路分层。侧孔带承力台阶，后壁 6 mm，阀座另设底孔')
    kit.add('H41','长舱防护盖','safety',hood,'六根台阶压柱；拆盖需先拔跨轴线束',group='HeadLid',zone='hood')
    kit.add('H42','舱盖分型垫','rubber',lip,'名义压后 1.4；压柱处另留密封垫片',source='P41')
    kit.add('H43','舱盖长紧固件','titan',[screw((x,y,36),Z,36,3,cap=2.72,depth=1.72) for x,y in POSTS],
            '6×M3 长螺钉，36 mm 有效长度；配套牙口及热嵌件须试装',6,group='HeadLid',zone='hood')
    kit.add('H44','后舱防滑补片','rubber',[block(-35,-17,y-4,y+4,-40.8,-36,2,'y',.6) for y in (-15.7,15.7)],
            '补齐加长段的滑靴',2)


def deck(kit):
    board=block(-128,-25,-16.5,16.5,7,8.6,2.8,'z')
    board=rect_bore(board,DECK+[(-69.5,y) for y in (-7.6,7.6)],1.15,6,10)
    kit.add('E11','双层控制托板','pcb',board,'支撑泵夹和图像板，板上接口及电路为预留')
    kit.add('E12','主板隔柱','alloy',[ring(1.83,1.08,5,7,x,y) for x,y in DECK],
            '4×2 mm 层间隔柱',4)
    kit.add('E13','主板安装螺钉','steel',[screw((x,y,8.6),Z,8) for x,y in DECK],
            '4×M2×8，顶部压紧层板',4)
    pi=[(x,y) for x in (-113.5,-55.5) for y in (-11.5,11.5)]
    kit.add('E14','图像板支脚','gold',[ring(1.94,1.05,8.6,13,x,y) for x,y in pi],
            '图像板布置空间，实装按交付板修订',4)
    kit.add('E15','Zero 2 W 台架位置','pcb',rect_bore(block(-117,-52,-15,15,13,14.4,2,'z'),pi,1.32,12,15),
            '65×30 参考载板；接口与电源需另行接线',source='P37 外廓')
    kit.add('E16','图像处理与接口区','ink',[block(-100,-81,-9,8,14.4,18.3,1.6,'z'),
             block(-112,-106,-14,10,14.4,18.3,.6,'z'),block(-76,-57,7,14,14.4,18.3,.75,'z')],
            '板上器件分区示意，非原厂 CAD',3)
    kit.add('E17','姿态与漏水节点位','titan',block(-39,-28,-10,10,8.6,12,.8,'*'),
            'IMU 及探头侧输入调理；引线接到低舱漏水片',source='P36 外廓')


def sensing_head(detail=False):
    h=Assembly('Head','headcase')
    instruments(h);housing(h);pressure(h,detail)
    top=Assembly('Electronics','board');deck(top)
    return h.at(V(HX,0,0))+top.at(V(HX,0,0))
