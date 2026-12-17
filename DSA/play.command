#!/bin/zsh
# SPDX-License-Identifier: MIT
set -eu
base=${0:A:h}
port=${S1_PLAY_PORT:-8772}
url="http://127.0.0.1:$port/"
if /usr/bin/curl -fs --max-time 2 "$url" | /usr/bin/grep -q '三维任务沙盘'; then
    exec open "$url"
fi
for envdir in "$base/../B2/.venv" "$base/../.build/b2-env" "$base/../.venv"; do
    if [[ -x "$envdir/bin/python" ]]; then
        "$envdir/bin/python" "$base/playground.py" --port "$port" &
        pid=$!
        trap 'kill "$pid" 2>/dev/null || true' EXIT
        for attempt in {1..30}; do
            if /usr/bin/curl -fs --max-time 1 "$url" >/dev/null; then
                open "$url"
                wait "$pid"
                exit
            fi
            kill -0 "$pid" || exit 1
            sleep 0.2
        done
        print "服务未就绪：$url"
        exit 1
    fi
done
print '请先按 B2/README.md 安装 Python 环境与 QEMU。'
exit 1
