# SPDX-License-Identifier: MIT
"""Build the complete S1 land MJCF, including passive wheels and a free base."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco as mj

HERE = Path(__file__).resolve().parent
FOLDER = HERE / 'model'
XML = FOLDER / 'S1_land.xml'
CAD = json.loads((FOLDER / 'cad.json').read_text())
PATTERN = CAD['pattern']
DRIVES = tuple(CAD['drives'])
N = len(PATTERN)
PITCH = CAD['pitch']
LINKS = ['H00', *[f'B{i:02d}' for i in range(1, N)], f'T{N:02d}']
SPINE = [f'J{i:02d}' for i in range(1, N + 1)]
POWER = [f'drive_{i:02d}' for i in DRIVES]
ACTIVE_R = 0.016
FREE_R = 0.0115
AXLE_TORQUE = 0.048
JOINT_TORQUE = 3.0
TIRE_MU = 0.70
DT = 0.001


def numbers(values):
    return ' '.join(f'{x:.12g}' for x in values)


def tag(parent, kind, **attrs):
    return ET.SubElement(
        parent,
        kind,
        {name: numbers(v) if isinstance(v, (tuple, list)) else str(v) for name, v in attrs.items()},
    )


def document():
    root = ET.Element('mujoco', model='Xunxi S1 / dry ground')
    tag(
        root,
        'compiler',
        angle='degree',
        meshdir='meshes',
        inertiafromgeom='false',
        autolimits='true',
        balanceinertia='false',
    )
    tag(
        root,
        'option',
        timestep=DT,
        gravity='0 0 -9.81',
        solver='Newton',
        integrator='implicitfast',
        cone='elliptic',
        iterations=35,
        tolerance='1e-9',
        impratio='5',
        jacobian='dense',
    )
    tag(root, 'statistic', center='0 0 0.04', extent='2.1', meansize='.045')
    visual = tag(root, 'visual')
    tag(visual, 'global', azimuth='90', elevation='-61', offwidth=1920, offheight=1080, fovy='32')
    tag(visual, 'quality', shadowsize=2048, offsamples=4, numslices=36, numstacks=18)
    tag(visual, 'map', znear=0.005, zfar=30, shadowscale=1.5)
    tag(visual, 'headlight', ambient='.38 .40 .42', diffuse='.44 .44 .44', specular='.16 .16 .16')
    # Mask 1: ground, 2: rolling elements, 4: chassis. Wheels interact only
    # with the floor, chassis also with other non-neighbour chassis parts.
    default = tag(root, 'default')
    tag(
        default,
        'geom',
        solref='.005 1',
        solimp='.92 .985 .0006',
        density=0,
        condim=3,
        friction='.32 .0002 .00001',
        group=3,
        contype=4,
        conaffinity=5,
        rgba='.7 .2 .08 0',
    )
    rubber = tag(default, 'default', **{'class': 'tire'})
    # Smooth compliance at first touch avoids wheel-load chatter in this
    # multiply supported chain. This is an assumed contact law, not tyre data.
    tag(
        rubber,
        'geom',
        type='cylinder',
        euler='90 0 0',
        condim=6,
        priority=2,
        solref='.012 1',
        solimp='.02 .97 .0008 .5 2',
        friction=(TIRE_MU, 0.00025, 0.00010),
        contype=2,
        conaffinity=1,
    )
    paint = tag(default, 'default', **{'class': 'appearance'})
    tag(paint, 'geom', type='mesh', contype=0, conaffinity=0, group=2, rgba='.5 .5 .5 1')
    assets = tag(root, 'asset')
    tag(
        assets,
        'texture',
        name='tile',
        type='2d',
        builtin='checker',
        mark='edge',
        width=512,
        height=512,
        rgb1='.55 .60 .63',
        rgb2='.535 .585 .615',
        markrgb='.39 .455 .49',
    )
    tag(
        assets,
        'material',
        name='hard_floor',
        texture='tile',
        texuniform='true',
        texrepeat='2 2',
        reflectance=0,
        specular=0.025,
        shininess=0.1,
    )
    for name, rgb in CAD['colors'].items():
        color = tuple(c / 255 for c in bytes.fromhex(rgb)) + (1,)
        tag(
            assets,
            'material',
            name=name,
            rgba=color,
            specular=0.25,
            shininess=0.34,
            emission=0.55 if name in ('lamp', 'light') else 0,
        )
    meshes = {
        stem
        for bodies in CAD['sets'].values()
        for part in bodies.values()
        for stem in part['meshes'].values()
    }
    for stem in sorted(meshes):
        tag(assets, 'mesh', name=stem, file=stem + '.stl', scale='.001 .001 .001', inertia='shell')
    world = tag(root, 'worldbody')
    tag(
        world,
        'light',
        name='key',
        type='directional',
        pos='0 -1 3',
        dir='-.25 .38 -1',
        diffuse='.54 .53 .5',
        specular='.24 .24 .24',
    )
    tag(
        world,
        'geom',
        type='plane',
        size='0 0 .1',
        name='floor',
        material='hard_floor',
        group=0,
        rgba='.5 .5 .5 1',
        contype=1,
        conaffinity=6,
        priority=0,
    )
    exclusion = tag(root, 'contact')
    motors = tag(root, 'actuator')
    for joint in SPINE + POWER:
        limit = JOINT_TORQUE if joint in SPINE else AXLE_TORQUE
        tag(
            motors,
            'motor',
            name='motor_' + joint,
            joint=joint,
            ctrlrange=(-limit, limit),
            forcerange=(-limit, limit),
            gear=1,
        )

    def mass_and_mesh(body, info):
        tag(body, 'inertial', pos=info['xyz'], mass=info['kg'], fullinertia=info['inertia'])
        for color, mesh in info['meshes'].items():
            tag(body, 'geom', mesh=mesh, material=color, **{'class': 'appearance'})

    parent = world
    for i, (name, kind) in enumerate(zip(LINKS, CAD['links'], strict=True)):
        bodies = CAD['sets'][kind]
        if i == 0:
            # Local CAD +X is tailward. At rest the nose points to world +X.
            link = tag(parent, 'body', name=name, pos=(PITCH * (N - 1) / 2, 0, 0.0432), quat='0 0 0 1')
            tag(link, 'freejoint', name='unconstrained_root')
            tag(link, 'site', name='nose', pos=(-CAD['nose'], 0, 0), size=0.001, rgba='0 0 0 0')
            tag(
                link,
                'camera',
                name='follow',
                mode='trackcom',
                pos=(PITCH * (N - 1) / 2, 0.93, 1.97),
                xyaxes='-1 0 0 0 -.904 .427',
                fovy=35,
            )
        else:
            link = tag(parent, 'body', name=name, pos=(0 if i == 1 else PITCH, 0, 0))
            yaw = PATTERN[i - 1] == 'Y'
            limit = CAD['limits'][0 if yaw else 1]
            tag(
                link,
                'joint',
                name=SPINE[i - 1],
                type='hinge',
                axis='0 0 1' if yaw else '0 1 0',
                range=(-limit, limit),
                damping=0.085,
                armature=0.012,
                frictionloss=0.015,
                solreflimit='.005 1',
            )
            tag(exclusion, 'exclude', body1=LINKS[i - 1], body2=name)
        mass_and_mesh(link, bodies['link'])
        if i == 0:
            tag(link, 'geom', type='box', name='head_shell', pos='-.098 0 0', size='.066 .040 .036')
            for j in (-1, 1):
                tag(
                    link,
                    'geom',
                    type='box',
                    name=f'chin_{j}',
                    pos=(-0.088, j * 0.0157, -0.0384),
                    size='.049 .004 .0024',
                )
        elif i == N:
            tag(link, 'site', name='fin', pos=(CAD['tip'], 0, 0), size=0.001, rgba='0 0 0 0')
            tag(link, 'geom', type='box', name='tail_shell', pos='.059 0 0', size='.027 .0375 .036')
            for j in (-1, 1):
                tag(
                    link,
                    'geom',
                    type='box',
                    name=f'tail_skid_{j}',
                    pos=(0.059, j * 0.014, -0.038),
                    size='.022 .0045 .002',
                )
            tag(link, 'geom', type='box', name='tail_fin', pos='.134 0 0', size='.049 .004 .034')
            tag(link, 'geom', type='sphere', name='tail_cap', pos='.1875 0 0', size=0.0085)
        else:
            tag(
                link, 'geom', type='box', name=name + '_case', pos=(PITCH * 0.5, 0, 0), size='.020 .0375 .036'
            )
            tag(
                link,
                'geom',
                type='box',
                name=name + '_skid',
                pos=(PITCH * 0.5, 0, -0.0375),
                size='.014 .0108 .0015',
            )
        if i:
            tag(
                link,
                'geom',
                type='cylinder',
                name=name + '_drum',
                size='.030 .0367',
                euler='0 0 0' if yaw else '90 0 0',
            )
        for group, info in bodies.items():
            if group == 'link':
                continue
            driving = group == 'axle'
            wheel = tag(link, 'body', name=f'{name}_{group}', pos=info['offset'])
            tag(
                wheel,
                'joint',
                type='hinge',
                name=f'drive_{i:02d}' if driving else f'free_{i:02d}_{group}',
                axis='0 -1 0',
                armature=2.0e-5 if driving else 0,
                damping=0.00015 if driving else 0.000009,
                frictionloss=0.00035 if driving else 0.00007,
            )
            mass_and_mesh(wheel, info)
            # On a driven station both contact cylinders share a rigid axle.
            for side in ('left', 'right') if driving else (group,):
                y = (-0.022 if side == 'left' else 0.022) if driving else 0.0
                tag(
                    wheel,
                    'geom',
                    name=f'tread_{i:02d}_{side}',
                    pos=(0, y, 0),
                    size=(ACTIVE_R if driving else FREE_R, 0.00545),
                    **{'class': 'tire'},
                )
        parent = link
    ET.indent(root, space='  ')
    return ET.tostring(root, encoding='unicode') + '\n'


def load(*, visuals=False, dt=DT, mu=TIRE_MU, obstacles=(), fixtures=()):
    if visuals and not obstacles and not fixtures:
        m = mj.MjModel.from_xml_path(str(XML))
    else:
        # Keep every inertial and contact field identical for quick sweeps.
        root = ET.parse(XML).getroot()
        if not visuals:
            for parent in root.iter():
                for node in list(parent):
                    if node.tag == 'mesh' or (node.tag == 'geom' and 'mesh' in node.attrib):
                        parent.remove(node)
        else:
            root.find('compiler').set('meshdir', str(FOLDER / 'meshes'))
        for i, (x, y, half_x, half_y, height) in enumerate(obstacles):
            tag(root.find('worldbody'), 'geom', name=f'barrier_{i}', type='box',
                pos=(x, y, height / 2), size=(half_x, half_y, height / 2),
                group='5', contype='1', conaffinity='6', rgba='.46 .48 .50 1')
        for fixture in fixtures:
            tag(root.find('worldbody'), 'geom', group='5', contype='1', conaffinity='6',
                rgba='.46 .48 .50 1', **fixture)
        m = mj.MjModel.from_xml_string(ET.tostring(root, encoding='unicode'))
    m.opt.timestep = dt
    for i in range(m.ngeom):
        if m.geom(i).name.startswith('tread_'):
            m.geom_friction[i, 0] = mu
    return m


if __name__ == '__main__':
    XML.write_text(document(), encoding='utf-8')
    model = load(visuals=True)
    print(
        f'{mj.mj_versionString()} | {model.nbody - 1} moving bodies | {model.nv} DoF | '
        f'{model.nu} actuators | {model.body_mass.sum():.3f} kg'
    )
