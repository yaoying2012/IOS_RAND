#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模型 J 模拟：iOS 计算器显示层「8 位有效数字 + 末位 1/9 回退」机制
================================================================
显示规则（笔记 §6.5/6.6 定案）：
  显示 = %.8g（8 位有效数字，四舍五入，抹尾零）
  若该串末位是 1 → 必改显 %.7g
  若该串末位是 9 → 以 p9 概率改显 %.7g（p9 = 0.8，模型 J）
样本生成：Swift 风格 53 位均匀网格 m / 2^53（[0,1)）。

输出论文表格「回退模型」列的预测统计：
  - 整体 P(1|9)、奇数占比、P(0)
  - 8位小数子集 / 7位小数子集的 P(1|9)、奇数占比、P(1)、P(9)
    （位数按显示串的小数点后位数计，与 ground truth 口径一致）
用法: /opt/homebrew/bin/python3.10 scripts/simulate_modelJ.py
"""
import random
from collections import Counter


def make_double(m: int, bits: int):
    return m / (1 << bits)


def sig_strip(x, sig: int):
    """保留 sig 位有效数字（等价于 C printf / Swift String(format:) 的 %.{sig}g）。"""
    if x == 0:
        return "0"
    return format(x, f".{sig}g")


def display_modelJ(x, p9=0.8, rng=None):
    """模型 J：%.8g 为主，末位 1 必回退，末位 9 概率回退。"""
    s = sig_strip(x, 8)
    t = s.lstrip("-")
    for sep in ("e", "E"):
        if sep in t:
            t = t.split(sep)[0]
    t = t.rstrip(".")
    if t and t[-1] == "1":
        s = sig_strip(x, 7)
    elif t and t[-1] == "9" and (rng is None or rng.random() < p9):
        s = sig_strip(x, 7)
    return s


def last_digit(s: str) -> int:
    t = s.lstrip("-")
    for sep in ("e", "E"):
        if sep in t:
            t = t.split(sep)[0]
    t = t.rstrip(".")
    return int(t[-1])


def decimals(s: str) -> int:
    return len(s.split(".")[1]) if "." in s else 0


def stats(counter, total):
    odd = sum(c for d, c in counter.items() if d % 2)
    return {
        "n": total,
        "odd_ratio": odd / total,
        "p0": counter.get(0, 0) / total,
        "p1": counter.get(1, 0) / total,
        "p9": counter.get(9, 0) / total,
        "p19": (counter.get(1, 0) + counter.get(9, 0)) / total,
    }


def main():
    rng = random.Random(20260816)
    random.seed(20260816)
    N = 800_000
    bits = 53

    allc = Counter()          # 全部
    c8 = Counter()            # 8位小数
    c7 = Counter()            # 7位小数
    for _ in range(N):
        x = make_double(rng.getrandbits(bits), bits)
        s = display_modelJ(x, p9=0.8, rng=rng)
        d = last_digit(s)
        allc[d] += 1
        nd = decimals(s)
        if nd == 8:
            c8[d] += 1
        elif nd == 7:
            c7[d] += 1

    print("=" * 72)
    print(f"模型 J 模拟（N={N}, 53位网格, 末位1必回退, 末位9以80%回退）")
    print("=" * 72)
    for name, c in (("整体", allc), ("8位小数", c8), ("7位小数", c7)):
        s = stats(c, sum(c.values()))
        print(f"\n[{name}] n={s['n']}")
        print(f"  奇数占比 = {s['odd_ratio']:.4f}")
        print(f"  P(末位0) = {s['p0']:.4f}")
        print(f"  P(1)     = {s['p1']:.4f}   P(9) = {s['p9']:.4f}")
        print(f"  P(1|9)   = {s['p19']:.4f}")
        dist = " ".join(f"{d}:{c.get(d,0)}" for d in range(10))
        print(f"  末位计数: {dist}")


if __name__ == "__main__":
    main()