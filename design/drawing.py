# SPDX-License-Identifier: MIT
"""FreeCAD TechDraw HLR orthographics and a 1:1 mm outline exchange drawing."""
import FreeCAD as App
import Part, TechDraw
import json
from pathlib import Path
from parts import V,T,R,X,Y,Z,O,moved,fork,drum,body,module,oriented
import spec

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'.build'
OUT=ROOT/'工程资料'


def project(items,view):
    rot={'top':R(), 'side':R(X,-90), 'front':R(-Y,Z,-X,'ZXY').inverted(),
         'bottom':R(X,180)}[view]
    s=Part.makeCompound([moved(a.shape,T(O,rot)) for a in items])
    raw=TechDraw.projectEx(s,Z)
    result={}
    for group,indices in (('blend',[1]),('outline',[0,2,3,4])):
        paths=[]
        for i in indices:
            if raw[i].isNull(): continue
            for e in raw[i].Edges:
                if e.Length<.02:continue
                pts=e.discretize(Deflection=.026)
                q=[[round(p.x,3),round(p.y,3)] for p in pts]
                if len(q)>1:paths.append(q)
        result[group]=paths
    return result


def drawings():
    brow=[o for o in module('H') if not o.code.startswith('J') and o.zone not in ('inside',)]
    aft=[o for o in module('T') if o.code.startswith('T') and o.zone!='inside']
    mid=[o for o in body() if o.zone not in ('inside','float')]
    driven=[o for o in body(True) if o.zone not in ('inside','float')]
    buoy=[o for o in body() if o.zone=='float']
    y=list(fork())+list(drum())
    p=oriented(fork(),0,'P')+oriented(drum(),0,'P')
    data={}
    for name,items in [('head',brow),('Y',y),('P',p),('case',mid),('drive',driven),('tail',aft)]:
        for v in ['top','side']:
            data[name+v]=project(items,v)
    st=y+mid+oriented(fork(),spec.PITCH,'P')+oriented(drum(),spec.PITCH,'P')
    second=[o for o in body(True).at(V(spec.PITCH,0,0)) if o.zone not in ('inside','float')]
    data['dry']=project(brow+st+second,'front')
    data['wet']=project(brow+st+second+buoy,'front')
    data['lift']=project(mid+buoy,'front')
    data['saddle']=project(mid+buoy,'side')
    data['underside']=project(st,'bottom')
    return data


def chain():
    yield 0,'head'
    for j,kind in enumerate(spec.PATTERN):
        yield j*spec.PITCH,kind
        yield j*spec.PITCH,('drive' if j+1 in spec.DRIVES else 'case' if j+1<spec.N else 'tail')


def write_dxf(data):
    lines=[]
    def w(*args):lines.extend(str(a) for a in args)
    def layer(n,c):w(0,'LAYER',2,n,70,0,62,c,6,'CONTINUOUS')
    def poly(path,layer,x,y):
        p=[(round(u+x,3),round(v+y,3)) for u,v in path]
        if len(p)==2:
            w(0,'LINE',8,layer,10,p[0][0],20,p[0][1],30,0,11,p[1][0],21,p[1][1],31,0)
        else:
            w(0,'POLYLINE',8,layer,66,1,10,0,20,0,30,0,70,0)
            for a,b in p: w(0,'VERTEX',8,layer,10,a,20,b,30,0)
            w(0,'SEQEND',8,layer)
    def put(part,x,y):
        for group,paths in data[part].items():
            for path in paths:poly(path,group.upper(),x,y)
    w(999,spec.DESIGN_NOTICE)
    w(0,'SECTION',2,'HEADER',9,'$ACADVER',1,'AC1009',9,'$MEASUREMENT',70,1,
      9,'$INSUNITS',70,4,9,'$EXTMIN',10,-400,20,-70,30,0,
      9,'$EXTMAX',10,1700,20,250,30,0,0,'ENDSEC')
    w(0,'SECTION',2,'TABLES',0,'TABLE',2,'LTYPE',70,1,0,'LTYPE',2,'CONTINUOUS',
      70,0,3,'Solid line',72,65,73,0,40,0,0,'ENDTAB',0,'TABLE',2,'LAYER',70,3)
    layer('0',7);layer('OUTLINE',7);layer('BLEND',8)
    w(0,'ENDTAB',0,'ENDSEC',0,'SECTION',2,'BLOCKS',0,'ENDSEC',0,'SECTION',2,'ENTITIES')
    for dx,name in chain():
        put(name+'top',dx,170);put(name+'side',dx,0)
    put('dry',-304,0);put('wet',-304,170)
    w(0,'ENDSEC',0,'EOF')
    (OUT/'S1_orthographic_mm.dxf').write_text('\r\n'.join(lines)+'\r\n',encoding='ascii')


if __name__=='__main__':
    WORK.mkdir(exist_ok=True);OUT.mkdir(exist_ok=True)
    d=drawings()
    for name,v in d.items():
        pts=[p for paths in v.values() for path in paths for p in path]
        print(name,len(pts),[(min(c),max(c)) for c in zip(*pts)])
    (WORK/'projections.json').write_text(json.dumps(d,separators=(',',':')))
    write_dxf(d)
