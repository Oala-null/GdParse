## ADDED Requirements

### Requirement: 重命名 API 端点
系统 SHALL 提供 `POST /api/graph/rename` 端点，接受 `{old_name, new_name}` 参数，事务性更新所有关联数据。

#### Scenario: 正常重命名
- **WHEN** editor/admin 用户请求将 "甲状腺癌" 重命名为 "甲状腺恶性肿瘤"，且 "甲状腺恶性肿瘤" 不存在
- **THEN** 系统在一个数据库事务中 UPDATE guide_graphs 和 guide_edit_history 的 disease_name，重命名文件系统目录和缓存，返回 `{"status": "ok", "warnings": []}`

#### Scenario: 新名称已存在
- **WHEN** 用户请求将 "A" 重命名为 "B"，但 "B" 在 guide_graphs 中已存在
- **THEN** 系统返回 409 Conflict `{"detail": "目标名称已存在"}`

#### Scenario: 原名称不存在
- **WHEN** 用户请求重命名一个不存在的指南
- **THEN** 系统返回 404 `{"detail": "指南不存在"}`

#### Scenario: 未登录用户请求重命名
- **WHEN** 未携带有效 JWT token 的请求访问 `/api/graph/rename`
- **THEN** 系统返回 401 Unauthorized

#### Scenario: 文件系统重命名部分失败
- **WHEN** 数据库更新成功，但 `result/{old}/` 目录因文件锁无法重命名
- **THEN** 数据库更新不回滚，响应包含 `"warnings": ["result 目录重命名失败: ..."]`

### Requirement: 重命名更新文件系统
重命名操作 SHALL 同步更新以下文件系统路径（每项独立容错）：
- `web/data/{old}.json` → `web/data/{new}.json`
- `result/{old}/` → `result/{new}/`
- `result/{new}/result_{old}.json` → `result/{new}/result_{new}.json`（如果存在）
- `pdf_result/{old}/` → `pdf_result/{new}/`（如果存在）

#### Scenario: 所有文件系统路径更新成功
- **WHEN** 所有相关目录和文件均存在且无锁定
- **THEN** 所有路径按规则重命名，warnings 为空列表

#### Scenario: 部分路径不存在
- **WHEN** `pdf_result/{old}/` 不存在
- **THEN** 系统跳过该路径，不产生 warning

### Requirement: 前端重命名交互
已登录的 editor/admin 用户 SHALL 能在首页指南卡片上触发重命名操作。

#### Scenario: 编辑器触发
- **WHEN** 用户点击卡片标题旁的编辑图标
- **THEN** 标题变为可编辑输入框，显示当前名称，聚焦并全选

#### Scenario: 确认重命名
- **WHEN** 用户在输入框中输入新名称并按 Enter
- **THEN** 前端调用 `/api/graph/rename`，成功后更新卡片显示，显示 toast "重命名成功"

#### Scenario: 取消重命名
- **WHEN** 用户按 Esc 或点击输入框外部
- **THEN** 恢复原始标题，不发送 API 请求

#### Scenario: 重命名名称未变
- **WHEN** 用户按 Enter 但输入框内容与原名称相同
- **THEN** 恢复原始标题，不发送 API 请求
