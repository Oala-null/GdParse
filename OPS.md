# GdParse v3.9 部署运维手册

> 本文档记录 GdParse 在生产环境的实际部署状态和日常运维操作。
> 首次部署日期: 2026-03-13
> 最近升级: 2026-05-12 (v3.8 → v3.9)

---

## 1. 生产环境概览

```
用户浏览器 (5人)
     │
     │ http://192.168.31.62:8889
     ▼
┌─────────────────────────────────────────────────────┐
│  192.168.31.62 (Ubuntu 24.10, RTX 5880 Ada 48GB)    │
│                                                     │
│  /opt/gdparse/            ← GdParse v3.9 (~530MB)   │
│    gunicorn :8889 (4 workers, ~308MB)               │
│    Python 3.12.7 venv                               │
│    BGE-small-zh (~220MB, CPU)                       │
│                                                     │
│  Neo4j :7687              ← 知识图谱 (可选)          │
│  sglang :30000            ← Zadig 专用 (互不干扰)    │
└─────────────────────────────┬───────────────────────┘
                              │ pyodbc + ODBC Driver 18
                              ▼
                 ┌─────────────────────────┐
                 │  192.168.31.142         │
                 │  SQL Server :1433       │
                 │  DB: GdParse            │
                 │  3表: users,            │
                 │    guide_graphs,        │
                 │    guide_edit_history   │
                 └─────────────────────────┘
```

## 2. 服务器信息

| 项目 | 值 |
|------|------|
| 主机 | 192.168.31.62 |
| OS | Ubuntu 24.10 (oracular), x86_64 |
| 内核 | 6.11.0-19-generic |
| GPU | NVIDIA RTX 5880 Ada 48GB |
| SSH | `ssh admin2@192.168.31.62` |
| Python | 3.12.7 |
| ODBC | ODBC Driver 18 for SQL Server |

## 3. 文件布局

```
/opt/gdparse/
├── .env                    # 环境变量 (权限 600, 含 API Key)
├── requirements.txt        # Python 依赖清单
├── venv/                   # Python 虚拟环境
├── logs/
│   ├── access.log          # gunicorn 访问日志
│   └── error.log           # gunicorn 错误日志
└── src/
    ├── api/                # FastAPI 后端
    ├── base_db/            # 医保编码基础库 (流水线用)
    ├── cache/              # BGE 模型 + 向量缓存
    ├── config/             # LLM API 配置
    ├── parsers/            # PDF 解析器
    ├── scripts/            # 工具脚本 (init_gdparse_db, import_catalog_to_sql)
    ├── skills/             # LLM Prompt 模板 (Stage 1/1.5/2/3, 必须部署)
    ├── tool/               # 流水线工具
    └── web/                # 前端 SPA
```

## 4. systemd 服务

服务文件: `/etc/systemd/system/gdparse.service`

```ini
[Service]
Type=simple
User=admin2
WorkingDirectory=/opt/gdparse/src
EnvironmentFile=/opt/gdparse/.env
ExecStart=/opt/gdparse/venv/bin/gunicorn api.main:app \
  -w 4 -k uvicorn.workers.UvicornWorker \
  -b 0.0.0.0:8889 \
  --access-logfile /opt/gdparse/logs/access.log \
  --error-logfile /opt/gdparse/logs/error.log \
  --timeout 7200 \
  --graceful-timeout 7200
Restart=on-failure
RestartSec=5
```

> **v3.9**: `--timeout` 从 600 调到 7200，与流水线可能运行 >1 小时对齐；`--graceful-timeout` 同步，避免重启时 worker 被强杀。

## 5. 日常运维命令

```bash
# 查看服务状态
sudo systemctl status gdparse

# 查看实时日志
sudo journalctl -u gdparse -f

# 查看访问/错误日志
tail -f /opt/gdparse/logs/access.log
tail -f /opt/gdparse/logs/error.log

# 重启服务
sudo systemctl restart gdparse

# 停止服务
sudo systemctl stop gdparse

# 启动服务
sudo systemctl start gdparse

# 查看磁盘占用
du -sh /opt/gdparse/

# 查看端口监听
ss -tlnp | grep 8889

# 查看进程内存
ps aux | grep gunicorn
```

