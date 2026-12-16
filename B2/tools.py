# SPDX-License-Identifier: MIT
"""Locate installed tools or developer-only packages below .build/s1-tools."""

import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCAL = HERE.parent / '.build' / 's1-tools'
IMAGES = HERE / 'firmware' / 'images'


def tool(name):
    key = 'S1_' + name.replace('-', '_').replace('.', '_').upper()
    binary = os.environ.get(key) or shutil.which(name)
    if not binary:
        if name == 'kicad-cli':
            for prefix in (LOCAL, Path('/Applications/KiCad'), Path('/Applications')):
                cli = prefix / 'KiCad.app' / 'Contents' / 'MacOS' / name
                if cli.is_file():
                    return str(cli)
        candidates = sorted(LOCAL.glob(f'*/bin/{name}'))
        if candidates:
            binary = str(candidates[-1])
    if not binary:
        raise FileNotFoundError(f'Install {name} or set {key}. See B2/README.md')
    return binary


def clang_build(target, source, options, stem, extra_sources=()):
    """Fallback for a bare-metal LLVM toolchain without an installed Arm libc."""
    from elftools.elf.elffile import ELFFile

    out = HERE / 'build' / stem.name
    out.mkdir(parents=True, exist_ok=True)
    objects = []
    flags = [f for f in options if not f.startswith(('-T', '-Wl', '-nostdlib'))]
    for unit in ['main.c', 'control.c', target + '.c', *extra_sources]:
        obj = out / (Path(unit).stem + '.o')
        subprocess.run(
            [tool('clang'), '-target', 'armv7em-none-eabi', *flags, '-c', unit, '-o', obj],
            cwd=source,
            check=True,
        )
        objects.append(obj)
    if os.getenv('S1_LD_LLD') or shutil.which('ld.lld'):
        linker = [tool('ld.lld')]
    else:
        rustlib = (
            Path(subprocess.check_output(['rustc', '--print', 'sysroot'], text=True).strip()) / 'lib/rustlib'
        )
        linker = [next(rustlib.glob('*/bin/rust-lld')), '-flavor', 'gnu']
    elf = stem.with_suffix('.elf')
    subprocess.run(
        [*linker, '-T', 'stm32f405.ld', '--gc-sections', *objects, '-o', elf], cwd=source, check=True
    )
    with elf.open('rb') as stream:
        payload = bytearray()
        for ph in ELFFile(stream).iter_segments('PT_LOAD'):
            lo = ph['p_paddr'] - 0x08000000
            if ph['p_filesz'] == 0:
                continue
            if lo < 0 or lo + ph['p_filesz'] > 1024**2:
                raise ValueError('Segment outside STM32 flash')
            payload.extend(b'\xff' * (lo + ph['p_filesz'] - len(payload)))
            payload[lo : lo + ph['p_filesz']] = ph.data()
    stem.with_suffix('.bin').write_bytes(payload)
    print(target, 'flash bytes', len(payload))


def build(target, llvm=False):
    source = HERE / 'firmware'
    IMAGES.mkdir(exist_ok=True)
    stem = IMAGES / f'S1_B2_{target}'
    options = [
        '-std=gnu11',
        '-mcpu=cortex-m4',
        '-mthumb',
        '-mfloat-abi=hard',
        '-mfpu=fpv4-sp-d16',
        '-ffreestanding',
        '-fno-builtin',
        '-Os',
        '-ffunction-sections',
        '-fdata-sections',
        '-Wall',
        '-Wextra',
        '-Werror',
        '-nostdlib',
        '-Tstm32f405.ld',
        '-Wl,--gc-sections,--build-id=none',
    ]
    if target == 'sil':
        options.append('-DS1_SIL')
    if llvm:
        return clang_build(target, source, options, stem)
    subprocess.run(
        [
            tool('arm-none-eabi-gcc'),
            *options,
            'main.c',
            'control.c',
            target + '.c',
            '-o',
            stem.with_suffix('.elf'),
        ],
        cwd=source,
        check=True,
    )
    subprocess.run(
        [tool('arm-none-eabi-objcopy'), '-O', 'binary', stem.with_suffix('.elf'), stem.with_suffix('.bin')],
        check=True,
    )
    subprocess.run([tool('arm-none-eabi-size'), stem.with_suffix('.elf')], check=True)


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', choices=['sil', 'bench', 'all'], default='all', nargs='?')
    parser.add_argument('--llvm', action='store_true', help='Use clang + ld.lld (or rust-lld)')
    args = parser.parse_args()
    if not args.llvm:
        try:
            tool('arm-none-eabi-gcc')
        except FileNotFoundError:
            args.llvm = True
    for image in ('sil', 'bench') if args.target == 'all' else (args.target,):
        build(image, args.llvm)
