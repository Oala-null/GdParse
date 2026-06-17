## 1. Stage 1 Prompt 落地与离线测试

- [x] 1.1 在 `src/skills/stage1_semantic_parse.txt` 末尾追加"路径分类要求"章节: 三类定义 + 强信号词 + 判定原则 + 输出字段增量(`路径类型` 章节级必填, `路径类型覆盖`+`路径覆盖理由` 措施级可选) + 6 个 Few-Shot 示例（含覆盖、通用诊断、检查归属路径等边界）
- [x] 1.2 用甲状腺癌指南原文 + 新 prompt 调一次 DeepSeek V3，人工核对每个章节路径类型 — **结果 10/10 = 100% 正确**（详见 `prompt_test_results.md`）
- [x] 1.3 跑乳腺癌（外科）+ 脑血管病（混合）— **加权 23/24 ≈ 96%，达标**；2 型糖尿病 text.txt 空白跳过；LLM 主动在混合章节标注"需在措施级覆盖"，prompt 规则被正确理解
- [x] 1.4 在 GdParse/openspec/changes/path-type-and-source-text-tab/ 新建 `prompt_test_results.md` 记录评估结果（每章节 LLM 判定 vs 期望，含完整差异说明）

## 2. 数据模型与 Schema 迁移

- [x] 2.1 在 `src/scripts/init_gdparse_db.py` 的 `insurance_hierarchy` CREATE TABLE DDL 中增加三列: `path_type NVARCHAR(20) NULL`, `is_surgical_body BIT NULL`, `path_type_source NVARCHAR(20) NULL`
- [x] 2.2 新建 `src/scripts/migrate_add_path_type.py`，对照 `migrate_add_match_confidence.py` 实现幂等迁移（检查列存在再 ALTER ADD），允许独立执行
- [x] 2.3 移动 `mapping_icd9.csv` 从仓库根目录到 `src/base_db/mapping_icd9.csv`，并在 `deploy_to_prod.py` 的 DEPLOY_FILES 中追加该路径（部署脚本是显式文件列表而非 base_db 全量同步，需要显式补充）
- [x] 2.4 在本地 SQL Server 上执行 `migrate_add_path_type.py` 验证幂等性（重复运行 2 次不抛错），目测新列已加 — **已运行 2 次**：第 1 次添加 3 列成功；第 2 次前检/后检均显示三列存在，DDL `IF NOT EXISTS` 跳过，无错

## 3. 流水线字段透传

- [x] 3.1 `src/tool/term_expander.py`: ExpandResult dataclass 增 `路径类型` 字段（章节级，str），ExpansionItem 增 `路径类型覆盖`(Optional[str]) + `路径覆盖理由`(str)；解析 Stage 1 JSON 时填充
- [x] 3.2 `src/tool/guide_processor.py`: 在 `_fill_treatment_item` 把 `路径类型` 写到展开项目对象，措施级写 `路径类型覆盖`；保证 result_*.json 的"治疗章节"对象有 `路径类型`/`路径归属理由`，"治疗措施"对象有 `路径类型覆盖`/`路径覆盖理由`
- [x] 3.3 `src/tool/run_full_pipeline.py`: 镜像 3.2 的修改，确保 "复用 Stage 1 重跑" 路径也能透传字段
- [x] 3.4 **替代验证**：本机无 Baichuan API key 与 sglang，无法跑完整 Stage 1.5→4.5。改用 mock-test 验证 expand_term/expand_batch/to_dict/integrate_results 的 path_type 透传链路 — 4 个 Stage 1.5 透传断言 + 3 个 Stage 3 integration 断言全部通过；并通过实跑 Stage 1（DeepSeek V3）验证 stage1_semantic_parse_record.json 含完整 章节级 路径类型 + 措施级 路径类型覆盖 字段。完整 4 阶段跑 + result_*.json 检查待开发者环境配齐后实跑

## 4. mapping_icd9 索引与 rebuild 聚合

