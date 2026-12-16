# SPDX-License-Identifier: MIT
"""Chinese A3 technical booklet — native text, FreeCAD HLR vector lines,
dimension chains and annotated renders of the same assembly. Uses bundled Qt.
"""
from pathlib import Path
from functools import lru_cache
import json
import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF, QMarginsF, QRectF, Qt
from PySide6.QtGui import (QPdfWriter, QPainter, QPainterPath, QPen, QBrush,
        QGuiApplication, QFont, QFontMetricsF, QImage, QColor, QPageSize, QPageLayout)
import spec

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'.build'
IMAGES=BUILD/'views'
W,H=1680,1188                    # 4 design units = 1 mm on A3 landscape
INK='#102635';SUB='#385364';MUTED='#526E7C';RULE='#C5D3D9';BLUE='#008083'
GOLD='#FFAA36';ORANGE='#E95F0F';PAPER='#FFFFFF';WASH='#F0F5F6';MIST='#E6F4F2'


@lru_cache(None)
def font(size,face):
    family,style={'r':('PingFang SC','Regular'),'m':('PingFang SC','Medium'),
            'b':('PingFang SC','Semibold'),'en':('Avenir Next','Demi Bold'),
            'heavy':('Avenir Next','Bold'),'num':('DIN Alternate','Bold'),
            'code':('Menlo','Regular')}[face]
    f=QFont(family);f.setStyleName(style);f.setPixelSize(size)
    return f


def text(x,y,s,size=21,color=INK,face='r',align='l',limit=None):
    f=font(size,face);metrics=QFontMetricsF(f)
    width=metrics.horizontalAdvance(s)
    if limit is not None and width>limit+.1:
        print(f'Width alert: {s} ({width:.1f} > {limit})')
    low=x-({'r':1,'c':.5,'l':0}[align])*width
    p.setFont(f);p.setPen(QColor(color))
    p.drawText(QPointF(low,y+(metrics.ascent()-metrics.descent())*.5),s)
    return width


def para(x,y,lines,sz=21,dy=34,colour=SUB,width=None):
    for j,s in enumerate(lines):text(x,y+dy*j,s,sz,colour,'r',limit=width)


def rect(x,y,w,h,c,r=0):
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(QBrush(QColor(c)))
    p.drawRoundedRect(QRectF(x,y,w,h),r,r)


def poly(pts,c,thick=1.35,dash=False):
    pen=QPen(QColor(c));pen.setWidthF(thick)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap);pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    if dash:pen.setDashPattern([7,5,1,5])
    p.setPen(pen);p.setBrush(Qt.BrushStyle.NoBrush)
    path=QPainterPath(QPointF(*pts[0]))
    for a in pts[1:]:path.lineTo(*a)
    p.drawPath(path)


def line(x0,y0,x1,y1,c=RULE,thick=1.35,dash=False):poly([(x0,y0),(x1,y1)],c,thick,dash)


def disk(x,y,r,c):
    p.setBrush(QColor(c));p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(x,y),r,r)


def call(target,x,y,label,right=False,colour=BLUE):
    """A leader entering from the left, or from a right-aligned label."""
    tx,ty=target;sgn=-1 if right else 1
    width=text(x,y,label,19,INK,'m','r' if right else 'l')
    a=x+sgn*(width+10)
    b=a+sgn*max(10,abs(tx-a)*.42)
    poly([(a,y),(b,y),(tx,ty)],colour,1.45)
    disk(tx,ty,5,PAPER);disk(tx,ty,3.05,colour)


def caption(x,y,key,label):
    w=text(x,y,key,18,BLUE,'heavy')
    line(x+w+15,y-10,x+w+15,y+10,RULE,2)
    text(x+w+30,y,label,23,INK,'b')


def image(name,left,top,width,height):
    im=QImage(str(IMAGES/(name+'.png')))
    assert not im.isNull(),name
    scale=min(width/im.width(),height/im.height())
    w,h=im.width()*scale,im.height()*scale
    x,y=left+(width-w)*.5,top+(height-h)*.5
    p.drawImage(QRectF(x,y,w,h),im)
    data=json.loads((IMAGES/(name+'.json')).read_text())
    a,b,c,d=data['rotation']
    rot=np.array([[1-2*(c*c+d*d),2*(b*c-d*a),2*(b*d+c*a)],
                  [2*(b*c+d*a),1-2*(b*b+d*d),2*(c*d-b*a)],
                  [2*(b*d-c*a),2*(c*d+b*a),1-2*(b*b+c*c)]])
    def project(px,py,pz):
        u,v,z=(np.array((px,py,pz))-data['center'])@rot
        s=w/data['width']
        if data['persp']:s*=data['dist']/(data['dist']-z)
        return x+w/2+s*u,y+h/2-s*v
    return project


