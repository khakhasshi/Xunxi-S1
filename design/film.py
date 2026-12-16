# SPDX-License-Identifier: MIT
"""Silent kinematic study. Rigid frames use the CAD motion definitions verbatim.

VTK renders the FreeCAD triangulations. The wave is shown relative to the body
centroid, without assuming any measured propulsion speed or drag coefficients.
"""
import FreeCAD as App
from pathlib import Path
from functools import lru_cache
from math import sin,radians
from time import monotonic
import sys,glob,gzip,json
import av
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
import vtkmodules.vtkRenderingOpenGL2  # noqa: F401 - register the OpenGL rendering backend
from vtkmodules.vtkRenderingCore import (vtkRenderer,vtkRenderWindow,vtkActor,vtkLight,
        vtkPolyDataMapper,vtkWindowToImageFilter)
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkPolyData,vtkCellArray
from vtkmodules.vtkCommonMath import vtkMatrix4x4
from vtkmodules.vtkFiltersCore import vtkPolyDataNormals
from vtkmodules.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray,vtk_to_numpy
import spec

ROOT=Path(__file__).resolve().parents[1]
TEMP=ROOT/'.build'
IMGS=TEMP/'views'
WIDTH,HEIGHT,FPS=1920,1080,24
NAVY='#142633';MUTED='#526977';ORANGE='#EF6817';CYAN='#037D7D';PALE='#A2B9C4'
YELLOW='#FFAA32';WHITE='#F7FAFC'
V=App.Vector


def smooth(t):
    t=max(0,min(1,t))
    return t*t*(3-2*t)


