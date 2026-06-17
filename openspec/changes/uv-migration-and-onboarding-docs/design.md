## Context

GdParse v3.8 生产已部署在 `http://gdparse.jynmed.com:8000/`（内网 `192.168.31.62`），依赖 SQL Server (`192.168.31.142`) 和可选 Neo4j。开发侧长期在 Windows 上迭代，依赖管理采用 `requirements.txt` + 手动 pip，核心 AI 依赖（`torch` / `sentence-transformers` / `FlagEmbedding`）在 requirements 里被注释（靠手动补装），模型快照（BGE-small-zh ~220MB + bge-reranker-v2-m3 ~2GB）存在开发机本地缓存。

本次触发原因：
- Shane 需要在一台 **ARM Mac M5** 上继续开发
- 原 Windows 开发机的模型缓存已丢失
- 项目要完整交接给一位 Windows 同事，对方**从未接触过 AI 开发**（需要从"什么是 LLM"讲起）
- 两台机器都在 `192.168.31.0/24` 内网，可直连 SQL Server

约束：
- 不改业务代码逻辑；生产 systemd unit、部署路径、API 契约全部维持现状
- 敏感信息（SSH 密码、API key）**绝不入库**
- 文档读者包含 AI 零基础同事，写作取向是"讲给一个聪明但陌生的工程师听"

利益相关者：
- Shane（迁移执行者、文档最终校验者）
- Windows 交接同事（文档首要读者）
- 未来维护者（文档长期读者）

## Goals / Non-Goals

**Goals:**
- Shane Mac 上 `uv sync && uv run uvicorn api.main:app --reload --port 8889` 能启动服务，登录专家工作站，拉到 SQL Server 里的指南列表
- Mac 上能跑一次最小文本版 PDF 流水线（Stage 0→4.5），生成 `result_*.json` 并回写 SQL Server
- Windows 同事按 `docs/01_onboarding_windows.md` 从零到启动服务的时间控制在 **2 小时内**（不含模型下载等待）
- 交接文档六件套具备"端到端自包含"：从入职 → 架构理解 → AI 名词 → 日常运维 → 服务器操作 → 数据管理
- 敏感信息在所有入库文件里都是"占位 + 指路"（"找 Shane 要"），不是明文

**Non-Goals:**
- 不重写流水线代码 / 不重构架构 / 不改前端
- 不动生产部署（不换服务管理方式、不改端口、不动 systemd）
- 不迁移到 Docker（本次只做 uv 层面的改造）
- 不做 CI/CD、不做自动化测试套件（项目目前没有，本次不引入）
- OCR 不在 Mac 本地必装；文档里给 Windows 同事"想试就装"的可选路径，踩坑不承诺支持
- 不替换现有 openspec 下已完成变更的流程，本变更独立

## Decisions

### D1. 包管理工具：uv（放弃 pip + venv / poetry / conda）

**选 uv 的理由：**
- Rust 实现，`uv sync` 比 pip 快一个量级，第一次装大包（torch/paddle）体验显著好
- 天然支持 `pyproject.toml` + `uv.lock`，锁文件跨平台（Mac/Windows 共用一份 lock）
- 用户已有 zadig_agent 项目用 uv，团队已经熟悉
- "一项目一 .venv" 是 uv 默认行为，符合用户要求

**放弃 poetry：** 解析慢、hash 锁在 torch/paddle 这种大轮子上经常出问题
**放弃 conda：** 对 Windows 同事来说额外引入一个系统级包管理器，学习成本高

### D2. 依赖分层：core 必装 + `[ocr]` optional

```toml
[project]
dependencies = [
  # Web
  "fastapi>=0.104", "uvicorn[standard]>=0.24", "python-multipart>=0.0.6",
  # Auth
  "pyjwt>=2.8", "passlib[bcrypt]>=1.7.4", "bcrypt==4.0.1",  # 钉死 4.0.1
  # DB
  "sqlalchemy>=2.0", "pyodbc>=5.0",
  # LLM / AI
  "openai>=1.0",
  "torch>=2.2",                    # 补回
  "sentence-transformers>=2.7",    # 补回 (BGE)
  "FlagEmbedding>=1.2",            # 补回 (reranker)
  # PDF (文本版必装)
  "pdfplumber>=0.11", "PyMuPDF>=1.24",
  # Misc
  "pandas>=2.0", "openpyxl>=3.1", "tavily-python>=0.3", "neo4j>=5.0",
  "python-dotenv>=1.0",
  # 生产（本地无害）
  "gunicorn>=21.2",
]

[project.optional-dependencies]
ocr = [
  "paddlepaddle>=2.6,<3",
  "paddleocr>=2.8,<3",
]
```

