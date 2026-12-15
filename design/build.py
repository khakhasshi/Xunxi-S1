# SPDX-License-Identifier: MIT
"""Regenerate the FreeCAD model, STEP exchange file and parts schedule.

Run with the Python shipped inside FreeCAD, not system Python. See README.md.
Export uses an embedded, off-screen FreeCAD GUI for native colours/camera.
"""
import FreeCAD as App
import FreeCADGui as Gui
import Part
import csv
import json
import os
from pathlib import Path
import sys
import traceback
from zipfile import ZipFile, ZIP_DEFLATED

import spec
from parts import key, module, V, X, Y, Z, O, T, R

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / '.build'
OUT = ROOT / '工程资料'
FILE = 'Xunxi_S1.FCStd'
STEP = 'Xunxi_S1.step'


def prop(owner, typ, attr, group, tip, value, read=False):
    owner.addProperty('App::Property'+typ,attr,group,tip)
    setattr(owner,attr,value)
    if read:
        owner.setEditorMode(attr,1)


def control_panel(doc):
    d = doc.addObject('App::VarSet','Drive')
    d.Label = '00  姿态控制  │  Mode · Phase · Inspect'
    m = doc.addObject('App::VarSet','Manual')
    m.Label = '01  逐轴角度  │  手动模式生效'
    a = '01  运动与拆看'
    prop(d,'Enumeration','Mode',a,'选择行波、抬首、直列或手动姿态',spec.MODES)
    prop(d,'Angle','Phase',a,'行波相位 0–360°，陆地与浅水模式下生效',0.)
    prop(d,'Angle','Swing',a,'陆地偏航幅值（自动限幅到 38°）',spec.AMPLITUDE)
    prop(d,'Angle','Lift',a,'探路时头颈上扬角，取值 0–28°',spec.RAISE)
    prop(d,'Angle','WheelAngle',a,'四对主动轮的演示转角，正值朝探头方向滚动；不推算位移',0.)
    prop(d,'Enumeration','Inspect',a,'切换外壳和内部模块的可见性',
         ['完整装配','探头 · 开盖','探头 · 仅看采气链','脊节 · 驱动与轮组','轮驱 · 单看 B02 总成'])
    prop(d,'Enumeration','Floats',a,'水用鞍座可强制安装或拆下',
         ['跟随姿态','全部卸下','全部装上'])
    d.Mode = d.Inspect = d.Floats = 0
    b = '02  结构基准'
    for propname,val,tip in [('JointSpacing',spec.PITCH,'相邻轴距'),('Length',spec.LENGTH,'直列全长'),
                             ('DryWidth',84,'不含水鞍的最大宽度'),('DryHeight',82,'不含水鞍的总高'),
                             ('WetWidth',112,'带水鞍最大宽度'),('WetHeight',102,'带水鞍总高')]:
        prop(d,'Length',propname,b,tip,val,True)
    prop(d,'String','Revision',b,'模型性质','S1  /  A  ·  机构与布置概念',True)
    for field in ('Lead','Tilt','Amplitude'):
        prop(d,'Angle',field,b,'自动计算的运动学量',0.)
        d.setEditorMode(field,2)
    d.setExpression('Amplitude','min(38 deg; max(0 deg; Swing))')
    d.setExpression('Lead','Mode == 0 ? 56 deg : (Mode == 2 ? Amplitude * 1.54 * cos(Phase + 18 deg) : (Mode == 3 ? 9 deg * cos(Phase + 20 deg) : 0 deg))')
    for j,(axis,k,display,water) in enumerate(spec.motion_rows(),1):
        manual=f'{"Yaw" if axis=="Y" else "Pitch"}{j:02d}'
        limit=spec.YAW_LIMIT if axis=='Y' else spec.PITCH_LIMIT
        tip=('绕局部 Z 轴偏航' if axis=='Y' else '绕局部 Y 轴俯仰')+f'，限幅 ±{limit}°'
        prop(m,'Angle',manual,'01  偏航' if axis=='Y' else '02  俯仰',tip,0.)
        field=f'Axis{j:02d}'
        prop(d,'Angle',field,'03  当前关节角 · 只读',tip,0.,True)
        if axis=='Y':
            auto = (f'Mode == 0 ? {display} deg : (Mode == 2 ? Amplitude * sin(Phase - {k*36} deg) : '
                    f'(Mode == 3 ? {water} deg * sin(Phase - {k*40} deg) : 0 deg))')
        elif j==2:
            auto = 'Mode == 0 ? -max(0 deg; Lift) : (Mode == 4 ? -28 deg : 0 deg)'
        else:
            auto = '0 deg'
        d.setExpression(field,f'max(-{limit} deg; min({limit} deg; Mode == 5 ? Manual.{manual} : ({auto})))')
    d.setExpression('Tilt','-Axis02')
    return d


