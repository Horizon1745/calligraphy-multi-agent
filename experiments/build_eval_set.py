"""把 NPM 开放数据候选清单转成正式评测集 eval_set.csv。

用法：
1. 按 data/annotations/npm_open_data_candidates.csv 下载图片，命名为 <id>.jpg 放入 data/eval_set/；
2. 运行 `python -m experiments.build_eval_set` 生成 data/annotations/eval_set.csv；
3. 运行 `python -m experiments.build_eval_set --dry-run` 仅列出待下载清单。
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ROOT / "data" / "annotations" / "npm_open_data_candidates.csv"
EVAL_CSV = ROOT / "data" / "annotations" / "eval_set.csv"
IMAGE_DIR = ROOT / "data" / "eval_set"
EXTS = (".jpg", ".jpeg", ".png", ".webp")


def find_image(image_id: str) -> Path | None:
    for ext in EXTS:
        p = IMAGE_DIR / f"{image_id}{ext}"
        if p.is_file():
            return p
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从候选清单生成 eval_set.csv")
    parser.add_argument("--candidates", default=str(CANDIDATES))
    parser.add_argument("--output", default=str(EVAL_CSV))
    parser.add_argument("--image-dir", default=str(IMAGE_DIR))
    parser.add_argument("--dry-run", action="store_true", help="仅列出缺失图片，不写 CSV")
    parser.add_argument("--ids", default=None, help="逗号分隔的 ID 白名单，只导出指定样本")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    with Path(args.candidates).open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if args.ids:
        allow = {x.strip().upper() for x in args.ids.split(",") if x.strip()}
        rows = [r for r in rows if r["id"].upper() in allow]
    img_dir = Path(args.image_dir)
    ready, missing = [], []
    for r in rows:
        hit = None
        for ext in EXTS:
            p = img_dir / f"{r['id']}{ext}"
            if p.is_file():
                hit = p
                break
        (ready if hit else missing).append((r, hit))

    print(f"候选={len(rows)} | 已就绪={len(ready)} | 待下载={len(missing)}")
    if missing:
        print("\n待下载（按候选清单 source_url 获取 CC0 100万像素图）：")
        for r, _ in missing:
            print(f"  {r['id']}  {r['script_type']}  {r['title']}  -> {r['source_url']}")
    if args.dry_run:
        return 0
    if not ready:
        print("\n[WARN] 尚无图片就位，未写入 eval_set.csv。", file=sys.stderr)
        return 0

    out = Path(args.output)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "path", "script_type", "calligrapher", "dynasty",
                         "work_title", "source", "license", "note"])
        for r, hit in ready:
            assert hit is not None
            note = (f"clue_level={r['clue_level']}; 作品号={r['work_number']}; "
                    f"文物统一编号={r['object_number']}")
            writer.writerow([
                r["id"], f"data/eval_set/{hit.name}", r["script_type"],
                r["author"], r["dynasty"], r["title"], r["source_url"],
                "CC0", note,
            ])
    print(f"\n已写入 {out}（{len(ready)} 条，授权按 CC0 低阶图填写；若下载 CC BY 4.0 高清图请改填 CC BY 4.0 并署名）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