- [x] 4.1 `src/api/services/insurance_service.py`: 新增 `_surgical_proc_codes_index()` 函数，`@functools.lru_cache(maxsize=1)` 装饰，读 `src/base_db/mapping_icd9.csv`，返回 `set[str]` 项目码集合；文件缺失时 logger.warning 并返回空 set
- [x] 4.2 `_extract_coded_items()`: 在 best dict 合并循环里新增 `path_type` 聚合逻辑（OR 优先级: 手术操作 > 非手术操作 > 通用诊断），记录 `path_type_source` 为 "chapter" | "override" | "aggregation" | "legacy"
- [x] 4.3 `rebuild_insurance_hierarchy()`: 调用 `_surgical_proc_codes_index()`, 对每个 record 设置 `is_surgical_body = (path_type == "手术操作") and (core_code in index)`
- [x] 4.4 修改 INSERT 语句加入新三列 `path_type / is_surgical_body / path_type_source`
- [x] 4.5 `get_insurance_hierarchy()` SQL SELECT 加 3 列，返回 dict 加 `path_type` / `is_surgical_body` / `path_type_source` 字段
- [x] 4.6 `export_csv()`: CSV 表头加"路径类型"、"手术本体"(✓/空)、"路径来源"三列，数据行填上对应值

## 5. compat_service 老数据兼容

- [x] 5.1 `src/api/services/compat_service.py`: 在 v3→v4 自由章节转换函数中，按章节名识别老格式映射: `术前治疗/术中治疗/术后治疗 → 手术操作`, `非手术治疗 → 非手术操作`
- [x] 5.2 注入时同步设置 `路径归属理由="(legacy) 围手术期治疗方案术前章节"` 等可识别字符串
- [x] 5.3 老指南的 graph_data 不写回，但 `rebuild_insurance_hierarchy` 调用 `_extract_coded_items` 时会读到注入后的字段，落库时 `path_type_source="legacy"` 或与新规则合并为 "aggregation"（`_legacy_path_type` 标记由 `_extract_coded_items` 识别后写 source="legacy"，多章节聚合时若纯 legacy 仍保留 legacy 来源）

## 6. 后端 API: source_text 端点

- [x] 6.1 在 `src/api/services/` 新建 `source_text_service.py`，提供 `load_source_text(disease_name: str) -> dict | None` 函数: 通过 guide_graphs 查 guide_name → 优先读 `pdf_result/{guide_name}/parsed_full.json` → 兜底读 `pdf_result/{guide_name}/text.txt`
- [x] 6.2 `src/api/routers/guides.py` 增加 `GET /guide/{disease}/source_text` 路由（或新建 `source_text.py` 路由，挂在 main.py 上），无鉴权（与 graph load 一致）
- [x] 6.3 路由返回格式: `{"text_content": str, "file_name": str|None, "total_pages": int|None, "has_tables": bool}`，404 时返回 `{"detail": "原文未提取，请先运行流水线"}`
- [x] 6.4 手动测试 `curl localhost:8889/api/guide/{disease}/source_text` 验证返回结构 — **已通过 3 个场景**：(1) `甲状腺癌无icd映射版`（DB guide_name=甲状腺癌，有 parsed_full.json）→ 200 OK 返回 text_content 32052 字符 + file_name=`甲状腺癌.pdf` + total_pages=65 + has_tables=true；(2) `中国2型糖尿病诊疗标准`（text.txt 与 parsed_full.json text_content 均为 0 字节）→ 404 + `{"detail":"原文未提取，请先运行流水线"}`；(3) `不存在abc`（DB 查不到）→ 404 + `{"detail":"指南不存在"}`。**实施改进**：service 端额外加入 text_content 为空时回退到 text.txt 的兜底逻辑

## 7. 前端 — 医保表新列与筛选