def link_placement(i):
    if i==0:
        return ('placement(vector(0 mm; 0 mm; Drive.JointSpacing * sin(Drive.Tilt)); '
                'rotation(vector(0; 0; 1); Drive.Lead + Drive.Axis01) * '
                'rotation(vector(0; 1; 0); Drive.Tilt) * rotation(vector(0; 0; 1); -Drive.Axis01))')
    dx='Drive.JointSpacing' if i>1 else '0 mm'
    axis='0; 0; 1' if spec.PATTERN[i-1]=='Y' else '0; 1; 0'
    return (f'Station{i-1:02d}.Placement * placement(vector({dx}; 0 mm; 0 mm); '
            f'rotation(vector({axis}); Drive.Axis{i:02d}))')


def show_expression(i,zone):
    if zone=='float':
        return ('Drive.Inspect >= 2 ? 0 : '
                '(Drive.Floats == 2 ? 1 : (Drive.Floats == 1 ? 0 : (Drive.Mode == 3 ? 1 : 0)))')
    if zone=='sniff':
        return 'Drive.Inspect >= 3 ? 0 : 1'
    if zone=='cover':
        return 'Drive.Inspect == 0 ? 1 : 0'
    if zone in ('core','wheel') or (zone=='inside' and i not in (0,spec.N)):
        isolated = 1 if i==2 and zone=='wheel' else 0
        return f'Drive.Inspect == 4 ? {isolated} : (Drive.Inspect == 2 ? 0 : 1)'
    return 'Drive.Inspect < 2 ? 1 : 0'


def station(doc,i):
    seg=doc.addObject('App::Part',f'Station{i:02d}')
    abbr=spec.name(i)
    seg.Label=f'{abbr}  │  {spec.title(i)}'
    seg.setExpression('Placement',link_placement(i))
    for item in module(key(i)):
        obj=seg.newObject('Part::Feature',f'{abbr}_{item.code}')
        obj.Label=f'{abbr}.{item.code}  {item.label}'
        obj.Shape=item.shape
        if item.code in ('K05','K07','K08','K09'):
            prop(obj,'Placement','AxleZero','Kinematics','轮轴零角位置',obj.Placement)
            obj.setEditorMode('AxleZero',2)
            half=spec.PITCH/2
            obj.setExpression('Placement',
                f'placement(vector({half} mm; 0 mm; -27 mm); rotation(vector(0; 1; 0); -Drive.WheelAngle)) * '
                f'placement(vector(-{half} mm; 0 mm; 27 mm); rotation(vector(0; 1; 0); 0 deg)) * AxleZero')
        prop(obj,'String','PartNo','S1  │  零件卡','同编码表示同一功能件（姿态与安装朝向可能不同）',item.code,True)
        prop(obj,'String','DesignNote','S1  │  零件卡','材料或安装说明',item.note,True)
        prop(obj,'Integer','Count','S1  │  零件卡','本组包含的件数',item.qty,True)
        obj.setExpression('Visibility',show_expression(i,item.zone))
        v=obj.ViewObject
        v.ShapeColor=tuple(x/255 for x in bytes.fromhex(spec.PALETTE[item.colour][0]))
        v.DisplayMode='Shaded'
        v.LineColor=(.12,.16,.19)
        v.LineWidth=1.
        v.Deviation=.18
        v.AngularDeflection=14.
    return seg


def camera(doc):
    v=Gui.getDocument(doc.Name).activeView()
    n=V(-.41,-1.,1.14).normalize()
    right=Z.cross(n).normalize()
    up=n.cross(right).normalize()
    rot=R(right,up,n,'ZXY')
    target=V(482,-38,12)
    eye=target+n*2400
    node=v.getCameraNode()
    node.position.setValue(eye.x,eye.y,eye.z)
    node.orientation.setValue(*rot.Q)
    node.focalDistance.setValue(2400)
    node.height.setValue(940)


def validate(doc,stations):
    tested=[]
    d=doc.Drive
    for mode,phase in ((1,0),(2,71),(3,131),(4,0),(5,0),(0,0)):
        d.Mode=mode
        d.Phase=phase
        custom=[]
        if mode==5:
            doc.Manual.Yaw01=48
            doc.Manual.Pitch02=-18
            custom=[48,-18]+[0]*(spec.N-2)
        doc.recompute()
        bad=[(o.Name,o.State) for o in doc.Objects if 'Invalid' in o.State]
        assert not bad,bad[:10]
        poses=spec.poses(App,mode,phase,manual=custom)
        err=max((o.Placement.multVec(test)-p.multVec(test)).Length
                for o,p in zip(stations,poses) for test in [O,X*50,Y*50,Z*50])
        print('Pose',mode,'phase',phase,'max delta (mm)',f'{err:.2g}')
        assert err<1e-6,err
        assert doc.B01_F01.ViewObject.Visibility == (mode==3)
        if mode==5:
            doc.Manual.Yaw01=doc.Manual.Pitch02=0
        tested.append([mode,phase,err])
    for i in [1,2,3,4,0]:
        d.Inspect=i
        doc.recompute()
        assert doc.H00_H02.Visibility == (i==0)
        assert doc.H00_G05.Visibility == (i<3)
        assert doc.B03_D03.Visibility == (i not in (2,4))
        assert doc.B02_K08.Visibility == (i!=2)
    d.WheelAngle=37
    doc.recompute()
    wheel=doc.B02_K08
    axis=V(spec.PITCH/2,0,-27)
    motion=wheel.Placement*wheel.AxleZero.inverse()
    assert (motion.multVec(axis)-axis).Length<1e-6
    assert (motion.Rotation.multVec(X)-R(Y,-37).multVec(X)).Length<1e-6
    d.WheelAngle=0
    doc.recompute()
    return tested


