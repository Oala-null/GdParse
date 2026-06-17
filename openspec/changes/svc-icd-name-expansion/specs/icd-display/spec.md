## ADDED Requirements

### Requirement: Stage 3 输出包含 ICD 信息
Stage 3 整合结果 JSON 中每个匹配项 SHALL 包含 `ICD编码列表` 和 `ICD名称列表` 字段，以及 `匹配来源` 字段。

#### Scenario: Stage 3 JSON 输出
- **WHEN** Stage 3 整合一个匹配成功的诊疗项
- **THEN** 输出 JSON 包含 `"ICD编码列表": ["96.0100"]`、`"ICD名称列表": ["鼻咽导气管的置入"]`、`"匹配来源": "icd"`

### Requirement: Stage 4 编码溯源附带 ICD 名称
Stage 4 编码溯源的"附近编码"列表中每个编码 SHALL 包含 `ICD映射` 字段，列出该编码对应的所有 ICD 编码+名称。

#### Scenario: 溯源码显示 ICD 名称
- **WHEN** Stage 4 为核心码 `230101015` 提取同前缀附近编码
- **THEN** 每个附近编码条目包含 `"ICD映射": ["06.3100 甲状腺叶切除术"]`（无映射时为空列表）

### Requirement: 前端匹配卡片显示 ICD 映射路径
前端匹配结果卡片中 SHALL 展示匹配来源信息。当 `match_source` 为 `"icd"` 时，MUST 显示 ICD→医保的映射路径块，帮助专家理解逻辑跳跃。

#### Scenario: ICD 匹配路径展示
- **WHEN** 匹配结果的 `match_source` 为 `"icd"`
- **THEN** 卡片中显示映射路径块，包含 ICD 编码/名称和对应的医保核心码/核心名称

#### Scenario: 核心名称直接匹配
- **WHEN** 匹配结果的 `match_source` 为 `"core"`
- **THEN** 卡片中不显示映射路径块（或标记为"直接匹配"）

### Requirement: 联想搜索支持 ICD 名称
`/api/catalog/search` 接口 SHALL 同时搜索核心名称和 ICD 名称。当通过 ICD 名称命中时，返回结果 MUST 包含映射关系信息。

#### Scenario: 搜索 ICD 术语命中
- **WHEN** 用户搜索"甲状腺叶切除"
- **THEN** 返回核心码 `230101015`（核心名称"甲状腺切除术"），并携带 `icd_match: "06.3100 甲状腺叶切除术"` 标记命中来源

#### Scenario: 搜索核心名称命中
- **WHEN** 用户搜索"甲状腺切除术"
- **THEN** 返回核心码 `230101015`，`icd_match` 字段为空（通过核心名称直接命中）

### Requirement: 联想搜索前端显示映射关系
联想搜索下拉列表中，当结果通过 ICD 名称命中时，SHALL 在核心码/核心名称下方以小字显示 ICD 映射来源。

#### Scenario: ICD 命中显示映射
- **WHEN** 联想搜索结果中某项通过 ICD 名称命中
- **THEN** 显示格式为：主行 `{核心码} {核心名称}`，次行 `ICD映射: {proc_code} {proc_name}`

### Requirement: 编码溯源面板显示 ICD 名称
前端编码溯源面板中，每行附近编码 SHALL 显示其对应的 ICD 名称列表（如有）。

#### Scenario: 溯源面板 ICD 展示
- **WHEN** 编码溯源面板渲染附近编码列表
- **THEN** 每行编码后附带 ICD 名称（如 `230101015 甲状腺切除术 → ICD: 06.3100 甲状腺叶切除术`），无映射的行不显示 ICD 信息
