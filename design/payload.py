# SPDX-License-Identifier: MIT
# Mechanical design: CERN-OHL-P-2.0 (see NOTICE.md).
"""Front sensor pod, intake/outlet train and cable-carrying caudal foil."""
from functools import lru_cache
from math import cos, sin, pi
import FreeCAD as App
import Part
from parts import (Kit, X, Z, Y, O, V, T, R, block, cyl, ring, prism, loft,
                   moved, flip, pair, socket, fillet, chevron)
from spec import LAND, NOSE, TIP


def badge(kit):
    kit.add('H10','背部示位面板','ink',block(-119,-56,-17,17,36,38.1,5,'z',.78),
            '防护压片 · 运行标识与状态窗','cover')
    kit.add('H11','定位脉冲窗','light',
            [block(x,x+2.6,-10.8,10.8,38.1,38.8,1.15,'z',.23) for x in (-69,-64)],
            '青色状态 LED 双窗 · 仅示安装位置','cover',2)
    kit.add('H12','寻向标','safety',
            [chevron(-115,11,5.2,3,38.1,38.6),chevron(-109.8,11,5.2,2.6,38.1,38.6)],
            '双箭指向采样端','cover',2)
    # Stencil numerals on the instrument spine, extruded like rubber markings.
    s1=[(-101,10),(-88,10),(-88,6.7),(-97.6,6.7),(-97.6,1.7),(-88,1.7),
        (-88,-10),(-101,-10),(-101,-6.7),(-91.5,-6.7),(-91.5,-1.7),(-101,-1.7)]
    one=[(-84.8,6),(-80.8,10),(-77,10),(-77,-10),(-80.8,-10),(-80.8,5.6),(-84.8,2)]
    kit.add('H13','S1 机型铭牌','chalk',[prism(p,38.1,38.65) for p in (s1,one)],
            '浅色凸字','cover')
    kit.add('H14','背甲反光带','chalk',
            [block(x,x+3.65,-20,20,36,36.55,1.8,'z') for x in (-135,-129.5)],
            '低照度反光定位','cover',2)
    kit.add('H15','舱盖内六角','titan',[socket(x,y,36,2.38,1.34)
            for x in (-124,-87,-47) for y in (-21,21)],'M3 · 仅建头部','cover',6)


def optics(kit):
    # A recessed instrument face keeps the flexible rim foremost on impact.
    rim = loft([(-NOSE,75,60,12),(-160,81,66,14),(-148,84,70,16)],ruled=True)
    opening = block(-170,-140,-35,35,-27,27,11)
    kit.add('H20','鼻端防撞唇','rubber',rim.cut(opening),
            'TPU · 双光窗与采气栅均缩在唇缘后方','mask')
    kit.add('H21','前舱保险圈','orange',block(-148,-144.5,-42,42,-35,35,16,'x',.6).cut(opening),
            '高可视快拆护圈','mask')
    kit.add('H22','前舱隔水垫','ink',block(-144.5,-142,-39,39,-33,33,14,'x',.4).cut(opening),
            '柔性密封界面','mask')
    mask = block(-161.5,-142,-34.96,34.96,-26.96,26.96,11,'x',.85)
    mask = mask.cut([cyl(10.75,-165,-140,y,5.5,'x') for y in (-13,13)] +
                    [block(-165,-140,-19,19,-22,-10,4.3)])
    kit.add('H23','前置仪表隔板','graphite',mask,'双 Ø21.5 光轴通孔及独立气道','mask')
    kit.add('H24','防眩灯座','black',
            [block(-162.12,-161.5,y-3.1,y+3.1,-6.8,15.2,2.9) for y in (-29.6,29.6)],
            '窄角照明隔光条','mask',2)
    kit.add('H25','双侧分段照明','lamp',
            [block(-162.76,-162.12,y-1.92,y+1.92,z,z+5.1,1.6,'x',.22)
             for y in (-29.6,29.6) for z in (-4.88,1.68,8.24)],
            '可调白光 LED · 浑水中降低回散射','mask',6)
    # An annular pressure lip and separate windows; LWIR must not use ordinary glass.
    for is_rgb, y, code in ((True,-13,'V'),(False,13,'I')):
        band = '低照可见光' if is_rgb else '长波热像'
        kit.add(code+'01',band+'镜筒','black',ring(10.69,9.5,-161.5,-134,y,5.5,'x',.36),
                '防串光镜筒 · 窗口与内芯分离','optics')
        kit.add(code+'02',band+'压圈','steel' if is_rgb else 'ir',
                ring(12.18,9.5,-163.07,-161.5,y,5.5,'x',.4),
                '前拆式弹性压圈 · 避让防撞唇','optics')
        kit.add(code+'03',band+'内环','aqua' if is_rgb else 'gold',
                ring(9.47,8.25,-162.53,-160.8,y,5.5,'x',.18),
                '密封及光路识别环','optics')
        kit.add(code+'04',band+'光窗','lens' if is_rgb else 'ge',
                cyl(8.23,-162.14,-160.1,y,5.5,'x',.34),
                '增透耐刮玻璃' if is_rgb else '8–14 µm 镀膜锗窗 · 独立标定透过率','optics')
        kit.add(code+'05',band+'物镜','blue' if is_rgb else 'ir',
                cyl(6.75,-159.72,-150.5,y,5.5,'x',1.64),'光学模组前端占位','optics')
        kit.add(code+'06',band+'机芯','titan',
                block(-150.4,-134.2,y-6.5,y+6.5,-.5,11.5,1.2),
                '微型低光成像芯' if is_rgb else '参考 Lepton 3.5 · 含插座与机械适配余量','optics')
        kit.add(code+'07',band+'接口板','pcb',
                block(-134,-131.8,y-10.75,y+10.75,-5.25,16.25,2.3),'图像板卡占位','optics')
    kit.add('H26','浸水触点','gold',[cyl(1.9,-162.36,-161.5,y,-15.5,'x',.28) for y in (-25,25)],
            '冗余浸水判断 · 与压力信号交叉校验','mask',2)
    bolts = [moved(socket(0,0,0,1.6,.92), T(V(-161.5,y,20),R(Y,-90))) for y in (-22.5,22.5)]
    kit.add('H27','仪表板紧固件','alloy',bolts,'前盖螺钉头部示意','mask',2)


