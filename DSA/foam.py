# SPDX-License-Identifier: MIT
"""Three-dimensional passive scalar benchmarks for S1. OpenFOAM (OpenCFD v2606).

The tracer enters through a small patch on the far wall. There is no person model.
The simulator uses these fields; the estimator is given only virtual instruments.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
FIELDS = ROOT / 'fields'
AXES = ((-2.4, 1.56, 1.8, 3.0), (-1.44, 0.12, 0.24, 0.72, 0.96, 1.44), (0.0, 0.24, 0.48, 0.6))
# Surveyed utility gallery; two staggered intrusions share the robot/CFD coordinates.
GALLERY_SOLIDS = ((1.80, 2.16, 0.06, 0.84, 0.24), (4.20, 4.56, -0.84, -0.06, 0.12))
GALLERY_AXES = (
    (-2.4, 1.80, 2.16, 4.20, 4.56, 6.0),
    (-0.84, -0.06, 0.06, 0.24, 0.72, 0.84),
    (0.0, 0.12, 0.24, 0.60),
)
VENT = (3.0, 0.48, 0.12)
SPEED = 0.08
DT = 0.0035
CASES = ('open', 'cross', 'baffle')
HOLDOUT = ('light_cross', 'low_slab')
# The usual mirror flips both wind and inlet. Pair it with the other wind
# sign to test all four wind/inlet combinations, including missed plumes.
REVERSE = ('away', 'light_away')
FLOW = {
    'gallery': (-0.08, 0.0, 0.0035),
    'open': (-SPEED, 0.0, DT),
    'cross': (-SPEED, -0.024, DT),
    'baffle': (-SPEED, 0.0, DT),
    'light_cross': (-0.06, -0.009, 0.004),
    'low_slab': (-SPEED, 0.0, 0.002),
    'away': (-SPEED, 0.024, DT),
    'light_away': (-0.06, 0.009, 0.004),
}


def environment():
    if shutil.which('blockMesh'):
        return os.environ.copy()
    name = 'OpenFOAM-v2606.app/Contents/Resources/etc/openfoam'
    for path in (
        os.environ.get('S1_OPENFOAM', ''),
        ROOT.parent / '.build' / 's1-tools' / name,
        Path('/Applications') / name,
    ):
        if path and Path(path).is_file():
            variables = subprocess.check_output([path, '-c', 'env'], text=True, timeout=60)
            return {**os.environ, **dict(x.split('=', 1) for x in variables.splitlines() if '=' in x)}
    raise FileNotFoundError('Activate OpenFOAM v2606 or set S1_OPENFOAM to the OpenFOAM.app wrapper')


def write(base, name, body, kind='dictionary'):
    p = base / name
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(
        f'FoamFile\n{{ version 2.0; format ascii; class {kind}; object {p.name}; }}\n\n' + body + '\n'
    )


def mesh(case, dx):
    axes = GALLERY_AXES if case == 'gallery' else AXES
    x, y, z = axes
    pts = [(a, b, c) for c in z for b in y for a in x]

    def v(i, j, k):
        return (k * len(y) + j) * len(x) + i

    corners = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    face_indices = ((0, 4, 7, 3), (1, 2, 6, 5), (0, 1, 5, 4), (3, 7, 6, 2), (0, 3, 2, 1), (4, 5, 6, 7))
    limit = tuple(len(a) - 1 for a in axes)
    layers = {'baffle': 2, 'low_slab': 1}.get(case, 0)
    cells = [idx for idx in np.ndindex(limit) if not (idx[0] == 1 and 1 <= idx[1] <= 3 and idx[2] < layers)]
    if case == 'gallery':
        cells = [
            (i, j, k)
            for i, j, k in cells
            if not any(
                x0 <= x[i] < x1 and y0 <= y[j] < y1 and z[k] < h for x0, x1, y0, y1, h in GALLERY_SOLIDS
            )
        ]
    patches = {key: [] for key in ['exit', 'intake', 'tracer', 'north', 'south', 'ceiling', 'floor', 'slab']}
    sections = []
    for idx in cells:
        i, j, k = idx
        verts = [v(i + a, j + b, k + c) for a, b, c in corners]
        sizes = [(a[s + 1] - a[s]) / dx for a, s in zip(axes, idx, strict=True)]
        if not all(abs(n - round(n)) < 1e-6 for n in sizes):
            raise ValueError('Mesh spacing does not divide all extents')
        sections.append(
            'hex ('
            + ' '.join(map(str, verts))
            + ') ('
            + ' '.join(str(round(n)) for n in sizes)
            + ') simpleGrading (1 1 1)'
        )
        for f, order in enumerate(face_indices):
            adjacent = list(idx)
            axis = f // 2
            adjacent[axis] += 1 if f % 2 else -1
            if tuple(adjacent) in cells:
                continue
            patch = ('exit', 'intake', 'south', 'north', 'floor', 'ceiling')[f]
            if 0 <= adjacent[axis] < limit[axis]:
                patch = 'slab'
            if patch == 'intake' and 0.24 <= y[j] < 0.72 and z[k] < 0.24:
                patch = 'tracer'
            patches[patch].append('(' + ' '.join(str(verts[t]) for t in order) + ')')
    blocks = '\n'.join(sections)
    points = '\n'.join(f'({a:g} {b:g} {c:g})' for a, b, c in pts)
    boundaries = []
    for key, faces in patches.items():
        if faces:
            mode = 'wall' if key in ('floor', 'ceiling', 'slab') else 'patch'
            boundaries.append(f'{key} {{ type {mode}; faces ( ' + ' '.join(faces) + ' ); }')
    return 'scale 1;\nvertices (\n' + points + '\n);\nblocks (\n' + blocks + '\n);\nboundary (\n' + '\n'.join(
        boundaries
    ) + '\n);\n', [k for k, f in patches.items() if f]


def configure(base, case, dx):
    blocks, patches = mesh(case, dx)
    write(base, 'system/blockMeshDict', blocks)
    vx, vy, mixing = FLOW[case]
    velocity = f'({vx:g} {vy:g} 0)'
    for name, dims, value in [
        ('U', '0 1 -1 0 0 0 0', velocity),
        ('p', '0 2 -2 0 0 0 0', '0'),
        ('T', '0 0 0 0 0 0 0', '0'),
    ]:
        lines = [f'dimensions [{dims}];', 'internalField uniform ' + value + ';', 'boundaryField', '{']
        for patch in patches:
            condition = 'zeroGradient;'
            if name == 'U':
                if patch in ('intake', 'tracer') or (vy != 0 and patch in ('north', 'south')):
                    condition = f'fixedValue; value uniform {velocity};'
                elif patch == 'slab':
                    condition = 'noSlip;'
                elif patch != 'exit':
                    condition = 'slip;'
            elif name == 'p' and patch == 'exit':
                condition = 'fixedValue; value uniform 0;'
            elif name == 'T':
                if patch == 'tracer':
                    condition = 'fixedValue; value uniform 1;'
                if patch == 'intake' or (vy < 0 and patch == 'north') or (vy > 0 and patch == 'south'):
                    condition = 'fixedValue; value uniform 0;'
            lines.append(f'    {patch} {{ type {condition} }}')
        lines.append('}')
        write(base, '0/' + name, '\n'.join(lines), 'volVectorField' if name == 'U' else 'volScalarField')
    write(base, 'constant/transportProperties', f'transportModel Newtonian;\nnu 0.003;\nDT {mixing};')
    write(base, 'constant/turbulenceProperties', 'simulationType laminar;')
    write(
        base,
        'system/fvSchemes',
        """ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss linearUpwind grad(U);
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
    div(phi,T) Gauss upwind;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }""",
    )
    write(
        base,
        'system/fvSolution',
        """solvers
{
    p { solver GAMG; tolerance 1e-9; relTol 0.05; smoother GaussSeidel; }
    U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-9; relTol 0.05; }
    T { solver PBiCGStab; preconditioner DILU; tolerance 1e-10; relTol 0; maxIter 1200; }
}
SIMPLE { nNonOrthogonalCorrectors 0; }
relaxationFactors { fields { p 0.3; } equations { U 0.75; } }""",
    )


def schedule(base, app, steps):
    write(
        base,
        'system/controlDict',
        f"""application {app};
