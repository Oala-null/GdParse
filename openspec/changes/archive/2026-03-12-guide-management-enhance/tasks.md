## 1. 0 节点 Bug 诊断与修复

- [x] 1.1 在 `graph_db_service.py` 的 `_count_nodes()` 异常分支添加 `logger.debug` 日志（异常类型 + graph_data 前 200 字符）
- [x] 1.2 **测试 agent**: 启动后端，访问 `/api/graph/list`，捕获 debug 日志判断 0 节点根因（键名不匹配 / JSON 解析失败 / 数据被包装层）
- [x] 1.3 根据诊断结果修复 `_count_nodes()`：如果数据被包装层则添加展开逻辑，如果键名不匹配则修正
- [x] 1.4 **测试 agent**: 修复后验证 `/api/graph/list` 返回的 `node_count` 对已有指南（如甲状腺癌）大于 0
- [x] 1.5 **测试 agent**: 验证前端首页卡片正确显示非零节点数，按复杂度排序功能正常

## 2. 删除权限扩展

- [x] 2.1 修改 `src/api/routers/graph.py` 的 `delete_graph` 端点：将 `user.get("role") != "admin"` 改为 `user.get("role") not in ("admin", "editor")`
- [x] 2.2 修改 `src/web/index.html`：将卡片删除按钮的可见性条件从 `isAdmin` 扩展为 `isAdmin || user.role === 'editor'`
- [x] 2.3 **测试 agent**: 用 editor 账号登录，验证删除按钮可见且功能正常；用无角色账号验证返回 403

## 3. 重命名后端 API

- [x] 3.1 在 `graph_db_service.py` 中新增 `rename_graph(old_name, new_name)` 函数，含事务性 SQL UPDATE（guide_graphs + guide_edit_history）
- [x] 3.2 在 `rename_graph()` 中添加 new_name 冲突检测（SELECT 检查后 409 返回）
- [x] 3.3 在 `rename_graph()` 中添加文件系统重命名逻辑：web/data/ 缓存 → result/ 目录 → result 内 result_*.json → pdf_result/ 目录（每步独立 try-except，失败加入 warnings 列表）
- [x] 3.4 在 `src/api/routers/graph.py` 中新增 `POST /api/graph/rename` 路由，接收 `{old_name, new_name}`，鉴权 editor+admin
- [x] 3.5 **测试 agent**: 调用 rename API 测试正常重命名（DB + 文件系统均更新）
- [x] 3.6 **测试 agent**: 测试冲突场景（new_name 已存在 → 409）
- [x] 3.7 **测试 agent**: 测试不存在场景（old_name 不存在 → 404）

## 4. 重命名前端交互

- [x] 4.1 在 `index.html` 卡片渲染中为已登录用户（editor/admin）添加编辑图标（铅笔 ✎）
- [x] 4.2 实现点击编辑图标 → h3 变为 input 输入框，聚焦并全选当前名称
- [x] 4.3 实现 Enter 确认（调用 /api/graph/rename，成功后更新 dbGuides 数组并重新渲染）和 Esc 取消
- [x] 4.4 处理名称未变时不发送请求
- [x] 4.5 处理 API 返回的 warnings（toast 显示文件系统警告）
- [x] 4.6 **测试 agent**: 在浏览器中验证完整重命名交互流程（编辑 → 确认 → 卡片更新 → URL hash 更新）

## 5. 衍生问题处理

- [x] 5.1 前端 hashchange 处理：当 URL hash 对应的 disease_name 不存在时（如重命名后的旧 URL），自动跳回首页并显示提示
- [x] 5.2 **测试 agent**: 验证访问不存在的 hash（如 `#已重命名的指南`）时正确回退首页
- [x] 5.3 **测试 agent**: 并发测试 — 模拟用户 A 重命名的同时用户 B 编辑保存，验证乐观锁机制是否防止数据丢失

## 6. 端到端验收

- [x] 6.1 **测试 agent**: 完整流程 — 创建指南 → 重命名 → 验证首页卡片更新 → 验证详情页可加载 → 验证按复杂度排序正确
- [x] 6.2 **测试 agent**: 删除流程 — editor 登录 → 删除指南 → 验证卡片消失 → 验证 DB 和文件系统清理干净
- [x] 6.3 **测试 agent**: 回归测试 — 验证甲状腺癌等已有指南的编辑/保存/加载功能未受影响
