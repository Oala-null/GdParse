# 03 · AI 流水线讲解（零基础友好）

| 项目 | 值 |
|---|---|
| 适用读者 | 没接触过 AI 开发的工程师 |
| 读完你能做到 | (1) 用大白话解释 LLM / Embedding / Reranker / RAG 是啥 (2) 在源码里指出 Stage 0→4.5 每一步在哪个文件 (3) 知道想调一个匹配为啥不准应该去看哪 |
| 最后验证 | 2026-04-19 |

---

## A. AI 名词表（每个都有本项目里的具体例子）

### A1. LLM（Large Language Model 大语言模型）

**白话**：能读输入的一段话，输出一段话的"超大文字预测器"。给它一段医学指南正文，它能输出"按你给的格式整理好的 JSON"。

**本项目用了哪些 LLM**：
- **DeepSeek V3**（Stage 1）—— 把 PDF 文本切成"治疗方案"结构化 JSON
- **Baichuan M3-Plus**（Stage 1.5）—— 给定候选编码列表，让它选最匹配的几个

**调用方式**：HTTP 请求，OpenAI 兼容协议。代码里就是 `openai.OpenAI(base_url=…, api_key=…)`。

### A2. Prompt（提示词）

**白话**：你给 LLM 的"工作说明书"。同一个 LLM，prompt 写得不一样，输出质量天差地别。

**本项目的 prompt**：全在 `src/skills/`，纯文本文件：
- `stage1_semantic_parse.txt` —— Stage 1 怎么把指南切成 JSON
- `stage1_5_term_expansion.txt` —— Stage 1.5 怎么从候选选编码
- `stage2_keyword_expansion.txt` —— 关键词展开
- `stage3_code_matching.txt` —— Stage 3 整合

**改 prompt 的工作流**：直接编辑 `.txt` 文件 → 重启 API 服务（或者用 `tool/test_deepseek_stage1.py` 单独测）→ 跑一次流水线看效果。

### A3. Embedding（嵌入 / 向量）

**白话**：把"间接喉镜检查"这句话压缩成一个 ~512 维的浮点数向量。**两句话语义越近，两个向量在空间里就越靠近**（cos 相似度高）。这就是后面"语义检索"的基础。

**本项目用的 embedding 模型**：`BAAI/bge-small-zh`（中文小模型，~220MB），`sentence-transformers` 库加载。

**怎么用**：把 11,495 条编码（svc + med + ICD 三层展开）全部 embed 成向量存内存，用户输入新词就 embed 后跟所有向量比 cosine 相似度，取 Top-N。

### A4. Reranker（精排）

**白话**：embedding 召回是"广撒网"（快但不准），reranker 是"精挑细选"（慢但准）。embedding 给你 50 条候选，reranker 把这 50 条重新排序输出 Top-5。

**两步走的原因**：直接用 reranker 算 11,495 条太慢；直接用 embedding Top-5 又不够准。先 BGE 召回 50 → 再 reranker 精排 5，是行业标准做法。

**本项目用的 reranker**：`BAAI/bge-reranker-v2-m3`（~2GB），`FlagEmbedding` 库加载。

### A5. RAG（Retrieval-Augmented Generation）

**白话**：问 LLM 之前先从知识库里检索（Retrieval）相关上下文，把上下文拼到 prompt 里再问 LLM（Augmented Generation）。这样 LLM 就不用"凭空发挥"，而是基于真实数据回答。

**本项目里的 RAG**：Stage 1.5 就是 RAG —— 先用 candidate_builder 从编码目录里检索出"可能相关的候选编码"（Retrieval），再把候选拼进 prompt 让 Baichuan 选（Augmented Generation）。

### A6. 候选锚定（CandidateBuilder）

**白话**：让 LLM **从你给的列表里选**，而不是让它自由发挥。LLM 自由发挥的话经常瞎编"不存在的编码"。给候选 = 强制约束输出。

**本项目效果**：精确命中率 95.6%（v2.1 数据）。

---

## B. 领域名词表

