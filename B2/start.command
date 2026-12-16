#!/bin/zsh
# SPDX-License-Identifier: MIT
set -eu
base=${0:A:h}
port=${S1_STATION_PORT:-8765}
if /usr/bin/curl -fs --max-time 2 "http://127.0.0.1:$port/" | /usr/bin/grep -q '寻息 S1 · 地面控制站'; then
    exec open "http://127.0.0.1:$port/"
fi
for envdir in "$base/.venv" "$base/../.build/b2-env"; do
    if [[ -x "$envdir/bin/python" ]]; then
        exec "$envdir/bin/python" "$base/station.py" --port "$port" --open
    fi
done
print '请先按 B2/README.md 安装 Python 3.12 环境和 QEMU。'
exit 1
