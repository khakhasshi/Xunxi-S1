# 寻息 S1 · 普通硬地多刚体仿真

[下载独立仿真包](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi-S1-MuJoCo-v0.2.0.zip) · [下载三种姿态对照视频](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/S1_gaits.mp4) · [下载侧摆特写](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/S1_land_MuJoCo.mp4) · [下载中文报告](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/S1_land_report.pdf)

**水平硬地直行时，优先采用直列轮驱。** 在同一组地面、质量和驱动参数下，它比两种 22° 侧摆姿态更快，所需的横向空间和单位距离机械正功也更小。蛇形行进可在 `land` 和 `staged` 两个工况下观察。

[![寻息 S1，三种姿态的 MuJoCo 同步回放](results/gaits.png)](results/S1_gaits.mp4)

| 直接查看 | 内容 |
| --- | --- |
| [三种姿态同步回放](results/S1_gaits.mp4) | 29 秒，三行共用时间和前进标尺。小三角标出各次仿真的质心 X 位置。 |
| [轮驱辅助侧摆特写](results/S1_land_MuJoCo.mp4) · [单帧](results/frame.png) | 目标线、质心轨迹、10 个偏航角与四根主动轮轴的载荷。两段视频均为 1080p、25 帧/秒、原速。 |
| [四页中文报告](results/S1_land_report.pdf) · [曲线总览](results/overview.png) | 步态对照、关节转矩与支承力、起步时序、控制及数值复核。 |
| [13 组工况 CSV](results/comparison.csv) · [完整指标 JSON](results/suite.json) · [基准时序 CSV](results/land.csv) | 各次输入、计算结果、数值检查和 100 Hz 时序。 |
| [MJCF](model/S1_land.xml) · [惯性参数](model/cad.json) · [质量假设](model/mass_inputs.csv) | 直接加载已导出的 Rev A 陆地整蛇，保留 `model/meshes` 的相对位置。 |

## 这次跑出了什么结果

三个基准工况都从静止开始，0–1 s 落稳，1–8 s 渐进启动，**8–29 s 统计三个完整周期**。侧摆采用 22°、7 s 和 36° 相位差；开启轮驱时轮缘空载指令为 0.22 m/s。直列工况的偏航目标为零，纯侧摆工况只给脊柱关节施加转矩。

| 姿态 | 前向均速 | 21 s 前进量 | 质心最大偏距 | 整蛇扫掠宽度 | 主动轮站纵滑 | 机械正功/米 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `straight` 直列轮驱 | 0.2091 m/s | 4.391 m | < 0.1 mm | 84 mm | 0.09 mm/s | 1.74 J/m |
| `wave` 纯侧摆 | 0.1918 m/s | 4.028 m | 53.1 mm | 517 mm | 7.78 mm/s | 8.11 J/m |
| `land` 轮驱辅助侧摆 | 0.1931 m/s | 4.055 m | 70.3 mm | 571 mm | 7.96 mm/s | 8.81 J/m |

- **横向空间。** `land` 在 29 s 内累计前进 4.755 m。观测段首尾的质心 Y 坐标为 +16.4 和 +17.6 mm，净横移 +1.2 mm；途中鼻端左右扫动约 460 mm。关闭航向修正后，质心最大偏距由 70 增至 708 mm。
- **轮载。** `land` 的 B02、B06、B10、B14 平均载荷分别为 9.61、4.23、8.05、9.97 N，共承担约 34.6% 的重量。去掉俯仰配平时，B02 仅承担 4.14 N。载荷分配对轮胎接触柔度敏感。
- **起步。** 同步渐入时，至少一个关节触及 3 N·m 的累计时间为 4.026 s。`wheel_lead` 将轮速指令的渐增时间缩短到 3.5 s 后，该值降至 0.898 s。`staged` 进一步将 10 个偏航轴的摆幅渐入从头到尾错开 1.75 s，起步峰值 2.54 N·m，关节和主动轮轴均未触及限矩。`--wheel-ramp 0.5 --yaw-spread 0.25` 就是这个设定。后续 21 s 平均前速为 0.1939 m/s。
- **轮速失配。** 原 31°、3.5 s 的快速行波在轮轴自由滚动时算得 0.353 m/s，但航迹偏转约 11.6°，主动轴平均被回驱到约 258 rpm，已高于估算空载转速。给这组行波配 0.12 m/s 的轮缘指令后，主动轴在观测段持续制动，纵向滑移约 50.1 mm/s，偏航跟踪均方根误差 8.30°。快速组不作正常直行基准。
- **数值复核。** 13 组共模拟 324 s，MuJoCo 未报告求解警告。`land` 步长由 1 ms 减至 0.5 ms 后平均速度相差 0.017%，四根主动轴的平均轮载最大差值 0.0035 N。全组最大采样压入量约 0.585 mm。轮地摩擦系数取 0.45 和 0.90 时，辅助侧摆前速分别为 0.1947 和 0.1914 m/s。这里检查的是模型的数值表现，实际牵引力仍需上台架测定。

