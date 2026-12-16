# SPDX-License-Identifier: MIT
# Mechanical design: CERN-OHL-P-2.0. Vendor CAD stays in dist/.
"""B1 traction cassette, double-ended axle, and removable bench heel."""
import Part
from parts import V,T,R,X,Y,Z,moved,block,cyl,ring,prism,body
from .common import Assembly,vendor,screw,rect_bore,AXLE as M,WZ as W,DRIVER as D,IDLER as I
from .joint import BACK
from .gears import gear

REAR=[(y,z) for y in (-8,8) for z in (-3.3,3.3)]
POSTS=[(x,y) for x in (37.8,82.2) for y in (-18,18)]


def motor(detail):
    if detail:
        s=vendor('Pololu_3042')
        # The first 0.28 mm of the shaft is round. Cutting with a D-shaped
        # tool here would leave a sliver of the rotating shaft on the stator.
        rotor=cyl(1.58,9.72,19.2)
        parts=s.cut(rotor),s.common(rotor)
    else:
        box=rect_bore(block(-6,6,-5,5,0,9,1.15,'z'),[(-4.5,0),(4.5,0)],.8,8,10)
        can=block(-6,6,-5,5,-15.4,0,4.4,'z')
        terminals=[block(x-1,x+1,-.16,.16,-17.2,-15.4) for x in (-3,3)]
        axle=cyl(1.50,9.72,19).cut(block(-2,2,1,2,10,20))
        parts=Part.makeCompound([box,can,cyl(2,9,9.72),*terminals]),axle
    # Map local Z to chassis +Y: mount at Y1.5, shaft flat on -Z side.
    return tuple(moved(p,T(V(M,-7.5,D),R(X,-90))) for p in parts)


def transmission(detail=False):
    kit=Assembly('Gearbox','gear')
    stator,shaft=motor(detail)
    src='P04 STEP' if detail else 'P04 外廓'
    kit.add('K11','3042 · 横置电机','titan',stator,'12 V；安装面 Y=1.50，D 轴伸出方向 +Y，端子侧留焊线弯位',source=src)
    kit.add('K12','3042 · Ø3 D 轴','steel',shaft,'属于 K11，非单独采购',group='Pinion',source=src)
    plate=block(M-10,M+10,1.5,4.8,-18.55,5.4,2,'y',.25)
    for sign in (-1,1):
        a,b=sorted((M+sign*8,M+sign*22.7))
        plate=plate.fuse(block(a,b,-4,4.8,-7,-3.45,1.9,'z'))
    plate=plate.removeSplitter().cut(cyl(2.2,1,5.5,M,D,'y'))
    plate=plate.cut(cyl(1.51,1,5.5,M,I,'y'))
    plate=rect_bore(plate,[(M-4.5,D),(M+4.5,D)],.91,1,5.5,'y')
    plate=rect_bore(plate,[(M-19.6,0),(M+19.6,0)],1.37,-8,-2)
    kit.add('K13','横置电机与惰轮托架','alloy',plate,'厚 3.3；轴台 Ø4.4；电机孔 2×Ø1.82 距 9；惰轮销孔 Ø3.02')
    kit.add('K14','电机锁紧件','steel',[screw((M+x,4.8,D),Y,4,1.6,cap=1.35,depth=.94) for x in (-4.5,4.5)],
            'M1.6×4 薄头试配，伸入 0.70，须按厂家允许深度选定',2)
    kit.add('K15','托架脚锁紧件','steel',[screw((M+x,0,-3.45),Z,8,2.5) for x in (-19.6,19.6)],
            'M2.5×8，固定到轮舱干井两侧台阶',2)
    kit.add('K16','惰轮轴及止推帽','steel',cyl(1.49,1.5,10.35,M,I,'y').fuse(cyl(2.5,10.35,11.45,M,I,'y',.15)),
            'Ø2.98 肩销；压帽止推，销与托架定位锁止工艺待定')
    kit.add('K17','惰轮隔圈','titan',ring(2.4,1.52,4.8,6,M,I,'y'),'1.2 厚；另核惰轮端浮和磨耗')
    kit.add('K18','输入齿 · 18T','gold',gear(0),'m0.5 / 20°；配 D 孔；非库存直齿轮，轮毂需加轴向锁止',group='Pinion')
    kit.add('K19','惰轮 · 28T','aqua',gear(1),'m0.5 / 20°；Ø3.05；中心距 11.55 / 13.55',group='Idler')
    kit.add('K20','输出齿 · 26T','gold',gear(2),'m0.5 / 20°；Ø4.04，轮毂横销传扭',group='Wheels')
    holes=[(M,yy) for yy in (-22,3.3,22)]
    axle=rect_bore(cyl(2,-32.2,32.2,M,W,'y',.15),holes,.61,W-3,W+3)
    kit.add('K21','贯通驱动轴 · 三销孔','steel',axle,'Ø4×64.4；横孔 Ø1.22，轴承及轴封位置保留完整圆柱面',group='Wheels',source='P08 改制')
    kit.add('K22','传扭销','steel',[cyl(.6,W-l,W+l,M,yy,rim=.08) for yy,l in ((-22,9.2),(3.3,3.8),(22,9.2))],
            'Ø1.2×18.4 两支，Ø1.2×7.6 一支；轮毂先插销再包胎，输出销止退待定',3,group='Wheels')
    hubs=[ring(9.56,2.02,y-5.4,y+5.4,M,W,'y',.46).cut(cyl(.61,W-12,W+12,M,y)) for y in (-22,22)]
    kit.add('K23','双侧驱动轮芯','graphite',hubs,'Ø4.04 通孔与贯通销孔；Ø19.12 胎座',2,group='Wheels')
    for f in body(True):
        if f.code in ('K08','K09'):
            kit.add('K24' if f.code=='K08' else 'K25',f.label,f.colour,moved(f.shape,T(V(M-52,0,0),R())),f.note,f.qty,group='Wheels')
    kit.add('K26','外侧轴承 4×8×3','alloy',
            [ring(4,2,a,a+3,M,W,'y',.1) for a in (-31.5,28.5)],'DDL-840ZZ 位置；金属防尘盖不承担水密',2,source='P09')
    kit.add('K27','内侧轴封 4×8×2','rubber',
            [ring(4,2,a,a+2,M,W,'y',.12) for a in (-15.5,13.5)],'CD-4×8×2 试片；未表现唇口变形，需实测旋转漏率',2,source='P10')
    kit.add('K28','外端防砂塞','ink',[cyl(3.97,a,a+1.8,M,W,'y',.25) for a in (-34.3,32.5)],
            '可拆轮端塞，端面距轴 0.30',2)
    return kit


