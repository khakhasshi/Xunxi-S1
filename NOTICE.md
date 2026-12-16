# 寻息 S1 · Attribution and licensing

**Xunxi S1 — Amphibious search-and-rescue snake robot, mechanical concept**

Copyright © 2026 khakhasshi and Xunxi S1 contributors.

Source and notices: <https://github.com/khakhasshi/Xunxi-S1>

本项目按作品类型授权。GitHub 侧栏识别的根目录 `LICENSE` 是软件许可。硬件、说明与媒体的授权如下，下载包中的同名文件适用相同条款。

| 对象 / Work | 范围 / Scope | 许可证 / Terms |
| --- | --- | --- |
| 机械设计 / Hardware | `Xunxi_S1.FCStd`, `工程资料/` (STEP, DXF, BOM), and the mechanical designs and dimensions expressed in the CAD generators | [CERN-OHL-P-2.0](LICENSES/CERN-OHL-P-2.0.txt) |
| 软件 / Software | Python source in `design/` and `simulation/`, scripts and code examples, as software | [MIT](LICENSE) |
| 说明与媒体 / Documentation and media | Original prose, rendered images, animations, video, PDF booklet, and `docs/media/` | [CC BY 4.0](LICENSES/CC-BY-4.0.txt) |

These scopes also apply within `RevB/`: original mechanical CAD, fit coupons, part schedules and dimensions are hardware source; the guide, motion study and documentation are media. The local `dist/` workspace contains third-party materials outside these licences and is not part of the distributable package.

In `simulation/`, the original Rev A geometry, meshes and mechanical parameters in `model/` follow the hardware licence, the Python generators, controllers and launch scripts follow the software licence, and the simulation reports, numerical outputs and rendered media follow the documentation licence.

In `B2/`, the original circuits, PCB, wiring definitions and reel geometry follow CERN-OHL-P-2.0. Firmware, host and station code follow MIT. Original documentation, plots and simulation outputs follow CC BY 4.0. The board references the separately installed [KiCad 3D libraries](https://www.kicad.org/libraries/license/) for package visualization. QEMU, the toolchains, KiCad and ngspice remain separate tools under their own licences.

In `DSA/`, the project-authored firmware extension, solver configuration generator, Python tools and user interface code follow MIT. The original field arrays, simulated measurements, reports, screenshots and other numerical outputs follow CC BY 4.0. The standalone HTML embeds both code and project-generated data and graphics. OpenFOAM is a separate external solver; its executables and source are not bundled.

`工程资料/标准件/` contains project-authored selection notes, a workbook and numerical fit summaries under the documentation licence. Product names and links identify the sources. The original supplier CAD files, datasheets and local assemblies embedding them are not distributed or relicensed here.

## Hardware notice · 硬件声明

SPDX-License-Identifier: CERN-OHL-P-2.0

The hardware design is distributed under the CERN Open Hardware Licence Version 2 – Permissive. You may redistribute and modify this Covered Source and make products using it under that licence. Retain applicable notices. When conveying modified source, record the date and a brief description of the modification. Give recipients of products access to the applicable notices. The design is distributed **without warranty**; see section 5 of the [licence](LICENSES/CERN-OHL-P-2.0.txt).

允许按许可修改、制造和再分发。请保留适用的声明；分发修改后的设计时，注明日期和改动；让产品接收者能查到适用声明。脚本本身按 MIT 授权，其表达的机械设计按上面的硬件许可授权。

## How to credit · 署名示例

> [寻息 S1 / Xunxi S1](https://github.com/khakhasshi/Xunxi-S1) by khakhasshi and contributors. Media: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: [describe edits, if any].

使用图文与视频时请注明作者、来源、许可及改动情况。分发软件副本或其重要部分时，保留 MIT 版权和许可声明。

The licences apply to original project material. Referenced research papers, third-party tools, trademarks, fonts and component datasheets remain subject to their respective terms. The licence texts in `LICENSES/` are unmodified copies from the [SPDX License List](https://github.com/spdx/license-list-data/tree/main/text).