## 6. 代码更新流程

### 6.1 从开发机推送更新

```bash
# 在开发机 (Windows)
# 方法一: 用 deploy_remote.py 全量部署
python deploy_remote.py

# 方法二: 手动 SCP 替换 src/
scp -r GdParse/src admin2@192.168.31.62:/opt/gdparse/

# 在服务器上重启
ssh admin2@192.168.31.62
sudo systemctl restart gdparse
```

### 6.2 仅更新前端

```bash
scp src/web/index.html admin2@192.168.31.62:/opt/gdparse/src/web/
ssh admin2@192.168.31.62 "sudo systemctl restart gdparse"
```

### 6.3 更新依赖

```bash
# 在服务器上
scp requirements.txt admin2@192.168.31.62:/opt/gdparse/
ssh admin2@192.168.31.62
/opt/gdparse/venv/bin/pip install -r /opt/gdparse/requirements.txt
sudo systemctl restart gdparse
```

## 7. 环境变量 (.env)

文件路径: `/opt/gdparse/.env` (权限 600)

| 变量 | 说明 | 示例 |
|------|------|------|
| `GDPARSE_DB_SERVER` | SQL Server 地址 | `192.168.31.142,1433` |
| `GDPARSE_DB_NAME` | 数据库名 | `GdParse` |
| `GDPARSE_DB_USER` | 数据库用户 | `machendong` |
| `GDPARSE_DB_PASSWORD` | 数据库密码 | *(已配置)* |
| `GDPARSE_DB_DRIVER` | ODBC 驱动名 | `ODBC Driver 18 for SQL Server` |
| `NEO4J_URI` | Neo4j 连接地址 | `bolt://192.168.31.62:7687` |
| `NEO4J_USER` | Neo4j 用户 | `neo4j` |
| `NEO4J_PASSWORD` | Neo4j 密码 | *(已配置)* |
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 | *(已配置, Stage 1 用)* |
| `BAICHUAN_API_KEY` | Baichuan API 密钥 | *(已配置, Stage 1.5 用)* |
| `TAVILY_API_KEY` | Tavily 搜索密钥 | *(已配置)* |
| `KIMI_API_KEY` | Kimi 备选 LLM | *(已配置)* |

修改 `.env` 后需重启服务生效: `sudo systemctl restart gdparse`

## 8. 账号管理

### 初始账号

| 用户名 | 初始密码 | 角色 | 权限 |
|--------|---------|------|------|
| admin | admin123 | admin | 全部操作 + 用户管理 |
| editor1 | Editor@2026 | editor | 编辑/保存/删除/重命名指南 |
| editor2 | Editor@2026 | editor | 同上 |
| editor3 | Editor@2026 | editor | 同上 |
| editor4 | Editor@2026 | editor | 同上 |
| editor5 | Editor@2026 | editor | 同上 |

### 通过 API 创建新用户

```bash
# 先获取 admin token
TOKEN=$(curl -sf -X POST http://localhost:8889/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# 创建用户
curl -X POST http://localhost:8889/api/auth/users \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"username":"newuser","password":"NewPass@2026","role":"editor"}'
```

## 9. 网络连通性检查

```bash
# SQL Server
timeout 3 bash -c "echo > /dev/tcp/192.168.31.142/1433" && echo "OK" || echo "FAIL"

# Neo4j
timeout 3 bash -c "echo > /dev/tcp/localhost/7687" && echo "OK" || echo "FAIL"

# DeepSeek API (外网)
curl -sf --connect-timeout 5 https://api.deepseek.com && echo "OK" || echo "FAIL"

# Baichuan API (外网)
curl -sf --connect-timeout 5 https://api.baichuan-ai.com && echo "OK" || echo "FAIL"

# 健康检查接口
curl -sf http://localhost:8889/docs -o /dev/null && echo "API OK" || echo "API FAIL"
curl -sf http://localhost:8889/ -o /dev/null && echo "SPA OK" || echo "SPA FAIL"
```