def header(page,code,title,detail):
    writer.newPage();rect(0,0,W,H,PAPER)
    for xx in (72,84):poly([(xx+8,36),(xx,47),(xx+8,58)],ORANGE,4)
    text(114,47,'XUNXI     /     S1',19,INK,'heavy')
    text(297,47,code,18,BLUE,'en')
    text(70,104,title,43,INK,'b')
    text(1608,105,detail,20,MUTED,'m','r')
    line(72,149,1608,149,INK,1.6)
    line(72,1119,1608,1119,RULE,1.4)
    text(72,1153,'寻息 S1    /    地震搜救用两栖仿生蛇',18,SUB,'m')
    text(835,1153,'概念设计    ·    名义尺寸    ·    样机验证前',17,MUTED,'r','c')
    text(1608,1153,f'S1–A      /      0{page}    ·    06',17,INK,'en','r')


def hlr(name,cx,cy,scale,thin=1.1):
    """Draw only visible (G0, holes, silhouette, then smooth) TechDraw edges."""
    geom=PROJECTIONS[name]
    p.setBrush(Qt.BrushStyle.NoBrush)
    for group,colour,w in [('blend','#8FA3AE',.52),('outline',INK,1.)]:
        pen=QPen(QColor(colour));pen.setWidthF(w*thin);pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen);path=QPainterPath()
        for pts in geom[group]:
            path.moveTo(cx+scale*pts[0][0],cy-scale*pts[0][1])
            for a,b in pts[1:]:path.lineTo(cx+a*scale,cy-b*scale)
        p.drawPath(path)


def arrow(x,y,dx,dy):
    path=QPainterPath(QPointF(x,y))
    path.lineTo(x+dx*11-dy*3.2,y+dy*11+dx*3.2)
    path.lineTo(x+dx*11+dy*3.2,y+dy*11-dx*3.2);path.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(BLUE));p.drawPath(path)


def hdim(left,right,start,y,label):
    sign=1 if y>start else -1
    for x in (left,right):line(x,start,x,y+sign*8,BLUE,1.0)
    line(left,y,right,y,BLUE,1.2);arrow(left,y,1,0);arrow(right,y,-1,0)
    text((left+right)/2,y-16,label,19,BLUE,'en','c')


def vdim(top,bottom,start,x,label):
    for y in (top,bottom):line(start,y,x+(8 if x>start else -8),y,BLUE,1.)
    line(x,top,x,bottom,BLUE,1.2);arrow(x,top,0,1);arrow(x,bottom,0,-1)
    p.save();p.translate(x-15,(top+bottom)*.5);p.rotate(-90)
    text(0,0,label,19,BLUE,'en','c');p.restore()


def cover():
    rect(0,0,W,H,INK)
    image('front',0,0,W,1087)
    for i in (79,95):poly([(i+10,66),(i,80),(i+10,94)],GOLD,5)
    text(126,80,'XUNXI     /     RESCUE ROBOTICS',22,GOLD,'heavy')
    text(74,174,'寻息 S1',94,PAPER,'b')
    text(82,266,'地震搜救用两栖仿生蛇',37,'#EAF3F5','m')
    text(530,819,'穿过碎石与积水，把可复核的生命线索带回地面。',34,PAPER,'m')
    line(532,869,1598,869,'#7B98A8',1.1)
    for x,n,unit,caption_ in [(533,'1816','mm','直列全长'),(889,'10 + 5','','偏航轴 + 俯仰轴'),
                               (1260,'84 × 82','mm','陆地外廓宽 × 高')]:
        w=text(x,935,n,59,PAPER,'num')
        text(x+w+15,946,unit,23,GOLD,'en')
        text(x+1,1002,caption_,22,'#D4E2E9','r')
    rect(0,1086,W,102,'#0C1D2A')
    text(80,1135,'概念设计图册    /    机构、传感与样机校核',23,PAPER,'m')
    text(1600,1135,'FREECAD     26.3           /           REV   A           /           01    ·    06',18,'#A9C4D1','en','r')
    text(840,1135,'github.com/khakhasshi/Xunxi-S1',18,'#BAD1DA','en','c')


