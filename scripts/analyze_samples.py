#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
真实样本分析器
==============
读取 data/samples.txt（每行一个 rand() 输出，允许空行/注释行，注释以 # 开头），
计算三个判别统计量，并与 data/predictions.json 里各显示假设的预测值对比：

  1) 奇数占比 odd_ratio          （50% vs 53.8% vs 55.6% 判显示方式）
  2) 末位 0 出现率 p0            （应恒为 0，若 >0 说明显示会保留尾零）
  3) 末位 1 或 9 出现率 p1p9      （最短表示 ~17%，固定位数 ~22%，最强判别器）

用法：python3 scripts/analyze_samples.py [样本文件路径]
"""
import json
import math
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SAMPLES = os.path.join(ROOT, "data", "samples.txt")
PRED_FILE = os.path.join(ROOT, "data", "predictions.json")

Z95 = 1.96


def parse_samples(path):
    vals = []
    skipped = []
    with open(path) as f:
        for lineno, line in enumerate(f, 1):
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            for junk in ("=", "rand()", "rand(", ")"):
                s = s.replace(junk, "")
            s = s.strip()
            try:
                float(s)
                vals.append(s)
            except ValueError:
                skipped.append((lineno, line.strip()))
    return vals, skipped


def last_digit(s: str) -> int:
    t = s.lstrip("-")
    for sep in ("e", "E"):
        if sep in t:
            t = t.split(sep)[0]
    t = t.rstrip(".")
    return int(t[-1])


def wilson_ci(k, n):
    """Wilson 区间，二项比例的 95% CI。"""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + Z95 * Z95 / n
    centre = (p + Z95 * Z95 / (2 * n)) / denom
    margin = Z95 * math.sqrt(p * (1 - p) / n + Z95 * Z95 / (4 * n * n)) / denom
    return (centre - margin, centre + margin)


def prop_ztest(k, n, p0):
    """单比例 z 检验：观测比例 vs 假设比例 p0。返回 z 和双侧 p。"""
    p_hat = k / n
    se = math.sqrt(p0 * (1 - p0) / n)
    z = (p_hat - p0) / se
    p = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
    return z, p


def main():
    samples_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SAMPLES
    if not os.path.exists(samples_path):
        print(f"找不到样本文件：{samples_path}")
        print("请先收集 rand() 输出，每行一个，保存到该文件。")
        sys.exit(1)

    vals, skipped = parse_samples(samples_path)
    if not vals:
        print("样本为空。")
        sys.exit(1)

    with open(PRED_FILE) as f:
        pred = json.load(f)

    counts = Counter(last_digit(v) for v in vals)
    n = sum(counts.values())
    n_odd = sum(c for d, c in counts.items() if d % 2)
    n_even = n - n_odd
    n_0 = counts.get(0, 0)
    n_1or9 = counts.get(1, 0) + counts.get(9, 0)

    print("=" * 78)
    print(f"样本数 {n}（跳过 {len(skipped)} 行无法解析）")
    print("=" * 78)
    print(f"末位计数：{' '.join(f'{d}:{counts.get(d,0)}' for d in range(10))}")

    # --- 统计量 1：奇数占比 ---
    odd_hat = n_odd / n
    lo, hi = wilson_ci(n_odd, n)
    print(f"\n[1] 奇数末位占比 = {odd_hat:.4%}  (95% CI {lo:.4%} ~ {hi:.4%})")
    z0, p0_ = prop_ztest(n_odd, n, 0.5)
    print(f"    对 50% 的 z 检验：z={z0:+.2f}, p={p0_:.3g}")
    if p0_ < 0.05:
        print("    -> 显著偏离 50%，末位奇偶偏置成立 ✓")

    # --- 统计量 2：末位 0 ---
    print(f"\n[2] 末位为 0 的样本数 = {n_0}  (占比 {n_0 / n:.4%})")
    if n_0 == 0:
        print("    -> 0 从未出现：显示层会抹尾零（二进制浮点的十进制必带尾零）✓")
    else:
        print("    -> 出现 0：显示可能保留尾零或固定宽度，排除'抹尾零'类假设")

    # --- 统计量 3：1 或 9 ---
    p19_hat = n_1or9 / n
    lo19, hi19 = wilson_ci(n_1or9, n)
    print(f"\n[3] 末位为 1 或 9 的占比 = {p19_hat:.4%}  (95% CI {lo19:.4%} ~ {hi19:.4%})")

    # --- 与各假设对比 ---
    print(f"\n[4] 假设画像对比（✓ = 该统计量落在假设预测值的 95% 判别范围内）")
    print(f"    {'假设':<14} {'预测奇数占比':>10} {'预测P(0)':>8} {'预测P(1|9)':>10}  奇数占比✓ P(1|9)✓")
    print(f"    {'-' * 76}")
    matches = []
    for hid, p in pred.items():
        # 判断观测 CI 是否包含预测值
        odd_in = lo <= p["odd_ratio"] <= hi
        p19_in = lo19 <= p["p1p9"] <= hi19
        # 末位 0：若假设预测 p0=0 则要求观测也为 0
        if p["p0"] == 0:
            zero_ok = (n_0 == 0)
        else:
            zero_ok = (n_0 / n >= 0.01)  # 假设预测有 0 时，要求观测也有可观 0
        mark = "✓" if (odd_in and p19_in and zero_ok) else ""
        matches.append((hid, odd_in, p19_in, zero_ok))
        print(f"    {hid:<14} {p['odd_ratio']:>10.4%} {p['p0']:>8.4%} {p['p1p9']:>10.4%}"
              f"   {('✓' if odd_in else '·')}    {('✓' if p19_in else '·')}    {mark}")

    ok = [m for m in matches if m[1] and m[2] and m[3]]
    if ok:
        print(f"\n    一致假设：{', '.join(h for h, *_ in ok)}")
    else:
        print("\n    无假设完全一致——可能是新显示机制，或样本不足/粘贴有误。")

    # 建议
    need1 = math.ceil((Z95 ** 2 * 0.5 * 0.5) / (0.038 ** 2))
    need2 = math.ceil((Z95 ** 2 * 0.547 * 0.453) / (0.018 ** 2))
    print(f"\n    判别所需的样本量参考：{need1} 个可区分 50% vs 53.8%；{need2} 个可区分 53.8% vs 55.6%。")


if __name__ == "__main__":
    main()
