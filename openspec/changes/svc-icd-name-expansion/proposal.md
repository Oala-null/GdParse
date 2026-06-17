## Why

GdParse 流水线 Stage 2 的匹配率受限于术语体系差异：`svc_all.xlsx` 中的核心名称使用医保命名（如"机械辅助排痰"），而临床指南普遍采用 ICD-9-CM 手术操作命名（如"鼻咽导气管的置入"）。BGE 向量索引中只有医保术语，导致指南中的 ICD 用词无法被召回。

现已有映射表 `核心码映射icd.xlsx`（1,746 个唯一核心码，覆盖 svc 37.7%），可将 ICD 手术名称作为第三层展开维度注入匹配链路。数据分析确认：映射表仅覆盖 svc 编码（纯数字），与 med 编码（XA 开头）零交集，药品侧无需变更。

## What Changes

- **数据加载层**: CatalogLoader 运行时加载 `核心码映射icd.xlsx`，通过 pandas merge（LEFT JOIN on 核心码）将 ICD 编码/名称注入 svc_df，原始 Excel 不动
- **匹配层**: TreatmentMatcher 的 svc_structured 新增 `match_source: "icd"` 条目，BGE 向量索引自动包含 ICD 术语
- **输出层**: MatchResult 新增 `selected_icd_codes`、`selected_icd_names`、`match_source` 字段，Stage 3/4 输出含 ICD 信息
- **编码溯源**: Stage 4 溯源码每行附带 ICD 名称列表
- **联想搜索**: SQL Server catalog_svc 表扩展 ICD 列，搜索同时匹配 ICD 名称，返回核心码 + 映射关系
- **前端展示**: 匹配卡片显示 ICD→医保映射路径，联想搜索结果显示 ICD 命中来源，编码溯源面板显示 ICD 名称

## Capabilities

### New Capabilities
- `icd-data-merge`: 运行时加载 ICD 映射表并 merge 到 svc_df，处理一对多聚合和浮点编码清洗
- `icd-match-expansion`: svc_structured 三层展开（core + comprehensive + icd），MatchResult 携带 ICD 信息和 match_source
- `icd-display`: 前端展示 ICD→医保映射关系（匹配卡片、联想搜索、编码溯源三处）

### Modified Capabilities

（无已有 spec 需修改）

## Impact

- **数据层**: `candidate_builder.py` CatalogLoader、`catalog_service.py` load_catalog + search_catalog
- **匹配层**: `treatment_matcher.py` _load_catalogs + match_single、MatchResult/MatchCandidate dataclass
- **流水线层**: `run_full_pipeline.py` Stage 3 整合 + Stage 4 溯源
- **数据库**: SQL Server catalog_svc 表结构（新增 icd_codes/icd_names 列）+ `import_catalog_to_sql.py` 导入脚本
- **前端**: `web/index.html` 匹配卡片渲染、联想搜索组件、编码溯源面板
- **向量索引**: FAISS 索引条目增加约 3,000 条（从 ~6,000 到 ~9,000），BGE 编码时间增加数秒
- **med 链路**: 完全不受影响
