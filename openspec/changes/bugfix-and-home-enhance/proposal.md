## Why

GdParse v3.1 存在两个阻塞性 Bug：(1) Windows 上 PDF 解析流水线因 charmap 编码错误而 100% 失败；(2) 右键菜单的编辑/添加/删除按钮因事件处理缺陷完全失灵。同时首页缺乏指南管理能力——无法搜索、排序或删除已解析指南，影响日常使用效率。

## What Changes

### Bug 修复
- **Pipeline charmap 编码修复**：`pipeline.py` 的 SSE 输出在 Windows cp1252 环境下无法编码中文异常消息，导致二次错误掩盖真实异常。修复编码链路，确保 UTF-8 贯穿。
- **右键菜单 ctxNode 提前清空修复**：`index.html:1176-1190` 三个菜单项 handler 在调用 `closeCtxMenu()`（清空 ctxNode）后才使用 ctxNode，导致传入 null。
- **右键菜单 document.click 监听器堆积修复**：`index.html:1111` 每次 `buildCytoscapeGraph()` 调用都重复注册 `document.addEventListener('click', closeCtxMenu)`，导致监听器 N 倍堆积。

### 新功能
- **首页搜索**：添加搜索框，支持按指南名称实时过滤卡片。
- **首页排序**：支持按修改时间（默认）和复杂度（节点数）排序。
- **首页删除指南**：每张卡片添加删除按钮，带二次确认，需 admin 权限。后端新增 `DELETE /api/graph/delete` 端点。

### 测试
- 后端集成测试：使用 `乳腺癌诊疗指南.pdf` 端到端验证 Pipeline + SSE 延迟测量。
- 前端自动化测试：Playwright 测试右键菜单、搜索、排序、删除等交互功能。

## Capabilities

### New Capabilities
- `home-management`: 首页指南搜索、排序和删除功能
- `pipeline-encoding-fix`: Pipeline SSE 输出的 Windows 编码兼容修复
- `context-menu-fix`: 右键菜单事件处理 Bug 修复（ctxNode 清空 + 监听器堆积）
- `e2e-testing`: 后端集成测试 + Playwright 前端自动化测试

### Modified Capabilities
- `graph-persistence`: 新增 DELETE 端点用于删除指南数据（SQL Server + 本地缓存 + 历史记录）

## Impact

- **后端文件**：`src/api/routers/pipeline.py`、`src/api/main.py`、`src/api/routers/graph.py`、`src/api/services/graph_db_service.py`
- **前端文件**：`src/web/index.html`（showHome 函数、buildCytoscapeGraph 函数、右键菜单 handler）
- **新增文件**：后端测试脚本、Playwright 测试脚本
- **依赖**：可能需要安装 `playwright` Python 包
- **API 变更**：新增 `DELETE /api/graph/delete?disease=xxx`（需认证 + admin 权限）
- **数据库**：无 schema 变更，仅新增 DELETE 操作
