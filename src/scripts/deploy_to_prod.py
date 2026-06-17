#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
部署脚本：通过 paramiko SFTP + SSH 部署到生产服务器

用法：
  cd GdParse/src
  python scripts/deploy_to_prod.py                           # 全量部署（含 GCD 数据）
  python scripts/deploy_to_prod.py --skip-gcd-data           # 日常部署（跳过 routes/）
  python scripts/deploy_to_prod.py --init-db                 # 首次部署新表
  python scripts/deploy_to_prod.py --skip-import             # 跳过 SQL 导入
  python scripts/deploy_to_prod.py --skip-restart            # 跳过服务重启
"""

import argparse
import getpass
import os
import sys

# Windows UTF-8 修复
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

try:
    import paramiko
except ImportError:
    print("错误: 请安装 paramiko: pip install paramiko")
    sys.exit(1)

# ── 配置 ──
PROD_HOST = "192.168.31.62"
PROD_PORT = 22
PROD_USER = "admin2"
REMOTE_BASE = "/opt/gdparse"
SERVICE_NAME = "gdparse"
HEALTH_URL = "http://localhost:8889/api/graph/list"

# ── 需要上传的文件（相对于 src/ 目录）──
DEPLOY_FILES = [
    "base_db/核心码映射icd.xlsx",
    "base_db/icd10_dict.xlsx",
    "base_db/mapping_icd9.csv",
    "base_db/gcd/icd10_to_dip.json",
    "base_db/gcd/dip_index.json",
    "base_db/gcd/VERSION.txt",
    "tool/candidate_builder.py",
    "tool/treatment_matcher.py",
    "tool/term_expander.py",
    "tool/run_full_pipeline.py",
    "tool/guide_processor.py",
    "tool/gcd_matcher.py",
    "tool/run_thyroid_dashboard.py",
    "tool/test_deepseek_stage1.py",
    "api/services/catalog_service.py",
    "api/services/compat_service.py",
    "api/services/graph_db_service.py",
    "api/services/insurance_service.py",
    "api/services/neo4j_service.py",
    "api/services/source_text_service.py",
    "api/routers/insurance.py",
    "api/routers/graph.py",
    "api/routers/pipeline.py",
    "api/routers/guides.py",
    "api/main.py",
    "scripts/migrate_add_path_type.py",
    "skills/stage1_semantic_parse.txt",
    "skills/stage1_5_term_expansion.txt",
    "scripts/init_gdparse_db.py",
    "scripts/import_catalog_to_sql.py",
    "web/index.html",
]

# ── 需要递归上传的目录（相对于 src/ 目录）──
DEPLOY_DIRS = [
    "base_db/gcd/routes",
]


def _upload_dir(sftp, ssh, local_dir: str, remote_dir: str) -> int:
    """递归上传目录，返回上传文件数"""
    count = 0
    remote_dir = remote_dir.replace("\\", "/")
    _ssh_exec(ssh, f"mkdir -p {remote_dir}")
    for entry in os.listdir(local_dir):
        local_path = os.path.join(local_dir, entry)
        remote_path = f"{remote_dir}/{entry}"
        if os.path.isdir(local_path):
            count += _upload_dir(sftp, ssh, local_path, remote_path)
        else:
            sftp.put(local_path, remote_path)
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description="部署 GdParse 到生产环境")
    parser.add_argument("--skip-import", action="store_true", help="跳过 SQL 导入")
    parser.add_argument("--skip-restart", action="store_true", help="跳过服务重启")
    parser.add_argument("--skip-gcd-data", action="store_true", help="跳过 GCD routes 数据目录上传（日常部署用）")
    parser.add_argument("--init-db", action="store_true", help="执行 init_gdparse_db.py 确保新表存在")
    parser.add_argument("--password", type=str, help="SSH 密码（不传则交互输入）")
    args = parser.parse_args()

    password = args.password or getpass.getpass(f"{PROD_USER}@{PROD_HOST} 密码: ")

    _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # ── 连接 ──
    print(f"连接 {PROD_USER}@{PROD_HOST}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(PROD_HOST, port=PROD_PORT, username=PROD_USER, password=password)
    sftp = ssh.open_sftp()
    print("  连接成功")

    # ── 上传文件 ──
    print("\n上传文件...")
    for rel_path in DEPLOY_FILES:
        local_path = os.path.join(_src_dir, rel_path)
        remote_path = f"{REMOTE_BASE}/src/{rel_path}"

        if not os.path.exists(local_path):
            print(f"  跳过（不存在）: {rel_path}")
            continue

        # 确保远程目录存在
        remote_dir = os.path.dirname(remote_path).replace("\\", "/")
        _ssh_exec(ssh, f"mkdir -p {remote_dir}")

        sftp.put(local_path, remote_path)
        print(f"  上传: {rel_path}")

    # ── 上传目录 ──
    if not args.skip_gcd_data:
        print("\n上传数据目录...")
        for rel_dir in DEPLOY_DIRS:
            local_dir = os.path.join(_src_dir, rel_dir)
            remote_dir = f"{REMOTE_BASE}/src/{rel_dir}".replace("\\", "/")
            if not os.path.isdir(local_dir):
                print(f"  跳过（不存在）: {rel_dir}")
                continue
            count = _upload_dir(sftp, ssh, local_dir, remote_dir)
            print(f"  上传: {rel_dir}/ ({count}个文件)")
    else:
        print("\n跳过 GCD 数据目录上传")

    # ── 初始化数据库（建表）──
    if args.init_db:
        print(f"\n执行数据库初始化 (init_gdparse_db.py)...")
        stdout, stderr = _ssh_exec(
            ssh,
            f'cd {REMOTE_BASE}/src && GDPARSE_DB_DRIVER="ODBC Driver 18 for SQL Server" '
            f'{REMOTE_BASE}/venv/bin/python3 scripts/init_gdparse_db.py',
            timeout=60,
        )
        print(f"  {stdout.strip()}")
        if stderr.strip():
            print(f"  stderr: {stderr.strip()}")

    # ── 重启服务 ──
    if not args.skip_restart:
        print(f"\n重启服务 {SERVICE_NAME}...")
        stdout, stderr = _ssh_exec(ssh, f"echo {password} | sudo -S systemctl restart {SERVICE_NAME}")
        print(f"  {stdout.strip() or '重启命令已执行'}")

        # 等待启动
        import time
        print("  等待服务启动 (10秒)...")
        time.sleep(10)

        # 健康检查
        stdout, stderr = _ssh_exec(ssh, f"curl -s -o /dev/null -w '%{{http_code}}' {HEALTH_URL}")
        status_code = stdout.strip()
        if status_code == "200":
            print(f"  健康检查通过 (HTTP {status_code})")
        else:
            print(f"  警告: 健康检查返回 HTTP {status_code}")

        # 检查日志无报错
        stdout, stderr = _ssh_exec(ssh, f"tail -5 {REMOTE_BASE}/logs/error.log 2>/dev/null || echo '无错误日志'")
        print(f"  最近错误日志:\n    {stdout.strip()}")
    else:
        print("\n跳过服务重启")

    # ── SQL 导入 ──
    if not args.skip_import:
        print(f"\n执行 SQL 导入...")
        stdout, stderr = _ssh_exec(
            ssh,
            f'cd {REMOTE_BASE}/src && GDPARSE_DB_DRIVER="ODBC Driver 18 for SQL Server" '
            f'{REMOTE_BASE}/venv/bin/python3 scripts/import_catalog_to_sql.py',
            timeout=120,
        )
        print(f"  {stdout.strip()}")
        if stderr.strip():
            print(f"  stderr: {stderr.strip()}")
    else:
        print("\n跳过 SQL 导入")

    sftp.close()
    ssh.close()
    print("\n部署完成!")


def _ssh_exec(ssh: paramiko.SSHClient, cmd: str, timeout: int = 30) -> tuple:
    """执行 SSH 命令，返回 (stdout, stderr)"""
    _, stdout, stderr = ssh.exec_command(cmd, timeout=timeout)
    return stdout.read().decode("utf-8", errors="replace"), stderr.read().decode("utf-8", errors="replace")


if __name__ == "__main__":
    main()