def parts_csv():
    rows={}
    for i in range(spec.N+1):
        for e in module(key(i)):
            if e.code not in rows: rows[e.code]=[e,0,[]]
            rows[e.code][1]+=e.qty
            rows[e.code][2].append(spec.name(i))
    with (OUT/'S1_BOM.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.writer(f)
        writer.writerow(['功能件号','组件名称','整机数量（件/组）','使用位置','配置','单个特征实体体积合计 cm³（含占位）','材料 / 说明'])
        for code,(e,qty,where) in sorted(rows.items()):
            writer.writerow([code,e.label,qty,' / '.join(where),'可拆水用' if e.zone=='float' else '基本',
                             round(e.shape.Volume/1000,4),e.note])


def finish_native(source,thumb=None):
    # FreeCAD's off-screen Qt backend cannot render a thumbnail. Substitute a
    # preview rendered from exactly the same B-reps when one is available.
    dest=ROOT/FILE
    if thumb is None:
        thumb=WORK/'thumbnail.png'
    tmp=WORK/'packed.FCStd'
    with ZipFile(source) as zin, ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as zout:
        for entry in zin.infolist():
            if entry.filename!='thumbnails/Thumbnail.png':
                zout.writestr(entry,zin.read(entry))
        if thumb.exists(): zout.write(thumb,'thumbnails/Thumbnail.png')
    tmp.replace(dest)


def export_step(doc,stations):
    import ImportGui
    doc.Drive.Mode=1
    doc.Drive.Floats=2
    doc.recompute()
    path=WORK/STEP
    if path.exists(): path.unlink()
    print('Exporting colour STEP with installed water saddles, straight datum…')
    ImportGui.export(stations,str(path))
    assert path.exists() and path.stat().st_size>100000
    step=path.read_bytes()
    header=b'HEADER;'
    assert header in step[:256]
    path.write_bytes(step.replace(header,header+b'\n/* '+spec.DESIGN_NOTICE.encode('ascii')+b' */',1))
    path.replace(OUT/STEP)
    doc.Drive.Floats=doc.Drive.Mode=0
    doc.recompute()


def main():
    WORK.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    if '--thumbnail' in sys.argv:
        finish_native(WORK/FILE)
        return
    Gui.showMainWindow()
    import PartGui
    from pivy import coin
    if '--readback' in sys.argv:
        doc=App.openDocument(str(ROOT/FILE))
        doc.recompute()
        print(doc.Label,doc.Drive.Mode,'camera:',Gui.getDocument(doc.Name).activeView().getCamera())
        validate(doc,[doc.getObject(f'Station{i:02d}') for i in range(spec.N+1)])
        parts=[f for f in doc.Objects if f.TypeId=='Part::Feature']
        assert all(not f.Shape.isNull() and f.Shape.isValid() for f in parts)
        print('Reopened and checked',len(parts),'FreeCAD features.',doc.H00_H02.ViewObject.ShapeColor)
        App.closeDocument(doc.Name)
        return
    doc=App.newDocument('XunxiS1','寻息 S1  ·  两栖搜救蛇')
    doc.Comment='S1 / A  ·  探头 H00 → 脊节 B01…14 → 尾鳍 T15。选中姿态控制，修改数据属性。\n'+spec.DESIGN_NOTICE
    doc.Company=''
    doc.CreatedBy='khakhasshi and Xunxi S1 contributors'
    doc.License=spec.HARDWARE_LICENSE
    doc.LicenseURL=f'https://spdx.org/licenses/{spec.HARDWARE_LICENSE}.html'
    doc.Label='寻息 S1 · 两栖搜救蛇'
    control_panel(doc)
    stations=[station(doc,i) for i in range(spec.N+1)]
    doc.recompute()
    print('Stations:',len(stations), 'features:',sum(len(s.Group) for s in stations))
    checks=validate(doc,stations)
    parts_csv()
    camera(doc)
    fc=WORK/FILE
    if fc.exists(): fc.unlink()
    doc.saveAs(str(fc))
    finish_native(fc)
    print('Saved',ROOT/FILE)
    if '--no-step' not in sys.argv:
        export_step(doc,stations)
    result=dict(placements=checks,features=sum(len(s.Group) for s in stations),
                solids=sum(len(f.Shape.Solids) for s in stations for f in s.Group))
    (WORK/'cad.json').write_text(json.dumps(result,indent=2))
    print(result)
    App.closeDocument(doc.Name)


if __name__=='__main__':
    # The Qt interpreter is embedded in Python. Avoid late Qt/Coin teardown
    # after the Python extension objects have already been destroyed.
    rc=0
    try: main()
    except BaseException:
        traceback.print_exc()
        rc=1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(rc)
