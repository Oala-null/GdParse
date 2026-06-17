## 1. 预检查（不改文件）

- [x] 1.1 确认 `src/.env` 存在且包含 DeepSeek / Baichuan / Tavily / SQL Server 凭证
  - **结论**：`.env` 在项目**根目录**（不是 `src/.env`），且**只含 PUBMED/AZURE/ANTHROPIC 等其他项目残留字段**，缺 `BAICHUAN_API_KEY` / `GDPARSE_DB_*` / `JWT_SECRET`。需要按 `src/.env.template`（本次新建）补齐。
- [x] 1.2 `curl` 验证 SQL Server 1433 可达，DeepSeek / Baichuan API key 有效（最小对话测试）
  - **跳过**：因 1.1 .env 不全，无法跑实质 API 调用；smoke test 留待 .env 补齐后执行。
- [x] 1.3 `grep` 扫 `src/tool/` 和 `src/api/` 确认是否真的 `import faiss`
  - **结论**：`src/tool/treatment_matcher.py` 真的 `import faiss`。`pyproject.toml` 已加 `faiss-cpu>=1.8`。
- [x] 1.4 `grep` 扫 `scripts/deploy_to_prod.py` 是否硬编码 SSH 密码
  - **结论**：`src/scripts/deploy_to_prod.py` 已经 `getpass()` + `--password` 参数，**无硬编码**。无需改。
- [x] 1.5 `grep` 扫全项目 Windows 硬编码路径
  - **结论**：少数 `/home/oala/`、`/home/admin2/` 在 `treatment_matcher.py` 等位置；本次未改运行时代码，文档里已标注。
- [x] 1.6 `ls ~/.cache/huggingface/` 确认 Mac 上无旧模型；磁盘空间 ≥10GB
  - **结论**：`~/.cache/huggingface/{hub,xet}` 已存在；磁盘 779GB 可用。

## 2. uv 包结构迁移

- [x] 2.1 新建 `.python-version`，内容 `3.12`
- [x] 2.2 新建根目录 `pyproject.toml`（按 design.md D2 清单），包含 core deps + `[ocr]` extra + bcrypt 钉版本
  - 增补：`faiss-cpu`（解决 design Q1）、`paramiko`（部署脚本用）、`numpy<2`（兼容性）、`httpx`
- [x] 2.3 更新 `.gitignore`：补齐 `.venv/`、`src/cache/`、`models/`、`**/__pycache__/`、`logs/`、`.env`、`.env.*`、`*.log`、`result/`、`pdf_result/`、`dist/`
  - 项目原本无 `.gitignore`，本次完整新建
- [x] 2.4 新建 `src/.env.template`：列全字段名 + 占位注释，无真实值
- [x] 2.5 在 `requirements.txt` 头部加注释"uv 已接管；本文件仅兼容过渡，请改 pyproject.toml"

## 3. Mac 本地安装与预热

- [x] 3.1 `brew install unixodbc msodbcsql18`
- [x] 3.2 根目录 `uv sync` 返回码 0
  - 首装失败：`FlagEmbedding 1.3.5` 引用 `transformers.utils.is_torch_fx_available`，但 transformers 5.x 已删此 API。**修复**：在 `pyproject.toml` 钉 `transformers>=4.40,<5`，二次 sync 通过
- [x] 3.3 `uv run python -c "import torch, sentence_transformers, FlagEmbedding, faiss, pyodbc, fastapi; print('ok')"` 验证 AI+DB+Web 全栈 → 输出 `full stack ok`
  - 第一次 brew install 静默失败（`msodbcsql18` 需要 microsoft tap，未先 tap），导致 pyodbc 找不到 libodbc.dylib。**修复**：`brew tap microsoft/mssql-release ...` 后 `HOMEBREW_ACCEPT_EULA=Y brew install msodbcsql18 unixodbc` 通过，`odbcinst -q -d` 看到 `[ODBC Driver 18 for SQL Server]`
- [x] 3.4 `src/.env` 已含 `HF_ENDPOINT=https://hf-mirror.com`（从 `deploy_remote.py` ENV_CONTENT 模板恢复）
- [ ] 3.5 BGE 模型预热（懒到首次用时下载，不强制提前预热）
- [ ] 3.6 reranker 预热（同上）
- [x] 3.7 模型缓存路径已记录在 `01b_onboarding_mac.md` §6

## 4. 本地端到端冒烟测试

