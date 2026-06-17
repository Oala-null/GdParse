#!/usr/bin/env bash
# ============================================================
# GdParse 交接迁移包构建脚本
# 输出: ../gdparse-handoff-<日期>.zip
#
# 用法:
#   bash scripts/build_handoff_package.sh
#
# 包含：
#   - 源码 (src/, 排除 .env / 缓存 / 产物)
#   - pyproject.toml + uv.lock + .python-version
#   - 文档 (docs/, README.md, CLAUDE.md, OPS.md, DEPLOY.md)
#   - .env.template + .gitignore
#   - openspec/ (变更管理工作流)
#   - base_db 编码目录 Excel + GCD 索引（不含 routes/ 330MB）
#
# 排除：
#   - .env / .venv / __pycache__ / *.pyc
#   - src/cache/ (BGE 模型 ~220MB，对方自行下载)
#   - src/result/ / pdf_result/ / pdf_source/ (流水线产物)
#   - src/base_db/gcd/routes/ (330MB，可选另发)
#   - 老部署包 / *.tar.gz / dist/
#   - 日志 / 临时文件
# ============================================================

set -euo pipefail

cd "$(dirname "$0")/.."
PROJECT_ROOT="$(pwd)"
DATE_TAG="$(date +%Y%m%d)"
PKG_NAME="gdparse-handoff-${DATE_TAG}"
STAGING_DIR="/tmp/${PKG_NAME}"
OUTPUT_ZIP="${PROJECT_ROOT}/../${PKG_NAME}.zip"

echo "==> 项目根: ${PROJECT_ROOT}"
echo "==> 暂存到: ${STAGING_DIR}"
echo "==> 输出到: ${OUTPUT_ZIP}"

# 清理上次的暂存目录
rm -rf "${STAGING_DIR}"
mkdir -p "${STAGING_DIR}"

# 用 rsync 拷贝，靠 exclude 列表控制
rsync -a \
  --exclude='.venv/' \
  --exclude='venv/' \
  --exclude='__pycache__/' \
  --exclude='**/__pycache__/' \
  --exclude='*.pyc' \
  --exclude='.DS_Store' \
  --exclude='.env' \
  --exclude='.env.local' \
  --exclude='.env.production' \
  --exclude='src/.env' \
  --exclude='src/cache/' \
  --exclude='src/result/' \
  --exclude='src/pdf_result/' \
  --exclude='src/pdf_source/*.pdf' \
  --exclude='src/_tmp_cols.json' \
  --exclude='src/base_db/gcd/routes/' \
  --exclude='models/' \
  --exclude='logs/' \
  --exclude='*.log' \
  --exclude='log*.txt' \
  --exclude='dist/' \
  --exclude='dist.zip' \
  --exclude='build/' \
  --exclude='gdparse-deploy-v3.3/' \
  --exclude='gdparse-deploy-v3.3.tar.gz' \
  --exclude='*.tar.gz' \
  --exclude='search_results/' \
  --exclude='output/' \
  --exclude='调试/' \
  --exclude='输出/' \
  --exclude='medical_retrievers/' \
  --exclude='knowledge_file/' \
  --exclude='pdf_file/' \
  --exclude='context.txt' \
  --exclude='ssh_test.py' \
  --exclude='fix_odbc*.py' \
  --exclude='deploy_remote.py' \
  --exclude='deploy.sh' \
  --exclude='pack.sh' \
  --exclude='finalize.py' \
  --exclude='extract_*.py' \
  --exclude='structured_knowledge_extractor.py' \
  --exclude='run_knowledge_extraction.py' \
  --exclude='run_lujing_knowledge.py' \
  --exclude='run_retrieval_only.py' \
  --exclude='ds_api' \
  --exclude='troubleshooting' \
  --exclude='baichuanm3_expansion.txt' \
  --exclude='.git/' \
  --exclude='.idea/' \
  --exclude='.vscode/' \
  "${PROJECT_ROOT}/" "${STAGING_DIR}/"

# 给同事的入门 README
cat > "${STAGING_DIR}/HANDOFF.md" <<'EOF'
# GdParse 交接包 (Handoff)

## 你拿到了什么

这是 GdParse v3.8 的源码 + 文档，**已剔除**：
- `src/.env`（敏感信息，向 Shane 单独索取）
- `.venv/`（你自己 `uv sync` 创建）
- `src/cache/` BGE 模型（~220MB，首次启动自动从 HF 镜像下载）
- `src/base_db/gcd/routes/` DIP 路径 JSON（~330MB，年度更新，缺它 Stage 4.5 会跑但匹配数据少；如需完整数据找 Shane 单独拷贝 `gcd_routes.tar.gz`）
- 流水线产物 (`result/`, `pdf_result/`)、日志、旧部署包

## 第一步

打开 `docs/01_onboarding_windows.md`（Windows）或 `docs/01b_onboarding_mac.md`（Mac），按步骤走。

## 第二步

读 `docs/03_ai_pipeline_explained.md` 理解项目在干嘛。

## 拿 .env

向 Shane 索取（与 zadig_agent 项目同一份 API key）。
模板字段在 `src/.env.template`。

## 出问题

每份文档底部都有"常见问题"。还是不行：
- 流水线相关：找 Shane
- 服务器 SSH：`docs/05_server_ops.md`
- 数据库：`docs/06_sql_server_guide.md`
EOF

# 打包
cd /tmp
rm -f "${OUTPUT_ZIP}"
zip -rq "${OUTPUT_ZIP}" "${PKG_NAME}"

# 报告
PKG_SIZE=$(du -sh "${OUTPUT_ZIP}" | cut -f1)
FILE_COUNT=$(find "${STAGING_DIR}" -type f | wc -l | tr -d ' ')

echo ""
echo "✅ 完成"
echo "   包路径: ${OUTPUT_ZIP}"
echo "   大小:   ${PKG_SIZE}"
echo "   文件数: ${FILE_COUNT}"
echo ""
echo "下一步:"
echo "  1. 把 ${OUTPUT_ZIP} 发给同事"
echo "  2. 单独通过私密渠道把 src/.env 发给同事"
echo "  3. 让同事按 HANDOFF.md 第一步走"

# 清理暂存
rm -rf "${STAGING_DIR}"
