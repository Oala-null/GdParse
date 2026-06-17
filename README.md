# GdParse - 医学临床指南智能解析系统

将临床诊疗指南 PDF 自动解析为结构化 JSON，匹配中国医保目录编码，并提供专家工作站进行可视化编辑与知识图谱管理。

> 👋 **新人请先看 `docs/`**
> - Windows 同事：`docs/01_onboarding_windows.md`
> - Mac 同事：`docs/01b_onboarding_mac.md`
> - 想理解流水线（零 AI 基础友好）：`docs/03_ai_pipeline_explained.md`

## 版本

**v3.9** — 流水线健壮性 + 医保层级置信度。`insurance_hierarchy` 新增 `match_confidence DECIMAL(5,2)` 列、`CHECK (label IN (0,1,2))` 三态枚举显式约束。新增 `GET /api/graph/load_full` 一次返回图谱 + 医保层级。SSE 流水线入库逻辑从生成器移入 `_run_pipeline` 内部，**客户端断开不再丢入库**；Stage 1.5/2/3/4/4.5/save/insurance 真实进度回调；`rebuild_insurance_hierarchy` 重构 lru_cache 索引 + 批量 executemany INSERT。前端新增 Ctrl+F 树视图末级节点搜索 + 医保表置信度列 + load_full 缓存。systemd `--timeout 7200 --graceful-timeout 7200`。

**v3.8** — 开发流程迁移到 uv（pyproject.toml + uv.lock）+ 交接文档六件套（docs/01–06）。运行时与 v3.7 完全一致。

**v3.7** — GCD 频次匹配（DIP 临床路径 code-to-code 使用率） + 前端 tooltip + gcd_guideline_map 持久化

## 流水线架构

```
PDF 指南原文
    ↓
【Stage 0】PDF 自动文本提取 + OCR 降级                 ← v3.5 OCR 降级
    上传 PDF 后逐页三级判定:
      文本页(≥50字符) → pdfplumber 提取
      扫描页(<50字符+大图片) → PyMuPDF渲染 + PaddleOCR识别
      空白页 → 跳过
    OCR 引擎懒加载: 纯文本 PDF 零额外开销
    文件名规范化: [PDF]_xxx_1.pdf → xxx
    幂等: text.txt 已存在则跳过
    ↓
【Stage 1】DeepSeek V3 语义解析                      ← v3.2 自动集成到 SSE 流水线
    提取治疗方案（术前/术中/术后/非手术）→ 语义级 JSON
    SSE 自动检测: 已存在则跳过，不存在则调用 DeepSeek V3
    ↓
【Stage 1.5】Baichuan M3-Plus 术语展开               ← v2.1 候选锚定
    CandidateBuilder 按疾病+治疗项动态筛选候选列表
    候选列表注入 Prompt → M3-Plus 从列表中选择（精确命中 95.6%）
    [未匹配:描述] 逃生阀 → Stage 2 兜底搜索
    ↓
【Stage 2】BGE 向量召回 + Reranker 精排              ← v3.6 ICD 三层展开
    svc_structured 三层展开: core(4631) + comprehensive(4584) + ICD(2280) = 11,495 条
    核心码映射icd.xlsx 运行时 merge (1,746 核心码, 37.7% 覆盖率)
    BGE-small-zh Top50 召回 → bge-reranker-v2-m3 精排
    动态权重评分（手术/检查/药品/支持 四类权重矩阵）
    MatchResult 携带 match_source (core/comprehensive/icd) + ICD 编码/名称列表
    v3.4: 所有模型从本地缓存加载，零联网依赖
    ↓
【Stage 2.5】动态置信度门限                           ← v2.2 新增
    批次中位分 + 类别基线 → 低分结果自动拦截
    ↓
【Stage 3】结果整合                                    ← v3.6 含 ICD 信息
    一对多输出：每个指南术语 → N 个医保编码
    每项携带 ICD编码列表、ICD名称列表、匹配来源
    ↓
【Stage 4】编码溯源预处理                             ← v3.6 含 ICD 映射
    对每个匹配编码从 svc_all/med_all 提取同前缀附近编码
    每个附近编码附带 ICD映射 字段 (如 "06.3100 甲状腺叶切除术")
    写入 `编码溯源` 字段，供前端溯源面板展示
    ↓
【Stage 4.5】GCD 频次匹配                              ← v3.7 新增
    疾病名称 → ICD-10 四级 fallback → DIP 组列表
    每个展开项目编码 vs 每个 DIP route 的 standard_items → code-to-code 精准匹配
    注入 gcd_usage 字段: {hit_count, total_groups, usage_rate, icd10, source}
    匹配结果写入 SQL Server gcd_guideline_map 表（best-effort，失败不阻断）
    前端 hover 展开项目节点显示 tooltip: "DIP使用率: 37/44 (84.1%)"
    ↓
输出 result_{疾病名}.json → 自动保存到 SQL Server → 专家工作站可视化
    v3.4: SSE 每 15 秒心跳 + 流水线完成自动存库
    v3.9: 入库逻辑从 SSE 生成器移入 _run_pipeline 内部（persist_to_db=True）
          → 客户端中途断开也不再丢入库，guide_graphs + insurance_hierarchy 一并落库
          → Stage 1.5/2 真实进度回调（current/total/message）+ 心跳兜底
```