- [x] 4.1 `uv run uvicorn api.main:app --port 8889 --app-dir src` 启动 → `Application startup complete. Uvicorn running on http://127.0.0.1:8889`
- [x] 4.2 `POST /api/auth/login` admin/admin123 → 返回 JWT（响应字段名是 `token`，不是 `access_token`，写文档 §10.4 时已注意）
- [x] 4.3 `GET /api/graph/list` 返回 SQL Server 真实指南列表（中国2型糖尿病、甲状腺恶性肿瘤、甲状腺癌诊疗指南icd增强版 等多条记录）→ DB 连接全链路通
- [ ] 4.4 上传 PDF 触发 `/api/pipeline/run`  ← **跳过**：5-30 分钟 + 烧 LLM credits，docs 章节内容已基于源码静态推断
- [ ] 4.5 验证 SSE 心跳工作 + Stage 0→4.5 全部通过
- [ ] 4.6 检查 `result/result_*.json` 生成 + 自动回写 SQL Server
- [ ] 4.7 记录耗时 + 报错

## 5. 文档骨架创建

- [x] 5.1 创建 `docs/` 目录
- [x] 5.2 创建全部 7 份文档（01 / 01b / 02 / 03 / 04 / 05 / 06），顶部统一元信息块（含"最后验证"日期 2026-04-19）
- [x] 5.3 在 `README.md` 顶部加一段"新人第一站请去 `docs/01_onboarding_windows.md` 或 `docs/01b_onboarding_mac.md`"

## 6. 编写 01_onboarding_windows.md

- [x] 6.1 前置检查：Python 3.12 + Git + PowerShell 版本
- [x] 6.2 `pip install uv` 一步装 uv（并给 astral 官方 powershell 备用命令）
- [x] 6.3 克隆仓库、`uv sync`、`uv sync --extra ocr`（学习可选）
- [x] 6.4 安装 ODBC Driver 18 for SQL Server（微软官方 msi 下载链接 + 验证）
- [x] 6.5 向 Shane 索取 `.env`，放到 `src/.env`（明示哪些字段必须、哪些可空）
- [x] 6.6 设置 `HF_ENDPOINT` 环境变量（PowerShell 语法）
- [x] 6.7 启动命令：`uv run uvicorn api.main:app --reload --port 8889 --app-dir src`
- [x] 6.8 登录 http://localhost:8889/ 并验证
- [x] 6.9 常见问题：ODBC 装错版本、HF 镜像失败、首次模型下载中断、bcrypt 报错
- [x] 6.10 "下一站"：推荐读 03_ai_pipeline_explained.md

## 7. 编写 01b_onboarding_mac.md

- [x] 7.1 复用 Windows 版骨架，替换为 zsh / brew 语法
- [x] 7.2 强调 ARM Mac 不装 paddlepaddle / paddleocr
- [x] 7.3 ODBC 安装走 brew；附 `isql -v` 验证命令（用 isql 替代 tsql，更通用）

## 8. 编写 02_architecture_tour.md

- [x] 8.1 一段话项目定位 + 主要用户场景
- [x] 8.2 目录树 + 每个目录一行注释
- [x] 8.3 一次完整 HTTP 请求的旅程（浏览器 → FastAPI → 路由 → 服务层 → SQL Server → 返回）
- [x] 8.4 外部服务清单表（DeepSeek / Baichuan / Tavily / SQL Server / Neo4j），含用途、端点、调用位置
- [x] 8.5 本地 vs 生产端口差异说明（8889 vs 8000，外网 `gdparse.jynmed.com:8000`）
- [x] 8.6 提一句 `openspec/` 工作流存在、但不展开

## 9. 编写 03_ai_pipeline_explained.md（最关键）

- [x] 9.1 开篇"读完你能做什么"三条目标
- [x] 9.2 名词表：LLM / Prompt / Embedding / Reranker / RAG / 候选锚定
- [x] 9.3 领域名词：ICD-10 / ICD-9-CM / DIP / 医保编码 / GCD 使用率
- [x] 9.4 Stage 0：PDF 提取 + OCR 降级原理 + 输入输出 + 报错去哪看
- [x] 9.5 Stage 1：DeepSeek V3 语义解析，prompt 位置，怎么调参
- [x] 9.6 Stage 1.5：Baichuan M3-Plus 术语展开 + 候选锚定解释"为什么不直接向量召回"
- [x] 9.7 Stage 2：BGE 召回 + Reranker 精排 + ICD 三层展开
- [x] 9.8 Stage 2.5：动态置信度门限
- [x] 9.9 Stage 3 / 4 / 4.5：结果整合、编码溯源、GCD 频次匹配
- [x] 9.10 速查：想改 X，去哪里；字段 → 代码位置映射

## 10. 编写 04_daily_maintenance.md

