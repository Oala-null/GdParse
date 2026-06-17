## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: editor 可删除指南
`DELETE /api/graph/delete` SHALL 接受 editor 和 admin 角色的请求。

#### Scenario: editor 删除指南
- **WHEN** editor 角色用户请求删除指南
- **THEN** 系统正常执行删除流程，返回 `{"status": "ok"}`

#### Scenario: 非 editor/admin 用户删除
- **WHEN** 无角色或未知角色用户请求删除
- **THEN** 系统返回 403 Forbidden
