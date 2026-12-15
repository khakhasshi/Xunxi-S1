# SPDX-License-Identifier: MIT
"""Generate the GitHub stills and two synchronized gait loops from the release media."""
from pathlib import Path
import argparse

import av
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / 'docs' / 'media'
LANCZOS = Image.Resampling.LANCZOS


def image_assets(views):
    with Image.open(views/'front.png') as original:
        im = ImageOps.contain(original.convert('RGB'), (1600, 842), LANCZOS)
    canvas = Image.new('RGB', (1600, 842))
    left = (canvas.width-im.width)//2
    canvas.paste(im,(left,0))
    for x,w,col in [(0,left,0),(left+im.width,1600-left-im.width,im.width-1)]:
        edge = im.crop((col,0,col+1,842)).resize((w,842))
        canvas.paste(edge,(x,0))
    draw = ImageDraw.Draw(canvas)

    def label(pos, content, size, colour, anchor='lm'):
        try:
            face = ImageFont.truetype('/System/Library/Fonts/Avenir Next.ttc',size,2)
        except OSError:
            face = ImageFont.load_default(size=size)
        draw.text(pos,content,font=face,fill=colour,anchor=anchor)

    gold, light = '#FFAB35', '#F3F8FB'
    for x in (67,84):
        draw.line([(x+11,53),(x,67),(x+11,81)],gold,width=5,joint='curve')
    label((115,68),'OPEN HARDWARE    /    REV A',19,gold)
    label((60,148),'XUNXI  S1',78,light)
    label((1534,690),'AMPHIBIOUS RESCUE SNAKE',32,light,'rm')
    label((1534,752),'FREECAD    /    15 JOINTS    /    MECHANICAL CONCEPT',19,'#C5DFE7','rm')
    canvas.save(MEDIA/'cover.jpg',quality=92,subsampling=0,optimize=True)
    for label_,source in [('head','head'),('wheel-drive','drive'),('tail','rear'),('sensor-stack','exploded')]:
        with Image.open(views/(source+'.png')) as source_image:
            rgba=source_image.convert('RGBA')
            rgba=rgba.crop(rgba.getchannel('A').getbbox())
        tile=Image.new('RGB',(760,504),'#EFF4F6')
        rgba=ImageOps.contain(rgba,(694,446),LANCZOS)
        tile.paste(rgba,((760-rgba.width)//2,(504-rgba.height)//2),rgba)
        tile.save(MEDIA/(label_+'.jpg'),quality=93,subsampling=0,optimize=True)


def animation():
    # One 3.5 s period from each of the two 24 fps chapters, sampled at 12 fps.
    land,water=range(156,240,2),range(504,588,2)
    frames={}
    with av.open(str(ROOT/'S1_机构演示.mp4')) as clip:
        for index,frame in enumerate(clip.decode(video=0)):
            if index>water[-1]: break
            if index in land or index in water:
                frames[index]=frame.to_image().crop((0,184,1920,864)).resize((864,306),LANCZOS)
    stills=[]
    for a,b in zip(land,water):
        frame=Image.new('RGB',(864,614),'#C4D4DA')
        frame.paste(frames[a],(0,0));frame.paste(frames[b],(0,308))
        stills.append(frame)
    # A shared palette keeps the background stable and reduces GIF bandwidth.
    samples=Image.new('RGB',(216,154*len(stills)))
    for idx,img in enumerate(stills):samples.paste(img.resize((216,154)),(0,154*idx))
    palette=samples.quantize(colors=192)
    indexed=[img.quantize(palette=palette,dither=Image.Dither.NONE) for img in stills]
    indexed[0].save(MEDIA/'gaits.gif',save_all=True,append_images=indexed[1:],
                    duration=[80,90,80]*14,loop=0,optimize=False,disposal=1)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--views',type=Path,default=ROOT/'.build'/'views')
    args=parser.parse_args()
    MEDIA.mkdir(exist_ok=True,parents=True)
    image_assets(args.views)
    animation()