def sniff(kit):
    grid = block(-162.48,-160.36,-18.95,18.95,-21.95,-10.05,4.26,'x',.24)
    grid = grid.cut([block(-164,-159,y-.8,y+.8,-19.53,-12.47,.75)
                     for y in range(-15,16,3)])
    kit.add('G01','吸气栅 · 11 槽','steel',grid,'可拆冲洗不锈钢粗滤网','sniff')
    kit.add('G02','疏水尘膜','black',block(-159.9,-159,-18.9,18.9,-21.9,-10.1,4.2),
            '可换 ePTFE · 湿膜会堵气，不能代替隔水阀','sniff')
    cup = block(-159,-137,-18.9,18.9,-21.9,-10.1,4.2)
    cup = cup.cut([block(-160,-139,-17.5,17.5,-20.6,-11.4,3.1),cyl(1.6,-140,-136,0,-16,'x')])
    kit.add('G03','进气集流腔','titan',cup,'独立湿区 · 向后收束到 Ø3.2 气道','sniff')
    kit.add('G04','常闭进气阀','aqua',block(-133,-121,-7,7,-23,-9,2.4,'x',.7),
            '失电关断 · 与泵联锁，参数待选型','sniff')
    kit.add('G05','流通式 CO₂ 检测仓','alloy',cyl(13,-115,-85,0,-16,'x',1.46),
            'Ø26 × 30 布局包络 · 参考 SprintIR-R 0–5%，气嘴需二次适配','sniff')
    kit.add('G06','气室隔振带','aqua',
            [ring(13.86,13.02,x,x+3.6,0,-16,'x',.24) for x in (-112,-92)],
            '硅胶套 · 两端柔性承托','sniff',2)
    kit.add('G07','后置微型抽气泵','titan',cyl(9.35,-77,-55,0,-16,'x',1.08),
            '隔膜泵空间 · 需带膜实测流量、噪声与压差','sniff')
    kit.add('G08','排气转接座','graphite',block(-52,-42,-4,4,-20,-9,1,'*'),
            '转接至右侧后方排气，避开鼻端','sniff')
    kit.add('G09','常闭排气阀','aqua',cyl(5.7,19,34,-47,-13,'y',.68),
            '入水前切断；出水排残液后复测气路','sniff')
    kit.add('G10','侧后向排气嘴','titan',ring(5.8,2.06,34,40,-47,-13,'y',.3),
            '机头侧后部 · 防止样气短路','sniff')
    kit.add('G11','排气嘴护圈','alloy',ring(6.85,3.25,40,41.42,-47,-13,'y',.37),
            '排水 / 检修口','sniff')
    kit.add('G12','微型采气管','hose',
            [ring(2.62,1.6,a,b,0,-16,'x') for a,b in ((-137,-133),(-121,-115),(-85,-77),(-55,-52))]
            + [ring(2.62,1.6,4,19,-47,-13,'y')],
            'ID 3.2 · 气路接口示意，传感器、泵及阀内部流道简化','sniff',5)
    kit.add('G13','温湿度与压力补偿','pcb',block(-132,-122,7,9,-21,-11,1.2,'y'),
            '集成于进气阀侧的温湿度、压力检测板占位','sniff')


