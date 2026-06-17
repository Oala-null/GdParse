## 1. 流水线容错修复

- [x] 1.1 在 `term_expander.py` 的 `_call_m3plus()` 方法中添加 3 次指数退避重试（1s/2s/4s），仅对超时和网络错误重试，HTTP 4xx 不重试
- [x] 1.2 在 `guide_processor.py` / `run_full_pipeline.py` 的 Stage 2 匹配后添加动态置信度门限逻辑：`max(类别基线, 批次中位分 × 0.6)`，低于门限的标记 `matched: false`
- [x] 1.3 定义类别基线常量（手术55/检查45/药品60/支持40/默认50），放在 `treatment_matcher.py` 中
- [x] 1.4 用甲状腺癌测试数据跑一遍完整流水线验证修复生效（`python tool/run_full_pipeline.py --guide 甲状腺癌 --disease 甲状腺恶性肿瘤`）

## 2. FastAPI 后端骨架

- [x] 2.1 创建 `src/api/` 目录结构：`main.py`（FastAPI app）、`routers/`（路由模块）、`services/`（业务逻辑）
- [x] 2.2 实现 `main.py`：创建 FastAPI 实例，挂载静态文件（`src/web/`），注册路由，CORS 配置
- [x] 2.3 实现 `GET /api/catalog/all`：加载 svc_all + med_all 精简数据（编码+名称），返回 JSON
- [x] 2.4 实现 `GET /api/guides`：扫描 `src/pdf_source/` 和 `src/result/` 返回指南列表和解析状态
- [x] 2.5 验证 `uvicorn src.api.main:app --port 8889` 能启动，`/docs` 和 `/` 均可访问

## 3. 指南导入功能

- [x] 3.1 实现 `POST /api/upload`：接收 multipart PDF 文件，保存到 `src/pdf_source/`
- [x] 3.2 实现 `GET /api/search`：调用搜索引擎 API，返回 PDF 搜索结果列表（标题、URL、摘要、来源）
- [x] 3.3 实现 `POST /api/download`：根据 URL 下载 PDF 到 `src/pdf_source/`
- [x] 3.4 实现 `POST /api/pipeline/run`：后台执行全流水线（Stage1→1.5→2→4），通过 SSE 推送各阶段进度
- [x] 3.5 前端导入面板：搜索框 + 搜索结果卡片列表 + 拖拽上传区 + 已导入指南列表

## 4. Cytoscape.js 可编辑图谱

- [x] 4.1 替换前端 Mermaid.js 为 Cytoscape.js + dagre 布局插件（CDN 引入）
- [x] 4.2 实现 JSON→Cytoscape 数据转换：将现有 result JSON 转为 Cytoscape nodes/edges 格式
- [x] 4.3 实现置信度着色：≥80绿 / 50-79黄 / <50红 / 未匹配灰色虚线
- [x] 4.4 实现右键菜单：添加子节点、编辑节点、删除节点（含级联删除确认）
- [x] 4.5 实现节点添加表单：弹窗表单，根据节点层级显示不同字段（治疗项 vs 展开项）
- [x] 4.6 实现节点编辑表单：双击节点弹出编辑弹窗，修改后即时更新图谱
- [x] 4.7 实现 UndoManager（命令模式）：支持 add/remove/update 操作的 do/undo，50步历史栈
- [x] 4.8 绑定 Ctrl+Z / Ctrl+Y 快捷键到 UndoManager
- [x] 4.9 实现图谱缩放、平移、快捷键（0=适应画布）、节点拖拽

## 5. 编码联想推荐

- [x] 5.1 前端启动时异步加载 `/api/catalog/all`，存入内存
- [x] 5.2 实现前端 Trie 前缀树，用于编码前缀即时搜索（<50ms）
- [x] 5.3 实现中文名模糊搜索（substring match），结果按匹配度排序
- [x] 5.4 在节点添加/编辑表单中集成联想下拉列表，选择后自动填充编码和名称

## 6. Neo4j 同步

- [x] 6.1 创建 `src/api/services/neo4j_service.py`：Neo4j 连接管理、图谱写入、子图清除
- [x] 6.2 实现图谱→Cypher 转换：Disease→Phase→Treatment→InsuranceItem→CatalogEntry 全层级写入
- [x] 6.3 实现 `POST /api/neo4j/sync` 路由：接收图谱 JSON，调用 neo4j_service 写入
- [x] 6.4 实现 `POST /api/graph/save` 路由：保存编辑后的图谱 JSON 到本地文件
- [x] 6.5 前端"同步到 Neo4j"按钮 + "保存"按钮，显示同步结果（节点数/边数）
- [x] 6.6 验证端到端：编辑图谱 → 保存 → 同步 Neo4j → 在 Neo4j Browser 中查看数据

## 7. 集成测试

- [x] 7.1 全流程冒烟测试：启动 API → 上传甲状腺癌 PDF → 跑流水线 → 查看图谱 → 编辑节点 → 保存 → 同步 Neo4j
- [x] 7.2 更新 MEMORY.md 和项目文档，记录新增的 API 端口、Neo4j 配置、启动命令
