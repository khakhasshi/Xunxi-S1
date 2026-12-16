# SPDX-License-Identifier: MIT
"""Nominal solid, interface, sweep, cross-section and packaging checks for B1."""
from math import pi, radians, sin, tan
from itertools import combinations
import json
import time
from shapely.affinity import rotate,translate
from shapely.geometry import Polygon
from parts import V,T,R,moved,block
from .common import OUT,LOCAL,HX,NOSE,TEETH,PITCH_MAX,MOTION
from .layout import make,located
from .gears import outline,PHASES,AXES,mesh_metrics
from .harness import TRACK,RADIUS
from .head import OPTIC_FACE,WINDOW
from .air import VALVES,PA,PB

EPS=1e-4


def limits(s):
    b=s.optimalBoundingBox(False)
    return (b.XMin,b.XMax,b.YMin,b.YMax,b.ZMin,b.ZMax)


def extent(seq):
    bb=[limits(p.shape) for p in seq]
    return [round(max(t[j+1] for t in bb)-min(t[j] for t in bb),4) for j in (0,2,4)]


def volume_hits(first,second=None,internals=False):
    """Narrow-phase B-rep checks after a tight per-solid bounding-box pass."""
    def pieces(items):
        return [(p.code,i,s,limits(s)) for p in items for i,s in enumerate(p.shape.Solids)]
    a=pieces(first)
    if second is None:pairs=combinations(a,2)
    else:
        b=pieces(second)
        pairs=((x,y) for x in a for y in b)
    results={};calls=0
    for (code,i,s,bs),(other,j,t,bt) in pairs:
        if code==other and not internals:continue
        if any(min(bs[n+1],bt[n+1])-max(bs[n],bt[n])<1e-5 for n in (0,2,4)):continue
        common=s.common(t);calls+=1
        v=abs(common.Volume) if not common.isNull() and common.Solids else 0
        if v>EPS:results[f'{code}.{i} / {other}.{j}']=round(v,6)
    return results,calls


def tooth_sweep():
    profiles=[]
    for teeth in TEETH:
        pts=outline(teeth).discretize(Deflection=.0004)
        p=Polygon([(p.x,p.y) for p in pts]);assert p.is_valid
        profiles.append(p)
    steps=240
    results=[dict(mesh_metrics(n),min_separation_mm=1.,max_overlap_mm2=0.) for n in (0,1)]
    for k in range(steps+1):
        gears=[]
        for i,p in enumerate(profiles):
            phase=PHASES[i]+(1 if i!=1 else -1)*360/TEETH[i]*k/steps
            gears.append(translate(rotate(p,phase,origin=(0,0)),0,AXES[i]))
        for i,(p,q) in enumerate(zip(gears,gears[1:])):
            pair=results[i]
            pair['min_separation_mm']=min(pair['min_separation_mm'],round(p.distance(q),6))
            pair['max_overlap_mm2']=max(pair['max_overlap_mm2'],round(p.intersection(q).area,8))
    assert all(x['min_separation_mm']>.01 and x['contact_ratio']>1 for x in results),results
    return {'samples_per_pair':steps+1,'profile_deflection_mm':.0004,'pairs':results}


def pitch_sweep(items,detailed):
    # All components forward of the bridge stay on its outside half-space.
    # Only hinge, lead and mating walls can meet across the moving interface.
    # Keep the actual adjacent walls; never substitute a slider solely at 0°.
    angles=[0,7,14,21,28] if detailed else list(range(29))
    fixed=[p for p in items if (p.group=='Joint' and p.code!='J43') or p.code in ('K30','K33','K34')]
    moving=[p for p in items if (p.group in ('Head','HeadLid') and p.zone in ('hinge','headcase','hood','cable'))]
    dynamic=next(p for p in items if p.code=='J43')
    hits={};lengths=[];calls=0;bridge=[];pointer=[]
    for angle in angles:
        arm=[located(p,angle) for p in moving]
        arc=located(dynamic,angle)
        test,ncall=volume_hits(arm,[*fixed,arc]);calls+=ncall
        if test:hits[str(angle)]=test
        bad,ncall=volume_hits([arc],fixed);calls+=ncall
        if bad:hits[f'arc{angle}']=bad
        q={p.code:p.shape for p in [*arm,*fixed,arc]}
        # The moving slide length also changes relative to the head's internals.
        tail=next(p for p in arm if p.code=='J44')
        surrounding=[located(p,angle) for p in items if p.group in ('Head','HeadLid','Electronics') and p.zone!='cable']
        bad,ncall=volume_hits([tail],surrounding);calls+=ncall
        if bad:hits[f'slide{angle}']=bad
        lengths.append(sum(q[f'J4{i}'].Volume for i in range(1,5))/(pi*RADIUS**2))
        bridge.append(q['J12'].distToShape(q['J24'])[0])
        pointer.append(q['J46'].distToShape(q['J21'])[0])
        for a,b in (('J44','J41'),('J41','J43'),('J43','J42')):
            assert q[a].distToShape(q[b])[0]<1e-5,(a,b,angle)
    print('Pitch samples:',len(angles),'hits:',hits,flush=True)
    assert not hits and max(lengths)-min(lengths)<.0001
    return {'angles_deg':angles,'solid_booleans':calls,'overlap_mm3':hits,
            'min_bridge_mm':round(min(bridge),3),'min_pointer_mm':round(min(pointer),3),
            'signal_span_mm':round(min(lengths),5),'span_range_mm':round(max(lengths)-min(lengths),7),
            'sliding_stroke_mm':round(TRACK*radians(PITCH_MAX),4)}


