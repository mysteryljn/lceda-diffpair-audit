# 嘉立创 EDA 差分布线复核工具

#嘉立创EDA AI生态热身赛

公开代码仓库：https://github.com/mysteryljn/lceda-diffpair-audit

这个项目面向工具生态赛道，提供一个只读命令行工具。它从指定的嘉立创 EDA 专业版会话读取 PCB，追踪明确指定的差分焊盘端点，报告逐层平面中心线长度、过孔数、铜层顺序，以及超过用户指定距离阈值的几何区段。

## 安装

需要 Python 3.6 或更新版本，不依赖第三方 Python 包。Windows 安装 Python 后，在 PowerShell 用 `py -3 --version` 检查版本；macOS 或 Linux 用 `python3 --version`。在仓库根目录运行以下命令即可直接使用源码。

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

在终端里用 lceda-pro session list 获取当前客户端会话 ID，指定工程、板和四个端点。工具在 EDA 内再次检查在线状态与 UUID。

    py -3 -m lceda_diffpair_audit live --session SESSION_ID --project-uuid 0aec7d5273384d20a14fbbb009d700ca --pcb-uuid 0cce753c1e5d3e52 --positive-start J6.A6 --positive-end U5.5 --negative-start J6.A7 --negative-end U5.6 --threshold-mm 0.4 --sample-step-mm 0.2 --snapshot-output testdata/new-snapshot.json --output new-report

输出路径会生成 JSON 与 Markdown 报告。保存的快照可用于之后复跑，并可用于查看本次选定网络的原始几何输入。

## 几何范围

当前实现处理直线走线与正常贯通孔，读取弧形走线或盲孔、微孔时返回明确诊断。局部间隔筛查按可调采样步长，对实际铜线中心线作几何测量。报告包含路径歧义检测和断路检查。阻抗、传播延迟、封装内部电气路径、回流和眼图需要独立评估。

## 作品材料

项目目标和验收标准见 docs/验收表.md。KVM 示例用于验证新开发的工具，不把既有 PCB 作为新作品申报。工具生态赛道的项目演示视频可按 docs/演示录制提纲.md 展示完整演示脚本、KVM A/B 插向测量和断路诊断。京东 E 卡分享活动是另一项社媒要求，其 AI 绘制电路视频要求见 docs/京东E卡视频整改.md。

源码采用 MIT 许可证。testdata 中由用户提供的工程和测量资料归原作者所有，不属于工具源码的 MIT 授权范围。

## 开发记录

2026-12-24 开始项目。使用者提供并授权公开 KVM 工程及历史测量基线；Codex 协助实现 CLI 桥接、路径分析、测试和验证文档。公开仓库于立项当日建立，从首次公开提交起保留真实的逐次开发记录。演示视频仍需由参赛者录制真实操作过程。