## 如何运行

在 macOS 上完成下面的环境安装后，可双击 [启动陆地仿真.command](启动陆地仿真.command)。进入窗口后按 **1** 轮驱辅助侧摆、**2** 直列轮驱、**3** 纯侧摆、**4** 快摆配低轮速、**5** 分段起步；**P** 暂停/继续，**R** 复位，**Q** 退出。每次切换姿态都从静止开始重新积分。鼠标可旋转和缩放视角。

在新环境中，进入 `simulation/` 目录，用 Python 3.12 安装依赖。无需先安装 FreeCAD。以下命令在 macOS / Linux 下运行：

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py --case land
```

```sh
mjpython viewer.py --case staged   # macOS 交互窗口
python viewer.py --case straight  # Linux / Windows 交互窗口
```

Windows 可用 `py -3.12 -m venv .venv` 和 `.venv\Scripts\Activate.ps1`。仅做数值计算时，只需 `mujoco`、`numpy` 及其依赖，无需显示器。直接在 MuJoCo 中打开 XML 可查看机构；控制器由 Python 运行。

### 修改参数或复现结果

```sh
python run.py --case straight
python run.py --case wave
python run.py --case staged
python run.py --case land --swing 18 --period 7 --speed 0.20 --friction 0.65 --cycles 3
python run.py --help
```

单次运行把同名 `.json`、`.csv`、`.npz` 写到 `results/runs/`，覆写输入的工况记作 `custom`。可用 `--output 目录` 保存不同试验。`--speed` 指轮缘空载速度指令，单位 m/s；设为 `0` 则主动轮轴自由滚动。`--swing`、`--phase` 和五个 `--trim` 值用度，`--period` 和 `--step` 用秒。`--gain 0` 可关闭航向修正。`--wheel-ramp` 和 `--yaw-spread` 为周期比例，定义见下文。

重建整套结果时按以下顺序运行，会更新 `results/` 中的相应文件：

```sh
python run.py --suite --jobs 4
python report.py
python movie.py
python movie.py --compare
```

`--jobs` 为独立进程数，默认 1。报告需要中文字体；视频还需可用的 OpenGL 上下文和带 `libx264` 的 PyAV。若系统没有识别到中文字体，可将 `S1_CJK_FONT` 设为支持简体中文的字体文件路径。加 `--preview` 只出几张预览图。

也可以在 `simulation/` 下直接调用 Python：

```python
from dataclasses import replace
from land import run
from run import CASES

