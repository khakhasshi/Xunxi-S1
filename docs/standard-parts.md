# 寻息 S1 · Rev A 标准件选型记录

基准：[v0.1.0](https://github.com/khakhasshi/Xunxi-S1/releases/tag/v0.1.0) · 资料核对日期：2026-12-16 · 尺寸单位：mm。

**建议从一个轮驱单元和一个被动轮轴开始打样。** 关节先向厂家索取法兰、出线和热降额资料，做一台轴系台架。探头先验证抽气和成像，再定密封舱。原装配里很多零件是空间占位，本表不是整机下单清单。

- [可筛选的询价工作簿](../工程资料/标准件/S1_标准件选型与询价.xlsx)：首轮 12 项、42 项候选、13 份 STEP 的量测与试放结果、原 BOM 125 行反查。黄色格可填试样数量及人民币到手包价。
- [可编辑的选型数据](../工程资料/标准件/S1_候选标准件.csv)：原厂规格页、图纸、料号、包装量和采购条件。P 编号为**选型编号**，不是原装配零件号。
- [原设计 BOM](../工程资料/S1_BOM.csv) · [原装配检查方法](validation.md)。保留原设计规格用于对照。

## 1. 先拿哪些样件

| 目的 | 建议小样 | 先验证什么 |
| --- | --- | --- |
| 单轮对台架 | [P04 · Pololu 3042](https://www.pololu.com/product/3042) ×1；[P06 · 4036](https://www.pololu.com/product/4036) ×1 | 12 V 支路的起动、限流、转速、热与轴端干涉。3042 不带编码器。 |
| 轮轴与密封试片 | [P09 · DDL-840ZZ](https://product.minebeamitsumi.com/en/product/category/bearing/miniature_small/parts/DDL840ZZ.html) ×2；[P10 · CD-4X8X2-NBR](https://www.123bearing.com/seals/seal/rotary-shaft-seal/cd-4x8x2-nbr) ×2 | 外侧支承与内侧轴封各两处。先用试片测装配、转阻与漏水；ZZ 防尘盖不能替代水封。 |
| 被动轮 | [P11 · SSFU4-58](https://us.misumi-ec.com/vona2/detail/110302634310/) ×1；[P12 · JSM-0405-08](https://docs.rs-online.com/ea04/0900766b8108506e.pdf) ×2 | 试做两个 Ø5.5 H7 轮芯座，压入衬套后与 Ø4 轴试配。 |
| 紧固与舱缝 | P13 A4 M2×6、P14 A4 M2.5×6、P17 RX-M2×4 各 8；P41 硅胶板 1 片 | 先做同材质立柱、压紧与拉拔试片。螺钉长度须按实际夹持厚度重算。 |
| 可见光链路 | [P32 · 微雪 12039](https://www.waveshare.net/shop/RPi-Zero-V1.3-Camera.htm) ×1；[P37 · Zero 2 W](https://www.waveshare.net/shop/Raspberry-Pi-Zero-2-W.htm) ×1 | 台架验证成像和回传。该相机不带红外夜视，要另测带照明的低照表现。 |

首轮 12 项中 6 项查到可对应的公开标价，按示例包装分别为 **US$71.84 和 €8.99**，其余 6 项待询。价格不含统一税费、运费、加工和工装，也不含关节、热像、气路或整机成本。未换算汇率。国内可按表内制造商料号向米思米、得捷中国、原厂或授权代理询价；替代型号先核同一版尺寸图。

## 2. 哪些原位装不下

### 关节：直径参数不是安装外形

[睿尔曼 WHJ03-M-D33-100-N](https://develop.realman-robotics.com/joints/parameter/WHJ03/) 标称 3 N·m、170 g、24/48 V、CAN FD。3 N·m 超过 Rev A 的 J02 静态初筛值 2.15 N·m，不能据此确认密闭壳内的连续保持能力。15 只本体合计约 **2.55 kg**，还要重新计算重心和浮态。

- 厂家参数表的 33 是减速器直径。[安装图和 STEP](https://github.com/RealManRobot/rm_joints_model/tree/main/joints/downloads/models/WHJ03) 显示固定法兰 Ø44，图纸主体长 48±0.2，模型含突出件总长约 49.36。
- D02/D03 原驱动位 Ø46.1×36.6，D01 孔径 Ø46.4。直径有余量，轴向却多 **12.76**；连两叉耳间的 43.6 净距也不足。Ø4 走线孔更不能套过原 J03 的 Ø15.98 扭矩轴。
- 同轴居中、仅移去 D02/D03 后，与 J01 叉耳、J02 衬套、J03 轴及 D04 密封盒均发生正体积重叠。可行方向是改为输出法兰连接、重排支承密封和线束。先问样，不建议按 15 台下单。
- [本末 HMD045044-P](https://motors.directdrive.com/power-solutions/robot-joint-module/1671561998850444) 的 4.15 N·m 指额定扭矩；图纸长 44.05±0.2，仍比驱动位长 7.45。没有核实穿线和防水能力，保留为备选。

### 轮驱：要同时核对电机伸出轴与贯通横轴

按厂家 STEP 的齿轮箱安装面贴合 K02 顶面（局部 Z = −19.45）。P04 的总长 36.2 包括 D 轴与端子，不能只看网页的 10×12 截面。

| 试放 | 原件相交情况 | 工程判断 |
| --- | --- | --- |
| 3042，移去 K03/K04 | K02、K05 | K02 是实心占位，伸入该处要设计输入口。与 K05 的约 22.84 mm³ 重叠则是两根轴真实争用空间。 |
| 5219 侧插编码器版，同一安装面 | K02、K05、B13 | 还会撞上置浮材，不作直接升级件。 |
| 3042 上移 5 | K02、B13 | 电机与 K05 净距 **0.57**；仍需齿轮箱重构和浮材避让。此处没有模拟齿啮合。 |
| 4036 驱动板替换正 Y 侧 K10/K11 | 无正体积相交 | 只核对裸板体积，排针、线束、装配柱和散热另计。 |

P07 KHK DM0.5-20 的 Ø3 圆孔、11 安装距与当前的 D 轴、Ø3.96 横轴及 7.55 安装距不匹配，不能直接买两只装入。P09/P10 虽然名义外径同为 8，原 Ø8.20 座孔对它们都太松，两侧应分别按各自安装要求设计。**K06 的 16 个占位拆分为 8 个轴承和 8 个轴封**，不是各 16 个。

### 采气、热像与尾缆

- [SprintIR-R-5 流通版](https://sstsensing.com/wp-content/uploads/2025/06/DS0182rev1_SprintIR-R.pdf) 第 5 页：两个 Ø4.4 气嘴在同一端，中心距 10。50 Hz 是电读数频率；整路响应还取决于气室、流量、滤膜、管路和环境基线。
- [KNF NMP 03 KPDC-S](https://knf.com/zh/cn/解决方案/泵产品/系列/隔膜气泵-nmp-03) 的完整 STEP 外包络约 21.30×32.11×12.92，按 G07 原位放置会撞 G08 和 G12。自由流量 0.33 L/min 不等同于装阀后的工作流量。泵口推荐 ID2.5 管，不能全程沿用 ID3.2。
- [Lee LFNA1250225H](https://www.theleeco.com/product/lfn-series-2-way-isolation-solenoid-valves/) 为双向常闭。法兰系列 STEP 含端针及凸起，长 40.64；询价时核实当前交付版的尺寸和流阻。装入 G04 原位会碰 G03、G05、G12。两阀分别使用独立流道，不能直接连成共用歧管。不要把气阀的额定压差等同于整机潜深。
- **改排试验**：保留 H00 舱体、主板、相机、声窗、G03 与 G10/G11。移开 G04–G09、G12、G13，气室用图纸近似体，泵转向，两阀按 Y = ±22 分置。四件本体和保留件未发现正体积相交，四件之间最小距离 6.38。未放入完整阀座、补偿板、隔振带、插头与软管，仍需连管验证。
- [Lepton 3.5 / 500-0771-01](https://groupgets.com/products/flir-lepton-3-5) 自带物镜。以对角视场 71° 和窗口半径 8.23 做理想点入瞳估算，距离应小于约 `8.23 / tan(35.5°) = 11.54 mm`。实际还要扣除入瞳半径和压圈，需重定 I07 的位置并采用独立透红外光窗。
- [Bar02](https://bluerobotics.com/store/sensors-cameras/sensors/bar-depth-pressure-sensor/) 的 R2 刚体约 Ø16×32；原 A06 开孔 Ø19.6 过大，不能直接压紧。压力组件有版本变化，先核交付图。BMP390 与 Bar02 若共用 I²C，需安排不同地址或使用不同总线。
- [WetLink 7.5 LC](https://bluerobotics.com/store/cables-connectors/penetrators/wlp-vp/) 与 [BR-100897](https://bluerobotics.com/store/cables-connectors/pur-subsea-cable/) 为厂家列出的配套组合。穿舱件 Ø16×45，应移到刚性舱壁。尚无缆长、同时工作电流或拖载数据，不据此认定 22 AWG 供电线可带整机。

## 3. 查看和复现

### 用公开数据重建表格

从项目根目录运行。脚本读取候选 CSV、原设计 BOM 和 [13 个原厂件的数值复核摘要](../工程资料/标准件/S1_fit.json)。摘要为外包尺寸、实体数、试放重合体积和净距，不含原厂几何。重建表格无需 FreeCAD。两条生成命令会覆盖对应的空白工作簿，已录入的数据请另存。

```sh
python3 -m pip install XlsxWriter==3.3.6
python3 design/catalog_sheet.py
python3 design/bench_b.py
```

第二个脚本还读取 `RevB/checks.json` 和 `RevB/loads.json`，生成 [B1 台架记录表](../RevB/B1_收货与台架记录.xlsx)。

### 可选：自行复核三维试装

在本地生成 `dist/S1-选型/S1_标准件试装.FCStd` 后，选中模型树首项「00 选择工位」。在「数据 → View」切换关节、原位轮驱、上移试验、气路改排、原厂件一览。切换后按 `V` 再按 `F` 适配。青色是候选，橙红色是发生重叠的**整个原件**，金色表示估算气室；试装文件和 Rev A 主装配各自独立。

原厂模型、图纸和混合试装文件保存在本机忽略目录 `dist/S1-选型/`，各自的权利归相关厂商。选型 CSV 的「本地STEP名」列是对应的文件名（不含 `.step`）。从下列来源取得相应文件后，放到 `dist/S1-选型/原厂STEP/` 即可复核：

| 本地名 | 原厂来源及文件 |
| --- | --- |
| `RM_WHJ03` | [睿尔曼 WHJ03](https://github.com/RealManRobot/rm_joints_model/tree/main/joints/downloads/models/WHJ03) → `model/WHJ03_model.STEP` |
| `Pololu_3042` / `Pololu_5219` | [Micro Metal Gearmotor 模型包](https://www.pololu.com/file/0J2042/Pololu%20Micro%20Metal%20Gearmotor%203D%20%28STEP%29%20Models.zip) → `mmgm-cb.step` / `mmgm-cb-enc-side-con.step` |
| `Pololu_4036` | [HTSSOP 驱动板](https://www.pololu.com/file/0J1883/drv887x-single-brushed-dc-motor-driver-carrier.step) |
| `KNF_NMP03S` | [KNF 模型包](https://knf.com/fileadmin/Global_files/Downloads/Product_OEM_Process/3D_CAD_Models/NMP03.zip) → `NMP03S.stp` |
| `LEE_LFN_Flange` | [LFN 法兰式](https://www.theleeco.com/uploads/2021/11/Lee-LFN_Series_Flange-CAD_Model_A1.zip) |
| `LEE_LHD_Ported` / `LEE_LHD_PlugIn` | [LHD 管接式](https://www.theleeco.com/uploads/2021/04/Lee-LHD_Series-2-Port_Ported-CAD_Model_A2.zip) / [LHD 插装式](https://www.theleeco.com/uploads/2021/04/Lee-LHD_Series-2-Port_Plug-In-CAD_Model_A2.zip) |
| `BR_Bar02_R2` / `BR_WLP_M10_7p5` | [Bar02 R2](https://cad.bluerobotics.com/BAR02-ASM-R2-PUBLIC.zip) / [M10 7.5](https://cad.bluerobotics.com/WLP-M10-7.5MM-R1.zip) |
| `ruthex_M2` / `ruthex_M2p5` / `ruthex_M3` | [ruthex CAD](https://www.ruthex.de/pages/cad-daten) → RX-M2×4、RX-M2.5×5.7、RX-M3×5.7 |

使用与 [重建文档](BUILD.md) 相同的 FreeCAD 环境，`QT_QPA_PLATFORM=offscreen "$FC/bin/python" design/catalog_fit.py` 会生成本机试装文件及 `dist/S1-选型/fit.json`。只计算数值可加 `--measure`。如要在表格中采用此次本地复核结果，改用 `python3 design/catalog_sheet.py --fit dist/S1-选型/fit.json`。供应商模型版本变更时，须重新确认安装基准和轴向；试放位置按本次所列文件确定。
