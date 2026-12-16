# Xunxi S1 · Amphibious search-and-rescue snake robot

[简体中文](README.md) · **English** · [Download v0.2.0](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi-S1-v0.2.0.zip) · [Changelog](CHANGELOG.md) · [Contribute](CONTRIBUTING.md)

[![Xunxi S1, a 15-joint rescue snake concept shown in an S-shaped pose](docs/media/cover.jpg)](S1_总览.jpg)

**Xunxi S1 (寻息 S1)** is an open hardware design for carrying an air sampler, cameras and microphones into narrow voids in earthquake rubble. Four driven wheel pairs provide a way to move when the body has too little room to undulate. In shallow water, the proposed propulsion system uses a travelling body wave, a flexible vertical fin and removable flotation saddles. A tail tether would carry power, data and a separate recovery line.

**[v0.2.0](https://github.com/khakhasshi/Xunxi-S1/releases/tag/v0.2.0)** adds full-body ground dynamics, a digital bench assembly and a [42-item component study](docs/standard-parts.md). The full-length robot is still revision A. The simulations use estimated mass and contact parameters. Traction, watertightness, swimming and sensing remain unverified on hardware.

| [MuJoCo · Full-body ground dynamics](simulation/README.md) | [Rev B1 · Front-end bench assembly](RevB/README.md) |
| :--- | :--- |
| [![Three gaits on a shared distance scale](simulation/results/gaits.png)](simulation/README.md) | [![Digital bench with a pitch joint, powered axle and sensing head](RevB/S1_B1_总成.jpg)](RevB/README.md) |
| Drive 15 joints and four axles in Python. Compare speed, swept width, wheel loads and startup torque across 13 runs. | Inspect a single pitch joint, a parallel-shaft wheel drive and a two-valve sensing head. Includes five fit coupons and a bench log. |
| [Simulation ZIP](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi-S1-MuJoCo-v0.2.0.zip) · [29 s comparison](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/S1_gaits.mp4) · [Report](simulation/results/S1_land_report.pdf) | [Bench ZIP](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi-S1-RevB1-v0.2.0.zip) · [FreeCAD](RevB/Xunxi_S1_RevB.FCStd) · [Illustrated guide](RevB/B1_首件试验手册.pdf) |

## B2 · Embedded integration build

The [B2 engineering workspace](B2/README.md) runs Cortex-M4F firmware on a QEMU STM32F405 coupled to MuJoCo and a local ground station. It includes a separate bench firmware target, an editable four-layer KiCad controller board, ngspice cases, a FreeCAD reel study and a [test report](B2/results/S1_B2_report.pdf). Evidence comes from simulations and design checks; hardware validation is pending. This development build postdates the v0.2.0 release archives.

[![B2 operator station with simulated thermal target and tether telemetry](B2/results/station.png)](B2/README.md)

See the [pre-B2 product readiness workbook](工程资料/S1_产品化缺口与验证计划.xlsx) and [candidate sensor locations](docs/media/array-geometry.png) derived from recorded body geometry. Their generators are `design/product_readiness.py` and `design/array_geometry.py`.

## DSA 01 · Sensing with a deformable array

[Experiment guide](DSA/README.md) · [Six-page report in Chinese](DSA/results/S1_DSA_report.pdf) · [Download the standalone HTML replay](DSA/results/S1_DSA_lab.html) · [Paired comparisons](DSA/results/comparison.csv)

The nose sweeps left, right and left again while H00, B03, B09 and B13 sample a synthetic tracer. The three body channels help reject shared drift. The local direction of increasing concentration can point **away from the inlet** in crossflow. The estimator ranks which side of a surveyed end wall to recheck and can abstain.

[![Four QEMU nodes, the simulated tracer field and a crosswind reversal](DSA/results/lab.png)](DSA/README.md)

On 288 positive paired development records, both the sweeping nose and the four-probe gas-only method indicated the correct side 96 times. Wrong indications fell from 47 to 22. Adding airflow measurements yielded 192 correct indications and 96 abstentions. In a separate strong outward-crossflow test, all 96 positive records missed the initial trigger. See the [held-out scenes](DSA/results/holdout.csv) and [crossed wind/inlet directions](DSA/results/wind.csv). These simulations are not measurements of human detection or field performance. DSA is a development project after v0.2.0.

## Choose a starting point

| Goal | File |
| --- | --- |
| See how it moves | [28-second silent animation](S1_机构演示.mp4) · [Download MP4](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/S1-motion.mp4) |
| Reproduce the simulations | [Quick start](simulation/README.md) · [MJCF](simulation/model/S1_land.xml) · [Controller](simulation/land.py) · [Comparison CSV](simulation/results/comparison.csv) |
| Evaluate parts and interfaces | [Selection workbook](工程资料/标准件/S1_标准件选型与询价.xlsx) · [Bench log](RevB/B1_收货与台架记录.xlsx) · [Five coupons](RevB/试件/S1_B1_gauges.stl) |
| Inspect dimensions and exploded views | [Six-page A3 design booklet](S1_设计图册.pdf) (Chinese) |
| Pose the assembly | [Native FreeCAD file](Xunxi_S1.FCStd) · [Direct FCStd download](https://github.com/khakhasshi/Xunxi-S1/releases/download/v0.2.0/Xunxi_S1.FCStd) |
| Import into another CAD system | [STEP](工程资料/Xunxi_S1.step) — straight, flotation saddles fitted, fixed pose |
| Examine orthographic projections | [DXF](工程资料/S1_orthographic_mm.dxf) — 1:1 in mm; hidden lines removed, curves discretized |
| Look up part numbers | [Grouped BOM](工程资料/S1_BOM.csv) — 125 functional IDs, including simplified envelopes |
| Modify the design | [Source](design/) · [Build guide](docs/BUILD.md) · [Validation record](docs/validation.md) |

## Architecture

| Sensing head | Belly drive | Tail and flotation |
| :---: | :---: | :---: |
| [![Air inlet, thermal and low-light windows, and acoustic ports](docs/media/head.jpg)](docs/media/sensor-stack.jpg) | ![Vertical motor, right-angle reduction and paired drive wheels](docs/media/wheel-drive.jpg) | ![Foam saddle, flexible fin and tether socket](docs/media/tail.jpg) |
| Sample air at rest; listen with the pump off | Four powered Ø32 mm pairs and ten passive Ø23 mm pairs | Fourteen saddles, a two-lobe vertical fin and axial cable routing |

| Parameter | Nominal CAD value |
| --- | --- |
| Straight length, excluding tether | 1,816 mm |
| Straight width × height | 84 × 82 mm without saddles; 112 × 102 mm with saddles |
| Joints | 10 yaw (±38°), 5 pitch (±28°), 104 mm spacing |
| Raised nose | Centre height ≈168.8 mm at 28° about J02. This is a geometric height, not an obstacle rating. |

![Land wave above, growing-amplitude water wave below](docs/media/gaits.gif)

This animation shows joint motion on land (top) and in shallow water (bottom). The [MuJoCo study](simulation/README.md) lets wheel contact propel a free-floating robot on a level floor without tether drag. Over three cycles after startup, mean forward speeds were **0.209, 0.192 and 0.193 m/s** for straight rolling, 22° undulation with coasting wheels, and wheel-assisted undulation, respectively. [Comparison plots](simulation/results/overview.png)

## Using the FreeCAD assembly

Open `Xunxi_S1.FCStd` in **FreeCAD 26.3**. Select **00 姿态控制** in the tree and edit the **Data** properties. No macro or add-on is required. For a quick comparison, choose `浅水` in `Mode` and change `Phase` from `0°` to `90°`. Press `V`, then `F` to fit the view.

| Property | Action |
| --- | --- |
| `Mode` | `探路` raised S-curve · `直列` straight · `陆地` land · `浅水` water · `探孔` raised head · `手动` manual |
| `Phase` | Advance the wave from 0° to 360° in land or water mode. |
| `Swing` / `Lift` | Adjust land yaw amplitude or the head angle in the S-curve pose. |
| `WheelAngle` | Rotate the four driven pairs without inferring travel distance. Orange flank ribs identify stations B02, B06, B10 and B14. |
| `Floats` | Follow pose, remove all, or fit all. The physical saddles would be fitted before water entry. |
| `Inspect` | Show the full assembly, open the head, isolate the sampling train, inspect the drivetrain, or isolate the B02 drive. |
| **01 逐轴角度** | In manual mode, edit individual angles such as `Yaw01` or `Pitch02`. |

H00 is the head, B01–B14 are the body links and T15 is the tail. J01 is the origin. In the straight pose, +X points towards the tail and +Z points up. The preceding link owns the fork; the following link owns the actuator drum. Native `Placement` expressions connect the stations. Each feature has `PartNo`, `DesignNote` and `Count` properties.

## What the sensors can tell an operator

The proposed air path runs from a protected inlet through a normally closed valve, flow-through CO₂ chamber, pump and exhaust valve. Compare readings at several openings with a local baseline, accounting for ventilation, humidity and other CO₂ sources. Stop the pump and joints to listen for voices or tapping. Thermal imaging needs a visible surface; it cannot see through concrete. Neither a high reading nor a missing signal establishes whether a survivor is present.

Before water entry, the design calls for stopping the pump and closing both valves. A low-light camera and passive hydrophone would be used underwater. Check for retained water, dry the membrane and re-establish the air baseline before sampling again.

## Evidence and development priorities

The native document contains **16 rigid links, 598 selectable features and 1,335 closed solids**. The FreeCAD and STEP files were reopened and checked. The geometry screen covered 147 preset poses. See the [methods and limits](docs/validation.md) for details.

The next useful contributions are a three-joint bench build, instrumented airflow and noise tests, and a tethered shallow-tank study of trim, roll recovery and propulsion. Motor, gearbox, seal and sensor envelopes still need detailed interfaces. Please distinguish CAD results, estimates and physical measurements in [issues](https://github.com/khakhasshi/Xunxi-S1/issues/new/choose) and [pull requests](CONTRIBUTING.md).

## Licensing and attribution

- Mechanical design, FreeCAD, STEP, DXF and BOM: [CERN-OHL-P-2.0](LICENSES/CERN-OHL-P-2.0.txt).
- Python software and tools: [MIT](LICENSE).
- Original documentation, images and video: [CC BY 4.0](LICENSES/CC-BY-4.0.txt).

See [NOTICE.md](NOTICE.md) for scope and attribution, and [CITATION.cff](CITATION.cff) for research use. Maintained by [@khakhasshi](https://github.com/khakhasshi).

## Design references

1. [Gas Sensing Solutions · SprintIR-R](https://www.gassensing.co.uk/products/sprintir-r-co2-sensor/) — flow-through NDIR reference. Sampling frequency alone does not determine the response of the installed air path.
2. [Teledyne FLIR · Lepton 3.5](https://oem.flir.com/products/lepton?model=500-0771-01) — reference dimensions, field of view and spectral range for the separate LWIR window.
3. [Evaluation of a Sensor System for Detecting Humans Trapped under Rubble: A Pilot Study](https://doi.org/10.3390/s18030852), *Sensors* 18 (2018), 852 — multimodal sensing under rubble and its limitations. These results are not measurements of S1.
