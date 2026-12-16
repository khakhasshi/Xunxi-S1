# 寻息 S1 · 地震搜救用两栖仿生蛇

**简体中文** · [English](README.en.md) · [下载完整项目 v0.2.0](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi-S1-v0.2.0.zip) · [版本记录](CHANGELOG.md) · [参与设计](CONTRIBUTING.md)

[![寻息 S1：前端双光探头、15 个关节和垂直尾鳍的 FreeCAD 设计渲染](docs/media/cover.jpg)](S1_总览.jpg)

**寻息 S1（Xunxi S1）** 是一套开源机械概念设计，探索如何把采气、摄像和拾音探头送入地震废墟中的狭缝与积水区。窄缝里，蛇身可以收直，靠四对主动轮牵引；空间足够时，关节依次侧摆。浅水方案采用可拆浮力鞍和柔性尾鳍，供电与数据回传通过尾缆连接岸端。

**[v0.2.0](https://github.com/khakhasshi/Xunxi-S1/releases/tag/v0.2.0)** 新增整蛇动力学仿真、前段数字试验台和 [42 项标准件选型记录](docs/standard-parts.md)。整蛇仍采用 Rev A 的 15 关节结构。仿真使用估算的质量和轮地参数，尚无实体样机的牵引、防水、游动或探测性能数据。

| [MuJoCo · 整蛇陆地仿真](simulation/README.md) | [Rev B1 · 前段综合试验台](RevB/README.md) |
| :--- | :--- |
| [![三种陆地姿态同步对比](simulation/results/gaits.png)](simulation/README.md) | [![单俯仰关节、轮驱和探头台架](RevB/S1_B1_总成.jpg)](RevB/README.md) |
| 用 Python 控制 15 个关节和 4 根轮轴。13 组工况，比较速度、侧摆占宽、轮载与起步转矩。 | 用一个俯仰关节、一对驱动轮和双阀探头验证接口。含三轴传动、五件试配片与测量记录表。 |
| [独立仿真包](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi-S1-MuJoCo-v0.2.0.zip) · [29 秒对照视频](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/S1_gaits.mp4) · [四页报告](simulation/results/S1_land_report.pdf) | [独立台架包](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi-S1-RevB1-v0.2.0.zip) · [原生装配](RevB/Xunxi_S1_RevB.FCStd) · [首件手册](RevB/B1_首件试验手册.pdf) |

## B2 · 嵌入式联调开发版

[B2 工程说明](B2/README.md) · [四页验证报告](B2/results/S1_B2_report.pdf) · [KiCad 原理图](B2/hardware/review/S1_B2_schematic.pdf) · [卷盘台架](B2/hardware/reel/S1_B2_reel.FCStd)

在 QEMU 的 STM32F405 上运行 ARM 固件，通过虚拟串口接入 MuJoCo 整蛇、尾缆和地面站。包含独立的台架固件、四层控制板、ngspice 电源算例与通信故障试验。当前证据来自仿真和设计检查，硬件采样与负载测试待做。B2 开发文件在 `B2/`，不在此前的 v0.2.0 发行包中。

[![B2 操作端：相对航迹、热像、运动控制与收放缆](B2/results/station.png)](B2/README.md)

[产品化缺口与验证计划](工程资料/S1_产品化缺口与验证计划.xlsx)以 B2 之前的 v0.2.0 为评估基准。[四测点阵列几何](docs/media/array-geometry.png)用已记录的蛇身位姿评估可用的横向跨度。两份资料的重建脚本分别为 `design/product_readiness.py` 与 `design/array_geometry.py`。

## DSA 01 · 用蛇身变形寻找异常信号

[运行四节点实验台](DSA/README.md) · [六页分析报告](DSA/results/S1_DSA_report.pdf) · [离线回放，下载后用浏览器打开](DSA/results/S1_DSA_lab.html) · [八种方案对照](DSA/results/comparison.csv)

H00、B03、B09、B13 一起采样，鼻端向左、向右、再向左。三个腹部测点帮助扣除共同漂移。侧风可以让**附近浓度升高的方向和示踪入口所在侧相反**，所以实验台会分别显示两种判断，证据不足时不建议转向。

[![寻息 S1 四节点闭环：侧风、镜像差分、局部增浓与端墙复核方向](DSA/results/lab.png)](DSA/README.md)

在 288 条开发组有源配对仿真中，同样扫描的单头和四点方案各正确 96 次，误指从 47 次减到 22 次。四点加入测风后正确 192 次，96 次不判断。另做的强外吹侧风测试中，96 条有源记录均未触发初筛。详见[留出组](DSA/results/holdout.csv)和[交叉风向组](DSA/results/wind.csv)。这些数字评价已知端墙上的合成入口，不代表现场人员检出率。DSA 为 v0.2.0 之后的开发成果。

## 从这里开始

| 你想做什么 | 打开哪个文件 |
| --- | --- |
| 先看运动和拆解 | [28 秒无声演示](S1_机构演示.mp4) · [在线下载 MP4](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/S1-motion.mp4) |
| 复现普通硬地仿真 | [运行说明](simulation/README.md) · [MJCF 模型](simulation/model/S1_land.xml) · [控制器](simulation/land.py) · [13 组工况结果](simulation/results/comparison.csv) |
| 试用多点感知 | [实验台与复现步骤](DSA/README.md) · [无真值的传感器输入](DSA/results/closed_loop.sensors.json) · [估计器](DSA/estimate.py) |
| 核对样件与接口 | [询价表](工程资料/标准件/S1_标准件选型与询价.xlsx) · [B1 台架记录](RevB/B1_收货与台架记录.xlsx) · [五件试配片 STL](RevB/试件/S1_B1_gauges.stl) |
| 查尺寸、机构与传感布局 | [六页中文图册](S1_设计图册.pdf) · A3 横向，含带尺寸的矢量投影及探头分解图 |
| 调整姿态和查看内部 | [原生 FreeCAD 装配](Xunxi_S1.FCStd) · [直接下载 FCStd](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi_S1.FCStd) |
| 导入其他 CAD | [STEP 装配](工程资料/Xunxi_S1.step) · 直列、含水用鞍，保留实体，姿态固定 |
| 查看二维线图 | [DXF 投影](工程资料/S1_orthographic_mm.dxf) · 1:1，单位 mm，TechDraw 消隐，曲线离散化 |
| 对照零件编号和数量 | [分组 BOM](工程资料/S1_BOM.csv) · 125 个功能件号，含简化件与占位件 |
| 改结构、重新生成 | [Python 源码](design/) · [环境与重建命令](docs/BUILD.md) · [几何检查记录](docs/validation.md) |

## 机构与探头

| 机头：寻找线索 | 腹部：窄缝轮驱 | 尾部：浅水推进 |
| :---: | :---: | :---: |
| [![气体采样、热像、低照度与声学接口](docs/media/head.jpg)](docs/media/sensor-stack.jpg) | ![立式电机与同轴主动轮](docs/media/wheel-drive.jpg) | ![浮力鞍、柔鳍和尾缆座](docs/media/tail.jpg) |
| 停驻采气，关泵后静听，结合图像复核 | 4 对 Ø32 主动轮与 10 对 Ø23 被动轮 | 14 个浮力鞍，垂直双叶尾鳍，沿中性面出缆 |

| 参数 | 模型名义值 |
| --- | --- |
| 直列全长 | 1,816 mm，不含外部缆线 |
| 最大截面（宽 × 高） | 裸机 84 × 82 mm；装鞍 112 × 102 mm |
| 关节 | 10 个偏航轴（±38°）、5 个俯仰轴（±28°），轴距 104 mm |
| 抬首 | J02 抬升 28° 时，鼻端中心离地约 168.8 mm；该值是几何高度，不等于越障高度 |

![上排为陆地侧向行波，下排为装鞍后逐渐加大尾部摆幅的浅水行波](docs/media/gaits.gif)

上排为陆地侧摆，下排为浅水摆尾。这张动图演示关节角的变化。[MuJoCo 陆地仿真](simulation/README.md)通过轮地接触求解自由机身的运动。在水平硬地、无尾缆拖曳的模型中，直列轮驱、22° 纯侧摆和轮驱辅助侧摆的前向均速分别为 **0.209、0.192、0.193 m/s**。统计窗口为启动后的三个周期，详见[仿真曲线](simulation/results/overview.png)。

## 在 FreeCAD 中操作

使用 **FreeCAD 26.3** 打开 `Xunxi_S1.FCStd`，单击模型树的 **00 姿态控制**，编辑「数据」页。无需宏或插件。首次试用可先切到「浅水」，再把 `Phase` 从 `0°` 改成 `90°`。切换回整机后依次按 `V`、`F` 适配视图。

| 操作 | 设置 |
| --- | --- |
| 查看直列尺寸 | `Mode` → 直列；`Floats` → 全部卸下 / 全部装上。裸机 **1816 × 84 × 82 mm**，装鞍 **1816 × 112 × 102 mm**。均不含外部缆线。 |
| 模拟狭窄通道 | 直列时改 `WheelAngle`，查看 4 对主动轮转动；将 `Inspect` 设为「单看 B02 总成」可看电机、直角减速盒、轴封位置及轮芯。 |
| 陆地行波 | `Mode` → 陆地，改 `Phase` 为 0°、45°、90° 等。`Swing` 控制摆幅。实际通过宽度取决于姿态与弯道，不能按裸机宽度推定。 |
| 浅水行波 | `Mode` → 浅水，`Floats` → 跟随姿态。改 `Phase`，看头到尾 7°–34° 渐增摆幅。水用鞍须预装，不会在水中自动展开。 |
| 抬首和单轴 | `Mode` → 探路，改 `Lift`；或选「探孔」查看 28° 抬首。选「手动」后改 **01 逐轴角度** 的 `Yaw01`、`Pitch02` 等。偏航限幅 ±38°、俯仰 ±28°。 |
| 查看舱内 | `Inspect` → 探头开盖 / 仅看采气链 / 驱动与轮组。查看完恢复「完整装配」。 |

`H00` 是探头，`B01` 至 `B14` 是脊节，`T15` 是尾段。J01 在原点，直列时 +X 指向尾部，+Z 向上，轴距 104 mm。每关节的双耳叉属于前一段，旋转舌座属于后一段，装配通过各段的 `Placement` 表达式联动。选中子件可查 `PartNo`、`DesignNote`、`Count`。

## 设计取舍与待验证项

- **窄缝与碎石：** 橙色侧肋标识 B02、B06、B10、B14。4 台轮驱电机分别经直角输出盒带一对 Ø32 轮；其余 10 对为 Ø23 被动轮。收直时由主动轮牵引，有横向空间时利用蛇形侧摆。轮面比腹鳞滑靴低 4 mm。名义几何下，主动轮胎与轮窝最近约 1.05 mm，挡片与轮窝最近约 0.67 mm；需实测泥沙卡阻、接地载荷、转弯差速及过载退让。
- **探测：** 取多点环境基线，停驻后比较流通式 CO₂、温湿度及气流条件。关泵停摆后听呼喊、敲击，结合可见光和热像回传给救援人员。气体异常可能来自其他来源，未检出也不能排除幸存者。热像只看可见表面。位置应配合现场入口标记、放缆与路径记录复核。
- **涉水：** 预装 14 件闭孔浮力鞍，入水前关闭进、排气常闭阀并停泵；浸水触点和静压信号作为联锁输入。水下主要依靠可见光与停摆后的被动水听，出水后排水、查膜、重测基线。仅鞍体的理论净增浮力不能说明整机已能漂浮。须带缆称重、测排水量、纵倾、侧倾回正和净推进力。
- **工程边界：** 此版验证机构布局和运动关系。电机、减速器、密封盒、阀泵及板卡是安装包络，部分紧固件仅建头部。轮轴和关节的键齿、轴承公差、密封槽与预压、穿舱接头、弯折线束、抗拉件和岸基电源仍需按实物细化。未给定防水等级、潜深、速度、探测成功率或现场服役指标。

## 验证进度与参与方式

当前装配有 **16 个刚性分段、598 个零件特征、1,335 个闭合实体**。已回读 FCStd 和 STEP，核对 6 种模式，并对 147 组预设姿态检查非相邻分段的包围盒。检查覆盖范围和估算假设见[验证记录](docs/validation.md)。

下一步优先做三件事：

1. **三节样机**：验证轴封、过线和负载下的抬首力矩，测量碎石中的轮窝卡阻与倒退能力。
2. **传感台架**：记录带滤膜的气路响应、串气、背景噪声与误报，验证停泵监听的效果。
3. **带缆浅池试验**：实测排水量、吃水与侧倾回正，再测尾鳍净推力和尾缆阻力。

欢迎提交[问题、设计方案或测试数据](https://github.com/khakhasshi/Xunxi-S1/issues/new/choose)。改尺寸请从 [spec.py](design/spec.py)、[parts.py](design/parts.py) 或 [payload.py](design/payload.py) 开始。[重建说明](docs/BUILD.md) · [贡献指南](CONTRIBUTING.md) · [引用本项目](CITATION.cff)

## 开源许可

| 内容 | 许可 |
| --- | --- |
| 机械设计、FreeCAD、STEP、DXF、BOM | [CERN Open Hardware Licence v2 – Permissive](LICENSES/CERN-OHL-P-2.0.txt) |
| Python 源码与脚本 | [MIT](LICENSE) |
| 原创文档、渲染图和视频 | [CC BY 4.0](LICENSES/CC-BY-4.0.txt) |

完整授权范围和署名示例见 [NOTICE.md](NOTICE.md)。维护者：[@khakhasshi](https://github.com/khakhasshi)。

## 参考依据

1. [Gas Sensing Solutions · SprintIR-R](https://www.gassensing.co.uk/products/sprintir-r-co2-sensor/)：流通式 NDIR 的参考规格；整条气路响应取决于泵、容积、滤膜、流量和滤波，不能用采样频率代替响应时间。
2. [Teledyne FLIR · Lepton 3.5](https://oem.flir.com/products/lepton?model=500-0771-01)：160 × 120 长波热像机芯的光谱、尺寸与视场；热像需要独立透红外光窗。
3. [Evaluation of a Sensor System for Detecting Humans Trapped under Rubble: A Pilot Study](https://doi.org/10.3390/s18030852)，*Sensors* 18 (2018), 852：废墟环境下联合使用 CO₂、热像和声音的研究及局限。该研究结果不是 S1 的实测性能。
