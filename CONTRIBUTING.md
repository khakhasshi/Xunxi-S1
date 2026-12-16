# 参与寻息 S1 · Contributing

欢迎用中文或英文参与。[项目首页](README.md) · [English overview](README.en.md) · [重建说明 / Build](docs/BUILD.md) · [检查范围 / Validation](docs/validation.md)

## 从哪里开始 / Where to start

| 想提交 / Contribution | 建议提供 / Useful context |
| --- | --- |
| [模型或脚本问题 / Bug](https://github.com/khakhasshi/Xunxi-S1/issues/new?template=bug.yml) | 版本、系统、工具版本、具体姿态和最短复现步骤。Revision, platform, tool versions, pose and minimal steps. |
| [结构或传感改进 / Proposal](https://github.com/khakhasshi/Xunxi-S1/issues/new?template=design.yml) | 对应分段、零件号、尺寸和改动前后差异。Affected station, part IDs, dimensions, sketches and trade-offs. |
| [试验记录 / Results](https://github.com/khakhasshi/Xunxi-S1/issues/new?template=validation.yml) | 条件、单位、重复次数、原始数据，注明是计算、仿真还是实测。Conditions, units, repetitions and raw data; identify estimates, simulation or measurements. |

## 修改流程 / Pull requests

1. Fork 后从 `main` 新建分支。一次改动聚焦一个问题。Start a focused branch from `main` in your fork.
2. 几何请优先修改 `design/` 中的生成器，说明对应的分段和件号。请保留能生成改动的源码，不要只提交不可复现的二进制差异。For geometry, include the generator change and name the affected part IDs. Explain any CAD-only changes explicitly.
3. 按变动范围检查。改 Rev A 几何时运行 `design/check.py`、`design/build.py` 和 `design/build.py --readback`；改图纸时更新 DXF 与有关标注。改 B1 接口时复核 `design/build_b.py audit` 和 `cad`；改仿真时记录工况、步长和对照结果。只改文档时检查链接和单位即可。Use the [build guide](docs/BUILD.md); report checks relevant to what changed.
4. PR 写清问题、改法与验证结果。尺寸或装配改变时附视图或前后对比。Explain the reason, show before/after values or views, and describe any untested assumptions.

贡献按 [NOTICE.md](NOTICE.md) 对应内容的许可提交。分发修改后的硬件源文件时请记录日期与改动。Contributions follow the existing licence for each type of work. Retain notices and date changes to redistributed hardware sources.

选型复核可提交来源链接、版本、尺寸与干涉数值。厂商 CAD、原厂图纸和嵌入它们的试装文件请保存在本地 `dist/`。For component studies, submit source links and numerical results. Keep supplier models, drawings and mixed assemblies in the local `dist/` directory.

讨论与协作请参阅 [Code of Conduct](CODE_OF_CONDUCT.md)。软件漏洞请使用[私密报告渠道](SECURITY.md)。
