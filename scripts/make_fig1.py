#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图 1：末位数字分布（复制按键真值 n=147）
====================================
左：全体末位分布柱状图（0 从未出现；1 与 9 明显凹陷），叠加均匀 1-9 期望线。
右：按显示位数分层的 P(1|9) 对比 —— 观测(CI) vs 均匀假设 vs 模型 J 预测。

用法: MPLCONFIGDIR=/tmp/mpl /opt/homebrew/bin/python3.10 scripts/make_fig1.py
输出（全部矢量，符合学术规范；PDF 为 tex 插入用，SVG 为可编辑源）:
  paper/fig1.pdf   矢量 PDF（中文 TrueType 嵌入，tex 插入此文件）
  paper/fig1.svg   矢量 SVG（文本元素，fonttype=none，可编辑）
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GT = os.path.join(ROOT, "data", "ground_truth.txt")
STATS = os.path.join(ROOT, "data", "ground_truth_stats.json")
OUT_PDF = os.path.join(ROOT, "paper", "fig1.pdf")
OUT_SVG = os.path.join(ROOT, "paper", "fig1.svg")

plt.rcParams["font.sans-serif"] = ["Noto Sans SC", "Noto Sans CJK SC", "PingFang SC", "Songti SC", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["font.size"] = 10
plt.rcParams["pdf.fonttype"] = 42      # TrueType 嵌入（矢量文字）
plt.rcParams["svg.fonttype"] = "none"  # SVG 保留文本元素（可编辑）


def parse(path):
    vals = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s and not s.startswith("#"):
                vals.append(s)
    return vals


def main():
    vals = parse(GT)
    n = len(vals)
    last = [int(v.rstrip(".")[-1]) for v in vals]

    with open(STATS, encoding="utf-8") as f:
        st = json.load(f)

    # 图幅按“最终插入宽度”定，而不是随手给一个大画布：
    # tex 里以 width=0.95\textwidth（约 6.84in）插入，画布若宽 9.6in 会被缩到 0.71 倍，
    # 10pt 字号落到纸面只剩约 7.1pt。这里让画布宽≈插入宽，缩放≈1，字号才是真 10pt。
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.0),
                                   gridspec_kw={"width_ratios": [1.25, 1]})

    # ---- 左：全体末位分布 ----
    digits = list(range(0, 10))
    counts = [last.count(d) for d in digits]
    colors = ["#d62728" if d in (1, 9) else "#1f77b4" for d in digits]
    bars = ax1.bar([str(d) for d in digits], counts, color=colors, edgecolor="black",
                   linewidth=0.5, alpha=0.85)
    # 均匀 1-9 期望（无 0）：EV = n/9 ≈ 16.33
    ev = n / 9
    ax1.axhline(ev, color="gray", ls="--", lw=1.2)
    # 虚线含义标注：改窄成两行、右对齐到 2 号柱左缘（x=1.02）。
    # 单行“均匀 1--9 期望 = 16.3”在 7.6in 画布上约 3.6 个类目宽，放左端会压 2、3 号柱，
    # 放右端会压 7 号柱（高 17）——两行“均匀期望 / 16.3”只约 1.1 个类目宽，
    # 且 0、1 号柱在此高度全空白，落位零重叠。“1--9”口径移到图注说明。
    ax1.text(1.02, ev + 0.25, f"均匀期望\n{ev:.1f}", color="gray", fontsize=8,
             va="bottom", ha="right", linespacing=1.2)
    for d, c in zip(digits, counts):
        if c > 0:
            ax1.text(d, c + 0.4, str(c), ha="center", va="bottom", fontsize=8)
    ax1.text(1, counts[1] + 4, "凹陷", ha="center", color="#d62728", fontsize=9, fontweight="bold")
    ax1.text(9, counts[9] + 4, "凹陷", ha="center", color="#d62728", fontsize=9, fontweight="bold")
    # 末位 0 频数为 0，柱高为零=图上什么都没有；补一个文字标记，
    # 让“0 从未出现”不必只靠 caption 说明（原说明被塞进 ylabel，既超长又超轴框）
    ax1.text(0, 1.2, "0 次", ha="center", va="bottom", fontsize=8, color="#d62728")
    ax1.set_xlabel("末位数字")
    # ylabel 只写量纲，不写解释性长句：原字符串近 20 字，竖排后顶出坐标轴上框
    ax1.set_ylabel("频数（n = 147）")
    ax1.set_title("(a) 全体末位分布", fontsize=10.5)
    ax1.set_ylim(0, max(counts) * 1.15)

    # ---- 右：按位数分层的 P(1|9) ----
    strata = st["strata"]
    obs_8 = strata["8dec"]
    obs_7 = strata["7dec"]
    o = st["overall"]

    labels = ["全体\n(n=147)", "8 位小数\n(n=93)", "7 位小数\n(n=42)"]
    obs_p19 = [o["p19_ratio"], obs_8["p19"], obs_7["p19"]]
    obs_lo = [o["p19_ci"][0], obs_8["p19_ci"][0], obs_7["p19_ci"][0]]
    obs_hi = [o["p19_ci"][1], obs_8["p19_ci"][1], obs_7["p19_ci"][1]]
    x = np.arange(len(labels))
    w = 0.26

    b1 = ax2.bar(x - w, obs_p19, w, yerr=[np.array(obs_p19) - np.array(obs_lo),
                                          np.array(obs_hi) - np.array(obs_p19)],
                 capsize=3, color="#1f77b4", label="观测（95% CI）", edgecolor="black", linewidth=0.5)
    # 均匀参考柱：对称交叉斜线（比单斜线"//"更均衡美观）
    b2 = ax2.bar(x, [2 / 9] * 3, w, color="none", edgecolor="gray", hatch="xx",
                 label="均匀 1-9（22.2%）")
    # 模型 J 预测（%.8g 语义，80 万次模拟）：整体 8.2%，8 位小数 3.4%，7 位小数 22.2%
    b3 = ax2.bar(x + w, [0.082, 0.034, 0.222], w, color="#d62728", alpha=0.7,
                 label="模型 J 预测")
    ax2.set_xlim(-0.55, 2.55)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8.5)
    ax2.set_ylabel("末位为 1 或 9 的比例")
    # y 上限按 7 位小数 CI 上界（0.333）留约 20% 余量，避免误差棒顶端被裁切
    ax2.set_ylim(0, max(obs_hi) * 1.2)
    ax2.set_title("(b) 末位 1/9 比例：观测 vs 假设", fontsize=10.5)
    # 图例：两栏共用，故用 fig.legend 置于整图下方居中（单行三列、无边框）。
    # 底部留白走 layout engine 的 rect：savefig(bbox_inches="tight") 会按实际内容重裁，
    # 留白必须由 layout 真实让出，否则图例会贴到 (a) 的 xlabel 上。
    fig.tight_layout(rect=[0, 0.10, 1, 1])
    fig.legend(handles=[b1, b2, b3], ncol=3, loc="lower center",
               bbox_to_anchor=(0.5, 0.005), frameon=False, fontsize=8)
    # 矢量：PDF（tex 插入）+ SVG（可编辑源）
    fig.savefig(OUT_PDF, bbox_inches="tight")
    fig.savefig(OUT_SVG, bbox_inches="tight")
    print(f"fig1.pdf (矢量,插入用) -> {OUT_PDF}")
    print(f"fig1.svg (矢量,可编辑) -> {OUT_SVG}")


if __name__ == "__main__":
    main()