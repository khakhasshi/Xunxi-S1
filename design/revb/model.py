# SPDX-License-Identifier: MIT
"""Native, expression-driven B1 assembly. Local full-detail and portable editions."""
import csv
from math import pi,radians,sin
from zipfile import ZipFile,ZIP_DEFLATED
import FreeCAD as App
import FreeCADGui as Gui
import Part

from parts import V,R,O,X,Y,Z
from spec import PALETTE,DESIGN_NOTICE,HARDWARE_LICENSE
from .layout import LABELS,VIEWS,make,show
from .common import WORK,OUT,LOCAL,PIVOTS,MOTION,NOSE,pose
from .harness import torus_pose,slider_pose,TRACK,START,SPAN,RADIUS
from .fixtures import CUSTOM,export_parts,check_exchange

NATIVE='Xunxi_S1_RevB.FCStd'
DETAILED='S1_RevB_厂件核型.FCStd'
STEP='Xunxi_S1_RevB.step'
DEFAULT_PITCH=18


def prop(obj,kind,name,group,value,desc,locked=False):
    obj.addProperty('App::Property'+kind,name,group,desc)
    setattr(obj,name,value)
    if locked:obj.setEditorMode(name,1)


def controls(doc):
    panel=doc.addObject('App::VarSet','Rig')
    panel.Label='00  B1 台架控制  │  View  ·  Pitch  ·  Roll  ·  Service'
    section='01  试验姿态'
    prop(panel,'Enumeration','View',section,VIEWS,'切换不同子系统；按 V 再按 F 适配视图')
    panel.View=0
    prop(panel,'Angle','Pitch',section,DEFAULT_PITCH,'探头抬升命令，限制在 0–28°')
    prop(panel,'Angle','Roll',section,0.,'主动轮转角；输入齿与惰轮自动按齿数联动，不推算前进距离')
    prop(panel,'Length','Service',section,0.,'示意拆盖量 0–85 mm，非装配或运行轨迹')
    prop(panel,'Bool','FloatSaddle',section,False,'显示与 Rev A 兼容的单鞍接口，用于静态比对')
    for kind,name,formula,desc in [
        ('Angle','Elevation','min(28 deg; max(0 deg; Pitch))','限幅后的头部俯仰角'),
        ('Length','LidGap','min(85 mm; max(0 mm; Service))','盖板分解距离'),
        ('Length','NoseHeight',f'43 mm + {NOSE:g} mm * sin(Elevation)','鼻端中心相对轮底切平面'),
        ('Length','SlidingEnd',f'{START:g} mm + {TRACK:g} mm * Elevation / 1 deg * 0.0174532925199433','头舱内跨轴信号束预留滑移长度'),
        ('Angle','DriveMotor','-Roll * 26 / 18','电机减速箱输出轴角度'),
        ('Angle','Intermediate','Roll * 26 / 28','惰轮角度')]:
        prop(panel,kind,name,'02  运动读数',0.,desc,True);panel.setExpression(name,formula)
    prop(panel,'String','Stage','03  版本','B1 / 单关节机电接口样机 · 数字验证','物理台架尚需制作与测试',True)
    return panel


def frame_expr(group):
    tilt='placement(vector(0;0;0);rotation(vector(0;1;0);Rig.Elevation))'
    def slide(x):return f'placement(vector(0;0;{x});rotation(vector(0;1;0);0 deg))'
    if group=='Head':return tilt
    if group in ('HeadLid','Electronics'):
        return tilt+' * '+slide(('0.47 * ' if group=='Electronics' else '')+'Rig.LidGap')
    if group=='WheelLid':return slide('Rig.LidGap')
    if group in MOTION:
        pivot=PIVOTS[group]
        angle={'Pinion':'Rig.DriveMotor','Idler':'Rig.Intermediate','Wheels':'-Rig.Roll'}[group]
        return (f'placement(vector({pivot.x} mm;0;{pivot.z} mm);rotation(vector(0;1;0);{angle})) * '
                f'placement(vector({-pivot.x} mm;0;{-pivot.z} mm);rotation(vector(0;1;0);0 deg))')


def visibility(p):
    expr='0'
    for mode in reversed(range(len(VIEWS))):
        if show(p,mode,True):expr=f'Rig.View == {mode} ? 1 : ({expr})'
    return 'Rig.FloatSaddle ? ('+expr+') : 0' if p.zone=='float' else expr


def create_feature(group,p):
    kind={'J43':'Part::Torus','J44':'Part::Cylinder'}.get(p.code,'Part::Feature')
    obj=group.newObject(kind,'B_'+p.code)
    obj.Label=p.code+'  '+p.label
    if p.code=='J43':
        obj.Radius1=TRACK;obj.Radius2=RADIUS;obj.Placement=torus_pose()
        obj.setExpression('Angle3',f'{SPAN:.13f} deg - Rig.Elevation')
    elif p.code=='J44':
        obj.Radius=RADIUS;obj.Placement=slider_pose();obj.setExpression('Height','Rig.SlidingEnd')
    else:obj.Shape=p.shape
    prop(obj,'String','Info','B1',p.note,'结构说明与下一步验证项',True)
    prop(obj,'String','RefID','B1',p.source or ('独立 STEP' if p.code in CUSTOM else 'B1'),'对应选型编号 / 来源',True)
    prop(obj,'Integer','Pieces','B1',p.qty,'本特征内的功能件数，不重复订购总成内部件',True)
    obj.setExpression('Visibility',visibility(p))
    vo=obj.ViewObject;vo.DisplayMode='Shaded';vo.Deviation=.15;vo.AngularDeflection=12.
    vo.ShapeColor=tuple(b/255 for b in bytes.fromhex(PALETTE[p.colour][0]))
    return obj