stats, trace = run(replace(CASES['land'], swing_deg=18.0, speed_m_s=0.20))
print(stats['vx_m_s'], stats['max_offset_m'], stats['positive_j_per_m'])
print(trace['com'][-1])  # 末帧整蛇质心，世界坐标，单位 m
```

## 仿真的物理对象

- **几何。** 采用 Rev A 的 1.816 m 裸机，卸下浮力鞍。头舱 H00、14 段腹舱 B01–B14 和尾段 T15 由 15 个铰链相连，节距 104 mm。`YPY` 重复 5 次：10 个偏航轴（±38°）、5 个俯仰轴（±28°）。世界 +X 沿初始前进方向，+Z 向上；CAD 局部 +X 朝尾部。
- **自由度。** 基座 6 自由度；15 个脊柱关节；B02、B06、B10、B14 各有一根左右共轴的 Ø32 mm 驱动轮轴；其余 10 对 Ø23 mm 被动轮各自旋转。合计 **40 个运动刚体、45 个速度自由度、19 个转矩执行器**。基座姿态用四元数表示，故 `nq=46`。
- **质量。** 用 CAD 实体的体积、质心和惯量及材料密度估值计算，部分器件采用固定质量。转动轮组与所属机身分开计入，按平行轴定理汇总。估算总质量 **9.386 kg**。质量表按构型列出，每种构型在整机中的重复次数见 `cad.json` 的 `links`。
- **接触。** 地面为无限水平刚性平面，重力 9.81 m/s²。28 个轮胎用圆柱接触体，椭圆摩擦锥，标称滑动摩擦系数 0.70，扭转/滚动摩擦参数为 0.00025/0.00010 m。轮胎用 `condim=6`、`solref=".012 1"`、`solimp=".02 .97 .0008 .5 2"`，使初接触柔度渐变、抑制多点支承时的载荷跳动。滑靴、外壳与关节用简化几何，非相邻机身段启用自接触。95 个 STL 网格仅作显示。
- **动力学。** [land.py](land.py) 只向 `d.ctrl` 写入受限转矩，`mj_step` 求解重力、惯性、关节摩擦和接触反力下的运动。`implicitfast` 积分、Newton 求解，默认 1 ms 步长，控制 500 Hz。机身姿态、位移和轮速随动力学状态演化。批处理省去显示网格；[movie.py](movie.py) 读取已保存的 `qpos`、`qvel` 和执行器记录，按同一时刻恢复姿态并核对质心。

### 关节与轮轴控制

按头至尾的偏航轴序号 `k = 0…9`，行波参考为 `q_k = A · a_k(t) · sin(2πt/T + φ − k·36°) + b(t)`，`t` 从落稳后计时。基准 `A = 22°`、`T = 7 s`、`φ = 0°`。`a_k` 在启动期按半余弦从 0 升到 1。`b` 依据 J15 指向 J01 的水平弦方向和质心横向位置修正，增益 0.32、前视距离 0.65 m、低通时间常数 0.8 s、修正限幅 ±3°。这里用了仿真的全局状态，未模拟定位误差。

五个俯仰目标依次为 `−0.50、−0.45、−0.45、−0.45、−0.23°`，用很小的偏置重新分配轮载。关节按角度和角速度误差输出转矩，偏航 `Kp/Kd = 48/1.25`，俯仰 `90/1.8`（角度用弧度）。以 [WHJ03](https://develop.realman-robotics.com/joints/parameter/WHJ03/) 为能力参考，关节限矩 ±3 N·m；加速转矩在转速上限 30 rpm 的最后 20% 逐渐收减。

轮驱参考 B1 的 [3042 电机](https://www.pololu.com/product/3042/specs) 和 18/28/26 齿传动。空载 220 rpm 折算轮轴约 152.3 rpm、轮缘约 0.255 m/s。采用简化线性转矩–转速关系，堵转参数仅用来定斜率，两级传动效率各假设 90%，输出限矩 **±0.048 N·m/轴**。主动轴超过指令转速时可产生制动力矩；纯侧摆时控制转矩始终为零，保留机械损耗，假设能回驱。B1 的能力参数用于估算，未验证候选器件能直接装入整蛇原有舱体。

## 数据和重建

- `results/suite.json` 保存配置、统计和 `checks`。`dx_m`、`dy_m` 取观测终点减起点；`course_deg` 是净位移航迹角。`max_offset_m` 是观测期间质心离目标线 `Y=0` 的最大偏距，`heading` 是机身弦方向。视频的前进量从仿真起点累计，速度用过去 0.2 s 的质心位移差计算。
- `corridor_m` 是按各段轴线外扩半宽 42 mm、半高 43 mm 后，整个观测段 Y 最大值与最小值之差。`max_width_m` 是任一瞬间的最大宽度。两者均为简化包络估计，不能直接当作可通过的巷道净宽。
- `drive_slip_m_s`：用 `mj_jac` 求各主动轮接触点的地面相对速度，投影到对应腹舱的纵向，取绝对值后按各时刻的法向载荷加权；单位 m/s，非百分比。`tire_lateral_slip_m_s` 对全部轮胎计算横向量。轴载来自 `mj_contactForce`。`positive_work_j` 累计各执行器的 `max(0, τ·Δq)`；`positive_j_per_m` 按前进距离归一化。未计电气损耗、空载电流、保持电流和制动回收，不能折算为电池续航。
- `results/land.csv` 含 2,901 个时刻的质心、鼻端、尾端、各轴目标/仿真角度、转矩、轮速和载荷。`land/straight/wave/staged/fast_mismatch` 五组同名 `.npz` 可用 `numpy.load` 打开；`qpos`、`qvel` 依 MJCF 顺序，`q`、`qd`、`tau` 依 J01…J15 和四根主动轴排序。角度存弧度，CSV 另按列名换成度或 rpm。
- `model.py` 从 `model/cad.json` 重写 MJCF 并验证带网格的模型。若更改原始机械几何，可在 `simulation/` 目录用 FreeCAD 26.3 自带 Python 先重做网格及惯性数据，再回到上面的虚拟环境重建。几何来自 `../design/{spec,parts,payload}.py`。同时检查 [model.py](model.py) 中的简化接触尺寸及 [land.py](land.py) 中的包络假设。

```sh
FC=/Applications/FreeCAD.app/Contents/Resources
PYTHONPATH="$FC/lib" "$FC/bin/python" export_cad.py
python model.py
```

模型未包含外部尾缆拖曳、砂石、坡面、积水、线束弹性、减速器间隙或热效应。下一步可在样机上测分段质量、四轴轮载、空转阻力和轮地摩擦，替换假设后再比较。项目署名与许可见 [NOTICE.md](../NOTICE.md)。

**English quick start.** From `simulation/`, install `requirements.txt` in a Python 3.12 environment. Run `python run.py --suite --jobs 4` for the numerical experiments, or `mjpython viewer.py` on macOS (`python viewer.py` elsewhere) for live dynamics. Keys 1–5 select assisted undulation, straight rolling, unpowered-axle undulation, speed mismatch and staged startup. The media and logs show an untethered level-ground model with estimated mass and friction, not prototype measurements.
