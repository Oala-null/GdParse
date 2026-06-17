# CLAUDE.md — GdParse v3.10

本文件为 Claude Code 提供 GdParse 项目的上下文指导。

## 项目简介

GdParse 是医学临床指南智能解析系统，将 PDF 指南通过多阶段流水线解析为结构化知识图谱，并匹配医保编码。
v3.10 新增临床路径分类（手术操作/非手术操作/通用诊断）+ 手术本体（mapping_icd9 命中）标记 + 前端"指南原文" Tab（Ctrl+F 全文搜索）。

## 技术栈

- **后端**: Python 3.12 + FastAPI + gunicorn (4 workers, timeout 7200s)
- **数据库**: SQL Server 2019 (192.168.31.142:1433) + Neo4j (192.168.31.62:7687)
- **LLM**: DeepSeek V3 (Stage 1 语义解析) + Baichuan M3-Plus (Stage 1.5 候选锚定)
- **嵌入模型**: BGE-small-zh (~220MB, 本地离线加载) + bge-reranker-v2-m3 (本地快照加载)
- **OCR**: PyMuPDF (页面渲染) + PaddleOCR 2.x (中文识别, CPU模式, 懒加载)
- **前端**: 单页 SPA (src/web/index.html)
- **认证**: JWT (bcrypt + pyjwt), admin/editor 两角色

## 核心流水线

```
Stage 0 (pdfplumber + PyMuPDF/PaddleOCR 混合提取) → Stage 1 (DeepSeek V3 语义解析)
  ↳ [v3.10] 输出新增 章节级 `路径类型`/`路径归属理由` + 措施级 `路径类型覆盖`/`路径覆盖理由`
  → Stage 1.5 (M3-Plus 候选锚定, 3次重试) → Stage 2 (BGE + Reranker 编码匹配, 含 ICD 三层展开)
  → Stage 2.5 (动态置信度门限) → Stage 3 (一对多整合, 含 ICD 信息 + 路径类型透传) → Stage 4 (编码溯源, 含 ICD 映射)
  → Stage 4.5 (GCD 频次匹配: ICD-10查表 → DIP路径 → code-to-code使用率 + DB持久化)
  → [v3.9] 自动入库（save_graph + rebuild_insurance_hierarchy）在 _run_pipeline 内部，
            SSE 断开后台仍会落库
  → [v3.10] rebuild 时同核心码跨章节 OR 聚合 path_type（手术操作>非手术操作>通用诊断），
            mapping_icd9 命中且 path_type=手术操作 时标 is_surgical_body=true
```

前端 SPA 详情页 view-tabs：知识图谱 / 医保层级 / **指南原文 (v3.10 新)** 三选一切换；指南原文 Tab 渲染 PDF 提取的纯文本，支持 Ctrl+F (Cmd+F) 全文搜索 + 上下箭头跳转 + 匹配计数 + Esc 清除。

## 开发环境

```bash
# 本地开发启动
cd GdParse/src
python -m uvicorn api.main:app --reload --port 8889
# 浏览器: http://localhost:8889  登录: admin / admin123
```

## 生产环境

- **服务器**: 192.168.31.62 (Ubuntu 24.10, RTX 5880 Ada 48GB)
- **部署路径**: `/opt/gdparse/`
- **访问地址**: http://192.168.31.62:8889
- **服务管理**: `sudo systemctl {status|restart|stop} gdparse`
- **日志**: `/opt/gdparse/logs/{access,error}.log`
- **gunicorn timeout**: 7200s（流水线可能运行超1小时）
- **模型缓存**:
  - BGE: `/opt/gdparse/src/cache/sentence_transformers/models--BAAI--bge-small-zh/`
  - Reranker: `/home/admin2/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/`

## 目录结构

```
GdParse/
├── src/
│   ├── api/                    # FastAPI 后端
│   │   ├── main.py             # 应用入口
│   │   ├── dependencies.py     # JWT 鉴权中间件
│   │   ├── routers/            # 路由: auth, catalog, graph, pipeline, search, neo4j_sync
│   │   └── services/           # 服务: auth, db, graph_db, compat, neo4j, guide, catalog
│   ├── base_db/                # 医保编码基础库 (svc_all.xlsx, med_all.xlsx, 核心码映射icd.xlsx, icd10_dict.xlsx)
│   │   └── gcd/               # GCD 数据 (icd10_to_dip.json, dip_index.json, routes/×4593, ~330MB)
│   ├── cache/                  # BGE 模型缓存 + 编码向量缓存
│   ├── config/                 # LLM API 配置 (deepseek, kimi, tavily 等)
│   ├── parsers/                # PDF 解析器 (pdfplumber)
│   ├── scripts/                # 工具脚本 (init_gdparse_db.py, import_catalog_to_sql.py, deploy_to_prod.py)
│   ├── skills/                 # LLM Prompt 模板 (stage1/1.5/2/3)
│   ├── tool/                   # 流水线工具 (guide_processor, run_full_pipeline, gcd_matcher)
│   └── web/                    # 前端 SPA (index.html)
├── gdparse-deploy-v3.3/       # 部署包源文件
├── requirements.txt
├── DEPLOY.md                  # 部署指南 (初始部署)
└── OPS.md                     # 部署运维手册 (日常运维)
```

