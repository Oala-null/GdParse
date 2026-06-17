## Why

GdParse v3.3 目前运行在开发机（Windows）上，无法供团队使用。需要将其部署到公司内网的 Linux 服务器（192.168.31.62），对接已有的 SQL Server（192.168.31.142）和 Neo4j（192.168.31.62 本机），实现 5 人同时使用的生产环境。

部署涉及三个核心工作：
1. **打包**：从开发仓库中提取部署必需文件，去掉测试/缓存/开发脚本，生成干净的部署包
2. **部署文档**：输出一份完整的 DEPLOY.md 供运维同事评审和执行，覆盖环境准备、依赖安装、服务配置
3. **部署脚本**：一键 deploy.sh 自动化 venv 创建、依赖安装、数据库初始化、账号创建、服务启动

## What Changes

### 部署包打包
- 创建 `gdparse-deploy-v3.3/` 目录，只包含生产必需文件
- 排除 `__pycache__/`、`openspec/`、`tests/`、`result/`（运行时数据）、Excel 临时文件
- 保留 `cache/sentence_transformers/`（BGE 模型，避免服务器首次下载）
- 生成 `.env.template`（去掉真实 API Key，加注释说明）

### 数据库初始化增强
- 修改 `init_gdparse_db.py` 支持批量创建 5 个 editor 账号
- 账号列表可通过配置或脚本参数指定

### 部署文档 DEPLOY.md
- 系统架构图（三台服务器拓扑）
- 服务器资源需求（CPU/RAM/磁盘/端口）
- 前置依赖清单（Python 3.8+、unixODBC、msodbcsql17）
- 网络连通性验证步骤
- 分步部署指令
- 验证 Checklist
- 并发与连接池说明

### 部署脚本 deploy.sh
- 自动创建 Python venv（独立于 sglang_env）
- 安装 requirements.txt
- 从 `.env.template` 生成 `.env`（交互式填入 API Key）
- 执行 `init_gdparse_db.py`
- 生成 systemd service 文件
- 启动服务并验证健康

### 生产化配置
- CORS 收窄为内网 IP 段
- gunicorn 多 worker 配置（4 workers）
- systemd 开机自启
- 日志输出到文件

## Capabilities

### New Capabilities
- `deploy-package`: 干净的部署包，只含生产必需文件
- `deploy-docs`: DEPLOY.md 部署说明文档
- `deploy-script`: deploy.sh 一键部署脚本
- `systemd-service`: systemd 服务配置，开机自启 + 进程守护
- `batch-user-init`: 批量创建 editor 账号

### Modified Capabilities
- `auth-init`: init_gdparse_db.py 增强，支持批量建用户

## Impact

- **新增文件**：`DEPLOY.md`、`deploy.sh`、`gdparse.service`（systemd 单元文件）、`.env.template`
- **修改文件**：`src/scripts/init_gdparse_db.py`（增加批量用户创建）
- **API 变更**：无
- **数据库变更**：无 schema 变更，仅增加 5 条 users 记录

## 部署拓扑

```
用户浏览器 (5人)
     │
     │ http://192.168.31.62:8889
     ▼
┌────────────────────────────────────────────────┐
│  192.168.31.62 (Linux / RTX 5880 Ada 48GB)     │
│                                                │
│  /opt/gdparse/          ← GdParse v3.3 (新)    │
│    gunicorn :8889 (4 workers)                  │
│    venv 独立于 sglang_env                       │
│    BGE-small-zh (~220MB, CPU)                  │
│    内存占用: ~2GB                               │
│                                                │
│  Neo4j :7687            ← 已有                  │
│  sglang :30000          ← 已有 (Zadig, 互不干扰)│
└───────────────────────────┬────────────────────┘
                            │ pyodbc (内网)
                            ▼
               ┌─────────────────────────┐
               │  192.168.31.142         │
               │  SQL Server :1433       │
               │  DB: GdParse (3张表)    │
               └─────────────────────────┘
```
