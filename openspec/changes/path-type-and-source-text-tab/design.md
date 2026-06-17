## Context

GdParse v3.9 已经把"指南 → 项目码"打通: Stage 1 解析章节/治疗措施 → Stage 1.5 展开 → Stage 2 BGE+Reranker 匹配核心码 → 落入 insurance_hierarchy 表。当前表里有 catalog_type/comprehensive/core 三层目录、label(必做/可做/不做)、match_confidence、source_chapter/source_treatment，但**没有"是否涉及手术"维度**。

下游目标是建病组分组路径知识库（DRG/DIP 病种模板），需要按手术 vs 非手术拆项目清单。流水数据侧已有"实际用过"的项目清单，缺的是"指南推荐"的清单 —— GdParse 就是这部分的来源。在此之上加路径分类才是有意义的丰富。

可用信号源严格限制为两个: 指南本身（已被 Stage 1 解析为结构化数据）+ `mapping_icd9.csv`（3042 行 ICD-9-CM 手术操作码↔项目码映射）。无流水共现数据。

辅助需求: 审核人员从医保表看到一个项目，要能立即跳回指南原文核对依据 —— 当前 PDF 提取后的文本只存在文件系统，未通过 API 暴露。

## Goals / Non-Goals

**Goals:**
- 在 Stage 1 解析阶段就让 LLM 给出每个章节的路径类型（手术操作/非手术操作/通用诊断），治疗措施级可覆盖
- mapping_icd9 命中给"手术操作"路径里的项目细分出"手术本体" vs "手术配套"
- 同一核心码跨章节出现时，按 OR 优先级聚合（手术操作 > 非手术操作 > 通用诊断）落入 insurance_hierarchy
- 老指南数据无需重跑 Stage 1，通过 compat_service 转换时按旧固定章节注入路径类型
- 前端医保表新增"路径类型"列 + 手术本体 ★ 标记 + 路径类型筛选下拉
- 前端新增"指南原文"Tab，渲染 PDF 提取的纯文本，支持 Ctrl+F 全文搜索 + 高亮 + 上下匹配跳转

**Non-Goals:**
- 不引入流水数据共现分析（明确约束: 仅指南 + mapping_icd9）
- 不改 Stage 0 提取逻辑（parsed_full.json 已经存在，只是没暴露）
- 不做 PDF 原始页面 viewer（只渲染纯文本; 用户拿到关键词通过 Ctrl+F 跳转就足够）
- 不做"路径类型"字段的编辑界面（用户在前端只读不可改; 错误数据通过重跑流水线修正，与 label 的可编辑流程不同）
- 不重新跑已有指南的 Stage 1（老数据走 compat 注入，避免成本与时间开销）

## Decisions

### 决策 1: 三分类而非二分类

**选择**: 路径类型 = {手术操作, 非手术操作, 通用诊断}

**理由**: 严格二分会强迫"实验室检查"这种独立章节的项目站队，但很多检查在指南里就是独立呈现的（不归属任何路径）。三分中"通用诊断"作为中性桶，让 LLM 不必硬编故事；下游真正按二分使用时（如手术路径模板），可把"通用诊断"+「手术操作」一起取用。

**备选**: 二分。被否决，因为损失指南语义信号，给下游聚合让路。

### 决策 2: 章节级打标 + 治疗措施级可覆盖

**选择**: 默认整章节标签下沉所有治疗措施，仅当不一致时单独覆盖。

**理由**: 章节标签贴近指南原文结构（章节名常含"手术"/"药物"），LLM 判定置信度最高。措施级覆盖处理少数边界（如"综合治疗"章节里混了手术和靶向药），用 nullable 字段实现"默认继承"语义。

**备选**:
- 强制每个治疗措施独立打标 — 否决，token 成本翻倍，且没必要
- 仅章节级打标无覆盖 — 否决，"综合治疗"这类混合章节无法精细化

### 决策 3: 同核心码跨章节聚合用 OR 优先级而非投票

