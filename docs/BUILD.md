# 从源代码重建 · Rebuilding Xunxi S1

[中文首页](../README.md) · [English](../README.en.md) · [验证记录 / Validation](validation.md)

只想看模型或调姿时，直接打开 [Xunxi_S1.FCStd](../Xunxi_S1.FCStd)，无需运行这些脚本。要改变实体形状，请在项目副本里改源码并重新生成。脚本以自身位置确定输出目录，重建会覆盖同名生成文件。

To pose the model, open the FCStd directly. Use a separate working copy for rebuilding: the scripts regenerate the named outputs relative to the project root. The commands below match the tested **macOS / Apple Silicon** setup. Other platforms need equivalent paths, compatible FreeCAD Python bindings and, for publishing, substitute fonts or render devices.

## 按任务选择环境 / Choose an environment

| 任务 / Task | 入口与依赖 / Entry point and dependencies |
| --- | --- |
| [整蛇陆地仿真 / Ground dynamics](../simulation/README.md) | 普通 Python 3.12；按 `simulation/requirements.txt` 安装。自带 MJCF 和网格，可直接运行 `python simulation/run.py --case land`。FreeCAD is only needed to regenerate the CAD-derived meshes and inertia. |
| [Rev B1 数字试验台 / Bench assembly](../RevB/README.md) | 使用下表 FreeCAD 环境和 Shapely 2.1.2，运行 `design/build_b.py`。The public build uses original geometry and does not require supplier STEP files. |
| [标准件及台架工作簿 / Workbooks](standard-parts.md) | 普通 Python + XlsxWriter 3.3.6。`design/catalog_sheet.py` 和 `design/bench_b.py` 使用项目内的 CSV、JSON。 |
| Rev A 参数化整蛇 / Parametric full assembly | 下文为 FreeCAD、TechDraw、Blender 与运动学演示的重建步骤。Use the steps below. |

请在不同终端运行普通 Python 和 FreeCAD 的解释器，避免 `PYTHONPATH` 混用。Use a fresh shell for standard Python after working with the FreeCAD bindings.

## 1. 环境 / Environment

| 工具 / Tool | Tested version | 用途 / Purpose |
| --- | --- | --- |
| FreeCAD | 26.3.0 · OCCT 8.0.2 | B-rep geometry, native expressions, colour STEP and TechDraw projections |
| Python bundled with FreeCAD | 3.13 | `FreeCAD`, `Part`, `FreeCADGui`, `pivy`, `MeshPart`, `TechDraw` |
| Blender | 5.2 LTS | Optional: Cycles still renders from the FreeCAD meshes |
| PySide6, Pillow, NumPy | Bundled in the tested installation | Optional: A3 booklet and cover |
| VTK, PyAV with libx264 | Bundled in the tested installation | Optional: off-screen motion study and animated README preview |

```sh
git clone https://github.com/khakhasshi/Xunxi-S1.git
cd Xunxi-S1
```

复现本次发布用 `git switch --detach v0.2.0`。仅复现首个整蛇机械概念版本时使用 `v0.1.0`。Check out `v0.2.0` in the new clone for this release, or `v0.1.0` for the first mechanical concept release.

## 2. CAD 与检查 / CAD and geometry checks

使用同一个终端会话，运行 FreeCAD 自带的解释器。Use the bundled interpreter in the same shell for the following steps.

```sh
FC=/Applications/FreeCAD.app/Contents/Resources
export PYTHONPATH="$FC/lib"
export QT_PLUGIN_PATH="$FC/lib/qt6/plugins"
export PYTHONDONTWRITEBYTECODE=1

"$FC/bin/python" design/check.py
QT_QPA_PLATFORM=offscreen "$FC/bin/python" design/build.py
QT_QPA_PLATFORM=offscreen "$FC/bin/python" design/build.py --readback
"$FC/bin/python" design/drawing.py
```

