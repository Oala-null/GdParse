# 02 · 架构导览

| 项目 | 值 |
|---|---|
| 适用读者 | 已经能本地跑起来的同事，想理解项目骨架 |
| 读完你能做到 | (1) 用一段话讲清项目干啥 (2) 知道一次 HTTP 请求的旅程 (3) 知道每个外部服务挂哪儿 |
| 最后验证 | 2026-04-19 |

---

## 项目一句话定位

**GdParse 把医学诊疗指南 PDF 喂给 AI 流水线，输出"指南里每条治疗方案 → 对应医保编码 + DIP 临床路径使用率"的结构化 JSON，并提供一个专家工作站让医生在浏览器里校对、改图谱、保存到 SQL Server。**

主要用户场景：
- 医保科想把一本新指南上墙 → 上传 PDF → 自动跑流水线 → 专家校对编码 → 保存
- 临床想查"某指南里的某项治疗对应哪些 DIP 组" → 在工作站里翻图谱

---

## 目录树

```
GdParse/
├── pyproject.toml           # ⬅️ uv 唯一依赖真相（v3.8 起）
├── uv.lock                  # 锁文件
├── .python-version          # 锁 Python 3.12
├── requirements.txt         # 兼容过渡，不再是真相
├── README.md
├── CLAUDE.md                # Claude Code 上下文
├── docs/                    # 你正在读的这里
├── openspec/                # 变更管理（独立工作流，平时不用碰）
└── src/
    ├── .env.template        # 环境变量模板
    ├── .env                 # 实际值（不入库，向 Shane 索取）
    ├── api/
    │   ├── main.py          # FastAPI 入口；启动自动 load_dotenv()
    │   ├── dependencies.py  # JWT 鉴权中间件
    │   ├── routers/         # 路由层
    │   │   ├── auth.py       # /api/auth/{login,me,users}
    │   │   ├── catalog.py    # /api/catalog/{all,search}
    │   │   ├── guides.py     # /api/{guides,upload,download}
    │   │   ├── pipeline.py   # /api/pipeline/run（SSE，全流水线）
    │   │   ├── graph.py      # /api/graph/{list,load,save,rename,delete}
    │   │   ├── search.py     # /api/search （Tavily 联网）
    │   │   ├── neo4j_sync.py # /api/neo4j/sync
    │   │   └── insurance.py  # /api/insurance/* （医保层级 CRUD）
    │   └── services/         # 业务层（数据库 / JWT / 兼容）
    │       ├── db_service.py
    │       ├── auth_service.py
    │       ├── graph_db_service.py
    │       ├── guide_service.py
    │       ├── compat_service.py    # v2→v3→v4 图谱格式自动迁移
    │       └── neo4j_service.py
    ├── parsers/             # PDF → 文本（pdfplumber + PyMuPDF + PaddleOCR 三级降级）
    │   └── pdf_parser.py
    ├── tool/                # 流水线核心
    │   ├── guide_processor.py     # 流水线总控 + run_stage1()
    │   ├── run_full_pipeline.py   # 跳过 Stage 1 重跑 1.5→4 的工具
    │   ├── pdf_to_structured_json.py
    │   ├── treatment_matcher.py   # Stage 2: BGE 召回 + Reranker 精排
    │   ├── candidate_builder.py   # Stage 1.5 候选构造 + CatalogLoader 单例
    │   ├── term_expander.py       # Stage 1.5 Baichuan 术语展开
    │   ├── catalog_searcher.py    # /api/catalog/search 用
    │   ├── gcd_matcher.py         # Stage 4.5 DIP 频次匹配
    │   ├── encoding_fix.py        # Windows UTF-8 修复（启动时调用）
    │   ├── test_deepseek_stage1.py
    │   └── run_thyroid_dashboard.py
    ├── skills/              # LLM Prompt 模板（改这里立即生效）
    │   ├── stage1_semantic_parse.txt
    │   ├── stage1_5_term_expansion.txt
    │   ├── stage2_keyword_expansion.txt
    │   └── stage3_code_matching.txt
    ├── config/              # API 端点配置（DeepSeek/Baichuan/Tavily/Kimi）
    ├── scripts/             # 一次性脚本
    │   ├── init_gdparse_db.py        # 初始化 5 张表
    │   ├── import_catalog_to_sql.py  # 把 Excel 编码目录灌进 SQL Server
    │   └── deploy_to_prod.py         # paramiko SSH 部署
    ├── base_db/             # 编码目录数据
    │   ├── svc_all.xlsx              # 诊疗服务编码（4631 条）
    │   ├── med_all.xlsx              # 药品编码（4584 条）
    │   ├── 核心码映射icd.xlsx         # ICD-9-CM 三层展开（1,746 核心码）
    │   ├── icd10_dict.xlsx           # ICD-10 字典
    │   └── gcd/                      # DIP 临床路径数据 ~330MB
    ├── cache/               # BGE 模型本地缓存（首次下载后）
    ├── pdf_source/          # 上传/下载的原 PDF
    ├── pdf_result/          # Stage 0 提取出的 text.txt
    ├── result/              # Stage 4 最终输出 JSON
    └── web/
        └── index.html        # Cytoscape.js 单页前端
```

