"""按 100 幅候选清单批量下载缺失图片（需在可访问馆方 CDN 的网络环境运行）。

- 只读 data/annotations/eval_set_100_candidates.csv，跳过 data/eval_set/ 中已存在的 ID；
- 从 source_url 解析开放图档直链（CC0 100万像素档优先），失败则尝试 IIIF manifest 第一幅；
- 原图留 data/raw/<id>.<ext>，缩放长边 ≤2048px 后写入 data/eval_set/<id>.jpg；
- 每个样本的成功/失败记录到 experiments/results/download_log.jsonl。

用法：
    python -m experiments.download_eval_set --dry-run     # 只看待下载清单
    python -m experiments.download_eval_set --limit 5     # 先试下 5 幅
    python -m experiments.download_eval_set --workers 2   # 批量补齐
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data" / "annotations" / "eval_set_100_candidates.csv"
RAW_DIR = ROOT / "data" / "raw"
EVAL_DIR = ROOT / "data" / "eval_set"
LOG_PATH = ROOT / "experiments" / "results" / "download_log.jsonl"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

try:
    from PIL import Image, ImageFile, ImageOps
    ImageFile.LOAD_TRUNCATED_IMAGES = True
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


def http_get(url: str, timeout: float = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def find_image_url(page_url: str, html: str) -> str | None:
    """从馆藏详情页 / Commons 文件页 / 联合目录页解析开放图档直链。"""
    # 1) 馆方 CC0 100万像素下载链接（优先）
    for m in re.finditer(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>([\s\S]*?)</a>", html, re.I):
        href, text = m.group(1), re.sub(r"<[^>]+>", "", m.group(2))
        if "100萬像素" in text or "100万像素" in text or "CC0" in text and "圖檔下載" in text:
            return urllib.parse.urljoin(page_url, href)
    # 2) Commons 原图直链
    m = re.search(r"https://upload\.wikimedia\.org/wikipedia/commons/[^\"'\s<>]+?\.(?:jpg|jpeg|png|webp)", html, re.I)
    if m:
        return m.group(0).replace("&amp;", "&")
    # 3) 馆方 IIIF manifest 中的第一幅图，并把宽度提升到 2048
    m = re.search(r"https://digitalarchive\.npm\.gov\.tw/opendata/Integrate/GetJson\?[^\"'\s<>]+", html)
    if m:
        manifest_url = m.group(0).replace("&amp;", "&")
        try:
            data = json.loads(http_get(manifest_url, timeout=20).decode("utf-8"))
            canvas = data["sequences"][0]["canvases"][0]
            res = canvas["images"][0]["resource"]["@id"]
            return re.sub(r"/full/,?\d*/0/default\.jpg$", "/full/,2048/0/default.jpg", res)
        except Exception:
            pass
    # 4) 页面上任意 IIIF default.jpg
    m = re.search(r"https://iiifod\.npm\.gov\.tw/iiif/2/[^\"'\s<>]+/full/,\d+/0/default\.jpg", html)
    if m:
        return re.sub(r"/full/,\d+/0/default\.jpg$", "/full/,2048/0/default.jpg", m.group(0))
    return None


def save_image(raw_bytes: bytes, image_id: str, ext: str) -> bool:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = RAW_DIR / f"{image_id}{ext}"
    raw_path.write_bytes(raw_bytes)
    eval_path = EVAL_DIR / f"{image_id}.jpg"
    if HAS_PIL:
        with Image.open(raw_path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            w, h = im.size
            scale = min(1.0, 2048 / max(w, h))
            if scale < 1.0:
                im = im.resize((round(w * scale), round(h * scale)), Image.Resampling.LANCZOS)
            im.save(eval_path, "JPEG", quality=90, optimize=True)
    else:
        if ext.lower() in (".jpg", ".jpeg"):
            eval_path.write_bytes(raw_bytes)
        else:
            print(f"  [WARN] 未安装 Pillow，无法转换 {ext} -> jpg；请用 D:/soft/python/python.exe 重跑")
            return False
    return True


def download_one(row: dict[str, str], retry: int = 2) -> dict[str, Any]:
    image_id = row["id"]
    page_url = row["source_url"]
    last_err = ""
    for attempt in range(1, retry + 1):
        try:
            html = http_get(page_url).decode("utf-8", errors="replace")
            img_url = find_image_url(page_url, html)
            if not img_url:
                last_err = "页面中未解析出图档直链"
                continue
            raw = http_get(img_url, timeout=60)
            ext = Path(urllib.parse.urlparse(img_url).path).suffix.lower() or ".jpg"
            if len(raw) < 5000:
                last_err = f"图档过小 ({len(raw)} bytes)"
                continue
            ok = save_image(raw, image_id, ext)
            if ok:
                return {"id": image_id, "ok": True, "image_url": img_url, "bytes": len(raw)}
            last_err = "图片保存/转换失败"
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {str(exc)[:120]}"
        if attempt < retry:
            time.sleep(1)
    return {"id": image_id, "ok": False, "source_url": page_url, "error": last_err}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="批量下载 100 幅评测集中缺失的图片")
    parser.add_argument("--csv", default=str(DEFAULT_CSV))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--retry", type=int, default=2)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    import csv as csvmod
    with Path(args.csv).open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csvmod.DictReader(f))
    todo = [r for r in rows if not (EVAL_DIR / f"{r['id']}.jpg").is_file()]
    if args.limit > 0:
        todo = todo[:args.limit]
    print(f"总计={len(rows)} | 缺失={len([r for r in rows if not (EVAL_DIR / f'{r['id']}.jpg').is_file()])} | 本次={len(todo)}")
    if args.dry_run:
        for r in todo[:30]:
            print(f"  {r['id']} {r['script_type']} {r['title']} -> {r['source_url']}")
        return 0

    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    if args.workers <= 1:
        for r in todo:
            res = download_one(r, args.retry)
            results.append(res)
            print(f"[{res['id']}] {'OK' if res['ok'] else 'FAIL'} {res.get('bytes', res.get('error', ''))}")
    else:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(download_one, r, args.retry): r for r in todo}
            for fut in as_completed(futs):
                res = fut.result()
                results.append(res)
                print(f"[{res['id']}] {'OK' if res['ok'] else 'FAIL'} {res.get('bytes', res.get('error', ''))}")

    with LOG_PATH.open("a", encoding="utf-8") as f:
        for res in results:
            f.write(json.dumps({**res, "ts": time.strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False) + "\n")
    ok = sum(1 for r in results if r["ok"])
    print(f"\n本次成功={ok}/{len(results)} | 日志={LOG_PATH}")
    print("补齐后运行：python -m experiments.build_eval_set --candidates data/annotations/eval_set_100_candidates.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
