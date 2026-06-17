# GdParse 项目记忆

## 项目概况

- **用途**: 医学临床指南智能解析 → 医保编码匹配 → 知识图谱
- **版本**: v3.10
- **开发路径**: `/Users/shane/26er/GdParse` (Mac) / `D:\26er\GdParse` (Win)
- **生产路径**: `/opt/gdparse/` (192.168.31.62)

## 核心架构 (v3.10)

```
Stage 0 (pdfplumber+PyMuPDF/PaddleOCR 提取) → Stage 1 (DeepSeek V3 语义解析 + 路径分类)
  → Stage 1.5 (M3-Plus 候选锚定+真实进度回调) → Stage 2 (BGE+Reranker+ICD三层展开)
  → Stage 2.5 (动态置信度门限) → Stage 3 (一对多整合, 含路径类型透传) → Stage 4 (编码溯源+ICD映射)
  → Stage 4.5 (GCD 频次匹配 → DIP 使用率)
  → [v3.9] 自动入库 save_graph + rebuild_insurance_hierarchy（_run_pipeline 内部）
  → [v3.10] rebuild 时同核心码 OR 聚合 path_type + mapping_icd9 命中标 is_surgical_body
```

## 版本演进

### v3.10.7 (当前, 2026-05-29)
- **OOM 防护 + GPU 真正高效推理**: v3.10.6 解决了 model 上 GPU 问题，但 forward 推理时 batch_size=128/max_length=512 默认值导致 activation memory ~5GB → 与 sglang 共享 48GB GPU 时只剩 2GB free → **CUDA OOM，PyTorch 静默 fallback CPU**。表现：journalctl 写"加载完成 device=cuda:0 dtype=float16"但 nvidia-smi util 持续 0% + worker 8 cores CPU 满载。**根因实测**：`Process 4033684 (sglang) has 37.21 GiB, Process 586601 (gdparse) has 3.01 GiB ... 6.44 MiB free` — Reranker init OK，第一次 forward 时 KV cache 分配失败。**修复**：`FlagReranker(..., batch_size=8, max_length=256)` 减 activation memory 32× 到 ~150MB；init 后加 `torch.cuda.empty_cache()` 释放 fp32→fp16 转换残留 buffer；print 出 GPU 剩余 MB 便于诊断。预期 Stage 2 = 5850 pairs / 8 = 731 batches × ~10ms = **~7 秒**

### v3.10.6 (2026-05-29)
- **修复 FlagEmbedding 1.3.5 的 devices/use_fp16 参数无效问题**: v3.10.5 显式传 `FlagReranker(devices=['cuda:0'], use_fp16=True)` 后 print 出"GPU fp16, cuda:0"但实际 GPU util 持续 0%，worker CPU 满载。**根因**：FlagEmbedding 1.3.5 的 `__init__` 接受 `devices` 和 `use_fp16` 参数但**不会真把 model 移到 GPU**（实测 `model.device=cpu, dtype=float32`）。**修复**：init 后手动 `self.reranker.model = self.reranker.model.to('cuda:0').half()`。**实测验证**：50 pairs 推理 CPU fp32 2775ms vs GPU fp16 **49.6ms（56× 提速）**；5850 pairs 全量 (117 子项 × 50) GPU fp16 仅需 **1.63 秒** vs CPU 30 分钟-2 小时。

### v3.10.5 (2026-05-29)
- **Reranker GPU 尝试 (init 参数路径)**: 显式 `FlagReranker(devices=["cuda:0"], use_fp16=True)` — 看上去 init 走了 GPU 分支并打印"GPU fp16, cuda:0"，但 FlagEmbedding 1.3.5 实际 bug 没真把 model 上 GPU，效果同 CPU。v3.10.6 才真正修复

### v3.10.4 (2026-05-29)
- **修复 term_expander.py 部署遗漏**: `scripts/deploy_to_prod.py` 的 DEPLOY_FILES 列表里**从未包含** `tool/term_expander.py`，导致 v3.10 部署时 prod 跑的是 v3.9 老版本（无 `路径类型`/`路径类型覆盖`/`路径覆盖理由` 字段）。v3.10/3.10.1/3.10.2 代码不访问这些字段（路径类型从 semantic_json 取），所以甲状腺癌能跑成功。但 v3.10.3 的 `_dump_json_safe(stage1_5_partial, ...)` 第一次访问 `er.路径类型`，触发 `AttributeError` → 后台 future 静默崩溃 → 肺癌 Stage 1.5 完成 5.4 分钟后 worker 永久 idle (0 CPU/0 IO/无 result/无 partial)。修复：(a) `deploy_to_prod.py` DEPLOY_FILES 加入 `tool/term_expander.py`；(b) SFTP 单独把 prod 上的 term_expander.py 更新到 v3.10 含 11 处路径字段

