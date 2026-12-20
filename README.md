# iOS 计算器 RAND() 末位偏置研究：数据与脚本

配套论文：《末位 1 与 9 的失踪：iOS 计算器 RAND() 显示层的隐藏规则》（见 `paper/` 下的 PDF 与 LaTeX 源）。

一句话结论：iOS 18 计算器（科学模式）的 `rand()` 声称返回 `[0, 1)` 上的均匀浮点数，但它显示到屏幕上的十进制串里，末位数字 1 和 9 被强烈抑制（147 个复制按键真值中合计仅占 10.2%，均匀假设应为 22.2%，`p = 0.0005`），且末位 0 从未出现。偏置来自显示层的回退规则（模型 J），而非随机数本身。

## 仓库结构

- `data/` —— 样本数据、统计结果、OCR 审计记录
- `scripts/` —— 采集、模拟、统计、绘图脚本
- `paper/` —— 论文 LaTeX 源、图 1（矢量 PDF/SVG）、编译好的 PDF
- `notes/` —— 研究过程笔记（历史记录，含已过时的早期数字；论文数字以 `data/ground_truth_stats.json` 与 `paper/` 中的 tex 为准）
- `article/` —— 期刊 LaTeX 模板

## 数据是怎么收集的

本研究有两套样本，口径和用途不同：**复制按键真值**是主证据，**录屏 OCR** 是辅助证据。

### 1. 复制按键真值（主证据）—— `data/ground_truth.txt`，n = 147

- **设备**：iPhone 13，iOS 18 计算器 App 的「科学模式」。
- **操作**：每次点击一次 `rand()`，用计算器界面的**复制按键**把屏幕上显示的数字**原样**复制下来——保留计算器显示的原始位数，不四舍五入、不补零、不改写成别位小数。
- **从手抄到复制按键**：作者起初手抄了一两个显示值，发现太慢，随即改用复制按键；那一两个手抄值从未纳入项目，已作废。全部 147 个样本均为复制按键记录。
- **时间与批次**：2026-08-12 至 2026-08-16，共分三批完成：第一批 74 个，之后两批追加 75 个；剔除 2 个重复粘贴（`0.90539557`、`0.12793249`）后，合计 **147** 个独立样本。
- **为什么用复制按键**：录屏 OCR 在数字右缘存在系统性误读（见下）；复制按键直接保存屏幕显示字符串，既没有 OCR 误差，也没有手抄转录误差，是干净的主证据；论文全部主统计（P(1|9)、分层位数分析等）都只用这 147 个样本。
- **格式**：每行一个数值；以 `#` 开头的行是注释；空行忽略。

### 2. 录屏 OCR（辅助证据）—— `data/samples.txt`，n = 1054

用 iPhone 自带录屏记录连续快速点击 `rand()` 的过程，再用脚本自动转成文本。两段录屏的统计：

| 录屏 | 分辨率 | 帧率 / 时长 | 识别段数 → 有效样本 |
|---|---|---|---|
| `ScreenRecording_08-06-2026 22-58-25_1.mov` | 888×176 | 60 fps VFR，61 s | 364 段 → 355 个 |
| `ScreenRecording_08-12-2026 00-59-53_1.mov` | 872×178 | 2 min 04 s | 722 段 → 699 个 |
| 合计 | | | **1054 个** |

> 原始 `.mov` 文件体积较大，未纳入版本库（`.gitignore` 忽略 `data/*.mov`）。

**流水线（`scripts/video_to_samples.py`）**：

1. **找静止段**：对视频逐帧做感知哈希（裁剪显示区 → 32×16 灰度 → 平均哈希），像素不变的连续段就是一个数字的停留期；每个数字屏幕上约停 0.17 s，所以一段视频只需识别「数字个数」那么多次，而不是逐帧 OCR。
2. **VFR 对齐**：录屏是可变帧率，用 `ffmpeg -fps_mode passthrough` 保留真实帧，避免默认补帧造成哈希序号与抽帧序号错位。
3. **抽代表帧**：每段抽 1 帧，抽帧后再做一次连续去重。
4. **定位与 padding**：数字右对齐，自动定位的 bbox 容易切掉前导 0（Vision 会把它读成 `)`），因此显示区外扩 15% padding。
5. **OCR**：macOS Vision 框架识别数字。
6. **校验入库**：长度 / 取值范围过滤 + 连续去重 → `data/samples.txt`；逐帧的识别记录写入 `data/ocr_audit.txt`。

**校准与已知缺陷**：

- 合成视频（Arial Bold 数字）校准：逐位 100% 正确。
- 真实计算器字体下，OCR 会把数字最右缘的末位**确定性读错**（1/8/9 类字形被读成 4/6 等）；同一帧放大 2×/3× 重新识别，读数也不变——属于系统性误读，不是随机噪声。
- 因此 OCR 样本只作辅助证据（例如佐证「末位 0 从未出现」），**不用于论文主统计**；用它算出的末位分布会被读错稀释。

**自行重跑采集（可选）**：

```bash
# 一次性依赖：ffmpeg + Pillow + PyObjC Vision
brew install ffmpeg
python3 -m pip install --user pillow pyobjc-framework-Vision

# 录屏 → 样本（默认静止段模式；--region 可手动指定显示区 x,y,w,h）
python3 scripts/video_to_samples.py 录屏.mov
python3 scripts/video_to_samples.py 录屏.mov --region 160,420,900,180 --verbose
```

## 数据文件一览

| 文件 | 内容 |
|---|---|
| `data/ground_truth.txt` | 147 个复制按键真值（主证据） |
| `data/samples.txt` | 1054 个录屏 OCR 样本（辅助证据） |
| `data/ground_truth_stats.json` | 真值权威统计（Wilson 95% CI、z 检验、分层结果）；论文引用数字以此为准 |
| `data/predictions.json` | 各显示假设的模拟预测（由 `scripts/simulate.py` 生成） |
| `data/ocr_audit.txt` | OCR 逐帧审计表（帧文件 → 读数） |
| `data/samples_ocr_pass1.txt` | 早期一遍 OCR 输出存档 |

## 复现分析

```bash
python3 scripts/analyze_ground_truth.py   # 真值统计 → data/ground_truth_stats.json
python3 scripts/analyze_samples.py        # OCR 样本三统计量（辅助）
python3 scripts/simulate.py               # 各显示假设预测 → data/predictions.json
python3 scripts/simulate_modelJ.py        # 模型 J 模拟（80 万样本）
MPLCONFIGDIR=/tmp/mpl python3 scripts/make_fig1.py   # 图 1 → paper/fig1.pdf、fig1.svg（需 matplotlib）
```

编译论文（XeLaTeX，跑 2–3 遍；字体设置见 tex 导言区，代码框使用 TeX Live 自带的 JetBrains Mono）：

```bash
cd paper
xelatex '末位 1 与 9 的失踪：iOS 计算器 RAND() 显示层的隐藏规则.tex'
```
