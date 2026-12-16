# SPDX-License-Identifier: MIT
"""Run in Blender background mode. Every displayed component is from FreeCAD."""
import bpy
from mathutils import Vector, Matrix, Quaternion
from pathlib import Path
import json, gzip, sys, math, argparse

ROOT=Path(__file__).resolve().parents[1]
TEMP=ROOT/'.build'
VIEWS=TEMP/'views'
VIEWS.mkdir(exist_ok=True)
U=.01


def srgb(h):
    def lin(v):
        v/=255.
        return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
    return (*[lin(v) for v in bytes.fromhex(h)],1.)


def material(name,hex_value,metal,rough):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    nodes,links=mat.node_tree.nodes,mat.node_tree.links
    base=nodes.get('Principled BSDF')
    i=base.inputs
    i['Base Color'].default_value=srgb(hex_value)
    i['Metallic'].default_value=metal
    i['Roughness'].default_value=rough
    if name in ('safety','orange','aqua','chalk','ink','graphite'):
        i['Coat Weight'].default_value=.24
        i['Coat Roughness'].default_value=.26
    if name in ('light','lamp'):
        i['Emission Color'].default_value=srgb(hex_value)
        i['Emission Strength'].default_value=2.4 if name=='light' else 4.2
    if name in ('steel','alloy','ir','titan') and i.get('Anisotropic'):
        i['Anisotropic'].default_value=.19
    if name in ('lens','ge','blue'):
        i['Coat Weight'].default_value=.9
        i['Coat Roughness'].default_value=.068
        i['IOR'].default_value=1.6
        i['Thin Film Thickness'].default_value=330 if name=='ge' else 490
        i['Thin Film IOR'].default_value=1.42
        if name=='lens':
            i['Transmission Weight'].default_value=.11
            i['Metallic'].default_value=.28
            i['Coat Weight'].default_value=.18
            i['Specular IOR Level'].default_value=.19
            i['Thin Film Thickness'].default_value=0
        # Concentric bands on the internal objective / coated thermal window.
        if name in ('ge','blue','lens'):
            tex=nodes.new('ShaderNodeTexCoord')
            sep=nodes.new('ShaderNodeSeparateXYZ')
            links.new(tex.outputs['Generated'],sep.inputs[0])
            yz=nodes.new('ShaderNodeCombineXYZ')
            links.new(sep.outputs['Y'],yz.inputs['X'])
            links.new(sep.outputs['Z'],yz.inputs['Y'])
            dist=nodes.new('ShaderNodeVectorMath');dist.operation='DISTANCE'
            links.new(yz.outputs[0],dist.inputs[0]);dist.inputs[1].default_value=(.5,.5,0)
            ramp=nodes.new('ShaderNodeValToRGB')
            vals=([(0,'020712'),(.173,'010614'),(.193,'024974'),(.27,'12689D'),(.29,'051A36'),
                   (.32,'1873AB'),(.34,'092038'),(.378,'0E5A82'),(.397,'051322'),(.48,'0E233B')] if name!='ge' else
                  [(0,'0F1926'),(.32,'263149'),(.418,'6D4C64'),(.434,'251E35'),(.494,'523044')])
            el=ramp.color_ramp.elements
            el.remove(el[1]);el[0].color=srgb(vals[0][1])
            for value,h in vals[1:]:el.new(value).color=srgb(h)
            links.new(dist.outputs['Value'],ramp.inputs[0]);links.new(ramp.outputs['Color'],i['Base Color'])
    if name in ('rubber','tread','graphite','safety','orange','fin','signal','ink'):
        tex=nodes.new('ShaderNodeTexCoord')
        noise=nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value=165 if name in ('rubber','tread','signal') else 280
        noise.inputs['Detail'].default_value=2
        bump=nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value=.24 if name in ('rubber','tread','signal') else .11
        bump.inputs['Distance'].default_value=.0012
        links.new(tex.outputs['Object'],noise.inputs['Vector'])
        links.new(noise.outputs['Fac'],bump.inputs['Height'])
        links.new(bump.outputs[0],i['Normal'])
    return mat


