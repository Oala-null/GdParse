## 1. GCD 数据本地化

- [x] 1.1 拷贝 `Zadig/data/icd10_to_dip.json` → `GdParse/src/base_db/gcd/icd10_to_dip.json`
- [x] 1.2 拷贝 `Zadig/data/dip_index.json` → `GdParse/src/base_db/gcd/dip_index.json`
- [x] 1.3 拷贝 `Zadig/data/routes/` → `GdParse/src/base_db/gcd/routes/`（4,595 文件）
- [x] 1.4 拷贝 `Zadig/data/icd_dicts/icd10_dict.xlsx` → `GdParse/src/base_db/icd10_dict.xlsx`
- [x] 1.5 创建 `src/base_db/gcd/VERSION.txt` 记录拷贝日期和来源
- [x] 1.6 回测：验证文件完整性（JSON 可解析、routes 文件数 = 4595、icd10_dict 行数 = 35878）

## 2. gcd_matcher.py 核心模块

- [x] 2.1 创建 `src/tool/gcd_matcher.py`，实现 `_load_icd10_dict()` 从 icd10_dict.xlsx 构建名称→ICD 映射
- [x] 2.2 实现 `_resolve_icd10(disease_name, result_dict)` 四级 fallback 查表链
- [x] 2.3 回测 ICD 解析：验证 "甲状腺恶性肿瘤"→C73（44组）、"降结肠恶性肿瘤"→C18.6（4组）、无匹配→graceful fallback
- [x] 2.4 实现 `_load_route_codes(gcd_id)` 加载单个 route 的所有 items code 集合
- [x] 2.5 实现 `_compute_frequency(item_codes, gcd_ids)` code-to-code 批量匹配，返回 {code: {hit_count, total_groups, usage_rate}}
- [x] 2.6 实现入口函数 `enrich_gcd_usage(result_dict, disease_name) -> result_dict`，遍历所有展开项目注入 `gcd_usage` 字段
- [x] 2.7 回测核心逻辑：用甲状腺癌 result JSON 调用 `enrich_gcd_usage()`，验证 250305007→44/44(100%)、XL01EXS290→0/44(0%)、空编码→无字段

## 3. Pipeline 集成

- [x] 3.1 在 `run_full_pipeline.py` Stage 4 完成后（L399）插入 GCD 匹配调用，用 try/except 包裹
- [x] 3.2 回测 pipeline：运行 `python tool/run_full_pipeline.py --guide 甲状腺癌 --disease 甲状腺恶性肿瘤`，验证输出 JSON 包含 `gcd_usage` 字段
- [x] 3.3 回测容错：临时重命名 `icd10_to_dip.json`，验证 pipeline 正常完成且 warning 日志正确
- [x] 3.4 回测无副作用：对比新旧 result JSON，确认除 `gcd_usage` 外所有字段不变

## 4. SQL Server 持久化

- [x] 4.1 在 `scripts/init_gdparse_db.py` 的 DDL_STATEMENTS 追加 `gcd_guideline_map` 建表语句（IF NOT EXISTS）+ 4 个索引
- [x] 4.2 在 `gcd_matcher.py` 中实现 `_persist_to_db(guideline_name, disease_name, icd10, gcd_ids, item_codes, frequency_map)`，先删旧记录再批量写入
- [x] 4.3 在 `enrich_gcd_usage()` 末尾调用 `_persist_to_db()`，用 try/except 包裹
- [x] 4.4 回测建表：运行 init 脚本，Navicat 确认表和索引创建成功
- [x] 4.5 回测写入：运行完整 pipeline，Navicat 确认 gcd_guideline_map 有数据，行数 = 展开项数 × DIP 组数
- [x] 4.6 回测幂等：再次运行 pipeline，确认行数不翻倍
- [x] 4.7 回测倒查：在 Navicat 执行 `WHERE item_code = '250310001'` 和 `WHERE gcd_id = 'c73_x_06_2x00'` 查询，确认返回正确

## 5. 前端 Tooltip

- [x] 5.1 在 `src/web/index.html` 的 `addTreatments()` 中，将 `gcd_usage` 数据存入 nodeDataMap
- [x] 5.2 添加 tooltip CSS 样式（白底、边框、圆角、阴影、z-index）
- [x] 5.3 添加 Cytoscape `mouseover`/`mouseout` 事件处理，创建/销毁浮动 tooltip div
- [x] 5.4 回测前端：启动 API 服务，加载甲状腺癌指南图谱，hover 节点验证 tooltip 内容和样式
- [x] 5.5 回测边界：hover 无 gcd_usage 的节点，确认不报错不显示

## 6. 部署脚本更新

- [x] 6.1 `deploy_to_prod.py` DEPLOY_FILES 追加：`tool/gcd_matcher.py`、`base_db/icd10_dict.xlsx`、`base_db/gcd/icd10_to_dip.json`、`base_db/gcd/dip_index.json`、`scripts/init_gdparse_db.py`
- [x] 6.2 `deploy_to_prod.py` 新增 `DEPLOY_DIRS` 列表 + `_upload_dir()` 递归目录上传函数，用于 `base_db/gcd/routes/`
- [x] 6.3 `deploy_to_prod.py` 新增 `--skip-gcd-data` 参数，日常部署跳过 routes/ 目录（只传代码和小文件）
- [x] 6.4 `deploy_to_prod.py` 新增 `--init-db` 参数，在 SQL 导入前先执行 `init_gdparse_db.py`（确保新表存在）
- [x] 6.5 回测增量部署：本地运行 `deploy_to_prod.py --skip-gcd-data --skip-restart`，验证文件列表正确上传
- [x] 6.6 回测全量部署：手动 SFTP routes/ 到服务器 `/opt/gdparse/src/base_db/gcd/routes/`，验证文件可达

## 7. 端到端验证

- [x] 7.1 全流程回测：从 pipeline 执行 → result JSON 验证 → 数据库验证 → 前端 tooltip 验证
- [x] 7.2 用另一个指南（如骨质疏松症）测试，验证非甲状腺癌场景的 ICD 解析和匹配
- [x] 7.3 部署到服务器后，通过 http://192.168.31.62:8889 验证前端 tooltip 生效