**选择**: 任一出现路径=手术操作，最终路径=手术操作；否则按 非手术操作 > 通用诊断 优先。

**理由**: 用户明确"含义 B" —— 凡是出现在手术路径里的项目都"涉及手术"。投票或多数决会让"血常规在三个章节出现，一个手术两个内科"被误判为非手术，与业务语义相悖。

**实现**: 在 `rebuild_insurance_hierarchy` 的 `best: Dict[str, Dict]` 合并循环里，新核心码或更高优先级 path_type 时覆盖。

### 决策 4: mapping_icd9 只在 rebuild 阶段交叉，不参与 Stage 1-4 流水

**选择**: csv 加载到内存索引（lru_cache），rebuild 时对每个核心码做命中检查，命中且 path_type=手术操作 时 `is_surgical_body=true`。

**理由**:
- csv 关心的是"项目码本身是不是手术操作"，与 Stage 1 LLM 关心的"项目所在路径"是正交两层信号
- Stage 1 没必要知道 csv 内容（避免 prompt 复杂度）
- rebuild 是聚合落库的唯一入口，是放交叉逻辑的天然位置

**备选**: 在 Stage 2 匹配时同时查 csv 给候选项打分。否决，Stage 2 已经用 BGE+Reranker，再叠规则增加复杂度且未必更准。

### 决策 5: csv 文件位置 — 移入 `src/base_db/`

**选择**: 把 `/Users/shane/26er/GdParse/mapping_icd9.csv` 移到 `src/base_db/mapping_icd9.csv`，与 svc_all.xlsx / 核心码映射icd.xlsx 等基础库同居。

**理由**: 部署脚本 `deploy_to_prod.py` 已有 base_db 复制逻辑，部署到 `/opt/gdparse/src/base_db/` 直接生效，无需新增打包路径。

### 决策 6: 老指南兼容走 compat_service 而非批量回填

**选择**: 在 `compat_service.py` 的 v3→v4 自由章节转换流程里，按老固定章节自动注入路径类型:
- 围手术期治疗方案（术前/术中/术后） → 手术操作
- 非手术治疗方案 → 非手术操作

**理由**:
- 老数据 graph_data 不动，避免回填脚本和数据一致性风险
- compat 在 `load_graph()` 路径上 lazy 执行，下次保存自动持久化新格式
- `path_type_source=legacy` 标记溯源，与 rebuild 注入的 chapter/override/aggregation 区分

**备选**: 写一次性脚本批量更新所有老 graph_data。否决，老数据格式各异，逐个改容易出错，lazy 注入更稳。

### 决策 7: 指南原文 Tab — 仅暴露 text_content，不含表格/页面坐标

**选择**: 新端点 `GET /api/guide/{disease}/source_text` 返回 `{text_content, file_name, total_pages, has_tables}`，不返回 tables 详情（按需扩展）。

**理由**:
- MVP 关注 Ctrl+F 全文搜索，纯文本足够
- 表格在 `parsed_full.json` 是 list[{page, table_index, rows}]，渲染需要额外 UI 工作，留到后续迭代
- disease → guide_name 映射通过 `guide_graphs.guide_name` 列已有（v3.0 起持久化）

**备选**: 一次性返回完整 parsed_full.json。否决，前端不需要那么多字段，传输浪费。

### 决策 8: 前端 Ctrl+F 实现 — 手写不引依赖

**选择**: 用 RegExp + DOM 操作手写高亮，不引 mark.js。

**理由**:
- 现有 treeSearchInput（医保末级搜索）也是手写实现，风格一致
- 文本量约 30k 字符级别，浏览器原生处理无性能问题
- 不引依赖避免改 webpack/打包配置，前端目前是单 HTML 文件无构建链

**实现要点**:
- 监听 Ctrl+F（先 preventDefault 覆盖浏览器原生）当聚焦在"指南原文"Tab 时
- 全局高亮所有匹配项（`<mark>`），当前焦点用不同 class（`<mark class="active">`）
- Enter/Shift+Enter 在匹配列表中前后跳转 + scrollIntoView
- Esc 清除高亮

