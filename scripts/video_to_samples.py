#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
video_to_samples.py —— 视频 → 样本文字（最低成本）
====================================================
把 iOS 计算器屏幕录制视频转成 data/samples.txt（每行一个 rand() 输出）。

核心思想：先去重、后识别。
  一个数字在视频里占几十上百帧，逐帧 OCR 是浪费。默认用「静止段」算法：
  对全部帧做感知哈希，把「像素静止的连续段」识别出来 —— 一段 = 一个数字，
  每段只抽 1 帧去 OCR。成本与「数字个数」成正比，与视频时长无关。

流水线：
  视频
   ├─ ffmpeg 逐帧哈希（裁剪区 32x16 灰度）→ 静止段（一个数字一段）
   │    （或 mode=scene：只抽变化帧；mode=fps：按时长抽样，兜底）
   ├─ ffmpeg select 抽取每段代表帧
   ├─ macOS Vision OCR（显示区自动定位 + padding，防前导 0 被切）
   └─ 校验解析（长度/取值过滤 + 连续去重）→ 追加到 data/samples.txt

依赖（一次性）：
  brew install ffmpeg                                  # 已装
  python3 -m pip install --user pillow pyobjc-framework-Vision

用法：
  python3 scripts/video_to_samples.py 视频.mp4
  python3 scripts/video_to_samples.py 视频.mp4 --region 160,420,900,180 --verbose
  python3 scripts/video_to_samples.py 视频.mp4 --mode fps --fps 10 --out data/extra.txt
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "data" / "samples.txt"
DEFAULT_AUDIT = ROOT / "data" / "ocr_audit.txt"

PIP_HINT = "先执行：python3 -m pip install --user pillow pyobjc-framework-Vision"


# ---------------- 基础工具 ----------------

def run(cmd, check=True):
    print("  $ " + " ".join(str(c) for c in cmd), file=sys.stderr)
    return subprocess.run(cmd, check=check)


def ahash_from_bytes(buf, size=(32, 16)):
    avg = sum(buf) / len(buf)
    return int("".join("1" if b > avg else "0" for b in buf), 2)


def hamming(a, b):
    return bin(a ^ b).count("1")


# ---------------- 抽帧：静止段模式（默认，最省） ----------------

