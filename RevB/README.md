# 寻息 S1 · Rev B1 前段综合试验台

[下载独立台架包](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi-S1-RevB1-v0.2.0.zip) · [下载 FCStd](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi_S1_RevB.FCStd) · [下载 STEP](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi_S1_RevB.step) · [下载演示视频](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/S1-B1-motion.mp4)

**一个俯仰关节、一对主动轮、一套探头和一只后置夹具。** 这台数字样机用于先验证真实器件的安装接口，再决定是否扩展到整条蛇。对应的 [Rev A 整机概念](../README.md) 为 15 轴；B1 的尺寸、载荷和采购数量均按单个试验台计。

[![B1 数字试验台](S1_B1_总成.jpg)](B1_机构验证.mp4)

| 从哪里开始 | 文件 |
| --- | --- |
| 调姿及拆看 | [FreeCAD 装配](Xunxi_S1_RevB.FCStd) · [24 秒机构演示](B1_机构验证.mp4) |
| 核对结构、孔距与传动 | [五页 A3 手册](B1_首件试验手册.pdf) · [STEP 总成](Xunxi_S1_RevB.step) · [零件索引](零件STEP/零件索引.csv) |
| 第一轮低成本试配 | [A4 原尺寸核对图](试件/B1_接口核对图_A4_1比1.pdf) · [组合 STL](试件/S1_B1_gauges.stl) · [组合 STEP](试件/S1_B1_gauges.step) · [孔位坐标](试件/接口中心坐标.csv) |
| 选件和实测 | [收货与台架记录](B1_收货与台架记录.xlsx) · [装配明细](B1_装配明细.csv) · [标准件依据](../docs/standard-parts.md) |
| 复核计算 | [几何结果](checks.json) · [力矩估算](loads.json) · [质量假设逐项表](B1_头部力矩假设.csv) |

## 在 FreeCAD 中看什么

打开模型，单击树顶的 **00 B1 台架控制**，在「数据」栏编辑。局部视图可依次按 `V`、`F` 适配。默认抬首 18°；STEP 为 **0° + 台架 + 单个可拆鞍**，固定姿态。

| 属性 | 用法 |
| --- | --- |
| `View` | 8 个视图：总成、开盖、关节、轮驱开箱、三轴传动、探头、独立气路、去台架外廓。看齿轮时从 **+Y** 一侧观察。 |
| `Pitch` | 0–28°；`NoseHeight` 显示鼻端中心至轮底切平面高度，`SlidingEnd` 显示舱内预留线段的总长。 |
| `Roll` | 轮轴角。输入和惰轮按实际齿数联动。轮轴转一圈，输入转 520°，惰轮反向转约 334.29°。 |
| `Service` | 在总成视图下输入 0–85 mm 分解上盖和托板，仅用于识别层次。运行几何校核按 `Service = 0`。 |
| `FloatSaddle` | 显示一件 Rev A 水鞍，仅检验外形兼容。该台架没有长蛇尾鳍和水面推进系统。 |

单位 mm。俯仰中心为原点，+X 指向台架后方，+Y 为轮轴与关节轴的正方向，+Z 向上。裸前段在 0° 为 **280 × 84 × 82**；加单鞍为 280 × 112 × 102；含夹具且无鞍为 352 × 108 × 99。夹具底 Z = −60，轮底 Z = −43。底架需固定在工作台上，悬伸部分不以轮轴自行平衡。

## 从试配到装配

建议先按原尺寸打印 [C01](试件/C01.stl) 和 [C02](试件/C02.stl)，用借样或厂家图复核 WHJ03 的孔位。对打印机做尺寸校准后再做 C03–C05。组合 STL 是 5 个独立的闭合网格，摆盘约 150 × 103 mm；按 mm、100% 导入。图纸标尺量两端刻线中心距，不用打印边缘作精密基准。

| 样件 | 接口及判读 |
| --- | --- |
| C01 / C02 | 前者是固定法兰核孔片（PCD 39.6，避开一个长槽）；后者是输出端核孔片（PCD 28.6）。只试对孔，不能承载或替代 J12/J21。 |
| [C03](试件/C03.stl) | 先查电机前肩和两孔间距，再量 11.55 / 13.55 中心距。此片验证三轴布置，不是惰轮支架。 |
| [C04](试件/C04.stl) | 1、2、3 个小点分别标记名义 7.95、8.00、8.05 座孔。上排深 3 对应轴承，下排深 2 对应轴封。材料、打印方向和后加工会改变配合，需分别定公差。 |
| [C05](试件/C05.stl) | 压力件 Ø10.2 通孔、Ø22.4 沉台、剩余 5.6。实测六角角部和套筒可达性，核出线。 |

`零件STEP/` 含 19 个独立几何件以及 [J21+J23+J24 一体叉](零件STEP/J21_23_24_fork.step)。共用总成坐标，方便叠合；一体叉和拆分件是两种表示，不要重复投料。螺纹按芯径或安装包络表示，未定轴承预紧、销孔配合、齿根刀具、压缩限位及公差。应先出带公差制造图再加工承力与密封件。

### 关节和线束

