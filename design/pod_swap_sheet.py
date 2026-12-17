# SPDX-License-Identifier: MIT
"""Draw the mating parts and lift-out path from the public B-reps."""

import FreeCAD  # noqa: F401 - initialize bindings before Pillow
import os
from PIL import Image, ImageDraw, ImageFont
from array_pod_sheet import panel
from parts import R, T, V, moved
from pod_swap import OUT, interface
from dataclasses import replace


def main():
    fixed, pod, _, _ = interface()
    lift = [replace(p, shape=moved(p.shape, T(V(0, 0, 34), R()))) for p in pod]
    views = [
        ('01  断电直提', fixed + lift, [1, -1.7, 1.1], '四颗紧固件取下；轮组与关节留在原节。'),
        ('02  固定侧', fixed, [-1, 1, 2], '中间为 12 位插座，四角支座承担压盖力。'),
        (
            '03  拔插接口',
            [p for p in fixed + pod if p.code in ('M01', 'M02', 'M03', 'M04', 'M10')],
            [-1, -1, 1.6],
            '端部偏置键防反装；模块身份跟随插头。',
        ),
    ]
    canvas = Image.new('RGB', (1440, 705), 'white')
    draw = ImageDraw.Draw(canvas)

    def text(x, y, s, size, color):
        path = os.getenv('S1_CJK_FONT', '/System/Library/Fonts/STHeiti Medium.ttc')
        draw.text((x, y), s, font=ImageFont.truetype(path, size), fill=color)

    draw.rectangle((0, 0, 1440, 102), fill='#132c38')
    text(27, 18, '寻息 S1  /  同一传感载荷在 B03 与 B05 间断电互换', 36, 'white')
    text(29, 65, '104 mm 轴距  ·  固定节位 ＋ 可拆模块 ROM-ID  ·  数字台架 A2', 20, '#cde0e8')
    for i, (title, parts, eye, caption) in enumerate(views):
        x = 26 + 465 * i
        if i == 2:
            parts = [
                replace(p, shape=moved(p.shape, T(V(0, 0, 6), R()))) if p.code in ('M03', 'M04', 'M10') else p
                for p in parts
            ]
        text(x, 125, title, 24, '#146c73')
        canvas.paste(panel(parts, (446, 365), eye), (x, 170))
        text(x, 552, caption, 19, '#213b49')
    text(
        29,
        616,
        'B03：偏航 → 偏航    /    B05：俯仰 → 偏航    /    换位后测点沿初始车身纵向移动 208 mm',
        23,
        '#186970',
    )
    text(29, 661, '自绘连接器与器件包络，仅验证名义几何；配合、公差、载流与密封仍需样件。', 18, '#51646e')
    OUT.mkdir(exist_ok=True, parents=True)
    canvas.save(OUT / 'inspection.png')


if __name__ == '__main__':
    main()