| 脚本 / Entry point | Output |
| --- | --- |
| [`check.py`](../design/check.py) | `.build/audit.json`: nominal bounds, volume intersections, non-adjacent pose checks and saddle volume |
| [`build.py`](../design/build.py) | `Xunxi_S1.FCStd`, `工程资料/Xunxi_S1.step`, `工程资料/S1_BOM.csv`, `.build/cad.json` |
| `build.py --readback` | Reopens the native file; checks features, six pose settings and rotation about the driven wheel axle |
| [`drawing.py`](../design/drawing.py) | `工程资料/S1_orthographic_mm.dxf` and `.build/projections.json` |

离屏 Qt 保存原生颜色和视角。若离屏后端无法生成缩略图，可在渲染后运行 `--thumbnail`。`--no-step` 可以跳过 STEP 导出。运行 `--readback` 时应看到 6 组姿态及 `Reopened and checked 598 FreeCAD features`（Rev A）。

Off-screen Qt stores the native colours and camera. The optional `--thumbnail` step uses a rendered still if Qt cannot draw a thumbnail. Use `--no-step` to skip STEP export. For revision A, look for six pose checks and `Reopened and checked 598 FreeCAD features`.

## 3. 修改结构 / Where to change the design

| 文件 / File | What it owns |
| --- | --- |
| [`spec.py`](../design/spec.py) | Dimensions, `YPY` joint order, driven stations, colours, motion coefficients and reference poses |
| [`parts.py`](../design/parts.py) | Common housings, shafts, single-axis joints, wheels, dry drive wells and flotation saddles |
| [`payload.py`](../design/payload.py) | Sensor windows, intake train, electronics envelopes, tail, flexible fin and tether socket |
| [`build.py`](../design/build.py) | FreeCAD tree, pose variables, visibility controls, placements, exchanges and BOM |

长度单位 mm，角度单位度。脚本中的 `Y` 代表偏航（绕局部 Z），`P` 代表俯仰（绕局部 Y）。Rev A 以 15 个关节和 14 个腹舱为基准。改变节数、轴距、运动幅度或命名后，需同时核对原生表达式、分组编号、姿态示例、图册标注和视频取景。

Lengths are in mm and angles in degrees. In `PATTERN`, `Y` means yaw about local Z, `P` pitch about local Y. The current controls, annotated views and tests assume the Rev A configuration. If changing link count, spacing, amplitude or IDs, review the FreeCAD expressions, grouping, reference poses, drawing labels and camera framing together.

## 4. 可选：图册与演示 / Optional presentation build

先完成上面的 CAD、检查与投影步骤。Blender 使用自己的 Python 环境；渲染环境不支持 Metal 时，在 Blender 命令末尾加 `--cpu`。视频使用 macOS 的 PingFang、Avenir Next 和 DIN Alternate，需可用的 OpenGL 上下文。

Complete the preceding checks, CAD and drawing steps first. Blender runs its own Python environment. Append `--cpu` on the Blender command line to bypass Metal. Video generation uses macOS fonts (PingFang, Avenir Next, DIN Alternate) and a working OpenGL context.

```sh
"$FC/bin/python" design/mesh.py
env -u PYTHONPATH -u QT_PLUGIN_PATH /Applications/Blender.app/Contents/MacOS/Blender \
  -b --factory-startup --python-exit-code 1 --python design/render.py -- \
  front hero head exploded sniff hinge wet belly rear saddle module raise sideunit nose drive --samples 36
QT_QPA_PLATFORM=offscreen "$FC/bin/python" design/book.py
QT_QPA_PLATFORM=offscreen "$FC/bin/python" design/build.py --thumbnail
"$FC/bin/python" design/film.py
"$FC/bin/python" design/preview.py
```

`mesh.py` 输出复用网格，`book.py` 将投影和渲染图写入图册，`film.py` 生成 28 秒无声 MP4，`preview.py` 从静帧和 MP4 生成 `docs/media/`。中间数据位于 `.build/`。渲染设备、字体和导出时间可能影响文件哈希；比较重建结果时请先核对几何量。

Meshes, camera metadata and temporary images stay in `.build/`. The booklet combines vector projections and stills. The film is a silent 28-second MP4. `preview.py` builds `docs/media/` from those outputs. Rendering devices, fonts and timestamps can affect hashes, so compare geometric values when rebuilding. The release checksums apply to the distributed files.