### v3.10.3 (2026-05-29)
- **Stage 1.5/2 进度可见性**: `run_full_pipeline.py` 之前 Stage 1.5 (M3-Plus 串行调用) 和 Stage 2 (BGE+Reranker 精排) 都没有中间文件持久化，长跑（>15 分钟）期间用户看不到任何进度。本次增加：(a) Stage 1.5 完成后 dump `intermediate/stage1_5_partial.json` 含所有治疗的展开项 + 路径类型；(b) Stage 2 每 5 个 match dump `intermediate/stage2_partial.json` 含 code/name/score/ambiguous；(c) 每条匹配 print 带 `耗时X.Xs, avg=Y.Ys/项, ETA Z 分钟`；(d) TreatmentMatcher 初始化打点（BGE+Reranker 加载耗时）。容错：dump 失败不阻断流水线，仅 print warning

### v3.10.2 (2026-05-29)
- **SSE 入库孤儿修复 (第二种)**: `pipeline.py` 之前 Stage 1 完成后顺序是 `future.result() → yield "1 done" → yield "1.5 running" → submit _run_pipeline`。如果客户端在两个 yield 之间断 SSE，async generator 抛 `CancelledError`（继承 BaseException，不被 `except Exception` 捕获），`_run_pipeline` 永远不 submit → 后台线程没启动 → 不入库 → "肺癌指南卡在术语展开"现象。修复：把 `_pipeline_executor.submit(_run_pipeline, ...)` 移到 yield 之前，让后台线程立即启动（submit 是同步代码，无 await 点，不会被 cancel 打断）。v3.9 的"SSE 入库孤儿修复"只保护 submit 之后断的情况，本次补全 submit 之前的窗口

### v3.10.1 (2026-05-29)
- **Stage 1 复用语义升级**: `pipeline.py::_stage1_result_exists()` 从 "文件存在即复用" 改为 "含 `路径类型` 字段才复用"。老格式 stage1_semantic_parse_record.json（v3.9 及更早）会被自动识别为过期 → 触发 Stage 1 重跑用新 prompt，保证 v3.10 路径分类下沉到所有指南。空章节 / 解析失败按存在处理避免误触

### v3.10 (2026-05-28)
- **路径分类**: Stage 1 章节级 `路径类型` ∈ {手术操作, 非手术操作, 通用诊断} + 路径归属理由；治疗措施级可覆盖；`stage1_semantic_parse.txt` 末尾追加"路径分类要求"章节（三类定义 + 强信号词 + 6 个 Few-Shot 边界示例）
- **mapping_icd9 接入**: csv 从仓库根迁入 `src/base_db/mapping_icd9.csv` (3,042 行)，`insurance_service._surgical_proc_codes_index()` lru_cache 加载为 set；rebuild 命中 → is_surgical_body=true（仅手术操作路径）
- **insurance_hierarchy schema**: 新增 `path_type NVARCHAR(20) NULL` + `is_surgical_body BIT NULL` + `path_type_source NVARCHAR(20) NULL`（值域: chapter/override/aggregation/legacy）；`scripts/migrate_add_path_type.py` 幂等迁移
- **同核心码跨章节聚合**: `_extract_coded_items` OR 优先级（手术操作>非手术操作>通用诊断）；多章节聚合时除 legacy 外 source 标 "aggregation"
- **老指南兼容**: `compat_service._normalize_v3_to_v4` 转换时按老固定章节注入路径类型（围手术期→手术操作, 非手术→非手术操作）+ `_legacy_path_type=True` 标记；graph_data 不写回，lazy 注入
- **新 API 端点**: `GET /api/guide/{disease}/source_text` 返回 `{text_content, file_name, total_pages, has_tables}`；`source_text_service.load_source_text()` 通过 `guide_graphs.guide_name` 解析目录 → 优先 `parsed_full.json` → 兜底 `text.txt`
- **前端 SPA**:
  - 医保表新增"路径类型"列（紧跟"目录类型"），★ 标记手术本体，"L" 角标标记 legacy 数据；路径类型筛选下拉 {全部/手术操作/非手术操作/通用诊断}，change 时仅 hide/show tr 不重渲染
  - 详情页新增第四个 view-tab "指南原文"，独立 `<div id="source-view">` + 工具栏（搜索框 + 上/下箭头 + 匹配计数 + 清空 + 元数据）+ `<pre id="source-text">`；切换时按需 fetch + 缓存，Ctrl+F (Cmd+F) 当 currentView==='source' 时拦截浏览器原生 Find
  - 全文搜索手写实现（不引 mark.js）：escape HTML 后用 `RegExp(escapeRegExp(query),'gi')` replace 挂 mark；Enter/Shift+Enter 跳转 + scrollIntoView；Esc 清空；200ms input debounce