def camera(doc):
    view=Gui.getDocument(doc.Name).activeView()
    node=view.getCameraNode()
    dz=V(-.69,-1.,.56).normalize();dx=Z.cross(dz).normalize()
    node.orientation.setValue(*R(dx,dz.cross(dx),dz,'ZXY').Q)
    node.position.setValue(*(V(-20,0,14)+dz*670))
    node.height.setValue(282);node.focalDistance.setValue(670)


def reset(doc):
    ctrl=doc.Rig
    ctrl.View=0;ctrl.FloatSaddle=False;ctrl.Pitch=DEFAULT_PITCH;ctrl.Roll=0;ctrl.Service=0
    doc.recompute()


def verify_native(doc,items):
    panel=doc.Rig
    before={p.code:doc.getObject('B_'+p.code) for p in items}
    for code,item in before.items():
        if item.Shape.isNull() or not item.Shape.isValid():raise ValueError('Readback '+code)
    for i in range(len(VIEWS)):
        a=(-10,0,4,10,16,22,28,38)[i];roll=37*i;lift=40 if i==1 else 0
        panel.Pitch=a;panel.Roll=roll;panel.Service=lift;panel.View=i;panel.FloatSaddle=(i==7)
        doc.recompute();angle=min(max(a,0),28)
        bad=[o.Name for o in doc.Objects if 'Invalid' in o.State];assert not bad,bad
        for group in LABELS:
            got=doc.getObject('Mod'+group).Placement
            test=pose(group,angle,roll,lift)
            assert all((test.multVec(p)-got.multVec(p)).Length<1e-6 for p in [X*86,Y*9,Z*34,O]),group
        for part in items:
            assert before[part.code].ViewObject.Visibility==show(part,i,i==7),part.code
        length=sum(before[f'J4{n}'].Shape.Volume for n in range(1,5))/(pi*RADIUS**2)
        assert abs(length-91.687328)<.0001 and abs(panel.NoseHeight.Value-43-NOSE*sin(radians(angle)))<1e-6
    reset(doc);print('Readback passed:',len(items),'features,',len(VIEWS),'views, linkage and cable lengths')


def pack(source,target):
    thumb=WORK/'thumb.png'
    staged=WORK/('out-'+target.name)
    with ZipFile(source) as zin,ZipFile(staged,'w',compression=ZIP_DEFLATED) as zout:
        for entry in zin.infolist():
            if entry.filename!='thumbnails/Thumbnail.png':zout.writestr(entry,zin.read(entry))
        if thumb.exists():zout.write(thumb,'thumbnails/Thumbnail.png')
    staged.replace(target)


def schedule(items):
    with (OUT/'B1_装配明细.csv').open('w',encoding='utf-8-sig',newline='') as f:
        c=csv.writer(f,lineterminator='\n')
        c.writerow(['特征号','机构组','名称','特征内计数','选型关联','独立零件文件','说明'])
        for p in items:
            c.writerow([p.code,LABELS[p.group],p.label,p.qty,p.source,
                        p.code+'.step' if p.code in CUSTOM else '',p.note])


def step(doc,groups,items):
    import ImportGui
    doc.Rig.Pitch=0;doc.Rig.FloatSaddle=True;doc.recompute()
    path=WORK/STEP
    if path.exists():path.unlink()
    assert all('STEP' not in p.source for p in items)
    ImportGui.export(list(groups.values()),str(path))
    path.write_bytes(path.read_bytes().replace(b'HEADER;',b'HEADER;\n/* '+DESIGN_NOTICE.encode()+b' */',1))
    result=Part.read(str(path))
    expected=sum(len(p.shape.Solids) for p in items)
    print('STEP readback',len(result.Solids),'expected',expected,result.optimalBoundingBox(False))
    check_exchange(result,(solid for p in items for solid in p.shape.Solids))
    path.replace(OUT/STEP);reset(doc)


def run(detail=False,thumb_only=False):
    target=LOCAL/DETAILED if detail else OUT/NATIVE
    target.parent.mkdir(exist_ok=True,parents=True);WORK.mkdir(exist_ok=True,parents=True)
    staging=WORK/target.name
    if thumb_only:
        assert (WORK/'thumb.png').exists();pack(staging,target);return
    items,_=make(detail)
    Gui.showMainWindow()
    from pivy import coin  # noqa: F401 - registers Coin camera bindings
    import PartGui  # noqa: F401 - registers shape view providers
    doc=App.newDocument('XunxiB','寻息 S1 / B1 台架')
    doc.CreatedBy='khakhasshi and Xunxi S1 contributors'
    doc.License='Mixed / local supplier CAD evaluation only' if detail else HARDWARE_LICENSE
    doc.LicenseURL='' if detail else 'https://spdx.org/licenses/'+HARDWARE_LICENSE+'.html'
    doc.Comment=('第三方 CAD 保留各厂商权利，仅供本机试装。' if detail else DESIGN_NOTICE)+'\nB1 试验台：选中 00，数据页切换视图和姿态。'
    controls(doc);groups={}
    for k,label in LABELS.items():
        g=doc.addObject('App::Part','Mod'+k);g.Label=f'{len(groups)+1:02d}  │  {label}'
        expr=frame_expr(k)
        if expr:g.setExpression('Placement',expr)
        groups[k]=g
    for part in items:create_feature(groups[part.group],part)
    reset(doc);camera(doc)
    if staging.exists():staging.unlink()
    doc.saveAs(str(staging));App.closeDocument(doc.Name)
    doc=App.openDocument(str(staging));doc.recompute()
    verify_native(doc,items)
    if not detail:
        step(doc,{k:doc.getObject('Mod'+k) for k in LABELS},items)
        schedule(items);export_parts(items)
    App.closeDocument(doc.Name)
    pack(staging,target);print('Saved',target)
