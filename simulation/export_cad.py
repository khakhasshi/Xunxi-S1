# SPDX-License-Identifier: MIT
# Original S1 geometry: CERN-OHL-P-2.0.
"""Optional FreeCAD export. The actual MuJoCo runs do not import FreeCAD.

Mass properties come from each solid, not from the convex hulls of the display
meshes. Each rotating wheel or driven axle is subtracted from its parent link.
"""

import csv
import json
import sys
from pathlib import Path

import FreeCAD  # Must initialise before importing the Part extension.
import MeshPart
import numpy as np
import Part

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'design'))
import spec
from parts import key, module

# Density estimates (g/cm³) for Rev A parts. CAD colours are appearance, so
# substantial PA and Al housings are assigned by part ID, not by colour alone.
RHO = {
    'steel': 7.85,
    'gold': 7.85,
    'alloy': 2.70,
    'titan': 2.70,
    'pcb': 1.85,
    'lens': 2.5,
    'ge': 5.32,
    'rubber': 1.18,
    'tread': 1.18,
    'foam': 0.12,
}
MATERIAL = {
    'J01': 1.18,
    'J02': 2.70,
    'J03': 7.85,
    'J04': 2.7,
    'J06': 1.15,
    'K01': 1.18,
    'B01': 1.18,
    'B02': 1.18,
    'D01': 1.18,
    'H23': 1.20,
    'T05': 2.70,
    'W02': 1.42,
    'K07': 1.42,
    'T12': 1.18,
    'T11': 1.18,
}
# Fixed mass for a whole feature (not per OCC solid); D02+D03 proxy a 170 g
# joint drive. This is not a claim that a WHJ03 fits in all Rev A housings.
GRAMS = {
    'D02': 150,
    'D03': 20,
    'K03': 9.5,
    'G04': 6,
    'G05': 5,
    'G07': 10.8,
    'G09': 6,
    'I06': 0.9,
    'A06': 14,
    'K02': 9,
    'B12': 5,
}
DRIVEN = {'K05', 'K07', 'K08', 'K09'}
PASSIVE = {'W02', 'W03', 'W04'}
HIDDEN = {
    'W01',
    'D02',
    'D03',
    'D04',
    'J02',
    'K02',
    'K03',
    'K04',
    'K06',
    'V05',
    'I05',
    'V06',
    'I06',
    'V07',
    'I07',
}


def group_for(feature, solid):
    if feature.code in DRIVEN:
        return 'axle'
    if feature.code in PASSIVE:
        return 'left' if solid.CenterOfMass.y < 0 else 'right'
    return 'link'


def origin(group):
    if group == 'link':
        return np.zeros(3)
    if group == 'axle':
        return np.array([spec.PITCH / 2, 0.0, -27.0])
    return np.array([spec.PITCH / 2, -19.0 if group == 'left' else 19.0, -31.5])


def parameters(parts, offset):
    mass = sum(m for m, _ in parts)
    centre = sum(m * np.array(list(s.CenterOfMass)) for m, s in parts) / mass
    tensor = np.zeros((3, 3))
    for m, s in parts:
        d = np.array(list(s.CenterOfMass)) - centre
        own = np.array(s.MatrixOfInertia.A).reshape(4, 4)[:3, :3] / s.Volume
        tensor += m * (own + d.dot(d) * np.eye(3) - np.outer(d, d))
    # OCC position: mm, input masses: kg. The XML uses SI throughout.
    tensor *= 1e-6
    assert np.linalg.eigvalsh(tensor).min() > 0
    return {
        'kg': mass,
        'xyz': ((centre - offset) * 0.001).tolist(),
        'inertia': tensor[(0, 1, 2, 0, 0, 1), (0, 1, 2, 1, 2, 2)].tolist(),
        'offset': (offset * 0.001).tolist(),
    }


def export():
    written = set()
    folder = ROOT / 'model'
    assets = folder / 'meshes'
    assets.mkdir(parents=True, exist_ok=True)
    kinds = [key(i) for i in range(spec.N + 1)]
    data = {
        'pitch': spec.PITCH * 0.001,
        'nose': spec.NOSE * 0.001,
        'tip': spec.TIP * 0.001,
        'pattern': spec.PATTERN,
        'drives': spec.DRIVES,
        'links': kinds,
        'limits': [spec.YAW_LIMIT, spec.PITCH_LIMIT],
        'swing': spec.AMPLITUDE,
        'colors': {k: v[0] for k, v in spec.PALETTE.items()},
        'sets': {},
    }
    rows = []
    for kind in dict.fromkeys(kinds):
        solids, visual = {}, {}
        for f in module(kind):
            if f.zone == 'float':
                continue
            pieces = f.shape.Solids
            volume = sum(s.Volume for s in pieces)
            density = MATERIAL.get(f.code, RHO.get(f.colour, 1.15))
            grams = GRAMS.get(f.code, density * volume * 0.001)
            for s in pieces:
                group = group_for(f, s)
                solids.setdefault(group, []).append((grams * 0.001 * s.Volume / volume, s))
                if (
                    f.code in HIDDEN
                    or f.zone == 'inside'
                    or (f.zone == 'sniff' and f.code not in ('G01', 'G02', 'G11'))
                ):
                    continue
                visual.setdefault((group, f.colour), []).append(s)
            rows.append(
                [
                    kind,
                    f.code,
                    f.label,
                    round(volume * 0.001, 5),
                    round(grams, 5),
                    '固定质量假设' if f.code in GRAMS else f'{density:g} g/cm³',
                ]
            )
        result = data['sets'][kind] = {}
        for group, parts in solids.items():
            offset = origin(group)
            entry = result[group] = parameters(parts, offset)
            entry['meshes'] = {}
            for (owner, color), shapes in visual.items():
                if owner != group:
                    continue
                # Same mesh names for identical wheel hardware on different links.
                stem = kind.replace('+', '_motor') if group == 'link' else 'wheel'
                name = f'{stem}_{group}_{color}'
                entry['meshes'][color] = name
                if group != 'link' and name in written:
                    continue
                shape = Part.makeCompound(shapes)
                shape.translate(FreeCAD.Vector(*(-offset)))
                mesh = MeshPart.meshFromShape(
                    Shape=shape, LinearDeflection=0.16, AngularDeflection=0.57, Relative=False
                )
                mesh.write(str(assets / (name + '.stl')))
                written.add(name)
        print(kind, 'mass g', round(sum(e['kg'] for e in result.values()) * 1000, 1))
    (folder / 'cad.json').write_text(json.dumps(data, indent=2) + '\n')
    with (folder / 'mass_inputs.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['构型', '件号', '名称', '实体体积_cm3', '假设质量_g', '口径'])
        writer.writerows(rows)
    print('Wrote', len(written), 'material meshes')


if __name__ == '__main__':
    export()