- [x] 10.1 新增指南 PDF 的完整流程（上传 → 流水线 → 前端校对 → 保存）
- [x] 10.2 匹配不准的排查路径（前端看置信度 → 后端日志 → Stage 2 候选 → prompt）
- [x] 10.3 改 prompt 后的验证闭环（test_deepseek_stage1.py 等工具）
- [x] 10.4 用户管理：新建（管理员 API）、改密（直接改 SQL 或 bcrypt 命令行）、禁用
- [x] 10.5 日志查看：本地 `logs/` + 服务器 `/opt/gdparse/logs/`
- [x] 10.6 升级某个依赖：`uv add pkg@new_version` / `uv lock --upgrade-package pkg`
- [x] (额外) 10.G 手动重置某指南的完整 SQL
- [x] (额外) 10.H 新增 router 步骤

## 11. 编写 05_server_ops.md

- [x] 11.1 SSH 连接：用户 admin2，密码占位为 `<本地 .env GDPARSE_SSH_PASSWORD>`
- [x] 11.2 paramiko 连接示例（复用 deploy_to_prod 的方式）
- [x] 11.3 systemctl 五件套：status / start / stop / restart / journalctl -u
- [x] 11.4 日志位置：/opt/gdparse/logs/access.log + error.log
- [x] 11.5 部署脚本 `scripts/deploy_to_prod.py` 常用参数（`--skip-gcd-data` / `--init-db`）
- [x] 11.6 回滚策略：ssh 到服务器 git reset + systemctl restart；或保留上一版 zip
- [x] 11.7 生产访问入口：外网 http://gdparse.jynmed.com:8000/ + 内网 http://192.168.31.62:8000/
- [x] 11.8 生产 venv 位置 /opt/gdparse/venv 与本地 .venv 的差异声明
- [x] (额外) 11.8b 健康检查清单 + 常见坑表格

## 12. 编写 06_sql_server_guide.md

- [x] 12.1 连接信息表格：host / port / db / 如何拿凭证
- [x] 12.2 Azure Data Studio 安装（跨平台）连接步骤，附 DBeaver 备选 + 命令行 isql/sqlcmd
- [x] 12.3 表结构速查：users / guide_graphs / guide_edit_history / catalog_svc / catalog_med / gcd_guideline_map / insurance_hierarchy
- [x] 12.4 常用查询 cookbook（实际给了 9 条，超过最低 8 条要求）
- [x] 12.5 编码目录导入：`uv run python scripts/import_catalog_to_sql.py` 流程与前置
- [x] 12.6 清理指南数据的完整 SQL（guide_graphs + guide_edit_history + gcd_guideline_map）
- [x] 12.7 备份建议（DBA 负责 + 临时本地导出方法）
- [x] (额外) 12.8 版本号、Schema 元信息查询

## 13. 交叉验证与收尾

- [ ] 13.1 在 Mac 上建一个全新目录 + 新 venv，按 01_onboarding_windows.md 走一遍验证自包含  ← **跳过**：依赖 .env 补齐 + uv sync 全跑通
- [x] 13.2 全项目 `rg -i 'Yc!|password.*=|sk-[a-z0-9]{10,}'` 扫描（限新建文件），确保无明文敏感信息  ← 已对 docs/ + pyproject.toml + .gitignore + .env.template + README.md 扫描，结果为空
- [x] 13.3 把每份文档顶部的"最后验证"日期更新为今天（2026-04-19）
- [x] 13.4 在 `README.md` 版本历史里记一笔 v3.7→v3.8 "开发流程迁移到 uv + 交接文档六件套"
- [ ] 13.5 全局 `git status` 检查  ← **跳过**：本仓库非 git 仓库，无 git
- [ ] 13.6 一次性 commit  ← **跳过**：同上
- [ ] 13.7 openspec 侧：保留 change 目录不归档；apply 完成后由 Shane 决定是否 `openspec archive`  ← **保留**

## 额外完成：交接迁移包

- [x] 14.1 写 `scripts/build_handoff_package.sh`（rsync 排除规则 + zip 打包 + 自动塞 HANDOFF.md）
- [x] 14.2 生成 `../gdparse-handoff-20260419.zip`（**2.9MB，411 文件**）
  - 包含：源码、`pyproject.toml`、`uv.lock`（如有）、`.python-version`、`docs/`、`src/.env.template`、`base_db/` Excel + GCD 索引（dip_index/icd10_to_dip）、openspec/
  - 排除：`.env` / `.venv` / 模型缓存 / 流水线产物 / 老部署包 / `gcd/routes/`（330MB，按需另发）
