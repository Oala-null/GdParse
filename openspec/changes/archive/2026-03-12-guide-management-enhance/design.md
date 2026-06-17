## Context

GdParse v3.2 首页指南卡片存在三个管理问题：
1. **0 节点 bug**：`_count_nodes()` 对所有指南返回 0，按复杂度排序无效
2. **无重命名功能**：`disease_name` 一旦确定无法修改，但实际场景中用户经常需要修正名称
3. **删除权限过严**：仅 admin 可见删除按钮，editor 无法管理自己导入的指南

`disease_name` 是贯穿整个系统的主键，涉及 SQL Server（2 表）、文件系统（3 个目录）、Neo4j（Disease 节点）、前端 URL hash 共 6 个联动点。

## Goals / Non-Goals

**Goals:**
- 修复 0 节点 bug，首页卡片正确显示节点数
- 支持指南重命名，事务性更新所有联动点
- editor 角色可以删除指南（或仅限自己导入的）
- 前端交互流畅，重命名有确认步骤

**Non-Goals:**
- 不实现指南合并（两个指南合为一个）
- 不实现指南导出/导入（JSON 文件交换）
- 不修改 disease_name 在 SQL Server 中的主键设计
- 不实现指南分类/标签系统

## Decisions

### Decision 1: 0 节点 bug 修复策略 — 先诊断再修复

**选择**：分两步走。
1. 先在 `_count_nodes` 中加 `logger.debug` 诊断真实原因
2. 根据日志数据确定修复方案

**可能的修复方向**（根据诊断结果选择）：
- A. 如果 graph_data 被包了一层（如 `{"graph_data": {...}}`），则加层级展开
- B. 如果 JSON 解析异常，则修复编码/格式问题
- C. 如果数据结构确实不含治疗节点（如空指南），则返回 0 是正确行为

**理由**：
- 本地 JSON 文件的键名（`围手术期治疗方案`、`展开项目`）与代码一致
- 但 SQL Server 中存储的 graph_data 可能与本地缓存不同
- 盲改键名会引入新 bug

### Decision 2: 重命名 API 设计 — 单一事务端点

**选择**：新增 `POST /api/graph/rename`，接收 `{old_name, new_name}`，在一个数据库事务中完成所有更新。

```
请求: POST /api/graph/rename
Body: { "old_name": "甲状腺癌", "new_name": "甲状腺恶性肿瘤" }
鉴权: admin 或 editor

事务步骤（按顺序，任一失败则全量回滚）:
1. 检查 new_name 不与现有 disease_name 冲突
2. UPDATE guide_graphs SET disease_name = new_name WHERE disease_name = old_name
3. UPDATE guide_edit_history SET disease_name = new_name WHERE disease_name = old_name
4. 重命名 web/data/{old}.json → web/data/{new}.json
5. 重命名 result/{old}/ → result/{new}/
6. 重命名 pdf_result/{old}/ → pdf_result/{new}/ (如果存在)
7. 重命名 result/{new}/result_{old}.json → result_{new}.json (如果存在)
```

**替代方案 A**：在前端做"软重命名"（显示别名，不改底层 key）。
- 否决理由：增加了显示名/内部名的映射复杂度，且后续搜索、URL 都要处理两套名字

**替代方案 B**：删除旧的 → 新建。
- 否决理由：丢失编辑历史和版本号，且 Neo4j 数据也要重新同步

### Decision 3: 文件系统重命名的容错策略

**选择**：文件系统操作（步骤 4-7）失败时不回滚数据库，而是 logger.warning 并在响应中标注 `"warnings": [...]`。

**理由**：
- 数据库是核心数据源，文件系统是缓存/派生数据
- Windows 上 `os.rename()` 可能因文件锁失败（如其他进程正在读取）
- 缓存文件丢失后会通过 fallback 机制自动重建
- 如果为文件操作回滚数据库，复杂度急剧上升

### Decision 4: 删除权限 — editor+admin 均可删除

**选择**：将删除权限从 `admin-only` 扩展为 `editor` 和 `admin` 均可删除。

**替代方案**：仅允许删除自己导入的指南。
- 否决理由：目前 guide_graphs 表没有 `created_by` 字段，改表成本高；且团队规模小，editor 互删风险低

**理由**：
- 当前只有 admin/editor 两个角色
- editor 需要管理自己导入的指南，不必每次找 admin
- 删除前有 confirm 确认弹窗，误删风险已控

### Decision 5: 前端重命名交互

**选择**：卡片标题旁显示编辑图标（铅笔 icon），点击后原地变为输入框，Enter 确认 / Esc 取消。

**替代方案**：弹出模态对话框输入新名称。
- 否决理由：交互步骤多，原地编辑更直觉

### Decision 6: Neo4j 同步策略

**选择**：重命名时**不自动同步 Neo4j**。前端提供"同步到 Neo4j"按钮，用户按需手动触发。

**理由**：
- 并非所有部署环境都有 Neo4j
- Neo4j 操作耗时长且可能失败
- 重命名后手动同步即可，不影响核心功能

## Risks / Trade-offs

| 风险 | 严重性 | 缓解措施 |
|------|--------|---------|
| 重命名时 SQL Server 事务失败 | 高 | 标准 ROLLBACK，前端显示错误 |
| Windows 文件锁导致目录重命名失败 | 中 | 容错处理 + warnings 返回；缓存文件可自动重建 |
| new_name 与 existing disease_name 冲突 | 中 | API 先 SELECT 检查，冲突返回 409 |
| 重命名后前端 URL hash 失效 | 低 | 前端 hashchange 时如果找不到 disease → 跳回首页 |
| 并发：用户 A 重命名的同时用户 B 在编辑 | 中 | 重命名前检查乐观锁版本，冲突时拒绝重命名 |
| 0 节点 bug 根因无法复现 | 低 | 日志诊断 + 本地模拟测试覆盖多种数据格式 |

## Open Questions

1. **result 目录内的 `result_{disease}.json` 文件名是否需要重命名？** — 当前设计选择重命名（步骤 7），但如果文件数量多可能耗时。是否改为延迟重命名（下次 pipeline 跑时自然覆盖）？
2. **是否需要"重命名历史"？** — 即记录 old_name → new_name 的映射，方便旧 URL 重定向。当前设计不包含此功能。