## 快速开始

> 完整步骤详见 `docs/01_onboarding_windows.md` 或 `docs/01b_onboarding_mac.md`。

```bash
cd GdParse                  # 项目根目录（含 pyproject.toml）
uv sync                     # 一次性同步依赖（首次 ~3GB，含 torch）

cp src/.env.template src/.env
# 编辑 src/.env，填 GDPARSE_DB_PASSWORD / DEEPSEEK_API_KEY / BAICHUAN_API_KEY（向 Shane 索取）

# 启动专家工作站
uv run uvicorn api.main:app --reload --port 8889 --app-dir src
# 浏览器打开 http://localhost:8889  登录: admin / admin123

# 流水线工具（按需）
uv run python src/tool/guide_processor.py
uv run python src/tool/run_full_pipeline.py --guide 甲状腺癌 --disease 甲状腺恶性肿瘤
uv run python src/tool/test_deepseek_stage1.py
uv run python src/tool/run_thyroid_dashboard.py
```

## 项目结构

```
GdParse/
├── src/
│   ├── api/                             # FastAPI 后端 (v3.9)
│   │   ├── main.py                      # 入口（JWT + CORS + 路由挂载）
│   │   ├── dependencies.py              # JWT 鉴权中间件
│   │   ├── routers/
│   │   │   ├── auth.py                  # 认证路由 (login/me/users)
│   │   │   ├── graph.py                 # 图谱 save/load/list + load_full (v3.9)；save 用 BackgroundTasks 异步重建医保层级
│   │   │   ├── guides.py                # 指南管理 + PDF 下载
│   │   │   ├── insurance.py             # 医保层级 CRUD + CSV 导出 (v3.9 含 match_confidence)
│   │   │   ├── pipeline.py              # SSE 流水线（v3.9 真实进度回调 + 入库放 _run_pipeline 内部）
│   │   │   └── search.py                # Tavily 联网搜索
│   │   └── services/
│   │       ├── db_service.py            # SQLAlchemy Engine 单例
│   │       ├── auth_service.py          # bcrypt + JWT 签发验证
│   │       ├── graph_db_service.py      # 图谱 CRUD + 历史 + 乐观锁 + 重命名 + 完整删除
│   │       ├── guide_service.py         # 指南列表扫描
│   │       ├── compat_service.py        # v2→v3.0 / v3→v4 格式兼容
│   │       ├── insurance_service.py     # 医保层级（v3.9 lru_cache 索引 + 批量 INSERT + match_confidence）
│   │       └── neo4j_service.py         # Neo4j 图写入
│   │
│   ├── parsers/                         # 解析器模块
│   │   └── pdf_parser.py               # PdfParser (pdfplumber + PyMuPDF/PaddleOCR 降级, v3.5)
│   │
│   ├── tool/                            # 核心流水线模块
│   │   ├── guide_processor.py           # 流水线控制器 + run_stage1() 独立函数
│   │   ├── run_full_pipeline.py         # Stage 1.5→4 重跑脚本
│   │   ├── pdf_to_structured_json.py    # PDF→text.txt 提取（PdfGuideParser）
│   │   ├── test_deepseek_stage1.py      # DeepSeek V3 质量验证（v3.2 新增）
│   │   ├── treatment_matcher.py         # 智能匹配器（v3.6 ICD三层展开 + Reranker+动态权重）
│   │   ├── gcd_matcher.py              # GCD 频次匹配（v3.7 ICD查表+DIP路径+code-to-code匹配）
│   │   ├── term_expander.py             # M3-Plus 术语展开模块
│   │   ├── candidate_builder.py         # 候选列表构建器 + CatalogLoader(ICD merge 单例)
│   │   ├── catalog_searcher.py          # 医保目录搜索
│   │   ├── run_thyroid_dashboard.py     # 全量测试+Dashboard
│   │   └── encoding_fix.py             # Windows UTF-8 编码修复
│   │
│   ├── web/                             # 前端 SPA
│   │   └── index.html                   # Cytoscape.js 知识图谱 + 登录 + SSE 进度
│   │
│   ├── skills/                          # 提示词模板
│   ├── config/                          # API 配置（DeepSeek/Baichuan）
│   ├── scripts/                         # 工具脚本
│   │   ├── init_gdparse_db.py          # 数据库初始化（v3.9 含 match_confidence + ck_insurance_label）
│   │   ├── migrate_add_match_confidence.py # v3.9 迁移脚本（幂等 ALTER + JSON 回填）
│   │   ├── import_catalog_to_sql.py    # 编码目录导入 SQL Server (含 ICD 列)
│   │   └── deploy_to_prod.py           # paramiko 生产部署脚本 (--skip-gcd-data/--init-db)
│   ├── base_db/                         # 医保目录数据 (svc_all.xlsx, med_all.xlsx, 核心码映射icd.xlsx, icd10_dict.xlsx)
│   │   └── gcd/                        # GCD 临床路径数据 (icd10_to_dip.json, dip_index.json, routes/×4593)
│   ├── pdf_source/                      # 下载/上传的 PDF 源文件
│   ├── pdf_result/                      # PDF 解析中间结果（text.txt）
│   └── result/                          # 最终输出 JSON
│
├── requirements.txt                     # Python 依赖
├── TECHNICAL_DOC.md                     # 技术架构文档
├── PROJECT_DOCUMENTATION.md             # 项目文档
└── README.md                            # 本文件
```

