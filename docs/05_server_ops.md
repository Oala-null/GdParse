# 05 · 服务器运维

| 项目 | 值 |
|---|---|
| 适用读者 | 需要 SSH 上服务器、查日志、重启服务、回滚的人 |
| 读完你能做到 | 半夜被告警叫起来能独立处理"服务挂了" |
| 最后验证 | 2026-05-12（v3.9）|

---

## 0. 服务器一览

| 项 | 值 |
|---|---|
| 主机 | `192.168.31.62`（内网） / `gdparse.jynmed.com`（外网） |
| OS | Ubuntu 24.10 |
| 显卡 | RTX 5880 Ada 48GB |
| SSH 用户 | `admin2` |
| SSH 密码 | `<本地 src/.env 的 GDPARSE_SSH_PASSWORD，向 Shane 索取>` |
| 部署路径 | `/opt/gdparse/` |
| 服务名 | `gdparse`（systemd） |
| 生产 venv | `/opt/gdparse/venv`（注意：**不是** uv 创建的 .venv，是老 pip venv） |
| 端口 | 8889 |
| 日志 | `/opt/gdparse/logs/{access,error}.log` |
| gunicorn 配置 | 4 workers, `--timeout 7200 --graceful-timeout 7200`（v3.9 起对齐到流水线 >1 小时的实际工作量） |

> ⚠️ **生产 venv 与本地 .venv 不一致**：本次 v3.8 uv 迁移**只动开发侧**，生产仍是 `pip install -r requirements.txt` 装的旧 venv。要给生产升包请走 `scripts/deploy_to_prod.py`，别手动 `pip` 上去。

---

## 1. SSH 登录

```bash
ssh admin2@192.168.31.62
# 密码：本地 .env 的 GDPARSE_SSH_PASSWORD
```

> 想免密：`ssh-copy-id admin2@192.168.31.62`，然后以后直接 `ssh admin2@192.168.31.62`。

---

## 2. 用 Python 脚本登录（复用 deploy_to_prod 的方式）

```python
import os
import paramiko
from getpass import getpass

password = os.environ.get("GDPARSE_SSH_PASSWORD") or getpass("admin2@192.168.31.62 密码: ")

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect("192.168.31.62", port=22, username="admin2", password=password)

stdin, stdout, stderr = ssh.exec_command("sudo -S systemctl status gdparse")
stdin.write(password + "\n"); stdin.flush()
print(stdout.read().decode())

ssh.close()
```

---

## 3. systemctl 五件套

```bash
# 看状态
sudo systemctl status gdparse

# 启动 / 停止 / 重启
sudo systemctl start gdparse
sudo systemctl stop gdparse
sudo systemctl restart gdparse

# 看实时日志
sudo journalctl -u gdparse -f
# 看最近 200 行
sudo journalctl -u gdparse -n 200
```

**判断服务健康**：
- `systemctl status` 输出 `active (running)` ≈ OK
- `curl http://localhost:8000/api/graph/list` 返回 JSON ≈ 业务通
- 同时看 `error.log` 最近几分钟有无 `ERROR` 行

---

## 4. 日志位置

| 文件 | 内容 |
|---|---|
| `/opt/gdparse/logs/access.log` | gunicorn 访问日志（每条 HTTP 请求一行） |
| `/opt/gdparse/logs/error.log` | gunicorn 错误日志（应用 traceback、worker crash） |
| `journalctl -u gdparse` | systemd 接管的 stdout/stderr（启动失败看这） |

**常用快捷查询**：

```bash
# 最近 100 条错误
tail -n 100 /opt/gdparse/logs/error.log

# 实时盯
tail -f /opt/gdparse/logs/error.log

# 找今天的 5xx
grep " 5[0-9][0-9] " /opt/gdparse/logs/access.log | grep "$(date +%d/%b/%Y)"
```

---

## 5. 部署脚本 `scripts/deploy_to_prod.py`

本地跑（**不在服务器上**），用 paramiko SFTP+SSH 把代码推上去 + 重启服务。

```bash
cd /Users/shane/26er/GdParse
uv run python src/scripts/deploy_to_prod.py
```

常用参数：

| 参数 | 用途 |
|---|---|
| `--password <pwd>` | SSH 密码（不传则交互输入） |
| `--skip-gcd-data` | **日常都要加**。跳过 `base_db/gcd/routes/`（330MB），那是年度更新的静态数据，不需要每次推 |
| `--init-db` | 执行 `init_gdparse_db.py`，**只在新建表时用** |

**典型部署流程**：

