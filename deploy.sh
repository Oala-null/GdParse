#!/usr/bin/env bash
# ============================================
# GdParse v3.3 一键部署脚本
# 用法: sudo bash deploy.sh
# 目标: /opt/gdparse/
# ============================================

set -euo pipefail

INSTALL_DIR="/opt/gdparse"
VENV_DIR="$INSTALL_DIR/venv"
LOG_DIR="$INSTALL_DIR/logs"
SERVICE_NAME="gdparse"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

ok()   { echo -e "${GREEN}✓${NC} $1"; }
warn() { echo -e "${YELLOW}⚠${NC} $1"; }
fail() { echo -e "${RED}✗${NC} $1"; exit 1; }

echo "=========================================="
echo "  GdParse v3.3 部署脚本"
echo "=========================================="
echo ""

# ── 1. 环境检测 ──
echo "【1/8】环境检测..."

# Python 版本
PYTHON_CMD=""
for cmd in python3.11 python3.10 python3.9 python3.8 python3; do
    if command -v "$cmd" &>/dev/null; then
        PYTHON_CMD="$cmd"
        break
    fi
done
if [ -z "$PYTHON_CMD" ]; then
    fail "未找到 Python 3.8+，请先安装"
fi
PY_VER=$($PYTHON_CMD --version 2>&1 | grep -oP '\d+\.\d+')
echo "  Python: $PYTHON_CMD ($PY_VER)"

# unixODBC
if dpkg -l 2>/dev/null | grep -q unixodbc-dev; then
    ok "unixODBC-dev 已安装"
elif rpm -q unixODBC-devel &>/dev/null 2>&1; then
    ok "unixODBC-devel 已安装"
else
    warn "unixODBC-dev 未安装，pyodbc 编译可能失败"
    echo "  安装命令: apt install -y unixodbc-dev  (Debian/Ubuntu)"
    echo "            yum install -y unixODBC-devel (CentOS/RHEL)"
fi

# msodbcsql17
if odbcinst -q -d 2>/dev/null | grep -qi "ODBC Driver 17"; then
    ok "ODBC Driver 17 for SQL Server 已安装"
else
    warn "ODBC Driver 17 未检测到"
    echo "  安装指南: https://learn.microsoft.com/en-us/sql/connect/odbc/linux-mac/installing-the-microsoft-odbc-driver-for-sql-server"
fi

echo ""

# ── 2. 创建目录和 venv ──
echo "【2/8】创建部署目录和 Python 虚拟环境..."

# 如果已有安装，提示备份
if [ -d "$INSTALL_DIR/src" ]; then
    warn "检测到已有安装 $INSTALL_DIR/src"
    read -p "  是否覆盖？(y/N) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "部署取消"
        exit 0
    fi
fi

mkdir -p "$INSTALL_DIR"
mkdir -p "$LOG_DIR"

# 复制源码（假设从部署包所在目录运行）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -d "$SCRIPT_DIR/src" ]; then
    echo "  复制源码到 $INSTALL_DIR/src/ ..."
    cp -r "$SCRIPT_DIR/src" "$INSTALL_DIR/"
    cp "$SCRIPT_DIR/requirements.txt" "$INSTALL_DIR/"
    ok "源码复制完成"
else
    fail "未找到 src/ 目录，请在部署包根目录下运行此脚本"
fi

# 创建 venv
if [ ! -d "$VENV_DIR" ]; then
    echo "  创建 Python 虚拟环境..."
    $PYTHON_CMD -m venv "$VENV_DIR"
    ok "venv 创建完成: $VENV_DIR"
else
    ok "venv 已存在: $VENV_DIR"
fi

echo ""

# ── 3. 安装依赖 ──
echo "【3/8】安装 Python 依赖..."
"$VENV_DIR/bin/pip" install --upgrade pip -q
"$VENV_DIR/bin/pip" install -r "$INSTALL_DIR/requirements.txt" -q
ok "依赖安装完成"
echo ""

# ── 4. 生成 .env ──
echo "【4/8】配置环境变量..."
ENV_FILE="$INSTALL_DIR/.env"

if [ -f "$ENV_FILE" ]; then
    warn ".env 已存在，跳过生成（如需重新配置，请删除 $ENV_FILE 后重新运行）"