def port_holes(x,z,rad=4.4):
    points = [(x,z)]
    for i in range(6):
        points.append((x+rad*cos(i*pi/3),z+rad*sin(i*pi/3)))
    return points


def acoustic(kit):
    covers, mics, rings = [], [], []
    for side in [-1,1]:
        a,b = sorted((side*38.7,side*41.25))
        cover = cyl(7.42,a,b,-114,-6,'y',.42)
        cover = cover.cut([cyl(1.12,a-1,b+1,x,z,'y') for x,z in port_holes(-114,-6)])
        covers.append(cover)
        a,b = sorted((side*40,side*41.4))
        rings.append(ring(9.2,7.48,a,b,-114,-6,'y',.25))
        a,b = sorted((side*32.2,side*38.67))
        mics.append(cyl(7.36,a,b,-114,-6,'y'))
    kit.add('A01','左右拾音护网','alloy',covers,'防水透声膜前护罩 · 7 孔','ports',2)
    kit.add('A02','拾音口密封圈','black',rings,'侧向双通道 · 电机和泵停转后监听','ports',2)
    kit.add('A03','隔振拾音器','rubber',mics,'双 MEMS 麦克风封装占位','ports',2)
    kit.add('A04','水听器声窗','tread',cyl(9.75,-41,-32,-81,-7,'y',.42),
            '柔性灌封压电声窗 · 泵和摆动停止后被动监听','ports')
    kit.add('A05','水听器压环','aqua',ring(11.24,9.85,-41.3,-40,-81,-7,'y',.3),
            '水声识别标记','ports')
    kit.add('A06','静压隔膜','titan',cyl(9.75,32,41,-81,-7,'y',.38),
            '浅水表压与浸水触点互校 · 无深度额定值','ports')
    kit.add('A07','静压窗压环','steel',ring(11.24,9.85,40,41.3,-81,-7,'y',.3),
            '耐腐环形压盖','ports')


@lru_cache(None)
def head():
    kit = Kit()
    outer = block(-142,-LAND,-40,40,-36,36,16,'x',2.85)
    cavity = block(-144,-35.25,-36.6,36.6,-32.6,32.6,12.7,'x')
    case = outer.cut(cavity)
    lower = case.common(block(-150,-30,-45,45,-40,5))
    lower = lower.cut([cyl(7.5,-42,42,-114,-6,'y'),cyl(9.8,-42,42,-81,-7,'y'),
                       cyl(5.86,30,42,-47,-13,'y')])
    kit.add('H01','探头下壳','graphite',lower,'两侧贯通拾音、水听、压力及排气口','housing')
    kit.add('H02','探头上盖','safety',case.common(block(-150,-30,-45,45,6.4,40)),
            '橙色圆肩快拆盖 · 隐藏本组可查看内部','cover')
    kit.add('H03','探头分舱密封','rubber',case.common(block(-150,-30,-45,45,5,6.4)),
            '1.4 硅胶垫 · 压紧结构待定','housing')
    kit.add('H04','两侧护舷','rubber',
            [block(-132,-43,y,y+1.45,9.2,18.6,4.5,'y',.41) for y in (-41.45,40)],
            '抗刮护舷 · 不高出防撞圈','cover',2)
    kit.add('H05','侧向反光轨','chalk',
            [block(-121,-70,y,y+.48,12.42,15.38,1.42,'y') for y in (-41.93,41.45)],
            '横向定位反光条','cover',2)
    kit.add('H06','侧向指示灯','light',
            [block(-64,-50,y,y+.48,12.42,15.38,1.42,'y') for y in (-41.93,41.45)],
            '采样状态指示','cover',2)
    kit.add('H07','前颏滑靴','tread',
            [block(-137,-39,y-4,y+4,-40.8,-36,2.2,'y',.65) for y in (-15.7,15.7)],
            '左右耐磨滑条 · 保护进气栅','housing',2)
    kit.add('H08','腹侧滑板','ink',block(-132,-45,-10,10,-38,-36,6,'z',.62),
            '可更换滑板','housing')
    badge(kit)
    optics(kit)
    acoustic(kit)
    sniff(kit)
    kit.add('E01','计算与回传主板','pcb',block(-126,-41,-29,29,.25,2.25,3.3,'z'),
            '图像、气体、音频时间同步及编码 · 独立漏水输入','inside')
    kit.add('E02','边缘计算模组','ink',block(-116,-86,-14,14,2.25,8,2,'z',.7),
            '低功耗视觉与通信处理模块','inside')
    kit.add('E03','导热筋','alloy',[block(-114,-88,y,y+1.8,8,11.8,.5,'*')
            for y in (-11,-7,-3,1,5,9)],'传热片包络 · 壳体导热桥待定','inside',6)
    kit.add('E04','姿态与漏水节点','titan',
            [block(-73,-53,y,y+11,2.25,6.5,.72,'*') for y in (-19,8)],
            'IMU / 浸水输入调理位置','inside',2)
    kit.add('E05','主板接插件','gold',
            [block(-115,-84,y,y+2.6,2.25,5.1,.38,'*') for y in (-24,21.4)],
            '传感扩展接口','inside',2)
    return kit


