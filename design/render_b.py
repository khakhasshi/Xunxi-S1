# SPDX-License-Identifier: MIT
"""B1 stills. Run with Blender's Python after `build_b.py mesh`."""
import argparse,gzip,json,sys
from pathlib import Path
import bpy
from mathutils import Quaternion, Vector

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import render as studio

TEMP=HERE.parent/'.build'/'revb'
VIEWS=TEMP/'views'
VIEWS.mkdir(exist_ok=True)
with gzip.open(TEMP/'b1.json.gz','rt') as f:studio.model=data=json.load(f)

# head angle, view vector, framing, perspective focal length, ground treatment
VIEWSPEC={
    'hero':(18,(-.76,-1,.55),(2680,1550),1.06,61,'slate'),
    'lift':(28,(0,-1,.002),(1760,980),1.035,0,None),
    'expose':(0,(-.50,-1,.52),(2170,1440),1.04,0,None),
    'joint':(0,(-.41,-1,.54),(1300,1250),1.10,0,None),
    'split':(0,(-.85,-1,.71),(1810,990),1.055,0,None),
    'power':(0,(.74,1,.37),(1500,1110),1.05,0,None),
    'gear':(0,(0,1,0),(1490,1320),1.04,0,None),
    'air':(0,(-.27,-.7,1.7),(2160,1270),1.05,0,None),
    'airtop':(0,(0,0,1),(1960,1050),1.05,0,None),
    'rear':(0,(.45,1,.38),(1750,965),1.04,0,None),
    'gauges':(0,(-.32,-1,1.8),(1700,1120),1.07,0,None),
}


def include(shot,p,ang):
    c,k,g,extra=p['code'],p['group'],p['zone'],p['special']
    if shot=='gauges':return g=='gauge'
    if g in ('gauge','float'):return False
    if c in ('J43','J44'):
        if (extra or 0)!=ang:return False
    elif c in ('K22','K23','K24','K25','K26','K27','K28'):
        if (extra=='cut')!=(shot=='power'):return False
    if shot=='split' or shot=='joint':return g=='hinge' or (shot=='joint' and g=='cable')
    if shot=='power':return g=='gear'
    if shot=='gear':return g=='gear' and c not in ('K22','K23','K24','K25','K26','K27','K28')
    if shot.startswith('air'):return g in ('air','lines')
    if shot=='rear':return k in ('Head','Electronics','HeadLid') and g not in ('hinge','cable')
    if shot=='expose':return g!='stand'
    return True


def displacement(shot,p):
    c,k,g=p['code'],p['group'],p['zone']
    offset=Vector((0,0,0))
    if shot=='expose':
        if k=='HeadLid':offset.z=92
        elif k=='Electronics' or c=='G38':offset.z=48
        elif g in ('headcase','port'):offset.z=-51
        elif g in ('mask','optics'):offset.x=-29
        elif k=='WheelLid':offset.z=83
        elif g=='wboard':offset.z=40
        elif g=='case':offset.z=-48
    if shot=='split':
        if c in ('J21','J22','J26','J27','J28','J29'):offset.y=-61
        elif c in ('J10','J11','J13','J14','J15'):offset.y=-35
        elif c in ('J18','J19','J20','J23'):offset.y=31
        elif c in ('J16','J17'):offset.y=14
        elif c in ('J24','J25'):offset.x=-26
    return offset


def draw(shot,opt):
    angle,eye,res,pad,lens,floor=VIEWSPEC[shot];objects=[]
    w,h=[round(v*opt.scale) for v in res]
    scene=studio.scene
    scene.render.resolution_x=w;scene.render.resolution_y=h
    frames=data['poses'][str(angle)]
    for p in data['items']:
        if not include(shot,p,angle):continue
        o=bpy.data.objects.new(p['code'],studio.mesh('B'+str(p['special']),p));scene.collection.objects.link(o)
        b,q=frames.get(p['group'],[(0,0,0),(0,0,0,1)])
        o.rotation_mode='QUATERNION';o.rotation_quaternion=Quaternion((q[3],*q[:3]))
        o.location=(Vector(b)+displacement(shot,p))*studio.U
        objects.append(o)
    bpy.context.view_layer.update()
    center,size,rot,d=studio.frame(objects,eye,w/h,pad,lens)
    studio.stage(center,size,bool(floor));scene.render.film_transparent=not floor
    studio.ground.hide_render=not floor
    studio.ground.location.z=-.6003
    if floor:studio.ground.data.materials[0]=studio.mats[floor]
    if eye[1]>0:
        for light in studio.sun:
            light.location.y=2*center.y-light.location.y
            light.rotation_euler=(center-light.location).to_track_quat('-Z','Y').to_euler()
    path=VIEWS/(opt.prefix+shot)
    scene.render.filepath=str(path)+'.png'
    info=dict(center=list(center/studio.U),width=size/studio.U,rotation=list(rot),
              dist=d/studio.U,persp=bool(lens),res=(w,h),pose=angle)
    path.with_suffix('.json').write_text(json.dumps(info,indent=2))
    print('View:',shot,len(objects),'parts',flush=True)
    bpy.ops.render.render(write_still=True)
    for o in objects:bpy.data.objects.remove(o,do_unlink=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('shots',nargs='*')
    cli.add_argument('--samples',type=int,default=30)
    cli.add_argument('--scale',type=float,default=1.)
    cli.add_argument('--prefix',default='')
    cli.add_argument('--cpu',action='store_true')
    opt=cli.parse_args(sys.argv[sys.argv.index('--')+1:]);studio.scene_setup(opt)
    for shot in (opt.shots or VIEWSPEC):draw(shot,opt)