else
    if [ -f "$SCRIPT_DIR/.env.template" ]; then
        cp "$SCRIPT_DIR/.env.template" "$ENV_FILE"
    else
        cp "$INSTALL_DIR/.env.template" "$ENV_FILE" 2>/dev/null || true
    fi

    echo "  请输入以下配置（回车跳过使用默认值）："
    echo ""

    read -p "  SQL Server 密码 [GDPARSE_DB_PASSWORD]: " DB_PASS
    if [ -n "$DB_PASS" ]; then
        sed -i "s|GDPARSE_DB_PASSWORD=.*|GDPARSE_DB_PASSWORD=$DB_PASS|" "$ENV_FILE"
    fi

    read -p "  Neo4j 密码 [NEO4J_PASSWORD]: " NEO4J_PASS
    if [ -n "$NEO4J_PASS" ]; then
        sed -i "s|NEO4J_PASSWORD=.*|NEO4J_PASSWORD=$NEO4J_PASS|" "$ENV_FILE"
    fi

    read -p "  DeepSeek API Key [DEEPSEEK_API_KEY]: " DS_KEY
    if [ -n "$DS_KEY" ]; then
        sed -i "s|DEEPSEEK_API_KEY=.*|DEEPSEEK_API_KEY=$DS_KEY|" "$ENV_FILE"
    fi

    read -p "  Baichuan API Key [BAICHUAN_API_KEY]: " BC_KEY
    if [ -n "$BC_KEY" ]; then
        sed -i "s|BAICHUAN_API_KEY=.*|BAICHUAN_API_KEY=$BC_KEY|" "$ENV_FILE"
    fi

    read -p "  Tavily API Key [TAVILY_API_KEY]: " TV_KEY
    if [ -n "$TV_KEY" ]; then
        sed -i "s|TAVILY_API_KEY=.*|TAVILY_API_KEY=$TV_KEY|" "$ENV_FILE"
    fi

    chmod 600 "$ENV_FILE"
    ok ".env 生成完成（权限 600）"
fi

echo ""

# ── 5. 网络连通性检测 ──
echo "【5/8】网络连通性检测..."

# SQL Server
if timeout 3 bash -c "echo > /dev/tcp/192.168.31.142/1433" 2>/dev/null; then
    ok "SQL Server 192.168.31.142:1433 可达"
else
    warn "SQL Server 192.168.31.142:1433 不可达（可能需要检查防火墙）"
fi

# Neo4j
if timeout 3 bash -c "echo > /dev/tcp/localhost/7687" 2>/dev/null; then
    ok "Neo4j localhost:7687 可达"
else
    warn "Neo4j localhost:7687 不可达（如果 Neo4j 未启动可忽略）"
fi

# DeepSeek API
if curl -s --connect-timeout 5 https://api.deepseek.com >/dev/null 2>&1; then
    ok "DeepSeek API 可达"
else
    warn "DeepSeek API 不可达（需要外网访问，流水线 Stage 1 依赖）"
fi

echo ""

# ── 6. 初始化数据库 ──
echo "【6/8】初始化数据库..."
cd "$INSTALL_DIR/src"
"$VENV_DIR/bin/python" scripts/init_gdparse_db.py || warn "数据库初始化失败，可稍后手动执行"
echo ""

# ── 7. 安装 systemd 服务 ──
echo "【7/8】配置 systemd 服务..."

# 复制 service 文件
if [ -f "$SCRIPT_DIR/gdparse.service" ]; then
    cp "$SCRIPT_DIR/gdparse.service" /etc/systemd/system/
elif [ -f "$INSTALL_DIR/gdparse.service" ]; then
    cp "$INSTALL_DIR/gdparse.service" /etc/systemd/system/
else
    warn "gdparse.service 文件未找到，跳过 systemd 配置"
fi

if [ -f "/etc/systemd/system/gdparse.service" ]; then
    systemctl daemon-reload
    systemctl enable "$SERVICE_NAME"
    ok "systemd 服务已注册并设为开机自启"

    # 启动服务
    systemctl start "$SERVICE_NAME"
    sleep 2

    if systemctl is-active --quiet "$SERVICE_NAME"; then
        ok "服务已启动"
    else
        warn "服务启动失败，请检查: journalctl -u $SERVICE_NAME -n 50"
    fi
fi

echo ""

# ── 8. 健康检查 ──
echo "【8/8】健康检查..."
sleep 3

if curl -sf http://localhost:8889/docs >/dev/null 2>&1; then
    ok "API 文档页面响应正常: http://localhost:8889/docs"
else
    warn "API 未响应，可能需要等待启动完成"
    echo "  检查命令: curl http://localhost:8889/docs"
    echo "  查看日志: journalctl -u gdparse -f"
fi

if curl -sf http://localhost:8889/ >/dev/null 2>&1; then
    ok "前端 SPA 响应正常: http://localhost:8889/"
else
    warn "前端未响应"
fi

echo ""
echo "=========================================="
echo "  部署完成！"
echo "=========================================="
echo ""
echo "  访问地址: http://192.168.31.62:8889"
echo "  管理员:   admin / admin123"
echo "  编辑账号: editor1-5 / Editor@2026"
echo ""
echo "  常用命令:"
echo "    查看状态: systemctl status gdparse"
echo "    查看日志: journalctl -u gdparse -f"
echo "    重启服务: systemctl restart gdparse"
echo "    停止服务: systemctl stop gdparse"
echo ""
