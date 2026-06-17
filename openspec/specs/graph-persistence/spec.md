## ADDED Requirements

### Requirement: 图谱保存到 SQL Server
保存操作 SHALL 将图谱 JSON 写入 SQL Server `guide_graphs` 表，同时记录修改人和时间。

#### Scenario: 首次保存新指南
- **WHEN** 用户编辑图谱后点击保存，且该病种在数据库中无记录
- **THEN** 系统 INSERT 新记录（version=1, updated_by=当前用户），同时写入 `web/data/{disease}.json` 作为缓存

#### Scenario: 更新已有指南
- **WHEN** 用户编辑图谱后点击保存，且该病种已有记录
- **THEN** 系统 UPDATE 主记录（version+1, updated_by=当前用户, updated_at=当前时间），同时更新本地缓存

### Requirement: 编辑历史保留
每次保存 SHALL 在 `guide_edit_history` 表中插入一条版本快照，每个病种最多保留最近 3 个版本。

#### Scenario: 保存生成历史记录
- **WHEN** 用户保存图谱（无论首次还是更新）
- **THEN** 系统在 `guide_edit_history` 插入一条记录（含 graph_data 快照、version、updated_by）

#### Scenario: 历史超过3条时清理
- **WHEN** 某病种的历史记录超过 3 条
- **THEN** 系统自动删除最旧的记录，仅保留最近 3 条

### Requirement: 图谱加载优先级
加载指南数据时 SHALL 按以下优先级查找：SQL Server → result 目录 → 404。

#### Scenario: 从数据库加载已编辑指南
- **WHEN** 用户打开一个已保存到数据库的指南详情页
- **THEN** 系统从 `guide_graphs` 表读取 `graph_data` 并返回

#### Scenario: 从 result 目录加载未编辑指南
- **WHEN** 用户打开一个已解析但未编辑保存过的指南
- **THEN** 系统从 `result/{guide}/result_*.json` 读取数据并返回

#### Scenario: 指南不存在
- **WHEN** 用户请求一个不存在的指南数据
- **THEN** 系统返回 404

### Requirement: 乐观锁冲突检测
保存时 SHALL 校验版本号，防止多人同时编辑导致静默覆盖。

#### Scenario: 版本一致可保存
- **WHEN** 保存请求的 `expected_version` 等于数据库中的 `version`
- **THEN** 保存成功，version+1

#### Scenario: 版本冲突
- **WHEN** 保存请求的 `expected_version` 不等于数据库中的 `version`
- **THEN** 系统返回 409 Conflict，前端提示"该指南已被其他人修改，请刷新后重试"

### Requirement: 首页动态加载
首页指南卡片 SHALL 从 SQL Server 动态读取，展示所有已保存指南。

#### Scenario: 首页展示指南列表
- **WHEN** 用户访问首页
- **THEN** 系统查询 `guide_graphs` 表返回列表，每条包含 `disease_name, guide_name, updated_by, updated_at, version, node_count`

#### Scenario: 卡片显示修改信息
- **WHEN** 首页渲染指南卡片
- **THEN** 每张卡片显示指南名称、上次修改时间（格式：YYYY-MM-DD HH:mm）、修改人

#### Scenario: 删除按钮对 editor 可见
- **WHEN** 当前登录用户角色为 editor 或 admin
- **THEN** 卡片上显示删除按钮（×）

#### Scenario: 未登录用户无删除按钮
- **WHEN** 用户未登录
- **THEN** 卡片上不显示删除按钮

### Requirement: editor 可删除指南
`DELETE /api/graph/delete` SHALL 接受 editor 和 admin 角色的请求。

#### Scenario: editor 删除指南
- **WHEN** editor 角色用户请求删除指南
- **THEN** 系统正常执行删除流程，返回 `{"status": "ok"}`

#### Scenario: 非 editor/admin 用户删除
- **WHEN** 无角色或未知角色用户请求删除
- **THEN** 系统返回 403 Forbidden
