# 嘉立创 EDA 差分布线复核工具

#嘉立创EDA AI生态热身赛

公开代码仓库：https://github.com/mysteryljn/lceda-diffpair-audit

这个项目面向工具生态赛道，提供一个只读命令行工具。它从指定的嘉立创 EDA 专业版会话读取 PCB，追踪明确指定的差分焊盘端点，报告逐层平面中心线长度、过孔数、铜层顺序，以及超过用户指定距离阈值的几何区段。

## 复核一次 USB-C 正反插布线

评审或试用时，可以先用仓库内的六层 KVM 快照完成复核。快照里的两种插向共用 DBG_DP、DBG_DM 两个网名，起点分别是 J6.A6/A7 和 J6.B6/B7，终点都在 U5.5/6。

[观看 93 秒演示](./docs/demo.mp4) · [目标验收表](./docs/验收表.md) · [原始测量基线](./testdata/PCB1_差分逐层长度.csv)

下载并解压仓库，在有 `README.md` 的目录打开 PowerShell。用 `py -3 --version` 确认 Python 版本为 3.6 或更高。离线复核只用 Python 标准库。macOS 和 Linux 可将下方各案例中的 `py -3` 换成 `python3`，逐条执行。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run-demo.ps1
py -3 -m unittest discover -s tests -v
```

1. **找出多走的那一层。** 比较末尾两个 KVM 报告，按图层名对齐。B 插向的 P、N 在 Inner2 分别多走约 1.435 mm、1.391 mm，顶层和 Inner3 各自的长度与 A 插向相同，每腿多经过一个贯通孔。按焊盘核对结果见下方表格。
2. **改变筛查条件。** 将下方 `threshold-gap.json` 命令的 `--threshold-mm` 从 `0.25` 改成 `0.65` 再运行一次。样例中心线相距 0.60 mm，原先各有一段的顶层和底层都会清空提示。
3. **检查断路。** 单独运行下方 `broken-via.json` 命令，再用 `$LASTEXITCODE` 查看退出码。预期为 2，错误信息指出 USB_P 和目标层 2。完整脚本核对这个预期错误后继续执行，最后显示 `All demonstration cases completed.`。

视频按实测 CLI 命令、输出和快照坐标制作。00:08 展示在线读取，00:20 对比两种插向，00:38 查看分层长度，00:48 调整阈值，01:05 查看断路，01:14 核对自动测试。视频中的会话 ID 为占位符。在线操作时请使用当前客户端返回的值。

如遇结果差异，可在 [GitHub Issues](https://github.com/mysteryljn/lceda-diffpair-audit/issues) 附上系统、Python 版本、命令、预期与实际结果。在线复核请补充 EDA 版本，涉及私有工程时可提供脱敏后的最小样例。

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

## 工程接入

工具通过大陆版 lceda-pro CLI 连接正在运行的客户端。每次读取都核对在线状态、工程 UUID 和 PCB UUID。调用范围只包括查询图元，不写入或保存设计。

代码已通过真实云端 KVM PCB 测试。验证目标为 Personal 工作区的 KVM_IPKVM_Pro 工程，工程 UUID 为 0aec7d5273384d20a14fbbb009d700ca，板 UUID 为 0cce753c1e5d3e52。

## 运行测试

只需 Python 3.6 或更新版本和标准库。

    py -3 -m unittest discover -s tests -v

九项测试覆盖两层换层和过孔计数、等长及不同长度的旁路、断路检测、阈值变化、真实 KVM A/B 插向的测量回归。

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

## 几何范围

当前实现处理直线走线与正常贯通孔，读取弧形走线或盲孔、微孔时返回明确诊断。局部间隔筛查按可调采样步长，对实际铜线中心线作几何测量。报告包含路径歧义检测和断路检查。阻抗、传播延迟、封装内部电气路径、回流和眼图需要独立评估。

## 作品材料

参赛项目是赛期开发的只读复核 CLI。既有六层 KVM 板用于验证。演示中的命令、报告与异常处理可按[验收表](./docs/验收表.md)逐项复查。

源码采用 MIT 许可证。testdata 中由用户提供的工程和测量资料归原作者所有，不属于工具源码的 MIT 授权范围。

## 开发记录

2026-12-24 开始项目。使用者提供并授权公开 KVM 工程及历史测量基线；Codex 协助实现 CLI 桥接、路径分析、测试和验证文档。公开仓库于立项当日建立，从首次公开提交起保留真实的逐次开发记录。

2026-12-25 在嘉立创 EDA 专业版 4.1.128 的在线 PCB1 复测两种插向，将四条路径与 CSV 基线逐项核对，制作演示回放。