def scene_setup(opt):
    global scene, mats, cache, ground, camera, sun, world
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.engine='CYCLES'
    scene.cycles.samples=opt.samples
    scene.cycles.use_adaptive_sampling=True
    scene.cycles.adaptive_threshold=.045 if opt.samples<20 else .022
    scene.cycles.max_bounces=6
    scene.cycles.diffuse_bounces=2
    scene.cycles.glossy_bounces=3
    scene.cycles.transmission_bounces=4
    scene.cycles.sample_clamp_indirect=3.
    scene.cycles.use_denoising=True
    if not opt.cpu:
        try:
            p=bpy.context.preferences.addons['cycles'].preferences
            p.compute_device_type='METAL';p.get_devices()
            for device in p.devices: device.use=device.type=='METAL'
            if any(d.use for d in p.devices): scene.cycles.device='GPU'
        except Exception as exc:print('CPU:',exc)
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGBA'
    scene.render.image_settings.color_depth='8'
    scene.render.image_settings.compression=18
    scene.render.filter_size=1.20
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    scene.view_settings.exposure=-.56
    world=bpy.data.worlds.new('Soft ambient');scene.world=world;world.use_nodes=True
    camera=bpy.data.objects.new('Presentation',bpy.data.cameras.new('Presentation'))
    scene.collection.objects.link(camera);scene.camera=camera
    camera.data.clip_start=.001
    camera.data.clip_end=500
    camera.data.sensor_width=36
    camera.data.sensor_fit='HORIZONTAL'
    mats={k:material(k,*s) for k,s in model['palette'].items()}
    mats['white']=material('white','CBD4DA',.03,.53)
    mats['slate']=material('slate','192839',.27,.48)
    bpy.ops.mesh.primitive_plane_add(size=300, location=(0,0,-.431))
    ground=bpy.context.object;ground.name='Studio'
    ground.data.materials.append(mats['white'])
    sun=[]
    for i in range(5):
        light=bpy.data.lights.new('Box'+str(i),'AREA');light.shape='RECTANGLE'
        o=bpy.data.objects.new(light.name,light);scene.collection.objects.link(o)
        sun.append(o)
    cache={}


def stage(center,size,dark=False):
    # Relative distances and power keep the same light balance at both scales.
    w=world.node_tree.nodes.get('Background')
    w.inputs[0].default_value=(.68,.8,.97,1) if dark else (.87,.92,1.,1)
    w.inputs[1].default_value=.24 if dark else .38
    settings=[((-.38,-.33,.88), (.76,.48), 14., (1.,.966,.89)),
              ((.38,.78,.65), (.9,.14), 9., (.68,.848,1.)),
              ((-.64,-.34,.09), (.09,.41), 3.2, (.73,.883,1.)),
              ((.66,-.36,.39), (.64,.31), 7.4, (.93,.975,1.)),
              ((-.17,.04,.9), (.14,.86), 4., (1.,.95,.90))]
    for light,(p,wh,e,colour) in zip(sun,settings):
        light.location=center+Vector(p)*size
        light.rotation_euler=(-Vector(p)).to_track_quat('-Z','Y').to_euler()
        light.data.size=wh[0]*size;light.data.size_y=wh[1]*size
        light.data.energy=e*size*size*(.9 if dark else 1.)
        light.data.color=colour


def mesh(kind,item):
    name=kind+item['code']
    if name not in cache:
        data=bpy.data.meshes.new(name)
        data.from_pydata(item['v'],[],item['f'])
        data.transform(Matrix.Scale(U,4));data.update()
        data.shade_smooth();data.set_sharp_from_angle(angle=math.radians(31))
        data.materials.append(mats[item['colour']]);cache[name]=data
    return cache[name]


