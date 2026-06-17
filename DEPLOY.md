# GdParse v3.9 部署指南

> **v3.9 关键变更（已有部署升级注意）**：
> - 新增 `insurance_hierarchy.match_confidence` 列 + `ck_insurance_label` CHECK 约束 → 必须跑 `python scripts/migrate_add_match_confidence.py`（幂等，重复运行安全）
> - `gdparse.service` 改 `--timeout 7200 --graceful-timeout 7200` → 需要 `sudo cp gdparse.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl restart gdparse`
> - 新部署（首次跑 `init_gdparse_db.py`）已包含上述 schema，无需额外 migrate

## 1. 系统架构

```
用户浏览器 (5人)
     │
     │ http://192.168.31.62:8889
     ▼
┌────────────────────────────────────────────────┐
│  192.168.31.62 (Linux / RTX 5880 Ada 48GB)     │
│                                                │
│  /opt/gdparse/          ← GdParse v3.9         │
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

## 2. 服务器资源需求

| 资源 | 要求 | 说明 |
|------|------|------|
| CPU | 4 核+ | gunicorn 4 workers |
| RAM | 2 GB（GdParse 独占） | BGE 模型 + Web 服务 |
| 磁盘 | ~1 GB | 源码 + venv + 模型缓存 + 日志 |
| 端口 | 8889 | HTTP 服务端口 |
| 网络 | 内网 192.168.31.x | 需访问 .142:1433 (SQL Server) 和 localhost:7687 (Neo4j) |
| 外网 | 需要 | DeepSeek API / Baichuan API / Tavily API (流水线依赖) |

## 3. 前置依赖

### 3.1 Python 3.8+

```bash
# 检查版本
python3 --version

# 如需安装 (Ubuntu)
sudo apt update && sudo apt install -y python3 python3-venv python3-pip
```

### 3.2 unixODBC 开发库

```bash
# Ubuntu/Debian
sudo apt install -y unixodbc-dev

# CentOS/RHEL
sudo yum install -y unixODBC-devel
```

### 3.3 Microsoft ODBC Driver 17

```bash
# Ubuntu (以 22.04 为例)
curl https://packages.microsoft.com/keys/microsoft.asc | sudo apt-key add -
curl https://packages.microsoft.com/config/ubuntu/$(lsb_release -rs)/prod.list | \
  sudo tee /etc/apt/sources.list.d/mssql-release.list
sudo apt update
sudo ACCEPT_EULA=Y apt install -y msodbcsql17

# 验证安装
odbcinst -q -d | grep "ODBC Driver 17"
```

### 3.4 gunicorn（pip 安装，部署脚本自动处理）

requirements.txt 中未包含 gunicorn，需手动添加或在 venv 中安装：

```bash
pip install gunicorn
```

## 4. 网络连通性验证

在 192.168.31.62 上逐项执行：

```bash
# 1. SQL Server
timeout 3 bash -c "echo > /dev/tcp/192.168.31.142/1433" && echo "✓ SQL Server 可达" || echo "✗ 不可达"

# 2. Neo4j (本机)
timeout 3 bash -c "echo > /dev/tcp/localhost/7687" && echo "✓ Neo4j 可达" || echo "✗ 不可达"

# 3. DeepSeek API (外网)
curl -sf --connect-timeout 5 https://api.deepseek.com && echo "✓ DeepSeek 可达" || echo "✗ 不可达"

# 4. Baichuan API (外网)
curl -sf --connect-timeout 5 https://api.baichuan-ai.com && echo "✓ Baichuan 可达" || echo "✗ 不可达"
```

## 5. 部署步骤

### 5.1 上传部署包

```bash
# 从开发机传输
scp gdparse-deploy-v3.3.tar.gz admin2@192.168.31.62:/tmp/

# 在服务器上解压
ssh admin2@192.168.31.62
cd /tmp
tar xzf gdparse-deploy-v3.3.tar.gz
```

### 5.2 执行部署脚本

```bash
cd /tmp/gdparse-deploy-v3.3
sudo bash deploy.sh
```

脚本将自动执行：
1. 环境检测（Python、ODBC 驱动）
2. 创建 `/opt/gdparse/` 目录并复制源码
3. 创建 Python venv 并安装依赖
4. 交互式生成 `.env`（需输入 API Key 和数据库密码）
5. 网络连通性检测
6. 初始化数据库（建表 + 创建 6 个用户）
7. 安装 systemd 服务并启动
8. 健康检查

### 5.3 手动部署（可选）

如果不使用一键脚本，按以下步骤手动操作：

```bash
# 1. 创建目录
sudo mkdir -p /opt/gdparse/logs
sudo chown -R admin2:admin2 /opt/gdparse

# 2. 复制文件
cp -r /tmp/gdparse-deploy-v3.3/src /opt/gdparse/
cp /tmp/gdparse-deploy-v3.3/requirements.txt /opt/gdparse/

