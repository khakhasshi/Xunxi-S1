# SPDX-License-Identifier: MIT
# Original mechanical design: CERN-OHL-P-2.0. Coordinates in mm, local to each station.
"""Dry sampling cassette for the three passive S1 array stations. Requires FreeCAD Python."""

import FreeCAD as App
import FreeCADGui as Gui
import Part
import argparse
import csv
import json
from itertools import product
from pathlib import Path

from parts import Kit, R, T, V, Y, Z, block, body, cyl, key, module, moved, ring
from check import clashes
from spec import PALETTE, PATTERN, PITCH, PITCH_LIMIT, YAW_LIMIT

OUT = Path(__file__).resolve().parents[1] / 'DSA/hardware/pod'
STATIONS = (3, 9, 13)
INTAKE = (47., -2.4)
EXHAUST = (44.25, 27.5)
WIND = (53., -14.8)


def passage(points, radius):
    """Union of round bores with spherical junctions; a formed manifold, not a bent hose."""
    pts = [V(*p) for p in points]
    solids = [Part.makeCylinder(radius, (b-a).Length, a, b-a) for a,b in zip(pts,pts[1:])]
    solids.extend(Part.makeSphere(radius, p) for p in pts[1:-1])
    return solids[0].fuse(solids[1:]).removeSplitter()


def conduit(points, outer, bore, seats):
    skin=passage(points,outer)
    lumen=passage(points,bore)
    return skin.cut([lumen,*seats]).removeSplitter()


