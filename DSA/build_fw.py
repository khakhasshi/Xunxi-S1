# SPDX-License-Identifier: MIT
"""Build the dedicated 0x12 Cortex-M4F profile without changing B2 images."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'B2'))
from tools import clang_build


def build(dock=False, vector=False):
    source = HERE.parent / 'B2/firmware'
    flags = [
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
        '-DS1_SIL',
        '-I.',
    ]
    if vector:
        clang_build(
            'sil',
            source,
            [*flags, '-DS1_VECTOR_SIL'],
            HERE / 'firmware/S1_VECTOR_sil',
            [HERE / 'firmware/vector.c'],
        )
    elif dock:
        clang_build('sil', source, [*flags, '-DS1_DOCK_SIL'], HERE / 'firmware/S1_DOCK_sil')
    else:
        clang_build(
            'sil',
            source,
            [*flags, '-DS1_ARRAY_SIL'],
            HERE / 'firmware/S1_DSA_sil',
            [HERE / 'firmware/scan.c'],
        )


if __name__ == '__main__':
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    targets = cli.add_mutually_exclusive_group()
    targets.add_argument('--dock', action='store_true', help='Build the interchangeable auxiliary node')
    targets.add_argument('--vector', action='store_true', help='Build the independent actuator gateway')
    args = cli.parse_args()
    build(args.dock, args.vector)
