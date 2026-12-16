# SPDX-License-Identifier: MIT
"""One bill of materials and one transform model shared by CAD, checks and views."""
from dataclasses import replace
from parts import moved
from .common import pose, PITCH_MAX
from .joint import joint
from .harness import route, middle, sliding
from .traction import transmission, casing, bench
from .head import sensing_head
from .air import sampling

LABELS={
    'Head':'活动探头与输出叉', 'HeadLid':'探头快拆背盖', 'Electronics':'上层控制板',
    'Joint':'定端关节与跨轴通道','Chassis':'驱动舱与控制层','WheelLid':'后舱盖与浮材',
    'Gearbox':'横置传动支架','Pinion':'输入轴 · 18 齿','Idler':'惰轮 · 28 齿',
    'Wheels':'贯通轴 · 26 齿与双轮','Stand':'台面夹具',
}
VIEWS=['总成 · 台面试验','开盖 · 双层布置','关节 · 法兰与线束','轮驱 · 开箱',
       '传动 · 三轴齿轮','探头 · 采气与双光','气路 · 独立双阀','外廓 · 移除台架']


def make(detail=False):
    air,stats=sampling(detail)
    items=[*sensing_head(detail),*air,*joint(detail),*route(),*casing(detail),*transmission(detail),*bench()]
    assert len({p.code for p in items})==len(items)
    assert set(p.group for p in items)==set(LABELS)
    return items,stats


def show(p,mode,buoy=False):
    if p.zone=='float': return buoy and mode in (0,7)
    return (True,
            p.zone not in ('hood','wheelcover','wboard','board'),
            p.zone in ('hinge','cable'),
            p.zone in ('case','gear'),
            p.zone=='gear',
            p.zone in ('mask','optics','port','air','lines'),
            p.zone in ('air','lines'),
            p.zone!='stand')[mode]


def located(p,pitch=0.,wheel=0.,lift=0.):
    angle=max(0.,min(PITCH_MAX,pitch))
    shape=p.shape
    if p.code=='J43':shape=middle(angle)
    if p.code=='J44':shape=sliding(angle)
    return replace(p,shape=moved(shape,pose(p.group,angle,wheel,lift)))