## API 端点

| 方法 | 路径 | 鉴权 | 说明 |
|------|------|------|------|
| POST | `/api/auth/login` | 无 | 登录获取 JWT |
| GET | `/api/auth/me` | Bearer | 当前用户信息 |
| POST | `/api/auth/users` | admin | 创建用户 |
| GET | `/api/graph/list` | 无 | 指南列表 (含 node_count) |
| GET | `/api/graph/load?disease=` | 无 | 加载图谱 (3级fallback) |
| GET | `/api/graph/load_full?disease=` | 无 | **v3.9** 一次返回图谱 + insurance_hierarchy[]（含 match_confidence） |
| POST | `/api/graph/save` | Bearer | 保存图谱 (乐观锁，v3.9 医保层级走 BackgroundTask 异步重建) |
| POST | `/api/graph/rename` | editor/admin | 重命名指南 (事务性) |
| DELETE | `/api/graph/delete?disease=` | editor/admin | 删除指南 (含资源清理) |
| GET | `/api/insurance/{disease}` | 无 | 医保层级扁平数据 (v3.9 含 match_confidence; v3.10 加 path_type/is_surgical_body/path_type_source) |
| PATCH | `/api/insurance/{disease}/{core_code}` | 无 | 更新 label (CHECK 约束 0/1/2 = 必做/可做/不做) |
| POST | `/api/insurance/{disease}/rebuild` | 无 | 从图谱重建医保层级 |
| GET | `/api/insurance/{disease}/export` | 无 | CSV 导出 (v3.9 含 匹配置信度; v3.10 加 路径类型/手术本体/路径来源 三列) |
| GET | `/api/guide/{disease}/source_text` | 无 | **v3.10** 返回 PDF 提取的原文文本 + 元数据 (file_name/total_pages/has_tables)，供前端"指南原文" Tab |
| GET | `/api/catalog/all` | 无 | 全量编码目录 (流水线用，读 Excel) |
| GET | `/api/catalog/search?q=&mode=&limit=` | 无 | 编码联想搜索 (前端用，查 SQL Server, 含 ICD 名称搜索) |
| POST | `/api/pipeline/run` | Bearer | SSE 流水线 (Stage 0→1→1.5→2→4.5, 含真实进度回调 + 自动入库) |
| GET | `/api/search?q=` | 无 | Tavily 联网搜索 |
| POST | `/api/neo4j/sync` | 无 | 同步图谱到 Neo4j |

## 外部依赖

| 服务 | 地址 | 用途 |
|------|------|------|
| SQL Server | 192.168.31.142:1433 | 持久化 (users, guide_graphs, guide_edit_history, catalog_svc[含icd_codes/icd_names], catalog_med, gcd_guideline_map) |
| Neo4j | 192.168.31.62:7687 | 知识图谱存储 (可选，仅同步时用) |
| DeepSeek API | api.deepseek.com | Stage 1 语义解析 |
| Baichuan API | api.baichuan-ai.com | Stage 1.5 候选锚定 |
| Tavily API | tavily.com | 联网搜索 |

## 编码规范

- **语言**: 全中文注释、日志、文档
- **类型标注**: 所有新代码必须使用 type hints
- **命名**: `snake_case` 函数/变量, `PascalCase` 类
- **配置**: 通过 `.env` 环境变量管理，代码中使用 `os.environ.get()`
- **数据对象**: 访问前先验证对象类型（属性访问 vs 字典 `.get()`）

## 注意事项

