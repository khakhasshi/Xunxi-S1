# SPDX-License-Identifier: MIT
"""Fetch a checksum-pinned macOS arm64 QEMU locally, without admin rights."""

import hashlib
import platform
import subprocess
import tarfile
import tempfile
from shutil import copyfileobj
from urllib.request import urlopen

from tools import LOCAL

NAME = 'xpack-qemu-arm-9.2.4-1'
URL = (
    f'https://github.com/xpack-dev-tools/qemu-arm-xpack/releases/download/v9.2.4-1/{NAME}-darwin-arm64.tar.gz'
)
SHA = '2752ae3bdff112a8574373157ef1e0eb51fd50b1ee8554275f2ff20ba1ff1b6d'


def fetch():
    if (platform.system(), platform.machine()) != ('Darwin', 'arm64'):
        raise SystemExit('Install qemu-system-arm for this OS. See B2/README.md.')
    LOCAL.mkdir(parents=True, exist_ok=True)
    target = LOCAL / NAME
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=LOCAL) as tmp:
            from pathlib import Path

            archive = Path(tmp) / 'qemu.tar.gz'
            print('Fetching', URL)
            with urlopen(URL, timeout=90) as response, archive.open('wb') as f:
                copyfileobj(response, f)
            with archive.open('rb') as f:
                if hashlib.file_digest(f, 'sha256').hexdigest() != SHA:
                    raise ValueError('Unexpected SHA-256')
            with tarfile.open(archive) as tar:
                tar.extractall(tmp, filter='data')
            (Path(tmp) / NAME).rename(target)
    subprocess.run([target / 'bin/qemu-system-arm', '--version'], check=True)


if __name__ == '__main__':
    fetch()
