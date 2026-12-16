# SPDX-License-Identifier: MIT
# Mechanical design: CERN-OHL-P-2.0. The detailed WHJ03 STEP stays local.
"""P01: fixed flange pilots into a split-access drum. No through torque shaft."""
from parts import V,T,R,O,X,Y,Z,moved,block,cyl,ring,d_cheek
from .common import Assembly,vendor,polar,rect_bore,screw,bolt_ring

# After rotation, the WHJ03 output face is at y=-27, the back of the flange
# at -11.50. The sixth nominal mounting location, 180°, is a factory slot.
FIX=[p for i,p in enumerate(polar(19.8,0,6)) if i!=3]
OUT=polar(14.3,45,6)
COVER=polar(24,45,4)
FRONT=[(y,z) for y in (-14,14) for z in (-15,-3)]
BACK=[(y,z) for y in (-10,10) for z in (-4,4)]


def cheek(r,a,b,x,lip=.9):
    return moved(d_cheek(r,a,b,x,lip),T(O,R(X,-90)))


def actuator(detail):
    if detail:
        full=moved(vendor('RM_WHJ03'),T(V(0,-27.5,0),R(Z,-90)))
        # Factory STEP combines output and stator. Split in the annular face
        # clearance so only the actual output rotates in the local CAD study.
        # OCC 8 copies the tiny wire on the rear connector with an overly
        # tight tolerance. The 0.1 µm floor stays below the original max.
        full.limitTolerance(.0001,.001)
        tool=cyl(17,-29,-17.55,0,0,'y')
        return full.cut(tool),full.common(tool)
    flange=cyl(22,-17.5,-11.5,0,0,'y',.12)
    flange=rect_bore(flange,FIX,1.20,-18,-11,'y')
    barrel=cyl(18,-11.5,21,0,0,'y',.38)
    plug=block(-11,11,21,22.361,-6,6,1,'y')
    stator=flange.fuse(barrel).fuse(plug).cut(cyl(2,-19,24,0,0,'y'))
    rotor=rect_bore(ring(16.5,2,-27,-17.6,0,0,'y',.22),OUT,.8,-28,-22.5,'y')
    return stator,rotor