def add_objects(shot,pose,wet):
    objects=[]
    frames=model['poses'][pose]
    for idx,(kind,(base,q)) in enumerate(zip(model['kits'],frames)):
        rot=Quaternion((q[3],*q[:3]))
        for item in model['geom'][kind]:
            zone,c=item['zone'],item['code']
            if zone=='float' and not wet:continue
            offset=Vector((0,0,0))
            if shot in ('head','exploded','nose','sniff'):
                if idx!=0:continue
                if shot=='sniff' and zone!='sniff':continue
                if shot=='exploded':
                    if zone=='cover':offset.z=80
                    elif zone=='inside':offset.z=51
                    elif zone in ('mask','optics'):offset.x=-28
                    elif zone=='sniff':offset.z=26
                    elif zone in ('housing','ports'):offset.z=-40
            elif shot in ('module','belly','saddle','sideunit','internals'):
                if not (idx==1 or (idx==0 and c.startswith('J')) or (idx==2 and c.startswith('D'))):continue
                if shot=='saddle' and zone=='float':offset.z=52
                if shot=='internals' and c not in ('D02','D03','D04','J02','J03','B11','B12','B13','W01','W02','W03','W04'):continue
            elif shot in ('tail','rear'):
                if not (idx==15 or (idx==14 and (shot=='rear' or c.startswith('J')))):continue
            elif shot=='drive':
                if idx!=2 or zone!='wheel':continue
            elif shot=='hinge':
                if not ((idx==0 and c.startswith('J')) or (idx==1 and c.startswith('D'))):continue
                if c.startswith('J'):offset.x=-56
                elif c in ('D02','D03','D04'):offset.z=60
            elif shot=='raise' and idx>3:continue
            elif shot=='joint3' and idx not in (1,2,3):continue
            obj=bpy.data.objects.new(f'{idx:02d}_{c}',mesh(kind,item))
            scene.collection.objects.link(obj)
            obj.rotation_mode='QUATERNION';obj.rotation_quaternion=rot
            obj.location=(Vector(base)+offset)*U
            objects.append(obj)
    bpy.context.view_layer.update()
    return objects


def frame(objects,eye,aspect,pad,lens):
    n=Vector(eye).normalized()
    rot=n.to_track_quat('Z','Y') if abs(n.z)<.999999 else Quaternion((1,0,0,0))
    camera.rotation_mode='QUATERNION';camera.rotation_quaternion=rot
    inv=rot.inverted()
    pts=[inv@(o.matrix_world@Vector(p)) for o in objects for p in o.bound_box]
    lo=Vector(min(v[i] for v in pts) for i in range(3));hi=Vector(max(v[i] for v in pts) for i in range(3))
    center=(lo+hi)*.5
    width=max(hi.x-lo.x,(hi.y-lo.y)*aspect)*pad
    if lens:
        camera.data.type='PERSP';camera.data.lens=lens
        f=lens/36.
        for _ in range(8):
            d=width*f
            xs=[(p.x-center.x)*d/(d+center.z-p.z) for p in pts]
            ys=[(p.y-center.y)*d/(d+center.z-p.z) for p in pts]
            center.x+=(max(xs)+min(xs))*.5;center.y+=(max(ys)+min(ys))*.5
            width=max(max(xs)-min(xs),(max(ys)-min(ys))*aspect)*pad
        dist=width*f
    else:
        camera.data.type='ORTHO';camera.data.ortho_scale=width
        dist=width*2
    center=rot@center
    camera.location=center+n*dist
    return center,width,rot,dist