| 名词 | 白话 | 例子 | 在项目里的位置 |
|---|---|---|---|
| **ICD-10** | 国际疾病分类（诊断编码） | `C73` = 甲状腺恶性肿瘤 | `base_db/icd10_dict.xlsx` |
| **ICD-9-CM** | 国际手术与操作分类 | `06.31` = 甲状腺叶切除 | `base_db/核心码映射icd.xlsx` |
| **医保编码** | 国家医保局诊疗服务编码 | `310403012` = 间接喉镜检查 | `base_db/svc_all.xlsx` 4631 条 |
| **核心码 / 三层展开** | svc_all 里"代表项"叫核心码，每个核心码可以展开成多条同义/相关编码 | 1,746 核心码 → 11,495 条总展开 | `tool/candidate_builder.py` `CatalogLoader` |
| **DIP** | 按病种分值付费（医保支付方式） | 某 DIP 组 = 一个 ICD-10 + 一组诊疗项目 | `base_db/gcd/routes/*.json` 4593 个 |
| **GCD 使用率** | "这个诊疗项目在该疾病的所有 DIP 组里出现了几次" | 间接喉镜在甲状腺癌 44 个 DIP 组里出现 6 次 = 13.6% | Stage 4.5 输出 `gcd_usage` 字段 |

---

## C. 流水线 Stage by Stage

每一步都包含：**做什么 / 输入 / 输出 / 代码位置 / 报错去哪查**。

### Stage 0 — PDF 文本提取

- **做什么**：把 PDF 转成 text.txt
- **输入**：`src/pdf_source/<疾病名>.pdf`
- **输出**：`src/pdf_result/<疾病名>/text.txt`
- **怎么做**：逐页三级判定
  - 文本页（≥50 字符）→ pdfplumber 提取
  - 扫描页（<50 字符 + 大图片）→ PyMuPDF 渲染为图片 → PaddleOCR 识别（**Mac 本地装不上，扫描版去服务器**）
  - 空白页 → 跳过
- **代码**：`src/parsers/pdf_parser.py`，入口 `extract_text() -> ExtractResult`
- **报错查**：`logs/`、SSE 事件流。常见：PaddleOCR 没装（说明你跑的扫描版 PDF）

### Stage 1 — DeepSeek V3 语义解析

- **做什么**：把 text.txt 整理成"治疗方案"语义 JSON
- **输入**：text.txt + `src/skills/stage1_semantic_parse.txt`（prompt）
- **输出**：内存里的 JSON（含治疗章节数组，自由章节结构 v3.8）
- **代码**：`src/tool/guide_processor.py` `run_stage1()`
- **怎么调参**：改 prompt、改 `DEEPSEEK_MODEL` / `DEEPSEEK_MAX_TOKENS`（环境变量）
- **报错查**：DeepSeek 限流？看 `.env` 的 key 配额。返回 JSON 解析失败？看日志里原始返回，往往是 prompt 没写紧

### Stage 1.5 — Baichuan M3-Plus 候选锚定

- **做什么**：给定 Stage 1 解析出的"治疗术语"，从医保编码目录里检索候选 → 让 Baichuan 选最匹配的几个编码
- **输入**：Stage 1 输出 + `src/skills/stage1_5_term_expansion.txt`
- **输出**：每个治疗术语 → 一组锚定编码
- **代码**：`src/tool/term_expander.py` + `candidate_builder.py`（`CatalogLoader` 单例懒加载 svc_all.xlsx + med_all.xlsx + 核心码映射icd.xlsx，merge 成 svc_structured 11,495 条）
- **为什么不直接向量召回**：embedding 对"中医术语 / 缩写 / 同义词"经常掉链子（"针刺" vs "穴位刺激"），LLM 在候选里挑准确率更高。`[未匹配:描述]` 是逃生阀，没匹配上就丢给 Stage 2 兜底
- **报错查**：候选为空 → 检查 candidate_builder 的疾病过滤逻辑；Baichuan 选错 → 看 prompt

### Stage 2 — BGE 向量召回 + Reranker 精排

- **做什么**：对每个待匹配术语，从 svc_structured（11,495 条）里召回 Top-50，再用 reranker 精排出 Top-5
- **输入**：术语列表 + 11,495 条编码 + 它们的 BGE 向量
- **输出**：每个术语 → MatchResult 列表，含编码、置信度、`match_source`（core/comprehensive/icd）、`selected_icd_codes`、`selected_icd_names`
- **代码**：`src/tool/treatment_matcher.py`（这里有 `import faiss`）
- **报错查**：模型加载失败 → HF 镜像 / 本地缓存；分数全是 0.x → reranker 没装好或权重路径不对

