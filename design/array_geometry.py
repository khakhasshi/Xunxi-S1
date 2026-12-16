# SPDX-License-Identifier: MIT
"""Illustrate four hypothetical sensing sites on recorded MuJoCo states."""
from pathlib import Path
from functools import lru_cache
from math import degrees,atan2
import json
import os
import numpy as np
from PIL import Image,ImageDraw,ImageFont

root=Path(__file__).resolve().parents[1]
src=root/'simulation'/'results'
info=json.loads((root/'simulation/model/cad.json').read_text())
out=root/'dist'/'S1-产品化'
out.mkdir(exist_ok=True,parents=True)
fontfile=next(Path('/System/Library/AssetsV2/com_apple_MobileAsset_Font8').glob('*/AssetData/PingFang.ttc'),None)
@lru_cache(None)
def font(n,bold):
    if os.getenv('S1_CJK_FONT'):return ImageFont.truetype(os.environ['S1_CJK_FONT'],n)
    if not fontfile:raise ValueError('Set S1_CJK_FONT to a Chinese font file')
    return ImageFont.truetype(fontfile,n,index=11 if bold else 3)
W,H=1880,1450
im=Image.new('RGB',(W,H),'#f2f6f6');d=ImageDraw.Draw(im)
navy,muted,blue,teal='#112b39','#4b6978','#2364ae','#007e75'
def txt(x,y,s,n,c=navy,b=False,anchor='lm'):
    d.text((x,y),s,fill=c,font=font(n,b),anchor=anchor)
def record(case):
    with np.load(src/(case+'.npz')) as log:
        q=np.concatenate([log['nose'][:,None,:2], log['links'][:,1:,:2], log['tail'][:,None,:2]],axis=1)
    sites=np.stack([q[:,0],*[(q[:,i]+q[:,i+1])/2 for i in (3,9,13)]],axis=1)
    axis=sites[:,0]-sites[:,3]
    axis/=np.linalg.norm(axis,axis=1,keepdims=True)
    basis=np.stack([axis,np.stack([-axis[:,1],axis[:,0]],axis=1)],axis=2)
    return (q-sites[:,3:])@basis,(sites-sites[:,3:])@basis
straight=record('straight');wave=record('land')
span=np.ptp(wave[1][800:-1,:,1],axis=1)*1000
sprites=[Image.open(root/'B2/station/links'/(k.replace('+','D')+'.png')).convert('RGBA').resize((168,96),Image.Resampling.LANCZOS) for k in info['links']]
d.rectangle((0,0,W,172),fill=navy);d.rectangle((63,41,71,128),fill='#ffba4e')
txt(100,61,'寻息 S1    /    把蛇身变成可变形的传感器阵列',47,'white',True)
txt(101,122,'候选测点：H00 鼻端、B03 / B09 / B13 舱段中心    ·    用 MuJoCo 位姿比较四点的横向展开',27,'#c3dbe3')
txt(W-61,61,'S1    /    几何分析',27,'#75e0cd',True,'rm');txt(W-61,122,'非气体浓度实测',25,'white',False,'rm')
for row,(source,idx,label,sub) in enumerate([(straight,1775,'直列姿态','四点近似共线'),(wave,1775,'弯曲姿态 A','B03 在左，B09 在右'),(wave,2087,'弯曲姿态 B','B03 在右，B09 在左')]):
    q,p=source[0][idx],source[1][idx]
    center=371+row*349
    d.rounded_rectangle((36,center-163,W-36,center+165),18,fill='#ffffff')
    txt(67,center-96,label,34,navy,True);txt(68,center-42,sub,23,muted)
    txt(68,center+50,'横向跨度',22,muted)
    width=1000*np.ptp(p[:,1]);txt(68,center+103,'≈ 0 mm' if width<.1 else f'{width:.0f} mm',38,teal,True)
    d.line((317,center-134,317,center+134),fill='#d6e2e7',width=2)
    scale=600
    def loc(pos):return np.array([749+scale*pos[0],center-scale*pos[1]])
    for j in range(-2,3):
        y=center+j*.10*scale;d.line((358,y,1808,y),fill='#eef3f5',width=1)
    for x in range(359,1805,32):d.line((x,center,x+17,center),fill='#74949d',width=2)
    for sp,a,b in zip(sprites,q,q[1:]):
        v=a-b;ang=degrees(atan2(v[1],v[0]));pic=sp.rotate(ang,expand=True,resample=Image.Resampling.BICUBIC)
        x,y=loc((a+b)*.5);im.paste(pic,(round(x-pic.width/2),round(y-pic.height/2)),pic)
    for i,(name,point) in enumerate(zip(['H00','B03','B09','B13'],p)):
        x,y=loc(point);col=teal if i in (0,3) else blue
        dy=-1 if point[1]>.001 or (row==0 and i%2==0) else 1
        if i in (0,3) and row:dy=1 if i==0 else -1
        ypos=center+dy*139
        d.line((x,y,x,ypos-dy*19),fill=col,width=2)
        d.ellipse((x-10,y-10,x+10,y+10),fill=col,outline='white',width=3)
        val=f'  {point[1]*1000:+.0f} mm' if row and i in (1,2) else ''
        txt(x,ypos,name+val,23,col,True,'mm')
    txt(1808,center-131,f'{idx/100:.2f} s',19,muted,False,'rm')
txt(54,1255,f'22° 轮驱辅助侧摆   /   第 8–29 秒，四测点横向跨度中位数 {np.median(span):.0f} mm；中间 80% 的帧为 {np.percentile(span,10):.0f}–{np.percentile(span,90):.0f} mm。',30,navy,True)
txt(54,1323,'每帧以 B13 至 H00 的连线为参考轴，朝右为前进方向，画面上方为机身左侧。蓝色数值为垂直于参考轴的有符号距离。',25,muted)
txt(54,1377,'两张弯曲快照来自不同位置，用于展示姿态对测点分布的影响。实际搜索需要同一区域的配对测量，并检查气流、偏置与响应时间。',25,muted)
im.save(out/'S1_四测点阵列几何.png')
