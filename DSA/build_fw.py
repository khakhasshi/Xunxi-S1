# SPDX-License-Identifier: MIT
"""Build the dedicated 0x12 Cortex-M4F profile without changing B2 images."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'B2'))
from tools import clang_build


def build():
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
        '-DS1_ARRAY_SIL',
        '-DS1_SIL',
        '-I.',
    ]
    clang_build('sil', source, flags, HERE / 'firmware/S1_DSA_sil', [HERE / 'firmware/scan.c'])


if __name__ == '__main__':
    build()
