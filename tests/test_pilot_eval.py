"""W2 Pilot 批量评测脚本的单元测试（离线 mock）。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from experiments.pilot_eval import compute_metrics, load_eval_set, main

CSV_CONTENT = (
    "\ufeffid,path,script_type,calligrapher,dynasty,work_title,source,license,note\n"
    "S001,data/eval_set/S001.jpg,篆书,unknown,unknown,,,CC0,\n"
    "L001,data/eval_set/L001.jpg,隶书,unknown,unknown,,,CC0,\n"
    "K001,data/eval_set/K001.jpg,楷书,unknown,unknown,,,CC0,\n"
    "X001,data/eval_set/X001.jpg,行书,黄庭坚,宋,,,CC0,\n"
    "C001,,草书,unknown,unknown,,,CC0,未收集\n"
)


def _pred(id_: str, gold: str, pred: str, conf: float = 0.9, **extra) -> dict:
    row = {
        "id": id_, "gold": gold, "pred": pred, "confidence": conf,
        "gate_valid": True, "error": None, "probs": {gold: conf},
        "latency_ms": 100.0, "tokens": 500, "cost": 0.001,
    }
    row.update(extra)
    return row


class PilotEvalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.csv = self.root / "eval_set.csv"
        self.csv.write_text(CSV_CONTENT, encoding="utf-8")
        self.out = self.root / "out"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_load_eval_set_handles_bom_and_filters_empty_path(self) -> None:
        rows = load_eval_set(self.csv)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["id"], "S001")
        self.assertNotIn("\ufeffid", rows[0])  # BOM 已去除
        self.assertEqual(rows[3]["calligrapher"], "黄庭坚")

    def test_compute_metrics_confusion_and_f1(self) -> None:
        rows = [
            _pred("S001", "篆书", "篆书"),
            _pred("L001", "隶书", "隶书"),
            _pred("K001", "楷书", "行书", 0.55, gold_calligrapher="钱灃",
                  calligrapher_top1=None, calligrapher_candidates=[]),
            _pred("X001", "行书", "行书", 0.92, gold_calligrapher="黄庭坚",
                  calligrapher_top1="黄庭坚", calligrapher_candidates=["黄庭坚", "米芾", "苏轼"]),
            _pred("BAD", "草书", None, gate_valid=False, gate_reason="截图"),
            _pred("ERR", "草书", None, error="timeout"),
        ]
        m = compute_metrics(rows)
        self.assertEqual(m["total"], 6)
        self.assertEqual(m["valid"], 4)
        self.assertEqual(m["invalid"], 1)
        self.assertEqual(m["errors"], 1)
        self.assertAlmostEqual(m["accuracy"], 0.75)
        self.assertEqual(m["confusion"]["楷书"]["行书"], 1)
        self.assertEqual(m["low_confidence_ids"], ["K001"])
        self.assertEqual(m["calligrapher_evaluable"], 2)
        self.assertEqual(m["calligrapher_top1"], 1)
        self.assertEqual(m["calligrapher_top3"], 1)
        self.assertEqual(m["calligrapher_abstained"], 1)
        self.assertEqual(m["total_tokens"], 3000)
        self.assertAlmostEqual(m["total_cost"], 0.006)

    def test_end_to_end_mock_and_resume(self) -> None:
        code = main(["--mock", "--csv", str(self.csv), "--output-dir", str(self.out)])
        self.assertEqual(code, 0)
        preds = [json.loads(x) for x in (self.out / "predictions.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(preds), 4)
        self.assertTrue((self.out / "report.md").is_file())
        self.assertTrue((self.out / "confusion_matrix.csv").is_file())
        self.assertTrue((self.out / "trace.jsonl").is_file())
        report = (self.out / "report.md").read_text(encoding="utf-8")
        self.assertIn("100.00%", report)
        self.assertIn("宏平均 F1: **1.0000**", report)
        self.assertIn("书家识别", report)

        code2 = main(["--mock", "--csv", str(self.csv), "--output-dir", str(self.out)])
        self.assertEqual(code2, 0)
        preds2 = (self.out / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(preds2), 4)  # 断点续跑不重复追加

    def test_full_mode_mock_reports_calligrapher_hit(self) -> None:
        code = main(["--mock", "--mode", "full", "--csv", str(self.csv), "--output-dir", str(self.out)])
        self.assertEqual(code, 0)
        report = (self.out / "report.md").read_text(encoding="utf-8")
        self.assertIn("Top-1: 1/1 (100.00%)", report)

    def test_empty_eval_set_returns_error(self) -> None:
        empty = self.root / "empty.csv"
        empty.write_text("id,path,script_type\nA001,,楷书\n", encoding="utf-8")
        self.assertEqual(main(["--mock", "--csv", str(empty), "--output-dir", str(self.out)]), 1)


if __name__ == "__main__":
    unittest.main()
