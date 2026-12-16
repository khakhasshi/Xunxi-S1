# B2 / 设备接口、固件与重建

[返回联调说明](README.md) · [引脚线束表](hardware/harness.csv) · [电源、数据与承力路径](hardware/tether.csv)

## 1. 台架边界

台架把传感器、轮驱、收放和测力放在一块 B2 主控板附近。UART1 经外部转换器接地面站，115200 8N1。全长部署时需要把卷盘和测力迁往岸端，增加独立执行节点及其掉线策略。在此之前，J2 的模拟量、J5 的 PWM 和 J8 的编码器线均按本地短接线设计。

| 端口 | 方向与功能 | 电气条件 |
| --- | --- | --- |
| J1 / POWER | 1 为 5V_IN、2 为 GND、3 为 VBUS_SENSE | 逻辑 5 V 输入经 F1 到 AP2112K 3.3 V。24 V 仅作母线分压检测，R1/R2=100k/10k，C1=100 nF。逻辑与取样共参考地。 |
| J2 / ANALOG | PA1 张力、PA4 电流 | 假设张力调理器 0.2 V + 0.1 V/N、电流调理器 1 V/A。ADC 为 12 位、假设参考 3.3 V，具体转换见 `control.c`。 |
| J3 / SPRINT | PA2 发、PA3 收 | 38400 8N1，读取过滤后的 `Z` 字段，先查询 `.` 获得倍率。无法确认倍率时标为无效。 |
| J4 / WHEEL | PA6 PWM、PB0 DIR、PB1 nSLEEP、PB15 nFAULT | 外部 PH/EN 模式驱动板，轮驱另供 12 V；确认跳线与电流设定。 |
| J5 / REEL | PA7 PWM、PC4 DIR、PC5 nSLEEP | 外置驱动桥。正为放缆，负为收缆。PWM 标度为初始前馈，实机需标定不同卷径下的跟随性。 |
| J6 / AXIS | PB10 / PB11 USART3，PB13 故障输入 | 115200 8N1 输出逻辑目标帧。需另做带独立超时的执行器网关；本板没有直连 WHJ03 的 CAN FD 收发接口。 |
| J7 / AUX | PB12 干燥触点、PB14 急停辅助触点、PC8 双阀、PC9 泵 | 正常触点闭合到 GND，开路触发。泵阀为外板逻辑信号，动力通断、续流与急停硬回路另外配置。 |
| J8 / RL ENC、J11 / WH ENC | PC6 / PC7 TIM8，PB6 / PB7 TIM4 | 3.3 V A/B 正交信号。按 Ø40 计长轮、Ø32 主动轮、各 1024 计数/转；P04 须另配输出轴编码器。 |
| J9 / LINK | PA9 TX、PA10 RX | 3.3 V UART1，接外置全双工转换器，不能直连 RS-232 电压或差分线。 |
| J10 / SWD | 电平参考、SWCLK、地、SWDIO、NRST | PA14 / PA13；BOOT0 下拉，内部 HSI，未装外部晶振。 |
| J12 / I²C | PB8 / PB9 开漏；R5/R6 上拉 | 台架采用 LSM6DSOX 0x6A，读取 0x6C 标识，104 Hz、±250°/s；SHT45 0x44，命令 0xFD，CRC8 多项式 0x31、初值 0xFF。LSM6DSOX 是本轮台架选型，不能套用原 P36 BMI270 驱动。 |

D1 为供电指示。板上没有动力 DC/DC、电机 H 桥、线圈开关、RS-422 收发器或可见光计算模块。外部器件的驱动供电不得接到主控 GPIO。控制板本身是台架用 76×62 mm 四层板，尚未做长蛇舱内安装、散热和密封验证。详细网络以 [KiCad 原理图](hardware/kicad/S1_B2.kicad_sch) 为准。

## 2. 帧格式与控制时序

所有多字节字段为小端。帧头 `53 31`（ASCII S1）后跟版本 `u8=1`、类型 `u8`、序号 `u16`、载荷长度 `u8`、载荷和 `u16` 校验值。CRC-16/CCITT-FALSE 覆盖版本至载荷末尾，初值 0xFFFF、多项式 0x1021、不反射、无最终异或。序号按 16 位环形递增，旧运动指令和 CRC 错误不续期，OFF 可重新同步，急停优先。完整结构见 [b2.h](firmware/b2.h) 和 [wire.py](wire.py)。

| 类型 | 载荷 |
| --- | --- |
| `0x80` | 上电招呼，`B2` + 目标接收类型 + 版本 + 周期 20 ms。 |
| `0x11` → `0x91` | BENCH：6 字节命令 → 80 字节遥测。USART1 每个方向分别约 750、4450 B/s（50 Hz），不承载视频。 |
| `0x10` → `0x90` | SIL：6 字节命令 + 33 字节换能器样本 → 80 字节遥测。样本不含地图位置、真航向、热靶坐标。 |
| `0x31` | 实板 USART3 输出相同遥测结构及角度目标，网关应以模式、故障和使能状态共同判定允许输出。 |
| `0xE0` | MCU 自发上报，4 字节为距最近有效帧的毫秒数。下一帧遥测包含故障掩码。 |