## 10. 并发与资源

| 组件 | 配置 | 资源占用 |
|------|------|---------|
| gunicorn | 4 workers (UvicornWorker) | ~308MB 总计 |
| SQLAlchemy | pool_size=5, max_overflow=10 | 每 worker 独立连接池 |
| Neo4j | 按需连接 | 仅同步时建连 |
| BGE 模型 | CPU 推理 | ~220MB × 4 workers |

## 11. 日志管理

日志文件不会自动轮转。建议配置 logrotate:

```bash
sudo tee /etc/logrotate.d/gdparse << 'EOF'
/opt/gdparse/logs/*.log {
    daily
    rotate 14
    compress
    missingok
    notifempty
    postrotate
        systemctl restart gdparse
    endscript
}
EOF
```

## 12. 故障排查

### 服务启动失败

```bash
# 查看详细错误
sudo journalctl -u gdparse -n 50 --no-pager

# 手动启动测试
cd /opt/gdparse/src
/opt/gdparse/venv/bin/python -m uvicorn api.main:app --port 8889
```

### 常见问题

| 问题 | 原因 | 解决 |
|------|------|------|
| `Can't open lib 'ODBC Driver 17'` | 环境变量未更新 | 确认 `.env` 中 `GDPARSE_DB_DRIVER=ODBC Driver 18 for SQL Server` |
| `libodbc.so.2: cannot open` | unixodbc 未安装 | `sudo apt install unixodbc unixodbc-dev` |
| SQL Server 连接超时 | 网络不通 | `timeout 3 bash -c "echo > /dev/tcp/192.168.31.142/1433"` |
| pyodbc 安装失败 | 缺少 C 编译头文件 | `sudo apt install unixodbc-dev` |
| Neo4j 连接被拒绝 | Neo4j 未启动 | `sudo systemctl start neo4j` (同步功能可选) |
| DeepSeek API 超时 | 外网不通或 Key 无效 | 检查 `.env` 中 DEEPSEEK_API_KEY |
| gunicorn worker 退出 | 内存不足 | 减少 workers 数 (`-w 2`) |
| BGE 模型加载慢 | 首次启动加载 ~220MB | 正常现象，约 10-30 秒 |
| bcrypt 报错 | 版本不兼容 | 必须 `bcrypt==4.0.1` |
| 端口 8889 被占用 | 其他进程 | `lsof -i :8889` 查看并处理 |
| msodbcsql17 安装失败 | Ubuntu 24.10 不支持 | 改用 msodbcsql18 + 更新 .env |
| 流水线孤儿（SSE 断开 DB 不入库） | 已在 v3.9 修复（`_run_pipeline(persist_to_db=True)` 内部入库） | 跑过 v3.9 升级即可。回归方式见下"流水线诊断" |
| label 列约束失败 (INSERT 拒绝) | `CHECK (label IN (0,1,2))` 拦截 | 检查写入的值；前端只发 0/1/2，越界值通常是手工 SQL 操作误用 |
| 医保表前端缺"置信度"列 | DB 未升级到 v3.9 | 跑 `migrate_add_match_confidence.py` |

## 13. 备份与恢复

### 备份

```bash
# 备份数据库 (在 SQL Server 主机上)
# 数据存储在 192.168.31.142 的 SQL Server 中，按 DBA 流程备份

# 备份指南文件 (在应用服务器上)
tar czf /tmp/gdparse-backup-$(date +%Y%m%d).tar.gz \
  /opt/gdparse/src/result/ \
  /opt/gdparse/src/pdf_result/ \
  /opt/gdparse/.env
```

### 恢复

```bash
# 重新部署
tar xzf gdparse-deploy-v3.3.tar.gz -C /tmp/
cd /tmp/gdparse-deploy-v3.3
sudo bash deploy.sh

# 恢复指南文件
tar xzf gdparse-backup-YYYYMMDD.tar.gz -C /
sudo systemctl restart gdparse
```