def foil():
    # Smooth upper lobe drawn directly in the side plane. Lower lobe mirrors it.
    p = lambda x,z: V(x,-2.4,z)
    a,b,c,d = p(106,0),p(106,21),p(179,30),p(179,0)
    curve = Part.BezierCurve()
    curve.setPoles([b,p(126,23),p(155,42),c])
    arc = Part.BezierCurve()
    arc.setPoles([c,p(188,23),p(179,17),d])
    w = Part.Wire([Part.makeLine(a,b),curve.toShape(),arc.toShape(),Part.makeLine(d,a)])
    return Part.Face(w).extrude(V(0,4.8,0)).cut(cyl(8,101,200,0,0,'x'))


@lru_cache(None)
def tail():
    kit = Kit()
    s = block(LAND,86,-37.5,37.5,-36,36,16,'x',3.8)
    s = s.cut(block(35.4,82.6,-34,34,-32.6,32.6,12.4,'x',1.5))
    s = s.cut(cyl(4,30,90,0,0,'x'))
    kit.add('T01','尾舱下壳','graphite',s.common(block(30,90,-40,40,-40,6)),
            '主干牵引固定座 · 轴向出缆','tailbox')
    kit.add('T02','尾舱上盖','orange',s.common(block(30,90,-40,40,7.35,39)),
            '电源与通信舱 · 便于维护','tailbox')
    kit.add('T03','尾舱水密垫','rubber',s.common(block(30,90,-40,40,6,7.35)),
            '端部柔性密封','tailbox')
    kit.add('T04','缆端电源分配器','pcb',block(40,78,-26,26,-25,-13,3,'z',.6),
            '有线母线、电源保护及转换器占位 · 岸基隔离供电','inside')
    kit.add('T05','拉力传递座','titan',ring(10.5,4,38,82.6,0,0,'x',.8),
            '承力芯锚定到脊柱 · 光电缆与受力分离','inside')
    kit.add('T06','尾舱加强滑条','tread',
            [block(37,81,y-4.5,y+4.5,-40,-36,1.91,'y',.48) for y in (-14,14)],
            '保护尾舱底面','tailbox',2)
    kit.add('T07','尾舱灯带座','ink',block(40,78,-18,18,36,38,4.8,'z',.5),
            '收尾识别','tailbox')
    kit.add('T08','尾向灯带','light',[chevron(x,12,6,3.5,38,38.85) for x in (47,57)],
            '方向标志','tailbox',2)
    kit.add('T09','尾舱压盖紧固件','steel',[socket(x,y,36,1.9,1.2) for x in (38,80) for y in (-19,19)],
            '盖板螺钉头部示意','tailbox',4)
    root = loft([(86,60,60,17),(94,37,54,12),(106,19,45,7)],ruled=True)
    kit.add('T10','收束鳍根','tread',root.cut(cyl(8,84,108,0,0,'x')),
            '包胶过渡 · 防止缠绕，载荷传至尾舱','tailbox')
    kit.add('T11','中性面穿缆脊','ink',ring(7.94,4,86,183,0,0,'x',.4),
            '独立抗拉护套 · 缆线从鳍面中性轴出线','fin')
    kit.add('T12','垂直弹性尾鳍','fin',pair(foil()),
            '上下双叶 · 4.8 厚聚氨酯示意，鳍形随摆动变形待测','fin',2)
    strips = []
    for poly in ([(108.5,14),(108.5,18.8),(164,31.5),(173,29.8)],
                 [(108.5,9),(108.5,12.2),(169,21.8),(174,19.3)]):
        for a,b in ((2.4,3.14),(-3.14,-2.4)):
            strips += pair(prism(poly,a,b,'y'))
    kit.add('T13','尾鳍弹性加强筋','safety',strips,'渐变鳍条 · 限制局部屈曲','fin',8)
    kit.add('T14','缆护套卸力肋','tread',
            [ring(9.1,7.94,x,x+3.2,0,0,'x',.76).cut(block(x-1,x+4,-3.25,3.25,-12,12))
             for x in (109,116,123)],'分段弯曲保护圈 · 每对两瓣','fin',3)
    kit.add('T15','水密缆座','titan',ring(8.6,4,183,193,0,0,'x',.58),
            '预留 Ø8 通道 · 岸基供能、通信与回收；长缆未建','fin')
    kit.add('T16','接口防尘帽','orange',cyl(8.25,193,TIP,0,0,'x',.84),
            '运输封帽，使用前换接缆端','fin')
    return kit
