#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ground_truth.txt 权威统计（论文引用数字以此为准）
==================================================
口径约定：位数 = 显示字符串的小数点后位数（与笔记 8 位/7 位一致）。
输出：终端报告 + data/ground_truth_stats.json

用法: python3 scripts/analyze_ground_truth.py
"""
import json
import math
import os
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GT = os.path.join(ROOT, "data", "ground_truth.txt")
OUT = os.path.join(ROOT, "data", "ground_truth_stats.json")
Z = 1.959963984540054  # z(0.975)


def parse(path):
    vals = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            vals.append(s)
    return vals


def last_digit(s):
    t = s.lstrip("-")
    if "e" in t.lower():
        t = t.lower().split("e")[0]
    t = t.rstrip(".")
    return int(t[-1])


def decimals(s):
    """小数点后位数（显示字符串长度口径）。"""
    return len(s.split(".")[1]) if "." in s else 0


def wilson(k, n, z=Z):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (c - h, c + h)


def ztest(k, n, p0):
    phat = k / n
    z = (phat - p0) / math.sqrt(p0 * (1 - p0) / n)
    p = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
    return z, p


def chi2_uniform(counts, support):
    """counts: Counter; support: 假设均匀支撑集（如 {1..9}）。仅对支撑集内数字检验。"""
    n = sum(counts.get(d, 0) for d in support)
    k = len(support)
    if n == 0 or k < 2:
        return None
    e = n / k
    chi2 = sum((counts.get(d, 0) - e) ** 2 / e for d in support)
    # chi2(k-1) 分布的 p 值（用不完全 gamma，scipy 不可用时自实现）
    df = k - 1
    p = _chi2_sf(chi2, df)
    return {"chi2": chi2, "df": df, "n": n, "p": p}


def _chi2_sf(x, df):
    """P(X > x)，X ~ chi2(df)。用 regularized upper incomplete gamma。"""
    if x <= 0:
        return 1.0
    a = df / 2.0
    # 数值积分 regularized gamma Q(a,x)
    # 用连分数 + 级数（Lentz / 小 x 级数），自包含实现
    return _gammaincc(a, x)


def _gammaincc(a, x):
    """regularized upper incomplete gamma Q(a, x)，精度足够统计检验。"""
    if x < a + 1:
        # 用下不完全 gamma 级数：P(a,x)，Q = 1 - P
        return 1.0 - _gammainc_series(a, x)
    # 连分数 (Numerical Recipes gammq)
    EPS = 3e-14
    FPMIN = 1e-300
    b = x + 1 - a
    c = 1 / FPMIN
    d = 1 / b
    h = d
    for i in range(1, 200):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < FPMIN:
            d = FPMIN
        c = b + an / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1 / d
        delt = d * c
        h *= delt
        if abs(delt - 1) < EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _gammainc_series(a, x):
    ap = a
    summ = 1 / a
    delta = summ
    for _ in range(200):
        ap += 1
        delta *= x / ap
        summ += delta
        if abs(delta) < abs(summ) * 1e-15:
            break
    return summ * math.exp(-x + a * math.log(x) - math.lgamma(a))


def main():
    vals = parse(GT)
    n = len(vals)
    dig = Counter(last_digit(v) for v in vals)
    by_dec = Counter(decimals(v) for v in vals)

    n_odd = sum(c for d, c in dig.items() if d % 2)
    n_19 = dig.get(1, 0) + dig.get(9, 0)
    n_0 = dig.get(0, 0)

    out = {"n": n, "dec_digit_counts": dict(sorted(by_dec.items()))}

    # —— 整体 ——
    odd_ci = wilson(n_odd, n)
    p19_ci = wilson(n_19, n)
    z50, p50 = ztest(n_odd, n, 0.5)
    z22, p22 = ztest(n_19, n, 2 / 9)
    z169, p169 = ztest(n_19, n, 0.169)
    chi2_19 = chi2_uniform(dig, list(range(1, 10)))
    out["overall"] = {
        "n": n,
        "odd": n_odd,
        "odd_ratio": n_odd / n,
        "odd_ci": odd_ci,
        "p0": n_0,
        "p19": n_19,
        "p19_ratio": n_19 / n,
        "p19_ci": p19_ci,
        "z_vs_50": z50, "p_vs_50": p50,
        "z_vs_2over9": z22, "p_vs_2over9": p22,
        "z_vs_169": z169, "p_vs_169": p169,
        "chi2_uniform_1_9": chi2_19,
    }

    # —— 分层：8 位 / 7 位 ——
    strata = {}
    for d_dec in (8, 7):
        g = [v for v in vals if decimals(v) == d_dec]
        gd = Counter(last_digit(v) for v in g)
        gn = len(g)
        g_odd = sum(c for dgt, c in gd.items() if dgt % 2)
        g_1 = gd.get(1, 0)
        g_9 = gd.get(9, 0)
        entry = {
            "n": gn,
            "odd_ratio": g_odd / gn,
            "p1": g_1 / gn, "p9": g_9 / gn,
            "p19": (g_1 + g_9) / gn,
            "p19_ci": wilson(g_1 + g_9, gn),
            "digit_counts": dict(sorted(gd.items())),
        }
        # 8 位：末位 1 为 0 → 二项置信上限（rule of three）
        if g_1 == 0:
            entry["p1_upper95"] = 3 / gn
        # {2..9} 均匀检验（8 位主主张做在 {2,...,9}）
        if gn >= 20:
            entry["chi2_uniform_2_9"] = chi2_uniform(gd, list(range(2, 10)))
            entry["chi2_uniform_2_8"] = chi2_uniform(gd, list(range(2, 9)))
        strata[f"{d_dec}dec"] = entry
    out["strata"] = strata

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    # —— 报告 ——
    fmt = lambda x: f"{x:.4f}"
    o = out["overall"]
    print("=" * 70)
    print(f"ground_truth.txt 权威统计  n={n}")
    print("=" * 70)
    print(f"末位计数: {' '.join(f'{d}:{dig.get(d,0)}' for d in range(10))}")
    print(f"小数位分布: {dict(by_dec)}")
    print(f"\n[整体] n={n}")
    print(f"  奇数占比   = {fmt(o['odd_ratio'])}  (CI {fmt(o['odd_ci'][0])}~{fmt(o['odd_ci'][1])})  "
          f"vs 50%: z={o['z_vs_50']:+.2f} p={o['p_vs_50']:.4f}")
    print(f"  末位 0     = {o['p0']} 次")
    print(f"  P(1|9)     = {fmt(o['p19_ratio'])}  (CI {fmt(o['p19_ci'][0])}~{fmt(o['p19_ci'][1])})  "
          f"vs 22.2%: z={o['z_vs_2over9']:+.2f} p={o['p_vs_2over9']:.6f}  "
          f"vs 16.9%: z={o['z_vs_169']:+.2f} p={o['p_vs_169']:.4f}")
    if chi2_19:
        print(f"  末位均匀(1-9) 检验: chi2={chi2_19['chi2']:.2f} df={chi2_19['df']} p={chi2_19['p']:.4f}")
    for key, st in strata.items():
        print(f"\n[{key}位小数] n={st['n']}")
        print(f"  奇数占比={fmt(st['odd_ratio'])}, P(1)={fmt(st['p1'])}, P(9)={fmt(st['p9'])}, "
              f"P(1|9)={fmt(st['p19'])} (CI {fmt(st['p19_ci'][0])}~{fmt(st['p19_ci'][1])})")
        if "p1_upper95" in st:
            print(f"  末位 1 = 0 次 → 95% 置信上限 {st['p1_upper95']:.4f}")
        for ck in ("chi2_uniform_2_9", "chi2_uniform_2_8"):
            if st.get(ck):
                cc = st[ck]
                print(f"  {ck}: chi2={cc['chi2']:.2f} df={cc['df']} p={cc['p']:.4f}")
    print(f"\nJSON -> {OUT}")


if __name__ == "__main__":
    main()