命令结构 `<BBhh`：模式、步态、速度 mm/s、偏航偏置 mdeg。模式 0 解除使能、1 零速使能/待命、2 行进、3 停驻采样、4 静听、5 受控回收、6 故障状态、7 清除、8 急停。非行进命令必须为零速零偏置。步态 0 直列、1 正向分段侧摆。速度范围 −140…220 mm/s，偏航偏置 ±3000 mdeg。倒退按直列目标执行。

**遥测** `<IHBB4HhH4h4i2HBB15h`：控制时间 ms、故障位、模式、输出位、母线 mV、电流 mA、张力 cN、CO₂ ppm、温度 0.01°C、湿度 0.01%RH、目标速度 mm/s、轮速 mm/s、轮轴 PWM 千分比、卷盘指令 mm/s、放缆量 mm、X mm、Y mm、航向 mdeg、里程经验余量 mm、丢弃帧数、有效位、数字输入位和 15 个目标关节角 mdeg。有效位由低到高为 ADC、IMU、编码器、温湿度、气体。输出位依次为运动使能、开阀、开泵、静听、降速、计长到位、制动请求。

**故障位** 从低到高依次为通信超时、急停、母线越界、过流、漏水、过张力、驱动故障、关键传感器无效、非法指令、放缆限位、卷盘卡滞、轮轴无反馈。板上急停与漏水读数来自物理输入。失联由独立 1 ms SysTick 监督；上位机另有 300 ms 操作端心跳。启动和复位均不自动运动。若通信中断，外部关节网关还须自行失能。固件中的限值是联调设定，不是部件额定值。

**收放逻辑**：张力高于 3.5 N 降速，达到 6 N 锁定；卷盘指令绝对值超过 40 mm/s 时检验计长轮方向和位移，连续异常 260 ms 锁定。收缆时蛇身目标 −80 mm/s，卷盘根据张力调节，计长余量 ≤5 mm 停止。该逻辑不执行避障或自主寻路。线缆模型用末端到导向点的距离变化、单边弹簧阻尼和单位长度阻力；未建绕障摩擦、扭结与断裂。

## 3. 重建步骤

在 `B2/` 目录运行。PySerial 只在连接实物时使用。固件无需厂商 HAL；本版用 LLVM 的 Clang 21 + LLD 链接，提供 `arm-none-eabi-gcc` 构建入口。

```sh
python tools.py --llvm      # 两个目标：clang 与 ld.lld，或 rustup 的 rust-lld
python tools.py sil         # 仅构建模拟器目标，优先 Arm GCC
python tools.py bench       # 仅构建实板目标，优先 Arm GCC
python verify.py
```

`firmware/images/S1_B2_sil.elf` 才是 QEMU 的运行输入。`firmware/images/S1_B2_bench.elf` 和 `.bin` 是针对 STM32F405RGT6 的未上板开发镜像；向量表位于 0x08000000，无引导程序偏移。不同编译器的二进制和部分浮点结果可能不同。用 `results/verification.json` 中的 SHA-256 绑定测试镜像。

```sh
python hardware/board.py    # 需要 KiCad 10 CLI；从源参数重建，覆盖 kicad/ 和 review/ 生成物
python power.py            # ngspice 47；生成 results/power.csv、transients.csv
```

`hardware/design.py` 是网络与机械坐标源；`schematic.py` 生成符号、原理图并比较 KiCad 导出的引脚；`route.py` 生成走线；`board.py` 填充内层地及 3V3 铜面，运行 ERC、DRC 和图板对照，生成 SVG、CAM 复核包和渲染图。三维外形引用本地 KiCad 10 标准封装库；若未自动识别，设置 `KICAD10_3DMODEL_DIR`。几何规则检查不能替代电气、信号完整性、元件热耗或加工审核。

```sh
FC=/Applications/FreeCAD.app/Contents/Resources
PYTHONPATH="$FC/lib" QT_PLUGIN_PATH="$FC/lib/qt6/plugins" QT_QPA_PLATFORM=offscreen "$FC/bin/python" hardware/reel.py
PYTHONPATH="$FC/lib" "$FC/bin/python" hardware/render_reel.py
```

FreeCAD 26.3 生成的是分圈包络和安装空间模型。两层半径为 58.75 / 66.25 mm，外层 6 N 时理想静态鼓轴转矩约 0.398 N·m。承力件、传动比、转动接头、导缆角、制动释放、紧固公差和真实跨轮路径仍需设计或复核。

## 4. 接口依据

[QEMU STM32 支持范围](https://www.qemu.org/docs/master/system/arm/stm32.html) · [STM32F405 数据手册](https://www.st.com/resource/en/datasheet/DM00037051.pdf) · [RM0090](https://www.st.com/resource/en/reference_manual/DM00031020.pdf) · [LSM6DSOX](https://www.st.com/resource/en/datasheet/lsm6dsox.pdf) · [SHT45](https://sensirion.com/products/catalog/SHT45) · [SprintIR-R](https://sstsensing.com/wp-content/uploads/2025/06/DS0182rev1_SprintIR-R.pdf) · [DRV8876](https://www.ti.com/lit/ds/symlink/drv8876.pdf)。
