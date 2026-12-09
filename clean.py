# -*- coding: utf-8 -*-
"""clean.py — 图片清洗与处理：去重、最小尺寸过滤、EXIF 转正、方形裁切、缩放、格式转换。

用法：
  python clean.py --src ./raw --out ./clean
  python clean.py --src ./raw --out ./clean --min-side 320 --size 512 --square
  python clean.py --src ./raw --out ./clean --square --size 256 --format webp --quality 92
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os

from PIL import Image, ImageOps

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def process_one(src, out_dir, opt, seen):
    """返回 (ok, reason)"""
    try:
        h = md5_file(src)
    except Exception:  # noqa: BLE001
        return False, "read_error"
    if h in seen:
        return False, "duplicate"
    try:
        im = Image.open(src)
        w0, h0 = im.size
        if min(w0, h0) < opt.min_side:
            return False, "too_small"
        im = ImageOps.exif_transpose(im).convert("RGB")
        if opt.square:
            w, h2 = im.size
            s = min(w, h2)
            im = im.crop(((w - s) // 2, (h2 - s) // 2, (w + s) // 2, (h2 + s) // 2))
        if opt.size:
            im = im.resize((opt.size, opt.size if opt.square else
                            max(1, round(opt.size * im.size[1] / im.size[0]))), Image.LANCZOS)
        elif opt.max_size:
            w, h2 = im.size
            if max(w, h2) > opt.max_size:
                s = opt.max_size / max(w, h2)
                im = im.resize((max(1, int(w * s)), max(1, int(h2 * s))), Image.LANCZOS)
        ext = "." + opt.format
        dst = os.path.join(out_dir, h[:16] + ext)
        save_kw = {}
        if opt.format in ("jpg", "jpeg"):
            save_kw.update(quality=opt.quality, optimize=True)
        elif opt.format == "webp":
            save_kw.update(quality=opt.quality)
        im.save(dst, **save_kw)
        seen.add(h)
        return True, dst
    except Exception as e:  # noqa: BLE001
        return False, "error:%s" % str(e)[:40]


def main():
    ap = argparse.ArgumentParser(description="图片清洗与处理")
    ap.add_argument("--src", required=True, help="输入目录")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--min-side", type=int, default=256, help="最小边长（小于则丢弃）")
    ap.add_argument("--square", action="store_true", help="中心裁切为正方形")
    ap.add_argument("--size", type=int, default=0, help="输出边长（配 --square 为 NxN）")
    ap.add_argument("--max-size", type=int, default=0, help="等比缩放的最大边长")
    ap.add_argument("--format", default="jpg", choices=["jpg", "jpeg", "png", "webp"], help="输出格式")
    ap.add_argument("--quality", type=int, default=90, help="jpg/webp 质量")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    files = []
    for dp, _ds, fs in os.walk(a.src):
        for f in fs:
            if f.lower().endswith(IMAGE_EXT):
                files.append(os.path.join(dp, f))
    files.sort()
    print("待处理 %d 张 → %s" % (len(files), a.out))

    seen, kept, reasons = set(), 0, {}
    manifest = io.open(os.path.join(a.out, "_manifest.jsonl"), "w", encoding="utf-8")
    for i, fp in enumerate(files, 1):
        ok, info = process_one(fp, a.out, a, seen)
        if ok:
            kept += 1
            manifest.write(json.dumps({"file": info, "src": fp}, ensure_ascii=False) + "\n")
        else:
            reasons[info] = reasons.get(info, 0) + 1
        if i % 100 == 0:
            print("  %d/%d ｜ 保留 %d" % (i, len(files), kept))
    manifest.close()

    report = {"input": len(files), "kept": kept, "dropped": reasons,
              "params": {"min_side": a.min_side, "square": a.square, "size": a.size,
                         "max_size": a.max_size, "format": a.format, "quality": a.quality}}
    with io.open(os.path.join(a.out, "_clean_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("\n完成：保留 %d / %d" % (kept, len(files)))
    for k, v in sorted(reasons.items()):
        print("    丢弃 %-20s %d" % (k, v))


if __name__ == "__main__":
    main()
