## ADDED Requirements

### Requirement: 节点计数正确反映图谱数据
`_count_nodes()` SHALL 对所有合法格式的 graph_data JSON 正确计算节点数量，不因数据结构变体而静默返回 0。

#### Scenario: 标准 v3.0 格式计数
- **WHEN** graph_data 包含 `围手术期治疗方案.术前治疗.治疗措施[3项，各有展开项目2/3/1项]`
- **THEN** 返回 `3 + 2 + 3 + 1 = 9`

#### Scenario: 仅有非手术治疗的指南
- **WHEN** graph_data 仅包含 `非手术治疗方案.治疗措施[2项]`，无围手术期方案
- **THEN** 返回 `2 + 各展开项目数`

#### Scenario: 空指南（无治疗措施）
- **WHEN** graph_data 存在但 `治疗措施` 数组为空
- **THEN** 返回 `0`（这是正确行为，而非 bug）

#### Scenario: graph_data 被包装层（诊断修复）
- **WHEN** SQL Server 中存储的 graph_data 顶层结构不是预期的 `{围手术期治疗方案: ...}` 而是被包了一层（如 `{graph_data: {...}}`）
- **THEN** 系统 SHALL 自动展开包装层并正确计数

### Requirement: 节点计数异常日志
`_count_nodes()` 进入异常分支时 SHALL 记录 debug 级别日志。

#### Scenario: 异常被记录
- **WHEN** `_count_nodes` 因任何原因进入 except 分支
- **THEN** 日志包含异常类型、异常消息、graph_data 前 200 字符
