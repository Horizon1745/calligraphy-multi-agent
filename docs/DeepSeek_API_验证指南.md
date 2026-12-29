# 用 DeepSeek API 验证多 Agent 调用链路

> 目标：花几毛钱、30 分钟，先确认「API 连通 → 图像可输入 → JSON 可解析 → 5 个 Agent 依次跑通 → Trace/Token 正常记录」，再推进 W2 Pilot 与 W6 LangGraph 编排。

## 一、为什么 DeepSeek 可以直接用（已核对官方文档）

| 事实 | 说明 |
| --- | --- |
| 模型 | `deepseek-flash`（当前版本 DeepSeek-V4.1-Flash-1214）**支持图像理解**、JSON 输出、Tool Calls；`deepseek-v4-pro` 不支持图像理解 |
| Base URL（OpenAI 格式） | `https://api.deepseek.com`，端点 `POST /chat/completions` |
| 图片格式 | JPEG / PNG / GIF / WebP；支持 base64 `data:` URL（与本项目 `src/tools/vision.py` 已实现的格式完全一致） |
| 图片上限 | 单图 ≤32 MiB、请求体 ≤48 MiB、单边 ≤8192px；图片按尺寸折算 token，单张上限 **1024 tokens** |
| JSON 模式 | 支持 `response_format: {"type": "json_object"}`，必须在系统/用户消息中明确要求输出 JSON |
| 思考强度 | `reasoning_effort: none / low / high / max`，默认 `high`；冒烟测试设 `none` 更快更省 |
| 价格参考 | 空闲时段输入 1 元/百万 token、输出 4 元/百万 token（高峰翻倍；缓存命中 0.02 元/百万） |

官方文档：
- 图像理解：https://api-docs.deepseek.com/zh-cn/guides/vision/
- Chat Completions：https://api-docs.deepseek.com/zh-cn/api/create-chat-completion/
- 模型与价格：https://api-docs.deepseek.com/zh-cn/quick_start/pricing

> 价格与模型会变动，正式实验前请重新核对价格页并更新 `.env` 中的单价字段。

## 二、三步跑通

### 第 1 步：获取 API Key 并配置
1. 打开 https://platform.deepseek.com，注册并充值（几元即可），创建 API Key。
2. 在项目目录执行：
   ```bash
   cd "D:/code/Last/calligraphy-multi-agent"
   cp .env.example .env
   ```
3. 编辑 `.env`，只填入 `VLM_API_KEY=<你的密钥>`；其余已预设为 DeepSeek：
   ```ini
   VLM_BASE_URL=https://api.deepseek.com
   VLM_API_KEY=sk-xxxxxxxx
   VLM_MODEL=deepseek-flash
   VLM_REASONING_EFFORT=none
   VLM_INPUT_PRICE_PER_1M=1
   VLM_OUTPUT_PRICE_PER_1M=4
   ```
   `.env` 已被 `.gitignore` 忽略，**不会上传到 GitHub**。

### 第 2 步：验证单次图片调用（确认视觉 + JSON + Token）
```bash
python -m src.tools.vision --image "C:/Users/Lenovo/Desktop/75a35d406641cb8168314e9864451ec1.jpg" --prompt "判断这幅书法作品的书体，从篆书/隶书/楷书/行书/草书中选一类，并给出三条视觉依据，严格输出 JSON"
```
期望看到：结构化 JSON + `[TOKEN] prompt=... completion=... total=...`。

### 第 3 步：验证 5 个 Agent 的调用链路
```bash
python -m experiments.smoke_test_agents --image "C:/Users/Lenovo/Desktop/75a35d406641cb8168314e9864451ec1.jpg"
```
脚本先执行 `input_gate`（输入质检），通过后依次调用：`manager` → `script_agent`（带图）→ `calligrapher_agent`（带图 + 书体结果）→ `knowledge_agent`（说明 RAG 未接入，禁止编造）→ `fusion`（生成报告）。
输出保存在 `experiments/results/smoke_*.jsonl`，每行是一个 Agent 的耗时、Token 与费用。

