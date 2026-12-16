#!/bin/zsh
set -eu
base=${0:A:h}
for envdir in "$base/.venv" "$base/../.build/mujoco-env"; do
    if [[ -x "$envdir/bin/mjpython" ]]; then
        exec "$envdir/bin/mjpython" "$base/viewer.py" "$@"
    fi
done
print '请先按 simulation/README.md 安装 Python 环境及 MuJoCo。'
exit 1
