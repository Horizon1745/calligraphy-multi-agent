"""把用户下载的开放数据原图整理为 data/raw/ 与 data/eval_set/。

- 只读源目录，不修改或删除源文件；
- 原图复制到 data/raw/<stem>.<ext>；
- 长边 ≤2048px 的 JPEG 写入 data/eval_set/<id>.jpg（可复用 build_eval_set.py）；
- 文件名形如 S004-1.png / S004-2.png 时，S004-1 -> S004，S004-2 -> S004b。

用法：
    "D:/soft/python/python.exe" -m experiments.prepare_images --src "C:/Users/Lenovo/Desktop/新建文件夹"
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageFile, ImageOps

ImageFile.LOAD_TRUNCATED_IMAGES = True  # 部分官网下载的 PNG 尾部截断，允许容错解码

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
EVAL_DIR = Path(__file__).resolve().parents[1] / "data" / "eval_set"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
MAX_EDGE = 2048


def map_id(stem: str) -> str:
    m = re.match(r"^([S L K X C]\d{3})(?:-(\d+))?$", stem.strip(), re.IGNORECASE)
    if not m:
        return stem.strip()
    base, part = m.group(1).upper(), m.group(2)
    if part and part != "1":
        return base + "b" if part == "2" else base + part
    return base


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="整理评测图片（原图留档 + 缩放导入）")
    parser.add_argument("--src", required=True, help="源图片目录（可含书体子文件夹）")
    parser.add_argument("--max-edge", type=int, default=MAX_EDGE)
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    src = Path(args.src)
    files = sorted(p for p in src.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
    if not files:
        print(f"[ERROR] 未在 {src} 找到图片", file=sys.stderr)
        return 1

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    print(f"源目录: {src} | 图片数: {len(files)}")
    for p in files:
        raw_target = RAW_DIR / f"{p.stem}{p.suffix.lower()}"
        shutil.copy2(p, raw_target)
        image_id = map_id(p.stem)
        eval_target = EVAL_DIR / f"{image_id}.jpg"
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            w, h = im.size
            scale = min(1.0, args.max_edge / max(w, h))
            if scale < 1.0:
                im = im.resize((round(w * scale), round(h * scale)), Image.Resampling.LANCZOS)
            im.save(eval_target, "JPEG", quality=90, optimize=True)
            print(f"  {p.relative_to(src)} -> {eval_target.name} "
                  f"({w}x{h} -> {im.width}x{im.height}, {eval_target.stat().st_size // 1024}KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