- 若输入不是书法作品（截图、海报、UI 页面、英文花体等），`input_gate` 会直接短路终止，避免产出伪结论；调试时可用 `--skip-gate` 强行跑完专家链路。
- **成本估算**：单次完整链路 6 次调用约 6–10k token，约 **0.02–0.05 元**；被门禁拦截时仅 1 次调用，约 0.005 元。

## 三、常见问题

| 现象 | 原因与处理 |
| --- | --- |
| `401 Unauthorized` | API Key 填错或未生效，检查 `.env` 中是否有多余空格 |
| `404` / 模型不存在 | 确认 `VLM_MODEL=deepseek-flash`；不要用已下线的旧名 |
| 返回内容为空 | JSON 模式下若内容不符要求，API 可能将非 JSON 字符替换为空格；检查 Prompt 是否明确要求"严格输出 JSON" |
| 响应很慢、Token 很高 | 默认开启思考模式；设 `VLM_REASONING_EFFORT=none` 或 `low` |
| 证书吊销检查失败（`CRYPT_E_NO_REVOCATION_CHECK`） | 本仓库已为本地代理配置 `http.sslverify=false`；网络正常后可 `git config --unset http.sslVerify` |
| 知识 Agent 说"知识库未接入" | 这是预期行为：RAG 在 W4 建设；当前阶段禁止它凭空编造史实 |

## 四、如何判断一次冒烟测试结果是否正确

**先分清两层验证**，不要把"链路跑通"误当成"分析结果可信"：

| 层次 | 看什么 | 通过标准 |
| --- | --- | --- |
| 工程链路 | 每个 Agent 是否真实调用 `mock=False`、JSON 是否合法、Trace/Token/费用是否齐全 | 5–6 行 JSONL，字段完整，无解析错误 |
| 业务结论 | 输入是否为真正的中国书法作品、书体/书家是否有视觉依据、知识库状态是否如实声明 | 输入有效 + 证据可回溯 + 不确定时拒答 |

### 首次真实 Trace 评审（2026-12-29，`smoke_20261229_115412_c6cf8e`）

当时传入的 `--image` 是**题目要求本身的聊天截图**（`75a35d406641cb8168314e9864451ec1.jpg`），不是书法作品。对这次结果逐项判定：

| 输出 | 判定 | 依据 |
| --- | --- | --- |
| 5 Agent 全部 `mock=False`、JSON 合法、5849 tokens / 0.00961 元 | ✅ 正确 | 链路验证目标达成，DeepSeek `deepseek-flash` 可直接承担视觉 + 文本 Agent |
| `calligrapher_agent` 拒答（`abstained=true`, `candidates=[]`） | ✅ 正确且是加分项 | 无落款/印章/完整作品时拒绝编造书家，符合契约 |
| `knowledge_agent` 声明 `rag_enabled=false, facts=[]` | ✅ 正确 | RAG 计划 W4 建设，未虚构史实或引用 |
| `fusion` 显式标注"未经知识库核验"与不确定性 | ✅ 正确 | 融合层没有把上游猜测包装成定论 |
| `script_agent` 判定"草书 0.62" | ❌ 无效 | 输入是含 UI 与说明文字的网页截图，顶部配图也不是可分析的中国书法作品；属于无效输入下的伪概率分布 |
| `need_more_info=false` | ❌ 偏乐观 | 0.62 的置信度且草书/行书接近（0.62 vs 0.28），按保守设计应触发补充信息或拒答 |

**由此暴露的系统缺口**：缺少前置输入质检节点，模型会对任意带笔画的图片强行给书体分类。
**已修复**：新增 `input_gate` 契约与短路逻辑（`prompts/agent_contracts_v1.json`、`experiments/smoke_test_agents.py`），对同一张截图复测结果为 `is_valid=false`（类型：网页/文档截图），仅 1 次调用、1.2 秒、0.00139 元即终止。W6 迁移到 LangGraph 时应将其作为 StateGraph 的入口条件边，并把置信度拒答阈值（建议 `confidence < 0.70` 或 top1−top2 < 0.15）写进 `CalligraphyState`。