class Rig:
    def __init__(self,model=None):
        self.ren=r=vtkRenderer();self.window=w=vtkRenderWindow()
        w.SetOffScreenRendering(True);w.SetAlphaBitPlanes(1);w.SetMultiSamples(4)
        w.SetSize(1860,660);w.AddRenderer(r)
        r.SetBackground(.94,.96,.97);r.SetBackgroundAlpha(0.)
        r.SetUseSSAO(True);r.SetSSAORadius(19);r.SetSSAOBias(.32)
        r.SetSSAOKernelSize(20);r.SSAOBlurOn()
        r.AutomaticLightCreationOff()
        for direction,energy,col in [((-.42,-.36,.96),.79,(1.,.98,.95)),
                                     ((.65,.46,.26),.60,(.92,.975,1.)),
                                     ((-.48,-1.,-.12),.42,(.91,.96,1.))]:
            light=vtkLight();light.SetLightTypeToSceneLight();light.SetPosition(*direction)
            light.SetFocalPoint(0,0,0);light.SetColor(*col);light.SetIntensity(energy)
            r.AddLight(light)
        self.snap=vtkWindowToImageFilter();self.snap.SetInput(w);self.snap.SetInputBufferTypeToRGBA()
        self.snap.ReadFrontBufferOff();self.snap.ShouldRerenderOff()
        self.cam=r.GetActiveCamera();self.cam.ParallelProjectionOn()
        self.entries=[]
        if model is None:
            with gzip.open(TEMP/'model.json.gz','rt',encoding='utf8') as src:model=json.load(src)
        meshes={}
        for kind,geom in model['geom'].items():
            for g in geom:
                c=g['code']
                # All sealed internals are occluded except during the head study.
                if kind!='H' and g['zone'] in ('inside','core') and c!='J03':continue
                vv=np.array(g['v'],dtype=np.float32);ff=np.array(g['f'],dtype=np.int64)
                points=vtkPoints();points.SetData(numpy_to_vtk(vv,deep=True))
                cells=vtkCellArray();cells.SetData(3,numpy_to_vtkIdTypeArray(ff.reshape(-1),deep=True))
                poly=vtkPolyData();poly.SetPoints(points);poly.SetPolys(cells)
                n=vtkPolyDataNormals();n.SetInputData(poly);n.SetFeatureAngle(32);n.SplittingOn()
                n.ConsistencyOn();n.ComputePointNormalsOn();n.Update()
                mapper=vtkPolyDataMapper();mapper.SetInputData(n.GetOutput());mapper.ScalarVisibilityOff()
                meshes[kind,c]=mapper
        for idx,kind in enumerate(model['kits']):
            for g in model['geom'][kind]:
                c=g['code']
                if (kind,c) not in meshes:continue
                actor=vtkActor();actor.SetMapper(meshes[kind,c]);actor.PickableOff()
                colour,metal,rough=model['palette'][g['colour']]
                prop=actor.GetProperty();prop.SetColor(*(b/255 for b in bytes.fromhex(colour)))
                prop.SetAmbient(.24);prop.SetDiffuse(.77);prop.SetSpecular(.11+.29*metal)
                prop.SetSpecularPower(18+(1-rough)*53);prop.SetInterpolationToPhong()
                mat=vtkMatrix4x4();actor.SetUserMatrix(mat)
                r.AddActor(actor);self.entries.append((idx,c,g['zone'],actor,mat))

    def draw(self,section,t):
        phase=(t*720+15)%360
        blend=smooth((t-.08)/.52)*(1-smooth((t-.80)/.20))
        if section in (1,4):
            water=section==4
            ps=spec.poses(App,3 if water else 2,phase,swing=spec.AMPLITUDE*smooth((t-.09)/.23))
            nose=ps[0].multVec(V(-spec.NOSE,0,0));tip=ps[-1].multVec(V(spec.TIP,0,0))
            center=V((nose.x+tip.x)/2,(sum(p.Base.y for p in ps[1:])+nose.y+tip.y)/(len(ps)+1),0)
            direction=V(0,-.64,1.0);span=1880 if water else 1950-200*smooth((t-.09)/.23)
        elif section==2:
            ps=spec.poses(App,5,manual=[0,-28*blend]+[0]*(spec.N-2))
            center=V(78,0,60);direction=V(-.22,-1,.115);span=788
        else:
            ps=spec.poses(App,1)
            center=V(-74,0,18);direction=V(-.75+.24*t,-1,.465);span=730
        eye=center+direction.normalize()*span*2
        self.cam.SetFocalPoint(*center);self.cam.SetPosition(*eye);self.cam.SetViewUp(0,0,1)
        self.cam.SetParallelScale(span*330/1860);self.cam.SetClippingRange(span,span*3)
        tr=[p.toMatrix().A for p in ps]
        for idx,code,zone,actor,mat in self.entries:
            visible=(zone!='float' or section==4) and (section!=3 or idx==0) and (section!=2 or idx<4)
            actor.SetVisibility(visible)
            if not visible:continue
            a=tr[idx]
            if section==1 and code in ('K05','K07','K08','K09'):
                turn=App.Placement(V(),App.Rotation(V(0,1,0),-540*t),V(spec.PITCH/2,0,-27))
                a=(ps[idx]*turn).toMatrix().A
            if section==3:
                a=list(a)
                if zone=='cover':a[11]+=80*blend
                elif zone=='inside':a[11]+=51*blend
                elif zone in ('mask','optics'):a[3]-=28*blend
                elif zone=='sniff':a[11]+=26*blend
                elif zone in ('housing','ports'):a[11]-=40*blend
            mat.DeepCopy(a)
        self.window.Render();self.snap.Modified();self.snap.Update()
        pixels=vtk_to_numpy(self.snap.GetOutput().GetPointData().GetScalars())
        return Image.fromarray(pixels.reshape((660,1860,4))[::-1].copy()),phase,blend


@lru_cache(None)
def font(size,style):
    if style in ('regular','medium','bold'):
        filename=glob.glob('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/*/AssetData/PingFang.ttc')[0]
        face={'regular':3,'medium':7,'bold':11}[style]
    elif style=='digits':filename,face='/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf',0
    else:filename,face='/System/Library/Fonts/Avenir Next.ttc',2
    return ImageFont.truetype(filename,size,face)


