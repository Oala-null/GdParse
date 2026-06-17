## MODIFIED Requirements

### Requirement: 图谱持久化服务支持删除操作

图谱持久化服务 MUST 支持按疾病名称删除指南数据，包括主记录、编辑历史和本地 JSON 缓存文件。

#### Scenario: 删除已存在的指南
- **WHEN** 调用 `delete_graph("甲状腺恶性肿瘤")`
- **THEN** SQL Server 的 `guide_graphs` 表中对应记录被删除，`guide_edit_history` 中对应历史被删除，本地 `web/data/甲状腺恶性肿瘤.json` 文件被删除，返回 `{"status": "ok"}`

#### Scenario: 删除不存在的指南
- **WHEN** 调用 `delete_graph("不存在的指南")`
- **THEN** 返回 `{"status": "not_found"}`

### Requirement: 指南列表 SHALL 返回节点数量

`list_guides()` MUST 在返回结果中包含每个指南的节点数量（`node_count`），用于前端复杂度排序。

#### Scenario: 列表包含节点数量
- **WHEN** 调用 `GET /api/graph/list`
- **THEN** 返回的每个指南对象包含 `node_count` 字段，值为 graph_data 中的节点数量

#### Scenario: graph_data 格式异常时的降级
- **WHEN** 某指南的 graph_data 无法解析节点数量
- **THEN** 该指南的 `node_count` 返回 0