```bash
# 改完代码、本地测过
GDPARSE_SSH_PASSWORD=<pwd> \
  uv run python src/scripts/deploy_to_prod.py --skip-gcd-data
# 脚本会：上传 src/ → 重启 gdparse → 等启动健康
```

---

## 6. 回滚

### 6a. 紧急回滚（已部署的代码有问题）

```bash
ssh admin2@192.168.31.62
cd /opt/gdparse
# 1) 看历史
ls -la backup/   # deploy 脚本应当备份的位置（如有）

# 2) 没有备份就 git reset：
git log --oneline -10
git reset --hard <上一个稳定 commit>
sudo systemctl restart gdparse
```

### 6b. 数据库结构回滚

DDL 变更（`init_gdparse_db.py`）只 `CREATE TABLE IF NOT EXISTS`，**不会自动 drop**。如果某次新加的列出问题，手动 `ALTER TABLE ... DROP COLUMN`，再回退代码。

### 6c. 完整回滚（最坏情况）

```bash
# 服务器上
sudo systemctl stop gdparse
sudo cp -r /opt/gdparse_backup_<date> /opt/gdparse  # 假设留了备份
sudo systemctl start gdparse
```

---

## 7. 生产访问入口

| 入口 | URL |
|---|---|
| 外网 | http://gdparse.jynmed.com:8000/ |
| 内网（公司） | http://192.168.31.62:8000/ |
| API 文档 | http://192.168.31.62:8000/docs |
| 工作站 | http://192.168.31.62:8000/（前端 SPA） |

---

## 8. 健康检查清单（半夜被叫起来时按顺序走）

```bash
# 1. 服务在跑吗
sudo systemctl status gdparse | head -20

# 2. 端口通吗
curl -I http://localhost:8889/api/graph/list

# 3. 数据库通吗
sqlcmd -S 192.168.31.142 -d GdParse -U machendong -P "<pwd>" -Q "SELECT TOP 1 disease_name FROM guide_graphs"

# 4. 最近的错误
sudo tail -n 50 /opt/gdparse/logs/error.log

# 5. 显存够吗（reranker 跑在 GPU 上）
nvidia-smi

# 6. 磁盘够吗
df -h /opt

# 7.（v3.9）数据库 schema 是否升级
ssh admin2@192.168.31.62 'cd /opt/gdparse/src && set -a; source /opt/gdparse/.env; set +a; \
  /opt/gdparse/venv/bin/python -c "
import sys; sys.path.insert(0, \".\")
from api.services.db_service import get_connection
from sqlalchemy import text
with get_connection() as conn:
    col = conn.execute(text(\"SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME=\x27insurance_hierarchy\x27 AND COLUMN_NAME=\x27match_confidence\x27\")).fetchone()
    chk = conn.execute(text(\"SELECT 1 FROM sys.check_constraints WHERE name=\x27ck_insurance_label\x27\")).fetchone()
    print(\"v3.9 schema:\", \"OK\" if (col and chk) else \"MISSING - 跑 migrate_add_match_confidence.py\")
"'
```

任何一步红灯，对应的章节去查：1→ §3 systemctl；2/4 → §4 日志；3 → `docs/06_sql_server_guide.md`；7 → 参见 `OPS.md §16.1`。

---

## 9. 常见坑

| 现象 | 原因 | 解 |
|---|---|---|
| `502 Bad Gateway` | gunicorn worker 全挂了 | 看 `error.log` 最近 stack；多半是 OOM 或 import error；`systemctl restart` |
| 流水线跑到一半断 | gunicorn timeout（v3.9 起 7200s，应当够） | 检查 `/etc/systemd/system/gdparse.service` 是否真的是 `--timeout 7200`；老 unit 可能还是 600 |
| `paddleocr` import 失败 | 模型没装齐 | `~/.paddleocr/whl/` 看完整性，重启 |
| GPU 跑不起来 | `nvcc` 缺失 | `apt install cuda-nvcc-12-8` + `CUDA_HOME=/usr/local/cuda` |
| 部署脚本上传卡住 | SFTP 大文件超时 | 加 `--skip-gcd-data` 跳 330MB |
| 用户报"前端转圈不入库" | v3.8 及之前 SSE 断开导致流水线孤儿；v3.9 已修 | 确认服务运行的是 v3.9（`run_pipeline` 签名含 `persist_to_db`），跑 OPS.md §16.3 验证 |
| `INSERT into insurance_hierarchy ... CHECK constraint` | v3.9 `ck_insurance_label` 拦截 label > 2 | 检查写入值；前端只发 0/1/2，越界值通常是手工 SQL |
