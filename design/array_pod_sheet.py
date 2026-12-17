# SPDX-License-Identifier: MIT
"""Illustrate the dry array cassette directly from its public OCC solids (no vendor files)."""
import FreeCAD  # noqa: F401 - initialize the embedded application before Pillow
import numpy as np
import os
from PIL import Image, ImageDraw, ImageFont

from array_pod import OUT, make
from spec import PALETTE


def panel(items,size,eye):
    eye=np.asarray(eye,dtype=float);eye/=np.linalg.norm(eye)
    x=np.cross([0,0,1],eye);x/=np.linalg.norm(x)
    y=-np.cross(eye,x)
    chunks=[]
    for p in items:
        vertices,faces=p.shape.tessellate(.14)
        xyz=np.array([(v.x,v.y,v.z) for v in vertices])
        tri=xyz[np.asarray(faces)]
        normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        lengths=np.linalg.norm(normals,axis=1)
        normals/=np.maximum(lengths[:,None],1e-12)
        rgb=np.array(list(bytes.fromhex(PALETTE[p.colour][0])))
        tint=(.60+.40*np.maximum(0,normals@[-.35,-.45,.82]))[:,None]
        projected=tri@np.stack((x,y,eye),axis=1)
        chunks.append((projected,np.clip(rgb*tint+10,0,255).astype(int)))
    mesh=np.concatenate([v for v,_ in chunks]);col=np.concatenate([v for _,v in chunks])
    pts=mesh[:,:,:2]
    lo=pts.min(axis=(0,1));hi=pts.max(axis=(0,1));scale=min((np.array(size)-40)/(hi-lo))
    pixel=(pts-(lo+hi)/2)*scale+np.array(size)/2
    # Long roof and tube faces overlap in projection. Mean triangle depth paints
    # internal tubes through the lid; interpolate depth per pixel instead.
    w,h=size
    rgb=np.full((2*h,2*w,3),[236,242,243],dtype=np.uint8)
    depth=np.full((2*h,2*w),-np.inf)
    for tri,z,color in zip(pixel*2,mesh[:,:,2],col,strict=True):
        a,b,c=tri
        u=b-a;v=c-a;det=u[0]*v[1]-u[1]*v[0]
        if abs(det)<1.e-7:continue
        x0,y0=np.floor(tri.min(axis=0)).astype(int)
        x1,y1=np.ceil(tri.max(axis=0)).astype(int)+1
        yy,xx=np.ogrid[y0:y1,x0:x1]
        dx,dy=xx+.5-a[0],yy+.5-a[1]
        s=(dx*v[1]-dy*v[0])/det;t=(u[0]*dy-u[1]*dx)/det
        candidate=z[0]+s*(z[1]-z[0])+t*(z[2]-z[0])
        region=depth[y0:y1,x0:x1]
        visible=(s>=0)&(t>=0)&(s+t<=1)&(candidate>region)
        region[visible]=candidate[visible]
        rgb[y0:y1,x0:x1][visible]=color
    return Image.fromarray(rgb).resize(size,Image.Resampling.LANCZOS)


def main():
    kept,kit,_=make()
    canvas=Image.new('RGB',(1440,830),'white');draw=ImageDraw.Draw(canvas)
    def text(pos,s,size,color):
        draw.text(pos,s,font=ImageFont.truetype(os.getenv('S1_CJK_FONT','/System/Library/Fonts/STHeiti Medium.ttc'),size),fill=color)
    draw.rectangle((0,0,1440,114),fill='#122c39')
    text((36,18),'寻息 S1  /  B03 · B09 · B13  共用腹节采样舱',39,'white')
    text((37,75),'干态数字试配   /   mm   /   安装基准：本节前端关节轴心，+X 指向蛇尾',21,'#c9dce4')
    views=[('01  外部接口',kept+kit,'独立进、排气口；四向侧开测风框。'),
           ('02  开盖试装',kept+[p for p in kit if p.code not in ('S01','S17','S18','S19','S20','S21')],
            'Ø24 气室、隔膜泵、原节点板与线束空间。'),
           ('03  独立气路',[p for p in kit if p.code in ('S02','S06','S08','S09','S10','S11','S12','S13','S14','S15','S16')],
            '滤后进气 → 气室 → 泵 → 分离排口。')]
    for i,(title,items,sub) in enumerate(views):
        x=26+465*i
        text((x,135),title,24,'#0c6570')
        canvas.paste(panel(items,(447,345),[1,-1.5,1.55]),(x,180))
        text((x,546),sub,19,'#163b46')
    text((30,612),'端口局部坐标 (X, Y, Z)',24,'#0c6570')
    text((30,658),'进气  (47, −2.4, 37.7)       排气  (44.25, +27.5, 37.7)       风头  (53, −14.8, 37.3)',28,'#122c39')
    text((30,733),'关节轴距 104  /  舱体长 40  /  风罩顶高 39.6  /  鞍下名义净距 0.4：装鞍时不测风。',22,'#4d6570')
    text((30,785),'原创建模与装机外廓，未完成实物标定或水密试验。',18,'#596c74')
    canvas.save(OUT/'inspection.png')


if __name__=='__main__':main()
