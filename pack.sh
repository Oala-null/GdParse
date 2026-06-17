#!/usr/bin/env bash
# GdParse v3.3 部署包打包脚本
# 用法: bash pack.sh
# 输出: gdparse-deploy-v3.3/ 目录（干净的生产部署包）

set -euo pipefail

DEPLOY_DIR="gdparse-deploy-v3.3"
SRC_DIR="src"

echo "=========================================="
echo "  GdParse v3.3 部署包打包"
echo "=========================================="

# 清理旧的部署目录
if [ -d "$DEPLOY_DIR" ]; then
    echo "清理旧的部署目录..."
    rm -rf "$DEPLOY_DIR"
fi

mkdir -p "$DEPLOY_DIR"

# ── 1. 复制核心源码 ──
echo "复制核心源码..."
for dir in api parsers config tool web scripts; do
    if [ -d "$SRC_DIR/$dir" ]; then
        mkdir -p "$DEPLOY_DIR/src/$dir"
        cp -r "$SRC_DIR/$dir/." "$DEPLOY_DIR/src/$dir/"
        echo "  ✓ src/$dir/"
    fi
done

# ── 2. 复制数据文件 ──
echo "复制数据文件..."
mkdir -p "$DEPLOY_DIR/src/base_db"
for f in med_all.xlsx svc_all.xlsx; do
    if [ -f "$SRC_DIR/base_db/$f" ]; then
        cp "$SRC_DIR/base_db/$f" "$DEPLOY_DIR/src/base_db/"
        echo "  ✓ src/base_db/$f"
    else
        echo "  ⚠ src/base_db/$f 不存在，跳过"
    fi
done

# ── 3. 复制模型缓存 ──
echo "复制模型缓存..."
if [ -d "$SRC_DIR/cache/sentence_transformers" ]; then
    mkdir -p "$DEPLOY_DIR/src/cache"
    cp -r "$SRC_DIR/cache/sentence_transformers" "$DEPLOY_DIR/src/cache/"
    echo "  ✓ src/cache/sentence_transformers/"
fi
if [ -f "$SRC_DIR/cache/svc_vectors.pkl" ]; then
    cp "$SRC_DIR/cache/svc_vectors.pkl" "$DEPLOY_DIR/src/cache/"
    echo "  ✓ src/cache/svc_vectors.pkl"
fi

# ── 4. 创建空的运行时目录 ──
echo "创建运行时目录..."
for dir in pdf_source pdf_result result; do
    mkdir -p "$DEPLOY_DIR/src/$dir"
    touch "$DEPLOY_DIR/src/$dir/.gitkeep"
    echo "  ✓ src/$dir/"
done
mkdir -p "$DEPLOY_DIR/logs"
touch "$DEPLOY_DIR/logs/.gitkeep"
echo "  ✓ logs/"

# ── 5. 复制根目录文件 ──
echo "复制配置文件..."
cp requirements.txt "$DEPLOY_DIR/"
echo "  ✓ requirements.txt"

# 复制部署相关文件（如果存在）
for f in deploy.sh gdparse.service DEPLOY.md .env.template; do
    if [ -f "$f" ]; then
        cp "$f" "$DEPLOY_DIR/"
        echo "  ✓ $f"
    fi
done

# ── 6. 清理开发文件 ──
echo "清理开发文件..."
find "$DEPLOY_DIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "$DEPLOY_DIR" -name "*.pyc" -delete 2>/dev/null || true
find "$DEPLOY_DIR" -name "~\$*.xlsx" -delete 2>/dev/null || true

# 删除测试目录（如果被复制进来）
rm -rf "$DEPLOY_DIR/src/tests" 2>/dev/null || true
rm -rf "$DEPLOY_DIR/src/docs" 2>/dev/null || true
rm -rf "$DEPLOY_DIR/src/skills" 2>/dev/null || true
rm -rf "$DEPLOY_DIR/src/main" 2>/dev/null || true
rm -rf "$DEPLOY_DIR/src/pdf_file" 2>/dev/null || true

echo ""
echo "=========================================="
echo "  打包完成: $DEPLOY_DIR/"
echo "=========================================="

# 统计
FILE_COUNT=$(find "$DEPLOY_DIR" -type f | wc -l)
DIR_SIZE=$(du -sh "$DEPLOY_DIR" 2>/dev/null | cut -f1)
echo "  文件数: $FILE_COUNT"
echo "  总大小: $DIR_SIZE"
echo ""
echo "压缩命令: tar czf gdparse-deploy-v3.3.tar.gz $DEPLOY_DIR/"
