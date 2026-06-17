## 1. 数据库基础设施

- [x] 1.1 创建 SQL Server 建表脚本 `src/scripts/init_gdparse_db.py`（users + guide_graphs + guide_edit_history 三张表 + 索引）
- [x] 1.2 执行建表脚本，创建初始管理员账号 admin
- [x] 1.3 创建 `src/api/services/db_service.py`（SQLAlchemy Engine 单例 + get_connection 上下文管理器 + 健康检查）
- [x] 1.4 验证 SQL Server 连通性（从 GdParse 项目连接 192.168.31.142 GdParse 库）

## 2. 用户认证系统

- [x] 2.1 安装依赖：pyjwt, passlib[bcrypt]（更新 requirements.txt）
- [x] 2.2 创建 `src/api/services/auth_service.py`（bcrypt 密码哈希 + JWT 签发/验证 + 用户 CRUD）
- [x] 2.3 创建 `src/api/routers/auth.py`（POST /api/auth/login, GET /api/auth/me, POST /api/auth/users [admin only]）
- [x] 2.4 创建 `src/api/dependencies.py`（get_current_user 依赖注入，解析 Authorization header）
- [x] 2.5 在 main.py 中注册 auth 路由，非 auth 端点添加鉴权依赖
- [x] 2.6 前端添加登录页面（用户名 + 密码表单），JWT 存储到 localStorage
- [x] 2.7 前端所有 API 调用添加 Authorization: Bearer 头，401 时重定向登录页

## 3. 图谱持久化（SQL Server）

- [x] 3.1 创建 `src/api/services/graph_db_service.py`（save_graph, load_graph, list_guides, 历史版本管理）
- [x] 3.2 实现 save_graph：UPSERT guide_graphs + INSERT history + 清理>3条旧历史 + 乐观锁
- [x] 3.3 实现 load_graph：SQL Server → result 目录 → 404 三级 fallback
- [x] 3.4 实现 list_guides：返回所有已保存指南的摘要（disease_name, guide_name, updated_by, updated_at, version）
- [x] 3.5 修改 `src/api/routers/graph.py`：保存时写 SQL Server + 本地 JSON，添加 GET /api/graph/load 端点
- [x] 3.6 添加 GET /api/graph/list 端点（首页动态加载用）
- [x] 3.7 保存请求体新增 expected_version 字段，实现 409 冲突响应

## 4. 前端改造

- [x] 4.1 首页改为从 GET /api/graph/list 动态加载指南卡片，卡片显示修改时间 + 修改人
- [x] 4.2 指南详情页数据加载改为 GET /api/graph/load?disease=xxx（替换静态 JSON fetch）
- [x] 4.3 保存按钮携带当前 version，处理 409 冲突提示
- [x] 4.4 导入面板指南列表项添加点击事件：已解析→跳转详情，未解析→确认后触发流水线
- [x] 4.5 流水线执行 SSE 进度展示 + 完成后自动跳转详情页
- [x] 4.6 移除硬编码的 GUIDE_MAP 和 localGuides，改为动态数据驱动
- [x] 4.7 顶栏显示当前登录用户名 + 退出登录按钮

## 5. 联网搜索（Tavily）

- [x] 5.1 安装 tavily-python 依赖
- [x] 5.2 重写 `src/api/routers/search.py`：接入 Tavily API（search_depth=advanced, include_domains 白名单）
- [x] 5.3 从 .env 读取 TAVILY_API_KEY，异常处理（网络错误、额度耗尽）
- [x] 5.4 验证搜索功能：搜索"甲状腺癌诊疗指南"确认返回结果

## 6. 旧格式兼容层

- [x] 6.1 创建 `src/api/services/compat_service.py`（normalize_graph_data 函数：v2→v3.0 虚拟展开层包装）
- [x] 6.2 在 load_graph 返回数据前调用 normalize_graph_data 统一格式
- [x] 6.3 修改 `src/api/services/neo4j_service.py`：write_graph_to_neo4j 兼容无展开项的治疗措施
- [x] 6.4 验证骨质疏松症旧 JSON 能正确渲染图谱（前端 Cytoscape 节点层级正确）

## 7. 旧指南 v3.0 重跑

- [x] 7.1 执行骨质疏松症 v3.0 重跑：`python tool/run_full_pipeline.py --guide "原发性骨质疏松症诊疗指南（2022）" --disease "骨质疏松症"`
- [x] 7.2 执行急性胆囊炎 v3.0 重跑：`python tool/run_full_pipeline.py --guide "急性胆道系统感染的诊断和治疗指南（2021版）" --disease "急性胆囊炎"`
- [x] 7.3 验证重跑输出的 JSON 含展开项目、匹配置信度、编码溯源字段
- [x] 7.4 将重跑结果导入 SQL Server guide_graphs 表

## 8. Neo4j 同步验证

- [x] 8.1 测试 Neo4j 连通性（bolt://192.168.31.62:7687）
- [x] 8.2 同步甲状腺恶性肿瘤图谱到 Neo4j，验证节点/边数量
- [x] 8.3 同步骨质疏松症（兼容层处理后），验证图谱结构正确
- [x] 8.4 前端 Neo4j 同步按钮功能端到端测试

## 9. 端到端验证

- [x] 9.1 完整流程测试：登录 → 首页（3个指南卡片+时间+修改人）→ 点击甲状腺癌 → 编辑节点 → 保存 → 刷新确认持久化
- [x] 9.2 多用户冲突测试：用户 A 和 B 同时打开同一指南，A 先保存，B 保存时收到 409
- [x] 9.3 联网搜索测试：搜索"糖尿病指南" → 点击下载 → 出现在未解析列表
- [x] 9.4 未解析指南流水线测试：点击未解析指南 → 确认 → SSE 进度 → 完成后跳转详情
- [x] 9.5 现有 web/data/*.json 数据迁移到 SQL Server 并验证