# 3. 创建 venv
python3 -m venv /opt/gdparse/venv
/opt/gdparse/venv/bin/pip install -r /opt/gdparse/requirements.txt
/opt/gdparse/venv/bin/pip install gunicorn

# 4. 配置 .env
cp /tmp/gdparse-deploy-v3.3/.env.template /opt/gdparse/.env
vim /opt/gdparse/.env  # 填入实际的密码和 API Key
chmod 600 /opt/gdparse/.env

# 5. 初始化数据库（新部署）
cd /opt/gdparse/src
/opt/gdparse/venv/bin/python scripts/init_gdparse_db.py

# 5b. 已有 DB 升级到 v3.9（幂等，重复跑安全）
/opt/gdparse/venv/bin/python scripts/migrate_add_match_confidence.py
#   作用：ALTER TABLE insurance_hierarchy ADD match_confidence DECIMAL(5,2)
#         ADD CONSTRAINT ck_insurance_label CHECK (label IN (0,1,2))
#         从 guide_graphs.graph_data JSON 回填已有行的 match_confidence

# 6. 安装 systemd 服务
sudo cp /tmp/gdparse-deploy-v3.3/gdparse.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable gdparse
sudo systemctl start gdparse

# 7. 验证
curl http://localhost:8889/docs
```

## 6. 账号信息

| 用户名 | 初始密码 | 角色 | 说明 |
|--------|---------|------|------|
| admin | admin123 | admin | 管理员，可创建/管理用户 |
| editor1 | Editor@2026 | editor | 编辑，可编辑/保存/删除指南 |
| editor2 | Editor@2026 | editor | 编辑 |
| editor3 | Editor@2026 | editor | 编辑 |
| editor4 | Editor@2026 | editor | 编辑 |
| editor5 | Editor@2026 | editor | 编辑 |

> **安全提醒**：首次登录后建议修改默认密码。管理员可通过 API 修改用户密码。

## 7. 并发与连接池

| 组件 | 配置 | 说明 |
|------|------|------|
| gunicorn | 4 workers | 每个 worker 独立进程，UvicornWorker 支持 async |
| SQLAlchemy | pool_size=5, max_overflow=10 | 每个 worker 独立连接池，最多 20 个并发 DB 连接 |
| Neo4j | 按需同步 | 非实时，仅同步图谱时建连 |
| BGE 模型 | CPU 推理 | 每个 worker 独立加载，~200MB×4 ≈ 800MB |

## 8. 日常运维

```bash
# 查看服务状态
sudo systemctl status gdparse

# 查看实时日志
sudo journalctl -u gdparse -f

# 查看访问日志
tail -f /opt/gdparse/logs/access.log

# 查看错误日志
tail -f /opt/gdparse/logs/error.log

# 重启服务
sudo systemctl restart gdparse

# 停止服务
sudo systemctl stop gdparse

# 更新代码（不重建 venv）
cd /opt/gdparse
# 替换 src/ 目录后:
sudo systemctl restart gdparse
```

## 9. 常见问题

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| `pyodbc` 安装失败 | 缺少 unixODBC 头文件 | `apt install unixodbc-dev` 后重试 pip install |
| SQL Server 连接超时 | 防火墙或网络不通 | 检查 `telnet 192.168.31.142 1433` |
| `Can't open lib 'ODBC Driver 17'` | 驱动未安装 | 按 3.3 节安装 msodbcsql17 |
| Neo4j 连接被拒绝 | Neo4j 未启动 | `systemctl start neo4j`（同步功能可选） |
| DeepSeek API 超时 | 外网不通或 Key 无效 | 检查 `.env` 中的 DEEPSEEK_API_KEY |
| gunicorn worker 退出 | 内存不足 | 减少 workers 数或增加系统内存 |
| BGE 模型加载慢 | 首次启动需加载 ~220MB | 正常现象，约 10-30 秒 |
| `bcrypt` 报错 | 版本不兼容 | 确认 `bcrypt==4.0.1`（非 4.1+） |
| 端口 8889 被占用 | 其他进程占用 | `lsof -i :8889` 查看并处理 |
| `.env` 变量不生效 | dotenv 加载路径错误 | 确认 `.env` 在 `/opt/gdparse/` 下 |

## 10. 验证 Checklist

部署完成后逐项验证：

- [ ] `systemctl status gdparse` 显示 active (running)
- [ ] `curl http://localhost:8889/docs` 返回 HTML
- [ ] `curl http://localhost:8889/` 返回前端页面
- [ ] 浏览器打开 `http://192.168.31.62:8889` 显示登录页
- [ ] admin / admin123 登录成功
- [ ] editor1 / Editor@2026 登录成功
- [ ] 首页显示已有指南列表（如有）
- [ ] 点击指南卡片进入编辑页面
- [ ] 上传 PDF 触发流水线（需 DeepSeek API 可用）
- [ ] 保存编辑后的图谱
- [ ] 联网搜索功能正常（需 Tavily API 可用）
- [ ] `/opt/gdparse/logs/access.log` 有访问记录
