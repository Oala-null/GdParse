## ADDED Requirements

### Requirement: BGE embedding 模型从本地路径加载
系统 SHALL 在 Linux 生产环境下从本地缓存路径加载 BGE-small-zh embedding 模型，不触发任何 HuggingFace Hub 网络请求。在 Windows 开发环境下 SHALL 保持现有 `D:\models\bge-small-zh` 路径逻辑。

#### Scenario: Linux 生产环境加载 BGE 模型
- **WHEN** 服务在 Linux 上启动且 `/opt/gdparse/src/cache/sentence_transformers/models--BAAI--bge-small-zh/snapshots/` 目录存在
- **THEN** 系统自动选取 snapshots 下最新子目录作为模型路径，以 `local_files_only=True` 加载，不产生任何出站网络连接

#### Scenario: Windows 开发环境加载 BGE 模型
- **WHEN** 服务在 Windows 上启动且 `D:\models\bge-small-zh` 存在
- **THEN** 系统从该路径加载模型，行为与改动前一致

#### Scenario: 本地缓存不存在时 fallback
- **WHEN** 本地路径均不存在
- **THEN** 系统 fallback 到 ModelScope 或 HF-Mirror 在线下载，并打印警告日志

### Requirement: FlagReranker 模型从本地快照路径加载
系统 SHALL 将 FlagReranker 初始化参数从 hub ID `"BAAI/bge-reranker-v2-m3"` 替换为本地快照绝对路径，避免 huggingface_hub 的在线解析。

#### Scenario: 本地 Reranker 快照存在
- **WHEN** `~/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/snapshots/` 目录下存在至少一个快照子目录
- **THEN** 系统取最新快照路径传入 `FlagReranker()`，不产生任何出站网络连接，且 GPU 可用时自动启用 fp16

#### Scenario: 本地 Reranker 快照不存在
- **WHEN** 快照目录不存在
- **THEN** 系统 fallback 到 hub ID `"BAAI/bge-reranker-v2-m3"` 加载（保持原有联网逻辑），并打印警告日志

### Requirement: 移除 Windows 开发环境残留路径
系统 SHALL 移除 `EXTERNAL_PACKAGE_DIR = r"D:\AI\config"` 及其相关的 `sys.path.insert` 逻辑，消除 Linux 环境下的噪音日志。

#### Scenario: Linux 环境启动无噪音
- **WHEN** 服务在 Linux 上启动
- **THEN** 不再输出包含 `D:\AI\config` 的路径提示信息

### Requirement: stdout 实时刷新
生产环境 SHALL 设置 `PYTHONUNBUFFERED=1`，确保 gunicorn worker 的 print() 输出实时写入 journald。

#### Scenario: journalctl -f 实时显示流水线日志
- **WHEN** 流水线正在执行且运维人员运行 `journalctl -u gdparse -f`
- **THEN** 每条 print() 输出在产生后立即可见，无缓冲延迟