## API 端点 (v3.9)

| 方法 | 路径 | 鉴权 | 说明 |
|------|------|------|------|
| POST | `/api/auth/login` | 无 | 登录获取 JWT |
| GET | `/api/auth/me` | Bearer | 当前用户信息 |
| POST | `/api/auth/users` | admin | 创建用户 |
| GET | `/api/guides` | 无 | 指南列表和解析状态 |
| POST | `/api/upload` | 无 | 上传 PDF |
| POST | `/api/download` | 无 | 下载 PDF（支持 `custom_filename`） |
| POST | `/api/pipeline/run` | Bearer | SSE 流水线（Stage 0→1→1.5→2→2.5→3→4→4.5；v3.9 入库逻辑放在 `_run_pipeline` 内部，断连不丢库） |
| GET | `/api/graph/list` | 无 | 指南卡片列表（首页，含 node_count） |
| GET | `/api/graph/load?disease=` | 无 | 加载图谱（3 级 fallback） |
| GET | `/api/graph/load_full?disease=` | 无 | **v3.9** 一次返回图谱 + `insurance_hierarchy[]`（含 match_confidence），详情页用 |
| POST | `/api/graph/save` | Bearer | 保存图谱（乐观锁；医保层级走 BackgroundTask 异步重建） |
| POST | `/api/graph/rename` | editor/admin | 重命名指南（事务性更新 DB + 文件系统） |
| DELETE | `/api/graph/delete?disease=` | editor/admin | 删除指南（含 result/ + pdf_result/ 清理） |
| GET | `/api/insurance/{disease}` | 无 | 医保层级扁平数据（v3.9 多 `match_confidence` 字段） |
| PATCH | `/api/insurance/{disease}/{core_code}` | 无 | 更新单行 label（0=必做/1=可做/2=不做，DB CHECK 约束） |
| POST | `/api/insurance/{disease}/rebuild` | 无 | 从图谱重建医保层级 |
| GET | `/api/insurance/{disease}/export` | 无 | 导出 CSV（v3.9 含"匹配置信度"列） |
| GET | `/api/search?q=` | 无 | Tavily 联网搜索 |
| POST | `/api/neo4j/sync` | 无 | 同步到 Neo4j |

