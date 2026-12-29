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
脚本依次调用：`manager` → `script_agent`（带图）→ `calligrapher_agent`（带图 + 书体结果）→ `knowledge_agent`（说明 RAG 未接入，禁止编造）→ `fusion`（生成报告）。
输出保存在 `experiments/results/smoke_*.jsonl`，每行是一个 Agent 的耗时、Token 与费用。

**成本估算**：5 次调用，每次约 1–2k token，总计约 5–10k token，按空闲时段价格约 **0.02–0.05 元**。

## 三、常见问题

| 现象 | 原因与处理 |
| --- | --- |
| `401 Unauthorized` | API Key 填错或未生效，检查 `.env` 中是否有多余空格 |
| `404` / 模型不存在 | 确认 `VLM_MODEL=deepseek-flash`；不要用已下线的旧名 |
| 返回内容为空 | JSON 模式下若内容不符要求，API 可能将非 JSON 字符替换为空格；检查 Prompt 是否明确要求"严格输出 JSON" |
| 响应很慢、Token 很高 | 默认开启思考模式；设 `VLM_REASONING_EFFORT=none` 或 `low` |
| 证书吊销检查失败（`CRYPT_E_NO_REVOCATION_CHECK`） | 本仓库已为本地代理配置 `http.sslverify=false`；网络正常后可 `git config --unset http.sslVerify` |
| 知识 Agent 说"知识库未接入" | 这是预期行为：RAG 在 W4 建设；当前阶段禁止它凭空编造史实 |

## 四、验证通过后如何接入真正的 Agent 框架

1. **W2**：用这套接口跑 20 幅 Pilot，统计书体识别粗准确率与混淆案例，完成开题报告。
2. **W6**：安装 `langgraph`，把 `prompts/agent_contracts_v1.json` 里的 5 个契约迁移到 `CalligraphyState` + StateGraph 节点，接入并行与条件边；`VisionClient` 与 Trace 格式保持不变。
3. **DeepSeek 在项目中的定位**：`deepseek-flash` 可直接担任视觉 Agent + 文本 Agent（低成本、支持图）；若后续需要更强视觉精度，可仅把 `VLM_MODEL` 换成其他 VLM，其余代码不用改——这正是统一 `VisionClient` 接口的价值。
