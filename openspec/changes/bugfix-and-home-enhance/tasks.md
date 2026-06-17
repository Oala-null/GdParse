## 1. Pipeline 编码修复

- [x] 1.1 在 `src/api/main.py` 启动时配置 `sys.stdout` 和 `sys.stderr` 为 UTF-8 编码
- [x] 1.2 在 `src/api/routers/pipeline.py` 的 `send_event` 中增加异常消息安全转换（确保 str(e) 不触发二次编码错误）
- [ ] 1.3 手动验证：启动服务器，上传乳腺癌 PDF 触发流水线，确认 SSE 事件流正常无 charmap 错误 *(需手动)*

## 2. 右键菜单修复

- [x] 2.1 修复 `index.html:1176-1190` 三个菜单项 handler：在调用 `closeCtxMenu()` 前将 `ctxNode` 存入局部变量
- [x] 2.2 将 `index.html:1111` 的 `document.addEventListener('click', closeCtxMenu)` 移到全局初始化区域（buildCytoscapeGraph 外部），确保只注册一次
- [ ] 2.3 验证：多次路由切换和筛选切换后，右键菜单的添加/编辑/删除按钮仍正常工作 *(需手动)*

## 3. 后端 — 删除指南 API + list_guides 增强

- [x] 3.1 在 `src/api/services/graph_db_service.py` 新增 `delete_graph(disease_name)` 函数：删除 guide_graphs + guide_edit_history + 本地 JSON 缓存
- [x] 3.2 在 `src/api/routers/graph.py` 新增 `DELETE /api/graph/delete` 端点，需 admin 权限
- [x] 3.3 增强 `list_guides()` 返回 `node_count` 字段：从 graph_data JSON 中提取节点数量，异常时默认 0

## 4. 前端 — 首页搜索、排序、删除

- [x] 4.1 在 `showHome()` 中添加搜索输入框 HTML 和实时过滤逻辑（input 事件监听，按指南名称匹配）
- [x] 4.2 添加排序切换按钮（时间/复杂度），点击后重新排列卡片
- [x] 4.3 为每张卡片添加删除按钮（仅 admin 角色可见），带 `confirm()` 二次确认，调用 DELETE API 后刷新首页
- [x] 4.4 添加搜索/排序/删除相关 CSS 样式

## 5. 后端集成测试

- [x] 5.1 创建 `src/tests/test_pipeline_e2e.py`：使用 `乳腺癌诊疗指南.pdf` 测试 Pipeline SSE 完整流程 + 延迟测量
- [x] 5.2 在同一测试脚本中添加 DELETE API 测试：创建测试数据 → 删除 → 验证 404

## 6. 前端 Playwright 自动化测试

- [x] 6.1 创建 `src/tests/test_frontend_e2e.py`：Playwright 登录测试（admin/admin123）
- [x] 6.2 添加首页搜索测试：输入关键词 → 验证卡片过滤
- [x] 6.3 添加右键菜单测试：进入详情页 → 右键节点 → 点击编辑 → 验证弹窗打开
- [x] 6.4 添加删除指南测试：点击删除按钮 → 确认 → 验证卡片消失
