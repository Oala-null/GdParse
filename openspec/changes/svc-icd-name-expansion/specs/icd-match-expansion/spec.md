## ADDED Requirements

### Requirement: svc_structured 三层展开
TreatmentMatcher._load_catalogs 中 svc_structured 列表 SHALL 为每个有 ICD 映射的核心码生成 `match_source: "icd"` 条目，每个 ICD 名称一个独立条目。条目的 `code` 字段 MUST 仍为核心码。

#### Scenario: 核心码有 2 个 ICD 映射
- **WHEN** 核心码 `120100015`（机械辅助排痰）有 ICD 映射 `["鼻咽导气管的置入", "口咽导气管置入"]`
- **THEN** svc_structured 包含该核心码的条目至少 3 个：`{source:"core", name:"机械辅助排痰"}`、`{source:"icd", name:"鼻咽导气管的置入"}`、`{source:"icd", name:"口咽导气管置入"}`

#### Scenario: 核心码无 ICD 映射
- **WHEN** 核心码 `110100001`（挂号费）无 ICD 映射
- **THEN** svc_structured 仅包含该核心码的 core 和 comprehensive 条目，无 icd 条目

### Requirement: BGE 向量索引包含 ICD 文本
BGE-small-zh 编码的文本列表 SHALL 包含所有 `match_source: "icd"` 条目的 name 字段。FAISS 索引自动覆盖 ICD 术语。

#### Scenario: 向量索引覆盖 ICD 术语
- **WHEN** TreatmentMatcher 构建 FAISS 索引
- **THEN** 索引向量数量等于 svc_structured 总长度（core + comprehensive + icd 三层之和）

### Requirement: MatchResult 携带 ICD 信息
MatchResult dataclass SHALL 新增 `selected_icd_codes: List[str]`、`selected_icd_names: List[str]`、`match_source: str` 三个字段。

#### Scenario: 通过 ICD 名称匹配命中
- **WHEN** 指南术语"鼻咽导气管的置入"通过 ICD 条目匹配到核心码 `120100015`
- **THEN** MatchResult 的 `match_source` 为 `"icd"`，`selected_icd_codes` 包含 `["96.0100","96.0200"]`，`selected_icd_names` 包含 `["鼻咽导气管的置入","口咽导气管置入"]`

#### Scenario: 通过核心名称匹配命中
- **WHEN** 指南术语"机械辅助排痰"通过核心名称条目匹配命中
- **THEN** MatchResult 的 `match_source` 为 `"core"`，`selected_icd_codes` 和 `selected_icd_names` 仍携带该核心码的全部 ICD 映射（如有）

### Requirement: MatchCandidate 携带 match_source
top_candidates 列表中的每个 MatchCandidate SHALL 携带 `match_source` 字段，标识该候选是通过 core/comprehensive/icd 哪条路径进入候选池的。

#### Scenario: 候选列表包含多种来源
- **WHEN** Top50 候选中同时存在 core 和 icd 来源的条目
- **THEN** 每个候选的 `match_source` 字段准确标识其来源