## 14. 重新部署 (从零开始)

如需在新机器或清空重装:

```bash
# 1. 前置依赖
sudo apt update && sudo apt install -y python3 python3-venv python3-pip unixodbc unixodbc-dev

# 2. 安装 ODBC Driver 18
curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | sudo gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg --yes
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/ubuntu/24.04/prod noble main" | sudo tee /etc/apt/sources.list.d/mssql-release.list
sudo apt update && sudo ACCEPT_EULA=Y apt install -y msodbcsql18

# 3. 上传并解压部署包
scp gdparse-deploy-v3.3.tar.gz admin2@<新服务器>:/tmp/
ssh admin2@<新服务器>
cd /tmp && tar xzf gdparse-deploy-v3.3.tar.gz

# 4. 部署
cd gdparse-deploy-v3.3 && sudo bash deploy.sh

# 5. 如果提示 ODBC Driver 17 找不到，修改 .env
sed -i 's/ODBC Driver 17/ODBC Driver 18/' /opt/gdparse/.env
sudo systemctl restart gdparse
```

## 15. 验证 Checklist

部署或更新后逐项验证:

- [ ] `sudo systemctl status gdparse` 显示 active (running)
- [ ] `curl http://localhost:8889/docs` 返回 HTML
- [ ] `curl http://localhost:8889/` 返回前端页面
- [ ] 浏览器打开 `http://192.168.31.62:8889` 显示登录页
- [ ] admin / admin123 登录成功
- [ ] editor1 / Editor@2026 登录成功
- [ ] 首页显示已有指南列表
- [ ] 点击指南卡片进入编辑页面
- [ ] 上传 PDF 触发流水线 (需 DeepSeek API)
- [ ] 保存编辑后的图谱
- [ ] 联网搜索功能正常 (需 Tavily API)
- [ ] `/opt/gdparse/logs/access.log` 有访问记录
- [ ] **(v3.9)** `curl http://localhost:8889/api/graph/load_full?disease=<已有指南>` 返回含 `insurance_hierarchy[]` 的 JSON
- [ ] **(v3.9)** `curl http://localhost:8889/api/insurance/<已有指南>` 行里有 `match_confidence` 字段
- [ ] **(v3.9)** 前端详情页切到"医保层级" tab 应零延迟（命中 load_full 缓存）；表格右侧有"置信度"列（绿/黄/红）
- [ ] **(v3.9)** 前端图谱 tab 按 `Ctrl+F` 弹搜索框，输入关键字命中末级节点，`Enter` 跳下一条，`Esc` 清空
- [ ] **(v3.9)** SSE 流水线 Stage 1.5/2 期间有 `[N/M]` 实时进度，不再只是计时
- [ ] **(v3.9)** SSE 中途断开后流水线仍会自动入库（用 oneliner 验证 ver+1, by=pipeline，见下 §16）

## 16. v3.9 升级与回归

### 16.1 升级到 v3.9 (从 v3.8/旧版)

