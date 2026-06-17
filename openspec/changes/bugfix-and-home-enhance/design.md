## Context

GdParse v3.1 是一个医学临床指南解析工作站，后端 FastAPI + SQL Server，前端单页 SPA（Cytoscape.js 图谱可视化）。当前存在两个阻塞性 Bug 和首页功能缺失：

1. **Pipeline 编码链路断裂**：`pipeline.py` 通过 SSE 推送中文异常消息时，在 Windows cp1252 环境下触发 charmap 编码错误，掩盖真实异常。
2. **右键菜单事件处理缺陷**：ctxNode 提前清空 + document.click 监听器堆积，导致编辑/添加/删除按钮完全失灵。
3. **首页无管理能力**：不支持搜索、排序或删除已解析指南。

## Goals / Non-Goals

**Goals:**
- 修复 Pipeline 在 Windows 上的编码兼容性，确保 SSE 正常传输中文
- 修复右键菜单三个按钮的事件处理，恢复编辑/添加/删除功能
- 首页增加搜索、排序（时间/复杂度）、删除能力
- 建立后端集成测试 + 前端 Playwright 自动化测试基础设施

**Non-Goals:**
- 不改变 Pipeline 各 Stage 的业务逻辑
- 不重构前端为组件化框架（保持单文件 SPA）
- 不添加批量操作（批量删除等）
- 不修改 SQL Server 表结构

## Decisions

### 1. Pipeline 编码修复策略

**选择**：在 `main.py` 启动时设置 `sys.stdout` 和 `sys.stderr` 为 UTF-8 编码，同时在 `pipeline.py` 的 `send_event` 中增加异常消息的安全转换。

**替代方案**：
- `ensure_ascii=True`：可行但会把中文转为 `\uXXXX`，前端 toast 显示不友好
- 仅设置环境变量 `PYTHONIOENCODING`：需要在进程外部设置，不够自包含

**理由**：双保险——进程级 UTF-8 + 函数级 safe encoding，确保任何路径都不会触发 charmap。

### 2. 右键菜单修复策略

**选择**：
- ctxNode 问题：在 handler 中先将 ctxNode 存入局部变量，再调用 closeCtxMenu()
- 监听器堆积：将 `document.addEventListener('click', closeCtxMenu)` 移到全局初始化（一次性），不在 buildCytoscapeGraph 内重复注册

**替代方案**：
- 使用事件委托替代直接绑定：改动量大，当前菜单结构简单，直接修复更高效
- 使用 `{once: true}` 或 `removeEventListener`：需要具名函数引用，当前 closeCtxMenu 已是具名函数，可行但移到全局初始化更干净

### 3. 首页搜索实现

**选择**：纯前端过滤。`showHome()` 加载全部指南卡片后，搜索框输入触发本地 DOM 过滤。

**理由**：指南数量预期 <100，无需后端分页/搜索 API。简单高效。

### 4. 首页排序实现

**选择**：前端维护 `dbGuides` 数组，按选择的排序方式重排后重新渲染卡片。
- 时间排序：使用已有的 `updated_at` 字段
- 复杂度排序：后端 `list_guides()` 返回时额外查询并附带 `node_count`（从 `graph_data` JSON 中提取）

**替代方案**：完全前端计算复杂度（加载每个指南的 graph_data 统计节点数）——太重，N+1 查询。

### 5. 删除指南 API

**选择**：`DELETE /api/graph/delete?disease=xxx`，需要 Bearer token + admin 角色验证。删除 SQL Server 记录 + 编辑历史 + 本地 JSON 缓存。

**理由**：删除是不可逆操作，限制 admin 权限可防止误操作。

### 6. 测试框架

**选择**：
- 后端：纯 Python 脚本，直接 HTTP 请求测试 API 端点，测量 SSE 延迟
- 前端：Playwright（Python 版），headless 浏览器测试交互功能

**理由**：项目无现有测试框架，轻量脚本即可覆盖关键路径，无需引入 pytest 等重型框架。

## Risks / Trade-offs

- **[复杂度排序依赖 graph_data 解析]** → 在 `list_guides()` SQL 查询中用 `JSON_QUERY` 或应用层解析提取节点数。如果 graph_data 格式不统一可能计算错误。Mitigation: 对无法解析的数据默认 node_count=0。
- **[删除操作不可逆]** → Mitigation: 前端二次确认弹窗 + 仅 admin 可执行。编辑历史也会一并删除。
- **[Playwright 安装体积大]** → Mitigation: 作为可选开发依赖，不加入 requirements.txt，测试脚本顶部检测可用性。
- **[SSE 延迟测试可能不稳定]** → Mitigation: 测试脚本只测量首个事件到达时间和各阶段间隔，设置宽松阈值（如 30s），仅做 smoke test。
