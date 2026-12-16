# SPDX-License-Identifier: MIT
"""B1 assembly guide plus full-size, projected interface coupons for printing."""
import json,csv
from math import sin,cos,radians

import TechDraw
from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QGuiApplication,QPdfWriter,QPageSize,QPageLayout,QPainter
from PIL import Image
from parts import Z
import book as b
from book import (text,line,caption,call,image,rect,para,vdim,poly,
                  BLUE,INK,GOLD,MUTED,ORANGE,PAPER,SUB,WASH)
from .common import OUT,WORK,HX,NOSE,AXLE,DRIVER,IDLER,WZ
from .joint import FIX,OUT as FACE
from .fixtures import shapes,CENTRES,SEAT_DIAMETERS,SHAFT_CENTRES


def pdf(path,title,small=False):
    b.writer=QPdfWriter(str(path));b.writer.setResolution(254)
    b.writer.setTitle(title);b.writer.setAuthor('khakhasshi and Xunxi S1 contributors')
    b.writer.setCreator('FreeCAD / S1 B1')
    size=QPageSize.PageSizeId.A4 if small else QPageSize.PageSizeId.A3
    orientation=QPageLayout.Orientation.Portrait if small else QPageLayout.Orientation.Landscape
    page=QPageLayout(QPageSize(size),orientation,QMarginsF(0,0,0,0),QPageLayout.Unit.Millimeter)
    page.setMode(QPageLayout.Mode.FullPageMode);b.writer.setPageLayout(page)
    b.p=QPainter(b.writer);factor=10/6 if small else 2.5
    b.p.scale(factor,factor)
    b.p.setRenderHint(QPainter.RenderHint.Antialiasing,True)
    b.p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,True)


def end():
    b.p.end();del b.p,b.writer


def header(no,tag,title,note):
    b.writer.newPage();rect(0,0,1680,1188,PAPER)
    for xx in (72,84):poly([(xx+8,36),(xx,47),(xx+8,58)],ORANGE,4)
    text(114,47,'XUNXI     /     S1    +    B1',19,INK,'heavy')
    text(385,47,tag,17,BLUE,'en');text(70,104,title,41,INK,'b')
    text(1608,106,note,19,MUTED,'m','r');line(72,149,1608,149,INK,1.6)
    line(72,1119,1608,1119)
    text(72,1154,'前段综合试验台    /    机械接口样机',18,SUB,'m')
    text(840,1154,'CAD 名义尺寸，单位 mm    ·    样机实测待填',17,MUTED,'r','c')
    text(1608,1154,f'S1–B1      /      0{no}   ·   05',17,INK,'en','r')


def row(x,y,widths,values,style='plain'):
    head=style=='head'
    rect(x,y,sum(widths),48,INK if head else WASH if style=='tint' else PAPER)
    for col,(w,s) in enumerate(zip(widths,values)):
        text(x+13,y+24,str(s),18,PAPER if head else BLUE if col==0 else INK,'m',limit=w-20)
        x+=w


def cover():
    rect(0,0,1680,1188,INK);image('hero',0,0,1680,972)
    text(79,61,'XUNXI    /    S1     +     MECHANICAL DEVELOPMENT    /    B1',20,GOLD,'heavy')
    text(74,144,'前段综合试验台',63,PAPER,'b')
    text(1602,900,'单轴俯仰    /    平行轴轮驱    /    双阀采气',23,PAPER,'m','r')
    for x,num,desc in [(78,'280 × 84 × 82','前段裸机直列尺寸  /  mm'),(614,'0–28°','抬首范围  /  轮底为高度基准'),(1105,'18 : 28 : 26','三轴齿数  /  模数 0.5')]:
        text(x,1030,num,50,PAPER,'num');text(x,1089,desc,21,'#BBD1D9','m')
    line(78,1126,1602,1126,'#577583',1)
    text(78,1155,'数字样机    ·    未进行实体承载、防水或现场救援试验',17,GOLD,'m')
    text(1602,1155,'github.com/khakhasshi/Xunxi-S1          /          01    ·    05',17,'#DDE9EF','en','r')