### 第二次真实 Trace 评审（2026-12-29，`smoke_20261229_140317_b9e852`）

输入为黄庭坚《松风阁诗帖》局部（图右起「松風閣。依山築閣見平川。夜闌箕斗插屋椽……」），与台北故宫博物院藏品释文逐字吻合，书体为**行书**、作者**黄庭坚**（号称「天下第九行书」），现藏于中国台湾地区的台北故宫博物院。**这是首次有效输入下的完整链路验证，结论基本正确。**

| 输出 | 判定 | 说明 |
| --- | --- | --- |
| `input_gate` 判 `is_valid=true` | ✅ 正确 | 准确识别为可分析的中国书法作品扫描图 |
| 书体「行书 0.93」，概率和 1.00 | ✅ 正确 | 与藏品著录「行书」一致；笔法/结体/章法三条依据均贴合 |
| 书家 Top-1 黄庭坚 0.86 | ✅ 正确 | Top-3（黄庭坚/米芾/苏轼）均为宋四家，排序合理；证据中提到《松风阁诗帖》一路的「中宫收紧、四维开张」准确 |
| 知识库声明 `rag_enabled=false` | ✅ 正确 | 未虚构史实，明确标注候选仅为风格比对 |
| 「未见明确落款与印章释文」 | ⚠️ 部分准确 | 该帖本身确无作者落款，但图中可见「松風閣」题名与多枚鉴藏印，报告未把题名/释文纳入证据链 |
| 书家 `confidence=0.72` 与 Top-1 `score=0.86` | ⚠️ 口径待定 | 一个是综合置信度、一个是候选打分，非同一尺度，论文中须明确定义，避免被质疑指标口径 |

**重要方法学提醒**：图中右上角清晰可见「松風閣」三字，正文「東坡道人已沈泉」等句也可释读，模型很可能是借助**文字线索**命中黄庭坚，而非纯笔法风格判别。论文做书家识别实验时，必须把样本分成「含题名/可释文」与「无文字线索、纯风格」两类分别统计，否则会高估纯视觉风格识别能力。建议在 W4/W6 的 Agent 输出契约里增加 `ocr_clues`（题名/释文/印记）字段，并可选接入 PaddleOCR 辅助。

**成本口径**：`.env` 中单价为单位「元/百万 token」（空闲时段输入 1 元、输出 4 元），因此 `estimated_cost` 直接是**人民币元**，不是美元。本次 6 次调用共 4951 tokens / 0.01024 元（约 1 分钱）、墙钟约 10.1 秒。按此推算，W11–13 约 7000–9000 次模型调用 ≈ 1200–1500 条完整链路 ≈ **12–15 元 API 费用**，费用不是瓶颈；串行耗时约 3–4 小时，正式实验应开 4–8 并发压缩到 30–60 分钟。

**评测集图源合规提醒**：调试用的 `VCG211526021674.jpg` 属视觉中国（VCG）商业图库编号，**不得放入 100 幅评测集、GitHub 仓库或公开 Demo**。推荐改用开放授权一手来源：中国台湾地区台北故宫博物院开放数据（`digitalarchive.npm.gov.tw`）提供 CC0 低阶图与 CC BY 4.0 高清图下载，且附完整释文、作者、书体、印记著录，可直接作为评测集标注与知识库素材；同类可用来源还有 Wikimedia Commons 公有领域古书画扫描件。

## 五、验证通过后如何接入真正的 Agent 框架

1. **W2**：用这套接口跑 20 幅 Pilot，统计书体识别粗准确率与混淆案例，完成开题报告。
2. **W6**：安装 `langgraph`，把 `prompts/agent_contracts_v1.json` 里的 5 个契约迁移到 `CalligraphyState` + StateGraph 节点，接入并行与条件边；`VisionClient` 与 Trace 格式保持不变。
3. **DeepSeek 在项目中的定位**：`deepseek-flash` 可直接担任视觉 Agent + 文本 Agent（低成本、支持图）；若后续需要更强视觉精度，可仅把 `VLM_MODEL` 换成其他 VLM，其余代码不用改——这正是统一 `VisionClient` 接口的价值。
