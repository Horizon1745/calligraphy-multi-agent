# W2 Pilot 批量评测脚本使用说明

> 脚本：`experiments/pilot_eval.py`；配套标注规范：`data/annotations/schema.md`。
> 定位：在 W2 对 20 幅 Pilot 样本跑分，产出书体混淆矩阵与置信度统计，支撑开题报告中的基线指标；W3 扩充到 100 幅后沿用同一脚本与口径。

## 一、准备数据（先做这一步）

1. 收集 20 幅样图：**篆/隶/楷/行/草各 4 幅**，长边 ≤2048px，存到 `data/eval_set/`，命名与 `id` 一致（如 `S001.jpg`）。
2. 在 `data/annotations/eval_set.csv` 中逐行填写，字段见 `schema.md`：
   ```csv
   id,path,script_type,calligrapher,dynasty,work_title,source,license,note
   S001,data/eval_set/S001.jpg,篆书,unknown,unknown,,https://digitalarchive.npm.gov.tw/...,CC0,无题款
   ```
   - `path` 相对项目根目录；留空的行会被自动跳过。
   - `source` 与 `license` 必填，**来源授权不明的图片不要入集**（视觉中国等商业图库图仅可用于个人调试）。
   - 推荐一手开放来源：中国台湾地区台北故宫博物院开放数据（CC0 / CC BY 4.0，附释文与著录）、Wikimedia Commons 公有领域古书画扫描件。

## 二、跑分命令

```bash
cd "D:/code/Last/calligraphy-multi-agent"

# 0) 离线自检（不需要 API Key，用 eval_set.csv 前 4 条验证流水线）
python -m experiments.pilot_eval --mock --limit 4

# 1) 正式 Pilot：20 幅，只评书体（推荐先跑这个）
python -m experiments.pilot_eval

# 2) 2 并发加速；中断后重跑会自动跳过已完成样本
python -m experiments.pilot_eval --workers 2

# 3) 全链路抽样（额外评书家 Top-1/Top-3 与拒答）
python -m experiments.pilot_eval --mode full --workers 2

# 4) 调整低置信度复核阈值，或强制全部重跑
python -m experiments.pilot_eval --abstain-threshold 0.75 --no-resume
```

**费用参考**：`script` 模式每幅约 2 次调用（input_gate + script_agent）、约 1k tokens、约 0.002 元；20 幅约 0.04 元。`full` 模式每幅 6 次调用、约 5k tokens、约 0.01 元。

## 三、输出文件

每次运行生成 `experiments/results/pilot_<时间戳>_<id>/`：

| 文件 | 用途 |
| --- | --- |
| `report.md` | 可直接贴进开题报告/周报：准确率、宏平均 F1、混淆矩阵、各类 P/R/F1、错误样本、费用与耗时 |
| `confusion_matrix.csv` | 5×5+uncertain 混淆矩阵，供论文画图 |
| `predictions.jsonl` | 逐样本预测、真值、置信度、概率、延迟、Token、费用（断点续跑依据） |
| `trace.jsonl` | Agent 级原始 Trace，格式与 `smoke_test_agents.py` 一致，W6 可直接复用 |

## 四、指标口径

- **有效样本**：仅统计 `input_gate` 通过且无调用异常的图；被拦截的截图/无效图单列，不污染准确率。
- **书体 Top-1 准确率**：预测 `script_type` 与标注 `script_type` 一致的比例；`uncertain` 单列为一类，计为错误。
- **宏平均 F1**：只对有样本（support>0）的类别求平均，避免 Pilot 阶段类别不齐时零支持类拉低均值；五类齐全时等价于标准宏平均。
- **低置信度复核**：`confidence < 0.70` 或 `top1 − top2 < 0.15` 标为需人工复核，报告列出具体 id；该阈值为 W2 摸底建议值，正式实验前须在验证集上定稿。
- **书家指标**（`--mode full`）：仅在 `calligrapher` 非 `unknown`/`disputed` 的子集上计算 Top-1、Top-3，避免用存疑标注得出虚高数字。
- **文字线索分层**：含题名/可释文的作品与纯风格作品应分开统计（见 `DeepSeek_API_验证指南.md` 第四节），论文中须说明，不能把读到题名的命中算作纯视觉风格识别能力。

## 五、与后续周次的衔接

1. **W2**：20 幅 Pilot 摸清模型边界，定下置信度拒答阈值与 Prompt 初版；结果写进开题报告。
2. **W3**：扩充至 100 幅并冻结评测集，划出 20 幅验证集用于调 Prompt，其余 80 幅用于正式实验；**禁止对着测试集调提示词**。
3. **W6 / W11–13**：迁移到 LangGraph 时保留 `eval_set.csv` 标注与 Trace 字段口径，5 组对比实验直接复用本脚本的指标计算与混淆矩阵导出，保证结果可比、可复现。