def general():
    header(2,'GENERAL ARRANGEMENT','总体布置与直列尺寸','单位 mm    /    A3 原尺寸打印    /    上方两视图 1 : 5')
    sc=.8;x0=87.;xj=x0+spec.NOSE*sc;xt=xj+(spec.N-1)*spec.PITCH*sc;end=xt+spec.TIP*sc
    t=338.;s=524.
    hdim(x0,end,300,200,f'{spec.LENGTH:g}')
    for u,v,label in [(x0,xj,'164'),(xj,xt,f'14 × {spec.PITCH:g} = {14*spec.PITCH:g}'),(xt,end,'196')]:
        hdim(u,v,300,262,label)
    for suffix,y in [('top',t),('side',s)]:
        hlr('head'+suffix,xj,y,sc,.96)
        for j,axis in enumerate(spec.PATTERN):
            x=xj+j*sc*spec.PITCH
            hlr(axis+suffix,x,y,sc,.96)
            hlr(('drive' if j+1 in spec.DRIVES else 'case' if j+1<spec.N else 'tail')+suffix,x,y,sc,.96)
        line(x0-12,y,end+10,y,BLUE,.65,True)
    vdim(t-42*sc,t+42*sc,end+6,1591,'84')
    vdim(s-39*sc,s+43*sc,end+6,1591,'82')
    for j,axis in enumerate(spec.PATTERN):
        x=xj+j*sc*spec.PITCH
        col=ORANGE if axis=='P' else BLUE
        line(x,t+30,x,386,col,1.1);disk(x,393,4.1,col)
        text(x,416,f'J{j+1:02d}',16,col,'heavy','c')
    text(90,418,'俯视',18,MUTED,'m')
    for n in spec.DRIVES:
        x=xj+(n-.5)*sc*spec.PITCH
        rect(x-25,441,50,28,'#FFF0E3',5);text(x,455,f'B{n:02d}',16,ORANGE,'heavy','c')
        line(x,469,x,487,ORANGE,1.8)
    text(90,598,'侧视',18,MUTED,'m')
    disk(229,598,5,BLUE);text(245,598,'偏航  × 10   /   局部 Z 轴',19,SUB,'m')
    disk(553,598,5,ORANGE);text(569,598,'俯仰  × 5   /   局部 Y 轴',19,SUB,'m')
    text(862,598,'B 标记：轮驱节 × 4',18,ORANGE,'m')
    text(1605,598,'H00 探头    →    B01–B14 脊节    →    T15 尾鳍',19,SUB,'m','r')
    line(72,638,1608,638)
    caption(78,679,'A','裸机正视   1 : 2');caption(502,679,'B','装鞍正视   1 : 2')
    caption(942,679,'C','相邻关节与轮窝   1 : 1.5')
    line(461,672,461,1014);line(898,672,898,1014)
    for mid,view,half,upper in [(241,'dry',42,39),(669,'wet',56,59)]:
        y=904 if view=='wet' else 884
        hlr(view,mid,y,2,1.28)
        hdim(mid-half*2,mid+half*2,y-upper*2-5,752,f'{2*half}')
        vdim(y-upper*2,y+86,mid+half*2+9,mid+half*2+69,f'{upper+43}')
    left,y,scale=1112,862,4/1.5
    front=left+spec.PITCH*scale
    for x,n in [(left,'Yside'),(left,'caseside'),(front,'Pside')]:hlr(n,x,y,scale,1.45)
    for x in (left,front):line(x,y-114,x,y+115,BLUE,.83,True)
    line(1005,y,1506,y,BLUE,.83,True)
    hdim(left,front,y-105,734,f'{spec.PITCH:g}')
    line(1025,y+43*scale,1500,y+43*scale,MUTED,.9)
    call((left+scale*spec.PITCH/2, y+41*scale),1576,1010,'被动轮 Ø23',True)
    rect(72,1043,1536,55,WASH,5)
    text(92,1070,'通道评估',19,BLUE,'b')
    text(215,1070,'图示宽高只适用于直列。弯道还要给关节扫掠、侧摆、碎石和尾缆留余量；不能据此认定可穿过同尺寸孔洞。',19,SUB,'r',limit=1350)


