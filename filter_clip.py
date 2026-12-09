# -*- coding: utf-8 -*-
"""filter_clip.py — 用 CLIP 做四分类筛选：干净人物照 / 文字图 / 拼贴 / 非人物。

思路：零样本分类，把图片分为 clean（cos/人物照）、text（大字封面/水印截图）、
collage（拼贴/九宫格）、nonperson（插画/游戏截图/风景/文档），clean 入 keep，
其余进 reject 子目录。适合清洗"爬来的杂图"。

用法：
  python filter_clip.py --src ./raw --keep ./keep --reject ./reject
  python filter_clip.py --src ./raw --keep ./keep --reject ./reject --dry-run
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import os
import shutil

import torch
from PIL import Image, ImageOps
from transformers import CLIPModel, CLIPProcessor

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")
GROUPS = {
    "clean": ["a clean photograph of a cosplayer", "a photograph of a person at a convention",
              "a portrait photograph of a person", "a full body photo of a person in costume"],
    "text": ["a thumbnail with big text overlay", "a poster with large title text",
             "an image with watermarks and captions", "a screenshot with text"],
    "collage": ["a collage of multiple photos", "a grid of several pictures",
                "a side by side comparison of two photos"],
    "nonperson": ["an anime illustration", "a game screenshot", "a photograph of scenery",
                  "a photograph of food or objects", "a text document"],
}


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="CLIP 四分类图片筛选")
    ap.add_argument("--src", required=True, help="输入目录")
    ap.add_argument("--keep", required=True, help="保留目录")
    ap.add_argument("--reject", required=True, help="隔离目录（按类别建子目录）")
    ap.add_argument("--clip-model", default="openai/clip-vit-base-patch32",
                    help="CLIP 模型名或本地目录")
    ap.add_argument("--min-side", type=int, default=256, help="最小边长")
    ap.add_argument("--batch", type=int, default=24)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true", help="只统计不复制")
    a = ap.parse_args()

    os.makedirs(a.keep, exist_ok=True)
    files = []
    for dp, _ds, fs in os.walk(a.src):
        for f in fs:
            if f.lower().endswith(IMAGE_EXT):
                files.append(os.path.join(dp, f))
    files.sort()
    print("待筛 %d 张" % len(files))

    torch.set_num_threads(a.threads)
    model = CLIPModel.from_pretrained(a.clip_model).eval()
    proc = CLIPProcessor.from_pretrained(a.clip_model)

    prompts, bounds, s = [], {}, 0
    for g, ps in GROUPS.items():
        prompts += ps
        bounds[g] = (s, s + len(ps))
        s += len(ps)
    ti = proc(text=prompts, return_tensors="pt", padding=True)
    with torch.no_grad():
        tf = model.text_projection(model.text_model(**ti).pooler_output)
        tf = tf / tf.norm(dim=-1, keepdim=True)

    cnt = collections.Counter()
    small = dup = 0
    rows = []
    for i in range(0, len(files), a.batch):
        chunk = files[i:i + a.batch]
        imgs, paths = [], []
        for fp in chunk:
            try:
                im = Image.open(fp)
                w, h = im.size
                if min(w, h) < a.min_side:
                    small += 1
                    continue
                im.draft("RGB", (256, 256))
                imgs.append(ImageOps.exif_transpose(im).convert("RGB").resize((224, 224)))
                paths.append(fp)
            except Exception:  # noqa: BLE001
                continue
        if not imgs:
            continue
        with torch.no_grad():
            inp = proc(images=imgs, return_tensors="pt")
            v = model.visual_projection(model.vision_model(pixel_values=inp["pixel_values"]).pooler_output)
            v = v / v.norm(dim=-1, keepdim=True)
            pr = ((v @ tf.T) * float(model.logit_scale.exp())).softmax(dim=-1).numpy()
        for k, fp in enumerate(paths):
            gp = {g: float(pr[k][b[0]:b[1]].sum()) for g, b in bounds.items()}
            cls = max(gp, key=gp.get)
            cnt[cls] += 1
            rows.append({"file": fp, "class": cls, "probs": {g: round(v, 3) for g, v in gp.items()}})
            if a.dry_run:
                continue
            if cls == "clean":
                try:
                    h = md5_file(fp)
                except Exception:  # noqa: BLE001
                    continue
                name = h[:16] + os.path.splitext(fp)[1].lower()
                try:
                    shutil.copy2(fp, os.path.join(a.keep, name))
                except Exception:  # noqa: BLE001
                    pass
            else:
                sub = os.path.join(a.reject, cls)
                os.makedirs(sub, exist_ok=True)
                try:
                    shutil.copy2(fp, os.path.join(sub, os.path.basename(fp)))
                except Exception:  # noqa: BLE001
                    pass
        if (i // a.batch) % 20 == 0:
            print("  %d/%d ｜ %s" % (min(i + a.batch, len(files)), len(files),
                                     " ｜ ".join("%s %d" % kv for kv in cnt.items())))

    with io.open(os.path.join(a.src, "_filter.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    total = max(1, sum(cnt.values()))
    print("\n%s：clean %d (%.1f%%) ｜ text %d ｜ collage %d ｜ nonperson %d ｜ 太小 %d"
          % ("dry-run" if a.dry_run else "完成", cnt["clean"], 100.0 * cnt["clean"] / total,
             cnt["text"], cnt["collage"], cnt["nonperson"], small))


if __name__ == "__main__":
    main()
