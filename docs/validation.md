# Rev A · 几何验证与估算 / Geometry and estimates

[中文首页](../README.md) · [English](../README.en.md) · [重建 / Rebuild](BUILD.md)

以下是设计文件的检查记录。实体相交、运动学和体积计算均基于名义 CAD；尚无样机实测数据。The following results describe the model. They are not measurements of a physical robot.

其他验证记录 / Related studies: [Rev A 多刚体动力学 / Ground dynamics](../simulation/README.md) · [Rev B1 单关节试验台 / Bench CAD](../RevB/README.md) · [标准件试放 / Candidate fit studies](standard-parts.md)。三项研究使用各自的输入与假设；下文的 Rev A 静力矩初筛取值与整蛇惯量模型、B1 头舱质量预算不同。

## Geometry · 模型检查

| 项目 / Check | Rev A result | Interpretation |
| --- | --- | --- |
| [FCStd](../Xunxi_S1.FCStd) | 16 stations · 598 selectable features · 1,335 closed solids | Fasteners, tyre halves and similar repeated solids may share one feature. |
| [STEP](../工程资料/Xunxi_S1.step) | 1,335 solids · 1,816 × 112 × 102 mm | Valid on re-import; straight, saddles fitted. The external tether is omitted. |
| Bare straight envelope | 1,816 × 84 × 82 mm | A straight bounding box, not guaranteed minimum passage clearance. |
| Control check | Modes 0–5, inspection controls, 37° wheel rotation | Native linked placements compared with Python reference transforms; tolerance 10⁻⁶ mm at the sample points. |
| Internal intersections | No positive-volume overlap reported in the head, either body cassette or the tail | Solid pairs filtered by bounding boxes, then intersected with OCCT. Report threshold 10⁻⁴ mm³. |
| Common hinge | 0°, ±15°, ±28°, ±38° | The same single-axis geometry is reused at different orientations. The pitch command limit remains ±28°. |
| Non-adjacent links | 147 sampled poses; no flagged pairs | Two waves × 72 phases at 5° intervals, plus three static poses. Separating projections of oriented link boxes, not continuous collision detection. |
| [BOM](../工程资料/S1_BOM.csv) | 125 functional IDs | `Count` is a grouped quantity. The volume column includes packaging envelopes, so it is unsuitable for estimating actual mass. |

复现见 [`check.py`](../design/check.py) 和 [`build.py`](../design/build.py)。本检查不覆盖所有手动角度组合、弹性变形、装配公差、密封磨损或拖缆。要报告新发现的干涉，请提供两个件号、运动模式、角度或相位，并说明是否装鞍。

## Assumptions · 估算条件

| 估算 / Quantity | Calculation | What still needs testing |
| --- | --- | --- |
| 抬首 / Nose centre | `43 + (164 + 104) sin(28°) ≈ 168.8 mm` | Assumes a level rear body. Actual step climbing depends on contact points, stability and torque. |
| 首个俯仰轴 / J02 | `9.81 × (0.48 × 0.187 + 0.38 × 0.052) ≈ 1.07 N·m` | Masses and lever arms are assumed. A 2× screening factor gives ≈2.15 N·m before cable load, impact or thermal derating. |
| 浮力鞍 / Added flotation | `14 × 116.5 cm³ ≈ 1.63 L` of fully immersed volume | At an assumed foam density of 120 kg/m³, the net additional lift is about 1.44 kg-equivalent in fresh water before fasteners, feet and tether. Whole-body buoyancy and trim are unknown. |
| 采气 / Sample exchange | For an illustrative 10 mL total path at 0.20 L/min, five volume changes take 15 s | Actual flow, sensor response and carryover must be measured with the membrane and valves installed. This is not a time-to-detection claim. |

## Next evidence · 优先收集的数据

- **三节台架 / Three-link bench:** measured mass, torque, heat, stall current, wheel slip, sand ingress and repeated cable bending.
- **探头 / Sensing:** baseline drift, upstream/downstream delay, noise with motors on and off, humidity effects and false positives under changing airflow.
- **浅水 / Water:** leakage, displaced mass, trim, roll recovery and tethered thrust with and without the fin.

Please include the revision, apparatus, conditions, units, repeat count and raw measurements in a [validation report](https://github.com/khakhasshi/Xunxi-S1/issues/new?template=validation.yml). Identify calculations, simulation outputs and physical measurements separately.
