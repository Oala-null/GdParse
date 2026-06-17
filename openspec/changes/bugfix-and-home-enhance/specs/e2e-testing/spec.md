## ADDED Requirements

### Requirement: 后端集成测试 SHALL 验证 Pipeline 端到端

测试脚本 MUST 使用真实 PDF 文件（乳腺癌诊疗指南）触发完整流水线，验证 SSE 事件流和各阶段输出。

#### Scenario: Pipeline SSE 事件流完整接收
- **WHEN** 测试脚本 POST `/api/pipeline/run` 使用乳腺癌 PDF
- **THEN** 按顺序接收到 Stage 1（或 skipped）、Stage 1.5、Stage 4、complete 事件，无 error 事件

#### Scenario: SSE 数据回传延迟测量
- **WHEN** 测试脚本发送 pipeline 请求
- **THEN** 记录从请求发出到首个 SSE 事件的延迟、各阶段间隔时间，输出到控制台

### Requirement: 后端测试 SHALL 验证 DELETE API

#### Scenario: 删除指南 API 正常响应
- **WHEN** 测试脚本以 admin token 调用 `DELETE /api/graph/delete?disease=测试指南`
- **THEN** 返回 200 状态码，后续 GET `/api/graph/load?disease=测试指南` 返回 404

### Requirement: 前端自动化测试 SHALL 覆盖核心交互

Playwright 测试脚本 MUST 覆盖登录、首页管理和右键菜单操作。

#### Scenario: 登录流程
- **WHEN** Playwright 在登录页输入 admin/admin123 并点击登录
- **THEN** 页面跳转到首页，显示指南卡片

#### Scenario: 首页搜索
- **WHEN** Playwright 在搜索框输入关键词
- **THEN** 页面仅显示匹配的指南卡片

#### Scenario: 右键菜单编辑节点
- **WHEN** Playwright 在详情页右键单击节点，点击"编辑节点"
- **THEN** 编辑弹窗打开，显示节点当前信息