- [x] 7.1 `src/web/index.html` 的 `loadInsuranceTable()` 函数: 表头新增 `<th>路径类型</th>`（紧跟"目录类型"之后），表体每行新增 td 显示 `r.path_type`，is_surgical_body=true 时在文本前加 `<span class="surgical-body-star">★ </span>`
- [x] 7.2 在 #insTableContainer 上方加筛选下拉 `<select id="insPathFilter">`，选项 {全部, 手术操作, 非手术操作, 通用诊断}，change 时仅 hide/show tr 不重渲染（同时更新 `insCount` 显示已筛选数）
- [x] 7.3 添加 CSS: `.surgical-body-star` 加金色高亮和粗体；新列宽度合理（约 90px）
- [x] 7.4 CSV 导出按钮: 后端已带新列，无需前端改动；待 Excel 实测验证新列
- [x] 7.5 path_type_source="legacy" 时在路径类型单元格右侧加一个小图标 "L" + 悬浮 tooltip "数据来自老格式自动注入"

## 8. 前端 — "指南原文" Tab + Ctrl+F 搜索

- [x] 8.1 在 view-tab 容器新增第四个按钮 `<button class="view-tab" data-view="source">指南原文</button>`
- [x] 8.2 新增 `<div id="source-view">` 容器，含工具栏 `<div class="source-toolbar">` (搜索框 + 上/下箭头 + 匹配计数) + 主体 `<pre id="source-text">`
- [x] 8.3 在 view 切换逻辑中加入 source 分支: 首次切换时 fetch `/api/guide/${disease}/source_text`，渲染 text_content 到 #source-text（先 escapeHtml），加载中显示占位
- [x] 8.4 实现 `highlightSourceMatches(query)`: query 为空时清除所有 `<mark>`，否则用 `RegExp(escapeRegExp(query), 'gi')` 全文 replace 后挂 innerHTML；第一个 `<mark>` 加 `.active` 类并 scrollIntoView
- [x] 8.5 实现 Enter / Shift+Enter 在 .active mark 前后跳转 + scrollIntoView({behavior:'smooth', block:'center'})
- [x] 8.6 实现匹配计数显示 "{当前}/{总数}"（DOM count `<mark>` 个数）
- [x] 8.7 Esc 键清空搜索框并清除高亮
- [x] 8.8 全局 keydown listener: 当 currentView==='source' 时拦截 Ctrl+F (Mac: Cmd+F)，preventDefault 并 focus #sourceSearchInput
- [x] 8.9 加 200ms input debounce 避免单字符按键全文重渲染卡顿
- [x] 8.10 加 CSS: `mark { background: yellow; }`, `mark.active { background: orange; outline: 2px solid red; }`，`#source-text { font-family: monospace; white-space: pre-wrap; word-break: break-word; padding: 12px; }`

## 9. 文档与版本号

- [x] 9.1 更新 `CLAUDE.md` (GdParse 子项目) 中"核心流水线"章节: 在 Stage 1 节点旁注明新增 `路径类型` 字段；前端 SPA 提到第四 tab
- [x] 9.2 更新仓库根 `CLAUDE.md` GdParse 行: 版本号 v3.9 → v3.10，描述追加"路径分类 + 指南原文 Tab"
- [x] 9.3 更新 `docs/integration/api_reference.md`: 加入 `/api/guide/{disease}/source_text` 端点说明；`/api/insurance/{disease}` 字段表加 `path_type/is_surgical_body/path_type_source` 三行（GdParse 此前无 docs/integration 目录，本次新建完整 5 文件清单）
- [x] 9.4 更新 `docs/integration/api_reference_advanced.md`: 加入 mapping_icd9 与 path_type 聚合规则的开发者说明
- [x] 9.5 更新 `docs/integration/CHANGELOG.md`: 加 v3.10 条目，标 **BREAKING** 如果有破坏（本次新增字段不破坏，为非 breaking minor 升级，已在 CHANGELOG 注明）
- [x] 9.6 更新 `docs/integration/INDEX.md`、`docs/integration/quickstart.md`（新建文件，含 v3.10 curl 示例）
- [x] 9.7 在 `MEMORY.md` 增加"路径分类与原文 tab"条目说明本次架构变更（v3.10 章节）