def txt(image,pos,words,sz,colour=NAVY,style='medium',anchor='lm'):
    ImageDraw.Draw(image).text(pos,words,font=font(sz,style),fill=colour,anchor=anchor)


@lru_cache(None)
def pic(name,width,height):
    a=Image.open(IMGS/(name+'.png')).convert('RGBA')
    a=a.crop(a.getchannel('A').getbbox());a.thumbnail((width,height),Image.Resampling.LANCZOS)
    return a


def paste(image,overlay,x,y):
    image.paste(overlay,(int(x-overlay.width/2),int(y-overlay.height/2)),overlay)


@lru_cache(None)
def intro():
    im=Image.open(IMGS/'front.png').convert('RGB')
    im.thumbnail((1920,1242),Image.Resampling.LANCZOS)
    frame=Image.new('RGB',(1920,1080),'#172431')
    im=im.resize((1670,1080),Image.Resampling.LANCZOS)
    frame.paste(im,(125,0));frame.paste(im.crop((0,0,1,1080)).resize((125,1080)),(0,0))
    frame.paste(im.crop((1669,0,1670,1080)).resize((125,1080)),(1795,0))
    txt(frame,(90,76),'XUNXI   /   RESCUE ROBOTICS',25,YELLOW,'en')
    txt(frame,(86,174),'寻息 S1',94,WHITE,'bold')
    txt(frame,(91,266),'地震搜救用两栖仿生蛇',38,WHITE,'medium')
    txt(frame,(1820,876),'15 关节     /     直列全长 1 816 mm',40,WHITE,'bold','rm')
    txt(frame,(1820,962),'机构概念   ·   基于 FreeCAD 装配的运动学演示',29,'#D1DEE6','regular','rm')
    return frame


@lru_cache(None)
def plate(section):
    bg='#E7F3F4' if section==4 else '#F3F6F7'
    im=Image.new('RGB',(WIDTH,HEIGHT),bg);d=ImageDraw.Draw(im)
    accent=CYAN if section in (3,4) else ORANGE
    for x in range(80,1861,40):
        for y in range(211,851,40):d.ellipse((x-1,y-1,x+1,y+1),fill='#BCCFD6')
    d.rectangle((0,0,WIDTH,9),fill=accent)
    d.line((80,166,1840,166),fill='#C3D1D8',width=2)
    d.rectangle((0,885,WIDTH,HEIGHT),fill=NAVY)
    txt(im,(81,61),f'XUNXI    S1      /      0{section}     OF     04',21,accent,'en')
    title=['陆地  /  直行轮驱与蛇行侧摆','越障  /  前段抬首','停驻  /  头部采样','浅水  /  逐段加大摆幅'][section-1]
    txt(im,(78,112),title,50,NAVY,'bold')
    txt(im,(1840,65),'寻息 S1    ·    机构运动学',28,MUTED,'medium','rm')
    txt(im,(1840,114),['机体随动视角   /   未模拟地面牵引','前段局部   /   J02 为支点',
                       '示意分解   /   省略线束与紧固细节','机体随动视角   /   未模拟水动力'][section-1],23,MUTED,'regular','rm')
    if section in (1,4):
        wet=section==4
        txt(im,(84,947),'柔性尾鳍与脐带缆座' if wet else '4 对主动轮  +  10 对被动轮',33,WHITE,'bold')
        desc=('黄色浮力鞍需预装。入水前停泵、双阀关闭，水下改用水听器与可见光。' if wet else
              '窄缝收直，由橙色侧肋标记的轮组牵引；空间充足时，蛇身依次侧摆。')
        txt(im,(84,1013),desc,27,'#CAD9E0','regular')
        paste(im,pic('rear' if wet else 'drive',350,158),1260,982)
        txt(im,(1515,946),'行波相位',23,PALE,'regular')
    elif section==2:
        txt(im,(84,947),'5 个俯仰轴，分布在每组三个关节的中间',33,WHITE,'bold')
        txt(im,(84,1013),'抬高相机寻找孔隙。这里显示的是鼻端中心高度，实际越障还受重心、扭矩和支撑面限制。',26,'#CAD9E0','regular')
        txt(im,(1400,942),'抬首角',24,PALE,'regular');txt(im,(1625,942),'鼻端中心离地',24,PALE,'regular')
    else:
        txt(im,(1040,263),'主动采气链',42,NAVY,'bold')
        txt(im,(1040,336),'吸气栅   →   进气阀   →   CO₂ 气室   →   泵   →   排气阀',27,CYAN,'medium')
        paste(im,pic('sniff',790,381),1412,588)
        txt(im,(84,947),'先采样，再关泵静听',33,WHITE,'bold')
        txt(im,(84,1013),'比较多点 CO₂ 与环境基线。结合热像、低照度画面和呼喊或敲击声，由救援人员复核。',27,'#CAD9E0','regular')
        txt(im,(1838,974),'异常是线索，不能单独判定生命。',26,'#75DDD8','medium','rm')
    return im