def probe():
    header(3,'SENSING HEAD','探头：先找空气异常，再交叉复核','H00    /    双光窗、双拾音与独立采气通道')
    caption(74,193,'A','外部接口');caption(874,193,'B','舱内布置与气路')
    line(833,183,833,680)
    a=image('head',189,257,528,380)
    call(a(-162.8,13,5.5),76,342,'长波热像')
    call(a(-162,-13,5.5),76,570,'低照相机')
    call(a(-162,0,-16),135,659,'进气栅')
    call(a(-114,-41,-6),774,620,'拾音护网',True)
    call(a(-81,-41,-7),787,513,'水听器',True)
    call(a(-73,-41,13),787,276,'反光护舷',True)
    b=image('exploded',991,200,500,500)
    call(b(-78,-15,116),1605,243,'防护盖',True)
    call(b(-105,-10,62),873,296,'主控板')
    call(b(-100,-10,10),871,390,'CO₂ 气室')
    call(b(-66,-8,10),1605,498,'抽气泵',True)
    call(b(-59,-37,-56),1605,651,'下舱体',True)
    line(72,713,1608,713)
    caption(74,756,'C','流通式采样')
    image('sniff',73,782,660,257)
    text(74,1071,'滤栅和疏水膜  →  常闭阀  →  气室  →  泵  →  排气阀',21,BLUE,'m')
    for y,n,title,rows in [
        (770,'01','停驻取样',('先在洁净空气中记录基线，再在多个缝口等时抽气，比较 CO₂、',
                             '温湿度和气流。粉尘堵膜、通风或燃烧都可能改变读数。')),
        (892,'02','停泵静听',('停电机并关泵，监听呼喊与敲击。低照相机和 8–14 μm 热像',
                             '使用独立光窗；热像只能看到暴露表面，不能穿透混凝土。')),
        (1014,'03','保留疑点',('回传时间、缆长、关节姿态和原始片段，标记重访位置。由救援',
                              '人员复核；有异常不能直接判定存活，未发现异常也不能排除。'))]:
        text(815,y,n,23,ORANGE,'heavy');text(871,y,title,24,INK,'b')
        para(871,y+37,rows,20,31,SUB,732)


def mechanism():
    header(4,'JOINTS & GROUND MOTION','陆地：狭缝轮驱、侧摆与抬首','共用单轴结构    /    每 3 轴为一组：偏航、俯仰、偏航')
    for x,key,title in [(74,'A','单轴驱动分解'),(605,'B','一节两端的轴向'),(1130,'C','主动轮总成')]:
        caption(x,196,key,title)
    a=image('hinge',96,236,429,337)
    b=image('module',591,248,496,331)
    c=image('drive',1140,248,421,332)
    call(a(0,0,81),81,273,'执行器')
    call(a(-56,-6,0),78,543,'中空轴')
    call(b(0,0,36.2),606,273,'偏航')
    call(b(spec.PITCH,-36,0),1074,555,'俯仰',True)
    call(c(spec.PITCH*1.5,0,7.5),1130,271,'立式电机')
    call(c(spec.PITCH*1.5,-22,-41),1595,564,'Ø32 主动轮',True)
    for x,title,rows in [
        (75,'限角铰链',('叉耳夹持中空轴，后节舌座容纳减速执行器。',
                    'Ø8 通道预留软线。挡砂环与轴封分开布置，',
                    '转接线的弯曲半径和密封预压须实测。')),
        (605,'头到尾的侧向行波',('10 个偏航轴依次摆动；陆地预设幅值 31°，',
                    '相邻偏航轴相差 36°。俯仰轴用于抬头和',
                    '调整支点，偏航 / 俯仰限幅 ±38° / ±28°。')),
        (1130,'窄缝收直，滚轮牵引',('B02、06、10、14 的 4 对主动轮用直角减速',
                    '盒传动，其余 10 对被动轮纵向滚动、横向',
                    '抗滑。轮面比滑靴低 4 mm，须试验轮窝抗堵。'))]:
        text(x,627,title,24,INK,'b');para(x,672,rows,20,32,SUB,465)
    line(72,787,1608,787)
    a=image('raise',100,811,624,282)
    ax,ay=a(-spec.NOSE*0.882948,0,(spec.PITCH+spec.NOSE)*.469472)
    bx,by=a(spec.PITCH,0,-43)
    line(ax-22,by,724,by,MUTED,1.2);vdim(ay,by,ax-4,91,'168.8')
    call(a(spec.PITCH,0,0),713,932,'J02 支点',True)
    text(804,844,'抬首几何与载荷估算',27,INK,'b')
    text(804,899,'43 + (164 + 104) × sin 28° ≈ 168.8 mm',32,BLUE,'en')
    para(804,955,('这是直身支撑时鼻端中心的离地高度，不是可翻越的台阶高度。',
                  '假设头部 0.48 kg、首节 0.38 kg，质心力臂分别为 187、52 mm，',
                  '则 J02 水平静态力矩约 1.07 N·m。按 2 倍初筛取 ≥2.15 N·m，',
                  '选型仍需计入缆绳拖力、冲击、热降额和堵转保护。'),20,35,SUB,796)


