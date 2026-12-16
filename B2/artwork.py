# SPDX-License-Identifier: MIT
"""Render the original S1 CAD links into transparent top-view station sprites."""

import sys

import mujoco as mj
import numpy as np
from PIL import Image
from tools import HERE

sys.path.insert(0, str(HERE.parent / 'simulation'))
from model import CAD, LINKS, load


def generate():
    model = load(visuals=True)
    d = mj.MjData(model)
    mj.mj_forward(model, d)
    out = HERE / 'station' / 'links'
    out.mkdir(exist_ok=True, parents=True)
    camera = mj.MjvCamera()
    camera.elevation = -90
    camera.azimuth = 90
    camera.distance = 2.0
    camera.orthographic = True
    model.vis.global_.orthographic = True
    model.vis.global_.fovy = 0.16
    group = model.geom_group.copy()
    opt = mj.MjvOption()
    opt.geomgroup[:] = 0
    opt.geomgroup[2] = 1
    with mj.Renderer(model, width=560, height=320) as render:
        for kind in dict.fromkeys(CAD['links']):
            idx = CAD['links'].index(kind)
            name = LINKS[idx]
            center = d.xpos[model.body(name).id].copy()
            center[0] += 0.082 if idx == 0 else (-0.098 if name == 'T15' else -0.052)
            camera.lookat[:] = center
            for j, owner in enumerate(model.geom_bodyid):
                model.geom_group[j] = (
                    2 if group[j] == 2 and model.body(owner).name.split('_')[0] == name else 4
                )
            render.update_scene(d, camera=camera, scene_option=opt)
            rgb = render.render()
            render.enable_depth_rendering()
            depth = render.render()
            render.disable_depth_rendering()
            mask = np.where(depth < 3.0, 255, 0).astype(np.uint8)
            if mask.mean() < 5 or mask.mean() > 180:
                raise ValueError((kind, mask.mean()))
            image = Image.fromarray(np.dstack((rgb, mask)))
            image.resize((350, 200), Image.Resampling.LANCZOS).save(
                out / (kind.replace('+', 'D') + '.png'), optimize=True
            )
            print(name, kind, image.getbbox())


if __name__ == '__main__':
    generate()
