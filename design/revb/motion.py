# SPDX-License-Identifier: MIT
"""Silent B1 motion study. The kinematics come from the CAD, not a physical test."""
from math import sin,cos,radians
from functools import lru_cache
import gzip,json
import av
import numpy as np
from PIL import Image,ImageDraw
from vtkmodules.vtkFiltersCore import vtkTubeFilter
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray,vtkPolyData
from vtkmodules.util.numpy_support import vtk_to_numpy
from film import Rig,txt,smooth,NAVY,MUTED,CYAN,WHITE,YELLOW,FPS,WIDTH,HEIGHT
from .common import WORK,OUT,V,T,pose,AXLE,NOSE,TEETH
from .gears import outline,PHASES,AXES
from .harness import TRACK,SIDE,SPAN,BETA,START,RADIUS

PERIODS=(2,5,6,6,5)
PATH=[('进气滤栅',('G01','G02','G03','G40','G41','G42')),
      ('常闭进气阀',('G22','G20','G50')),('流通式 CO₂ 气室',('G54','G30','G51')),
      ('隔膜泵',('G34','G55','G52')),('常闭排气阀',('G21','G23')),('侧后方排气',('G53','G44','G45'))]


class B1(Rig):
    def __init__(self):
        with gzip.open(WORK/'b1.json.gz','rt') as fp:data=json.load(fp)
        # The two views of the tyre are separate actors; the near side is
        # hidden only for the cutaway of the gear train.
        self.parts={g['code']:g for g in data['items'] if g['special'] is None and g['zone']!='gauge'}
        cut=[{**g,'code':g['code']+'cut'} for g in data['items'] if g['special']=='cut']
        super().__init__({'geom':{'H':list(self.parts.values())+cut},'kits':['H'],'palette':data['palette']})
        self.ren.SetSSAORadius(6.5)
        self.colours={}
        for _,name,_,actor,_ in self.entries:
            self.colours[name]=actor.GetProperty().GetColor()
            if name=='J43':
                pts=vtkPoints();pts.SetNumberOfPoints(64);self.arc=pts
                line=vtkCellArray();line.InsertNextCell(64)
                for i in range(64):line.InsertCellPoint(i)
                poly=vtkPolyData();poly.SetPoints(pts);poly.SetLines(line)
                tube=vtkTubeFilter();tube.SetInputData(poly);tube.SetRadius(RADIUS);tube.SetNumberOfSides(32);tube.CappingOn()
                actor.GetMapper().SetInputConnection(tube.GetOutputPort())

    def draw(self,scene,t):
        height=smooth((t-.035)/.54)*(1-smooth((t-.75)/.25))
        deg=height*28 if scene==1 else 0.
        roll=360*t if scene==2 else 0.
        gap=height*80 if scene==4 else 0.
        stage=min(5,int(t*6))
        center,direction,span=[(V(-17,0,23),V(-.27,-1,.16),606),
                               (V(AXLE,0,-16),V(.78-.63*t,1,.26),162),
                               (V(-129,3,-16),V(-.13,-.82+1.15*t,1.45),220),
                               (V(-48,0,19),V(-.47,-1,.42),706)][scene-1]
        self.cam.SetPosition(*(center+direction.normalize()*2*span));self.cam.SetFocalPoint(*center)
        self.cam.SetViewUp(*( (0,1,0) if scene==3 else (0,0,1) ))
        self.cam.SetParallelScale(span*330/1860);self.cam.SetClippingRange(span,span*3)
        for k in range(64):
            theta=radians(BETA+(SPAN-deg)*k/63)
            self.arc.SetPoint(k,TRACK*cos(theta),SIDE,TRACK*sin(theta))
        self.arc.Modified()
        for _,key,zone,actor,transform in self.entries:
            cut=key.endswith('cut');code=key.removesuffix('cut')
            use_cut=scene==2 and code in ('K22','K23','K24','K25','K26','K27','K28')
            visible=zone!='float' and cut==use_cut
            if scene==2:visible=visible and zone=='gear'
            elif scene==3:visible=visible and zone in ('air','lines')
            elif scene==4:visible=visible and zone!='stand'
            actor.SetVisibility(visible)
            if not visible:continue
            group=self.parts[code]['group']
            frame=pose(group,deg,roll,gap).toMatrix()
            if code=='J44':
                ratio=1.+TRACK*radians(deg)/START
                stretch=T().toMatrix();stretch.A11=ratio;stretch.A14=32*(ratio-1)
                frame=frame*stretch
            if scene==4:
                if zone=='headcase' or zone=='port':frame.A34-=.45*gap
                if zone=='case':frame.A34-=.42*gap
                if zone=='wboard' or code=='G38':frame.A34+=.47*gap
                if zone in ('optics','mask'):frame.A14-=.34*gap
            transform.DeepCopy(frame.A)
            actor.GetProperty().SetColor(*((1,.39,.05) if scene==3 and code in PATH[stage][1] else self.colours[key]))
        self.window.Render();self.snap.Modified();self.snap.Update()
        rgba=vtk_to_numpy(self.snap.GetOutput().GetPointData().GetScalars()).reshape(660,1860,4)
        return Image.fromarray(rgba[::-1].copy()),deg,roll,stage


