## 1. 创建部署包目录结构

- [x] 1.1 创建 `gdparse-deploy-v3.3/` 打包脚本 `pack.sh`，自动从项目中复制必需文件、排除开发文件
- [x] 1.2 复制核心源码：`src/api/`、`src/parsers/`、`src/config/`、`src/tool/`、`src/web/`、`src/scripts/`
- [x] 1.3 复制数据文件：`src/base_db/med_all.xlsx`、`src/base_db/svc_all.xlsx`
- [x] 1.4 复制模型缓存：`src/cache/sentence_transformers/`、`src/cache/svc_vectors.pkl`
- [x] 1.5 创建空的运行时目录：`src/pdf_source/`、`src/pdf_result/`、`src/result/`、`logs/`
- [x] 1.6 复制 `requirements.txt` 到部署包根目录
- [x] 1.7 清理所有 `__pycache__/`、`*.pyc`、`~$*.xlsx` 临时文件

## 2. 创建 .env.template

- [x] 2.1 基于现有 `.env` 生成 `.env.template`，所有 API Key 替换为占位符 `<替换为实际值>`
- [x] 2.2 补充 SQL Server 环境变量（`GDPARSE_DB_SERVER`、`GDPARSE_DB_NAME` 等）
- [x] 2.3 补充 Neo4j 环境变量（`NEO4J_URI`、`NEO4J_USER`、`NEO4J_PASSWORD`）
- [x] 2.4 添加中文注释说明每个变量的用途和获取方式

## 3. 修改 init_gdparse_db.py 支持批量建用户

- [x] 3.1 在脚本中增加 `INITIAL_EDITORS` 列表（editor1-5，统一初始密码 `Editor@2026`）
- [x] 3.2 建表后自动创建 admin + 5 个 editor 账号（跳过已存在的用户）
- [x] 3.3 打印创建结果摘要（成功/跳过/失败）
- [x] 3.4 验证：本地运行脚本确认 6 个账号正确入库

## 4. 创建 deploy.sh 一键部署脚本

- [x] 4.1 环境检测：Python 版本、unixODBC、msodbcsql17 是否已安装
- [x] 4.2 创建 Python venv：`/opt/gdparse/venv/`
- [x] 4.3 安装依赖：`pip install -r requirements.txt`
- [x] 4.4 从 `.env.template` 交互式生成 `.env`（提示用户输入各 API Key）
- [x] 4.5 网络连通性检测：telnet SQL Server:1433、Neo4j:7687、curl api.deepseek.com
- [x] 4.6 执行 `init_gdparse_db.py` 初始化数据库和用户
- [x] 4.7 安装 systemd 服务并启动
- [x] 4.8 健康检查：curl http://localhost:8889/docs 确认服务响应

## 5. 创建 systemd 服务文件

- [x] 5.1 编写 `gdparse.service`：gunicorn 4 workers + uvicorn worker class
- [x] 5.2 配置 WorkingDirectory、EnvironmentFile、日志路径
- [x] 5.3 配置 Restart=on-failure、After=network.target neo4j.service

## 6. 编写 DEPLOY.md 部署文档

- [x] 6.1 系统架构图（ASCII 拓扑：浏览器 → 62服务器 → 142数据库）
- [x] 6.2 服务器资源需求表（CPU/RAM/磁盘/端口/网络）
- [x] 6.3 前置依赖安装指令（Python 3.8+、unixODBC、msodbcsql17 的 apt/yum 命令）
- [x] 6.4 网络连通性验证命令（telnet/curl 逐项检查）
- [x] 6.5 分步部署操作（上传 → deploy.sh → 验证）
- [x] 6.6 账号信息表（admin + 5 editor 的用户名/初始密码/角色）
- [x] 6.7 并发与连接池说明（SQL Server pool_size=5、max_overflow=10、Neo4j 按需同步）
- [x] 6.8 日常运维命令（启停服务、查看日志、重启、更新代码）
- [x] 6.9 常见问题排查表（ODBC 连接失败、Neo4j 拒绝连接、API Key 无效等）
- [x] 6.10 验证 Checklist（12 项逐项打勾确认）

## 7. 生产化配置调整

- [x] 7.1 检查 `api/main.py` 的 CORS 配置，添加注释说明生产环境可收窄（内网环境保持 `*` 可接受）
- [x] 7.2 确认 `.env` 中的数据库连接参数通过环境变量覆盖硬编码默认值
- [x] 7.3 确认 `db_service.py` 和 `neo4j_service.py` 的环境变量读取逻辑正确

## 8. 打包与验证

- [x] 8.1 执行 `pack.sh` 生成 `gdparse-deploy-v3.3/` 目录
- [x] 8.2 验证部署包文件完整性（核心文件均存在、无 __pycache__、无 API Key 泄露）
- [x] 8.3 压缩为 `gdparse-deploy-v3.3.tar.gz`
- [x] 8.4 记录最终包大小和文件数
