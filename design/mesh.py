# SPDX-License-Identifier: MIT
"""Tessellate one copy of each OCC part for presentation, never for STEP."""
import FreeCAD as App
import MeshPart
import Part
from pathlib import Path
import gzip
import json
from parts import module, key
import spec


def export_geometry():
    root=Path(__file__).resolve().parent.parent/'.build'
    root.mkdir(exist_ok=True)
    kits=[key(i) for i in range(spec.N+1)]
    geometry={}
    for kind in sorted(set(kits)):
        shapes=[]
        for f in module(kind):
            mesh=MeshPart.meshFromShape(Shape=f.shape, LinearDeflection=.052,AngularDeflection=.235,Relative=False)
            vv,ff=mesh.Topology
            coords=[[round(p.x,5),round(p.y,5),round(p.z,5)] for p in vv]
            shapes.append(dict(code=f.code,colour=f.colour,label=f.label,zone=f.zone,v=coords,f=ff))
        geometry[kind]=shapes
        print(kind, sum(len(e['f']) for e in shapes),'triangles')

    def frames(mode,phase=0):
        return [[list(p.Base),list(p.Rotation.Q)] for p in spec.poses(App,mode,phase)]
    data=dict(palette=spec.PALETTE,kits=kits,geom=geometry,
              poses=[frames(0),frames(1),frames(2,30),frames(3,70),frames(4)])
    with gzip.open(root/'model.json.gz','wt',encoding='utf-8',compresslevel=4) as f:
        json.dump(data,f,separators=(',',':'),ensure_ascii=False)


if __name__=='__main__':
    export_geometry()