**理由：**
- `torch` / `sentence-transformers` / `FlagEmbedding` 是 Stage 2 向量召回和精排的核心，被注释是历史遗留，补回为必装
- `paddlepaddle` 在 ARM Mac 历来装不顺，且 Stage 0 只在扫描版 PDF 且懒加载才使用；Mac 本地跳过
- `faiss-cpu`（README 提到）实际代码里未见主路径使用（BGE + Reranker 直接走 torch），暂不列入核心依赖，待代码审查后定；如需再补

### D3. Python 版本锁定：3.12

`.python-version` 文件写 `3.12`，uv 会据此挑选解释器。生产已是 3.12，保持一致。不用 3.13 因为 paddleocr / 部分科学计算轮子在新版本上滞后。

### D4. 模型缓存策略：首次走 HF 镜像，不随代码入库

- 两台机器的模型都需**重新下载**（Windows 旧缓存已丢）
- `HF_ENDPOINT=https://hf-mirror.com` 设环境变量（`.env` 里配置），`sentence-transformers` / `FlagEmbedding` 自动走镜像
- 下载落点用 HF 默认 `~/.cache/huggingface/`（不是 `src/cache/`，统一跨项目复用）
- **不把模型二进制提交到 Git**（`.gitignore` 已覆盖，但补齐 `src/cache/` 和 `models/`）

**替代方案（放弃）：** 把模型打进 zip 分发。太大、更新不方便、Git LFS 也不合适。

### D5. 敏感信息处理：.env + 指路文档

**规则：**
1. 所有敏感信息集中在 `src/.env`（已存在），字段覆盖：
   - `DEEPSEEK_API_KEY` / `BAICHUAN_API_KEY` / `TAVILY_API_KEY`
   - `SQL_SERVER_*`
   - `JWT_SECRET`
   - 新增（可选，仅部署脚本用）：`GDPARSE_SSH_HOST` / `GDPARSE_SSH_USER` / `GDPARSE_SSH_PASSWORD`
2. `.gitignore` 确保 `src/.env`、`**/.env`、`.env.*` 不入库
3. `src/.env.template` 只给字段名和占位注释，不给值
4. 所有 `docs/*.md` 里遇到密码 / key 一律写成 "`<向 Shane 索取>`" 或 "`参考本地 .env`"，不写明文
5. `deploy_to_prod.py` 如有硬编码 SSH 密码，改成 `os.environ.get("GDPARSE_SSH_PASSWORD")`（发现时顺手修）

**API key 来源声明：** 与同事 zadig_agent 项目共用同一份 key，Shane 提供 `.env` 给同事

### D6. 文档六件套结构与分工

| 文件 | 主读者 | 核心价值 |
|---|---|---|
| `01_onboarding_windows.md` | Windows 同事 | 从零到本地启动的一次性说明书 |
| `01b_onboarding_mac.md` | Shane / 未来 Mac 用户 | 同上，Mac ARM 版 |
| `02_architecture_tour.md` | 任何新人 | 目录结构 + 一次 HTTP 请求的旅程 |
| `03_ai_pipeline_explained.md` | **AI 零基础** | LLM/Embedding/Reranker 名词表 + Stage 每步进出 |
| `04_daily_maintenance.md` | 日常维护者 | 新增指南 / 调 prompt / 改权重 / 用户管理 |
| `05_server_ops.md` | 运维 | SSH / systemctl / 日志 / deploy / 回滚 |
| `06_sql_server_guide.md` | 数据操作者 | 表清单 + Azure Data Studio 连法 + cookbook |

**写作取向：**
- 每份文档第一段写"你读完这份文档能做到 X"
- 每个命令块前写"这条命令做什么、为什么要做、失败了看哪儿"
- AI 相关术语（LLM / Prompt / Embedding / Reranker / ICD / DIP）在 `03` 建立统一名词表，其他文档只引用不重复解释
- Windows 命令用 PowerShell 风格，Mac 命令用 zsh 风格，不混写

### D7. 本地启动端口：沿用 8889（不改）

生产是 8000（nginx / 直连 gunicorn），本地开发用 8889 避开冲突，与现有 README/CLAUDE.md 一致。docs 里明确区分"本地 8889 vs 生产 8000"。

### D8. Windows 同事 uv 引导方式

同事有基础 Python 环境 → `pip install uv` 引导（最轻量），不要求他装 rustup 或独立 installer。文档里同时给出备用 `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"` 脚本，万一他的 pip 代理不通可切换。