def frame(rig,section,t):
    if section==0:return intro()
    im=plate(section).copy()
    fg,phase,blend=rig.draw(section,t)
    if section==3:
        fg=fg.crop((491,0,1369,660));x=53
    else:x=30
    y=192
    if section!=3:
        a=fg.getchannel('A').filter(ImageFilter.GaussianBlur(11)).point(lambda p:p*.20)
        im.paste('#0F3443',(x+2,y+20,x+2+fg.width,y+20+fg.height),a)
    im.paste(fg,(x,y),fg)
    if section in (1,4):
        txt(im,(1837,950),f'{round(phase):03d}°',46,WHITE,'digits','rm')
        d=ImageDraw.Draw(im);d.rectangle((1515,1007,1837,1015),fill='#42596B')
        d.rectangle((1515,1007,1515+int(phase/360*322),1015),fill=YELLOW if section==1 else '#75DDD8')
    if section==2:
        deg=28*blend;h=43+(spec.PITCH+spec.NOSE)*sin(radians(deg))
        txt(im,(1400,1004),f'{deg:.1f}°',49,YELLOW,'digits')
        txt(im,(1625,1004),f'{h:.0f} mm',49,WHITE,'digits')
    return im


def main():
    rig=Rig()
    if '--preview' in sys.argv:
        for i in range(5):
            t0=monotonic();im=frame(rig,i,.58);print(i,round(monotonic()-t0,3))
            im.resize((960,540),Image.Resampling.LANCZOS).save(TEMP/f'frame{i}.png')
        rig.window.Finalize();return
    target=TEMP/'motion.mp4'
    with av.open(str(target),'w',options={'movflags':'+faststart'}) as out:
        out.metadata.update(title='Xunxi S1 | 寻息 S1 · 机构演示',
                            copyright='(c) 2026 khakhasshi and Xunxi S1 contributors | CC BY 4.0',
                            comment=spec.SOURCE)
        stream=out.add_stream('libx264',rate=FPS);stream.width=WIDTH;stream.height=HEIGHT
        stream.pix_fmt='yuv420p';stream.options={'crf':'17','preset':'fast','tune':'animation'}
        for k,duration in enumerate((3,7,5,6,7)):
            print('chapter',k,flush=True)
            for f in range(FPS*duration):
                img=frame(rig,k,f/(FPS*duration-1))
                video=av.VideoFrame.from_ndarray(np.asarray(img),format='rgb24')
                for packet in stream.encode(video):out.mux(packet)
        for packet in stream.encode():out.mux(packet)
    rig.window.Finalize()
    with av.open(str(target)) as src:
        s=src.streams.video[0]
        assert (s.width,s.height,s.frames)==(WIDTH,HEIGHT,FPS*28) and not src.streams.audio
        print('Verified:',s.width,s.height,s.frames,s.frames/FPS,'s')
    target.replace(ROOT/'S1_机构演示.mp4')


if __name__=='__main__':main()
