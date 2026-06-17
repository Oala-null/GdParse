## Context

GdParse v3.3 部署在 192.168.31.62（Ubuntu 24.10, RTX 5880 Ada 48GB）。Stage 2 匹配依赖两个本地 ML 模型：

| 模型 | 用途 | 缓存位置 | 大小 |
|------|------|----------|------|
| BAAI/bge-small-zh | BGE embedding 语义召回 | `/opt/gdparse/src/cache/sentence_transformers/models--BAAI--bge-small-zh/snapshots/` | 184MB |
| BAAI/bge-reranker-v2-m3 | Cross-Encoder 精排 | `/home/admin2/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/snapshots/953dc6f6...` | 2.2GB |

当前代码中：
- BGE 本地路径硬编码为 `D:\models\bge-small-zh`（Windows），Linux 上不存在 → fallback 到 HF 下载/校验 → 卡死
- FlagReranker 传入 hub ID `"BAAI/bge-reranker-v2-m3"` → huggingface_hub 尝试联网解析 → CLOSE-WAIT 卡死
- `EXTERNAL_PACKAGE_DIR = r"D:\AI\config"` 在 Linux 上无效，产生噪音日志

## Goals / Non-Goals

**Goals:**
- 所有 ML 模型从本地缓存路径加载，零联网依赖
- 兼容 Windows 开发环境和 Linux 生产环境
- journalctl 日志实时输出

**Non-Goals:**
- 不改动 Stage 1 (DeepSeek API) / Stage 1.5 (Baichuan API) 的网络调用逻辑
- 不改动模型选型或匹配算法
- 不做模型自动下载/更新机制

## Decisions

### 1. 本地路径解析策略：平台感知的多路径 fallback

在 `treatment_matcher.py` 的模型加载逻辑中，构建平台感知的路径列表：

```python
import platform

if platform.system() == "Windows":
    local_model_paths = [
        r"D:\models\bge-small-zh",
    ]
else:
    local_model_paths = [
        # HF cache 格式的本地快照 (生产环境)
        "/opt/gdparse/src/cache/sentence_transformers/models--BAAI--bge-small-zh/snapshots",
        # 用户级 HF cache
        os.path.expanduser("~/.cache/huggingface/hub/models--BAAI--bge-small-zh/snapshots"),
    ]
```

对于 snapshots 目录，自动取最新的子目录（snapshot hash），不硬编码具体 hash。

**为什么不用环境变量？** 路径逻辑和代码耦合紧密（cache_dir、local_files_only 等参数），用环境变量反而增加配置负担。直接写死平台路径更简单可靠。

### 2. FlagReranker 本地加载：传入快照绝对路径

```python
# 查找本地 Reranker 快照
reranker_base = os.path.expanduser("~/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/snapshots")
if os.path.isdir(reranker_base):
    snapshots = sorted(os.listdir(reranker_base))
    if snapshots:
        local_path = os.path.join(reranker_base, snapshots[-1])
        self.reranker = FlagReranker(local_path, use_fp16=use_fp16)
```

传入本地绝对路径时，FlagReranker 底层的 `AutoModelForSequenceClassification.from_pretrained()` 会直接从磁盘加载，不触发 hub 解析。

**为什么不设置 `HF_HUB_OFFLINE=1`？** 这是全局环境变量，会影响同进程中其他可能需要联网的代码（虽然当前没有，但未来不排除）。局部传路径比全局禁网更精准。

### 3. 清理 Windows 残留

移除 `EXTERNAL_PACKAGE_DIR = r"D:\AI\config"` 及其 `sys.path.insert`。这段代码在 Linux 上无害但产生噪音，且不应在生产代码中保留开发环境的特定路径。

### 4. SentenceTransformer 加载时强制 local_files_only

当从本地路径加载 BGE 模型时，始终设置 `local_files_only=True` + `TRANSFORMERS_OFFLINE=1`（临时 env var，加载完恢复），确保不触网。

## Risks / Trade-offs

- **[Risk] 快照 hash 目录变化** → 代码用 `os.listdir` 自动取最新快照目录，不硬编码 hash。只要缓存目录结构不变（HF 标准格式）就不会出问题。
- **[Risk] 模型缓存被意外删除** → 代码保留 fallback 逻辑：本地路径不存在时仍可尝试 ModelScope/HF-Mirror 下载。但生产环境应通过运维手段保证缓存存在。
- **[Trade-off] 路径硬编码 vs 环境变量** → 选择硬编码常见路径 + 平台检测，牺牲少量灵活性换取零配置部署。
