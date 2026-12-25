# KVM 验证资料

2026 年 12 月 25 日在大陆版嘉立创 EDA 专业版 4.1.128 中，通过只读桥接逐组核对在线工程与 PCB UUID，读取 HDMI、USB、以太网、CSI 共 15 组端点。按焊盘标签、走线 ID 和过孔 ID 合并去重，生成 kvm-board.json，含 56 个端点、779 段直线和 74 个普通过孔。每次读取的同名记录均比对一致。J3 的金属化通孔端点由 EDA 的孔和金属化属性确认。

归档 CSV 独立保存 2026 年 12 月 24 日的端点测量。用 `py -3 -m lceda_diffpair_audit.verify_kvm` 对照网络、长度、层序和过孔数。CSV 中的候选叠层与参考平面列保留作背景资料。

本目录内的工程、PCB 复核记录和差分端点测量由 KVM 工程作者提供，作者授权将其公开用于赛事作品验证。源工程和测量资料的权利属于原作者。仓库根目录的 MIT 许可证适用于工具源码，不适用于这些工程资料或嘉立创 EDA 元件库内容。

kvm-usb-debug-a-snapshot.json 和 kvm-usb-debug-b-snapshot.json 是通过只读 CLI 从 Personal 云端工程 KVM_IPKVM_Pro 的 PCB1 读取的 USB_DBG 选定网络数据。kvm-usb-debug-a.json 与 kvm-usb-debug-b.json 为可复查的分析输出。