```bash
# 1. 备份当前 src（万一回滚）
ssh admin2@192.168.31.62 'STAMP=$(date +%Y%m%d_%H%M%S); cp -r /opt/gdparse/src /opt/gdparse/_backup_$STAMP'

# 2. SCP 改动文件（开发机）
cd /Users/shane/26er/GdParse
scp src/api/routers/{graph,pipeline,insurance}.py admin2@192.168.31.62:/opt/gdparse/src/api/routers/
scp src/api/services/insurance_service.py admin2@192.168.31.62:/opt/gdparse/src/api/services/
scp src/tool/run_full_pipeline.py admin2@192.168.31.62:/opt/gdparse/src/tool/
scp src/web/index.html admin2@192.168.31.62:/opt/gdparse/src/web/
scp src/scripts/{init_gdparse_db,migrate_add_match_confidence}.py admin2@192.168.31.62:/opt/gdparse/src/scripts/
scp gdparse.service admin2@192.168.31.62:/tmp/gdparse.service

# 3. 跑 DB 迁移（幂等）
ssh admin2@192.168.31.62 'cd /opt/gdparse/src && \
  set -a; source /opt/gdparse/.env; set +a; \
  /opt/gdparse/venv/bin/python scripts/migrate_add_match_confidence.py'

# 4. 替换 systemd unit + 重启（需 sudo）
ssh -t admin2@192.168.31.62 'sudo install -o root -g root -m 644 /tmp/gdparse.service /etc/systemd/system/gdparse.service && \
  sudo systemctl daemon-reload && \
  sudo systemctl restart gdparse && \
  sleep 3 && systemctl is-active gdparse'

# 5. 验证 schema
ssh admin2@192.168.31.62 'cd /opt/gdparse/src && \
  set -a; source /opt/gdparse/.env; set +a; \
  /opt/gdparse/venv/bin/python -c "
import sys; sys.path.insert(0, \".\")
from api.services.db_service import get_connection
from sqlalchemy import text
with get_connection() as conn:
    col = conn.execute(text(\"SELECT DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME=\x27insurance_hierarchy\x27 AND COLUMN_NAME=\x27match_confidence\x27\")).fetchone()
    chk = conn.execute(text(\"SELECT name FROM sys.check_constraints WHERE name=\x27ck_insurance_label\x27\")).fetchone()
    print(\"match_confidence:\", col[0] if col else \"MISSING\")
    print(\"ck_insurance_label:\", chk.name if chk else \"MISSING\")
"'
```

### 16.2 SSE 流水线诊断

```bash
# 实时跟读日志
ssh admin2@192.168.31.62 'journalctl -u gdparse -f -n 30'

# 一句话状态（开发机本地 alias gd-status 也可）
ssh admin2@192.168.31.62 'bash -s' <<'EOF'
ps -eo pcpu,pmem,etime,pid,cmd --sort=-pcpu | grep "gunicorn api.main:app" | grep -v grep | head -1
journalctl -u gdparse --since "2 hour ago" --no-pager | grep -E "全流水线重跑:|展开完成|Stage 2|流水线完成!" | tail -6
echo "已匹配子项: $(journalctl -u gdparse --since "2 hour ago" --no-pager | grep -c "→ ")"
EOF
```

### 16.3 验证 SSE 断开仍能入库

v3.9 修复了流水线孤儿 bug。验证方式（任选其一）：

**方式 A — 真实回归**：浏览器跑流水线，刷新页面（断 SSE），等流水线在后台跑完（journal 出现 `流水线完成!`），查 DB：

```bash
ssh admin2@192.168.31.62 'cd /opt/gdparse/src && set -a; source /opt/gdparse/.env; set +a; \
  /opt/gdparse/venv/bin/python -c "
import sys; sys.path.insert(0, \".\")
from api.services.db_service import get_connection
from sqlalchemy import text
DISEASE = \"甲状腺癌诊疗指南\"  # 改成你跑的指南
with get_connection() as conn:
    g = conn.execute(text(\"SELECT version, updated_by, updated_at FROM guide_graphs WHERE disease_name=:d\"), {\"d\":DISEASE}).fetchone()
    i = conn.execute(text(\"SELECT COUNT(*) AS n, MAX(updated_at) AS upd FROM insurance_hierarchy WHERE disease_name=:d\"), {\"d\":DISEASE}).fetchone()
    print(f\"guide_graphs:        ver={g.version} by={g.updated_by} at={g.updated_at}\")
    print(f\"insurance_hierarchy: rows={i.n} latest={i.upd}\")
"'
```

期望：`by=pipeline` 且 `updated_at` 是流水线完成时间。如果 `by=manual-recover` 或更早时间，说明回归失败。

**方式 B — 模拟回归（短）**：curl 触发流水线，30s 后超时断开，等流水线跑完。详见 README "版本历史 → v3.9"。
