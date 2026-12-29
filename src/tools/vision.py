"""统一的视觉语言模型（VLM）调用接口。

设计目标（W1）：
- 零第三方依赖即可运行（仅标准库），降低环境配置风险；
- 兼容任意 OpenAI Chat Completions 风格的多模态接口；
- 统一处理图片 base64 编码、超时重试、结构化 JSON 解析与 Token 统计；
- 提供 --mock 离线模式，便于在没有 API Key 时验证调用链路。

后续所有 Agent 都应通过本模块调用模型，以便统一替换模型与统计成本。
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"

IMAGE_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}


class VisionError(RuntimeError):
    """模型调用或返回解析失败。"""


def load_env(path: Path | str | None = None) -> None:
    """轻量读取 .env，不覆盖已存在的环境变量，不依赖 python-dotenv。"""
    env_path = Path(path) if path else DEFAULT_ENV_PATH
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def encode_image(image_path: Path | str) -> str:
    """将本地图片编码为可直接放入 chat messages 的 data URL。"""
    path = Path(image_path)
    if not path.is_file():
        raise VisionError(f"图片不存在: {path}")
    mime = IMAGE_MIME.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0]
    if not mime or not mime.startswith("image/"):
        raise VisionError(f"不支持的图片格式: {path.suffix}")
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def extract_json(text: str) -> Any:
    """从模型文本中提取 JSON，兼容 ```json 代码块与前后说明文字。"""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start = cleaned.find(opener)
        end = cleaned.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise VisionError("模型返回内容无法解析为 JSON")


@dataclass
class VisionResponse:
    text: str
    parsed: Any
    usage: dict[str, int]
    latency_ms: float
    model: str
    mock: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class VisionClient:
    """OpenAI 兼容多模态接口客户端。"""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        env_path: Path | str | None = None,
    ) -> None:
        load_env(env_path)
        self.api_key = api_key or os.getenv("VLM_API_KEY", "")
        self.base_url = (base_url or os.getenv("VLM_BASE_URL", "")).rstrip("/")
        self.model = model or os.getenv("VLM_MODEL", "")
        self.timeout = float(timeout or os.getenv("VLM_TIMEOUT", "60"))
        self.max_retries = int(max_retries or os.getenv("VLM_MAX_RETRIES", "3"))
        self.input_price = float(os.getenv("VLM_INPUT_PRICE_PER_1M", "0"))
        self.output_price = float(os.getenv("VLM_OUTPUT_PRICE_PER_1M", "0"))
        self.reasoning_effort = os.getenv("VLM_REASONING_EFFORT", "").strip()

    def is_configured(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    def estimate_cost(self, usage: dict[str, int]) -> float:
        """按每百万 Token 单价估算单次费用（币种由 .env 单价决定）；未配置单价时返回 0。"""
        return (
            usage.get("prompt_tokens", 0) / 1e6 * self.input_price
            + usage.get("completion_tokens", 0) / 1e6 * self.output_price
        )

    # 兼容旧调用名
    estimate_cost_usd = estimate_cost

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured():
            raise VisionError(
                "模型未配置。请在 .env 中填写 VLM_BASE_URL / VLM_API_KEY / VLM_MODEL，"
                "或使用 --mock 进行离线链路测试。"
            )
        url = f"{self.base_url}/chat/completions"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            request = urllib.request.Request(
                url,
                data=body,
                method="POST",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "calligraphy-multi-agent/0.1",
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
                last_error = VisionError(f"HTTP {exc.code}: {detail}")
                if exc.code not in (408, 429, 500, 502, 503, 504):
                    raise last_error
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = VisionError(f"网络/超时错误: {exc}")
            if attempt < self.max_retries:
                time.sleep(min(2 ** (attempt - 1), 8))
        raise last_error or VisionError("模型调用失败")

    @staticmethod
    def _mock_response(model: str, mock_payload: dict[str, Any] | None = None) -> VisionResponse:
        """离线自检用假响应；mock=True 标记，禁止用于正式实验。"""
        parsed = mock_payload or {
            "script_type": "楷书",
            "confidence": 0.81,
            "probs": {"篆书": 0.03, "隶书": 0.05, "楷书": 0.81, "行书": 0.09, "草书": 0.02},
            "visual_evidence": ["横平竖直、结体端正", "笔画起收分明", "章法整齐"],
            "need_more_info": False,
            "notice": "MOCK RESPONSE - NOT A REAL MODEL OUTPUT",
        }
        return VisionResponse(
            text=json.dumps(parsed, ensure_ascii=False),
            parsed=parsed,
            usage={"prompt_tokens": 320, "completion_tokens": 96, "total_tokens": 416},
            latency_ms=12.0,
            model=model or "mock-vlm",
            mock=True,
        )

    def call(
        self,
        prompt: str,
        image_path: Path | str | None = None,
        system_prompt: str | None = None,
        json_mode: bool = True,
        temperature: float = 0.0,
        mock: bool = False,
        mock_payload: dict[str, Any] | None = None,
    ) -> VisionResponse:
        """执行一次多模态调用；返回文本、JSON 解析结果、Token 与耗时。"""
        start = time.perf_counter()
        if mock:
            return self._mock_response(self.model, mock_payload)

        messages: list[dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        user_content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        if image_path is not None:
            user_content.append(
                {"type": "image_url", "image_url": {"url": encode_image(image_path)}}
            )
        messages.append({"role": "user", "content": user_content})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort

        data = self._post(payload)
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise VisionError(f"返回结构异常: {str(data)[:400]}") from exc

        raw_usage = data.get("usage") or {}
        usage = {
            "prompt_tokens": int(raw_usage.get("prompt_tokens", 0)),
            "completion_tokens": int(raw_usage.get("completion_tokens", 0)),
            "total_tokens": int(raw_usage.get("total_tokens", 0)),
        }
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        parsed = extract_json(text) if json_mode and text.strip() else None
        return VisionResponse(
            text=text,
            parsed=parsed,
            usage=usage,
            latency_ms=latency_ms,
            model=data.get("model", self.model),
            mock=False,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VLM 统一调用接口自检工具")
    parser.add_argument("--image", help="本地图片路径（可选，mock 模式也接受仅检查路径）")
    parser.add_argument("--prompt", default="请判断这幅书法作品的书体，输出 JSON。")
    parser.add_argument("--system", default=None)
    parser.add_argument("--mock", action="store_true", help="离线模拟模式（不调用真实 API）")
    parser.add_argument("--no-json", action="store_true", help="不要求模型返回 JSON")
    parser.add_argument("--env", default=None, help="自定义 .env 路径")
    parser.add_argument("--output", default=None, help="将结果写入 JSON 文件")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    client = VisionClient(env_path=args.env)
    try:
        resp = client.call(
            prompt=args.prompt,
            image_path=args.image,
            system_prompt=args.system,
            json_mode=not args.no_json,
            mock=args.mock,
        )
    except VisionError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    result = resp.to_dict()
    result["estimated_cost"] = round(client.estimate_cost(resp.usage), 6)
    if args.image:
        result["image"] = str(args.image)
    output = json.dumps(result, ensure_ascii=False, indent=2)
    print(output)
    print(
        f"\n[TOKEN] prompt={resp.usage['prompt_tokens']} "
        f"completion={resp.usage['completion_tokens']} "
        f"total={resp.usage['total_tokens']} | latency={resp.latency_ms}ms "
        f"| model={resp.model} | mock={resp.mock}"
    )
    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