# pose, swim kit, eye, pixels, margin, perspective focal length, studio floor
SHOTS={
 'hero': (0,False,(-.49,-1,.94),(3200,1770),1.105,54,'white'),
 'dark': (0,False,(-.67,-1,.71),(3200,1770),1.12,45,'slate'),
 'front': (0,False,(-1.15,-1,1.16),(3000,1940),1.105,37,'slate'),
 'rise': (0,False,(-.22,-1,.88),(3000,1500),1.09,43,'white'),
 'dry': (0,False,(-.31,-1,1.2),(2800,1400),1.035,0,None),
 'head': (1,False,(-1.10,-.94,.56),(1860,1320),1.065,61,None),
 'nose': (1,False,(-1,0,0),(1360,1070),1.094,0,None),
 'sniff':(1,False,(-.55,-1,.87),(1800,766),1.08,0,None),
 'exploded':(1,False,(-.68,-1,.52),(1760,1720),1.042,0,None),
 'module':(1,False,(-.43,-1,.77),(1420,1040),1.06,0,None),
 'sideunit':(1,False,(0,-1,0),(1460,794),1.05,0,None),
 'saddle':(1,True,(-.47,-1,.57),(1480,1530),1.05,0,None),
 'internals':(1,False,(-.43,-1,.76),(1460,966),1.06,0,None),
 'hinge':(1,False,(-.58,-1,.58),(1460,1360),1.05,0,None),
 'joint3':(1,False,(-.35,-1,.75),(1950,744),1.03,0,None),
 'belly':(1,False,(-.53,-1,-1.44),(1450,1024),1.06,0,None),
 'drive':(1,False,(-1,-.55,.38),(1420,1050),1.05,0,None),
 'wet': (3,True,(-.43,-1,1.62),(2850,1070),1.035,0,None),
 'rear':(1,True,(.32,-1,.47),(2010,902),1.07,0,None),
 'tail':(1,False,(.39,-1,.41),(1600,880),1.05,0,None),
 'raise':(4,False,(0,-1,.001),(2100,930),1.04,0,None),
 'plan':(1,False,(0,0,1),(3900,223),1.02,0,None),
 'profile':(1,False,(0,-1,0),(3900,223),1.02,0,None),
 'waterline':(1,True,(0,-1,0),(3900,248),1.02,0,None),
}


def render(shot,opt):
    pose,wet,eye,(w,h),pad,lens,floor=SHOTS[shot]
    objs=add_objects(shot,pose,wet)
    w,h=round(w*opt.scale),round(h*opt.scale)
    scene.render.resolution_x=w;scene.render.resolution_y=h
    center,size,rot,distance=frame(objs,eye,w/h,pad,lens)
    stage(center,size,floor=='slate')
    scene.render.film_transparent=not floor
    ground.hide_render=not floor
    if floor:ground.data.materials[0]=mats[floor]
    if shot=='belly':
        for light in sun:
            light.location.z=2*center.z-light.location.z
            light.rotation_euler=(center-light.location).to_track_quat('-Z','Y').to_euler()
    path=VIEWS/(opt.prefix+shot)
    scene.render.filepath=str(path)+'.png'
    bpy.context.view_layer.update()
    info=dict(center=list(center/U),width=size/U,rotation=list(rot),
              dist=distance/U,persp=bool(lens),res=[w,h],pose=pose)
    path.with_suffix('.json').write_text(json.dumps(info,indent=2))
    print('Rendering',shot,w,h,'from',len(objs),'features.',flush=True)
    bpy.ops.render.render(write_still=True)
    for o in objs:bpy.data.objects.remove(o,do_unlink=True)


if __name__=='__main__':
    with gzip.open(TEMP/'model.json.gz','rt',encoding='utf8') as src:
        model=json.load(src)
    cli=argparse.ArgumentParser()
    cli.add_argument('shots',nargs='+')
    cli.add_argument('--scale',type=float,default=1.)
    cli.add_argument('--samples',type=int,default=32)
    cli.add_argument('--prefix',default='')
    cli.add_argument('--cpu',action='store_true')
    opt=cli.parse_args(sys.argv[sys.argv.index('--')+1:])
    scene_setup(opt)
    for shot in opt.shots:render(shot,opt)