### 决策 9: 数据库迁移幂等性

**选择**: `migrate_add_path_type.py` 按 `migrate_add_match_confidence.py` 同款写法 — 检查列是否存在再 ALTER ADD。

**理由**: 生产 DB 已有数据，幂等迁移可重复执行，与现有运维流程一致。

## Risks / Trade-offs

- **[LLM 路径分类准确率] → Mitigation**: 上线前在甲状腺癌、糖尿病、脑血管病三个已有指南上跑 Stage 1，人工评估章节级分类准确率 ≥ 95% 再合并。Few-shot 包含三类典型示例 + 边界覆盖示例。
- **[Stage 1 prompt 增长导致 token 消耗增加] → Mitigation**: 实测增量约 300-500 prompt token，单次调用增加成本可忽略。Stage 1 本身只调一次。
- **[老指南 compat 注入与重跑结果不一致] → Mitigation**: `path_type_source=legacy` 标记，给前端可视化区分；用户察觉异常可手动触发重跑。
- **[mapping_icd9.csv 维护问题] → Mitigation**: csv 是离线数据快照，纳入 git，变更走 PR 流程；运行时 lru_cache 加载，不影响请求路径。
- **[Ctrl+F 与浏览器原生冲突] → Mitigation**: 仅在 source 视图聚焦或鼠标 hover 在 #source-view 上时才拦截，其他视图保持原生行为。
- **[聚合规则 OR 优先级导致"通用"项目被吞并] → Mitigation**: 这是有意为之（业务语义"宽口径"），但前端筛选下拉支持单独看"通用诊断"路径以便审核人员看到完整全集。
- **[前端 mark.js 不引入但手写复杂度] → Mitigation**: 参照现有 treeSearchInput 实现，估计 80 行 JS。

## Migration Plan

1. **数据库迁移（生产先行）**:
   - 拷贝 `migrate_add_match_confidence.py` 写新脚本，给 `insurance_hierarchy` 表 ALTER ADD 三列（path_type/is_surgical_body/path_type_source）
   - 生产先跑迁移（幂等），代码后部署
   - 新列允许 NULL，老数据先空着，rebuild 时填

2. **csv 文件入库**:
   - `mv mapping_icd9.csv src/base_db/`，更新 .gitignore（如有需要）
   - `deploy_to_prod.py` 检查 base_db 同步是否自动覆盖 → 默认自动同步无需改

3. **代码上线顺序**:
   - 后端先发: insurance_service.py + compat_service.py + guides/source_text 路由
   - 前端后发: web/index.html 改动（包含医保表新列 + 新 tab + Ctrl+F）

4. **数据回填**:
   - 老指南打开任一详情页 → 后端 lazy compat 注入 path_type → 前端切换医保 tab → 看到"路径类型"列被填充（legacy 来源）
   - 用户可触发"刷新重建"按钮强制 rebuild，新算路径

5. **回滚策略**:
   - 后端代码回滚: 新列保留无害（旧代码不读不写）
   - 前端代码回滚: 新 tab 消失，医保表新列消失，无副作用
   - csv 文件: 即使移回也可双位置兼容（添加查找路径 fallback）

## Open Questions

- ~~mapping_icd9.csv 是否要持久化到数据库表？~~ 决议: 不需要，文件加载到内存索引足够，与 catalog_loader 处理 svc_all.xlsx 一致。
- 前端"路径类型"筛选下拉默认显示哪个？建议默认"全部"，但保留 URL query param 让深链接可指向某路径。
- 是否要在 SSE 进度回调里加 path_type 统计？建议加，rebuild 完成后推送 `{stage:"insurance", surgical_n, nonsurgical_n, diagnostic_n}` 给前端做小徽章展示。
- 路径覆盖在治疗措施级生效时，是否需要在医保表展示"覆盖原因"？倾向不展示（避免列过多），但 hover 可显示 path_type_source=override 时把 路径覆盖理由 放进 tooltip。
