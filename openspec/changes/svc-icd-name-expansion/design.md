## Context

GdParse 的编码匹配链路当前有三层数据源：

1. **svc_all.xlsx** — 4,624 个 svc 核心码（医保诊疗项目命名）
2. **med_all.xlsx** — 9,538 个 med 核心码（药品分类命名）
3. **核心码映射icd.xlsx** — 1,746 个唯一核心码 → 3,051 行 ICD-9-CM 手术操作映射（仅 svc）

匹配链路涉及 4 个独立加载点：CatalogLoader 单例、TreatmentMatcher、catalog_service.load_catalog、catalog_service.search_catalog（SQL Server）。前三者走 Excel 内存缓存，最后一个走 SQL Server。

用户群体为医学编码专家，需要完整的匹配溯源透明度。

## Goals / Non-Goals

**Goals:**
- 将 ICD 名称注入 svc 匹配链路，提升指南术语召回率
- 所有匹配输出携带 ICD 信息 + match_source，支持专家审核
- 前端三处（匹配卡片、联想搜索、编码溯源）展示 ICD→医保映射关系
- 运行时 merge，不修改原始 Excel 文件

**Non-Goals:**
- 不改 med 链路（数据分析确认零交集）
- 不改 Stage 0/1/1.5 的逻辑（ICD 展开只影响 Stage 2/3/4）
- 不做 ICD 编码的独立搜索/查询功能（ICD 只作为召回辅助，最终输出仍是核心码）
- 不做向量缓存失效机制（FAISS 索引每次启动重建，自动包含新条目）

## Decisions

### D1: 一对多聚合策略 — 先 groupby 再 merge

**选择**: 映射表先 `groupby(core_cd).agg(list)` 聚合为 `{core_cd: [proc_code_list, proc_name_list]}`，再 LEFT JOIN 到 svc_df。svc_df 行数不变，多两个 list 列。

**备选**: 直接 LEFT JOIN 展开行数。否决原因：会让 svc_df 从 4,624 行膨胀到 ~7,000 行，破坏下游所有按行遍历的逻辑（CandidateBuilder 的目录筛选、catalog_service 的去重等）。

**备选**: 单独维护映射 dict，不 merge 进 DataFrame。否决原因：需要在每个使用点手动查询，容易遗漏。

### D2: 浮点编码清洗 — 统一在 CatalogLoader 中处理

映射表的 `core_cd` 被 pandas 读为浮点（`120100015.0`），需去掉 `.0` 后缀对齐 svc 的字符串格式。清洗逻辑集中在 CatalogLoader 的加载阶段，一处清洗，全链路受益。

### D3: svc_structured 三层展开 — 复用已有模式

TreatmentMatcher 已有 `match_source: "core"` 和 `"comprehensive"` 的展开模式。ICD 条目用 `match_source: "icd"` 作为第三层，遍历 list 列的每个 ICD 名称生成独立条目。code 字段仍为核心码（保证最终输出统一）。

### D4: MatchResult 回溯 — 通过 match_source 字段

匹配命中后，从 svc_structured 条目的 `match_source` 字段回写到 MatchResult。同时把该核心码对应的所有 ICD 编码/名称附加为列表字段，让前端能展示完整映射关系。

### D5: SQL Server 联想搜索 — catalog_svc 表加列 + 查询扩展

**选择**: 在 catalog_svc 表新增 `icd_codes` 和 `icd_names` 两个 NVARCHAR(MAX) 列（JSON 数组字符串），search_catalog 查询时 LIKE 搜索 icd_names 列。

**备选**: 新建 catalog_icd_mapping 关联表。否决原因：搜索需要 JOIN，复杂度高且当前数据量不大（~3,000 条映射）。

### D6: 前端显示策略 — ICD 作为辅助信息

匹配卡片中：ICD 信息以"匹配路径"块展示，仅当 `match_source === "icd"` 时高亮显示。联想搜索中：ICD 命中时在核心码下方小字显示映射来源。编码溯源中：每行编码附带 ICD 名称列表。

## Risks / Trade-offs

**[FAISS 索引膨胀]** → svc_structured 从 ~6,000 条增至 ~9,000 条。BGE 编码时间增加 2-3 秒，FAISS 搜索时间几乎无感（内积运算 O(n) 但 n 仍很小）。可接受。

**[极端一对多噪声]** → 1:18 映射的核心码会产生 18 个 ICD 条目。Reranker 精排可过滤噪声，且 match_source 标记让专家可识别。若未来发现问题，可加截断阈值（如最多 10 个 ICD 条目/核心码）。

**[映射表浮点精度]** → core_cd 为 9 位数字，float64 精度足够（最大安全整数 2^53），不存在精度丢失风险。

**[两条搜索链路一致性]** → Excel 内存缓存和 SQL Server 需同步包含 ICD 信息。`import_catalog_to_sql.py` 脚本也需更新，否则前端联想搜索看不到 ICD 名称。部署时需重新运行导入脚本。
