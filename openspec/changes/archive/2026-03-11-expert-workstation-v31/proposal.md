## Why

GdParse 指南解析工作站 v3.0 已完成核心流水线，但作为内部医学专家日常使用的工具仍有关键缺口：编辑结果无法持久化（重启丢失）、无用户身份识别（无法追踪修改人）、指南列表不可交互（导入面板点击无效）、联网搜索未接入真实 API、旧版指南 JSON 结构与 v3.0 不兼容。需要将其从"开发原型"升级为"可交付的内部专家平台"。

## What Changes

- **新增用户认证系统**: 登录页 + JWT 鉴权 + 用户/管理员角色区分
- **新增 SQL Server 持久化层**: GdParse 库（192.168.31.142,1433），保存图谱编辑结果，每病种保留最近 3 个历史版本
- **修复指南选择交互**: 导入面板列表项绑定点击事件——已解析直接跳转，未解析触发流水线
- **首页动态化**: 指南卡片从 SQL Server 动态加载，显示上次修改时间和修改人
- **接入 Tavily 联网搜索**: 替换 search.py 占位符，搜索临床指南 PDF
- **前端 + Neo4j 旧格式兼容**: 无展开项的治疗措施自动包装为虚拟展开层
- **旧指南 v3.0 重跑**: 骨质疏松症、急性胆囊炎用 v3.0 流水线重新处理

## Capabilities

### New Capabilities
- `user-auth`: 用户认证与授权——登录、JWT、角色（admin/editor）、用户管理
- `graph-persistence`: 图谱持久化——SQL Server 存储、版本历史（最近3版）、加载优先级
- `guide-navigation`: 指南选择与导航——列表点击交互、已解析/未解析分支处理
- `guide-search`: 联网指南搜索——Tavily API 集成，搜索并下载指南 PDF
- `legacy-compat`: 旧格式兼容层——v2 JSON 虚拟展开包装、Neo4j 适配

### Modified Capabilities
（无已有 spec 需修改）

## Impact

- **后端新增**: `src/api/routers/auth.py`, `src/api/services/db_service.py`, `src/api/services/auth_service.py`
- **后端修改**: `search.py`(Tavily接入), `graph.py`(SQL Server持久化), `neo4j_service.py`(旧格式兼容), `main.py`(新路由注册)
- **前端修改**: `index.html`——登录页、动态首页、指南列表点击事件、旧格式虚拟展开
- **数据库新增**: SQL Server `GdParse` 库 3 张表（users, guide_graphs, guide_edit_history）
- **依赖新增**: `pyjwt`, `passlib[bcrypt]`, `tavily-python`（Python 包）
- **流水线执行**: 骨质疏松症 + 急性胆囊炎 Stage 1.5→4 重跑