- **入库语义 (v3.9)**: `_run_pipeline(persist_to_db=True)` 在写完本地 result JSON 后自动 `save_graph` + `rebuild_insurance_hierarchy`。SSE 路由调用时永远传 `True`，所以**客户端中途断开 SSE 也不会导致流水线孤儿**；CLI 跑则保持默认 `False` 不动 DB
- **insurance_hierarchy schema (v3.9)**: `label TINYINT` 含 `CHECK (label IN (0,1,2))` —— 0=必做, 1=可做, 2=不做（三态）；`match_confidence DECIMAL(5,2) NULL` —— 从 `匹配置信度` 字段在 rebuild 时持久化，NULL 表示历史无数据。schema 演进走 `scripts/migrate_add_match_confidence.py`（幂等，重复运行安全）
- **load_full 缓存契约 (v3.9)**: 详情页用 `/api/graph/load_full` 一次拉回图谱 + 医保层级，前端 `cachedInsRows` 闭包变量缓存。`btnInsRefresh`、`saveGraph` 成功后必须把 `cachedInsRows = null` 强制下次走 `/api/insurance/{disease}` 重拉
- **SSE 进度回调 (v3.9)**: `run_pipeline(..., progress_callback)` 在 Stage 1.5/2/3/4/4.5/save/insurance 节点都 `_emit(stage, current, total, message)`；`pipeline.py` 1s poll + queue drain + 15s 心跳兜底。**禁止**把 `save_graph`/`rebuild_insurance_hierarchy` 等同步 DB 调用放回 SSE 生成器
- **bcrypt 版本**: 必须 `bcrypt==4.0.1`（4.1+ 与 passlib 不兼容）
- **ODBC 驱动**: 生产环境为 ODBC Driver 18（Ubuntu 24.10 无 Driver 17），通过 `GDPARSE_DB_DRIVER` 环境变量控制
- **连接字符串**: 代码已内置 `TrustServerCertificate=yes`，兼容 Driver 17/18
- **编码联想搜索**: 前端走 `/api/catalog/search` → SQL Server (catalog_svc/catalog_med 表, 含 ICD 名称搜索)；流水线内部通过 CatalogLoader 单例加载 Excel + ICD 映射表，两条链路独立但数据一致
- **ICD 映射**: `核心码映射icd.xlsx` (1,746 核心码, 3,051 行 ICD-9-CM 手术操作映射) 运行时 merge 到 svc_df，svc_structured 三层展开 (core + comprehensive + icd ≈ 11,495 条)。MatchResult 携带 `selected_icd_codes`/`selected_icd_names`/`match_source` 字段
- **部署脚本**: `scripts/deploy_to_prod.py` 使用 paramiko SFTP+SSH 部署，生产 venv 路径 `/opt/gdparse/venv/bin/python3`，SQL 导入需设置 `GDPARSE_DB_DRIVER="ODBC Driver 18 for SQL Server"`。支持 `--skip-gcd-data`（日常跳过 routes/ 330MB）和 `--init-db`（远程执行建表脚本）
- **skills 目录**: Stage 1/1.5 的 Prompt 模板在 `src/skills/`，部署时必须包含此目录
- **模型离线加载**: BGE 和 Reranker 均从本地缓存加载，零联网依赖。BGE 通过 `cache_folder` 参数让 SentenceTransformer 自动解析 HF cache 格式（不可直接传 snapshot 路径），Reranker 直接传本地快照绝对路径
- **SSE 心跳**: 流水线长任务期间每 15 秒发送心跳事件（`await asyncio.sleep`），防止连接空闲断开
- **SSE 异步约束**: `pipeline.py` 的 async generator 中**禁止**使用 `future.result(timeout=N)` 等同步阻塞调用，会冻结 uvicorn 事件循环导致 SSE 数据无法发送。必须用 `await asyncio.sleep()` + `future.done()` 非阻塞等待
- **OCR 降级**: Stage 0 使用 pdfplumber + PyMuPDF + PaddleOCR 逐页三级判定（文本页/扫描页/空白页），OCR 引擎懒加载（纯文本 PDF 不初始化）。`extract_text()` 返回 `ExtractResult` dataclass（含 text + stats）
- **PaddleOCR 版本**: 生产环境使用 paddlepaddle 2.x + paddleocr 2.x（CPU模式），模型缓存在 `/home/admin2/.paddleocr/whl/`
- **流水线自动存库**: 流水线完成后自动调用 `save_graph()` 写入 SQL Server，不依赖前端触发
- **GCD 频次匹配**: `tool/gcd_matcher.py` 在 Stage 4 后自动运行。ICD-10 四级 fallback（精确名称→四位码→三位码→编码溯源反查）。`base_db/gcd/routes/` 含 4593 个 DIP 路径 JSON（~330MB），按需加载。匹配结果写入 `gcd_guideline_map` 表（best-effort，失败不阻断 pipeline）。前端 hover 展开项目节点显示 DIP 使用率 tooltip
- **GCD 数据来源**: 从 `Zadig/data/` 静态拷贝，变更频率极低（年度更新）。`base_db/gcd/VERSION.txt` 记录拷贝日期
- **自由章节结构 (v3.8)**: 图谱数据使用 `治疗章节` 数组替代旧版固定四节点（围手术期治疗方案.术前/术中/术后 + 非手术治疗方案）。每个章节为 `{章节名称, 治疗措施[]}` 对象，章节名由 LLM 按指南原文命名（如外科: 术前/术中/术后/非手术; 内科: 生活方式干预/口服药物/注射治疗/并发症管理）。`compat_service.py` 提供旧→新自动转换（v2→v3→v4 串联），加载时惰性迁移、保存后持久化新格式
- **路径分类 (v3.10)**: Stage 1 LLM 输出章节级 `路径类型` ∈ {手术操作, 非手术操作, 通用诊断} + `路径归属理由`；治疗措施可选 `路径类型覆盖`/`路径覆盖理由`（默认 null 继承章节）。下游 Stage 1.5–4.5 透传字段，不做修改。`stage1_semantic_parse.txt` 末尾新增"路径分类要求"章节（三类定义 + 强信号词 + 6 个 Few-Shot 边界示例）
- **mapping_icd9.csv (v3.10)**: 移至 `src/base_db/mapping_icd9.csv` (3,042 行 ICD-9-CM 手术操作码↔项目码映射)。`insurance_service._surgical_proc_codes_index()` 用 `@lru_cache(maxsize=1)` 加载为 `set[str]`，rebuild 时对每个核心码做 O(1) 命中检查。文件缺失时打 warning 并返回空 set，不阻断 rebuild
- **rebuild 同核心码聚合 (v3.10)**: `_extract_coded_items` 在 best dict 合并循环里按 OR 优先级聚合 path_type（手术操作 > 非手术操作 > 通用诊断）。`path_type_source` 取值 chapter/override/aggregation/legacy 四种，分别表示：章节级直接打标 / 措施级覆盖 / 跨章节聚合 / compat 老格式注入。`is_surgical_body = (path_type == "手术操作") and (core_code in surgical_proc_codes_index)`
- **insurance_hierarchy schema (v3.10)**: 新增三列 `path_type NVARCHAR(20) NULL`, `is_surgical_body BIT NULL`, `path_type_source NVARCHAR(20) NULL`。Schema 演进走 `scripts/migrate_add_path_type.py`（幂等，重复运行安全）。CSV 导出新增"路径类型 / 手术本体 / 路径来源"三列
- **老指南兼容 (v3.10)**: `compat_service._normalize_v3_to_v4` 在转换 v3→v4 自由章节时按老固定章节名注入路径类型（术前/术中/术后→手术操作, 非手术治疗→非手术操作），打 `_legacy_path_type=True` 标记。rebuild 时 `_extract_coded_items` 识别该标记，落库时 `path_type_source="legacy"`，前端 path_type 列展示 "L" 角标 + tooltip 提示老格式自动注入。老指南 graph_data 不写回，依赖加载时 lazy 注入
- **指南原文 Tab (v3.10)**: 详情页第四个 view-tab，独立 `<div id="source-view">` 容器。点击切换时调用 `GET /api/guide/{disease}/source_text` 返回 `{text_content, file_name, total_pages, has_tables}`。后端 `source_text_service.load_source_text()` 通过 `guide_graphs.guide_name` 解析目录名 → 优先读 `pdf_result/{guide_name}/parsed_full.json` → 兜底读 `text.txt`。前端缓存 `cachedSourceText`（切换疾病时清空），Ctrl+F (Cmd+F) 当 currentView==='source' 时拦截浏览器原生 Find 聚焦到搜索框
- **指南原文搜索 (v3.10)**: `highlightSourceMatches(query)` 用 `RegExp(escapeRegExp(query), 'gi')` 全文 replace 后挂 innerHTML（escape 后的 HTML 上 replace，搜索词不含 HTML 元字符所以安全）；Enter/Shift+Enter 在 `<mark>` 列表前后跳转 + `scrollIntoView({behavior:'smooth',block:'center'})`；Esc 清空；200ms input debounce 避免单字符按键全文重渲染卡顿；匹配计数显示 `{当前+1}/{总数}`
- **前端动态渲染**: 前端 Cytoscape 图谱和列表视图均动态遍历 `治疗章节` 数组，不再硬编码章节名
- **Bug 修复**: 修复后必须端到端测试（后端 → 前端显示）
- **部署验证**: 代码修改后需重启服务验证（`sudo systemctl restart gdparse`）
