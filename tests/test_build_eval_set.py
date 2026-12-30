"""评测集候选清单导入脚本的单元测试。"""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from experiments.build_eval_set import main


class BuildEvalSetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.candidates = self.root / "candidates.csv"
        with self.candidates.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "script_type", "title", "author", "dynasty", "work_number",
                        "object_number", "transcription_excerpt", "clue_level",
                        "source_url", "license", "note"])
            w.writerow(["S001", "篆书", "测试篆书轴", "某书家", "清", "赠书00000100000",
                        "赠书000001N000000000", "释文", "medium", "https://example.org/1",
                        "CC0 / CC BY 4.0", ""])
            w.writerow(["X001", "行书", "测试行书轴", "某书家", "宋", "故书00000200000",
                        "故书000002N000000000", "释文", "high", "https://example.org/2",
                        "CC0 / CC BY 4.0", ""])
        self.img_dir = self.root / "images"
        self.img_dir.mkdir()
        self.out = self.root / "eval_set.csv"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_dry_run_lists_missing(self) -> None:
        self.assertEqual(main(["--candidates", str(self.candidates),
                               "--image-dir", str(self.img_dir),
                               "--output", str(self.out), "--dry-run"]), 0)
        self.assertFalse(self.out.exists())

    def test_generates_eval_csv_for_ready_images(self) -> None:
        (self.img_dir / "S001.jpg").write_bytes(b"fake")
        code = main(["--candidates", str(self.candidates),
                     "--image-dir", str(self.img_dir), "--output", str(self.out)])
        self.assertEqual(code, 0)
        with self.out.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], "S001")
        self.assertEqual(rows[0]["path"], "data/eval_set/S001.jpg")
        self.assertEqual(rows[0]["license"], "CC0")
        self.assertEqual(rows[0]["calligrapher"], "某书家")
        self.assertIn("clue_level=medium", rows[0]["note"])
        self.assertIn("赠书00000100000", rows[0]["note"])

    def test_ids_whitelist_filters_rows(self) -> None:
        (self.img_dir / "S001.jpg").write_bytes(b"fake")
        (self.img_dir / "X001.jpg").write_bytes(b"fake")
        code = main(["--candidates", str(self.candidates),
                     "--image-dir", str(self.img_dir), "--output", str(self.out),
                     "--ids", "X001"])
        self.assertEqual(code, 0)
        with self.out.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([r["id"] for r in rows], ["X001"])


if __name__ == "__main__":
    unittest.main()
