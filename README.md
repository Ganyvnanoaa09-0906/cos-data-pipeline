# cos-data-pipeline

一个用于构建 cosplay / 二次元人像数据集的流水线，覆盖：

**采集 → CLIP 筛选 → 清洗处理 → 打包 → （可选）VQ token 化**

用于个人研究（图像生成模型的训练数据构建）。仓库不含任何数据集、模型或凭据。

## 结构

```
downloader_example.py   示范性下载器（URL/网页/JSON 三种入口，限速+去重）
filter_clip.py          CLIP 四分类筛选：干净人物照 / 文字图 / 拼贴 / 非人物
clean.py                清洗：md5 去重、最小尺寸、EXIF 转正、方形裁切、缩放、格式转换
pack.py                 打包：manifest、train/val 固定 seed 划分、可选 zip
config.example.json     参数示例
docs/METHOD.md          方法论与坑
STATS.md                实测数据统计（规模/来源/清洗率/吞吐）
```

## 快速开始

```bash
pip install -r requirements.txt

# 1) 采集（示例：URL 列表）
python downloader_example.py --urls urls.txt --out ./raw

# 2) CLIP 筛选（需要 transformers/torch；首次会下载 ~600MB 模型）
python filter_clip.py --src ./raw --keep ./keep --reject ./reject

# 3) 清洗处理（去重/转正/方形裁切/缩放）
python clean.py --src ./keep --out ./clean --min-side 320 --square --size 512

# 4) 打包（manifest + 固定 seed 的 train/val 划分）
python pack.py --src ./clean --out ./dataset --val-ratio 0.1 --seed 20240101
```

## 设计要点

- **不保存凭据**：不登录、不带 cookie，只发普通 GET
- **礼貌限速**：下载默认 0.8s/张，筛选/清洗本地执行
- **可复现**：划分用固定 seed；处理参数写入报告
- **断点续传**：重复运行不会重复下载/处理
- **可插拔**：站点适配脚本建议单独放，不混进核心流程

## 免责声明

本项目仅用于技术研究与学习。使用者需自行确保：
- 只抓取自己有权访问的内容，并遵守目标站点的 robots.txt 与服务条款
- 不将抓取数据用于商业用途或再分发
- 遵守当地法律法规

## License

0BSD（零条款 BSD，随便用，无需署名）
