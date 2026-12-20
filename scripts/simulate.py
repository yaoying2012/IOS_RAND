#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
显示假设的末位分布预测器
========================
对"均匀二进制浮点 + 各种显示算法"的每种组合，模拟末位数字分布与奇数占比，
输出到 data/predictions.json 供样本分析脚本对比。

假设枚举（display_id -> 描述）：
  shortest           最短往返表示（Python repr，同 Ryū 类算法）
  sig9_strip         9 位有效数字，四舍五入，抹尾零（g 格式）      -> 5/9
  sig10_strip        10 位有效数字，四舍五入，抹尾零
  sig16_strip        16 位有效数字，四舍五入，抹尾零
  sig9_keep          9 位有效数字，四舍五入，保留尾零（固定宽度）   -> 1/2
  dec10_keep         固定 10 位小数，保留尾零（%0.10f）             -> 1/2
  sig9_trunc_strip   9 位有效数字，向下截断，抹尾零
  参考零假设 uniform0-9  末位在 {0..9} 上完全均匀 -> 1/2
"""
import json
import os
import random
from collections import Counter

import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sig_strip(x, sig: int, rounding="nearest") -> str:
    """保留 sig 位有效数字并抹尾零。rounding: nearest | trunc。"""
    if x == 0:
        return "0"
    if rounding == "nearest":
        return format(x, f".{sig - 1}g")
    # 向下截断：先放大取整再放回
    import math
    if x >= 1:
        exp = len(str(int(x)))
    else:
        exp = -math.floor(math.log10(x))
    scaled = math.floor(x * 10 ** (sig - exp))
    val = scaled * 10 ** (exp - sig)
    return format(val, ".15f").rstrip("0").rstrip(".")


def sig_keep(x, sig: int) -> str:
    """保留 sig 位有效数字，但保留尾零（模拟固定宽度显示）。"""
    if x == 0:
        return "0"
    return format(x, f".{sig - 1}e").replace("e", "e")  # 防御


def dec_keep(x, dec: int) -> str:
    """固定 dec 位小数，保留尾零。"""
    return format(x, f".{dec}f")


def last_digit(s: str) -> int:
    t = s.lstrip("-")
    for sep in ("e", "E"):
        if sep in t:
            t = t.split(sep)[0]
    t = t.rstrip(".")
    return int(t[-1])


def make_double(m: int, bits: int) -> float:
    return m / (1 << bits)


def simulate(samples: int, bits: int, disp) -> Counter:
    c = Counter()
    for _ in range(samples):
        m = random.getrandbits(bits)
        c[last_digit(disp(make_double(m, bits)))] += 1
    return c


HYPOTHESES = {
    "shortest": lambda x: repr(x),
    "sig9_strip": lambda x: sig_strip(x, 9),
    "sig10_strip": lambda x: sig_strip(x, 10),
    "sig16_strip": lambda x: sig_strip(x, 16),
    "sig9_keep": lambda x: sig_keep(x, 9),
    "dec10_keep": lambda x: dec_keep(x, 10),
    "sig9_trunc_strip": lambda x: sig_strip(x, 9, rounding="trunc"),
}

# 参考：末位在 0..9 完全均匀（零假设）
UNIFORM_0_9 = {d: 1 / 10 for d in range(10)}


def main():
    random.seed(20260806)
    N = 2_000_000
    bits = 53

    pred = {}
    for hid, disp in HYPOTHESES.items():
        c = simulate(N, bits, disp)
        total = sum(c.values())
        dist = {d: c.get(d, 0) / total for d in range(10)}
        odd = sum(dist[d] for d in range(10) if d % 2)
        p1p9 = dist[1] + dist[9]
        pred[hid] = {
            "description": None,
            "odd_ratio": odd,
            "even_ratio": 1 - odd,
            "p0": dist[0],
            "p1p9": p1p9,
            "digit_dist": dist,
            "digits_used": sorted(d for d in range(10) if dist.get(d, 0) > 0),
        }

    descriptions = {
        "shortest": "最短往返表示（repr/Ryū）",
        "sig9_strip": "9位有效数字·四舍五入·抹尾零",
        "sig10_strip": "10位有效数字·四舍五入·抹尾零",
        "sig16_strip": "16位有效数字·四舍五入·抹尾零",
        "sig9_keep": "9位有效数字·保留尾零（固定宽度）",
        "dec10_keep": "固定10位小数·保留尾零",
        "sig9_trunc_strip": "9位有效数字·向下截断·抹尾零",
    }
    for hid in pred:
        pred[hid]["description"] = descriptions[hid]
    pred["uniform_0_9"] = {
        "description": "零假设：末位0-9完全均匀",
        "odd_ratio": 0.5,
        "even_ratio": 0.5,
        "p0": 0.1,
        "p1p9": 0.2,
        "digit_dist": UNIFORM_0_9,
        "digits_used": list(range(10)),
    }

    out = os.path.join(ROOT, "data", "predictions.json")
    with open(out, "w") as f:
        json.dump(pred, f, ensure_ascii=False, indent=2)

    print(f"{'假设':<14} {'奇数占比':>10} {'P(末位0)':>10} {'P(1或9)':>10}  分布（0-9）")
    print("-" * 90)
    for hid, p in pred.items():
        dist = " ".join(f"{d}:{p['digit_dist'][d]:.3f}" for d in range(10))
        print(f"{hid:<14} {p['odd_ratio']:>9.4%} {p['p0']:>10.4%} {p['p1p9']:>10.4%}  {dist}")

    print(f"\n预测已写入 {out}")


if __name__ == "__main__":
    main()