@lru_cache(None)
def canvas(section):
    if not section:
        im=Image.open(WORK/'views'/'hero.png').convert('RGB').resize((1920,1110),Image.Resampling.LANCZOS).crop((0,15,1920,1095))
        txt(im,(80,65),'XUNXI    /    S1     +     B1',29,YELLOW,'en')
        txt(im,(78,151),'寻息 S1   /   前段综合试验台',66,WHITE,'bold')
        txt(im,(1836,998),'数字样机     ·     单轴俯仰     /     轮驱传动     /     双阀采气',31,WHITE,'medium','rm')
        return im
    text=['抬首与跨轴线束','横置电机与平行轴传动','双阀采气路径','传感与驱动分层'][section-1]
    desc=['线束绕过法兰，头舱内的滑移段补偿弧长变化。这里显示中心线几何，弯折寿命待测。',
          '移开近侧轮查看齿列。惰轮改变中心距，首末轮同向；画面慢放，未计算实际载荷。',
          '橙色依次标出采样路径，未模拟流量。停泵后再拾音，温湿度、气体和图像要结合复核。',
          '双光窗与气路在前，独立轮舱在后。分解距离只用于识别零件，不代表装配顺序。'][section-1]
    im=Image.new('RGB',(WIDTH,HEIGHT),'#F0F5F5');d=ImageDraw.Draw(im)
    d.rectangle((0,0,WIDTH,10),fill=CYAN);d.rectangle((0,886,WIDTH,HEIGHT),fill=NAVY)
    for x in range(80,1860,42):
        for y in range(194,865,42):d.ellipse((x,y,x+1,y+1),'#AABEC2')
    txt(im,(82,56),f'XUNXI    /    S1   B1        +       0{section}   OF   04',21,CYAN,'en')
    txt(im,(80,116),text,50,NAVY,'bold');txt(im,(1840,89),'机械台架  ·  数字演示',26,MUTED,'medium','rm')
    d.line((80,162,1840,162),fill='#C3D1D8',width=2)
    txt(im,(80,1010),desc,26,'#CDDCE3','regular')
    return im


@lru_cache(None)
def profile(n):
    return [(p.x,p.y) for p in outline(n).discretize(Deflection=.005)]


def rotation_diagram(image,roll):
    tile=Image.new('RGBA',(550*2,660*2));draw=ImageDraw.Draw(tile)
    for i,(z,n,phase,colour) in enumerate(zip(AXES,TEETH,PHASES,['#E2A039',CYAN,'#D99428'])):
        theta=radians(phase+roll*26/n*(-1 if i==1 else 1))
        c,s=cos(theta),sin(theta)
        x0,y0=640,2*(320-15.5*(z+15))
        draw.polygon([(x0+31*(c*x-s*y),y0-31*(s*x+c*y)) for x,y in profile(n)],fill=colour)
        draw.ellipse((x0-38,y0-38,x0+38,y0+38),fill=NAVY)
        draw.line((x0,y0,x0+88*c,y0-88*s),width=8,fill='white')
        txt(image,(130,195+y0/2),['18T   INPUT','28T   IDLER','26T   AXLE'][i],26,NAVY,'en')
    image.alpha_composite(tile.resize((550,660),Image.Resampling.LANCZOS),(130,195))


def compose(rig,sec,t):
    if not sec:return canvas(0)
    frame=canvas(sec).copy();render,deg,roll,stage=rig.draw(sec,t)
    frame.paste(render,(390 if sec==2 else 30,195),render)
    if sec==2:
        frame=frame.convert('RGBA');rotation_diagram(frame,roll);frame=frame.convert('RGB')
    if sec==1:
        a='俯仰角  %.1f°      /      线束滑移  %.2f mm'%(deg,TRACK*radians(deg))
        b='鼻端距轮底面  %.1f mm'%(43+NOSE*sin(radians(deg)))
    elif sec==2:a='18 齿    →    28 齿    →    26 齿';b='输入  %.1f°   /   轮轴  %.1f°'%(roll*26/18,roll)
    elif sec==3:a=f'{stage+1:02}    /    '+PATH[stage][0];b='弯管内径  2.50 mm'
    else:a='可拆护盖    /    控制板    /    传感与传动    /    承力壳';b='裸件  280 × 84 × 82 mm'
    txt(frame,(80,938),a,33,WHITE,'bold');txt(frame,(1840,943),b,32,YELLOW,'bold','rm')
    return frame


def movie(preview=False):
    rig=B1()
    if preview:
        out=Image.new('RGB',(1280,1080),'#CFDADC')
        for n in range(5):
            im=compose(rig,n,.61);out.paste(im.resize((638,359),Image.Resampling.LANCZOS),((n%2)*640,(n//2)*360))
        out.save(WORK/'video-preview.jpg',quality=94);rig.window.Finalize();return
    dest=WORK/'B1-video.mp4'
    with av.open(str(dest),'w',options={'movflags':'+faststart'}) as f:
        f.metadata.update(title='寻息 S1 · B1 前段综合试验台',copyright='2026 Xunxi S1 contributors | CC BY 4.0')
        stream=f.add_stream('libx264',rate=FPS);stream.width=WIDTH;stream.height=HEIGHT;stream.pix_fmt='yuv420p'
        stream.options={'crf':'17','preset':'fast'}
        for section,duration in enumerate(PERIODS):
            for frame in range(FPS*duration):
                img=compose(rig,section,frame/(FPS*duration-1))
                vf=av.VideoFrame.from_ndarray(np.asarray(img),format='rgb24')
                for packet in stream.encode(vf):f.mux(packet)
        for packet in stream.encode():f.mux(packet)
    rig.window.Finalize()
    with av.open(str(dest)) as f:
        v=f.streams.video[0]
        assert v.frames==sum(PERIODS)*FPS and (v.width,v.height)==(WIDTH,HEIGHT) and not f.streams.audio
        print(v.frames,'frames:',v.frames/FPS,'seconds')
    dest.replace(OUT/'B1_机构验证.mp4')
