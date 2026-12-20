# data/ 数据说明

完整的采集方法（复制按键流程、批次、录屏 OCR 流水线、已知误读）见仓库根目录 [README.md](../README.md#数据是怎么收集的)。

## 文件

| 文件 | 内容 |
|---|---|
| `ground_truth.txt` | 147 个复制按键真值（主证据，2026-08-12 至 08-16） |
| `samples.txt` | 1054 个录屏 OCR 样本（辅助证据，不用于主统计） |
| `ground_truth_stats.json` | 真值权威统计（`analyze_ground_truth.py` 生成，论文引用数字以此为准） |
| `predictions.json` | 各显示假设的模拟预测（`simulate.py` 生成） |
| `ocr_audit.txt` | OCR 逐帧审计表 |
| `samples_ocr_pass1.txt` | 早期一遍 OCR 输出存档 |

## 格式约定

- 每行一个数值；以 `#` 开头的行是注释，空行忽略
- 允许科学计数法（如 `0.123e-5`）
- 数值保留计算器/OCR 输出的原始字符串，不补零、不四舍五入

## 分析命令

```bash
python3 scripts/analyze_ground_truth.py            # 权威统计 → ground_truth_stats.json
python3 scripts/analyze_samples.py                 # 分析 data/samples.txt（辅助）
python3 scripts/analyze_samples.py 其他文件.txt    # 分析其他样本文件
```
