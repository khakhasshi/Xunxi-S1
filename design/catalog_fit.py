# SPDX-License-Identifier: MIT
"""Inspect local manufacturer STEP files against the S1 Rev A envelopes.

The optional models are *not* part of the project's open hardware licence.
Keep both inputs and the resulting comparison document in the ignored dist/.
Run with the Python bundled in FreeCAD. See docs/standard-parts.md.
"""
import FreeCAD as App
import Part
import json
import os
import sys
import traceback
from pathlib import Path
from itertools import combinations

from parts import O, X, Y, Z, V, T, R, moved, drum, fork, body, block, cyl
from payload import head
from spec import PITCH

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT/'dist'/'S1-选型'
CAD = LOCAL/'原厂STEP'
RESULT = LOCAL/'S1_标准件试装.FCStd'
SOURCES = {
    'RM_WHJ03': 'RealMan · WHJ03-M-D33-100-N',
    'Pololu_3042': 'Pololu · 3042 / 150:1 HPCB 12V',
    'Pololu_5219': 'Pololu · 5219 / 侧插编码器',
    'Pololu_4036': 'Pololu · 4036 / DRV8876',
    'KNF_NMP03S': 'KNF · NMP 03 KPDC-S',
    'LEE_LFN_Flange': 'Lee · LFN 双向隔离阀（系列外形）',
    'LEE_LHD_Ported': 'Lee · LHD 管接式（系列外形）',
    'LEE_LHD_PlugIn': 'Lee · LHD 插装式（系列外形）',
    'BR_Bar02_R2': 'Blue Robotics · Bar02 R2（完整带线）',
    'BR_WLP_M10_7p5': 'Blue Robotics · WetLink M10 7.5',
    'ruthex_M2': 'ruthex · RX-M2x4',
    'ruthex_M2p5': 'ruthex · RX-M2.5x5.7',
    'ruthex_M3': 'ruthex · RX-M3x5.7',
}
MODES = ['01 · 关节同轴试放', '02 · 原位轮驱', '03 · 轮驱上移 5 mm',
         '04 · 探头气路改排试放', '05 · 原厂件一览（Bar02 隐去引线）']


def bounds(s):
    return s.optimalBoundingBox(False)


def lengths(s):
    b=bounds(s)
    return [round(v,4) for v in (b.XLength,b.YLength,b.ZLength)]


def centered(s, pos, rot=None):
    out=moved(s,T(O,rot or R()))
    return moved(out,T(pos-bounds(out).Center,R()))


def intersections(a,others):
    """Positive-volume overlaps only. Contacts and clearances are separate."""
    aa=bounds(a)
    result={}
    for key,b in others.items():
        if not aa.intersect(bounds(b)): continue
        overlap=a.common(b)
        if not overlap.isNull() and overlap.Solids and overlap.Volume>1e-4:
            result[key]=round(overlap.Volume,3)
    return result


def gas_cell():
    # Conservative, simplified body and pin space per SprintIR-R drawing p.5.
    # Ports face the same way. This is not a supplier STEP.
    return Part.makeCompound([cyl(12,-123,-104.8,0,-16,'x'),
        *[cyl(2.2,-104.8,-98.8,y,-16,'x') for y in (-5,5)],
        block(-127.5,-123,-7.4,5.4,-21.8,-12.8)])