- **CSV 导出**: 新增"路径类型 / 手术本体（✓/空）/ 路径来源"三列
- **部署脚本**: `deploy_to_prod.py` 的 DEPLOY_FILES 显式补充 `base_db/mapping_icd9.csv`, `api/services/source_text_service.py`, `api/routers/guides.py`, `scripts/migrate_add_path_type.py`（部署脚本是显式列表非全量同步）

### v3.9 (2026-05-12)
- **DB schema**: `insurance_hierarchy.match_confidence DECIMAL(5,2) NULL` 持久化匹配置信度；`CHECK (label IN (0,1,2))` 显式三态枚举（0=必做/1=可做/2=不做）
- **迁移脚本**: `scripts/migrate_add_match_confidence.py`（幂等 ALTER + 从 guide_graphs JSON 回填，重复运行安全）
- **新端点**: `GET /api/graph/load_full` 一次返回图谱 + 医保层级（含 match_confidence），详情页用此端点，前端 `cachedInsRows` 缓存切 tab 零延迟
- **SSE 入库孤儿修复**: `_run_pipeline(persist_to_db=True)` 内部完成 save_graph + rebuild_insurance_hierarchy，**客户端中途断开 SSE 后台仍会落库**（已端到端回归验证: ver=3 by=pipeline 自动写入）
- **真实进度回调**: Stage 1.5/2/3/4/4.5/save/insurance 通过 `progress_callback(stage, current, total, message)` → `queue.Queue` → SSE drain；1s 轮询 + 15s 心跳兜底；前端进度条插值显示 `[N/M]`
- **rebuild_insurance_hierarchy 重构**: `_hierarchy_index()` lru_cache 字典查找替代 DataFrame 扫描；批量 `executemany` INSERT 替代逐行；50-100 行 INSERT 从秒级降到 50ms
- **前端 SPA**:
  - Ctrl/Cmd+F 树视图末级节点搜索（实时高亮 `match-hit` + `match-current` 当前命中 + `match-dim` 置灰 + ↑↓ 导航 + Esc 清空）
  - 医保表新增"置信度"列（绿 ≥80 / 黄 50-79 / 红 <50 / 灰 NULL）
  - `cachedInsRows` 闭包缓存命中切 tab 零延迟；保存后清缓存
- **systemd**: `gdparse.service --timeout 7200 --graceful-timeout 7200`（之前实际 600，文档声明 7200，本次对齐）
- **`/api/graph/save` 异步化**: 医保层级重建走 FastAPI `BackgroundTasks`，保存响应不再阻塞

### v3.8 (2026-04-19)
- 开发流程迁移到 uv（pyproject.toml + uv.lock）+ 交接文档六件套（docs/01–06）。运行时与 v3.7 完全一致。

### v3.7 (2026-03-23)
- GCD 频次匹配（DIP 临床路径 code-to-code 使用率）+ 前端 tooltip + gcd_guideline_map 持久化

### v3.6 (2026-03-18)
- ICD-9-CM 手术名称三层展开（核心码映射icd.xlsx 1,746 码 merge）+ Stage 3/4 输出含 ICD 信息

### v3.5 (2026-03-17)
- Stage 0 扫描版 PDF OCR 降级（PyMuPDF + PaddleOCR）+ SSE 事件循环修复（async 非阻塞）

### v3.4 (2026-03-17)
- 模型离线加载（BGE+Reranker）+ SSE 15s 心跳 + 自动存库 + gunicorn timeout 7200s

### v3.3 (2026-03-12)
- Stage 0 PDF提取 + 文件名规范化 + 指南重命名 + 删除权限/资源清理

