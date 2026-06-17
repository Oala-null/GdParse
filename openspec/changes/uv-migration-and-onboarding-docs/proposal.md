## Why

项目原本在 Windows 开发机上迭代，依赖通过 `requirements.txt` + 手动 `pip install` 管理，torch/sentence-transformers/FlagEmbedding 等关键 AI 依赖甚至被注释掉（实际靠手动补装）。现在需要：(1) 把项目完整迁移到 Shane 的 Mac (ARM M5) 上本地跑通；(2) 把项目交接给一位 Windows 同事，该同事**完全没有接触过 AI 开发**。现有 `requirements.txt`、Windows 硬编码路径、缺失的模型缓存、零 AI 名词表的文档状态都无法支撑这次交接。

## What Changes

- **BREAKING (仅开发流程)**: 依赖管理从 `requirements.txt` 迁移到 `pyproject.toml` + `uv.lock`，统一使用 `uv` 管理虚拟环境（一项目一 `.venv`）
- 补回被注释掉的 AI 核心依赖（`torch`、`sentence-transformers`、`FlagEmbedding`）为必装项
- 将 `paddlepaddle` / `paddleocr` 降级为 `[ocr]` optional extra（Mac 本地默认不装，生产/学习场景按需）
- 补全 `.gitignore`（`.env`、`.venv`、模型缓存、`__pycache__`、日志），确保 API key / SSH 密码永不入库
- 在 Shane Mac 上完成一次端到端跑通：启动 API、登录专家工作站、跑一次最小文本版 PDF 流水线（Stage 0→4.5）
- 新增 `docs/` 目录，交付 6 份交接文档，覆盖：Windows 同事入职、Mac 入职、架构导览、AI 流水线（零基础版）、日常维护、服务器运维、SQL Server 数据管理
- SSH/API key 等敏感信息**只在文档里指路**（"找 Shane 要 `.env`，位置和 zadig_agent 同一份"），绝不写明文到任何入库文件
- 生产环境（`http://gdparse.jynmed.com:8000/` / 内网 `192.168.31.62`）完全不动，本次变更只影响开发体验和交接材料

## Capabilities

### New Capabilities
- `dev-environment-uv`: 用 uv + pyproject.toml 管理本地开发环境（Mac + Windows 双平台），包含核心依赖与 `[ocr]` 可选组，模型首次加载走 HF 镜像
- `onboarding-docs`: 面向零 AI 基础开发者的六件套交接文档体系，放在仓库 `docs/` 下，随代码版本化

### Modified Capabilities
<!-- 无既有 spec 的需求发生变化。本次变更是开发流程 + 文档，不改变运行时行为。 -->

## Impact

- **新增文件**: `pyproject.toml`, `uv.lock`, `.python-version`, `docs/01_onboarding_windows.md`, `docs/01b_onboarding_mac.md`, `docs/02_architecture_tour.md`, `docs/03_ai_pipeline_explained.md`, `docs/04_daily_maintenance.md`, `docs/05_server_ops.md`, `docs/06_sql_server_guide.md`
- **修改文件**: `.gitignore`（补齐敏感与派生产物）；`README.md`（把启动命令从 `python -m uvicorn` 改为 `uv run uvicorn`，旧 `D:\26er\GdParse\src` 路径清理）
- **废弃文件**: `requirements.txt` 保留过渡期一版，最终由 uv 接管（不立刻删除，避免外部脚本引用断裂）
- **运行时代码**: 不改 `src/` 下任何业务代码；若发现 Windows 硬编码路径（如 `encoding_fix.py`）仅做最小修正
- **生产环境**: 不动。生产服务器 systemd unit 和 `/opt/gdparse/venv` 维持现状，本次变更与部署解耦
- **外部依赖**: 
  - Mac 本地需 `brew install msodbcsql18 unixodbc`（SQL Server ODBC 驱动）
  - Windows 同事需安装 "ODBC Driver 18 for SQL Server"（微软官方 msi）
  - 模型首次加载需联网（`HF_ENDPOINT=https://hf-mirror.com`），之后走本地缓存
- **敏感信息流**: SSH 密码、DeepSeek/Baichuan/Tavily API key 仅存在于本地和服务器的 `.env` 文件中，不进仓库、不进文档明文
