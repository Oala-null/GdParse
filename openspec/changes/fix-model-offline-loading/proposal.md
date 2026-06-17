## Why

生产服务器（192.168.31.62）上 GdParse 流水线的 Stage 2 匹配在加载 BGE embedding 和 FlagReranker 模型时，huggingface_hub 库会尝试联网校验模型版本，连接 HuggingFace CDN 后网络卡死（CLOSE-WAIT），导致整条流水线挂起，前端永远停在"术语展开中..."。模型文件实际上已经全部缓存到本地，联网校验完全不必要。

## What Changes

- **BGE embedding 模型加载改为 Linux 本地路径**：`treatment_matcher.py` 中本地模型路径硬编码为 Windows 路径 `D:\models\bge-small-zh`，Linux 服务器上不存在，fallback 到联网下载。改为同时支持 Linux 路径 `/opt/gdparse/src/cache/sentence_transformers/models--BAAI--bge-small-zh/snapshots/...`。
- **FlagReranker 模型加载改为本地快照路径**：将 `FlagReranker("BAAI/bge-reranker-v2-m3")` 替换为本地缓存路径 `/home/admin2/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/snapshots/...`，完全跳过 hub 解析。
- **添加 `PYTHONUNBUFFERED=1`**：已加到 `.env`，解决 gunicorn 在 systemd 下 stdout 缓冲导致 `journalctl -f` 日志不实时的问题。
- **清理 Windows 残留路径**：移除 `EXTERNAL_PACKAGE_DIR = r"D:\AI\config"` 等仅在 Windows 开发环境有效的硬编码路径。

## Capabilities

### New Capabilities
- `offline-model-loading`: 所有 ML 模型（BGE-small-zh、bge-reranker-v2-m3）强制从本地缓存加载，消除 huggingface_hub 联网校验，彻底避免网络卡死

### Modified Capabilities
（无，不涉及已有 spec 的需求变更）

## Impact

- **代码文件**: `src/tool/treatment_matcher.py`（BGE 加载逻辑 + Reranker 初始化逻辑）
- **部署配置**: `/opt/gdparse/.env`（已添加 `PYTHONUNBUFFERED=1`、`HF_ENDPOINT`）
- **服务器依赖**: 模型缓存路径必须存在：
  - BGE: `/opt/gdparse/src/cache/sentence_transformers/models--BAAI--bge-small-zh/`
  - Reranker: `/home/admin2/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/`
- **不影响**: DeepSeek API (Stage 1)、Baichuan API (Stage 1.5)、SQL Server、Neo4j 等外部服务调用