### v3.1 (expert-workstation 基础)
- JWT 认证 + SQL Server 持久化 + 乐观锁 + Tavily 搜索 + v2→v3 兼容层

## 关键文件

| 文件 | 说明 |
|------|------|
| `src/api/main.py` | FastAPI 后端入口 |
| `src/api/routers/auth.py` | 认证路由 (login/me/users) |
| `src/api/routers/graph.py` | 图谱 save/load/list/load_full(v3.9)/rename/delete; save 用 BackgroundTasks 异步重建医保 |
| `src/api/routers/insurance.py` | 医保层级 CRUD + CSV 导出 (v3.9 含 match_confidence) |
| `src/api/routers/pipeline.py` | SSE 流水线 (v3.9 真实进度 + 入库放 _run_pipeline 内部) |
| `src/api/routers/search.py` | Tavily 联网搜索 |
| `src/api/dependencies.py` | JWT 鉴权中间件 |
| `src/api/services/db_service.py` | SQLAlchemy Engine 单例 |
| `src/api/services/auth_service.py` | bcrypt + JWT 签发验证 |
| `src/api/services/graph_db_service.py` | 图谱 CRUD + 历史 + 乐观锁 + rename |
| `src/api/services/insurance_service.py` | 医保层级 (v3.9 lru_cache 索引 + 批量 INSERT + match_confidence) |
| `src/api/services/compat_service.py` | v2→v3.0 / v3→v4 格式兼容 |
| `src/api/services/neo4j_service.py` | Neo4j 图写入 |
| `src/parsers/pdf_parser.py` | PdfParser (pdfplumber + PyMuPDF/PaddleOCR 三级降级) |
| `src/tool/run_full_pipeline.py` | Stage 1.5→4.5 重跑; **persist_to_db** 控制是否自动入库 (v3.9) |
| `src/tool/treatment_matcher.py` | BGE 召回 + Reranker 精排 + 动态权重 |
| `src/scripts/init_gdparse_db.py` | 数据库建表+初始用户 (v3.9 含 ck_insurance_label + match_confidence) |
| `src/scripts/migrate_add_match_confidence.py` | v3.9 幂等迁移脚本 (ALTER + 回填) |
| `src/web/index.html` | 前端 SPA (v3.9 Ctrl+F 末级搜索 + 医保表置信度列 + load_full 缓存) |
| `gdparse.service` | systemd unit (v3.9 --timeout 7200 --graceful-timeout 7200) |
| `pyproject.toml` / `uv.lock` | Python 依赖 (uv 管理) |

## 部署信息 (2026-03-13 已部署)

### 生产服务器
- **主机**: 192.168.31.62 (Ubuntu 24.10, x86_64, RTX 5880 Ada 48GB)
- **SSH**: admin2 (需密码认证, paramiko 连接)
- **部署路径**: `/opt/gdparse/` (526MB)
- **Python**: 3.12.7 (独立 venv: `/opt/gdparse/venv/`)
- **进程**: gunicorn 4 workers × UvicornWorker, ~308MB 内存
- **端口**: 8889, systemd 服务 `gdparse`, 开机自启
- **日志**: `/opt/gdparse/logs/{access,error}.log`

### ODBC 驱动兼容性
- Ubuntu 24.10 无 msodbcsql17 包，实际安装 **ODBC Driver 18**
- `.env` 中 `GDPARSE_DB_DRIVER=ODBC Driver 18 for SQL Server`
- 代码通过环境变量读取驱动名 + 内置 `TrustServerCertificate=yes`，Driver 17/18 均兼容

### 数据库连接
- **SQL Server**: 192.168.31.142:1433, 库 GdParse, 用户 machendong
- **Neo4j**: bolt://192.168.31.62:7687, 用户 neo4j, 库 neo4j

### 账号
| 用户名 | 角色 | 初始密码 |
|--------|------|---------|
| admin | admin | admin123 |
| editor1-5 | editor | Editor@2026 |

## 依赖注意

- **bcrypt**: 必须 `==4.0.1`（4.1+ 与 passlib 不兼容）
- **passlib**: `passlib[bcrypt]>=1.7.4`
- **pdfplumber**: `>=0.11`（Stage 0 PDF提取）
- **gunicorn**: 未在 requirements.txt 中，部署时单独安装

## 同服务器其他服务

- **sglang**: :30000 (Zadig 用, Baichuan-M2-32B, 互不干扰)
- **Neo4j**: :7687 (GdParse + Zadig 共用)