- 固定端从 −Y 插入 J12 的 Ø44.50 沉座，输出面 Y=−27。移除原 Ø15.98 贯穿扭矩轴。对侧用短销与 [NMB DDL-1680HH](https://product.minebeamitsumi.com/en/product/category/bearing/miniature_small/parts/DDL1680HH.html)（8×16×5）辅助支承。先检验无辅助支承时的基线转阻，再调整后盖找正，避免双支承过约束。
- 信号束外径 3.4 的包络从关节侧面绕过；R26 圆弧每缩短一段，舱内自由段等长增加。0–28° 需要滑移 **12.706 mm**，约 91.69 mm 的几何中心线总长不变。实际电缆弯曲寿命、引出接头、卸力和水密仍未确认。
- 用体积乘假设密度，部分器件采用目录质量，另加 45 g 接插件余量。活动侧预算约 649 g（不含同轴转子），水平重力矩约 0.625 N·m，2 倍静载初筛约 1.25 N·m。B1 的轴直接支撑头舱，不能用此值替代 Rev A 的 J02 校核。需要称重、测臂长、保持电流和温升。

### 主动轮

- 3042 改为横置，18T 输入 → 28T 惰轮 → 26T 输出。两级外啮合，模数 0.5，20°，齿宽 4，每轮分度圆减薄量按 0.025 建模。K18–K20 是**专制齿廓**，不再采购原候选 P07 伞齿轮。齿侧间隙和接触区对轴距与加工误差敏感，打印外形不适合直接承载测试。
- 先干装 K21 与 K20、两侧轮芯和密封试片，再装 K13。应确认横销装配入口、销止退、输入齿轴向限位和 K19 端浮。胎面、压紧件与轴承应在夹具上先用手转查阻滞。K14 是薄头试制件，不能直接用 P16 替换。
- 3042 / 4036 使用独立 12 V 支路，不能直接接关节电源。220 rpm 对应轮轴几何空载 152.3 rpm。按效率点和每级 90% 的示例假设，理论轮缘力约 3.01 N/对；未测地面牵引、热平衡或堵转极限。

### 气路与试验顺序

- `G03 → G40 → 进气阀 G20/22 → G50 → 同端双口 G30 → G51 → 泵 G34 → G52 → 排气阀 G21/23 → G53 → G44/45`。各阀使用独立双通道阀座，P23 仅用于外部台架。以交付泵头箭头确认进出气，不用端子方向判断。
- 弯管总长 150.858，内径 2.5，仅四段管内体积约 0.7405 mL；不含进气腔、阀泵、气室、接头或死角。R4.5 紧弯需要成形件，实测压损和恢复时间。用标定参考源验证，不从 CO₂ 单独判定生命。
- 先做无源试片和各接口的隔离检漏；喷淋挡砂环不是承压动密封。电机驱动、止退、支承、供电、密封与联锁还没有完成实体试验，B1 不能据此标注潜深、整机防水等级或现场性能。

## 检查覆盖与原厂模型

1. 本目录 FCStd 与 STEP 仅使用自绘几何和安装外廓。直列含鞍的 156 个特征、302 个实体经过回读。实体检查报告阈值为 0.0001 mm³。转动接口按 0–28° 每 1° 取样，轮轴每 30° 取样；两对齿廓分别在一个齿距内取 241 个二维相位。未发现名义装配中的正体积穿插。齿廓测的是中置无载相位，不能代替带载接触分析。
2. 可选的本地核型版 `dist/S1-RevB/S1_RevB_厂件核型.FCStd` 使用 WHJ03、3042、4036、NMP03S、两只 LFN 和 Bar02 刚体（6 种 STEP）。额外验证 5 个抬首位置和 12 个轮轴转角，未检出这些器件与相邻设计件之间的正体积相交。原厂内部简化几何的自重叠另计：Bar02 有 6 对、泵有 15 对，未作为接口干涉。实际引线、软管变形和材料误差未覆盖。
3. 厂商文件及混合装配仅留在本地。使用 [标准件记录](../docs/standard-parts.md) 中的下载来源及命名规则可重新核对。部件选型优先使用 **B1 收货与变更** 页，旧表中的整机基数属于 Rev A。

## 重建 / Rebuild

从项目根目录运行。公开版不依赖厂商 STEP。环境沿用 [FreeCAD 26.3 / macOS](../docs/BUILD.md)，几何检查还用到 Shapely。`bench_b.py` 在另一个普通 Python 环境用 XlsxWriter 运行，需有 `工程资料/标准件/S1_候选标准件.csv`。

```sh
FC=/Applications/FreeCAD.app/Contents/Resources
export PYTHONPATH="$FC/lib"
export QT_PLUGIN_PATH="$FC/lib/qt6/plugins"
export PYTHONDONTWRITEBYTECODE=1
"$FC/bin/python" design/build_b.py audit
"$FC/bin/python" design/build_b.py loads
QT_QPA_PLATFORM=offscreen "$FC/bin/python" design/build_b.py cad
"$FC/bin/python" design/build_b.py mesh
env -u PYTHONPATH -u QT_PLUGIN_PATH /Applications/Blender.app/Contents/MacOS/Blender \
  -b --factory-startup --python-exit-code 1 --python design/render_b.py -- --samples 32
QT_QPA_PLATFORM=offscreen "$FC/bin/python" design/build_b.py report
QT_QPA_PLATFORM=offscreen "$FC/bin/python" design/build_b.py thumbnail
"$FC/bin/python" design/build_b.py film
env -u PYTHONPATH -u QT_PLUGIN_PATH python3 design/bench_b.py
```

取得对应原厂模型后，可在 `audit`、`cad`、`thumbnail` 命令末尾分别加 `--vendor` 生成本机核型版。混合版不导出至公开 STEP。

**English:** This is a bench-mounted pitch joint, one powered axle and an air-sampling head, not a complete 15-joint robot. Open the native FCStd and select **00 B1**. Use `Pitch` (0–28°), `Roll`, `View` and `Service`. The five non-structural fit coupons are in `试件/` (mm). Read the [nominal CAD checks](checks.json) separately from the [assumed mass budget](loads.json). No hardware performance is claimed. Original designs, software and media follow the [project licences](../NOTICE.md).
