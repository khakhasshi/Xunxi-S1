# SPDX-License-Identifier: MIT
# Mechanical design: CERN-OHL-P-2.0.
"""Five non-load-bearing, full-size fit coupons and separate custom-part exports."""
import csv
import Part,MeshPart
from parts import T,R,V,block,cyl,ring,moved
from .common import OUT,rect_bore,DRIVER,IDLER,WZ
from .joint import FIX,OUT as FACE
from spec import DESIGN_NOTICE

SEAT_DIAMETERS=(7.95,8.,8.05)
CENTRES={'C01':(34,33),'C02':(90,33),'C03':(141,33),'C04':(42,89),'C05':(110,89)}
SHAFT_CENTRES=(13,13-DRIVER+IDLER,13-DRIVER+WZ)
CUSTOM=('J12','J16','J21','J23','J24','K13','K18','K19','K20','K21','K30','K33',
        'G22','G23','G35','G40','H40','H41','F10')


def shapes():
    # All coupons rest flat at Z=0. C01 is an interface pattern, not a tap jig.
    fixed=rect_bore(ring(28.5,18.3,0,3),FIX,1.20,-1,4)
    fixed=fixed.cut(block(-30,-24,-1.5,1.5,-1,4))
    output=rect_bore(ring(18,3,0,3),FACE,1.13,-1,4)
    output=output.cut(block(16.3,20,-1,1,-1,4))
    drive=block(-14,14,-22,22,0,3.3,3,'z')
    for pos,r in zip(SHAFT_CENTRES,[2.2,1.51,2.02]):drive=drive.cut(cyl(r,-1,5,0,pos))
    drive=rect_bore(drive,[(-4.5,13),(4.5,13)],.91,-1,5)
    ladder=block(-35,35,-18,18,0,6,3,'z')
    for i,diam in enumerate(SEAT_DIAMETERS):
        x=(i-1)*22
        for y,depth in [(8,3),(-8,2)]:
            ladder=ladder.cut(cyl(2.68,-1,7,x,y)).cut(cyl(diam/2,6-depth,7,x,y))
        for j in range(i+1):ladder=ladder.cut(cyl(.84,-1,7,x+3*(j-i/2),0))
    gauge=block(-18,18,-18,18,0,16,4,'z')
    gauge=gauge.cut(cyl(5.1,-1,17)).cut(cyl(11.2,5.6,17))
    return {'C01':fixed,'C02':output,'C03':drive,'C04':ladder,'C05':gauge}


def save_step(shape,path):
    shape.exportStep(str(path))
    raw=path.read_bytes()
    path.write_bytes(raw.replace(b'HEADER;',b'HEADER;\n/* '+DESIGN_NOTICE.encode()+b' */',1))


def check_exchange(result,solids):
    """Match each exported solid by position and volume, not compound volume.

    OCCT recomputes quadrature on the fillets of each trimmed STEP face. A
    10 ppm part tolerance and 10 µm centroid tolerance control this without
    allowing a smaller part to be dropped or moved in a large assembly.
    """
    assert result.isValid()
    remaining=[(s.Volume,s.CenterOfMass) for s in result.Solids]
    for q in solids:
        v,p=q.Volume,q.CenterOfMass
        match=next((i for i,(u,c) in enumerate(remaining)
                    if abs(v-u)<max(.001,abs(v)*1e-5) and (c-p).Length<.01),None)
        assert match is not None,(v,p)
        remaining.pop(match)
    assert not remaining


def export_parts(items):
    folder=OUT/'试件'
    folder.mkdir(parents=True,exist_ok=True)
    indiv=OUT/'零件STEP'
    indiv.mkdir(exist_ok=True)
    lookup={p.code:p for p in items}
    with (indiv/'零件索引.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csvout=csv.writer(f,lineterminator='\n');csvout.writerow(['编号','名称','件数','用途与待确认项'])
        for code in CUSTOM:
            item=lookup[code]
            assert 'STEP' not in item.source and item.shape.isValid()
            save_step(item.shape,indiv/(code+'.step'))
            csvout.writerow([code,item.label,item.qty,item.note])
    # The bridge and two cheeks are split in the CAD tree to inspect each
    # interface. Export a connected fork too, for an actual one-piece trial.
    fork=lookup['J24'].shape.fuse([lookup[n].shape for n in ('J21','J23')]).removeSplitter()
    assert fork.isValid() and len(fork.Solids)==1
    save_step(fork,indiv/'J21_23_24_fork.step')
    check_exchange(Part.read(str(indiv/'J21_23_24_fork.step')),fork.Solids)
    all_parts=[]
    def mesh(s,path):
        m=MeshPart.meshFromShape(Shape=s,LinearDeflection=.018,AngularDeflection=.10,Relative=False)
        assert m.isSolid() and m.Volume>0,(path,m.Volume)
        m.write(str(path))
    for code,s in shapes().items():
        assert s.isValid() and len(s.Solids)==1 and abs(s.optimalBoundingBox(False).ZMin)<1e-6
        mesh(s,folder/(code+'.stl'))
        all_parts.append(moved(s,T(V(*CENTRES[code],0),R())))
    set_shape=Part.makeCompound(all_parts)
    save_step(set_shape,folder/'S1_B1_gauges.step')
    mesh(set_shape,folder/'S1_B1_gauges.stl')
    # The combined layout fits a 160 × 115 mm rectangle and contains five shells.
    back=Part.read(str(folder/'S1_B1_gauges.step'))
    assert back.isValid() and len(back.Solids)==5
    for code in CUSTOM:
        back=Part.read(str(indiv/(code+'.step')))
        check_exchange(back,lookup[code].shape.Solids)
    print('Re-imported',len(CUSTOM),'parts, one combined fork and five coupons')