### Stage 2.5 — 动态置信度门限

- **做什么**：批次中位分 + 类别基线作为门限，低于门限的匹配丢弃
- **效果**：避免"硬选 Top-1"导致一堆低分错误编码进入图谱
- **代码**：在 `treatment_matcher.py` 内部

### Stage 3 — 结果整合

- **做什么**：一对多输出。每个指南术语 → N 个医保编码（每项带 ICD 信息、置信度、匹配来源）
- **输入**：Stage 2 输出
- **输出**：聚合后的 JSON
- **代码**：`src/tool/guide_processor.py` 整合逻辑

### Stage 4 — 编码溯源预处理

- **做什么**：对每个匹配编码，从 svc_all/med_all 抓"同前缀附近编码"，写到 `编码溯源.附近编码`，让前端溯源面板可以展开看上下文
- **输出字段示例**（看 `README.md` 的 JSON 示例）

### Stage 4.5 — GCD 频次匹配

- **做什么**：给每个展开项目编码注入"在该疾病的 DIP 组里出现的频次"
- **怎么做**：
  1. 疾病名 → ICD-10（四级 fallback：精确名→四位码→三位码→编码溯源反查）
  2. ICD-10 → DIP 组列表（`base_db/gcd/icd10_to_dip.json`）
  3. 每组 → `routes/<dip>.json` 里的 `standard_items`
  4. code-to-code 精确匹配，统计 hit_count / total_groups
- **输出字段**：每个项目带 `gcd_usage: {hit_count, total_groups, usage_rate, icd10, source}`
- **代码**：`src/tool/gcd_matcher.py`
- **持久化**：写 `gcd_guideline_map` 表（best-effort，失败不阻断）
- **前端**：图谱节点 hover 显示 "DIP 使用率: 37/44 (84.1%)"

### 流水线收尾

- 整个 result 写到 `src/result/result_<疾病名>.json`
- 自动调 `graph_db_service.save_graph()` 写 SQL Server `guide_graphs` 表
- 前端 SSE 收到 `done` 事件，刷新指南卡片

---

## D. 速查：想改 X，去哪

| 你想改什么 | 改哪里 | 改完怎么验证 |
|---|---|---|
| Stage 1 prompt | `src/skills/stage1_semantic_parse.txt` | `uv run python src/tool/test_deepseek_stage1.py` |
| Stage 1.5 prompt | `src/skills/stage1_5_term_expansion.txt` | 跑一次完整流水线 |
| 候选生成逻辑（疾病过滤） | `src/tool/candidate_builder.py` | `uv run python src/tool/test_term_expander.py` |
| BGE 模型 | `src/tool/treatment_matcher.py`（搜 `bge-small-zh`） | 重启 + 流水线 |
| 动态置信度门限算法 | `treatment_matcher.py` 里 `dynamic_threshold` | 看 `result_*.json` 的置信度分布 |
| 三层展开规则（ICD merge） | `candidate_builder.CatalogLoader` | `_tmp_cols.json` debug |
| DIP 匹配 fallback 顺序 | `src/tool/gcd_matcher.py` `_lookup_icd10()` | `result_*.json` 看 `gcd_usage.source` |
| 前端 hover tooltip | `src/web/index.html` 搜 `gcd_usage` |  |
| 加新路由 | `src/api/routers/<新路由>.py` + 在 `main.py` `include_router` |  |

---

## E. 一个具体问题：为什么不能只用 Embedding？

设想你输入"间接喉镜检查"，目录里有：
- `310403012 间接喉镜检查` —— 完美匹配
- `310403003 喉电图测试` —— 同前缀，词嵌入也很近
- `310101005 喉部 CT 扫描` —— 喉部相关，向量空间也不远
- `300100012 间接镜检查（眼科）` —— "间接镜"匹配

只用 BGE 算 cosine 相似度，这四条分数会比较接近（差几个百分点）。Top-1 选的不一定是 `310403012`。

而 reranker 是 cross-encoder：把 query 和每个候选拼一起进 transformer 做交叉注意力，能识别"间接喉镜 == 间接喉镜检查 ≠ 间接镜检查（眼科）"。它慢但准。

**所以 Stage 2 里 BGE 是"漏斗"（11,495 → 50），reranker 是"精筛"（50 → 5）**。少了任何一步都不行。
