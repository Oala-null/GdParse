## Context

将 GdParse v3.3 从 Windows 开发机部署到公司内网 Linux 服务器 192.168.31.62，对接 SQL Server (192.168.31.142:1433) 和 Neo4j (localhost:7687)。5 人并发，6 个账号（1 admin + 5 editor）。

## Goals / Non-Goals

**Goals:**
- 生成可直接上传到服务器的干净部署包
- 编写运维可执行的分步部署文档
- 一键部署脚本自动化所有步骤
- systemd 进程守护，开机自启
- 生产环境安全加固（CORS 收窄、密码修改提醒）

**Non-Goals:**
- 不做 Docker 容器化（当前规模不需要）
- 不做 nginx 反向代理（直接 gunicorn 暴露 8889 即可）
- 不修改业务代码逻辑
- 不做 HTTPS（内网环境，后续可加）
- 不做日志聚合/监控告警（后续可加）

## Decisions

### 1. 部署目录结构

**选择**：`/opt/gdparse/` 作为部署根目录

```
/opt/gdparse/
├── src/                    # 应用代码
│   ├── api/                # FastAPI 后端
│   ├── parsers/            # PDF 解析器
│   ├── config/             # LLM API 配置
│   ├── tool/               # 流水线引擎
│   ├── web/                # 前端 SPA
│   ├── base_db/            # 医保编码数据 (xlsx)
│   ├── scripts/            # 初始化脚本
│   ├── cache/              # BGE 模型缓存 (~220MB)
│   ├── pdf_source/         # 运行时: PDF 上传目录
│   ├── pdf_result/         # 运行时: PDF 解析输出
│   └── result/             # 运行时: 流水线输出
├── venv/                   # Python 虚拟环境 (独立)
├── logs/                   # 日志目录
├── .env                    # 环境变量 (从 template 生成)
├── requirements.txt        # 依赖清单
├── deploy.sh               # 部署脚本
├── gdparse.service         # systemd 服务文件
└── DEPLOY.md               # 部署说明
```

**理由**：`/opt/` 是 Linux 标准第三方应用目录，与系统目录隔离，权限清晰。

### 2. Python 环境隔离

**选择**：在 `/opt/gdparse/venv/` 创建独立 venv，不使用 sglang_env。

**理由**：
- sglang_env 包含大量 GPU 依赖（torch、flashinfer 等），可能与 GdParse 的 sentence-transformers 版本冲突
- 独立 venv 约 500MB，服务器磁盘充裕
- 升级/回滚互不干扰

### 3. WSGI 服务器

**选择**：gunicorn + uvicorn workers

```bash
gunicorn api.main:app \
  -w 4 \
  -k uvicorn.workers.UvicornWorker \
  -b 0.0.0.0:8889 \
  --access-logfile /opt/gdparse/logs/access.log \
  --error-logfile /opt/gdparse/logs/error.log
```

**理由**：
- 4 workers 足以覆盖 5 人并发（worker 间 CPU 无竞争，主要等待 I/O）
- uvicorn worker 支持 async（SSE 流水线需要）
- gunicorn 提供进程管理和优雅重启

**替代方案**：直接 `uvicorn --workers 4` — 也可行，但 gunicorn 的 master-worker 模型更成熟。

### 4. SQL Server Linux 连接

**选择**：通过 `unixODBC` + `msodbcsql17` 驱动连接。

```
安装步骤 (Ubuntu/Debian):
  curl https://packages.microsoft.com/keys/microsoft.asc | apt-key add -
  curl https://packages.microsoft.com/config/ubuntu/$(lsb_release -rs)/prod.list \
    > /etc/apt/sources.list.d/mssql-release.list
  apt update && ACCEPT_EULA=Y apt install -y msodbcsql17 unixodbc-dev
```

**注意**：`pyodbc` pip 包在 Linux 上编译需要 `unixodbc-dev` 头文件，必须先装系统包再 pip install。

### 5. 环境变量管理

**选择**：`.env.template` 模板 + deploy.sh 交互式生成 `.env`

