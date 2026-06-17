## Why

当前医保层级表只把指南项目按目录类型（诊疗/药品）和章节来源平铺呈现，没有区分"涉及手术"与"不涉及手术"两条临床路径。下游要建病组分组路径知识库（DRG/DIP 病种模板）必须按手术 vs 非手术拆分项目清单，但目前没有这个分类字段；同时审核人员在看医保表时无法快速回到指南原文核对，需要在文件管理器里找 PDF。两件事一起做能让 GdParse 从"项目码列表"升级为"可审核的手术路径模板雏形"。

## What Changes

- **Stage 1 prompt 增量**: 每个治疗章节新增 `路径类型` 字段（三选一: 手术操作/非手术操作/通用诊断）+ `路径归属理由`；治疗措施级新增可选 `路径类型覆盖` + `路径覆盖理由`
- **Stage 1 输出 schema**: 治疗章节[] 和 治疗措施[] 增字段，下游 Stage 1.5/2/3/4 透传不改逻辑
- **mapping_icd9.csv 接入**: 在 `rebuild_insurance_hierarchy` 时加载 csv 到内存索引，给路径类型=手术操作的项目额外打 `is_surgical_body` 标记
- **insurance_hierarchy 表 schema 加列**: `path_type` VARCHAR(20), `is_surgical_body` BIT, `path_type_source` VARCHAR(20)（chapter/override/aggregation/legacy）
- **同核心码跨章节聚合**: OR 优先级 手术操作 > 非手术操作 > 通用诊断，rebuild 时执行
- **老指南数据兼容**: `compat_service.py` v3→v4 转换时按旧固定章节自动注入路径类型（围手术期→手术操作，非手术治疗→非手术操作）
- **前端医保表新增列**: 路径类型 + 手术本体标记 ★，支持按路径类型筛选
- **前端新增"指南原文"Tab**: 详情页第四个 view-tab，渲染 `pdf_result/{guide_name}/parsed_full.json` 的 `text_content`，支持 Ctrl+F 全文搜索 + 上下匹配跳转 + 高亮
- **新增 API 端点**: `GET /api/guide/{disease}/source_text` 返回原文 + 表格 + 元数据
- **schema 迁移脚本**: `scripts/migrate_add_path_type.py`（幂等，对照 `migrate_add_match_confidence.py` 写法）

## Capabilities

### New Capabilities
- `path-type-classification`: 路径分类的完整数据流（Stage 1 prompt 输出 → 透传 → mapping_icd9 交叉 → 聚合落库 → 前端展示与筛选）
- `source-text-tab`: 指南原文 tab 的端到端展示（API 暴露原文 → 前端新 tab 渲染 → 全文 Ctrl+F 搜索高亮跳转）

### Modified Capabilities
- `pdf-extract-stage`: 不改提取逻辑，但 `parsed_full.json` 从内部中间产物升级为对外可访问资源（新增读取端点）
- `legacy-compat`: 老格式（围手术期/非手术治疗四节点）→ 新格式（自由章节）转换时需要注入 `路径类型` 字段，原有兼容流程增加一步

## Impact

**代码:**
- `src/skills/stage1_semantic_parse.txt` — Prompt 增量（路径分类规则 + 输出字段 + few-shot）
- `src/tool/guide_processor.py` / `src/tool/run_full_pipeline.py` — Stage 1 输出解析增字段；展开项目继承路径类型
- `src/api/services/insurance_service.py` — rebuild 时聚合 + mapping_icd9 命中 + 新列写入
- `src/api/services/compat_service.py` — 老→新转换注入路径类型
- `src/api/services/guide_service.py` 或新 `source_text_service.py` — 读取 parsed_full.json
- `src/api/routers/guides.py` 或新建 `source_text.py` 路由 — `GET /api/guide/{disease}/source_text`
- `src/web/index.html` — 第四个 tab + Ctrl+F 全文搜索（mark.js 或手写）；医保表新增"路径类型"列 + ★ 标记 + 筛选下拉
- `src/scripts/init_gdparse_db.py` — 建表 DDL 加列
- `src/scripts/migrate_add_path_type.py` — 新迁移脚本

**数据:**
- `insurance_hierarchy` 表加 3 列（path_type / is_surgical_body / path_type_source），生产 DB 需运行迁移
- `mapping_icd9.csv`（已存在）从 `/Users/shane/26er/GdParse/mapping_icd9.csv` 移入 `src/base_db/`，纳入部署包
- 老指南 graph_data 不重跑，依赖 compat_service 转换时注入路径类型

**外部依赖:**
- 前端 Ctrl+F 高亮可考虑 mark.js (~10KB)；也可手写避免新依赖
- DeepSeek V3 Stage 1 token 消耗增加（增字段 + few-shot），单次预估增加 ~300-500 prompt tokens

**版本:**
- v3.9 → v3.10（流水线 schema 变化 + 前端新 tab + 数据库列）
- 文档同步: README.md / docs/integration/* / CHANGELOG.md / CLAUDE.md