def hash_video_frames(video, region, size=(32, 16)):
    """ffmpeg 管道逐帧输出裁剪区灰度平均哈希。返回 (hashes, 帧数)。

    注意：必须用 -fps_mode passthrough，否则 VFR 视频会被 CFR 补帧复制，
    哈希序号会落在「补帧空间」，与 select（-fps_mode vfr 的唯一帧空间）对不上。
    """
    vf = f"scale={size[0]}:{size[1]},format=gray"
    if region:
        x, y, w, h = region
        vf = f"crop={w}:{h}:{x}:{y}," + vf
    cmd = ["ffmpeg", "-v", "error", "-i", str(video), "-fps_mode", "passthrough",
           "-vf", vf, "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    B = size[0] * size[1]
    hashes = [ahash_from_bytes(raw[i*B:(i+1)*B], size)
              for i in range(len(raw) // B)]
    return hashes


def find_segments(hashes):
    """把连续相同哈希的帧找出来：一段 = 一个静止显示。返回 (start,end) 列表。"""
    segs = []
    prev = None
    start = 0
    for i, h in enumerate(hashes):
        if h != prev:
            if prev is not None:
                segs.append((start, i))
            start = i
            prev = h
    segs.append((start, len(hashes)))
    return segs


def extract_segment_frames(video, region, segs, frames_dir):
    """用 select 一次性抽出每段的起始帧（= 该数字的稳定显示）。"""
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    sel = "+".join(f"eq(n,{s})" for s, _ in segs)
    vf = ""
    if region:
        x, y, w, h = region
        vf += f"crop={w}:{h}:{x}:{y},"
    vf += f"select='{sel}'"
    cmd = ["ffmpeg", "-y", "-i", str(video), "-vf", vf, "-fps_mode", "vfr",
           str(frames_dir / "f_%05d.png")]
    run(cmd)
    return sorted(frames_dir.glob("f_*.png"))


# ---------------- 抽帧：scene / fps（兜底） ----------------

def extract_frames(video, region, mode, fps, scene_thr, frames_dir):
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)

    vf = ""
    if region:
        x, y, w, h = region
        vf += f"crop={w}:{h}:{x}:{y},"
    if mode == "scene":
        vf += f"select='eq(n,0)+gt(scene,{scene_thr})'"
        cmd = ["ffmpeg", "-y", "-i", str(video), "-vf", vf, "-fps_mode", "vfr",
               str(frames_dir / "f_%05d.png")]
    else:
        vf += f"fps={fps}"
        cmd = ["ffmpeg", "-y", "-i", str(video), "-vf", vf,
               str(frames_dir / "f_%05d.png")]
    run(cmd)
    return sorted(frames_dir.glob("f_*.png"))


def dedup(paths, thr=3):
    """按感知哈希分组，每组留第一张。用于 scene/fps 模式的去重。"""
    reps = []
    groups = []
    for p in paths:
        if Image is None:
            sys.exit("缺少 Pillow：" + PIP_HINT)
        img = Image.open(p).convert("L").resize((32, 16))
        h = ahash_from_bytes(list(img.getdata()), (32, 16))
        for i, r in enumerate(reps):
            if hamming(h, r) <= thr:
                groups[i].append(p)
                break
        else:
            reps.append(h)
            groups.append([p])
    return [g[0] for g in groups]


# ---------------- OCR（macOS Vision） ----------------

def _vision_request(url):
    import Vision
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    req.setUsesLanguageCorrection_(False)
    req.setRecognitionLanguages_(["en-US"])
    handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        return []
    return req.results() or []


def ocr_texts(path):
    """返回图片里识别的全部文本行。"""
    try:
        import Foundation
    except ImportError:
        sys.exit("缺少 pyobjc-framework-Vision：" + PIP_HINT)
    url = Foundation.NSURL.fileURLWithPath_(str(path))
    out = []
    for obs in _vision_request(url):
        cands = obs.topCandidates_(1)
        if cands and len(cands):
            out.append(cands[0].string())
    return out


def ocr_boxes(path):
    """返回 [(文本, (x,y,w,h) 像素坐标, 左上原点)]，用于自动定位显示区。"""
    if Image is None:
        sys.exit("缺少 Pillow：" + PIP_HINT)
    import Foundation
    url = Foundation.NSURL.fileURLWithPath_(str(path))
    W, H = Image.open(path).size
    out = []
    for obs in _vision_request(url):
        cands = obs.topCandidates_(1)
        if not (cands and len(cands)):
            continue
        text = cands[0].string()
        box = obs.boundingBox()  # Vision 归一化坐标，左下原点
        try:
            x = box.origin.x * W
            y = (1 - box.origin.y - box.size.height) * H
            w = box.size.width * W
            h = box.size.height * H
        except Exception:
            bx, by, bw, bh = box
            x, y, w, h = bx * W, (1 - by - bh) * H, bw * W, bh * H
        out.append((text, (int(x), int(y), int(w), int(h))))
    return out


def detect_region(video, workdir, pad_frac=0.15):
    """用第一帧识别出面积最大的文字块（= 数字显示区），并外扩防切字。"""
    probe = workdir / "probe"
    probe.mkdir(parents=True, exist_ok=True)
    frame = probe / "p.png"
    run(["ffmpeg", "-y", "-i", str(video), "-vf", "fps=5", "-frames:v", "1",
         str(frame)])
    if not frame.exists():
        return None
    boxes = ocr_boxes(str(frame))
    if not boxes:
        return None
    boxes.sort(key=lambda b: b[1][2] * b[1][3], reverse=True)
    x, y, w, h = boxes[0][1]
    W, H = Image.open(frame).size
    pad_x = max(10, int(w * pad_frac))
    pad_y = max(10, int(h * pad_frac))
    x = max(0, x - pad_x)
    y = max(0, y - pad_y)
    w = min(W - x, w + 2 * pad_x)
    h = min(H - y, h + 2 * pad_y)
    return (x, y, w, h)


# ---------------- 校验解析 ----------------

def parse_valid(s):
    """把 OCR 文本转成合法的 rand() 样本字符串；不合法返回 None。"""
    t = s.strip().replace(" ", "").replace(",", "").replace(" ", "")
    t = "".join(ch for ch in t if ch.isdigit() or ch in ".-eE+")
    t = t.strip(".")  # 去掉可能的孤立小数点
    if not t or not any(ch.isdigit() for ch in t):
        return None
    if len(t) > 15:
        return None  # 明显是 OCR 拼接垃圾
    try:
        v = float(t)
    except ValueError:
        return None
    if not (0.0 < v < 1.0):
        return None  # rand() 在 [0,1)；0 通常是点击间隙的显示
    return t


# ---------------- 主流程 ----------------

def parse_args():
    p = argparse.ArgumentParser(
        description="iOS 计算器录屏 → rand() 样本文字（最低成本）")
    p.add_argument("video", help="录屏视频路径（.mp4/.mov）")
    p.add_argument("--region", default=None,
                   help="显示区裁剪框 x,y,w,h（像素）。不填则自动定位")
    p.add_argument("--mode", choices=["segment", "scene", "fps"], default="segment",
                   help="抽帧模式：segment=静止段（默认，最省最完整）；"
                        "scene=只抽变化帧；fps=按时长抽样")
    p.add_argument("--fps", type=float, default=8.0,
                   help="fps 模式下的抽样帧率")
    p.add_argument("--scene", type=float, default=0.03,
                   help="scene 模式的变化阈值，越小越敏感")
    p.add_argument("--out", default=None,
                   help="输出样本文件（默认 data/samples.txt，追加）")
    p.add_argument("--verbose", action="store_true",
                   help="逐帧打印 OCR 结果供核对")
    p.add_argument("--workdir", default=None,
                   help="临时工作目录（默认系统临时目录）")
    return p.parse_args()


def count_lines(path):
    if not path.exists():
        return 0
    with open(path) as f:
        return sum(1 for _ in f)


def main():
    args = parse_args()
    video = Path(args.video)
    if not video.exists():
        sys.exit(f"找不到视频：{video}")

    workdir = Path(args.workdir) if args.workdir \
        else Path(tempfile.mkdtemp(prefix="rand_video_"))
    workdir.mkdir(parents=True, exist_ok=True)
    out = Path(args.out) if args.out else DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    audit = DEFAULT_AUDIT

    # 1) 显示区定位（含 padding）
    if args.region:
        x, y, w, h = map(int, args.region.split(","))
        region = (x, y, w, h)
        print(f"[1/5 区域] 手动指定 {region}")
    else:
        print("[1/5 区域] 自动定位显示区（面积最大文字块 + padding）…")
        region = detect_region(video, workdir)
        if region:
            print(f"[1/5 区域] 自动识别到 {region}")
        else:
            sys.exit("自动定位失败。请用 --region x,y,w,h 手动指定显示区。")

    # 2) 抽帧
    frames_dir = workdir / "frames"
    if args.mode == "segment":
        print(f"[2/5 抽帧] segment 模式：逐帧哈希 → 静止段 …")
        hashes = hash_video_frames(video, region)
        segs = find_segments(hashes)
        print(f"[2/5 抽帧] {len(hashes)} 帧 -> {len(segs)} 个静止段（≈数字个数）")
        frames = extract_segment_frames(video, region, segs, frames_dir)
    else:
        print(f"[2/5 抽帧] mode={args.mode} …")
        frames = extract_frames(video, region, args.mode, args.fps, args.scene,
                                frames_dir)
        if args.mode == "fps":
            frames = dedup(frames)
        print(f"[2/5 抽帧] 得到 {len(frames)} 帧")
    if not frames:
        sys.exit("0 帧。segment 模式不该出现，检查视频/区域。")

    # 3) OCR + 校验（含连续去重）
    print(f"[3/5 OCR] 逐帧识别（共 {len(frames)} 张）…")
    got = []
    prev = None
    with open(audit, "a") as af:
        for i, f in enumerate(frames, 1):
            texts = ocr_texts(f)
            best = None
            for t in texts:
                pv = parse_valid(t)
                if pv is not None:
                    best = pv
                    break
            if args.verbose:
                print(f"    [{i}/{len(frames)}] {f.name}  OCR={texts}  ->  {best}")
            af.write(f"{f.name}\t{';'.join(texts)}\t{best or ''}\n")
            if best and best != prev:
                got.append(best)
                prev = best

    # 4) 写样本
    with open(out, "a") as o:
        for s in got:
            o.write(s + "\n")
    print(f"[4/4 写出] 有效样本 {len(got)} 个，已追加到 {out}"
          f"（累计 {count_lines(out)} 行）")
    print(f"          OCR 原始输出审计文件：{audit}")
    if got:
        print(f"          前 5 个样本预览：{', '.join(got[:5])}")


if __name__ == "__main__":
    main()