## 输出结构 (含编码溯源 + ICD 映射 + GCD 使用率)

```json
{
  "治疗名称": "声带功能评估",
  "展开项目": [
    {
      "展开名称": "间接喉镜检查",
      "项目类别": "诊疗项目",
      "临床科室": "耳鼻喉科",
      "必要性": "核心",
      "医保核心编码": "310403012",
      "医保核心名称": "间接喉镜检查",
      "匹配置信度": 99.97,
      "ICD编码列表": ["30.2100"],
      "ICD名称列表": ["间接喉镜下喉活组织检查"],
      "匹配来源": "core",
      "gcd_usage": {
        "hit_count": 6,
        "total_groups": 44,
        "usage_rate": 0.136,
        "icd10": "C73",
        "source": "name_match_l3"
      },
      "编码溯源": {
        "目录来源": "svc_all",
        "编码前缀": "310403",
        "附近编码": [
          {"编码": "310403003", "名称": "喉电图测试"},
          {"编码": "310403012", "名称": "间接喉镜检查", "当前匹配": true,
           "ICD映射": ["30.2100 间接喉镜下喉活组织检查"]}
        ]
      }
    }
  ]
}
```

## 依赖

| 依赖 | 用途 |
|------|------|
| `fastapi` + `uvicorn` | Web API 框架 |
| `pyjwt` + `passlib[bcrypt]` | JWT 认证 |
| `sqlalchemy` + `pyodbc` | SQL Server 持久化 |
| `sentence-transformers` | BGE-small-zh 向量嵌入 |
| `FlagEmbedding` | bge-reranker-v2-m3 精排 |
| `faiss-cpu` | 向量索引 |
| `openai` | DeepSeek V3 API（兼容 OpenAI 格式） |
| `httpx` | HTTP 客户端 |
| `tavily-python` | 联网搜索 |
| `pdfplumber` | PDF 文本提取（Stage 0, 文本页） |
| `PyMuPDF` | PDF 页面渲染为图片（Stage 0, 扫描页） |
| `paddleocr` + `paddlepaddle` | OCR 中文识别（Stage 0, 扫描页降级） |
| `neo4j` | 知识图谱写入 |

## 外部服务