def water():
    header(5,'SHALLOW WATER','浅水：预装浮力鞍，逐段加大摆幅','有缆水面与浅水方案    /    未核定潜深、推力或航速')
    rect(72,177,1536,415,'#EAF4F5',8)
    image('wet',87,190,1050,387)
    text(1180,238,'尾部驱动水流',29,INK,'b')
    text(1180,303,'7° → 34°',45,BLUE,'num')
    para(1180,367,('10 个偏航轴从头到尾依次增幅，',
         '相邻轴相差 40°；垂直柔鳍随尾部',
         '侧摆拨水。水用浮力鞍须在进入',
         '积水前安装，通道外廓随之增大。'),21,36,SUB,401)
    caption(75,639,'A','闭孔浮力鞍');caption(872,639,'B','尾缆与水下感知')
    line(830,635,830,1090)
    a=image('saddle',70,674,324,354)
    call(a(52,0,111),77,697,'浮力鞍')
    text(417,709,'14 × 116.5 cm³',35,BLUE,'num')
    para(417,768,('仅计 F01 鞍体，完全浸没时',
                 '增加约 1.63 L 的排水体积。',
                 '若泡材密度为 120 kg/m³，',
                 '扣除其自重后，淡水净增浮力',
                 '约等于承托 1.44 kg 的重量。'),20,36,SUB,384)
    para(77,1021,('此值未扣鞍脚、紧固件与拖缆负浮力。装缆称重、测排水量，再调整浮材',
                  '位置，检查头部吃水、侧倾回正和单舱进水后的状态。'),19,34,SUB,733)
    a=image('rear',907,655,651,281)
    tail=(spec.N-1)*spec.PITCH
    call(a(tail+159,-2.4,20),1600,688,'柔性尾鳍',True)
    call(a(tail+188,0,0),1599,899,'尾缆座',True)
    para(876,954,('入水前停泵并关闭进、排气阀。浸水触点与静压信号用于联锁，',
                  '水下依靠可见光和停摆后的水听信号；出水排残液、确认膜已干',
                  '并重测基线后再采气。缆座沿鳍的中性面出线，岸端供电与回传，',
                  '单独承力芯承担回收载荷。图中显示封帽，作业长缆未画出。'),20,35,SUB,730)