def wheel_sweep(items):
    # Check actual wheels, motor shaft and pins against stationary supports.
    # Gear-to-gear geometry is evaluated separately at much finer resolution.
    rotating=[p for p in items if p.group in MOTION]
    fixed=[p for p in items if p.group in ('Gearbox','Chassis','WheelLid')]
    res={};calls=0
    for deg in range(0,360,30):
        current=[located(p,0,deg) for p in rotating]
        hits,n=volume_hits(current,fixed);calls+=n
        if hits:res[deg]=hits
    print('Wheel sweep:',res,flush=True)
    assert not res,res
    return {'samples':12,'step_deg':30,'solid_booleans':calls,'overlap_mm3':res}


def air_checks(parts,stats):
    # Verify independent bores by subtracting the machined parts from their
    # stock. Two separate connected voids must connect the four port centres.
    entries={}
    for index,(sign,x) in enumerate(VALVES):
        y=22*sign
        x0,x1=sorted((x,x+sign*12))
        blank=block(x0,x1,y-7,y+7,-29.8,-8,1.35,'x',.34)
        voids=blank.cut(moved(parts[f'G{22+index}'],T(V(-HX,0,0),R()))).Solids
        def contains(p):
            hits=[j for j,q in enumerate(voids) if q.isInside(p,1e-6,False)]
            assert len(hits)==1,(index,p,hits)
            return hits[0]
        a,b,c,d=[contains(V(x+sign*dx,y,z)) for dx,z in ((.1,PA),(11.9,PA),(.1,PB),(.1,-27))]
        assert a==b and c==d and a!=c,(a,b,c,d)
        entries[f'G{22+index}']={'separate':True,'through_paths':2,
            'machined_void_ml':round((voids[a].Volume+voids[c].Volume)/1000,5)}
    # Test for open tube ends and nominal planar seating at the mating parts.
    contacts=[('G03','G40'),('G40','G22'),('G22','G20'),('G22','G50'),('G50','G54'),
              ('G54','G30'),('G54','G51'),('G51','G55'),('G52','G55'),('G52','G23'),
              ('G23','G21'),('G23','G53'),('G53','G44'),('G44','G45')]
    gap={f'{a}/{b}':round(parts[a].distToShape(parts[b])[0],5) for a,b in contacts}
    assert max(gap.values())<.001,gap
    return {'seats':entries,'mating_faces_mm':gap,'bends':stats,
            'four_lines_mm':round(sum(a['length_mm'] for a in stats.values()),3),
            'four_lines_ml':round(sum(a['ml'] for a in stats.values()),4)}


def verify(detail=False):
    start=time.monotonic();items,stats=make(detail)
    dictionary={p.code:p.shape for p in items}
    # A purchased, unsimplified STEP is a black box. Flag overlaps internal to
    # its own subsolids separately rather than calling them a mating defect.
    bought=[p for p in items if 'STEP' in p.source]
    own=[p for p in items if 'STEP' not in p.source]
    if detail:
        hits,calls=volume_hits(bought,own)
        cross,n=volume_hits(bought);hits.update(cross);calls+=n
    else:hits,calls=volume_hits(items,internals=True)
    print('Static:',len(items),'features;',calls,'booleans;',hits,flush=True)
    assert not hits,hits
    internals={}
    for p in bought:
        if len(p.shape.Solids)>1:
            self_hits,_=volume_hits([p],internals=True)
            internals[p.code]=len(self_hits)
    def distance(a,b):return round(dictionary[a].distToShape(dictionary[b])[0],4)
    def dim(excluded):return extent([p for p in items if p.zone not in excluded])
    results={'model':'local vendor' if detail else 'open interface',
          'features':len(items),'solids':sum(len(p.shape.Solids) for p in items),
          'bare_xyz_mm':dim(('stand','float')),'with_float_xyz_mm':dim(('stand',)),
          'bench_xyz_mm':dim(('float',)),'static_booleans':calls,'static_hits':hits,
          'vendor_features':[p.code for p in bought],'vendor_internal_pairs':internals,
          'motor_to_axle_mm':distance('K12','K21'),'foam_to_motor_mm':distance('K36','K11'),
          'flange_radial_mm':round((44.50-44)/2,3),'seal_seat_wall_mm':5.6,
          'nose_height_above_wheel_plane_mm':round(43+NOSE*sin(radians(PITCH_MAX)),3),
          'ir_ray_at_front_window_mm':round((OPTIC_FACE-WINDOW)*tan(radians(71/2)),3),
          'air':air_checks(dictionary,stats)}
    print('Air and optical checks complete.',flush=True)
    results['pitch']=pitch_sweep(items,detail)
    results['gears']=tooth_sweep()
    results['axle']=wheel_sweep(items)
    dest=LOCAL if detail else OUT
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'checks.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('Checks complete',dest,round(time.monotonic()-start,1),'s',flush=True)
    return results