def study():
    raw={}
    evidence={}
    for name,label in SOURCES.items():
        s=Part.read(str(CAD/(name+'.step')))
        if s.isNull() or not s.Solids or not s.isValid():
            raise ValueError('Invalid vendor solid '+name)
        raw[name]=s
        evidence[name]=dict(label=label,xyz_mm=lengths(s),solids=len(s.Solids))
    # A 295 mm flying lead would obscure every other component in the catalogue.
    bar=Part.makeCompound([s for s in raw['BR_Bar02_R2'].Solids if bounds(s).YMin>=-20.01])
    evidence['BR_Bar02_R2']['rigid_mm']=lengths(bar)
    j={f.code:f.shape for f in list(fork())+list(drum()) if f.code not in ('D02','D03')}
    whj=centered(raw['RM_WHJ03'],O,R(Y,-90))
    m=PITCH/2
    k={f.code:f.shape for f in body(True) if f.code not in ('K03','K04') and f.zone!='float'}
    # The two Pololu models both have their gearhead mounting plane at +9 mm,
    # but 3042 is supplied along Z and 5219 along X. K02 top face is -19.45.
    motor=moved(raw['Pololu_3042'],T(V(m,0,-10.45),R(X,180)))
    other=moved(raw['Pololu_5219'],T(V(m,0,-10.45),R(Y,90)))
    raised=moved(motor,T(V(0,0,5),R()))
    board=centered(raw['Pololu_4036'],V(m,18,-4.95+2.816/2),R(Z,90))
    # Replace just the positive-Y controller half; the opposite half stays.
    tray={n:q for n,q in k.items() if n not in ('K10','K11')}
    for n in ('K10','K11'):
        tray[n]=next(s for s in k[n].Solids if s.CenterOfMass.y<0)
    h={f.code:f.shape for f in head()}
    pump=centered(raw['KNF_NMP03S'],V(-66,0,-16),R(Z,-90))
    valve=centered(raw['LEE_LFN_Flange'],V(-127,0,-16),R(Y,90))
    # Trial: replace the entire downstream gas train except the rear fitting,
    # retain the stock walls, acoustic ports, optics, and main electronics.
    replaced={'G04','G05','G06','G07','G08','G09','G12','G13'}
    fixed={n:q for n,q in h.items() if n not in replaced}
    layout={'GSS_approx':gas_cell(),
            'Pump':centered(raw['KNF_NMP03S'],V(-63,0,-15),R(V(1,1,1),-120)),
            'Inlet':centered(raw['LEE_LFN_Flange'],V(-86,-22,-16),R(Y,-90)),
            'Outlet':centered(raw['LEE_LFN_Flange'],V(-86,22,-16),R(Y,90))}
    reports={
        'WHJ03_replace_D02_D03':intersections(whj,j),
        '3042_replace_K03_K04':intersections(motor,k),
        '5219_replace_K03_K04':intersections(other,k),
        '3042_raise_5':intersections(raised,k),
        '4036_replace_positive_K10_K11':intersections(board,{**tray,'motor':motor}),
        'NMP03S_at_G07':intersections(pump,{n:q for n,q in h.items() if n!='G07'}),
        'LFN_at_G04':intersections(valve,{n:q for n,q in h.items() if n!='G04'}),
    }
    for name,s in layout.items():
        reports['new_air_'+name]=intersections(s,{**fixed,**{n:q for n,q in layout.items() if n!=name}})
    # Distances here are between the four new items, not a tube-routing allowance.
    gaps={a+' / '+b:round(layout[a].distToShape(layout[b])[0],3) for a,b in combinations(layout,2)}
    results=dict(parts=evidence,intersections_mm3=reports,air_gaps_mm=gaps,
                 shaft_gap_after_lift_mm=round(raised.distToShape(k['K05'])[0],3))
    (LOCAL/'fit.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in results.items() if k!='parts'},indent=2))
    return raw,bar,j,whj,k,motor,raised,board,fixed,layout,reports


def make_document(data):
    import FreeCADGui as Gui
    Gui.showMainWindow()
    import PartGui  # noqa: F401 - register FreeCAD's shape view providers
    from pivy import coin  # noqa: F401 - register the camera bindings
    raw,bar,j,whj,k,motor,raised,board,fixed,layout,reports=data
    doc=App.newDocument('S1CatalogFit','S1 · 标准件比对')
    doc.CreatedBy='Xunxi S1 · Local fit study'
    doc.Comment='本地选型用。原厂模型权利由相应厂商保留。橙红色表示与试放件相交的原件，青色为候选件。'
    doc.License='Mixed: manufacturer CAD for local fit evaluation; see individual owners'
    doc.LicenseURL=''
    control=doc.addObject('App::VarSet','Study')
    control.Label='00  选择工位  │  View'
    control.addProperty('App::PropertyEnumeration','View','S1','选择试放或原厂件一览，按 V、F 适配')
    control.View=MODES
    control.addProperty('App::PropertyString','Legend','S1')
    control.Legend='青色=候选件；橙红=重叠的原件；透明=参照；金色=气室估算'
    control.setEditorMode('Legend',1)
    groups=[]
    for idx,n in enumerate(MODES):
        g=doc.addObject('App::Part','Scenario'+str(idx));g.Label=n
        groups.append(g)

    def put(idx,key,s,colour,trans=0,description='',offset=O):
        o=groups[idx].newObject('Part::Feature','FitItem')
        o.Label=f'{idx+1:02d} · {key}'
        o.Shape=moved(s,T(offset,R()))
        o.addProperty('App::PropertyString','Details','S1');o.Details=description
        o.setExpression('Visibility',f'Study.View == {idx} ? 1 : 0')
        v=o.ViewObject;v.DisplayMode='Shaded'
        v.ShapeColor=tuple(k/255 for k in bytes.fromhex(colour));v.Transparency=trans
        v.AngularDeflection=15.;v.Deviation=.15

    def context(idx,station,ids,hit,offset=O):
        for n in ids:
            conflict=hit.get(n,0)>0
            msg=(f'此原件与候选件重合体积 {hit[n]} mm³' if conflict else 'Rev A 参照')
            put(idx,n+('  ·  干涉' if conflict else ''),station[n],
                'FC5225' if conflict else '688496',57 if conflict else 80,msg,offset)

    context(0,j,['D01','D04','J01','J02','J03'],reports['WHJ03_replace_D02_D03'])
    put(0,'WHJ03 · 法兰 Ø44',whj,'0FBEBC',0,'原厂 STEP 同轴居中；旧扭矩轴、叉耳和密封盒需重新设计')
    offset=V(-PITCH/2,0,12)
    for idx,s,test in [(1,motor,'3042_replace_K03_K04'),(2,raised,'3042_raise_5')]:
        context(idx,k,['K01','K02','K05','K06','K07','K08','B13'],reports[test],offset)
        put(idx,'Pololu 3042',s,'14B5AE',0,'轴线位于横轴正上方，未加入新伞齿轮',offset)
        put(idx,'4036 · 取代正 Y 侧 K10/K11',board,'218862',0,'无排针及插头',offset)
    context(3,fixed,['H01','H23','G03','G10','A03','A04','A06','E01'],{},V(95,0,9))
    for n,s in layout.items():
        put(3,{'Pump':'NMP 03 S','Inlet':'LFN 进气','Outlet':'LFN 排气','GSS_approx':'SprintIR-R-5 · 估算包络'}[n],
            s,'FFAC29' if n=='GSS_approx' else '00BBB9',0,'仅空间试排，未含管路、阀座、紧固件与接线',V(95,0,9))
    palette=['00A9A4','457DAF','DA9B34','448C70']
    for i,(n,s) in enumerate(raw.items()):
        if n=='BR_Bar02_R2':s=bar
        q=centered(s,V((i%5-2)*60,(1-i//5)*63,0))
        put(4,SOURCES[n].replace('完整带线','仅刚体'),q,palette[i%4],0,
            '原厂件，mm：'+' × '.join(str(x) for x in lengths(s)))
    control.View=0;doc.recompute()
    view=Gui.getDocument(doc.Name).activeView()
    cam=view.getCameraNode()
    z=V(-.52,-1,.63).normalize();x=Z.cross(z).normalize()
    cam.orientation.setValue(*R(x,z.cross(x),z,'ZXY').Q)
    cam.position.setValue(*(z*440));cam.height.setValue(110);cam.focalDistance.setValue(440.)
    staging=ROOT/'.build'/'S1CatalogFit.FCStd'
    staging.parent.mkdir(exist_ok=True)
    if staging.exists():staging.unlink()
    doc.saveAs(str(staging));App.closeDocument(doc.Name)
    doc=App.openDocument(str(staging))
    for idx in range(len(MODES)):
        doc.Study.View=idx;doc.recompute()
        selected=[o for o in doc.Objects if o.TypeId=='Part::Feature' and o.Visibility]
        assert selected and all(o.Label.startswith(f'{idx+1:02d} · ') and not o.Shape.isNull() for o in selected)
        print('view',idx+1,'features',len(selected))
    App.closeDocument(doc.Name)
    staging.replace(RESULT)


if __name__=='__main__':
    rc=0
    try:
        data=study()
        if '--measure' not in sys.argv:make_document(data)
    except Exception:
        traceback.print_exc();rc=1
    sys.stdout.flush();sys.stderr.flush();os._exit(rc)