def joint(detail=False):
    k=Assembly('Joint','hinge')
    stationary,output=actuator(detail)
    src='P01 STEP' if detail else 'P01 外廓'
    k.add('J10','WHJ03 · 固定端','titan',stationary,'主法兰 Ø44；5×Ø2.4，PCD39.6；背端插头另留弯线空间',source=src)
    k.add('J11','WHJ03 · 输出端','alloy',output,'J10/J11 同一驱动器，采购只计一只；输出 PCD28.6',group='Head',source=src)
    # Front insertion: thru Ø36.60 with a counterbore and tapped seat.
    shell=cheek(28.5,-20,29,32,1.45)
    shell=shell.cut(cyl(18.3,-22,31,0,0,'y')).cut(cyl(22.25,-21,-11.5,0,0,'y'))
    shell=rect_bore(shell,FIX,.82,-12,-5.4,'y')
    shell=rect_bore(shell,COVER,1.04,21,30,'y')
    shell=rect_bore(shell,BACK,1.28,23,33,'x')
    # The aft cavity deliberately clears the supplier's back connectors.
    shell=shell.cut(block(14,34,22.6,28.4,-7,7,2.5,'x'))
    k.add('J12','法兰沉座 · 后出线','graphite',shell,'6061 试件；沉孔 Ø44.50 至 Y−11.50，主孔 Ø36.60；后部开 14×5.8 线窗')
    k.add('J13','固定法兰螺钉','steel',bolt_ring(FIX,-17.5,-Y,10,cap=1.65,depth=1.45),
          '5×M2×10；装在 PCD39.6，不占第六个长槽。光杆为螺纹小径示意',5)
    # The ring is purposely removable before accessing the fixed screws.
    k.add('J14','环形甩砂罩','rubber',ring(25.4,17.25,-22.45,-20,0,0,'y',.5),
          'TPU 翻边；与旋转端径向差 0.75。挡砂用，不作为承压动密封')
    k.add('J15','输出端甩水环','orange',ring(21,16.75,-27,-24,0,0,'y',.46),
          '随动端包胶，和定罩相隔 1.55 mm',group='Head')
    # Outboard bearing mounted on a short, independent spigot. Rear lid can
    # be removed without passing a pin through the motor or its 4 mm bore.
    rear=rect_bore(cheek(27.6,29,33,32),COVER,1.40,28.9,33.5,'y')
    rear=rear.cut(cyl(4,28,34,0,0,'y'))
    k.add('J16','浮动支承后盖','titan',rear,'6061；4×Ø2.8 调整孔；找正后再锁定。后腔至电机凸起 6.64 mm')
    k.add('J17','后盖紧固件','steel',bolt_ring(COVER,33,Y,9,2.5,cap=2.25,depth=1.6),
          'M2.5×9 示意；后盖与动臂之间留装拆余量',4)
    k.add('J18','短支点 · 非贯通','steel',ring(3.995,1.3,29,40.45,0,0,'y',.12),
          'Ø8 短支点，固定到 J16；配合和止退按实测修订')
    k.add('J19','对侧 8×16×5 支承','alloy',ring(8,4,35.5,40.5,0,0,'y',.14),
          'DDL-1680HH 包络；允许找正，检查同轴和转阻后才决定装配',source='B-P43')
    k.add('J20','支点止退压片','steel',cyl(5.2,40.5,41.6,0,0,'y',.18),
          '中心 M3 止退示意；只压内圈')
    arm=rect_bore(cheek(24.5,-33,-27,-32),OUT,1.13,-34,-26,'y').cut(cyl(3,-34,-26,0,0,'y'))
    k.add('J21','输出摆臂 · 6 孔','titan',arm,'厚 6，6×Ø2.26 均布 PCD28.6，首孔 45°；中心孔 Ø6',group='Head')
    k.add('J22','摆臂安装螺钉','steel',bolt_ring(OUT,-33,-Y,10,depth=1.5),
          'M2×10，名义旋入 4，按原厂有效孔深复核',6,group='Head')
    far=cheek(22,35,41,-32).cut(cyl(6.25,34,42,0,0,'y')).cut(cyl(8.02,35.5,42,0,0,'y'))
    k.add('J23','对侧活动耳','titan',far,'试制 Ø16.04×5.5 沉座；非压配终值；轴承外圈止退另核',group='Head')
    bridge=block(-40,-32,-33,41,-24.5,24.5,4,'x',.45)
    bridge=rect_bore(bridge,FRONT,1.65,-41,-31,'x')
    bridge=rect_bore(bridge,FRONT,3.1,-35,-31,'x')
    bridge=bridge.cut(cyl(3.05,-41,-31,-24,14,'x'))
    k.add('J24','头舱承力桥','graphite',bridge,'桥与 J21、J23 分件建模，样件按一体叉加工或定位后拼焊。左上侧孔用于跨轴线束',group='Head')
    k.add('J25','探头桥接螺钉','steel',[screw((-35,y,z),X,10,3) for y,z in FRONT],
          '4×M3×10，沉头位 3 深，拧入头舱后壁 5',4,group='Head')
    # Scale and fixed zero pointer are outside the load path.
    k.add('J26','抬头角刻盘','ink',ring(23.2,17.55,-33.85,-33,0,0,'y',.24),'随头转动；小格 4°',group='Head')
    marks=[]
    for angle in range(0,29,4):
        tick=block(18.2 if angle%12==0 or angle==28 else 19.5,22.6,-34.35,-33.85,-.41,.41,.13,'y')
        marks.append(moved(tick,T(O,R(Y,-angle))))
    k.add('J27','刻线 · 0 至 28°','chalk',marks,'相对示位，仅供台面读数',len(marks),group='Head')
    k.add('J28','中空孔保护帽','aqua',cyl(8.3,-34.35,-33,0,0,'y',.48),'非承力塞，中心通孔不再传扭',group='Head')
    k.add('J29','输出端辨识带','safety',ring(10.9,8.6,-34.55,-33,0,0,'y',.4),'指示转动端',group='Head')
    return k