def casing(detail=False):
    k=Assembly('Chassis','case')
    blank=block(32,88,-37.5,37.5,-36,36,14,'x',2.8)
    cavity=block(35.5,84.5,-34.25,34.25,-7,32.8,10.5,'x',.45)
    shell=blank.cut(cavity)
    # New deck posts are part of the bottom half. Compression is unresolved.
    lower=shell.common(block(30,90,-39,39,-38,8.5))
    for x,y in POSTS:
        lower=lower.fuse(cyl(3.2,-7.4,8.5,x,y))
    lower=lower.removeSplitter()
    lower=rect_bore(lower,POSTS,.83,2,9)
    lower=lower.cut(block(M-16,M+16,-12.85,12.85,-34.55,9,1.25,'z'))
    arches=[block(M-17.25,M+17.25,y-6.5,y+6.5,-41,-9.75,3,'y') for y in (-22,22)]
    lower=lower.cut(arches).cut(cyl(2.16,-39,39,M,W,'y'))
    for a,b in [(-39,-28.5),(28.5,39),(-15.65,-13.5),(13.5,15.65)]:
        lower=lower.cut(cyl(4,a,b,M,W,'y'))
    lower=rect_bore(lower,[(M-19.6,0),(M+19.6,0)],1.04,-14,-6)
    lower=rect_bore(lower,BACK,1.65,31,36,'x')
    lower=rect_bore(lower,REAR,1.65,84,89,'x')
    lower=lower.cut(block(31,37,22.6,28.4,-5,6,2.5,'x'))
    lower=lower.cut(cyl(3.6,82,89,0,1,'x'))
    k.add('K30','加长轮舱 · 湿轮窝与干井','graphite',lower,
          '长 56；32×25.7 中井，双侧轮窝、外轴承孔及内轴封孔。孔径为基本尺寸，公差待定')
    k.add('K31','关节至轮舱锁紧件','steel',[screw((35.5,y,z),X,10,3) for y,z in BACK],
          '4×M3×10；干舱内朝前拧入 J12',4)
    k.add('K32','后板内侧螺母座','titan',
          [ring(2.9,1.26,79.8,84.5,y,z,'x') for y,z in REAR],
          'M3 内螺纹座，装底架后在舱内锁紧',4)
    top=shell.common(block(31,89,-40,40,9.7,39))
    for x,y in POSTS:top=top.fuse(cyl(3.1,9.7,33,x,y))
    top=rect_bore(top.removeSplitter(),POSTS,1.15,9,37,'z')
    top=top.cut(cyl(3.05,31,37,-24,14,'x'))
    k.add('K33','可拆背甲 · 内置压柱','safety',top,'上盖带四根长压柱，台架用机加工内牙柱',group='WheelLid',zone='wheelcover')
    gasket=shell.common(block(31,89,-40,40,8.5,9.7))
    for x,y in POSTS:gasket=gasket.fuse(cyl(3.2,8.5,9.7,x,y))
    k.add('K34','压缩后舱缝垫','rubber',rect_bore(gasket.removeSplitter(),POSTS,1.19,8,10),
          '名义压至 1.2，另试压缩限位',source='P41')
    k.add('K35','背甲长螺钉','steel',[screw((x,y,36),Z,32) for x,y in POSTS],
          'M2×32 细长螺钉，装入下舱柱约 4.5；不沿用 Rev A 的 M2×6',4,group='WheelLid',zone='wheelcover')
    for item in body(True):
        if item.code not in ('B05','B06','K12','B08','K13','B10','F01','F02','F03'):continue
        lid=item.code in ('B05','B06','K12') or item.zone=='float'
        k.add('W'+item.code,item.label,item.colour,moved(item.shape,T(V(M-52,0,0),R())),item.note,item.qty,
              group='WheelLid' if lid else 'Chassis',zone='float' if item.zone=='float' else 'wheelcover' if lid else 'case')
    k.add('K36','抬高浮块','foam',block(42,78,-28,28,18.3,30.8,4,'x',.7),
          '避开横置电机，粘接于背甲内置垫座',group='WheelLid',zone='wheelcover')
    k.add('K37','浮块垫座','rubber',[block(45,75,y-3,y+3,30.8,32.8,1.4,'z') for y in (-12,12)],
          '2 mm 隔振胶条',2,group='WheelLid',zone='wheelcover')
    # Shelf clears gear tips. The carrier is the non-QFN #4036 model.
    board=vendor('Pololu_4036') if detail else block(0,15.24,0,17.78,0,2.816,.4,'z')
    board=moved(board,T(V(M+8.89,7.38,8.2),R(Z,90)))
    k.add('K38','4036 驱动板 · 12 V','pcb',board,'HTSSOP 版；留飞线焊盘，不装排针',source='P06 STEP' if detail else 'P06 外廓',zone='wboard')
    legs=[(x,y) for x in (42,78) for y in (-14,14)]
    shelf=block(39,81,-24,24,6.6,8.2,2,'z')
    shelf=rect_bore(shelf,POSTS,3.55,6,9)
    k.add('K39','控制层托板','ink',rect_bore(shelf,legs,1.1,6,9),'可取下的绝缘层，板下惰轮及输入级均留空',zone='wboard')
    k.add('K40','托板支柱','alloy',[ring(1.95,.85,-7,6.6,x,y) for x,y in legs],'4×绝缘安装柱，台架粘接',4,zone='wboard')
    k.add('K41','托板螺钉','steel',[screw((x,y,8.2),Z,5) for x,y in legs],'M2×5',4,zone='wboard')
    k.add('K42','节点与电源保护预留','pcb',block(46,74,-22,-5,8.2,14.7,1.5,'z',.34),
          'CAN FD 节点、支路保护和测流板空间；台架电源外接',zone='wboard')
    return k