def pitch(stats,loads):
    header(2,'PITCH & HARNESS','用输出法兰抬首，信号束绕过关节','P01   /   WHJ03-M-D33-100-N     ·     输出面 Y = −27')
    caption(74,193,'A','连接方式');caption(880,193,'B','线束与转动支点')
    image('split',77,224,722,358)
    a=image('joint',1002,203,448,375)
    call(a(0,-24.55,26),1576,245,'侧绕导弧',True)
    call(a(0,-34,0),1570,492,'输出摆臂',True)
    call(a(-38,-24,14),873,331,'活动端',False)
    para(77,620,('J12：前侧沉孔 Ø44.50，后侧 Ø36.60；利用 5 个 Ø2.4 通孔，',
                 'PCD 39.6，避开原厂长槽。接口孔位先用 C01 验证。',
                 'J21：6×Ø2.26 均布 PCD 28.6，首孔 45°，对侧改为 Ø8 短支点。'),19,31,SUB,735)
    para(877,620,('Ø3.4 为信号束占位；两端回弯 R12，跨轴段 R26。头舱侧自由端',
                 f'在 28° 需滑移 {stats["pitch"]["sliding_stroke_mm"]:.2f} mm。载流线、插头和滑移限位须实配。',
                 'J14/J15 只挡砂甩水，跨轴出线没有承压动密封。'),19,31,SUB,727)
    line(72,725,1608,725)
    a=image('lift',114,755,663,333);nx,ny=a(-NOSE*cos(radians(28)),0,NOSE*sin(radians(28)))
    bx,by=a(60,0,-43);line(92,by,704,by,MUTED,1.2,True)
    vdim(ny,by,nx,96,'133.14');call(a(0,-34,0),754,887,'俯仰轴',True)
    text(860,775,'水平位置的重力矩估算',24,INK,'b')
    text(860,830,f'{loads["moving_budget_g"]:.0f} g   ×   9.81 m/s²   ×   {abs(loads["x_mm"]):.1f} mm   ≈   {loads["horizontal_Nm"]:.3f} N·m',27,BLUE,'en')
    para(860,888,('质量根据 CAD 体积、器件目录和线束余量估算，随动端不含同轴转子。',
                  f'按 2 倍重力矩初筛约 {loads["twice_static_Nm"]:.2f} N·m，未包含拖缆、冲击和堵转。',
                  '该轴直接带探头；不能把此结果用作原长蛇 J02 的选型结论。',
                  '抬首最高时鼻端中心距轮底 133.14、距夹具底 150.14。',
                  '先夹紧底座，再在无动力状态下检查 0°、14°、28° 的回线和摩擦。'),19,34,SUB,740)


def transmission(stats):
    header(3,'DRIVE CASSETTE','横置轮驱：两根轴不再相交','Pololu 3042    /    4036    ·    轴向 +Y，主动轮 Ø32')
    caption(74,194,'A','轮芯与输出轴');caption(882,194,'B','轴线与实际中心距')
    image('power',88,224,665,427)
    a=image('gear',974,225,516,419)
    for y,label in zip((DRIVER,IDLER,WZ),('18T','28T','26T')):
        x,v=a(AXLE,10,y);line(x+12,v,1495,v,BLUE,1,True);text(955,v,label,24,BLUE,'heavy','r')
    vdim(a(AXLE,0,DRIVER)[1],a(AXLE,0,IDLER)[1],1498,1550,'11.55')
    vdim(a(AXLE,0,IDLER)[1],a(AXLE,0,WZ)[1],1498,1550,'13.55')
    para(75,684,('移去近侧轮以示内部。电机轴与横轴最小距离 21.6；原来的直角盒',
                 '改为 3 根平行轴。K26 为两只外侧轴承，K27 为两只内侧轴封。'),19,30,SUB,725)
    para(882,684,('输入、惰轮、输出轴线的 Z 坐标分别为 −1.90、−13.45、−27.00。',
                  '齿宽 4，压力角 20°，每个中心距比标准值增加 0.05。'),19,30,SUB,728)
    line(72,754,1608,754)
    widths=[157,156,153,212]
    row(74,805,widths,['齿轮对','重合度','顶根余量','中置齿侧最小距'],'head')
    for i,v in enumerate(stats['gears']['pairs']):
        row(74,853+i*48,widths,[('18 → 28','28 → 26')[i],f'{v["contact_ratio"]:.3f}',f'{v["tip_root_mm"]:.3f}',
            f'{v["min_separation_mm"]:.4f} mm'],'tint' if i==0 else 'plain')
    para(76,988,('逐对在一个齿距内取 241 个相位，二维齿廓未相交。',
                 '齿侧距离是在理想中置相位下计算，不是实际负载下的接触间隙。',
                 '齿根过渡、加工公差、润滑及轴向止退均须先核实。'),18,31,SUB,700)
    text(882,820,'台架参考工况',24,INK,'b')
    text(882,877,'220 × 18 / 26  ≈  152.3 rpm',33,BLUE,'en')
    para(882,932,('按 P04 的标称空载转速估算，轮缘空载线速约 0.255 m/s。',
                  '两级效率各假设 90%，按目录效率点 0.42 kgf·cm 换算，',
                  '名义轮缘力约 3.01 N / 对。这是传动估算，不是实测牵引力。',
                  '使用独立 12 V 限流支路，先记空载电流、转速和温升。'),19,33,SUB,724)


