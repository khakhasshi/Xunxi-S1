# SPDX-License-Identifier: MIT
# Mechanical interface design: CERN-OHL-P-2.0. Local STEP files excluded.
"""H00 low deck. All coordinates here precede the common HX translation.

Two independent 2/2 valve manifolds, a folded four-port train and a side
exhaust. The valve spool, gas cell and pump chamber are bought-in internals.
"""
from math import pi
import Part
from parts import V,T,R,X,Y,Z,block,cyl,ring,moved
from .common import Assembly,HX,vendor,elbow,screw

VZ=-17.3335
PORT_HALF=1.3335
PA,PB=VZ+PORT_HALF,VZ-PORT_HALF
VALVES=((-1,-106),(1,-66))
PUMP_DATUM=V(-54.7,0,-3.25)
EXHAUST=-47
LINES={
    'G50':('入口阀 → 气室', [(-106,-22,-27),(-86,-22,-27),(-86,5,-27),(-86,5,-16),(-95.5,5,-16)], [7,4.5,4.5]),
    'G51':('气室 → 抽气口', [(-95.5,-5,-16),(-88,-5,-16),(-77,-3,-16),(-66.1,-3,-16)], 9),
    'G52':('泵出气 → 出口阀', [(-66.1,3,-16),(-75.4,3,-16),(-75.4,3,-27),(-75.4,22,-27),(-66,22,-27)], 4.5),
    'G53':('出口阀 → 侧排', [(-54,22,-16),(EXHAUST,22,-16),(EXHAUST,35,-16)], 5.25),
}


def lfn(detail):
    if detail:return vendor('LEE_LFN_Flange')
    shell=cyl(3.62,-16.51,14.351,rim=.12)
    flange=block(-6.528,6.528,-3.62,3.62,14.351,16.383,1.18,'z')
    flange=flange.cut([cyl(1.016,14.3,16.5,u*4.928,-u*2.019) for u in (-1,1)])
    ports=[ring(.889,.58,16.383,17.145,y,0) for y in (-PORT_HALF,PORT_HALF)]
    gasket=block(-2.9,2.9,-1.57,1.57,16.383,16.6116,1.5,'z')
    gasket=gasket.cut([cyl(.889,16,17,y,0) for y in (-PORT_HALF,PORT_HALF)])
    pins=[block(x-.3,x+.3,-.3,.3,-23.495,-16.51) for x in (-1.27,1.27)]
    return Part.makeCompound([shell,flange,gasket,*pins,*ports])


def manifold(sign,x):
    """Independent high/low galleries with a solid web between face ports."""
    y=sign*22
    x0,x1=sorted((x,x+sign*12))
    s=block(x0,x1,y-7,y+7,-29.8,-8,1.35,'x',.34)
    def bore(start,end,r,z,cy=y):
        a,b=sorted((x+sign*start,x+sign*end))
        return cyl(r,a,b,cy,z,'x')
    # The high gallery is straight; the low one turns twice inside the seat.
    s=s.cut(bore(-.25,12.25,.74,PA))
    lo=bore(-.25,6.74,.74,PB).fuse(cyl(.74,-27.74,PB+.1,x+sign*6,y))
    lo=lo.fuse(bore(-.25,6.74,.74,-27))
    s=s.cut(lo)
    for z in (PA,PB):s=s.cut(bore(-.4,1.08,.93,z))
    # Retain the tight indexed flange spacing. These holes represent tapping
    # cores, not finished threads. The valve manufacturer's drawing controls.
    for k in (-1,1):s=s.cut(bore(-.3,4,.78,VZ-sign*k*4.928,y-k*2.019))
    s=s.cut(cyl(.84,-31,-24,x+sign*9.4,sign*22.5))
    return s


