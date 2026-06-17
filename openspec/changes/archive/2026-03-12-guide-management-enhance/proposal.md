## Why

指南管理存在三个用户痛点：①所有指南卡片显示"0 节点"，按复杂度排序无意义；②已导入指南不支持重命名，disease_name 一旦确定就无法修改；③删除按钮仅 admin 可见，普通编辑者无法管理自己导入的指南。这些问题共同导致指南管理体验割裂，用户在首页无法有效浏览和组织指南。

## What Changes

- **修复 0 节点 bug**：诊断并修复 `_count_nodes()` 对所有指南返回 0 的根因（可能是 graph_data 顶层结构不匹配或 JSON 解析异常被静默吞掉）
- **新增指南重命名功能**：添加 `/api/graph/rename` 端点，事务性更新 SQL Server（guide_graphs + guide_edit_history）、本地 JSON 缓存、result 目录、pdf_result 目录共 6 个联动点；前端卡片支持双击编辑名称
- **降级删除权限**：将删除权限从 admin-only 扩展为 editor+admin 均可操作，或改为"谁导入谁可删"的所有权模型
- **前端排序修复**：0 节点修复后，按复杂度排序功能自动恢复正常

## Capabilities

### New Capabilities
- `guide-rename`: 指南重命名能力，含 API 端点、事务性多资源更新、前端交互
- `node-count-fix`: 节点计数诊断与修复，确保 `_count_nodes` 对所有数据格式正确计数

### Modified Capabilities
- `graph-persistence`: 删除操作的权限模型变更（admin-only → editor+admin）

## Impact

- **后端代码**：`graph_db_service.py`（重命名函数 + _count_nodes 修复）、`graph.py`（新增 rename 路由 + 删除权限调整）
- **数据库**：guide_graphs 和 guide_edit_history 的 disease_name 字段会被 UPDATE（重命名时）
- **文件系统**：重命名时需要 `os.rename()` result/ 和 pdf_result/ 目录及其中的 result_*.json 文件
- **Neo4j**：重命名时需要删除旧 Disease 子图并重新同步（如果已同步）
- **前端**：卡片渲染新增重命名交互、删除按钮对 editor 可见、URL hash 路由需处理旧名重定向
- **衍生风险**：
  - 重命名涉及 6 个联动点，任一失败需回滚
  - Windows 下 `os.rename()` 可能因文件锁失败
  - 重命名后用户书签和共享 URL 失效
  - 并发编辑+重命名可能产生竞态条件