---

## 一次完整请求的旅程：上传 PDF → 看到图谱

```
浏览器
  │ 1. 用户登录 admin/admin123
  │    POST /api/auth/login
  │    ── auth.py → auth_service.verify_password (bcrypt) → 签 JWT 返回
  │
  │ 2. 上传 PDF
  │    POST /api/upload （multipart）
  │    ── guides.py → 写到 src/pdf_source/
  │
  │ 3. 触发流水线（SSE 长连接）
  │    POST /api/pipeline/run  (Authorization: Bearer …)
  │    ── pipeline.py 是 async generator，每 15s 心跳一次
  │       ├─ Stage 0  parsers/pdf_parser.py  → src/pdf_result/<disease>/text.txt
  │       ├─ Stage 1  tool/guide_processor.run_stage1() → 调 DeepSeek V3 → 语义 JSON
  │       ├─ Stage 1.5 tool/term_expander.py + candidate_builder → 调 Baichuan → 候选锚定
  │       ├─ Stage 2  tool/treatment_matcher.py → BGE 召回 + Reranker 精排（torch 本地）
  │       ├─ Stage 2.5 动态门限过滤
  │       ├─ Stage 3  一对多结果整合
  │       ├─ Stage 4  编码溯源 + ICD 映射
  │       └─ Stage 4.5 tool/gcd_matcher.py → 查 ICD10→DIP → 注入 gcd_usage
  │    ── 每完成一个 Stage 推一条 SSE event
  │    ── 全部完成后调 graph_db_service.save_graph() 写 SQL Server
  │
  │ 4. 前端拿到完成事件，刷指南卡片
  │    GET /api/graph/list → graph_db_service.list_graphs() → SELECT FROM guide_graphs
  │
  │ 5. 点开某指南
  │    GET /api/graph/load?disease=甲状腺癌 → 取 graph_data JSON → Cytoscape.js 渲染
  │
  │ 6. 改了图谱，保存
  │    POST /api/graph/save （含 version 乐观锁）→ 写 guide_graphs + guide_edit_history
  │
  └── 背后还有：search.py（Tavily 联网搜索 PDF）、neo4j_sync.py（同步到 Neo4j）
```

---

## 外部服务清单

| 服务 | 端点 | 用途 | 调用位置 |
|---|---|---|---|
| **DeepSeek V3** | `https://api.deepseek.com/v1` | Stage 1 语义解析 | `tool/guide_processor.py` `run_stage1()` |
| **Baichuan M3-Plus** | `https://api.baichuan-ai.com/v1` | Stage 1.5 候选锚定 | `tool/term_expander.py` |
| **Tavily** | `https://api.tavily.com` | 联网搜索指南 PDF | `api/routers/search.py` |
| **SQL Server** | `192.168.31.142:1433` | 用户 / 图谱 / 编码目录 / GCD 匹配 / 编辑历史 | `api/services/db_service.py`、`graph_db_service.py`、`tool/gcd_matcher.py` |
| **Neo4j**（可选） | `bolt://localhost:7687` | 知识图谱写入（一键同步用） | `api/services/neo4j_service.py` |
| **HuggingFace 镜像** | `https://hf-mirror.com` | 首次下载 BGE / reranker | `sentence-transformers` / `FlagEmbedding` 自动走 |

---

## 本地 vs 生产端口

| 环境 | 入口 | 服务管理 |
|---|---|---|
| **本地开发** | http://localhost:8889/ | `uv run uvicorn …` 前台跑，Ctrl-C 停 |
| **生产（内网）** | http://192.168.31.62:8000/ | `sudo systemctl {status,restart} gdparse` |
| **生产（外网）** | http://gdparse.jynmed.com:8000/ | 同上 |

**为啥本地是 8889 而不是 8000**：避开生产端口，万一你 SSH 隧道转发的时候撞车。

---

## openspec/ 是啥

`openspec/` 是变更管理工作流（基于 spec-driven 开发）。每次大改动会先写 proposal/design/tasks/specs 在 `openspec/changes/<name>/`，做完归档到 `openspec/specs/`。

平时维护工作不用碰这个目录。如果未来要做大重构再看 `openspec/AGENTS.md`。

---

## 速查

- "代码入口在哪" → `src/api/main.py`
- "流水线主控" → `src/tool/guide_processor.py`
- "改 prompt" → `src/skills/stage*.txt`
- "改前端" → `src/web/index.html`（单文件 SPA）
- "数据库连不上" → 先看 `.env` 字段，再 `isql -v` 测连接
- "想加新依赖" → 改 `pyproject.toml`，跑 `uv lock` + `uv sync`