def valves(kit,detail):
    unit=lfn(detail)
    for idx,(sign,x) in enumerate(VALVES):
        name='进' if sign<0 else '排'
        y=sign*22
        # The supplied CAD has a free seal face 0.2286 beyond its flange
        # ears. Seat on the gasket, leaving the compression to a test piece.
        transform=T(V(x-sign*16.6116,y,VZ),R(Y,sign*90))
        kit.add(f'G{20+idx}',name+'气常闭阀 · LFN','aqua',moved(unit,transform),
                '12 V；0.9 W。端面顶住未压缩密封，预压和泄漏率需实测',source='P22 STEP' if detail else 'P22 外廓')
        kit.add(f'G{22+idx}',name+'气独立阀座','titan',manifold(sign,x),
                '自制流道块；独立双通道，中心距 2.667，Ø1.86×1.08 导入口；先制作透明流道试片')
        bolts=[screw((x-sign*2.2606,y-k*2.019,VZ-sign*k*4.928),X*(-sign),4.7625,1.85,cap=1.46,depth=1.05,core=1.42) for k in (-1,1)]
        kit.add(f'G{24+idx}',name+'气阀法兰螺钉','steel',bolts,'#1-64 × 3/16 原厂配套；仅示意小径',2)
        cx=x+sign*9.4
        foot=block(cx-2.5,cx+2.5,y-1.7,y+1.7,-32.6,-29.8,.55,'z')
        kit.add(f'G{26+idx}',name+'气阀底座隔振块','rubber',foot.cut(cyl(1.14,-33,-29,cx,sign*22.5)),
                '压缩态厚 2.8；另做底孔密封')
        kit.add(f'G{28+idx}',name+'气座固定螺钉','steel',screw((cx,sign*22.5,-36),-Z,10),
                'M2×10 试制孔，水试前单独封堵检漏')


def pump_and_cell(kit,detail):
    # External dimensions and twin ports are taken from SST sheet p.5.
    cell=cyl(12,-123,-104.8,0,-16,'x',.48)
    spigots=[ring(2.2,1,-104.8,-98.8,y,-16,'x',.18) for y in (-5,5)]
    pins=[(-7,-15),(-7,-17),(5,-16.5),(5,-21.5)]
    kit.add('G30','流通 CO₂ · 同端双口','alloy',[cell,*spigots],
            'SprintIR-R-5 占位；取直径公差上界 24，接嘴外径 4.4，孔距 10',source='P20 图纸外廓')
    kit.add('G31','气室信号引脚','gold',[block(-127.5,-123,y-.25,y+.25,z-.25,z+.25) for y,z in pins],
            '4×方针空间；核对订购批次脚序',4)
    pcb=cyl(12.3,-124.3,-123,0,-16,'x').cut([cyl(.46,-125,-122,y,z,'x') for y,z in pins])
    kit.add('G32','气室转接板','pcb',pcb,'Ø24.6×1.3；信号与供电另接 E 层')
    holders=[]
    for x in (-121,-111):
        holder=cyl(14,-1.8,1.8,0,-16,'x').fuse(block(-1.8,1.8,-5,5,-32.6,-26))
        holder=holder.cut(cyl(12.05,-2,2,0,-16,'x')).removeSplitter()
        holders.append(moved(holder,T(V(x,0,0),R())))
    kit.add('G33','气室支承环','tread',holders,'两片 3.6 厚弹性支环，胶接低舱；名义径向让量 0.05',2)
    if detail:
        pump=vendor('KNF_NMP03S')
    else:
        pump=Part.makeCompound([block(-14.9,6.4,-6.461,6.461,-6.461,6.461,.65,'y'),
            block(-6.1,6,6.461,25.65,-5,5,3.8,'y'),
            *[ring(1.45,.6,6.461,11.4,-12.75,z,'y') for z in (-3,3)]])
    # Triangular arrows in the KNF model: local +Z nipple takes air in,
    # local -Z delivers. Rotation maps those to -Y / +Y in the head.
    loc=T(PUMP_DATUM,R(Z,-X,-Y,'ZXY'))
    kit.add('G34','NMP 03 S · 泵嘴朝前','graphite',moved(pump,loc),
            '3 V。以原厂泵头箭头为准：本布置 Y−3 进，Y+3 出，嘴端 X−66.1；不可抽水',source='P21 STEP' if detail else 'P21 外廓')
    clip=block(-73,-66,-9.8,9.8,-11.7,7,2.6,'z',.5)
    clip=clip.cut(block(-74,-65,-5.24,5.24,-9.56,7.5,.2,'x'))
    clip=clip.cut([cyl(.83,-.5,8,-69.5,y) for y in (-7.6,7.6)])
    kit.add('G35','泵体 U 形吊座','titan',clip,'上方托板锁定，电机与泵头隔振；端子从后部跨接')
    kit.add('G36','吊座减振贴','rubber',block(-72.8,-66.2,-4.25,4.25,-9.56,-9.35),'压缩后 0.21；检验贴合面积与固持')
    kit.add('G37','泵夹上垫','rubber',block(-72.8,-66.2,-4,4,2.75,7,.35,'z'),'可拆弹性压垫，压紧后复测噪声')
    kit.add('G38','泵座紧固件','steel',[screw((-69.5,y,8.6),Z,7) for y in (-7.6,7.6)],'M2×7，拆主板前先托住泵',2)