def bench():
    k=Assembly('Stand','stand')
    base=block(88,160,-54,54,-60,-51,7,'z',.85)
    slots=[block(116.3,143.7,y-3.3,y+3.3,-61,-50).fuse(
           [cyl(3.3,-61,-50,x,y) for x in (116.3,143.7)]).removeSplitter()
           for y in (-40,-20,20,40)]
    base=base.cut(slots)
    web=block(88,94,-31,31,-51,24,4,'x')
    web=rect_bore(web,REAR,1.65,87,95,'x').cut(cyl(5,87,95,0,1,'x'))
    webs=[prism([(94,-51),(137,-51),(94,-3)],a,a+5,'y') for a in (-28,23)]
    heel=base.fuse(web).fuse(webs).removeSplitter()
    k.add('F10','后置 L 形台架','titan',heel,'台面 Z−60，4×6.6×34 长槽，须锚固；轮底悬空 17，便于接触加载滚筒')
    k.add('F11','台架固定螺钉','steel',[screw((94,y,z),X,14,3) for y,z in REAR],
          '4×M3×14 穿过立板与后壁，配 K32',4)
    k.add('F12','电源引出口护套','rubber',ring(4.85,3.4,88,94,0,1,'x',.25),'台架独立低压供电，非水密穿舱接头')
    return k
