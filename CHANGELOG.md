# 版本记录 · Changelog

## 开发中 · Unreleased

- **[DSA 01 变形感知阵列 / Deformable sensing array](DSA/README.md)** — 四点镜像差分、气流和可选热像方位、七种三维示踪流场、八种方案对照、四 QEMU 节点与 MuJoCo 反馈转向、交互实验台及[六页报告](DSA/results/S1_DSA_report.pdf)。The local gradient and inlet side are scored separately. Includes independent seed blocks, mirrored wind controls, grid checks and a sensor-only replay. No physical measurements.
- **[B2 嵌入式联调 / Embedded integration](B2/README.md)** — STM32F405 实板与 QEMU 双目标、KiCad 四层主控板、ngspice 供电模型、FreeCAD 卷盘、传感器标定工具、无 GPS 里程推算、地面站及故障注入。The firmware and free-base model were exercised together in software. Physical tests are pending.
- **研究资料 / Studies** — [v0.2.0 基准的产品化计划](工程资料/S1_产品化缺口与验证计划.xlsx)与[可变形阵列四点布置分析](docs/media/array-geometry.png)。

## [v0.2.0](https://github.com/khakhasshi/Xunxi-S1/releases/tag/v0.2.0) · 2026-12-16 · MuJoCo + Rev B1

**整蛇陆地动力学、前段试验台与标准件选型。** Ground dynamics for the Rev A snake, a separate Rev B1 bench assembly and a component study.

- **[多刚体仿真 / Dynamics](simulation/README.md)** — 自由基座、40 个运动刚体、45 自由度、19 个转矩执行器。提供 MJCF、95 个原创建模网格、Python 控制器和交互窗口。Includes the MJCF, mesh and inertia export pipeline, torque controller and interactive viewer.
- **[仿真结果 / Results](simulation/results/S1_land_report.pdf)** — 13 组工况共 324 秒，含三种姿态、分段起步、配平、摩擦与步长对照。附 100 Hz 时序、两段同步数据回放及四页报告。Includes numerical results, recorded states and two videos generated from simulated motion.
- **[前段台架 / Bench](RevB/README.md)** — 单俯仰关节、18/28/26 齿轮传动、双阀探头与夹具；含 FreeCAD 装配、STEP、五件试配片、1:1 核对图、装配表和几何检查源码。One pitch joint, powered axle and sensing head with a rebuildable CAD assembly, fit coupons, checks and bench log.
- **[标准件 / Components](docs/standard-parts.md)** — 42 项候选、12 项首轮试样、13 份厂商模型的数值复核摘要与选型工作簿。The workbook can be rebuilt from the published CSV and numerical fit data. Third-party CAD and mixed assemblies are excluded.

Rev A 的整蛇与 Rev B1 单关节台架对应不同的模型。动力学结果基于假设参数，未经过样机标定。The simulations are not physical measurements. [版本差异 / Compare](https://github.com/khakhasshi/Xunxi-S1/compare/v0.1.0...v0.2.0)

## [v0.1.0](https://github.com/khakhasshi/Xunxi-S1/releases/tag/v0.1.0) · 2026-12-16 · Rev A

首个公开机械概念版本。**Initial public mechanical design release.**

- **机构 / Mechanics** — 16 个刚性分段、15 个关节、4 对主动轮、10 对被动轮、14 个可拆浮力鞍。Sixteen links, fifteen joints, four driven wheel pairs, ten passive pairs, removable flotation and a flexible tail fin.
- **探头 / Sensing** — 流通式 CO₂、温湿度、低照度、热像和声学器件的布置与气路。Packaging and routing concept for air sampling, cameras and acoustic sensing.
- **模型 / CAD** — 原生 FreeCAD 装配含 6 种姿态和 5 个拆看选项；附 STEP、DXF 和 125 个功能件号的分组 BOM。Native controls, neutral exports and a grouped parts list.
- **工具 / Tools** — Python 实体生成、几何检查、TechDraw 投影、Blender 渲染与视频生成。Generators, checks, orthographic drawings and media sources.
- **文档 / Documentation** — 中英文首页、A3 中文图册、28 秒机构演示、重建说明和[检查记录](docs/validation.md)。Bilingual project guides, a six-page booklet and a silent kinematic study.

本版本未发布样机性能数据或实机固件。No measured field performance or embedded firmware is included.
