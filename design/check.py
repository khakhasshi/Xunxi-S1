# SPDX-License-Identifier: MIT
"""Engineering checks against the OCC solids, independent of display meshes."""
import FreeCAD as App
import Part
from math import sin, cos, radians, sqrt
from itertools import combinations
from pathlib import Path
import json
from parts import body, drum, fork, key, module, moved, V, T, R, Z, O, X, Y
import spec


def overlap(a,b):
    return all(min(getattr(a,i+'Max'),getattr(b,i+'Max')) >
               max(getattr(a,i+'Min'),getattr(b,i+'Min')) + 1e-5 for i in 'XYZ')


def clashes(items, against=None):
    def solids(it):
        return [(item.code,sol,sol.optimalBoundingBox(False)) for item in it for sol in item.shape.Solids]
    bad = []
    s = solids(items)
    if against is None:
        pairs = combinations(s,2)
    else:
        import itertools
        pairs = itertools.product(s,solids(against))
    for (an,a,aa),(bn,b,bb) in pairs:
        if not overlap(aa,bb):
            continue
        result = a.common(b)
        if not result.isNull() and result.Solids and result.Volume > 1e-4:
            bad.append((an,bn,round(result.Volume,5)))
    return bad


def intramodule():
    errors=[]
    for n, items in [('Head', module('H')), ('Body',body()), ('Drive',body(True)), ('Tail',module('T'))]:
        for a in items:
            assert a.shape.isValid() and all(s.isClosed() and s.Volume > 0 for s in a.shape.Solids), a.code
        issues=clashes(items)
        errors.extend(issues)
        print(n,'intersections in mm^3:', issues)
    return errors


def interfaces():
    # The complete hinge in its local XY plane: the shaft, lip and bearing
    # races are surfaces of revolution and the two D-profiles are separated
    # axially. Check the end, centre and intermediate angles explicitly too.
    errors=[]
    import dataclasses
    for t in (-38,-28,-15,0,15,28,38):
        tr=T(O,R(Z,t))
        errors += clashes(fork(),[dataclasses.replace(b,shape=moved(b.shape,tr)) for b in drum()])
    print('Coaxial hinge intersections:',errors)
    return errors


def bounds():
    by_key={}
    for kind in sorted({key(i) for i in range(spec.N+1)}):
        by_key[kind] = [(f.zone,f.shape.optimalBoundingBox(False)) for f in module(kind)]
    reports=[]
    for wet in (False, True):
        box=App.BoundBox()
        for i, pose in enumerate(spec.poses(App,1)):
            for zone,b in by_key[key(i)]:
                if zone!='float' or wet:
                    for px in (b.XMin,b.XMax):
                        for py in (b.YMin,b.YMax):
                            for pz in (b.ZMin,b.ZMax):
                                box.add(pose.multVec(V(px,py,pz)))
        reports.append([round(v,3) for v in [box.XLength,box.YLength,box.ZLength,box.ZMin,box.ZMax]])
    print('Straight L, W, H, bottom, top:',reports)
    assert abs(reports[0][0]-spec.LENGTH) < .001
    return reports


def swept():
    # Conservative separating-axis test on actual OCC envelope boxes of
    # nonadjacent rigid links; for built-in motions F01 only fits in water.
    bbs={}
    for k in sorted({key(i) for i in range(spec.N+1)}):
        for wet in (False,True):
            bb=App.BoundBox()
            for part in module(k):
                if wet or part.zone!='float':
                    bb.add(part.shape.optimalBoundingBox(False))
            bbs[k,wet]=(bb.Center, (bb.XLength/2,bb.YLength/2,bb.ZLength/2))
    cases=0
    problems=[]
    minimum=1e6
    for mode in range(5):
        for phase in (range(0,360,5) if mode in (2,3) else [0]):
            cases+=1
            frames=[]
            for i,p in enumerate(spec.poses(App,mode,phase)):
                center,half=bbs[key(i),mode==3]
                frames.append((p.multVec(center), [p.Rotation.multVec(v) for v in (X,Y,Z)], half))
            for i,(ca,aa,ha) in enumerate(frames):
                for j,(cb,ab,hb) in enumerate(frames[i+2:],i+2):
                    d=cb-ca
                    if d.Length>400: continue
                    def proj(axis,abc,h): return sum(abs(axis.dot(ai))*hi for ai,hi in zip(abc,h))
                    gap=max(abs(d.dot(ax))-proj(ax,aa,ha)-proj(ax,ab,hb) for ax in aa+ab)
                    if gap<=0: problems.append([mode,phase,i,j])
                    minimum=min(minimum,gap)
    print(cases,'preset samples, non-adjacent OBB separation (mm) >=',round(minimum,2), 'flagged:',problems[:8])
    return cases,round(minimum,2),problems


def audit():
    bad=intramodule()+interfaces()
    dim=bounds()
    poses,margin,flagged=swept()
    assert not bad and not flagged
    # Solid material volume is NOT a sealed displacement calculation. Report
    # the incremental displacement of the detached, non-hollow saddle only.
    float_cc=sum(f.shape.Volume for f in body() if f.code=='F01')/1000
    print('Net solid foam volume per saddle, cm^3:',round(float_cc,2))
    nose=spec.poses(App,4)[0].multVec(V(-spec.NOSE,0,0))
    print('Nose centre above floor at +28 deg:',round(nose.z-dim[0][3],2))
    return dict(bounds=dim,poses=poses,nonadjacent_gap=margin,foam_cc=round(float_cc,3),
                nose_raised=round(nose.z-dim[0][3],2),intersections=bad,flagged=flagged)


if __name__=='__main__':
    data=audit()
    work=Path(__file__).resolve().parent.parent/'.build'
    work.mkdir(exist_ok=True)
    (work/'audit.json').write_text(json.dumps(data,indent=2),encoding='utf8')
