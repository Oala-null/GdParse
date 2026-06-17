# 01 · Windows 入职指引（零 AI 基础友好）

| 项目 | 值 |
|---|---|
| 适用读者 | 第一次接触 GdParse 的 Windows 同事，**完全没接触过 AI 开发也没关系** |
| 读完你能做到 | 在浏览器里登录专家工作站、看到指南列表、跑一次最小流水线 |
| 预计时间 | 2 小时（不含 ~2GB 模型下载等待） |
| 最后验证 | 2026-04-19（Shane, Mac ARM 走文档对照） |
| 下一站 | `docs/03_ai_pipeline_explained.md` 看流水线是怎么回事 |

---

## 0. 前置检查

打开 **PowerShell 7+**（不是老 cmd），按顺序确认：

```powershell
python --version          # 期望 Python 3.12.x；不是 3.12 请去装一份
git --version             # 任意版本
$PSVersionTable.PSVersion # 期望 5.1+ 或 7+
```

> 看到 `'python' is not recognized`：去 https://python.org 下 3.12 安装包，安装时 **勾上"Add to PATH"**。

---

## 1. 装 uv（包管理器）

```powershell
pip install uv
uv --version              # 看到 0.x.x 即成功
```

> pip 装不上？走官方 PowerShell 一行：
> ```powershell
> powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
> ```

---

## 2. 拉代码 + 同步依赖

```powershell
# 找一个你顺手的目录，比如 C:\26er
mkdir C:\26er; cd C:\26er

# 找 Shane 拿仓库地址（git/zip 任意）。这里以本地拷贝为例：
# 把 Shane 给的 GdParse 文件夹整个复制到 C:\26er\GdParse

cd C:\26er\GdParse
uv sync                   # 第一次会装 ~3GB（torch + sentence-transformers）
```

> **看到 `Resolved N packages in X.Xs` + `Installed N packages` = 成功**。
> 看到 `error: failed to download torch...`？检查公司网络/代理，或临时启用 `pyproject.toml` 里的清华源（注释里有说明）。
> **OCR 是可选的**，学习阶段不用装；想试 OCR 才跑 `uv sync --extra ocr`（可能在 Windows 上踩坑）。

---

## 3. 装 SQL Server ODBC Driver 18

GdParse 把指南、用户、编码全存在公司 SQL Server (`192.168.31.142`) 里，要装微软官方 ODBC 驱动才能连。

1. 去微软官网下：https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server  → 选 **"ODBC Driver 18 for SQL Server"** Windows x64 msi。
2. 双击安装，全默认。
3. 验证：
   ```powershell
   # 打开 ODBC 数据源管理器，看驱动列表里有 "ODBC Driver 18 for SQL Server"
   odbcad32.exe
   ```

> ⚠️ 必须装 **18**，不是 17 / 13。装错版本会在启动 API 时报 `IM002 Data source name not found`。

---

## 4. 拿 `.env`

GdParse 需要的所有 API key、数据库密码、SSH 凭证全在一个 `.env` 文件里，**仓库里只有模板**（`src/.env.template`），实际值要找 Shane 拿。

```powershell
# 找 Shane 索取 src/.env（与 zadig_agent 项目共用同一份 API key）
# 拿到后放到：
copy <Shane 给你的 .env 路径> C:\26er\GdParse\src\.env
```

必填字段（拿到的 .env 里这几个不能为空）：

| 字段 | 说明 |
|---|---|
| `GDPARSE_DB_PASSWORD` | SQL Server 密码 |
| `DEEPSEEK_API_KEY` | Stage 1 用 |
| `BAICHUAN_API_KEY` | Stage 1.5 用 |

可选字段（不填也能跑，部分功能不可用）：`TAVILY_API_KEY`、`NEO4J_PASSWORD`、`GDPARSE_SSH_PASSWORD`。

---

## 5. 设 HuggingFace 镜像（首次下载模型必需）

```powershell
# 当前 PowerShell 会话临时设
$env:HF_ENDPOINT = "https://hf-mirror.com"

# 永久设（推荐，新开终端也生效）
[Environment]::SetEnvironmentVariable("HF_ENDPOINT", "https://hf-mirror.com", "User")
```

> 为什么要设？BGE 和 reranker 模型从 huggingface.co 下，国内直连经常超时。`hf-mirror.com` 是国内镜像。

---

## 6. 启动服务

```powershell
cd C:\26er\GdParse
uv run uvicorn api.main:app --reload --port 8889 --app-dir src
```

> **第一次启动会下载 ~2GB 模型**（BGE-small-zh ~220MB + bge-reranker-v2-m3 ~2GB），日志里会看到 `Downloading from https://hf-mirror.com/...`。喝杯咖啡，5–15 分钟。
> 看到 `Uvicorn running on http://127.0.0.1:8889` 即成功。

---

## 7. 登录验证

浏览器打开 http://localhost:8889/

- 用户名：`admin`
- 密码：`admin123`

登录成功后能看到指南卡片列表（数据从 SQL Server `guide_graphs` 表来）。

---

## 8. 常见问题

| 报错 | 原因 | 解法 |
|---|---|---|
| `[IM002] Data source name not found` | ODBC Driver 没装或装错版本 | 重装 Driver 18，看 §3 |
| `pyodbc.OperationalError: ... Login failed for user` | 密码错 / 数据库不通 | 检查 `.env` 的 `GDPARSE_DB_PASSWORD`；`Test-NetConnection 192.168.31.142 -Port 1433` 看连通性 |
| 模型下载卡住 / 超时 | HF 镜像未生效 | 确认 `$env:HF_ENDPOINT` 已设；删 `~/.cache/huggingface/hub/models--BAAI--bge-small-zh/.locks/` 重试 |
| `bcrypt` 报 `AttributeError: module 'bcrypt' has no attribute '__about__'` | bcrypt 4.1+ 与 passlib 不兼容 | 这是已知坑，pyproject.toml 已钉死 4.0.1，再跑一次 `uv sync` |
| 启动后调 API 报 `BAICHUAN_API_KEY not found` | `.env` 缺字段 | 检查 `src/.env` 字段是否全 |
| `paddlepaddle` 安装失败 | OCR 是 optional 的不该装 | 你跑了 `uv sync --extra ocr` 才会装；普通 `uv sync` 跳过 |

---

## 9. 下一步

- 想理解流水线每一步做啥 → `docs/03_ai_pipeline_explained.md`（**强烈推荐先读**）
- 想知道目录结构和请求怎么走 → `docs/02_architecture_tour.md`
- 想做日常运维（新增指南、改 prompt）→ `docs/04_daily_maintenance.md`
- 想连 SQL Server 看数据 → `docs/06_sql_server_guide.md`
