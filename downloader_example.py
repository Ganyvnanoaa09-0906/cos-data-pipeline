# -*- coding: utf-8 -*-
"""downloader_example.py — 示范性下载器（仅演示，不做站点适配）。

说明：
  · 演示三种常见入口：直接 URL 列表 / 网页里提取图片链接 / JSON API 里的图片字段
  · 只发普通 GET，不带 cookie、不登录、不绕过任何限制
  · 限速、断点续传、md5 去重
  · 请只用于你有权访问的内容，并遵守目标站点的 robots.txt 与服务条款

用法：
  python downloader_example.py --urls urls.txt --out ./raw
  python downloader_example.py --page https://example.com/gallery --out ./raw
  python downloader_example.py --json https://example.com/api?page=1 --json-path data.items[].pic --out ./raw
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import time
import urllib.parse

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120 Safari/537.36")
IMG_RE = r'(?:src|data-src|data-original|href)=["\']([^"\']+\.(?:jpg|jpeg|png|webp))["\']'


def md5_bytes(b):
    return hashlib.md5(b).hexdigest()


def from_page(url):
    r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    return [urllib.parse.urljoin(url, u) for u in re.findall(IMG_RE, r.text, re.I)]


def from_json(url, dotted_path):
    """极简路径取值：data.items[].pic 这种写法。"""
    r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    data = r.json()
    keys = dotted_path.split(".")
    cur = [data]
    for k in keys:
        nxt = []
        is_list = k.endswith("[]")
        key = k[:-2] if is_list else k
        for item in cur:
            if not isinstance(item, dict):
                continue
            v = item.get(key)
            if is_list:
                if isinstance(v, list):
                    nxt.extend(v)
            elif v is not None:
                nxt.append(v)
        cur = nxt
    return [str(u) for u in cur if isinstance(u, str) and u.startswith("http")]


def main():
    ap = argparse.ArgumentParser(description="示范性图片下载器")
    ap.add_argument("--urls", help="URL 列表文件")
    ap.add_argument("--page", help="网页地址（提取 <img>）")
    ap.add_argument("--json", help="JSON API 地址")
    ap.add_argument("--json-path", help="JSON 里的图片字段路径，如 data.items[].pic")
    ap.add_argument("--out", default="./raw")
    ap.add_argument("--delay", type=float, default=0.8, help="每张间隔秒")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    urls = []
    if a.urls:
        with io.open(a.urls, encoding="utf-8") as f:
            urls += [l.strip() for l in f if l.strip() and not l.startswith("#")]
    if a.page:
        urls += from_page(a.page)
    if a.json and a.json_path:
        urls += from_json(a.json, a.json_path)
    urls = list(dict.fromkeys(urls))
    if not urls:
        print("没有可下载的 URL")
        return
    print("待下载 %d 个" % len(urls))

    mf = io.open(os.path.join(a.out, "_manifest.jsonl"), "a", encoding="utf-8")
    have = set()
    if os.path.exists(os.path.join(a.out, "_manifest.jsonl")):
        for line in io.open(os.path.join(a.out, "_manifest.jsonl"), encoding="utf-8"):
            try:
                have.add(json.loads(line)["md5"])
            except Exception:  # noqa: BLE001
                pass

    ok = dup = fail = 0
    for i, u in enumerate(urls, 1):
        try:
            r = requests.get(u, headers={"User-Agent": UA}, timeout=30)
            if r.status_code != 200 or len(r.content) < 5000:
                fail += 1
                continue
            h = md5_bytes(r.content)
            if h in have:
                dup += 1
                continue
            ext = os.path.splitext(urllib.parse.urlparse(u).path)[1].lower() or ".jpg"
            if ext not in (".jpg", ".jpeg", ".png", ".webp"):
                ext = ".jpg"
            fp = os.path.join(a.out, h[:16] + ext)
            with io.open(fp, "wb") as f:
                f.write(r.content)
            have.add(h)
            ok += 1
            mf.write(json.dumps({"md5": h, "url": u, "file": fp}, ensure_ascii=False) + "\n")
            mf.flush()
        except Exception:  # noqa: BLE001
            fail += 1
        if i % 50 == 0:
            print("  %d/%d ｜ 成功 %d ｜ 重复 %d ｜ 失败 %d" % (i, len(urls), ok, dup, fail))
        time.sleep(a.delay)
    mf.close()
    print("\n完成：成功 %d ｜ 重复 %d ｜ 失败 %d" % (ok, dup, fail))


if __name__ == "__main__":
    main()
