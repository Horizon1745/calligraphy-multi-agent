"""多 Agent 调用链路冒烟测试（无需安装 LangGraph，验证 API + Agent 契约 + Trace）。

用途：
- W1/W2 用 DeepSeek (deepseek-flash) 快速验证「Manager → 三个专家 Agent → 结果融合」能真实跑通；
- 用法：填好 .env 后执行 `python -m experiments.smoke_test_agents --image <图片路径>`；
- 没有 API Key 时可用 `--mock` 验证代码链路；
- 本脚本仅作链路验证，不产出正式实验指标（W6 迁移到 LangGraph，W11–13 跑正式实验）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from src.tools.vision import VisionClient, VisionError

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS_PATH = ROOT / "prompts" / "agent_contracts_v1.json"
RESULTS_DIR = ROOT / "experiments" / "results"

MOCK_PAYLOADS: dict[str, dict[str, Any]] = {
    "input_gate": {
        "is_valid": True,
        "image_type": "中国书法作品照片",
        "reason": "以汉字书法笔迹为主体，可进入分析流程",
        "notice": "MOCK",
    },
    "manager": {
        "plan": {
            "experts": ["script_agent", "calligrapher_agent", "knowledge_agent"],
            "mode": "parallel",
            "fallback": "abstain_if_uncertain",
        },
        "reason": "三个专家分工并行，书家不确定时拒答",
        "notice": "MOCK",
    },
    "script_agent": {
        "script_type": "行书",
        "confidence": 0.86,
        "probs": {"篆书": 0.01, "隶书": 0.02, "楷书": 0.07, "行书": 0.86, "草书": 0.04},
        "visual_evidence": ["笔画连带、牵丝明显", "结体欹侧有动势", "行气贯通"],
        "need_more_info": False,
        "notice": "MOCK",
    },
    "calligrapher_agent": {
        "candidates": [{"name": "王羲之", "score": 0.62, "evidence": "行书流美、笔势飘逸（模拟）"}],
        "abstained": False,
        "confidence": 0.62,
        "note": "仅作链路验证的模拟候选，非真实判断",
        "notice": "MOCK",
    },
    "knowledge_agent": {
        "rag_enabled": False,
        "facts": [],
        "uncovered": "本地知识库尚未接入（W4 建设）",
        "general_note": "行书介于楷书与草书之间，兼顾可读性与书写节奏。",
        "notice": "MOCK",
    },
    "fusion": {
        "report_markdown": "## 书法作品分析报告（MOCK）\n- 书体：行书（置信度 0.86）\n- 书家候选：王羲之（仅模拟）\n- 说明：知识库未接入，须在 W4 后补充引用。",
        "conflicts": [],
        "uncertainty": "当前为冒烟测试模拟输出，不可作为分析结论。",
        "notice": "MOCK",
    },
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="多 Agent 调用链路冒烟测试")
    parser.add_argument("--image", default=None, help="书法作品图片路径；不传则纯文本调用")
    parser.add_argument("--mock", action="store_true", help="离线模拟模式（不调用真实 API）")
    parser.add_argument("--mock-invalid", action="store_true", help="mock 模式下模拟无效输入（测试门禁短路）")
    parser.add_argument("--skip-gate", action="store_true", help="跳过输入质检，强行执行专家链路（调试用）")
    parser.add_argument("--env", default=None, help="自定义 .env 路径")
    parser.add_argument("--trace", default=None, help="Trace JSONL 输出路径")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    contracts = json.loads(CONTRACTS_PATH.read_text(encoding="utf-8"))["agents"]
    client = VisionClient(env_path=args.env)
    if not args.mock and not client.is_configured():
        print("[ERROR] 未配置模型 API。请复制 .env.example 为 .env 并填写 VLM_API_KEY，或使用 --mock。", file=sys.stderr)
        return 1

    run_id = f"smoke_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    trace: list[dict[str, Any]] = []
    results: dict[str, Any] = {}
    mock_payloads = dict(MOCK_PAYLOADS)
    if args.mock_invalid:
        mock_payloads["input_gate"] = {
            "is_valid": False,
            "image_type": "题目/页面截图",
            "reason": "包含 UI 元素与说明文字，非书法作品主体",
            "notice": "MOCK",
        }

    def call_agent(name: str, use_image: bool = False, **templates: str) -> Any:
        agent = contracts[name]
        prompt = agent["user"]
        for key, value in templates.items():
            prompt = prompt.replace("{" + key + "}", value)
        sent_image = args.image if use_image else None
        resp = client.call(
            prompt=prompt,
            image_path=sent_image,
            system_prompt=agent["system"],
            json_mode=True,
            mock=args.mock,
            mock_payload=mock_payloads.get(name) if args.mock else None,
        )
        cost = client.estimate_cost(resp.usage)
        trace.append(
            {
                "run_id": run_id,
                "agent": name,
                "model": resp.model,
                "mock": resp.mock,
                "image": str(sent_image) if sent_image else None,
                "latency_ms": resp.latency_ms,
                "usage": resp.usage,
                "estimated_cost": round(cost, 6),
                "output": resp.parsed if resp.parsed is not None else resp.text,
            }
        )
        total = resp.usage.get("total_tokens", 0)
        print(
            f"[{name}] ok | tokens={total} | {resp.latency_ms}ms | "
            f"cost={cost:.5f} | mock={resp.mock}"
        )
        return resp.parsed if resp.parsed is not None else {"raw": resp.text}

    try:
        if args.image and not args.skip_gate:
            results["input_gate"] = call_agent("input_gate", use_image=True)
            if not results["input_gate"].get("is_valid", False):
                RESULTS_DIR.mkdir(parents=True, exist_ok=True)
                trace_path = Path(args.trace) if args.trace else RESULTS_DIR / f"{run_id}.jsonl"
                with trace_path.open("w", encoding="utf-8") as f:
                    for row in trace:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                print("\n--- 输入质检未通过，已终止后续 Agent ---")
                print(f"类型：{results['input_gate'].get('image_type', '未知')}")
                print(f"原因：{results['input_gate'].get('reason', '未知')}")
                print(f"trace={trace_path}")
                print("请换用真正的中国书法作品图像；调试时可用 --skip-gate 跳过本门禁。")
                return 0
        results["manager"] = call_agent("manager", use_image=args.image is not None)
        results["script_agent"] = call_agent("script_agent", use_image=args.image is not None)
        results["calligrapher_agent"] = call_agent(
            "calligrapher_agent",
            use_image=args.image is not None,
            script_result=json.dumps(results["script_agent"], ensure_ascii=False),
        )
        results["knowledge_agent"] = call_agent(
            "knowledge_agent",
            script_result=json.dumps(results["script_agent"], ensure_ascii=False),
            calligrapher_result=json.dumps(results["calligrapher_agent"], ensure_ascii=False),
        )
        results["fusion"] = call_agent(
            "fusion",
            script_result=json.dumps(results["script_agent"], ensure_ascii=False),
            calligrapher_result=json.dumps(results["calligrapher_agent"], ensure_ascii=False),
            knowledge_result=json.dumps(results["knowledge_agent"], ensure_ascii=False),
        )
    except VisionError as exc:
        print(f"[ERROR] Agent 调用失败: {exc}", file=sys.stderr)
        return 1

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    trace_path = Path(args.trace) if args.trace else RESULTS_DIR / f"{run_id}.jsonl"
    with trace_path.open("w", encoding="utf-8") as f:
        for row in trace:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    total_tokens = sum(r["usage"].get("total_tokens", 0) for r in trace)
    total_cost = sum(r["estimated_cost"] for r in trace)
    print("\n--- 汇总 ---")
    print(f"run_id={run_id} | agents={len(trace)} | tokens={total_tokens} | cost={total_cost:.5f}")
    print(f"trace={trace_path}")
    print("\n--- 融合报告 ---")
    print(results["fusion"].get("report_markdown", json.dumps(results["fusion"], ensure_ascii=False)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
