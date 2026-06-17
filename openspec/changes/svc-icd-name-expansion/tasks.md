## 1. 数据加载层 — CatalogLoader ICD merge

- [x] 1.1 CatalogLoader.__init__ 中加载 `核心码映射icd.xlsx`，清洗浮点 core_cd（去 `.0`），按 `(proc_code, proc_name)` 去重后 groupby core_cd 聚合为 list
- [x] 1.2 LEFT JOIN merge 到 svc_df（on 核心码 = core_cd），无映射行填充空列表 `[]`，assert 行数不变
- [x] 1.3 映射表文件不存在时降级处理：打印警告，svc_df 加空列表列，不抛异常
- [x] 1.4 catalog_service.load_catalog() 返回的 svc_items 每条加 `icd_codes` 和 `icd_names` 字段

## 2. 匹配层 — TreatmentMatcher ICD 展开

- [x] 2.1 TreatmentMatcher._load_catalogs 中 svc_structured 循环增加第三层：遍历 icd_names 列表，为每个 ICD 名称生成 `match_source: "icd"` 条目（code 仍为核心码）
- [x] 2.2 svc_structured 条目新增 `icd_code` 字段（对应 proc_code），方便后续回溯
- [x] 2.3 MatchResult dataclass 新增 `selected_icd_codes: List[str]`、`selected_icd_names: List[str]`、`match_source: str` 字段（默认值 `[]`/`[]`/`"core"`）
- [x] 2.4 MatchCandidate dataclass 新增 `match_source: str` 字段
- [x] 2.5 match_single() 匹配逻辑中：命中条目的 match_source 回写到 MatchResult，同时从 svc_df 查出该核心码的完整 icd_codes/icd_names 填充

## 3. 流水线输出层 — Stage 3/4

- [x] 3.1 Stage 3 integrate_results() 输出 JSON 每项新增 `ICD编码列表`、`ICD名称列表`、`匹配来源` 字段
- [x] 3.2 Stage 4 add_code_tracing_to_result() 中，附近编码列表每项新增 `ICD映射` 字段（从 svc_df 的 icd_codes/icd_names 查出，格式 `["96.0100 鼻咽导气管的置入"]`）

## 4. SQL Server 联想搜索

- [x] 4.1 catalog_svc 表新增 `icd_codes NVARCHAR(MAX)` 和 `icd_names NVARCHAR(MAX)` 列（ALTER TABLE 或重建）
- [x] 4.2 `import_catalog_to_sql.py` 脚本更新：加载映射表，写入 ICD JSON 数组到新列
- [x] 4.3 `search_catalog()` 查询逻辑扩展：搜索条件增加 `OR icd_names LIKE '%keyword%'`，命中时返回 `icd_match` 标记
- [x] 4.4 返回结构每项新增 `icd_codes`、`icd_names`、`icd_match`（命中的 ICD 名称，未命中为空）字段

## 5. 前端展示

- [x] 5.1 匹配结果卡片：当 `match_source === "icd"` 时渲染映射路径块（ICD 编码/名称 → 医保核心码/核心名称）
- [x] 5.2 匹配结果卡片：所有结果展示 ICD 名称列表（折叠显示），让专家可查看完整映射
- [x] 5.3 联想搜索下拉：ICD 命中时在核心码下方小字显示 `ICD映射: {proc_code} {proc_name}`
- [x] 5.4 编码溯源面板：每行附近编码后附带 ICD 名称（无映射不显示）

## 6. 验证与部署

- [x] 6.1 本地端到端测试：启动 uvicorn，运行甲状腺指南流水线，验证 Stage 2 匹配率提升 + 输出含 ICD 字段
- [x] 6.2 前端验证：匹配卡片 / 联想搜索 / 编码溯源三处 ICD 显示正确
- [x] 6.3 SQL Server 验证：重新运行 import_catalog_to_sql.py，检查 catalog_svc 表 ICD 列数据
- [x] 6.4 编写 paramiko 部署脚本 `scripts/deploy_to_prod.py`（本地无 SSH 客户端，用 paramiko 连接 192.168.31.62）
- [x] 6.5 部署脚本 — SFTP 上传变更文件：`base_db/核心码映射icd.xlsx` + 修改过的 `.py` 文件到 `/opt/gdparse/`，保持目录结构
- [x] 6.6 部署脚本 — SSH 远程执行：`sudo systemctl restart gdparse`（密码通过 getpass 或参数传入）
- [x] 6.7 部署脚本 — SSH 远程执行：`cd /opt/gdparse/src && python scripts/import_catalog_to_sql.py`（ALTER TABLE + 重新导入 ICD 列）
- [x] 6.8 部署脚本 — SSH 远程验证：curl 检查 `http://localhost:8889/api/graph/list` 返回正常 + 日志无报错
- [ ] 6.9 人工端到端验证：浏览器访问 http://192.168.31.62:8889，运行甲状腺指南流水线，检查 ICD 字段 / 联想搜索 / 编码溯源