### D9. ODBC 驱动

- Mac: `brew install unixodbc msodbcsql18`（连接串里 Driver 名 = "ODBC Driver 18 for SQL Server"）
- Windows: 微软官方 msi "ODBC Driver 18 for SQL Server"
- 代码里已经通过 `GDPARSE_DB_DRIVER` 环境变量控制 Driver 名，本地默认 18，无需改码

## Risks / Trade-offs

- **[R1] paddlepaddle 在 ARM Mac M5 装不上** → Mitigation: 默认不装，声明为 `[ocr]` extra；文档里直说"Mac 本地不支持 OCR，想验证扫描版 PDF 去服务器"
- **[R2] 模型首次下载慢或镜像抽风** → Mitigation: 文档里给 HF 镜像 + 魔改 endpoint 两种姿势；预估 2GB 下载时间 5-15 分钟，入职文档标注"这一步可以喝杯咖啡"
- **[R3] Windows 同事 ODBC 驱动版本装错（装了 17 或 13）** → Mitigation: 文档给出版本验证命令（`odbcad32.exe`），并明确"必须装 18"
- **[R4] uv.lock 在 Mac 和 Windows 平台产生解析差异** → Mitigation: uv 1.0+ 原生支持跨平台 lock，两平台共用一份即可；如确实冲突，fallback 到各自 `uv lock --upgrade`
- **[R5] 文档写完没人真读，一年后过时** → Mitigation: 把"我是怎么跑通的"直接抄进 `01_onboarding_*.md`，所有命令加"最后验证日期"时间戳；不追求"永恒正确"，追求"此刻可复现"
- **[R6] API key 意外入库** → Mitigation: 预提交 grep 扫描 `DEEPSEEK_API_KEY=sk-*` / `BAICHUAN` / `password` 等字样；`.gitignore` 优先补齐
- **[R7] 本地 bcrypt 版本漂移导致登录失败** → Mitigation: `pyproject.toml` 钉死 `bcrypt==4.0.1`，在文档里标注"这个版本锁是故意的，不要升"
- **[R8] 生产依赖和本地依赖漂移** → Mitigation: 本次不改生产 venv；但给出"生产若重装时使用 `uv export --format requirements.txt` 导出"的指引
- **[R9] `requirements.txt` 保留期内被外部脚本引用** → Mitigation: 文件保留，头部加注释"uv 已接管，本文件仅兼容旧脚本，新增依赖只改 pyproject.toml"

## Migration Plan

1. **预检查**（不改任何东西）：确认 `.env` 存在、确认 SQL Server 和 API key 可用、确认磁盘 ≥10GB（模型 + venv + pip cache）
2. **包结构迁移**：写 `pyproject.toml` + `.python-version` + 更新 `.gitignore`
3. **本地 sync**：`uv sync`，解决任何解析冲突
4. **系统依赖**：`brew install msodbcsql18 unixodbc`（一次性）
5. **模型预热**：设 `HF_ENDPOINT`，用小脚本或直接启动流水线首次加载 BGE + Reranker
6. **冒烟测试**：启动 API → 登录 → 指南列表 → 跑一次最小 PDF 流水线
7. **写文档**：以"我刚才怎么一步一步跑通的"为底写 `01b_onboarding_mac.md`；其他文档基于此衍生
8. **交叉验证**：在一个全新目录按 `01_onboarding_windows.md` 的流程走一遍（在 Mac 上模拟）看文档是否自包含
9. **提交**：所有变更一次 PR / commit，commit message 说明"本变更不影响生产"

**回滚策略：** 本次变更不改运行时代码，回滚 = 删除 `pyproject.toml` + `uv.lock` + `docs/`；`requirements.txt` 仍在，旧姿势仍可用。

## Open Questions

- **Q1**: `faiss-cpu` 是否真的需要？代码里是否有 `import faiss`？sync 前做一次 grep 确认 → 如果没用就不加入依赖
- **Q2**: `deploy_to_prod.py` 是否硬编码了 SSH 密码？如果是，本次顺手改成读环境变量；如果已经读 env，无须动
- **Q3**: 生产服务器上已经跑着的 venv 和本地 uv 生成的环境如果有包版本差异（比如 torch），是否需要对齐？本次**不对齐**，只在文档里注明"本地开发环境 ≠ 生产环境，生产环境变更需走 `deploy_to_prod.py`"
- **Q4**: 是否需要给 `openspec/` 本身也写一份 mini 说明，让同事知道这个工作流存在？倾向于在 `02_architecture_tour.md` 里一笔带过即可