## 10. 端到端验证与上线

- [x] 10.1 本地全量回归（部分）: uvicorn 已启动并通过 /api/graph/list 健康检查；Stage 1 prompt 通过 DeepSeek V3 对 3 个指南实跑通过（详 1.2/1.3）。完整流水线（Stage 1.5→4.5）需 Baichuan + BGE/Reranker + sglang，本机未配齐，剩余部分待开发者实跑
- [x] 10.2 验证医保表新列正确填充 + CSV 导出新列：通过 `/api/insurance/{disease}/export` curl 抓取的 CSV 表头确认 17 列含 路径类型/手术本体/路径来源 三新列；52 行全部正确填 路径来源="老格式注入"（legacy），UTF-8 BOM 完整。HTML 侧 grep 验证 `insPathFilter` select 下拉 + applyInsPathFilter 函数 + ★ surgical-body-star CSS + L legacy-marker CSS 全部存在。浏览器交互翻页/筛选/Excel 打开待人工
- [x] 10.3 验证指南原文 tab DOM/JS 钩子完整：grep 验证 `data-view="source"` view-tab + `id="source-view"`/`source-text`/`sourceSearchInput`/`sourceSearchCount` 容器 + ensureSourceText/highlightSourceMatches/_jumpSourceMatch 函数 + `currentView === "source"` Ctrl+F 拦截条件 全部各 1 处存在。API 层 `/source_text` curl 三场景全过。浏览器侧 Ctrl+F/Enter/Esc 实际按键交互待人工
- [x] 10.4 老指南兼容验证: 不重跑流水线对 `甲状腺癌无icd映射版` (v2/v3 legacy 结构) 触发 rebuild → SQL Server 写入 52 行（48 手术操作 + 4 非手术操作），全部 source=legacy，证明 compat_service.py 注入 + insurance_service `_extract_coded_items` 识别 `_legacy_path_type` 标记两端正常衔接。**修复发现**：rebuild 端点之前未调用 `normalize_graph_data`，导致老指南 rebuild 始终返回 0 行 — 已修复 `api/routers/insurance.py:41-54`，加入 normalize 调用，老 v2/v3 数据现可正确 rebuild
- [x] 10.5 生产环境部署文件已完成（重启待用户手动）：(1) DB schema 早前 session 已在 prod (192.168.31.142) 完成 3 列迁移（dev/prod 共享同一 SQL Server 实例）；(2) deploy_to_prod.py 通过 SSH key auth 上传 30 个文件到 /opt/gdparse，含 base_db/mapping_icd9.csv (286KB) + api/services/source_text_service.py + api/routers/guides.py + scripts/migrate_add_path_type.py；(3) prod 文件级验证: stage1 prompt "路径分类要求" x21 匹配、insurance_service _surgical_proc_codes_index x2、compat_service _legacy_path_type x3、insurance router normalize_graph_data x2、index.html insPathFilter x5 + data-view=source x1 — 全部 v3.10 标记齐全；(4) 服务重启由用户自行执行: `sudo systemctl restart gdparse`
- [x] 10.6 生产端到端验证全过：(a) `sudo systemctl restart gdparse` 用户手动完成（ssh -t 输入 sudo 密码）；(b) 老指南 `甲状腺癌无icd映射版` rebuild → `{"status":"ok","count":52}`，查询返回 rows=52 with_path=52 legacy=52，与本地完全一致，证明 compat 注入 + rebuild OR 聚合两端在 prod 正常衔接；(c) source_text 端点对有 PDF 提取的指南 `甲状腺癌诊疗指南` 返回 200 + text_content 32050 字符 + file_name=`[PDF]_甲状腺癌诊疗指南_1.pdf` + total_pages=65 + has_tables=true；对无 PDF 提取的指南返回 404 + `{"detail":"原文未提取，请先运行流水线"}`。v3.10 已全量上线
