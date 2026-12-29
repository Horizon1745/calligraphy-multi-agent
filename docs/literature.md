# 文献追踪表（W1 建立，W2 开题时使用）

> 共 20 篇，均来自公开可核验来源（arXiv / 会议 / 期刊）。「状态」列供阅读打卡；作者或卷期标注"待核对"的条目，下载原文后补全再写入开题报告参考文献。
> 分类：A 多智能体编排（6）｜B 多模态/视觉语言模型（5）｜C RAG 与幻觉抑制（4）｜D 中国书法智能识别（5）

## A. 多智能体编排与任务调度

| ID | 文献 | 来源 | 与本课题的关系 | 优先级 | 状态 |
| --- | --- | --- | --- | --- | --- |
| A1 | A Survey on Agent Workflow – Status and Future | arXiv:2508.01186（IEEE ICAIBD 2025） | 归纳链式/并行/路由/编排器-工作者/评估器-优化器五种模式，直接支撑 Manager 调度策略分类（实验 4） | 必读 | 待读 |
| A2 | Large Language Model based Multi-Agents: A Survey of Progress and Challenges | arXiv:2402.01680（IJCAI 2024） | 多智能体角色分工、协作机制与评估挑战的经典综述（作者待核对） | 必读 | 待读 |
| A3 | Multi-Agent Collaboration Mechanisms: A Survey of LLMs | arXiv:2501.06322 | 协作机制分类，用于论证"三个专业 Agent + Manager"的设计依据 | 必读 | 待读 |
| A4 | LLMs Working in Harmony: A Survey on the Technological Aspects of Building Effective LLM-Based Multi Agent Systems | arXiv:2504.01963（R. M. Aratchige, W. M. K. S. Ilmini, 2025） | 架构、记忆、规划、框架四维度，支撑 Agent 契约设计 | 选读 | 待读 |
| A5 | Large Language Models Miss the Multi-Agent Mark | arXiv:2505.21298（NeurIPS 2025, La Malfa 等） | 批判视角：多数系统本质是 orchestrator 控制的流水线；可用于论文"局限性"与诚实讨论，也为实验 1 提供对照思路 | 选读 | 待读 |
| A6 | A Survey on LLM-based Multi-Agent System: Recent Advances and New Frontiers in Application | arXiv:2412.17481 | 应用场景分类，用于绪论"多智能体在复杂感知-推理任务中的应用" | 选读 | 待读 |

## B. 多模态 / 视觉语言模型

| ID | 文献 | 来源 | 与本课题的关系 | 优先级 | 状态 |
| --- | --- | --- | --- | --- | --- |
| B1 | The (R)Evolution of Multimodal Large Language Models: A Survey | arXiv:2402.12451（Caffagni 等, 2024） | MLLM 架构（视觉编码器 + 适配器 + LLM）综述，支撑第 2 章技术背景 | 必读 | 待读 |
| B2 | Exploring the Frontier of Vision-Language Models: A Survey of Current Methodologies and Future Directions | arXiv:2404.07214 | VLM 分类与基准，支撑选用视觉模型作为各 Agent "眼睛"的合理性 | 必读 | 待读 |
| B3 | Natural Language Understanding and Inference with MLLM in Visual Question Answering: A Survey | arXiv:2411.17558（Kuang 等, 2024） | 视觉问答中的知识推理与外部知识引入，与"看图 + 知识检索"流程高度相关 | 必读 | 待读 |
| B4 | A Comprehensive Survey and Guide to Multimodal Large Language Models in Vision-Language Tasks | arXiv:2411.06284（Liang 等, 2024） | MLLM 在视觉-语言任务中的评估方法，可参考指标设计 | 选读 | 待读 |
| B5 | Efficient Multimodal Large Language Models: A Survey | arXiv:2405.10739 | 轻量化 MLLM，作为本地开源兜底方案与成本优化讨论的参考 | 选读 | 待读 |

## C. 检索增强生成与幻觉抑制

| ID | 文献 | 来源 | 与本课题的关系 | 优先级 | 状态 |
| --- | --- | --- | --- | --- | --- |
| C1 | Retrieval-Augmented Generation for Large Language Models: A Survey | arXiv:2312.10997（Gao 等, 2024） | Naive/Advanced/Modular RAG 分类，支撑知识库模块与实验 3 消融设计 | 必读 | 待读 |
| C2 | A Survey on RAG Meeting LLMs: Towards Retrieval-Augmented Large Language Models | arXiv:2405.06211（KDD 2024） | 检索前/后增强与知识融合方法，指导混合检索与引用校验 | 必读 | 待读 |
| C3 | A Comprehensive Survey of Hallucination Mitigation Techniques in Large Language Models | arXiv:2401.01313 | 系统梳理 RAG / 反馈自省 / 事后校验等幻觉抑制手段，直接支撑"证据溯源 + 拒答"设计 | 必读 | 待读 |
| C4 | Retrieval-Augmented Generation for AI-Generated Content: A Survey | arXiv:2402.19473 | RAG 跨模态应用与评估基准，用于扩展讨论 | 选读 | 待读 |

## D. 中国书法智能识别（领域基线，务必读透）

| ID | 文献 | 来源 | 与本课题的关系 | 优先级 | 状态 |
| --- | --- | --- | --- | --- | --- |
| D1 | ShufaNet: Classification method for calligraphers who have reached the professional level | arXiv:2111.11350（Ge 等, 2021） | **最关键的领域对照**：自建 200 位书家数据集，少样本书家分类仅 65%，而五书体分类（CCNet）达 91%；有力论证"书体识别较易、书家识别极难"，支撑本项目 Top-K + 拒答设计 | 必读 | 待读 |
| D2 | Attention-Enhanced CNN for Chinese Calligraphy Styles Classification | IEEE Int. Conf. on Virtual Reality, 2021, pp.352–358（Zhang 等） | CBAM 注意力 + CNN 做楷书风格分类达 98.5%，说明专用模型在受限设定下很强，界定本项目"零训练、通用 VLM + 多智能体"的定位差异 | 必读 | 待读 |
| D3 | Feature fusion and decomposition: exploring a new way for Chinese calligraphy style classification | 期刊论文（卷期/年份待核对） | 特征融合与分解解决类内差异大、类间差异小的问题，可用于分析书体混淆原因 | 选读 | 待读 |
| D4 | 基于深度学习的手写书法字体识别算法 | 《计算机系统应用》（年份卷期待核对，文章号 7819） | Inception-v3 书体识别 85.53%，楷书/篆书单字识别 91.57% / 81.70%；中文领域基线 | 必读 | 待读 |
| D5 | 基于深度学习的中国书法风格识别的研究 | 硕士学位论文（2021，学位信息待核对） | 栈式自编码器 + Softmax 做五体识别与风格一致性检测，提供中文文献综述素材 | 选读 | 待读 |

---

## W1 检索备忘

- 检索关键词（供后续补充）：`multi-agent orchestration`、`orchestrator-workers`、`vision language model survey`、`RAG hallucination`、`Chinese calligraphy classification`、`ShufaNet`、`书法风格识别`、`书体分类`。
- 建议 W2 前精读 **A1、A2、C1、C3、D1、D4** 六篇，其余按需查阅；读完后把"国内外研究现状"段落直接写进开题报告。
- 所有引用在论文中按 GB/T 7714 格式统一，避免直接复制二手解读。
