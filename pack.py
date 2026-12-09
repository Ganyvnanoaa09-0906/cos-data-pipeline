# -*- coding: utf-8 -*-
"""pack.py — 打包：生成 manifest、train/val 划分（固定 seed 可复现）、可选 zip。

用法：
  python pack.py --src ./clean --out ./dataset --val-ratio 0.1 --seed 20240101
  python pack.py --src ./clean --out ./dataset --zip
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import random
import zipfile

from PIL import Image

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="数据集打包")
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--val-ratio", type=float, default=0.1, help="验证集比例（默认 0.1）")
    ap.add_argument("--seed", type=int, default=20240101, help="划分随机种子（固定可复现）")
    ap.add_argument("--zip", action="store_true", help="额外打包 zip")
    ap.add_argument("--zip-name", default="dataset.zip")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    files = []
    for dp, _ds, fs in os.walk(a.src):
        for f in fs:
            if f.lower().endswith(IMAGE_EXT):
                files.append(os.path.join(dp, f))
    files.sort()
    if not files:
        print("没有图片")
        return
    print("发现 %d 张图" % len(files))

    rows = []
    for fp in files:
        try:
            with Image.open(fp) as im:
                w, h = im.size
        except Exception:  # noqa: BLE001
            w = h = 0
        rows.append({"file": os.path.basename(fp), "path": fp, "w": w, "h": h, "md5": md5_file(fp)})

    rng = random.Random(a.seed)
    idx = list(range(len(rows)))
    rng.shuffle(idx)
    n_val = int(round(len(rows) * a.val_ratio))
    val_idx = set(idx[:n_val])
    for i, r in enumerate(rows):
        r["split"] = "val" if i in val_idx else "train"

    split = {"seed": a.seed, "val_ratio": a.val_ratio, "total": len(rows),
             "train": len(rows) - n_val, "val": n_val,
             "train_files": [rows[i]["file"] for i in range(len(rows)) if rows[i]["split"] == "train"],
             "val_files": [rows[i]["file"] for i in range(len(rows)) if rows[i]["split"] == "val"]}
    with io.open(os.path.join(a.out, "manifest.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with io.open(os.path.join(a.out, "split.json"), "w", encoding="utf-8") as f:
        json.dump(split, f, ensure_ascii=False, indent=1)
    print("  manifest: %d 行 ｜ train %d ｜ val %d ｜ seed=%d"
          % (len(rows), len(rows) - n_val, n_val, a.seed))

    if a.zip:
        zpath = os.path.join(a.out, a.zip_name)
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
            for r in rows:
                z.write(r["path"], arcname="images/" + r["file"])
            z.write(os.path.join(a.out, "manifest.jsonl"), arcname="manifest.jsonl")
            z.write(os.path.join(a.out, "split.json"), arcname="split.json")
        print("  zip: %s (%.1f MB)" % (zpath, os.path.getsize(zpath) / 1e6))


if __name__ == "__main__":
    main()