startFrom startTime; startTime 0; stopAt endTime; endTime {steps}; deltaT 1;
writeControl timeStep; writeInterval {steps}; writeFormat ascii; writePrecision 10;
writeCompression off; timeFormat general; timePrecision 8; runTimeModifiable false;""",
    )


def read_values(path, ncols, count):
    text = path.read_text().split('internalField', 1)[1].split(';', 1)[0].strip()
    if text.startswith('uniform'):
        x = np.fromstring(text[7:].strip(' ()'), sep=' ')
        return np.broadcast_to(x, (count, ncols))
    x = text.split('(', 1)[1].translate(str.maketrans({'(': ' ', ')': ' '}))
    return np.fromstring(x, sep=' ').reshape(count, ncols)


def solve(case, dx=0.06):
    env = environment()
    tag = f'{case}_{round(1000 * dx)}mm'
    build = ROOT / 'build'
    build.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=tag + '-', dir=build))

    def run(program, *args):
        result = subprocess.run(
            [program, *args],
            cwd=folder,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=480,
        )
        (folder / (program + '.log')).write_text(result.stdout)
        if result.returncode:
            raise RuntimeError(result.stdout[-1300:])
        return result.stdout

    configure(folder, case, dx)
    n = 480 if case == 'gallery' else 360 if case in ('baffle', 'low_slab') else 5
    schedule(folder, 'simpleFoam', n)
    run('blockMesh')
    report = run('checkMesh')
    if 'Mesh OK' not in report:
        raise RuntimeError(report[-1000:])
    count = int(re.search(r'\bcells:\s*(\d+)', report)[1])
    run('postProcess', '-func', 'writeCellCentres', '-time', '0')
    fluid = run('simpleFoam')
    for f in ('U', 'phi'):
        shutil.copyfile(folder / str(n) / f, folder / '0' / f)
    schedule(folder, 'scalarTransportFoam', 3)
    scalar = run('scalarTransportFoam')
    continuity = float(re.findall(r'sum local = ([^,]+)', fluid)[-1])
    residual = float(re.findall(r'Solving for T,.*?Final residual = ([^,]+)', scalar)[-1])
    centres = read_values(folder / '0' / 'C', 3, count)
    u = read_values(folder / '0' / 'U', 3, count)
    t = read_values(folder / '3' / 'T', 1, count).ravel()
    axes = GALLERY_AXES if case == 'gallery' else AXES
    low = np.array([r[0] for r in axes])
    high = np.array([r[-1] for r in axes])
    shape = tuple(np.rint((high - low) / dx).astype(int))
    indices = np.rint((centres - low) / dx - 0.5).astype(int)
    transport = np.full((*shape, 4), np.nan, np.float32)
    transport[tuple(indices.T)] = np.column_stack((t, u))
    if not (
        np.isfinite(transport[..., 0]).sum() == count
        and np.isfinite(u).all()
        and continuity < 1e-5
        and residual < 1e-7
        and -0.0001 <= t.min()
        and 0.1 < t.max() <= 1.0001
    ):
        raise ArithmeticError((case, 'check mesh and convergence', continuity, residual, t.min(), t.max()))
    FIELDS.mkdir(exist_ok=True)
    fp = FIELDS / (tag + '.npz')
    np.savez_compressed(fp, field=transport, low=low, spacing=dx)
    stats = {
        'case': case,
        'openfoam': env.get('WM_PROJECT_VERSION'),
        'spacing_m': dx,
        'cells': count,
        'mesh_ok': True,
        'simple_iterations': n,
        'continuity_local': continuity,
        'scalar_residual': residual,
        'range_fraction': [float(t.min()), float(t.max())],
        'diffusivity_m2_s': FLOW[case][2],
        'inlet_centre_m': (axes[0][-1], *VENT[1:]),
    }
    fp.with_suffix('.json').write_text(json.dumps(stats, indent=2) + '\n')
    print(tag, stats, flush=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--case', choices=(*CASES, *HOLDOUT, *REVERSE, 'gallery', 'all'), default='all')
    cli.add_argument('--spacing', choices=(0.06, 0.04, 0.03), type=float, default=0.06)
    args = cli.parse_args()
    for key in (*CASES, *HOLDOUT, *REVERSE) if args.case == 'all' else (args.case,):
        solve(key, args.spacing)
