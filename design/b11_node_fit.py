# SPDX-License-Identifier: MIT
"""Check the populated, inverted B11 against both A2 assemblies in local coordinates."""

import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from pod_swap import interface
import Part
from parts import V, block, key, module

folder = Path(__file__).resolve().parents[1] / 'DSA/hardware/pcb/S1_B11_G474_A1'
base, lid, screws, blank = interface()
shapes = {}
for item in json.loads((folder / 'envelopes.json').read_text()):
    x, y, z = item['x'], item['y'], item['z']
    w, h, t = item['size']
    shapes[item['ref']] = (
        block(x, x + w, y, y + h, z, z + t, 2.2, 'z')
        if item['ref'] == 'PCB'
        else Part.makeBox(w, h, t, V(x, y, z))
    )
result = {}
for n in (3, 5):
    hinges = [p for p in module(key(n)) if p.code[0] in 'DJ']
    for name, payload in [('pod', lid), ('blank', blank)]:
        neighbours = [p for p in [*base, *payload, *screws, *hinges] if p.code != 'B11']
        solids = Part.makeCompound([p.shape for p in neighbours])
        for ref, shape in shapes.items():
            volume = shape.common(solids).Volume
            if volume > 1e-5:
                raise ValueError(
                    (
                        n,
                        name,
                        ref,
                        [
                            (p.code, shape.common(p.shape).Volume)
                            for p in neighbours
                            if shape.common(p.shape).Volume > 1e-5
                        ],
                    )
                )
        bottom = Part.makeCompound([shape for ref, shape in shapes.items() if ref != 'PCB'])
        result[f'B{n:02}/{name}'] = {
            'overlap_mm3': 0,
            'min_component_or_solder_gap_mm': round(bottom.distToShape(solids)[0], 3),
        }
(folder / 'fit.json').write_text(json.dumps(result, indent=2) + '\n')
Part.makeCompound(list(shapes.values())).exportStep(str(folder / 'populated_envelope.step'))
dist = folder.parents[3] / 'dist'
dist.mkdir(exist_ok=True)
with ZipFile(dist / 'S1_B11_G474_A1.zip', 'w', ZIP_DEFLATED) as bundle:
    for path in sorted(folder.rglob('*')):
        if path.is_file() and (
            path.parent.name in ('fab', 'bringup', 'Xunxi.pretty')
            or path.name.endswith('-lib-table')
            or path.suffix
            in ('.kicad_sch', '.kicad_pcb', '.kicad_pro', '.kicad_sym', '.step', '.md', '.json')
        ):
            bundle.write(path, path.relative_to(folder))
    for path in ('LICENSE', 'LICENSES/CERN-OHL-P-2.0.txt', 'NOTICE.md'):
        bundle.write(folder.parents[3] / path, path)
print(result)
