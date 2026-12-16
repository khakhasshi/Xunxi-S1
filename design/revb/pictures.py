# SPDX-License-Identifier: MIT
"""Tessellate *only* the original B1 shapes. Never package supplier CAD."""
import gzip
import json
import MeshPart
import Part
from parts import V,T,R,moved
from spec import PALETTE
from .common import WORK,pose
from .layout import make,LABELS
from .fixtures import shapes,CENTRES
from .harness import middle,sliding


def meshes():
    items,_=make(False)
    data={'palette':PALETTE,'groups':list(LABELS),'poses':{},'items':[]}
    for angle in (0,18,28):
        frames={}
        for k in LABELS:
            p=pose(k,angle)
            frames[k]=[list(p.Base),list(p.Rotation.Q)]
        data['poses'][angle]=frames

    def store(code,colour,group,zone,s,special=None):
        mesh=MeshPart.meshFromShape(Shape=s,LinearDeflection=.028,AngularDeflection=.21,Relative=False)
        vv,ff=mesh.Topology
        data['items'].append(dict(code=code,colour=colour,group=group,zone=zone,
                                  v=[[round(v.x,5),round(v.y,5),round(v.z,5)] for v in vv],f=ff,special=special))

    for p in items:
        assert 'STEP' not in p.source
        store(p.code,p.colour,p.group,p.zone,p.shape)
        if p.code in ('J43','J44'):
            for a in (18,28):store(p.code,p.colour,p.group,p.zone,(middle if p.code=='J43' else sliding)(a),a)
        if p.code in ('K22','K23','K24','K25','K26','K27','K28'):
            far=[s for s in p.shape.Solids if s.CenterOfMass.y<5]
            store(p.code,p.colour,p.group,p.zone,Part.makeCompound(far),'cut')
    for n,(code,s) in enumerate(shapes().items()):
        x,y=CENTRES[code]
        store(code,['safety','aqua','titan','aqua','safety'][n],'Gauges','gauge',moved(s,T(V(x,y,0),R())))
    WORK.mkdir(parents=True,exist_ok=True)
    with gzip.open(WORK/'b1.json.gz','wt',encoding='utf8',compresslevel=3) as f:
        json.dump(data,f,separators=(',',':'))
    print(len(items),'features;',sum(len(p['f']) for p in data['items']),'triangles with view variants')