| 服务 | 端点 | 模型 | 用途 |
|------|------|------|------|
| DeepSeek | `api.deepseek.com` | deepseek-chat (V3, 128K) | Stage 1 语义解析 |
| Baichuan | `api.baichuan-ai.com/v1` | Baichuan-M3-Plus | Stage 1.5 术语展开 |
| SQL Server | `192.168.31.142:1433` | — | 图谱 + 用户 + 编辑历史 + GCD匹配结果 |
| Neo4j | localhost:7687 | — | 知识图谱存储 |
| Tavily | `api.tavily.com` | — | 联网搜索指南 PDF |

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v3.9 | 2026-05-12 | **医保层级置信度 + SSE 健壮性**。`insurance_hierarchy` 新增 `match_confidence DECIMAL(5,2)` 列 + `CHECK (label IN (0,1,2))` 三态枚举约束（0=必做/1=可做/2=不做）+ 迁移脚本 `scripts/migrate_add_match_confidence.py`（幂等 ALTER + JSON 回填）。新增 `GET /api/graph/load_full` 端点（图谱 + 医保层级一次返回）。SSE 流水线入库逻辑从生成器移入 `_run_pipeline` 内部（`persist_to_db=True`），**客户端中途断开后台仍会自动 `save_graph` + `rebuild_insurance_hierarchy`**。Stage 1.5/2/3/4/4.5/save/insurance 真实进度回调（`current/total/message`），1s 队列 drain + 15s 心跳兜底。`rebuild_insurance_hierarchy` 重构 `_hierarchy_index()` lru_cache 字典查找替代 DataFrame 扫描，批量 executemany INSERT。`/api/graph/save` 改用 BackgroundTasks 异步重建医保层级。前端：Ctrl/Cmd+F 树视图末级节点搜索（实时高亮 + ↑↓ 导航 + Esc 清空）+ 医保表"置信度"列（绿/黄/红颜色化）+ `cachedInsRows` 命中切 tab 零延迟。systemd `--timeout 7200 --graceful-timeout 7200`（对齐文档声明） |
| v3.8 | 2026-04-19 | 开发流程迁移到 uv（pyproject.toml + uv.lock）+ 交接文档六件套（docs/01–06）。运行时与 v3.7 完全一致 |
| v3.7 | 2026-03-23 | GCD 频次匹配: Stage 4.5 自动注入 DIP 使用率（ICD-10 四级 fallback → 4593 条 DIP 路径 code-to-code 匹配 → gcd_usage 字段）+ 前端 hover tooltip + gcd_guideline_map 表持久化（四向倒查索引）+ 部署脚本 `--skip-gcd-data` / `--init-db` + base_db/gcd/ 数据目录（~330MB） |
| v3.6 | 2026-03-18 | ICD-9-CM 手术名称三层展开（核心码映射icd.xlsx 1,746码 merge 到 svc_df，svc_structured 从 ~9,200→11,495 条） + MatchResult 携带 ICD 编码/名称/match_source + Stage 3/4 输出含 ICD 信息 + SQL Server catalog_svc 表扩展 icd_codes/icd_names 列 + 联想搜索支持 ICD 名称 + 前端匹配卡片/联想/溯源三处 ICD 展示 + paramiko 部署脚本 |
| v3.5 | 2026-03-17 | Stage 0 扫描版 PDF OCR 降级（PyMuPDF + PaddleOCR 逐页三级判定，懒加载引擎） + SSE 事件循环修复（`future.result()` 阻塞→`await asyncio.sleep()` 非阻塞） + OCR 进度 SSE 实时推送 + ExtractResult 统计信息 |
| v3.4 | 2026-03-17 | 模型离线加载（BGE + Reranker 从本地缓存加载，零联网依赖） + SSE 心跳（15秒间隔，防止长任务空闲断连） + 流水线自动存库（完成后自动写入 SQL Server） + gunicorn timeout 600→7200s + 清理 Windows 残留路径 |
| v3.3 | 2026-03-12 | Stage 0 PDF 自动文本提取（pdfplumber） + 文件名规范化（去 `[PDF]_` 前缀和 `_N` 后缀） + 指南重命名 API（事务性 6 联动点更新） + 删除权限扩展（editor+admin） + 删除资源完整清理（result/ + pdf_result/） + `_count_nodes` 0 节点 bug 修复 + 前端重命名交互 + SSE Stage 0 进度推送 |
| v3.2 | 2026-03-11 | Stage 1（DeepSeek V3）自动集成到 SSE 流水线 + `run_stage1()` 独立函数 + 下载文件名 URL 解码 + 自定义文件名 + 前端进度条覆盖全流程 |
| v3.1 | 2026-03-11 | 专家工作站: JWT 认证 + SQL Server 持久化 + 乐观锁 + Tavily 搜索 + v2→v3 兼容层 + 版本历史 |
| v3.0 | 2026-03-11 | 专家工作站重构: FastAPI 后端 + Cytoscape.js 知识图谱 + Neo4j + 指南导入/上传/下载 + SSE 流水线 |
| v2.2 | 2026-03-09 | 全流水线重跑脚本 + Stage 4 编码溯源 + 前端 Mermaid SPA 可视化 + dist 部署包 |
| v2.1 | 2026-03-08 | 候选列表锚定（CandidateBuilder）+ 精确命中率 95.6% |
| v2.0 | 2026-03-08 | M3-Plus 术语展开 + Reranker 精排 + 动态权重 + 一对多输出 |
| v1.7 | — | 三阶段流水线（语义解析→智能匹配→结果整合） |
