# 嘉立创 EDA 差分布线复核工具

#嘉立创EDA AI生态热身赛

公开代码仓库：https://github.com/mysteryljn/lceda-diffpair-audit

这个项目面向工具生态赛道，提供一个只读命令行工具。它从指定的嘉立创 EDA 专业版会话读取 PCB，追踪明确指定的差分焊盘端点，报告逐层平面中心线长度、过孔数、铜层顺序，以及超过用户指定距离阈值的几何区段。

## 复核一次 USB-C 正反插布线

评审或试用时，可以先用仓库内的六层 KVM 快照完成复核。快照里的两种插向共用 DBG_DP、DBG_DM 两个网名，起点分别是 J6.A6/A7 和 J6.B6/B7，终点都在 U5.5/6。

[观看 93 秒演示](https://mysteryljn.github.io/lceda-diffpair-audit/demo.html) · [交互复核 15 组端点](https://mysteryljn.github.io/lceda-diffpair-audit/) · [目标验收表](./docs/验收表.md) · [原始测量基线](./testdata/PCB1_差分逐层长度.csv)

**为什么要从两侧检查？** 沿 P 线采样时，N 线上的一段绕行可能始终离采样点较远，因而没有被选作最近点。[打开 USB_DBG-B 的 N:9 区段](https://mysteryljn.github.io/lceda-diffpair-audit/?pair=USB_DBG-B&peak=N:9)，看 Inner2 上的 N 线怎样绕到下方。虚线从峰值连到 P 线最近点，两点相距 2.3916 mm。

1. 保持全部图层和 0.40 mm 阈值。P → N 有 7 段，N → P 有 10 段。两向区段可能重叠，应分方向查看。
2. 将阈值调到 2.00 mm。P → N 清零，N → P 仍有 1 段。点击“定位最大间距”可再次找到同一处绕行。阈值变化后区段会重新编号。
3. 切换到 USB_DBG-A，对比两种插向。B、A 的 P/N 平面长度差分别为 0.04345 mm 和 0.00047 mm。也可以下载仓库，双击 `docs/index.html` 离线操作，视频保存在 [docs/demo.mp4](./docs/demo.mp4)。

![嘉立创 EDA 专业版 PCB1 的 Inner2 层实测画面，白色连线标出 N 线绕行处到 P 线的最近距离](./docs/kvm-inner2-n9.png)

上图来自嘉立创 EDA 专业版 4.1.128 的在线 PCB1。大圈是 N 线采样峰值，小圈是 P 线上的最近点。用 0.20、0.10、0.05 和 0.025 mm 四种采样步长复核，均得到 2.3916 mm。这是中心线间距，阻抗和信号质量需另行验证。

下载并解压仓库，在有 `README.md` 的目录打开 PowerShell。用 `py -3 --version` 确认 Python 版本为 3.6 或更高。离线复核只用 Python 标准库。macOS 和 Linux 可将下方各案例中的 `py -3` 换成 `python3`，逐条执行。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run-demo.ps1
py -3 -m unittest discover -s tests -v
py -3 -m lceda_diffpair_audit.verify_kvm
```

1. **找出多走的那一层。** 比较末尾两个 KVM 报告，按图层名对齐。B 插向的 P、N 在 Inner2 分别多走约 1.435 mm、1.391 mm，顶层和 Inner3 各自的长度与 A 插向相同，每腿多经过一个贯通孔。按焊盘核对结果见下方表格。
2. **改变筛查条件。** 将下方 `threshold-gap.json` 命令的 `--threshold-mm` 从 `0.25` 改成 `0.65` 再运行一次。样例中心线相距 0.60 mm，原先各有一段的顶层和底层都会清空提示。
3. **检查断路。** 单独运行下方 `broken-via.json` 命令，再用 `$LASTEXITCODE` 查看退出码。预期为 2，错误信息指出 USB_P 和目标层 2。完整脚本核对这个预期错误后继续执行，最后显示 `All demonstration cases completed.`。

视频按实测 CLI 命令、输出和快照坐标制作。00:08 展示在线读取，00:20 对比两种插向，00:38 查看分层长度，00:48 调整阈值，01:05 查看断路，01:14 核对自动测试。视频中的会话 ID 为占位符。在线操作时请使用当前客户端返回的值。

如遇结果差异，可在 [GitHub Issues](https://github.com/mysteryljn/lceda-diffpair-audit/issues) 附上系统、Python 版本、命令、预期与实际结果。在线复核请补充 EDA 版本，涉及私有工程时可提供脱敏后的最小样例。

完整演示脚本还会扫描 KVM 清单中的 15 组端点，并用同一快照做零变化对照。派生 JSON 和 Markdown 报告写入系统临时目录。

## 三个可运行案例

下面的案例都在仓库根目录执行。每个命令都会打印 Markdown 报告；添加 `--output <文件前缀>` 后会把 JSON 数据和 Markdown 报告保存到文件。

以下命令使用 Windows PowerShell 写法。macOS 或 Linux 用户把 `py -3` 替换为 `python3`。

两层换层案例的预期结果是 P/N 长度均为 4 mm，每腿各有一个过孔，层序为 Top Layer 到 Bottom Layer。

```powershell
py -3 -m lceda_diffpair_audit file --snapshot examples/through-via.json --positive-start J1.1 --positive-end U1.1 --negative-start J1.2 --negative-end U1.2 --threshold-mm 0.25
```

阈值案例把同层间距阈值设为 0.25 mm，预期报告两层上约 0.6 mm 的筛查区段。

```powershell
py -3 -m lceda_diffpair_audit file --snapshot examples/threshold-gap.json --positive-start J1.1 --positive-end U1.1 --negative-start J1.2 --negative-end U1.2 --threshold-mm 0.25
```

断路案例预期返回退出码 2，并报告正腿在终点附近没有连续铜路。

```powershell
py -3 -m lceda_diffpair_audit file --snapshot examples/broken-via.json --positive-start J1.1 --positive-end U1.1 --negative-start J1.2 --negative-end U1.2 --threshold-mm 0.25
```

运行完整演示脚本会依次执行以上案例和两个 KVM 复核案例，断路案例的退出码 2 会按预期处理。

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run-demo.ps1
```

## 整板扫描与改版对比

离线复现完整 KVM 扫描不需要 EDA 账号。仓库提供归一化板快照和 15 组明确的焊盘端点。报告同时写 JSON 与 Markdown。

    py -3 -m lceda_diffpair_audit scan --snapshot testdata/kvm-board.json --pairs testdata/kvm-differential-pairs.json --output kvm-scan

实时扫描时，scan 一次读取清单涉及的焊盘网络并保存可复跑快照。

    py -3 -m lceda_diffpair_audit scan --session SESSION_ID --project-uuid 0aec7d5273384d20a14fbbb009d700ca --pcb-uuid 0cce753c1e5d3e52 --pairs testdata/kvm-differential-pairs.json --snapshot-output before.json --output before-report

完成 PCB 改版并保存后，再执行相同命令并改用 after.json 和 after-report。比较前后快照时复用同一端点清单、阈值和采样步长。

    py -3 -m lceda_diffpair_audit compare --before-snapshot before.json --after-snapshot after.json --pairs testdata/kvm-differential-pairs.json --output change-report

对照命令拒绝不同工程、PCB 或筛查策略。归档快照需传入端点清单。两个在线快照若保存了同一块板的 EDA 差分定义，则可省略清单。JSON 还会给出 P/N 路径形状是否变化。若长度差、最大间距等指标一增一减，报告标作“数据变化”，不会强行判定改善或恶化。

不传 --pairs 时，在线扫描会读取 PCB 登记的差分网络定义。若每边各只有两个端点且位号对应明确，工具会自动配对。多分支网络会列入“待指定端点”，并以非零状态提示扫描不完整。KVM 的 HDMI 与调试 USB 网络有多分支端点，因此复现完整 15 组结果时使用仓库清单。仅有归档几何快照的离线扫描也须传入清单。

风险分级先确认路径与几何模型是否足以分析。未能解析的焊盘、断开路径、曲线走线或缺少可比较采样点列为“未测定”，不把模型缺项冒充为 PCB 断路。已测路径中，多条可达路径或 P/N 过孔数不同时列为高优先级。超过同层间距或长度差阈值、以及单侧图层走线列为复核，其余列为常规。此排序不替代阻抗、回流、串扰或制造规则检查。

## 工程接入

工具通过大陆版 lceda-pro CLI 连接正在运行的客户端。每次读取都核对在线状态、工程 UUID 和 PCB UUID。默认只查询图元，指定 `--locate` 时还会请求编辑器在当前 PCB 画布上生成临时指示标记。两种模式都只读设计数据。

代码已通过真实云端 KVM PCB 测试。验证目标为 Personal 工作区的 KVM_IPKVM_Pro 工程，工程 UUID 为 0aec7d5273384d20a14fbbb009d700ca，板 UUID 为 0cce753c1e5d3e52。

## 运行测试

只需 Python 3.6 或更新版本和标准库。

    py -3 -m unittest discover -s tests -v

视频录制时的 9 项测试覆盖两层换层和过孔计数、等长及不同长度的旁路、断路检测、阈值变化和 KVM A/B 插向。当前共 33 项，还覆盖过孔附近短折线、反向图元、焊盘缺口、多层金属化焊盘、缺少同层对侧走线、整组 CSV 回归、单侧绕行、方向互换、阈值相等、定位请求、批量扫描、错误分级、端点歧义和改版对比。

## 核对 30 条路径

`py -3 -m lceda_diffpair_audit.verify_kvm` 使用 `testdata/kvm-board.json` 的几何数据重新寻路，从归档 CSV 读取端点、网络名和预期值。对照 13 对差分信号，其中两对 USB-C 各有两种插向。逐条检查总长、L1/L3/L4/L6 长度、换层顺序、过孔数及路径唯一性。总长和各层长度的容差为 0.01 mm。失败时命令以非零状态退出。

当前快照预期输出 `PASS 30 paths / 150 lengths / 30 layer sequences / 30 via counts`，最大数值差为 0.000004986 mm。这个数值反映 CSV 的小数舍入和几何计算一致性。用 `--build-demo` 可在验证通过后重建交互页数据。

## 查看自己的路径

在任意 `file` 或 `live` 命令末尾加 `--with-paths --output result`。打开 `docs/index.html`，点击“打开本地报告”，选择 `result.json`。文件在浏览器本地解析。橙点标出当前采样方向上超阈值的位置。切换图层时，其余层变暗，区段保留全部图层下的编号。“定位最大间距”选择当前方向和可见图层内的最大值。图中以圆圈标记相邻走线换层处，过孔总数包含焊盘中心的换层过孔。缺少同层对侧走线时单独提示。

JSON 的 `separationIntervals` 和 `samples` 对应 P → N，`reverseSeparationIntervals` 和 `reverseSamples` 对应 N → P。每个区段的 `peakMm` 和 `nearestMm` 分别给出峰值和对侧最近点坐标。旧版带路径报告可以直接查看 P → N，重新运行原命令可生成双向数据。

用上方阈值案例生成 `result.json` 后，交互页默认显示两个区段。将滑块调至 0.65 mm，区段数应降为零。

## KVM 实板复现

testdata 保存了用户授权公开的 KVM 工程、测量 CSV、叠层复核记录、从活动 EDA 会话导出的选定网络快照，以及对应的 JSON 和 Markdown 报告。

同一命令可在保存的 A 插向快照上重跑：

    py -3 -m lceda_diffpair_audit file --snapshot testdata/kvm-usb-debug-a-snapshot.json --positive-start J6.A6 --positive-end U5.5 --negative-start J6.A7 --negative-end U5.6 --threshold-mm 0.4 --sample-step-mm 0.2

B 插向快照使用 J6.B6、J6.B7，终点仍为 U5.5、U5.6。

| KVM USB 调试端点 | P 长度 | N 长度 | P/N 过孔数 |
|---|---:|---:|---:|
| J6 A6/A7 → U5 5/6 | 15.64171 mm | 15.64218 mm | 4 / 4 |
| J6 B6/B7 → U5 5/6 | 17.07652 mm | 17.03307 mm | 5 / 5 |

两组结果和 testdata/PCB1_差分逐层长度.csv 的焊盘端点测量一致。testdata 下的报告用 0.4 mm 阈值和 0.2 mm 采样步长定位两腿同层的较远区段。

## 在当前 EDA 会话中运行

在嘉立创 EDA 专业版打开目标 PCB 并选中板页，确认文档已加载。运行 lceda-pro doctor 检查连接，再用 lceda-pro session list 获取会话 ID。以下示例指向作者的在线工程。使用自己的工程或副本时，替换 SESSION_ID、工程 UUID、PCB UUID 及四个焊盘名。仅复核 KVM 样例时使用前文离线命令即可。

    py -3 -m lceda_diffpair_audit live --session SESSION_ID --project-uuid 0aec7d5273384d20a14fbbb009d700ca --pcb-uuid 0cce753c1e5d3e52 --positive-start J6.A6 --positive-end U5.5 --negative-start J6.A7 --negative-end U5.6 --threshold-mm 0.4 --sample-step-mm 0.2 --snapshot-output testdata/new-snapshot.json --output new-report

输出路径会生成 JSON 与 Markdown 报告。保存的快照可用于之后复跑，并可用于查看本次选定网络的原始几何输入。

### 从报告定位到 PCB 画布

在上述 `live` 命令末尾加 `--locate`，工具会从两个方向、全部图层中选择最大的超阈值间距。加 `--locate P:1` 或 `--locate N:9` 可指定区段。每次执行都会重新读取 PCB，复查时请使用与报告相同的焊盘、阈值和采样步长。

```powershell
py -3 -m lceda_diffpair_audit live --session SESSION_ID --project-uuid 0aec7d5273384d20a14fbbb009d700ca --pcb-uuid 0cce753c1e5d3e52 --positive-start J6.B6 --positive-end U5.5 --negative-start J6.B7 --negative-end U5.6 --threshold-mm 0.4 --sample-step-mm 0.2 --locate N:9
```

在 KVM 的 B 插向，预期终端返回 `EDA marker N:9 on Inner2 at (11.8564, 59.0634) mm, gap 2.3916 mm`。工具核验活动标签页和两端的同层走线，选中测量层，将画布居中缩放，用大圈、小圈及连线标出这对坐标。请在可见的 PCB 标签页查看临时标记。区段编号无效或编辑器拒绝标记时，命令返回退出码 2。

## 几何范围

当前实现处理端点相连的直线走线、普通贯通孔、单层焊盘和具有唯一中心接点的金属化通孔焊盘。按同网顶点建图，坐标键分辨率 0.0001 mm。过孔在每层选取 0.005 mm 范围内最近的接点。默认焊盘连接容差从 5 mm 收紧至 0.005 mm，旧数据若有较大的焊盘内引线偏移，可在核对后用 `--maximum-pad-distance-mm` 显式设置。连接偏移纳入平面长度。走线中途交叉、覆铜连通和焊盘轮廓接触需回到 EDA 核对。

弧形走线、盲孔、微孔及无法唯一判定的多层焊盘会给出诊断。工具分别沿 P、N 线按指定最大步长采样，计算采样点到对侧同层走线中心线的最近距离。在同一层上，将连续严格大于阈值的点归为一段。短于采样步长的峰值可能漏检。阻抗、传播延迟、封装内部电气路径、回流和眼图需要独立评估。

## 作品材料

参赛项目是赛期开发的只读复核 CLI。既有六层 KVM 板用于验证。演示中的命令、报告与异常处理可按[验收表](./docs/验收表.md)逐项复查。

源码采用 MIT 许可证。testdata 中由用户提供的工程和测量资料归原作者所有，不属于工具源码的 MIT 授权范围。

## 开发记录

2026-12-24 开始项目。使用者提供并授权公开 KVM 工程及历史测量基线；Codex 协助实现 CLI 桥接、路径分析、测试和验证文档。公开仓库于立项当日建立，从首次公开提交起保留真实的逐次开发记录。

2026-12-25 在嘉立创 EDA 专业版 4.1.128 的在线 PCB1 复测两种插向，将四条路径与 CSV 基线逐项核对，制作演示回放。
