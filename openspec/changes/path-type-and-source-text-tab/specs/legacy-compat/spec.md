## ADDED Requirements

### Requirement: 老格式自由章节转换时注入路径类型
`compat_service.py` 在执行 v3→v4 自由章节转换流程时 SHALL 同步为每个章节注入 `路径类型` 字段，并标记 `path_type_source="legacy"`。

#### Scenario: 围手术期方案三节点
- **WHEN** 老格式 graph_data 含 `围手术期治疗方案.{术前治疗, 术中治疗, 术后治疗}`
- **THEN** 转换后的"治疗章节"数组中，三个章节均被设置为 `路径类型="手术操作"`，`路径归属理由="(legacy) 围手术期治疗方案术前/术中/术后章节"`

#### Scenario: 非手术治疗方案
- **WHEN** 老格式 graph_data 含 `非手术治疗方案`
- **THEN** 转换后的章节被设置为 `路径类型="非手术操作"`，`路径归属理由="(legacy) 非手术治疗方案章节"`

#### Scenario: 治疗措施无覆盖
- **WHEN** 老格式转换时
- **THEN** 所有治疗措施 `路径类型覆盖=null`，`路径覆盖理由=""`（沿用章节标签即可）

### Requirement: legacy 注入与 rebuild 来源标记区分
`path_type_source` 字段 SHALL 区分四种来源: "chapter"（章节级直接打标）, "override"（措施级覆盖）, "aggregation"（跨章节 OR 聚合）, "legacy"（compat 注入）。

#### Scenario: legacy 来源在 rebuild 时保留
- **WHEN** 老指南通过 compat 注入路径类型后触发 rebuild_insurance_hierarchy
- **THEN** 若该核心码只在 legacy 章节出现 path_type_source 为 "legacy"，若与新章节合并则改为 "aggregation"

#### Scenario: 前端可可视化区分 legacy 数据
- **WHEN** 前端渲染医保表
- **THEN** path_type_source="legacy" 的行可以选择性显示一个图标（如 "L"）提示数据来自老格式自动注入，可触发"刷新重建"重新走流水线
