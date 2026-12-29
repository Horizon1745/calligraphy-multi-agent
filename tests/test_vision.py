"""W1 自检：VLM 接口基础功能的单元测试（仅标准库）。"""

import json
import tempfile
import unittest
from pathlib import Path

from src.tools.vision import VisionClient, VisionError, encode_image, extract_json


class TestVisionTools(unittest.TestCase):
    def test_extract_json_plain(self):
        self.assertEqual(extract_json('{"a": 1}'), {"a": 1})

    def test_extract_json_fenced(self):
        text = '说明如下：\n```json\n{"script_type": "行书"}\n```\n以上。'
        self.assertEqual(extract_json(text), {"script_type": "行书"})

    def test_extract_json_embedded(self):
        self.assertEqual(extract_json('结果是 {"ok": true} 结束'), {"ok": True})

    def test_extract_json_invalid(self):
        with self.assertRaises(VisionError):
            extract_json("这不是 JSON")

    def test_encode_image_missing(self):
        with self.assertRaises(VisionError):
            encode_image("/nonexistent/image.jpg")

    def test_encode_image_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.png"
            path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
            data_url = encode_image(path)
            self.assertTrue(data_url.startswith("data:image/png;base64,"))
            self.assertGreater(len(data_url), 40)

    def test_mock_response(self):
        client = VisionClient(env_path=Path(tempfile.gettempdir()) / "__no_env__")
        resp = client.call(prompt="判断书体", mock=True)
        self.assertTrue(resp.mock)
        self.assertEqual(resp.parsed["script_type"], "楷书")
        self.assertEqual(resp.usage["total_tokens"], 416)
        self.assertEqual(json.loads(resp.text), resp.parsed)

    def test_unconfigured_raises(self):
        client = VisionClient(
            api_key="", base_url="", model="", env_path=Path(tempfile.gettempdir()) / "__no_env__"
        )
        with self.assertRaises(VisionError):
            client.call(prompt="判断书体")


if __name__ == "__main__":
    unittest.main()