def make():
    old={p.code:p for p in body(False)}
    kit=Kit()
    def add(code,label,colour,shape,note,qty=1):
        kit.add(code,label,colour,shape,note,'pod',qty)
    roof=old['B02'].shape
    gas_axes=(INTAKE,EXHAUST)
    for x,y in gas_axes:
        roof=roof.fuse(cyl(4.7,31.3,36.5,x,y)).cut(cyl(2.6,27,37,x,y))
    # Wind board sits on a planar ledge, with a potted feedthrough into the dry harness.
    fx,fy=WIND[0]+4,WIND[1]
    roof=roof.cut(cyl(1.35,31,37,fx,fy))
    add('S01','带双气口背甲','safety',roof.removeSplitter(),'两个 Ø5.2 通孔；风板穿线孔 Ø2.7。')
    # SprintIR-R envelope from SST DS0182 p5, twin ports along local +Y.
    cell=cyl(12,-29,-10.8,52,15,'y')
    spigots=[ring(2.2,1,-10.8,-4.8,x,15,'y') for x in (47,57)]
    add('S02','SprintIR-R-5 气室','alloy',cell.fuse(spigots),'Ø24 × 18.2，本体自绘；同端双嘴 Ø4.4、中心距 10。')
    add('S03','气室转接板','pcb',cyl(12.3,-30.3,-29,52,15,'y'),'Ø24.6 × 1.3；针脚焊接占位另列。')
    add('S04','排针焊接保留区','gold',block(47,57,-33.5,-30.3,11,18),'仅为包络，不是接插件模型。')
    collars=[]
    for a in (-26,-17):
        band=ring(13,12,a,a+2.5,52,15,'y')
        foot=block(49,55,a,a+2.5,26,32.8).cut(cyl(12,a-1,a+4,52,15,'y'))
        collars.append(band.fuse(foot).cut(roof).removeSplitter())
    add('S05','气室双支环','rubber',collars,'开盖模块内粘接支环；轴向夹持、胶层和热老化待试。',2)
    # Bound the pump head and motor separately so the ports remain accessible.
    pump=block(42.1,63.4,.8389,13.75,11.5389,24.4611)
    motor=block(50.9,63.0,13.75,32.95,11.54,24.46)
    nipples=[ring(1.45,.6,13.75,18.7,44.25,z,'y') for z in (15,21)]
    add('S06','NMP 03 KPDC-S 泵','graphite',pump.fuse([motor,*nipples]).removeSplitter(),
        '自绘分区装机包络，3 V；泵入 Z21、泵出 Z15；不分发原厂 STEP。')
    strap=block(49.7,64.2,25.3,28.5,10.3,32.8).cut(block(50.9,63.,25,29,11.54,24.46))
    add('S07','泵套及盖内吊座','rubber',strap.cut(roof),'套装后与盖内平面粘接，夹紧量需按实泵外形校准。')
    # Female counterbores represent installed compliant sockets (zero nominal squeeze).
    paths=[
        ('S08','滤后入口 → 气室',[(47,-8.5,15),(47,-2.4,15),(47,-2.4,34.4)],
         2.65,[cyl(2.2,-9,-4.8,47,15,'y')]),
        ('S09','气室 → 泵入口',[(57,-8.5,15),(57,-2.4,15),(57,-2.4,28.5),
          (57,21.5,28.5),(44.25,21.5,28.5),(44.25,21.5,21),(44.25,16.5,21)],
         2.65,[cyl(2.2,-9,-4.8,57,15,'y'),cyl(1.45,16,18.7,44.25,21,'y')]),
        ('S10','泵排气 → 背侧出口',[(44.25,16.5,15),(44.25,27.5,15),(44.25,27.5,34.4)],
         2.45,[cyl(1.45,16,18.7,44.25,15,'y')])]
    # Replace excess material inside the roof with its bore clearance, forming shoulders.
    for code,label,pts,r,seats in paths:
        shape=conduit(pts,r,1.25,seats)
        if code!='S09':
            x,y=pts[-1][:2]
            shape=shape.cut(block(x-4,x+4,y-4,y+4,31,35).cut(cyl(2.55,30,36,x,y)))
        add(code,label,'hose',shape,'Ø2.5 内流道；台架成形件/分体流道，气嘴套接段为名义装配态。')
    for i,(x,y) in enumerate(gas_axes):
        # Retainer insert fitted from above; filter rests on flange, clamped by bonded ring.
        seat=ring(2.55,1.25,34.4,36.5,x,y).fuse(ring(4.45,1.25,36.5,36.85,x,y))
        add(f'S{11+i*3}','气口座','titan',seat,'Ø5.1 定位裙边，Ø8.9 法兰；座与盖周封粘接。')
        add(f'S{12+i*3}','气口滤片','chalk',cyl(3.6,36.85,37.05,x,y),'Ø7.2 × 0.2 滤材占位，透气率、压降、疏水性待测。')
        add(f'S{13+i*3}','滤片压圈','titan',ring(4.45,2.65,37.05,37.7,x,y),'压圈与滤片外周粘接，服务更换整座。')
    wx,wy=WIND
    add('S17','二维热式测风试验板','pcb',block(wx-5.5,wx+5.5,wy-5.5,wy+5.5,36,36.8,.7,'z'),
        '11 × 11 × 0.8；本体 +X、+Y 两对探测元件。引线从背面灌封。')
    add('S18','四个测温臂','black',[block(wx+dx-.5,wx+dx+.5,wy+dy-.25,wy+dy+.25,36.8,37.3)
        for dx,dy in [(2.5,0),(-2.5,0),(0,2.5),(0,-2.5)]],
        'Murata NCP15XH103F03RC，0402；四臂差温，需要完整风洞标定。',4)
    add('S19','加热焊盘占位','orange',block(wx-.8,wx+.8,wy-.4,wy+.4,36.8,37.3),'0603 阻性加热元件空间；驱动功率未定。')
    guard=block(wx-6.5,wx+6.5,wy-6.5,wy+6.5,38.5,39.6,1,'z').cut(cyl(4.5,38,40,wx,wy))
    posts=[cyl(.75,36,38.5,wx+i*5.9,wy+j*5.9) for i,j in product((-1,1),repeat=2)]
    add('S20','四向开放防刮框','titan',guard.fuse(posts),'四侧通风，顶面 Ø9 开口；顶高 39.6。')
    add('S21','风板灌封穿线柱','rubber',cyl(1.30,31,36,fx,fy),'柔性引线灌封包络，拔脱、浸水及弯折待验证。')
    # Reserved low-deck wiring; terminates at the existing bus board near its edge.
    line=[(fx,fy,31),(fx,fy,29),(64.8,fy,29),(66,fy,28),(66,fy,1),(66,-21,1),(64,-21,-9),(64,-21,-10.4)]
    add('S22','风板到节点板线束保留区','aqua',passage(line,.8),'Ø1.6 束径占位，不代表已完成 PCB/接插件设计。')
    # Retain only foam clear of the replaceable payload, including its service allowance.
    foam=old['B13'].shape
    keep=foam.common(block(36,40.5,-8,28,10,31))
    add('S23','裁切后内浮材','foam',keep,'保留靠前窄条；水用浮力预算须重做。')
    add('S24','气室到节点板线束保留区','aqua',passage(
        [(56,-31.9,11),(56,-31.9,.5),(61,-29,.5),(61,-24,.5),(61,-24,-10.4)],.65),
        'Ø1.3 束径空间，止于转接板焊针区与 B11；连接器及服务余长待定。')
    add('S25','泵端到节点板引线保留区','aqua',passage(
        [(58,32.95,14),(58,33.65,14),(60,33.65,14),(60,33.65,9),(60,23,9),(60,23,-10.4)],.45),
        'Ø0.9 双绞线保留区；近端接线紧，须以实际端子和弯曲半径复核。')
    kept=[v for k,v in old.items() if k not in ('B02','B05','B06','B07','B13') and v.zone!='float']
    return kept,kit,paths


