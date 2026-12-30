"""W2 Pilot 批量评测：书体混淆矩阵、置信度阈值分析与书家 Top-K 统计。

与 smoke_test_agents.py 的区别：
- smoke_test_agents 验证「单张图能否跑通链路」；
- 本脚本对 eval_set.csv 中的整批样本跑分，产出可写进开题报告的定量指标。

零第三方依赖（仅标准库），支持断点续跑、并发、离线 mock。
用法：
    python -m experiments.pilot_eval --mock --limit 4
    python -m experiments.pilot_eval --workers 2
    python -m experiments.pilot_eval --mode full --workers 2
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from src.tools.vision import VisionClient, VisionError

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data" / "annotations" / "eval_set.csv"
CONTRACTS_PATH = ROOT / "prompts" / "agent_contracts_v1.json"
RESULTS_DIR = ROOT / "experiments" / "results"

SCRIPT_TYPES = ["篆书", "隶书", "楷书", "行书", "草书"]
CLASSES = SCRIPT_TYPES + ["uncertain"]
UNKNOWN_LABELS = {"", "unknown", "disputed"}


def load_eval_set(csv_path: Path | str) -> list[dict[str, str]]:
    """读取评测集 CSV（兼容 UTF-8 BOM），过滤未填写 path 的占位行。"""
    path = Path(csv_path)
    if not path.is_file():
        raise VisionError(f"评测集不存在: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = [dict(r) for r in csv.DictReader(f)]
    return [r for r in rows if (r.get("path") or "").strip()]


def resolve_image(sample: dict[str, str], image_dir: Path | str | None = None) -> Path:
    raw = Path(sample["path"])
    if image_dir:
        return Path(image_dir) / raw.name
    return raw if raw.is_absolute() else ROOT / raw


def compute_metrics(rows: list[dict[str, Any]], abstain_threshold: float = 0.70) -> dict[str, Any]:
    """根据 predictions 计算书体混淆矩阵、P/R/F1、延迟费用与置信度统计。"""
    valid = [r for r in rows if r.get("gate_valid", True) and not r.get("error")]
    invalid = [r for r in rows if not r.get("gate_valid", True)]
    errors = [r for r in rows if r.get("error")]

    matrix = {g: {p: 0 for p in CLASSES} for g in SCRIPT_TYPES}
    for r in valid:
        gold, pred = r.get("gold"), r.get("pred")
        if gold in matrix and pred in matrix[gold]:
            matrix[gold][pred] += 1

    correct = sum(matrix[g][g] for g in SCRIPT_TYPES)
    accuracy = round(correct / len(valid), 4) if valid else 0.0

    per_class: dict[str, dict[str, Any]] = {}
    f1s: list[float] = []
    for cls in SCRIPT_TYPES:
        tp = matrix[cls][cls]
        support = sum(matrix[cls].values())
        predicted = sum(matrix[g][cls] for g in SCRIPT_TYPES)
        precision = tp / predicted if predicted else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        if support:
            f1s.append(f1)
        per_class[cls] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": support,
        }

    low_conf = [
        r for r in valid
        if (r.get("confidence") or 0.0) < abstain_threshold
        or _margin(r.get("probs") or {}) < 0.15
    ]
    # 仅统计真正跑过 calligrapher_agent（candidates 字段存在）且书家标注可靠的样本
    callig_gold = [
        r for r in valid
        if (r.get("gold_calligrapher") or "").strip().lower() not in UNKNOWN_LABELS
        and r.get("calligrapher_candidates") is not None
    ]
    callig_top1 = sum(
        1 for r in callig_gold
        if r.get("calligrapher_top1")
        and r["calligrapher_top1"].lower() == r["gold_calligrapher"].lower()
    )
    callig_top3 = sum(
        1 for r in callig_gold
        if r.get("gold_calligrapher", "").lower()
        in [c.lower() for c in (r.get("calligrapher_candidates") or [])]
    )
    callig_abstained = sum(1 for r in callig_gold if not r.get("calligrapher_top1"))

    def _avg(key: str) -> float:
        vals = [r.get(key) or 0 for r in rows]
        return round(sum(vals) / len(vals), 1) if vals else 0.0

    return {
        "total": len(rows),
        "valid": len(valid),
        "invalid": len(invalid),
        "errors": len(errors),
        "accuracy": accuracy,
        "macro_f1": round(sum(f1s) / len(f1s), 4),
        "confusion": matrix,
        "per_class": per_class,
        "abstain_threshold": abstain_threshold,
        "low_confidence_count": len(low_conf),
        "low_confidence_ids": [r["id"] for r in low_conf],
        "calligrapher_evaluable": len(callig_gold),
        "calligrapher_top1": callig_top1,
        "calligrapher_top3": callig_top3,
        "calligrapher_abstained": callig_abstained,
        "total_latency_ms": round(sum(r.get("latency_ms") or 0 for r in rows), 1),
        "avg_latency_ms": _avg("latency_ms"),
        "total_tokens": sum(r.get("tokens") or 0 for r in rows),
        "total_cost": round(sum(r.get("cost") or 0 for r in rows), 6),
        "wrong_samples": [
            {"id": r["id"], "gold": r.get("gold"), "pred": r.get("pred"),
             "confidence": r.get("confidence"), "note": r.get("note", "")}
            for r in valid if r.get("gold") != r.get("pred")
        ],
        "invalid_samples": [{"id": r["id"], "reason": r.get("gate_reason", "")} for r in invalid],
        "error_samples": [{"id": r["id"], "error": r.get("error", "")} for r in errors],
    }


def _margin(probs: dict[str, Any]) -> float:
    vals = sorted((float(v) for v in probs.values()), reverse=True)
    return (vals[0] - vals[1]) if len(vals) >= 2 else 1.0


def render_report(metrics: dict[str, Any], mode: str, run_id: str) -> str:
    """生成可直接放进开题报告/周报的 Markdown 报告。"""
    lines = [
        "# W2 Pilot 批量评测报告",
        "",
        f"- run_id: `{run_id}`",
        f"- 模式: `{mode}` | 总样本: {metrics['total']} | 有效: {metrics['valid']} "
        f"| 输入无效: {metrics['invalid']} | 调用异常: {metrics['errors']}",
        f"- 书体 Top-1 准确率: **{metrics['accuracy']:.2%}** | 宏平均 F1: **{metrics['macro_f1']:.4f}**",
        f"- 低置信度需复核（threshold={metrics['abstain_threshold']} 或 top1−top2<0.15）: "
        f"{metrics['low_confidence_count']} 幅 -> {', '.join(metrics['low_confidence_ids']) or '无'}",
        f"- 耗时与成本: 总计 {metrics['total_latency_ms']} ms（均 {metrics['avg_latency_ms']} ms/幅）"
        f" | {metrics['total_tokens']} tokens | {metrics['total_cost']:.5f} 元",
        "",
        "## 混淆矩阵（行=真实，列=预测）",
        "",
        "| 真实 \\ 预测 | " + " | ".join(CLASSES) + " |",
        "| --- | " + " | ".join(["---:"] * len(CLASSES)) + " |",
    ]
    for gold in SCRIPT_TYPES:
        row = metrics["confusion"][gold]
        lines.append(f"| {gold} | " + " | ".join(str(row[p]) for p in CLASSES) + " |")

    lines += ["", "## 各类别指标", "", "| 书体 | Precision | Recall | F1 | Support |", "| --- | ---: | ---: | ---: | ---: |"]
    for cls, m in metrics["per_class"].items():
        lines.append(f"| {cls} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['support']} |")

    if metrics["calligrapher_evaluable"]:
        n = metrics["calligrapher_evaluable"]
        lines += [
            "", "## 书家识别（仅有可靠标注的子集）", "",
            f"- 可评测样本: {n}",
            f"- Top-1: {metrics['calligrapher_top1']}/{n} ({metrics['calligrapher_top1']/n:.2%})",
            f"- Top-3: {metrics['calligrapher_top3']}/{n} ({metrics['calligrapher_top3']/n:.2%})",
            f"- 拒答（无候选）: {metrics['calligrapher_abstained']}/{n} ({metrics['calligrapher_abstained']/n:.2%})",
        ]
    else:
        lines += ["", "## 书家识别", "", "- 本轮为 script 模式，未调用书家 Agent，故不统计书家指标。"]

    lines += ["", "## 错误样本", ""]
    lines += [
        f"- `{w['id']}` 真实={w['gold']} 预测={w['pred']} conf={w['confidence']}"
        for w in metrics["wrong_samples"]
    ] or ["- 无"]
    if metrics["invalid_samples"]:
        lines += ["", "## 输入质检拦截", ""] + [
            f"- `{x['id']}` {x['reason']}" for x in metrics["invalid_samples"]
        ]
    if metrics["error_samples"]:
        lines += ["", "## 调用异常", ""] + [
            f"- `{x['id']}` {x['error']}" for x in metrics["error_samples"]
        ]
    lines += [
        "", "## 口径说明", "",
        "- 仅对 `input_gate` 通过且无调用异常的样本计算书体指标；`uncertain` 单列为一类。",
        "- 宏平均 F1 仅对有样本的类别求平均（support=0 的类别不拉低均值）；五类齐全时等价于标准宏平均。",
        "- 书家 `score` 与 `confidence` 口径不同，本表只统计候选姓名是否命中，不混用分数。",
        "- 含题名/可释文与纯风格样本应分开统计（见验证指南第四节），避免高估纯视觉能力。",
    ]
    return "\n".join(lines) + "\n"


def _contract_prompt(contracts: dict[str, Any], name: str, **templates: str) -> tuple[str, str]:
    agent = contracts["agents"][name]
    prompt = agent["user"]
    for key, value in templates.items():
        prompt = prompt.replace("{" + key + "}", value)
    return agent["system"], prompt


def _mock_call(name: str, sample: dict[str, str]) -> dict[str, Any]:
    """离线 mock：按真值生成结构化输出，用于验证评测流水线。"""
    gold = sample.get("script_type", "行书")
    if name == "input_gate":
        return {"is_valid": True, "image_type": "mock", "reason": "模拟通过"}
    if name == "script_agent":
        probs = {c: (0.90 if c == gold else 0.10 / 4) for c in SCRIPT_TYPES}
        return {
            "script_type": gold, "confidence": 0.90, "probs": probs,
            "visual_evidence": ["mock"], "need_more_info": False, "notice": "MOCK",
        }
    if name == "calligrapher_agent":
        return {
            "candidates": [{"name": sample.get("calligrapher", "unknown"), "score": 0.70, "evidence": "mock"}],
            "abstained": False, "confidence": 0.70, "note": "MOCK",
        }
    if name == "manager":
        return {"plan": {"experts": [], "mode": "parallel", "fallback": "abstain_if_uncertain"}, "reason": "MOCK"}
    if name == "knowledge_agent":
        return {"rag_enabled": False, "facts": [], "uncovered": "MOCK", "general_note": "MOCK"}
    return {"report_markdown": "MOCK", "conflicts": [], "uncertainty": "MOCK"}


def run_one(
    client: VisionClient,
    contracts: dict[str, Any],
    sample: dict[str, str],
    image_path: Path,
    mode: str = "script",
    mock: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """对单幅样本执行完整评测链路，返回 (prediction, trace_rows)。"""
    run_id = f"pilot_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    trace: list[dict[str, Any]] = []
    pred: dict[str, Any] = {
        "id": sample["id"],
        "gold": sample.get("script_type", ""),
        "gold_calligrapher": sample.get("calligrapher", ""),
        "note": sample.get("note", ""),
        "gate_valid": False,
        "pred": None,
        "confidence": 0.0,
        "probs": {},
        "calligrapher_candidates": [],
        "calligrapher_top1": None,
        "latency_ms": 0.0,
        "tokens": 0,
        "cost": 0.0,
        "error": None,
    }

    def call(name: str, use_image: bool = False, **templates: str) -> dict[str, Any]:
        system, prompt = _contract_prompt(contracts, name, **templates)
        if mock:
            parsed = _mock_call(name, sample)
            resp = client.call(prompt, image_path=None, json_mode=True, mock=True, mock_payload=parsed)
        else:
            resp = client.call(
                prompt=prompt, image_path=image_path if use_image else None,
                system_prompt=system, json_mode=True,
            )
        cost = client.estimate_cost(resp.usage)
        trace.append({
            "run_id": run_id, "sample_id": sample["id"], "agent": name,
            "model": resp.model, "mock": resp.mock,
            "image": str(image_path) if use_image else None,
            "latency_ms": resp.latency_ms, "usage": resp.usage,
            "estimated_cost": round(cost, 6),
            "output": resp.parsed if resp.parsed is not None else resp.text,
        })
        pred["latency_ms"] += resp.latency_ms
        pred["tokens"] += resp.usage.get("total_tokens", 0)
        pred["cost"] += cost
        return resp.parsed if isinstance(resp.parsed, dict) else {}

    try:
        gate = call("input_gate", use_image=True)
        pred["gate_valid"] = bool(gate.get("is_valid", False))
        pred["gate_reason"] = gate.get("reason", "")
        if not pred["gate_valid"]:
            return pred, trace

        script = call("script_agent", use_image=True)
        pred["pred"] = script.get("script_type")
        pred["confidence"] = script.get("confidence", 0.0)
        pred["probs"] = script.get("probs") or {}
        pred["need_more_info"] = script.get("need_more_info")
        if mode == "full":
            call("manager", use_image=True)
            callig = call(
                "calligrapher_agent", use_image=True,
                script_result=json.dumps(pred, ensure_ascii=False),
            )
            cands = callig.get("candidates") or []
            pred["calligrapher_candidates"] = [c.get("name", "") for c in cands if isinstance(c, dict)]
            pred["calligrapher_top1"] = pred["calligrapher_candidates"][0] if pred["calligrapher_candidates"] else None
            call("knowledge_agent", script_result=json.dumps(pred, ensure_ascii=False), calligrapher_result=json.dumps(callig, ensure_ascii=False))
            call("fusion", script_result=json.dumps(pred, ensure_ascii=False), calligrapher_result=json.dumps(callig, ensure_ascii=False), knowledge_result="{}")
    except (VisionError, OSError) as exc:
        pred["error"] = str(exc)
    pred["latency_ms"] = round(pred["latency_ms"], 1)
    pred["cost"] = round(pred["cost"], 6)
    return pred, trace


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="W2 Pilot 批量评测与混淆矩阵")
    parser.add_argument("--csv", default=str(DEFAULT_CSV), help="评测集 CSV 路径")
    parser.add_argument("--image-dir", default=None, help="若指定，用该目录下与 path 同名的图片")
    parser.add_argument("--mode", choices=["script", "full"], default="script", help="script=仅书体；full=全链路")
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条（0=全部）")
    parser.add_argument("--workers", type=int, default=1, help="并发数")
    parser.add_argument("--abstain-threshold", type=float, default=0.70, help="低置信度复核阈值")
    parser.add_argument("--mock", action="store_true", help="离线模拟模式（不调用真实 API）")
    parser.add_argument("--no-resume", action="store_true", help="忽略已有 predictions.jsonl，全部重跑")
    parser.add_argument("--output-dir", default=None, help="自定义输出目录")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    samples = load_eval_set(args.csv)
    if args.limit > 0:
        samples = samples[:args.limit]
    if not samples:
        print("[ERROR] 评测集为空或所有行都未填写 path。请先在 data/annotations/eval_set.csv 中录入样本。", file=sys.stderr)
        return 1

    out_dir = Path(args.output_dir) if args.output_dir else RESULTS_DIR / f"pilot_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    pred_path = out_dir / "predictions.jsonl"
    trace_path = out_dir / "trace.jsonl"

    done: dict[str, dict[str, Any]] = {}
    if pred_path.exists() and not args.no_resume:
        for line in pred_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["id"]] = row
        print(f"[RESUME] 已跳过 {len(done)} 条已完成样本")

    todo = [s for s in samples if s["id"] not in done]
    contracts = json.loads(CONTRACTS_PATH.read_text(encoding="utf-8"))
    client = VisionClient()
    if not args.mock and not client.is_configured():
        print("[ERROR] 未配置 API，请检查 .env 或使用 --mock。", file=sys.stderr)
        return 1

    with pred_path.open("a", encoding="utf-8") as pf, trace_path.open("a", encoding="utf-8") as tf:
        if args.workers <= 1:
            iterator = (
                (s, run_one(client, contracts, s, resolve_image(s, args.image_dir), args.mode, args.mock))
                for s in todo
            )
            for s, (pred, traces) in iterator:
                pf.write(json.dumps(pred, ensure_ascii=False) + "\n")
                for t in traces:
                    tf.write(json.dumps(t, ensure_ascii=False) + "\n")
                pf.flush(); tf.flush()
                _print_one(s, pred)
        else:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futures = {
                    pool.submit(run_one, client, contracts, s, resolve_image(s, args.image_dir), args.mode, args.mock): s
                    for s in todo
                }
                for fut in as_completed(futures):
                    s = futures[fut]
                    pred, traces = fut.result()
                    pf.write(json.dumps(pred, ensure_ascii=False) + "\n")
                    for t in traces:
                        tf.write(json.dumps(t, ensure_ascii=False) + "\n")
                    pf.flush(); tf.flush()
                    _print_one(s, pred)

    # pred_path 同时包含断点续跑前的旧行与本次新增行
    sample_ids = {s["id"] for s in samples}
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for line in pred_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r["id"] in sample_ids and r["id"] not in seen:
            seen.add(r["id"])
            unique.append(r)

    metrics = compute_metrics(unique, args.abstain_threshold)
    report = render_report(metrics, args.mode, out_dir.name)
    (out_dir / "report.md").write_text(report, encoding="utf-8")
    with (out_dir / "confusion_matrix.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["gold\\pred"] + CLASSES)
        for g in SCRIPT_TYPES:
            writer.writerow([g] + [metrics["confusion"][g][p] for p in CLASSES])

    print("\n--- 汇总 ---")
    print(f"样本={metrics['total']} | 有效={metrics['valid']} | 书体准确率={metrics['accuracy']:.2%} "
          f"| 宏平均F1={metrics['macro_f1']:.4f} | tokens={metrics['total_tokens']} "
          f"| 费用={metrics['total_cost']:.5f} 元")
    print(f"output={out_dir}")
    return 0


def _print_one(sample: dict[str, str], pred: dict[str, Any]) -> None:
    if pred.get("error"):
        print(f"[{sample['id']}] ERROR | {pred['error']}")
    elif not pred.get("gate_valid"):
        print(f"[{sample['id']}] INVALID | {pred.get('gate_reason', '')}")
    else:
        flag = "OK " if pred.get("pred") == sample.get("script_type") else "MISS"
        print(f"[{sample['id']}] {flag} | gold={sample.get('script_type')} pred={pred.get('pred')} "
              f"conf={pred.get('confidence')} | {pred.get('latency_ms')}ms")


if __name__ == "__main__":
    raise SystemExit(main())
