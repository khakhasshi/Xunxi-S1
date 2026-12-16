# 寻息 S1 · B2 嵌入式与地面站联调

**第一阶段工程样机 · 软件在环（SIL）。** ARM 程序运行在 QEMU 的 STM32F405 机器上，经模拟 USART1 收发二进制帧。MuJoCo 求解 15 关节整蛇和尾端受力，ngspice 检查供电瞬态。另有独立的 STM32 实板固件、KiCad 控制板和 FreeCAD 卷盘台架。B2 属于外置联调系统，尚未装入 B1 或整蛇。

[四页联调报告](results/S1_B2_report.pdf) · [验证数据](results/verification.json) · [协议与接线](INTERFACES.md) · [实物验收空表](hardware/bench_acceptance.csv)

[![地面站：模拟热靶、相对航迹、轮驱和卷盘](results/station.png)](results/S1_B2_report.pdf)

## 先运行一次

本机已有开发环境时，macOS 可双击 [start.command](start.command)。在新机器上解压后，保持 `B2/` 和 `simulation/` 同级，进入 `B2/` 目录。下列命令使用 Python 3.12。运行已编译的仿真不需要安装 FreeCAD、KiCad 或 ARM 编译器。

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# Apple Silicon 可用以下命令安装校验过的独立 QEMU；已有 qemu-system-arm 时可跳过。
python get_qemu.py
python station.py --open
```

Linux 可安装发行版 `qemu-system-arm`，用 `qemu-system-arm -machine help` 确认有 `netduinoplus2`。工具也可用环境变量 `S1_QEMU_SYSTEM_ARM`、`S1_NGSPICE`、`S1_KICAD_CLI` 指向可执行文件。`get_qemu.py` 仅适用于 Apple Silicon，会从 xPack 下载 QEMU 9.2.4 并按 SHA-256 验证，在本项目 `.build/s1-tools/` 下解压。

打开 **[http://127.0.0.1:8765](http://127.0.0.1:8765)**。默认只监听本机，启动时驱动关闭。端口占用可用 `python station.py --port 8766 --open`。

1. **运行演练**：仅在 QEMU 模式可用。依次使能、带缆行进、停稳采气、标记模拟热靶、静听、回收及解除使能。浏览器演练含小角度转弯，区别于 [直线回归用例](results/mission.csv)。
2. **手动行进**：点「使能驱动」，按住 W / A / S / D 或屏幕方向键，松开停稳。A、D 是带前进量的曲线行走。可选择直列轮驱和辅助侧摆，前进设定为 0.05–0.20 m/s。按住 R 倒车并按张力收缆。标准映射手柄按住 RB 操作左摇杆，B 键急停。Esc 或顶部急停键锁定输出。
3. **探查**：停稳后点「采气」或「静听」。选择可见光或热像；点「标记线索」，填写独立估计的水平距离、方位和备注。画面取热斑方位作为初值。热斑、气体读数和声级只作为可复核的线索。
4. **诊断**：在「联调诊断」查看 15 轴目标、串口丢帧和传感器有效位。可以模拟欠压、断链、漏水、IMU 异常、卷盘卡滞等。触发锁定后，先解除异常，再清除故障、重新使能。故障注入只对仿真开放。
5. **任务交接**：打开「任务记录」检查标记，点击「导出任务」。ZIP 包含 `telemetry.csv`、`mission.json` 和可用的证据帧。地面站内存保存最新 90,000 帧遥测、500 条事件、每次运行最多 128 个标记，退出前导出。日志来源 `QEMU_SIL` 或 `STM32_BENCH`，原始遥测不受显示标定影响。

这里的「静听」关闭泵和阀，显示的是数值声级；未实现音频回传和通话。仿真热靶、可见光标定板及环境读数均为合成信号。地图上的 16 段来自项目 CAD 渲染，按 B02 里程位置和关节指令展示，未模拟实时地图建图。

当同级目录有 [DSA 分布式感知工程](../DSA/README.md)时，启动 B2 仿真地面站并保持未使能，可从页脚进入「阵列实验台」查看独立记录。要新运行四个 QEMU 节点，请在 `B2/` 下执行 `python ../DSA/lab.py --open`，默认端口 8770。DSA 扫描固件使用独立的 `0x12` 仿真帧；B2 实板模式不提供阵列入口。

## 工程目录

| 子系统 | 文件 | 目前可验证的内容 |
| --- | --- | --- |
| 控制板 | [KiCad 工程](hardware/kicad/S1_B2.kicad_pro) · [原理图 PDF](hardware/review/S1_B2_schematic.pdf) · [PCB](hardware/kicad/S1_B2.kicad_pcb) · [正面铜层](hardware/review/S1_B2_front.svg) | 76×62 mm，四层，STM32F405RGT6，49 个元件、41 个相连网络。含本地符号库、封装库。 |
| 供电与接线 | [器件表](hardware/bom.csv) · [50 针接口](hardware/harness.csv) · [18 条连接](hardware/tether.csv) · [ngspice 电路](hardware/supply.cir) | 逻辑 5 V 转 3.3 V、24 V 分压采样、接口偏置、模拟量滤波。动力支路、调理电路和差分收发器在外部。 |
| 嵌入式 | [启动与协议](firmware/main.c) · [控制器](firmware/control.c) · [实板驱动](firmware/bench.c) · [编译产物](firmware/images/) | 相同控制逻辑，独立的 SIL 和 BENCH 镜像。UART、ADC、PWM、I²C、正交计数、CRC、超时锁定。 |
| 感知 | [信号工具](sensors.py) · [演示标定点](calibration_example.csv) | 温湿度 CRC、CO₂ 缩放、热像热点方位、外部图像和声级接口、拟合与独立检验。 |
| 无 GPS 定位 | [固件](firmware/control.c) · [标记示例](results/mark.json) · [转向记录](results/curve.csv) | B02 轮轴增量与 Z 轴陀螺积分。热像只提供方位，距离由人或外部测距提供。 |
| 地面站 | [服务](station.py) · [操作界面](station/index.html) · [传输](wire.py) | 键盘、触屏和标准手柄入口；任务记录、航迹、保护状态、数据导出。首个窗口取得操作权，其余只读，均可急停。 |
| 收放缆 | [FreeCAD](hardware/reel/S1_B2_reel.FCStd) · [STEP](hardware/reel/S1_B2_reel.step) · [物理模型](plant.py) | 10 m 分层卷绕、测力导轮、计长编码器、尾端弹性拉力、回收及卡盘检查。 |

| B2 外置逻辑板 | 收放缆台架占位模型 |
| :---: | :---: |
| [![B2 控制板](hardware/review/S1_B2.png)](hardware/review/S1_B2_schematic.pdf) | [![卷盘](hardware/reel/S1_B2_reel.png)](hardware/reel/reel.json) |

## 复核这轮实验

在上面的虚拟环境中安装或配置 ngspice（本轮使用 47），然后运行：

```sh
python power.py       # 只计算 5 组电源瞬态
python verify.py      # 包括上述电源算例、协议、故障注入和 4 条闭环路线
python report.py      # 读取结果及现有图片生成 PDF，需要中文字体
```

`verify.py` 写入 `results/`。报告字体可用 `S1_CJK_FONT` 指定。`artwork.py` 仅用于从 `../simulation/model/` 重绘站端机身素材，需要 OpenGL。板卡和卷盘的重建见 [接口文档](INTERFACES.md)。

| 用例 | 记录时长 | 结果 |
| --- | ---: | --- |
| [直线探查与回收](results/mission.csv) | 16.40 s | 820 帧。B02 里程最大前进量 586 mm，最大放缆 576 mm，峰值张力 1.05 N；结束时编码器放缆读数 0、估计 X 为 7 mm。 |
| [转向](results/curve.csv) | 7.20 s | 最大平面里程误差约 12.6 mm。 |
| [辅助侧摆](results/wave.csv) | 11.40 s | 最大平面里程误差约 47.2 mm，明显高于直线，侧滑仍会引起累积漂移。 |
| [卷盘卡滞](results/jam.csv) | 2.48 s | 驱动要求放缆但计长轮未响应，260 ms 后触发卡滞；此时张力仅 3.13 N。轮驱与收放指令同时归零。 |

**测量口径：** `QEMU 9.2.4 / netduinoplus2` 执行真实 Cortex-M4F 机器码。主机按 20 ms 的仿真步将换能器数据交给 MCU。15 轴目标由仿真的外部伺服器每 2 ms 插值、限矩，MuJoCo 以 1 ms 积分。超时另用独立 SysTick，静默测试收到 MCU 自发上报的 250 ms 事件。QEMU 未仿真本板全部 GPIO、I²C、电桥、摄像头或 CAN FD 外设。运行用时不等于目标板最坏执行时间。

**供电边界：** 10 m 线缆在 35°C、1.8 A 阶跃下，远端最低约 21.69 V；20 m 算例约 19.65 V，触发欠压。长缆和过载的 ngspice 输出经 50 Hz 重采样、ADC 量化后交给同一固件验证。这里的负载是台架算例；整蛇 15 轴同时动作时的功率、缆温和接插件压降仍需实测。详见 [结果表](results/power.csv) 与 [原始电路轨迹](results/transients.csv)。

**导航边界：** 位置以 B02 初始轴心为原点，X 初始向前，Y 向左，角度左正。地图使用里程和航向推算。`reference_x_m / reference_y_m` 只在测试记录中用于误差比较。图像定位按水平视场 57°、针孔近似和目标角 J01 修正。示例人工输入 2.60 m，投影得到 (3.486, 0.281) m。余量为经验预算，不能作为置信区间。倒车配合收缆不保证沿原轨迹返回，也不能以剩余缆长判定设备确实回到入口。

## 接入实物

本轮未连接实体控制板或传感器。以下命令供接入样机时使用。`S1_B2_bench` 与 `S1_B2_sil` 的命令类型不同，台架镜像拒绝主机注入传感器字节。`--serial` 使用实物输入，并关闭演练与注入功能。

```sh
# 只发 OFF，采集板卡遥测。把设备名替换为实际串口。
python sensors.py --port /dev/cu.usbserial-XXXX --seconds 60 --output bench.csv
python sensors.py --check bench.csv