def head(stats):
    header(4,'FLOW & OPTICS','独立双阀，气体从鼻端进入、侧后排出','进气支路与排气支路分别制件    /    青色进气，黄色排气')
    a=image('airtop',135,202,793,442)
    call(a(HX-157,0,-16),75,263,'吸气栅')
    call(a(HX-113,0,-16),327,213,'CO₂ 气室')
    call(a(HX-86,-22,-16),398,675,'进气阀')
    call(a(HX-87,22,-16),728,181,'排气阀',True)
    call(a(HX-58,0,-6),966,546,'隔膜泵',True)
    widths=[95,186,126,108]
    row(1062,228,widths,['管段','连接关系','中心线长','容积 mL'],'head')
    for i,(n,r) in enumerate(stats['air']['bends'].items()):
        row(1062,276+i*48,widths,[n,['进气阀 → 气室','气室 → 泵入口','泵出口 → 排气阀','排气阀 → 侧排'][i],
                f'{r["length_mm"]:.2f}',f'{r["ml"]:.3f}'],'tint' if i%2==0 else 'plain')
    para(1062,513,('四段共 150.86 mm，弯管本身约 0.74 mL。',
                 '内径 2.5，最小 R4.5，先试成形弯管或硬质弯头。',
                 '两阀各有两条分离通路。接口贴合不能证明密封，',
                 '换气时间要用带膜、带阀时的流量及整路容积计算。'),18,32,SUB,544)
    line(72,724,1608,724)
    a=image('rear',90,761,606,317)
    call(a(HX-28,41.6,-7.2),77,1059,'压力口')
    text(768,776,'压力井与双光窗',26,INK,'b')
    para(768,839,('Bar02：Ø10.2 安装孔，Ø22.4×10.4 沉台，保留 5.6 厚平面。',
                  '六角对边 16，角部直径约 18；沉台另留工具空间，先用 C05 验证。',
                  '热像机芯：前移至窗后，取消叠加物镜。按点入瞳和 71° 对角视场估算，',
                  f'前窗处光束半径约 {stats["ir_ray_at_front_window_mm"]:.2f}，须用真实入瞳、窗片和护圈复测边角遮挡。',
                  '关泵停摆后再拾音。气体异常和图像用于人工复核，不能凭单个读数判人。'),20,39,SUB,818)
    text(768,1064,'湿区验证：先做无源检漏，工作状态的阀漏、泵保护与回水路径另测。',19,BLUE,'m')


def trials(stats):
    header(5,'FIRST ARTICLES','先试配，再加工传动与舱体','试件全套 5 件    /    独立 STEP 19 件 + 一体叉方案')
    caption(74,196,'A','拆看顺序');caption(904,196,'B','五件接口试片')
    image('expose',67,241,744,459);image('gauges',884,240,697,452)
    text(76,736,'选中「00 B1 台架控制」，用 View 切换，Pitch 抬首，Roll 转轮。',19,SUB,'m')
    text(880,736,'试片只核孔位和配合，打印件不作承力叉、轴承终座或承压件。',19,SUB,'m')
    line(72,790,1608,790)
    steps=[('01','低成本试配',('先打印 C01–C05，检查法兰、孔距、轴承和',
           '压力件六角。量取实件并记录打印收缩，',
           '再向加工方确认孔公差和配合。')),
           ('02','无动力装配',('锚固底架，手转两轮检查全圈与端浮；',
           '先单独试关节与侧线束，再合装探头。',
           '键、销和轴承止退未确认前不带负载。')),
           ('03','分支通电与采气',('轮驱、关节和气路使用独立试验支路。',
           '实测负载、电流、温升、流量和响应时间；',
           '用实测结果决定是否扩展到多节样机。'))]
    for i,(n,title,lines) in enumerate(steps):
        x=74+i*521;text(x,837,n,22,ORANGE,'heavy');text(x+50,837,title,23,INK,'b')
        para(x,890,lines,20,34,SUB,478)
    rect(72,1013,1536,72,WASH,6)
    text(94,1049,f'本轮几何检查：{stats["features"]} 个特征  /  {stats["solids"]} 个闭合实体  /  抬首 29 个角度  /  轮轴 12 个转角  /  齿廓每对 241 个相位。',20,BLUE,'m')


