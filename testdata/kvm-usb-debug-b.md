# 差分布线复核

| 腿 | 网络 | 端点 | 平面长度 | 过孔数 | 层序 |
|---|---|---|---:|---:|---|
| P | DBG_DP | J6.B6 → U5.5 | 17.0765 mm | 5 | Top Layer → Inner2 → Inner3 → Top Layer → Inner2 → Top Layer |
| N | DBG_DM | J6.B7 → U5.6 | 17.0331 mm | 5 | Top Layer → Inner2 → Inner3 → Top Layer → Inner2 → Top Layer |

P/N 平面长度差为 0.04345 mm。

## 分层长度

| P 层 | 长度 (mm) |
|---|---:|
| Inner2 | 11.3208 |
| Inner3 | 3.4571 |
| Top Layer | 2.2987 |

| N 层 | 长度 (mm) |
|---|---:|
| Inner2 | 11.2769 |
| Inner3 | 3.4575 |
| Top Layer | 2.2987 |

## 局部几何筛查

沿 P 线采样，计算距同层 N 线的最近距离。阈值为 0.400 mm。采样步长为 0.200 mm。

| 图层 | P 腿起点 (mm) | P 腿终点 (mm) | 最大间距 (mm) | 采样点 |
|---|---|---|---:|---:|
| Inner2 | (9.571, 65.184) | (9.695, 65.370) | 0.504 | 3 |
| Inner2 | (9.945, 65.620) | (10.569, 65.251) | 0.455 | 6 |
| Inner3 | (10.512, 63.720) | (8.750, 63.249) | 1.900 | 13 |
| Top Layer | (8.750, 63.249) | (8.750, 60.950) | 1.900 | 13 |
| Inner2 | (8.750, 60.950) | (10.435, 61.455) | 1.900 | 12 |
| Inner2 | (11.605, 61.455) | (12.580, 61.455) | 0.768 | 6 |
| Inner2 | (16.438, 63.325) | (17.465, 62.873) | 1.270 | 9 |

## 说明

- Lengths are routed centerline distances in the board plane.
- The geometry threshold is a review aid, not an impedance or eye-diagram result.
- Pad-internal copper and via-barrel propagation delay are outside this measurement.

工程 0aec7d5273384d20a14fbbb009d700ca · PCB 0cce753c1e5d3e52