def run(verify_pump=False):
    OUT.mkdir(parents=True,exist_ok=True)
    kept,kit,paths=make()
    by={p.code:p for p in kit}
    bad=clashes(kit)+clashes(kit,kept)
    if bad:raise ValueError(f'Cassette clashes: {bad}')
    saddle=[p for p in body() if p.zone=='float']
    if clashes(kit,saddle):raise ValueError('Saddle overlap')
    stats={'stations':{},'nominal_positive_overlaps':bad,'foam_removed_cm3_per_node':
           round((next(p.shape.Volume for p in body() if p.code=='B13')-by['S23'].shape.Volume)/1000,3),
           'wind_guard_to_saddle_mm':round(by['S20'].shape.distToShape(saddle[0].shape)[0],3),
           'gas_inlet_mm':[ *INTAKE,37.7],'wind_center_mm':[*WIND,37.3],'exhaust_mm':[*EXHAUST,37.7]}
    stats['formed_bore_volume_ml']={}
    for code,_,pts,_,_ in paths:
        # Count only the Ø2.5 free bore between nipple ends, not their outside diameter.
        pts=list(pts)
        if code in ('S08','S09'):pts[0]=(pts[0][0],-4.8,pts[0][2])
        if code=='S09':pts[-1]=(44.25,18.7,21)
        if code=='S10':pts[0]=(44.25,18.7,15)
        stats['formed_bore_volume_ml'][code]=round(passage(pts,1.25).Volume/1000,4)
    if verify_pump:
        from dataclasses import replace
        from revb.common import vendor
        actual=replace(by['S06'],shape=moved(vendor('KNF_NMP03S'),T(V(57,7.3,18),R())))
        assert not clashes([actual],kept+[p for p in kit if p.code!='S06'])
        print('Local vendor pump: no positive overlaps; roof clearance',
              actual.shape.distToShape(by['S01'].shape)[0], 'mm. Supplier shape not exported.',flush=True)
    Gui.showMainWindow()
    doc=App.newDocument('ArrayPods')
    view=doc.addObject('App::VarSet','Controls')
    view.addProperty('App::PropertyEnumeration','View')
    view.View=['完整腹节','开盖查看内部','独立气路','风头与开孔']
    for station in STATIONS:
        group=doc.addObject('App::Part',f'B{station:02}')
        group.Label=f'B{station:02} · {key(station)} · 四点阵列腹节'
        hinges=[p for p in module(key(station)) if p.code[0] in 'DJ']
        if clashes(kit,hinges):raise ValueError(f'Joint overlap at {station}')
        new=Part.makeCompound([p.shape for p in kit if p.code!='S01'])
        gaps=[]
        for pivot,axis,neighbor in [(0,PATTERN[station-1],station-1),(PITCH,PATTERN[station],station+1)]:
            adjacent=Part.makeCompound([p.shape for p in module(key(neighbor)) if p.zone!='float'])
            limit=YAW_LIMIT if axis=='Y' else PITCH_LIMIT
            for angle in sorted({-limit,limit,0,*range(-limit,limit,4)}):
                tr=T(V(pivot,0,0),R(Z if axis=='Y' else Y,angle))*T(V(-PITCH if pivot==0 else 0,0,0),R())
                # Bounding boxes give a conservative separating distance and avoid costly full-assembly booleans.
                bb=moved(adjacent,tr).optimalBoundingBox(False)
                # Neighbor's own joint may cross X=0/104, but the new cartridge lies near mid-pitch.
                nb=new.optimalBoundingBox(False)
                gap=nb.XMin-bb.XMax if pivot==0 else bb.XMin-nb.XMax
                if gap<=0:gap=new.distToShape(moved(adjacent,tr))[0]
                gaps.append(gap)
        assert min(gaps)>.01
        stats['stations'][station]={'joint_types':key(station),'sample_count':len(gaps),
                                    'adjacent_clearance_lower_bound_mm':round(min(gaps),3)}
        for p in [*hinges,*kept,*kit]:
            obj=doc.addObject('Part::Feature',f'N{station:02}_{p.code}')
            obj.Label=p.code+' · '+p.label
            obj.Shape=p.shape
            obj.addProperty('App::PropertyString','DesignNote')
            obj.DesignNote=p.note
            group.addObject(obj)
            if obj.ViewObject:
                obj.ViewObject.ShapeColor=tuple(c/255 for c in bytes.fromhex(PALETTE[p.colour][0]))
                shows=[0]
                if p.code not in ('S01','S17','S18','S19','S20','S21','B04'):shows.append(1)
                if p.code in ('S02','S06','S08','S09','S10','S11','S12','S13','S14','S15','S16'):shows.append(2)
                if p.code in ('S01','S17','S18','S19','S20','S21','S22'):shows.append(3)
                expr='0'
                for i in shows:expr=f'Controls.View == {i} ? 1 : ({expr})'
                obj.setExpression('Visibility',expr)
        group.Placement=T(V((station-1)*PITCH,0,0),R())
    doc.recompute()
    Gui.activeDocument().activeView().viewAxonometric()
    Gui.activeDocument().activeView().fitAll()
    native=OUT/'S1_array_pods.FCStd'
    doc.saveAs(str(native))
    for name,items in [('cassette',[*kept,*kit]),('lid',[by['S01']]),('wet_blank',[next(p for p in body() if p.code=='B02')]),('flow_parts',[by[k] for k, *_ in paths])]:
        path=OUT/(name+'.step')
        shape=Part.makeCompound([p.shape for p in items])
        shape.exportStep(str(path))
        read=Part.read(str(path))
        assert read.isValid() and len(read.Solids)==len(shape.Solids) and abs(read.Volume-shape.Volume)<.02
    with (OUT/'bom.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['编号','名称','每节数量','三节数量','设计说明'])
        writer.writerows((p.code,p.label,p.qty,3*p.qty,p.note) for p in kit)
    (OUT/'fit.json').write_text(json.dumps(stats,indent=2,ensure_ascii=False)+'\n')
    App.closeDocument(doc.Name)
    reopened=App.openDocument(str(native))
    assert all(reopened.getObject(f'N{i:02}_S01').Shape.isValid() for i in STATIONS)
    for mode in range(4):
        reopened.Controls.View=mode
        reopened.recompute()
        assert reopened.N13_S01.Visibility==(mode in (0,3))
    App.closeDocument(reopened.Name)
    print(stats,flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--verify-pump',action='store_true',help='Check local KNF model, never export it')
    import os
    import sys
    import traceback
    try:
        run(cli.parse_args().verify_pump)
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    os._exit(0)
