# B11 G474 A1 · B03/B05 干态舱内采样节点

**28 × 50 × 1.6 mm，四层 FR-4，单面 SMT，31 个贴片位。** 用 STM32G474RET6 代替桌面 Nucleo 的计算和采样部分；ST-LINK、USB 串口适配器及两路稳压供电移至舱外。保留原背甲四臂和 A2 12 针定义。该板是感知节点，不替代 B12 关节功率级或 24 V 动力控制器。

**给板厂：** [Gerber＋钻孔](fab/S1_B11_G474_A1_Gerber.zip) · [BOM](fab/BOM.csv) · [CPL](fab/CPL.csv) · [贴装方向图](fab/assembly.svg) · [原理图](fab/schematic.pdf)。单片四层，建议外层 1 oz，绿油沉金；内层 1 地、内层 2 逻辑 3.3 V。需要 PCBA 时选 **Top**，不焊直排针。坐标原点在元件面投影左下角；贴装图橙色为 **1 脚**（D1 的 K 极），J1/J2/J3 从方孔开始计数。板厂需按 MPN 核对匹配尤其是 U2 **TCAN332GDR**（带 G）、Y1 **8 MHz 有源振荡器**和 MOSFET 极性；BOM 空白采购号不表示有库存。

## 与舱体的关系

取代原 B11 占位，B12、M01 仍在原位。**元件朝舱底**，PCB 背面朝向 B12/M01，留 **0.20 mm 绝缘安装层**，不允许背铜直接抵金属件。板框 X=38…66，Y=−25…25，Z=−12.2…−10.6 mm；单面贴装最高设计包络 2.4 mm，焊线背面伸出限 1.0 mm，另一面焊点限 1.5 mm。不使用常规竖排针或插在板上的 USB 插头。固定、绝缘及线束应力释放需要首件实装确认；多余线长不可塞入轮窝。

[FreeCAD 结果](fit.json)与[装件包络 STEP](populated_envelope.step)覆盖 B03、B05 的采样盖和普通盖，分别替换 B11，保留背甲、原功率块、关节和座体；四种静态组合均无正体积穿插，元件或焊点包络对其他零件最小间隙 **1.00 mm**。STEP 为自绘最大外包络，不是厂商模型。检查不包括实物弯线半径、粘接强度、加工公差、实际弹簧触点或水密性；原 B11 板不是可直接插拔的现成底座。

## 接线（元件面看，从方孔 1 起）

| 接口 | 依次各针 | 用途 |
|---|---|---|
| J1 / 载荷 | GND、PUMP_3V、PUMP_RET、LOGIC_3V3、CO2_TX、CO2_RX、ROM_DQ、HEAT、XP、XM、YP、YM | 对应 A2 接点 1–12；通过短线接基座，不直接当作弹簧接点。J1.5/6 是从气室角度命名。 |
| J2 / 外部供电和 CAN | 稳压 **3.3 V**、信号地、稳压 **3.0 V 泵输入**、泵回流、CAN_H、CAN_L | 两路限流供电；泵回流单独布线，在供电端与信号地单点共参考。板上不产生 3 V，不接 5 V/24 V。CAN 使用双绞线，总线两端外接 120 Ω，节点板没有常接终端。 |
| J3 / 舱外调试 | 3V3 目标电压参考、GND、SWDIO、SWCLK、NRST、DBG_TX、DBG_RX | ST-LINK 只感知目标电压；外置 3.3 V USB-UART RX 接 J3.6，TX 接 J3.7，两线共地。不要让调试器反向供电。 |

| STM32 引脚 | 电路功能 |
|---|---|
| PC0…PC3 / ADC1 IN6…9 | XP/XM/YP/YM，各由板上 10 kΩ 上拉至同 ADC 参考的 3.3 V。不要再并接台架板的四路上拉。 |
| PA9/PA10 / USART1 | MCU TX 到气室 RX、MCU RX 接气室 TX。 |
| PB6 | 1-Wire ROM DQ，4.7 kΩ 上拉；软件用开漏，身份和标定随盖。 |
| PB0、PB1 | 分别是 HEAT_EN、PUMP_EN，高有效。两路外部下拉，复位默认关闭；各自通过 N/P-MOS 高边开关，泵有续流二极管。输出只供 A2 的 150 Ω 加热头和规定 3 V 泵，启动电流待实测。 |
| PA11/PA12 | FDCAN1 RX/TX，接 TCAN332GDR。8 MHz 源接 PF0，使用时配置 HSE bypass；总线时序、终端及线束另行验收。 |
| PA13/PA14、PG10、PA2/PA3 | SWD、复位、USART2 调试。 |

## 首件上电

1. 先不接背甲、泵电源和 CAN。检查 3.3 V 对地无短路，核对有极性件与图。用外部限流源从 J2.1/2 上 3.3 V，确认 SWD 能识别 G474；J2.3 先不供电。
2. 经 SWD 写入 [first_light.elf](bringup/first_light.elf)，连接 J3 调试串口 **115200 8N1**。这是单独编译的首件只读固件，不是 B2/F405 或 QEMU 镜像。输出四列 12 位原始 ADC，顺序 XP、XM、YP、YM；关闭泵和加热，不发送 CAN 命令。开路应近 4095；分别接 10 kΩ 到地应近 2048。先逐个通道核对顺序，再接真实风头。
3. 测通后再开发/联调泵、加热、气室、ROM 和 CAN 驱动。首件镜像不实现整机控制、动态互换或标定存储。断电后换盖。首板完成的是电路、布线、静态装配检查和固件交叉编译；没有宣称实体采样、CAN FD 或环境性能已通过。

复现：仓库根目录 `python3 DSA/hardware/pcb/node.py`；按 `docs/BUILD.md` 配置 FreeCAD 的 lib 路径，再将 `design` 加到 `PYTHONPATH` 并运行 FreeCAD Python `-c 'import b11_node_fit'`。固件在 `bringup` 中用 `arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -Os -ffreestanding -nostdlib -T flash.ld first_light.c -o first_light.elf` 构建，也可用 Clang + LLD。数据依据：[ST G474 数据手册](https://www.st.com/resource/en/datasheet/stm32g474cb.pdf)、[ST AN5093](https://www.st.com/resource/en/application_note/an5093-getting-started-with-stm32g4-series--hardware-development-boards-stmicroelectronics.pdf)、[TI TCAN33x](https://www.ti.com/lit/ds/symlink/tcan332.pdf)、[ECS-2520MV](https://ecsxtal.com/store/pdf/ECS-2520MV.pdf)。