def intake(kit):
    # Cross-drilled inlet block modelled as two bonded/machined halves.
    link=block(-137,-128,-26,4,-20,-10).fuse(block(-129,-118,-26,-18,-20,-10)).removeSplitter()
    link=link.cut(cyl(1.45,-138,-130.25,0,-16,'x'))
    link=link.cut(cyl(1.45,-133.75,-117,-22,-16,'x'))
    link=link.cut(cyl(1.40,-23.75,1.75,-132,-16,'y'))
    for y in (-8,-14):link=link.cut(cyl(.83,-16,-9,-132,y))
    kit.add('G40','进气折返与补偿支路','titan',link.removeSplitter(),'连接 G03 和进气阀；两个盲支路分别对准温湿度与气压测点')
    board=block(-135.7,-128.3,-18,-4,-8.8,-7.75,.55,'z')
    kit.add('G41','补偿小板','pcb',board,'温湿度及干气压力；板下开感湿通道，另做支路密封')
    kit.add('G42','温湿度 / 气压芯片位','black',
            [block(-132.75,-131.25,-8.75,-7.25,-9.3,-8.8),block(-133,-131,-15,-13,-9.55,-8.8)],
            'SHT45、BMP390 各一，芯片朝向气路，外压计在另一条总线上',2,source='P28/P29 外廓')
    kit.add('G43','补偿板密封围框','rubber',[ring(2.6,1.65,-10,-8.8,-132,y) for y in (-8,-14)],'隔离气样和头舱空气',2)
    kit.add('G44','后侧排气穿壁口','alloy',ring(4.6,1.25,35,40,EXHAUST,-16,'y',.22),
            '出口沿 +Y，远离进气口。保留 Ø2.5 通道')
    kit.add('G45','排气口压边','titan',ring(5.4,1.25,40,41.45,EXHAUST,-16,'y',.28),'穿壁接口需加密封，浅水停泵闭阀')


def lines(kit):
    stats={}
    for c,(name,pts,radii) in LINES.items():
        tube,length=elbow(pts,radii,2.12,1.25)
        stats[c]={'length_mm':round(length,3),'ml':round(length*pi*1.25**2/1000,4),
                  'min_radius_mm':min(radii) if isinstance(radii,list) else radii}
        kit.add(c,name,'hose' if c<'G52' else 'signal',tube,
                f'预成形弯管，ID2.5 / OD4.24；中心线长 {length:.2f} mm。紧弯须用成形件或硬质弯头',zone='lines')
    sockets=[]
    for y in (-5,5):
        a=ring(3,2.2,-104.8,-98.8,y,-16,'x')
        b=ring(3,1.25,-98.8,-95.5,y,-16,'x')
        sockets.append(a.fuse(b).removeSplitter())
    kit.add('G54','气室双异径套','tread',sockets,'Ø4.4 接嘴 → 内孔 2.5，表示组装后的套管形态',2,zone='lines')
    kit.add('G55','泵嘴柔性过渡套','tread',[ring(2.12,1.46,-66.1,-61.3,y,-16,'x') for y in (-3,3)],
            '按扩张后外包络避让泵嘴，原管内径 2.5；拔脱与密封待试',2,zone='lines')
    return stats


def sampling(detail=False):
    kit=Assembly('Head','air')
    valves(kit,detail);pump_and_cell(kit,detail);intake(kit)
    stats=lines(kit)
    return kit.at(V(HX,0,0)),stats
