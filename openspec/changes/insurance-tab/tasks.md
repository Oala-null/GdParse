## 1. 数据库

- [x] 1.1 在 `scripts/init_gdparse_db.py` 中添加 `insurance_hierarchy` 建表语句（含 `(disease_name, core_code)` 唯一约束）
- [x] 1.2 在本地环境执行建表成功（生产环境部署时再执行）

## 2. 后端服务层

- [x] 2.1 创建 `src/api/services/insurance_service.py`：实现 `rebuild_insurance_hierarchy(disease_name, graph_data, updated_by)` — 从图谱提取有码展开项、同核心码去重（取最高置信度）、查 CatalogLoader 补全层级列、merge 写入 SQL（保留已有 label）
- [x] 2.2 在 `insurance_service.py` 中实现 `get_insurance_hierarchy(disease_name)` — 查询 SQL 表并按层级排序返回
- [x] 2.3 在 `insurance_service.py` 中实现 `update_label(disease_name, core_code, label)` — 更新单行 label 字段
- [x] 2.4 在 `insurance_service.py` 中实现 `export_csv(disease_name)` — 生成 UTF-8 BOM 编码 CSV 字节流

## 3. 后端路由

- [x] 3.1 创建 `src/api/routers/insurance.py`：注册 4 个端点 — `GET /api/insurance/{disease_name}`、`PATCH /api/insurance/{disease_name}/{core_code}`、`POST /api/insurance/{disease_name}/rebuild`、`GET /api/insurance/{disease_name}/export`
- [x] 3.2 在 `src/api/main.py` 中注册 insurance router
- [x] 3.3 在 `src/api/routers/graph.py` 的 `save_graph()` 成功后添加调用 `rebuild_insurance_hierarchy`（失败仅 warning 不阻断）

## 4. 前端 — Tab 切换与布局

- [x] 4.1 在 `src/web/index.html` 详情页工具栏下方添加 Tab 按钮组（知识图谱 | 医保层级），CSS 样式与现有 filter-btn 风格一致
- [x] 4.2 添加医保层级视图容器 `#insurance-view`（默认 `display:none`），包含刷新按钮、导出CSV按钮、表格容器
- [x] 4.3 实现 Tab 切换逻辑：切换时隐藏/显示 `#cy` 和 `#insurance-view`

## 5. 前端 — 表格渲染与交互

- [x] 5.1 实现 `loadInsuranceTable(diseaseName)` 函数：调用 `GET /api/insurance/{disease_name}`，渲染 HTML `<table>`，按层级排序
- [x] 5.2 标签列渲染为 `<select>` 下拉框（0-核心/1-推荐/2-可选），`onchange` 调用 `PATCH` API 更新
- [x] 5.3 实现刷新按钮：调用 `POST /api/insurance/{disease_name}/rebuild` 后重新加载表格
- [x] 5.4 实现导出CSV按钮：调用 `GET /api/insurance/{disease_name}/export` 触发文件下载；无数据时按钮禁用

## 6. 集成与验证

- [x] 6.1 端到端测试：用糖尿病指南验证 — rebuild→查询→修改标签→导出CSV（本地 API 全部通过）
- [x] 6.2 验证去重逻辑：69条记录，69个唯一核心码，0重复
- [x] 6.3 验证 merge 逻辑：修改标签后重建→标签值保留（label=1 保持）
- [ ] 6.4 部署到生产环境并验证
