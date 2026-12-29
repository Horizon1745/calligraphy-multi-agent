"""冒烟测试输入质检门禁的单元测试（离线 mock，不调用真实 API）。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from experiments.smoke_test_agents import main


class SmokeInputGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.image = self.root / "sample.jpg"
        self.image.write_bytes(b"fake-jpeg-bytes")
        self.trace = self.root / "trace.jsonl"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _rows(self) -> list[dict]:
        return [json.loads(line) for line in self.trace.read_text(encoding="utf-8").splitlines()]

    def test_valid_image_runs_gate_plus_five_agents(self) -> None:
        code = main(["--mock", "--image", str(self.image), "--trace", str(self.trace)])
        self.assertEqual(code, 0)
        rows = self._rows()
        self.assertEqual([r["agent"] for r in rows],
                         ["input_gate", "manager", "script_agent", "calligrapher_agent", "knowledge_agent", "fusion"])
        self.assertTrue(rows[0]["output"]["is_valid"])
        self.assertTrue(all(r["mock"] for r in rows))

    def test_invalid_image_short_circuits(self) -> None:
        code = main([
            "--mock", "--mock-invalid", "--image", str(self.image),
            "--trace", str(self.trace),
        ])
        self.assertEqual(code, 0)
        rows = self._rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["agent"], "input_gate")
        self.assertFalse(rows[0]["output"]["is_valid"])

    def test_skip_gate_bypasses_check(self) -> None:
        code = main([
            "--mock", "--mock-invalid", "--skip-gate", "--image", str(self.image),
            "--trace", str(self.trace),
        ])
        self.assertEqual(code, 0)
        rows = self._rows()
        self.assertEqual(len(rows), 5)
        self.assertNotIn("input_gate", [r["agent"] for r in rows])


if __name__ == "__main__":
    unittest.main()
