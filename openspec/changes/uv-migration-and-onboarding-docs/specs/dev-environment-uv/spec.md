## ADDED Requirements

### Requirement: 项目使用 uv + pyproject.toml 管理依赖
项目 SHALL 以 `pyproject.toml` 作为唯一权威依赖声明，`uv.lock` 作为可复现锁定文件，`.python-version` 锁定到 Python 3.12。`requirements.txt` 仅作为兼容过渡文件保留，不再是依赖真相来源。

#### Scenario: 克隆后一键同步环境
- **WHEN** 开发者执行 `git clone` 并进入项目根目录，运行 `uv sync`
- **THEN** uv 在项目根目录创建 `.venv/`，按 `uv.lock` 安装所有核心依赖，返回码为 0

#### Scenario: 新增依赖不改 requirements.txt
- **WHEN** 开发者需要新增一个运行时依赖
- **THEN** 只在 `pyproject.toml` 的 `[project.dependencies]` 中添加，运行 `uv lock` 更新锁文件，`requirements.txt` 不做修改

### Requirement: AI 核心依赖为必装项
项目 SHALL 将 `torch`、`sentence-transformers`、`FlagEmbedding` 列入 `[project.dependencies]` 必装项，不得作为可选或注释项存在。

#### Scenario: 新机器安装后即可跑 Stage 2
- **WHEN** 开发者在一台没有任何 Python 生态预装的机器上完成 `uv sync`
- **THEN** Stage 2 所依赖的 BGE 嵌入与 bge-reranker-v2-m3 精排器可被 Python 直接 import 成功，无需额外 `pip install`

### Requirement: OCR 作为可选依赖分组
项目 SHALL 将 `paddlepaddle` 与 `paddleocr` 放入 `[project.optional-dependencies].ocr`，默认 `uv sync` 不安装。

#### Scenario: Mac 本地默认跳过 OCR
- **WHEN** 开发者在 ARM Mac 上运行 `uv sync`（不带 `--extra`）
- **THEN** paddlepaddle 与 paddleocr 均不被安装，且项目核心服务启动与文本版 PDF 流水线运行不受影响

#### Scenario: 学习场景启用 OCR
- **WHEN** Windows 同事为学习目的运行 `uv sync --extra ocr`
- **THEN** paddlepaddle 与 paddleocr 被安装；若宿主机缺 C++/CUDA 运行时导致安装失败，失败信息清晰指向系统依赖缺失而非 uv 本身

### Requirement: bcrypt 版本钉死为 4.0.1
项目 SHALL 在 `pyproject.toml` 中把 `bcrypt` 钉死为 `==4.0.1`，禁止自动升级。

#### Scenario: 试图使用更高版本 bcrypt
- **WHEN** 任何人在 pyproject.toml 中把 bcrypt 改为 >=4.1 并 `uv lock`
- **THEN** 虽然 uv lock 会成功，但 `uv run pytest` 或登录接口测试 SHALL 报 passlib 兼容性错误，提醒违反此约束

### Requirement: 模型缓存不入库
项目 SHALL 在 `.gitignore` 中排除 `src/cache/`、`models/`、`**/hf_cache/`、`~/.cache/huggingface/` 等模型缓存路径；模型文件永不通过 Git 分发。

#### Scenario: 首次启动自动从镜像下载
- **WHEN** 开发者设置 `HF_ENDPOINT=https://hf-mirror.com` 环境变量后首次触发 BGE 加载
- **THEN** sentence-transformers 从镜像拉取并缓存到 HuggingFace 默认目录，后续启动走本地缓存，无需联网

#### Scenario: git status 不显示模型文件
- **WHEN** 开发者下载完所有模型后执行 `git status`
- **THEN** 输出不包含任何模型二进制（.safetensors / .bin / .onnx）

### Requirement: 敏感信息与环境变量分离
项目 SHALL 通过 `src/.env` 集中管理 API key、数据库凭证、SSH 密码、JWT 密钥等敏感配置；`src/.env.template` 仅含字段名与占位注释；`.gitignore` 必须覆盖所有 `.env` 文件。

#### Scenario: .env 不入库
- **WHEN** 任何开发者执行 `git add .` 后 `git status`
- **THEN** 输出不包含 `src/.env` 或任何 `.env.*`（模板除外）

#### Scenario: 部署脚本通过环境变量读取 SSH 凭证
- **WHEN** 调用 `scripts/deploy_to_prod.py` 时
- **THEN** 脚本通过 `os.environ.get("GDPARSE_SSH_PASSWORD")` 等读取凭证，不存在硬编码密码字符串

### Requirement: 跨平台本地启动命令
项目 SHALL 支持 macOS (ARM + Intel) 与 Windows 两个平台使用同一条 uv 命令启动 API 服务。

#### Scenario: Mac 上启动开发服务器
- **WHEN** Shane 在项目根目录执行 `uv run uvicorn api.main:app --reload --port 8889 --app-dir src`
- **THEN** API 在 `http://localhost:8889/` 启动，专家工作站可登录

#### Scenario: Windows 上启动开发服务器
- **WHEN** 同事在 PowerShell 中于项目根目录执行相同命令
- **THEN** 行为与 Mac 一致，不需要修改命令行参数

### Requirement: SQL Server ODBC Driver 18 作为系统依赖
项目 SHALL 在文档中将"安装 ODBC Driver 18 for SQL Server"作为一次性系统前置步骤，Mac 通过 `brew install msodbcsql18 unixodbc`，Windows 通过微软官方 msi 安装器。

#### Scenario: 缺驱动时启动失败信息清晰
- **WHEN** 开发者未安装 ODBC Driver 18 即启动 API
- **THEN** pyodbc 抛出的错误能被文档中"常见问题"一节直接对上，给出具体安装命令