def verify():
    header(6,'USE & VALIDATION','模型操作与样机验证','FreeCAD 26.3    /    原生变量集与放置表达式    /    无需运行宏')
    caption(74,197,'A','如何调姿和拆看');caption(881,197,'B','本轮校核范围')
    para(75,260,('打开 Xunxi_S1.FCStd，单击树顶的「00 姿态控制」，在下方',
                 '「数据」属性中操作。切换后若机身超出画面，按 V 再按 F 适配。'),21,35,SUB,735)
    for i,(field,desc) in enumerate([('Mode','切换探路、直列、陆地、浅水、探孔和手动。'),
            ('Phase','陆地 / 浅水下输入 0° 到 360°，分步查看行波。'),
            ('Swing · Lift','分别修改陆地侧摆幅值与探路抬首角。'),
            ('Inspect','查看探头、气路、传动或单个 B02 主动轮组。'),
            ('WheelAngle','转动 4 对主动轮，只示转角，不折算里程。'),
            ('Floats','随浅水姿态显示，或强制装上 / 卸下。')]):
        y=347+i*37;line(76,y-19,800,y-19)
        text(78,y,field,19,BLUE,'en');text(255,y,desc,19,INK,'r',limit=550)
    text(76,581,'逐轴调节：选择手动，再到「01 逐轴角度」编辑各轴。相邻件会随动。',19,MUTED,'m')
    line(837,192,837,593)
    data=[('16','刚性分段'),(str(CAD['features']),'可选特征'),(str(CAD['solids']),'封闭实体'),(str(AUDIT['poses']),'姿态样本')]
    for k,(n,s) in enumerate(data):
        x=886+k*179
        text(x,268,n,48,BLUE,'num');text(x,321,s,19,SUB,'m')
    para(883,381,('重新打开 FCStd 并切换 6 种姿态；STEP 按装鞍直列姿态导出，',
                 '回读包络 1816 × 112 × 102 mm。检查头、脊节和尾部内部实体，',
                 '在 0°、±15°、±28°、±38° 检查同构铰链，未见正体积重叠。',
                 '陆地和浅水每 5° 取一个相位，另加 3 个静态姿态。非相邻分段',
                 '的有向包围盒均分离。此检查未覆盖任意手动组合、线束、弹性',
                 '形变或接触载荷，也不等于整机防水或现场通行验证。'),20,35,SUB,724)
    line(72,627,1608,627);caption(74,667,'C','建议的样机顺序')
    for i,(a,b,rows) in enumerate([
        ('01','单轴与三节试验台',('先做一组偏航–俯仰–偏航，验证 Ø46.1 × 36.6',
            '执行器包络、过线、限流、温升和砂尘循环。',
            '压盖、键齿、轴承、轴封与鞍扣需补装配公差。')),
        ('02','气路与已知源验证',('实测带膜流量与阶跃响应。例：若整路有效体积',
            '10 mL、流量 0.20 L/min，换气 5 倍约 15 s；',
            '还须量测滞后、串气及误报，不用固定阈值判人。')),
        ('03','整机、浅池与拖缆',('先检漏再入浅池，带缆测吃水、回正与推进。',
            '在可控碎石槽验证侧摆、倒退和回收；复测压降、',
            '通信中断、缆绳卡滞及失电关阀等故障工况。'))]):
        x=76+i*520
        text(x,732,a,22,ORANGE,'heavy');text(x+50,732,b,24,INK,'b')
        para(x,787,rows,19,33,SUB,495)
    rect(72,914,1536,177,WASH,6)
    text(99,952,'器件与方法依据',22,INK,'b')
    text(99,1002,'器件按安装空间预留，尚未定型。',18,MUTED,'r')
    text(99,1040,'完整资料链接见项目 README。',18,MUTED,'r')
    text(99,1070,'© 2026 khakhasshi et al.  /  CC BY 4.0',15,SUB,'en')
    for k,ref in enumerate(['[1]   Gas Sensing Solutions  /  SprintIR-R：流通式 NDIR，参考量程 0–5%。',
            '[2]   Teledyne FLIR  /  Lepton 3.5：160 × 120，8–14 μm，光学芯约 12.7 × 11.8 × 7.2 mm。',
            '[3]   Sensors 18 (2018), 852  /  doi:10.3390/s18030852：废墟下气体、热像和声学联合检测先导研究。']):
        text(516,959+44*k,ref,18,SUB,'r',limit=1060)


if __name__=='__main__':
    PROJECTIONS=json.loads((BUILD/'projections.json').read_text())
    AUDIT=json.loads((BUILD/'audit.json').read_text())
    CAD=json.loads((BUILD/'cad.json').read_text())
    app=QGuiApplication([])
    target=BUILD/'S1.pdf'
    writer=QPdfWriter(str(target));writer.setResolution(254)
    writer.setTitle('寻息 S1 | 地震搜救用两栖仿生蛇 · 概念设计图册')
    writer.setAuthor('khakhasshi and Xunxi S1 contributors');writer.setCreator('FreeCAD + Qt / Xunxi S1')
    writer.setPdfVersion(QPdfWriter.PdfVersion.PdfVersion_1_6)
    layout=QPageLayout(QPageSize(QPageSize.PageSizeId.A3),QPageLayout.Orientation.Landscape,
                       QMarginsF(0,0,0,0),QPageLayout.Unit.Millimeter)
    layout.setMode(QPageLayout.Mode.FullPageMode);writer.setPageLayout(layout)
    p=QPainter(writer);p.scale(writer.width()/W,writer.height()/H)
    p.setRenderHint(QPainter.RenderHint.Antialiasing,True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,True)
    try:
        for page in (cover,general,probe,mechanism,water,verify):page()
    finally:p.end()
    del p,writer
    target.replace(ROOT/'S1_设计图册.pdf')
    with Image.open(IMAGES/'front.png') as front:
        thumb=front.convert('RGB')
        thumb.thumbnail((512,512),Image.Resampling.LANCZOS)
        thumb.save(BUILD/'thumbnail.png')
    with Image.open(IMAGES/'hero.png') as hero:
        hero.convert('RGB').save(ROOT/'S1_总览.jpg',quality=96,subsampling=0,optimize=True)