# 用自己的参考点替换示例；示例仅验证工具，不是标定证书。
python sensors.py --fit calibration_example.csv --output example.json
python sensors.py --tlinear frame.raw --output heat.png

# 合格的本机标定文件可用 --calibration 指定；可见光和热像是独立接口。
python station.py --serial /dev/cu.usbserial-XXXX --thermal frame.raw --head head_feed
```

`--fit` 接受 `ppm / temp_centi / rh_centi / thermal_c`，按列名的单位填 `reading,reference`，每通道至少 3 个拟合点 `fit` 和 2 个独立检验点 `check`。输出增益、偏差、检验残差和标定覆盖范围；不在范围内时不显示校正值。此标定仅用于上位机显示，未改变固件保护阈值。`--check` 计算有效帧数、量程、时间间隙及故障样本数，不自动判定实物是否合格。

外置前端计算机需用原子重命名更新 `frame.raw`（160×120、小端 uint16、TLinear 0.01 K、无帧头）、`head_feed/visible.jpg` 和 `head_feed/level.json`（例如 `{"rms_dbfs":-47.8}`）。超过 1 秒的文件失效，视频和声级不会伪装为 MCU 串口数据。实际采集驱动、同步与传感器装窗后的标定需要在前端设备上完成。

**下一步试验：** 先做外置控制板电源与单路驱动，再接计长轮、张力调理器和实长缆，最后接传感头和短蛇。记录模板见 [bench_acceptance.csv](hardware/bench_acceptance.csv)。许可见 [NOTICE](../NOTICE.md)。
