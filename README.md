# 基于多智能体协作的中国书法作品智能分析系统

本科毕业设计项目。以 LangGraph 编排 Manager Agent 与三个专业 Agent（书体识别、书家识别、书法知识），完成带证据链的书法作品分析报告，并开展 5 组对比实验。

## 目录结构

```text
src/
  agents/       Manager 与三个专业 Agent
  graph/        CalligraphyState、节点、条件边、StateGraph
  rag/          知识库构建与混合检索
  tools/        VLM 统一接口、OCR、Trace 计量
  fusion/       结果融合与报告生成
  ui/           Streamlit 演示界面
prompts/        Prompt 模板（带版本号）
data/raw|eval_set|annotations   原始图 / 评测集 / 标注 CSV
experiments/   实验配置、运行脚本、原始 Trace 与结果
docs/          文献清单、开题报告、标注规范等过程材料
tests/         单元测试
```

## 快速开始（W1）

```bash
# 1. 安装基础依赖（vision.py 也可用标准库直接运行）
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 VLM_BASE_URL / VLM_API_KEY / VLM_MODEL（OpenAI 兼容接口）

# 3. 离线自测（无需 API Key）
python -m src.tools.vision --image <任意图片路径> --prompt "判断书体" --mock

# 4. 真实调用
python -m src.tools.vision --image <任意图片路径> --prompt "判断书体"
```

## 环境变量

| 变量 | 说明 |
| --- | --- |
| `VLM_BASE_URL` | OpenAI 兼容 API 根地址，如 `https://<provider>/v1` |
| `VLM_API_KEY` |  API 密钥（仅存于本地 `.env`） |
| `VLM_MODEL` | 支持图像输入的多模态模型名 |
| `TEXT_MODEL` | 可选文本模型；留空则复用 `VLM_MODEL` |
| `VLM_TIMEOUT` | 单次请求超时秒数，默认 60 |
| `VLM_MAX_RETRIES` | 失败重试次数，默认 3 |
| `BUDGET_LIMIT_USD` | 预算上限，0 表示不限制 |

## 开发阶段

- W1：仓库与环境、VLM 接口、首批 20 幅样图、文献清单、开题框架
- W2：Pilot 与开题报告；W3：评测集；W4：知识库；W5：Baseline 与评测脚本
- W6：MVP 闭环；W7–W9：专家 Agent / 调度 / 知识增强；W10：Demo 与功能冻结
- W11–W13：5 组正式实验与论文初稿；W14–W16：修订、定稿与答辩

详细周计划见上级目录的《毕设16周详细执行规划_多智能体书法分析系统.md》。