def templates():
    # Absolute dimensions on paper: 6 art units per mm. No screenshot scaling.
    pdf(OUT/'试件'/'B1_接口核对图_A4_1比1.pdf','B1 接口核对图 1:1',True)
    try:
        rect(0,0,1260,1782,PAPER)
        text(76,75,'XUNXI     S1     /     B1      ·      FIT COUPONS',24,BLUE,'heavy')
        text(73,152,'接口试片核对图',48,INK,'b');text(1185,154,'A4    /    1 : 1    /    mm',25,INK,'en','r')
        line(76,205,1184,205,INK,2)
        text(75,259,'按实际大小打印，关闭适应纸张；先量底部 100 mm 标尺。以 STEP 为尺寸依据。',22,SUB,'m')
        b.PROJECTIONS={}
        for code,s in shapes().items():
            curves=TechDraw.projectEx(s,Z)
            b.PROJECTIONS[code]={'blend':[],'outline':[]}
            for group in curves[:5]:
                if group.isNull():continue
                for edge in group.Edges:
                    if edge.Length>.001:
                        pts=edge.discretize(Deflection=.006)
                        b.PROJECTIONS[code]['outline'].append([(q.x,q.y) for q in pts])
            u,v=CENTRES[code];xx,yy=151+6*u,1040-6*v
            b.hlr(code,xx,yy,6,1.68)
            text(xx,638 if code in ('C04','C05') else 1060,code,23,BLUE,'heavy','c')
        line(76,1114,1184,1114)
        for i,(name,msg) in enumerate([
            ('C01','固定法兰 · Ø36.6 中孔 / PCD39.6 / 5×Ø2.4，左侧缺位对应长槽。'),
            ('C02','输出端 · Ø6 中孔 / PCD28.6 / 6×Ø2.26，首孔相对 +X 为 45°。'),
            ('C03','传动轴线 · 由上至下 Ø4.4、Ø3.02、Ø4.04；中心距 11.55、13.55。'),
            ('C04','一、二、三点依次标记 Ø7.95、8.00、8.05。上排沉深 3，下排沉深 2。'),
            ('C05','压力井 · Ø10.2 通孔 / Ø22.4 沉深 10.4，余厚 5.6；验证工具可达性。')]):
            text(78,1171+61*i,name,24,BLUE,'heavy');text(195,1171+61*i,msg,23,INK,'m',limit=985)
        text(76,1507,'打印尺寸检查',24,INK,'b')
        line(80,1585,680,1585,INK,2.1)
        for t in range(11):line(80+60*t,1585,80+60*t,1559 if t%5==0 else 1571,INK,1.8)
        text(80,1620,'0',21,INK,'en');text(380,1620,'50',21,INK,'en','c');text(680,1620,'100 mm',21,INK,'en','c')
        text(800,1574,'实测：__________ mm',23,INK,'m');text(800,1630,'日期：________________',22,SUB,'r')
        text(78,1710,'孔位试配用    /    不作为加工公差或密封指标',19,MUTED,'r')
    finally:end()
    with (OUT/'试件'/'接口中心坐标.csv').open('w',encoding='utf-8-sig',newline='') as f:
        c=csv.writer(f,lineterminator='\n');c.writerow(['试片','局部 X mm','局部 Y mm','孔径 mm','特征'])
        for code,positions,d in [('C01',FIX,2.4),('C02',FACE,2.26)]:
            c.writerow([code,0,0,36.6 if code=='C01' else 6,'中心通孔'])
            for x,y in positions:c.writerow([code,round(x,5),round(y,5),d,'分度孔'])
        for y,d in zip(SHAFT_CENTRES,(4.4,3.02,4.04)):c.writerow(['C03',0,round(y,3),d,'轴线'])
        for x in (-4.5,4.5):c.writerow(['C03',x,13,1.82,'电机固定'])
        for j,d in enumerate(SEAT_DIAMETERS):
            for y,dep in [(8,3),(-8,2)]:c.writerow(['C04',22*(j-1),y,d,f'沉深 {dep}，底孔 Ø5.36'])
        c.writerow(['C05',0,0,10.2,'通孔，沉孔 Ø22.4×10.4'])


def issue():
    _app=QGuiApplication([])  # keep the Qt font engine alive through both PDFs
    b.IMAGES=WORK/'views'
    stats=json.loads((OUT/'checks.json').read_text(encoding='utf8'))
    loads=json.loads((OUT/'loads.json').read_text(encoding='utf8'))
    pdf(OUT/'B1_首件试验手册.pdf','寻息 S1 · B1 首件试验手册')
    try:
        cover();pitch(stats,loads);transmission(stats);head(stats);trials(stats)
    finally:end()
    templates()
    with Image.open(b.IMAGES/'hero.png') as im:
        rgb=im.convert('RGB');rgb.save(OUT/'S1_B1_总成.jpg',quality=95,subsampling=0,optimize=True)
        rgb.thumbnail((512,512));rgb.save(WORK/'thumb.png')
