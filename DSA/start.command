#!/bin/zsh
# SPDX-License-Identifier: MIT
set -eu
base=${0:A:h}
port=${S1_DSA_PORT:-8770}
if /usr/bin/curl -fs --max-time 2 "http://127.0.0.1:$port/" | /usr/bin/grep -q '寻息 S1 · 分布式感知实验台'; then
    exec open "http://127.0.0.1:$port/"
fi
for envdir in "$base/../B2/.venv" "$base/../.build/b2-env" "$base/../.venv"; do
    if [[ -x "$envdir/bin/python" ]]; then
        exec "$envdir/bin/python" "$base/lab.py" --port "$port" --open
    fi
done
print '请按 DSA/README.md 安装 Python 环境和 QEMU。正在打开离线回放。'
exec open "$base/results/S1_DSA_lab.html"