```bash
# .env.template 示例
GDPARSE_DB_SERVER=192.168.31.142,1433
GDPARSE_DB_NAME=GdParse
GDPARSE_DB_USER=machendong
GDPARSE_DB_PASSWORD=<替换为实际密码>
GDPARSE_DB_DRIVER=ODBC Driver 17 for SQL Server

NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=<替换为实际密码>

DEEPSEEK_API_KEY=<替换为实际Key>
BAICHUAN_API_KEY=<替换为实际Key>
TAVILY_API_KEY=<替换为实际Key>

# 可选
KIMI_API_KEY=
PUBMED_API_KEY=
```

**理由**：API Key 不入包，部署时现场填写，安全。

### 6. systemd 服务

**选择**：`/etc/systemd/system/gdparse.service`

```ini
[Unit]
Description=GdParse v3.3 指南解析工作站
After=network.target neo4j.service
Wants=neo4j.service

[Service]
Type=notify
User=admin2
Group=admin2
WorkingDirectory=/opt/gdparse/src
Environment="PATH=/opt/gdparse/venv/bin:/usr/local/bin:/usr/bin"
EnvironmentFile=/opt/gdparse/.env
ExecStart=/opt/gdparse/venv/bin/gunicorn api.main:app \
  -w 4 \
  -k uvicorn.workers.UvicornWorker \
  -b 0.0.0.0:8889 \
  --access-logfile /opt/gdparse/logs/access.log \
  --error-logfile /opt/gdparse/logs/error.log
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

### 7. 批量用户创建

**选择**：在 `init_gdparse_db.py` 中增加 `INITIAL_EDITORS` 列表

```python
INITIAL_EDITORS = [
    {"username": "editor1", "password": "Editor@2026", "role": "editor"},
    {"username": "editor2", "password": "Editor@2026", "role": "editor"},
    {"username": "editor3", "password": "Editor@2026", "role": "editor"},
    {"username": "editor4", "password": "Editor@2026", "role": "editor"},
    {"username": "editor5", "password": "Editor@2026", "role": "editor"},
]
```

**理由**：统一初始密码，首次登录提醒修改（或由管理员通过 API 修改）。用户名后续可改为真实姓名。

### 8. CORS 生产配置

**选择**：收窄 `allow_origins` 为内网 IP 段

```python
# 开发环境 (当前)
allow_origins=["*"]

# 生产环境 (部署后)
allow_origins=[
    "http://192.168.31.62:8889",
    "http://192.168.31.*",
]
```

**注意**：由于前端是同源 SPA（FastAPI 直接 serve index.html），实际上 CORS 只影响跨域 API 调用。同源访问不受限。保持 `["*"]` 也可接受（内网环境风险低）。

### 9. 部署包排除清单

```
排除项（不打包）:
  __pycache__/          # Python 字节码缓存
  *.pyc                 # 编译字节码
  openspec/             # 设计文档
  .claude/              # Claude Code 元数据
  .git/                 # Git 仓库
  tests/                # 测试套件
  models/               # 空目录
  search_results/       # 空目录
  knowledge_file/       # 开发用
  medical_retrievers/   # 开发用
  dist/                 # 旧部署包
  *.zip                 # 压缩包
  ~$*.xlsx              # Excel 临时文件
  *.txt (根目录)        # 开发笔记
  *.py (根目录)         # 开发脚本
  src/docs/             # 开发文档
  src/main/             # 未使用
  src/skills/           # 提示词模板
  src/pdf_file/         # 中间文件
  ds_api                # 符号链接

保留但清空的运行时目录:
  src/pdf_source/       # 创建空目录
  src/pdf_result/       # 创建空目录
  src/result/           # 创建空目录
```

## Risks / Trade-offs

- **[BGE 模型缓存 ~220MB]** → 打包进部署包体积较大，但避免了服务器首次启动时需要外网下载模型。如果服务器可访问 HuggingFace，也可不打包，首次运行自动下载。
- **[sglang 资源竞争]** → GdParse 不用 GPU，只占 ~2GB RAM。但 sglang 加载模型时会短暂占用大量系统内存。建议服务器总内存 ≥ 64GB。
- **[ODBC 驱动安装需 root]** → `apt install msodbcsql17` 需要 sudo 权限，可能需运维配合。
- **[API Key 泄露风险]** → `.env` 文件包含明文 API Key，需确保文件权限 `chmod 600`，仅 admin2 可读。
- **[gunicorn Type=notify]** → 需要 gunicorn 版本 ≥ 20.0 支持 systemd notify，否则改为 `Type=simple`。
