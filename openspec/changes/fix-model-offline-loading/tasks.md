## 1. 清理 Windows 残留路径

- [x] 1.1 移除 `treatment_matcher.py` 顶部的 `EXTERNAL_PACKAGE_DIR = r"D:\AI\config"` 及 `sys.path.insert` 逻辑
- [x] 1.2 移除三处 `ImportError` 中引用 `EXTERNAL_PACKAGE_DIR` 的 print 提示（sentence-transformers、faiss、FlagEmbedding）

## 2. BGE embedding 本地加载改造

- [x] 2.1 在 `_init_embedding()` 中构建平台感知的 `local_model_paths` 列表（Windows: `D:\models\bge-small-zh`，Linux: `/opt/gdparse/src/cache/sentence_transformers/models--BAAI--bge-small-zh/snapshots/` 自动取最新快照）
- [x] 2.2 加载本地模型时设置 `local_files_only=True` 并临时设置 `TRANSFORMERS_OFFLINE=1`，加载完成后恢复环境变量
- [x] 2.3 保留 ModelScope / HF-Mirror fallback 逻辑，确保本地路径不存在时仍可联网下载

## 3. FlagReranker 本地加载改造

- [x] 3.1 在 `_init_reranker()` 中添加本地快照路径查找逻辑：扫描 `~/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/snapshots/`，取最新快照目录
- [x] 3.2 本地快照存在时，将绝对路径传入 `FlagReranker()` 替代 hub ID `"BAAI/bge-reranker-v2-m3"`
- [x] 3.3 本地快照不存在时，fallback 到原有 hub ID 加载，并打印警告日志

## 4. 部署与验证

- [x] 4.1 将修改后的 `treatment_matcher.py` 部署到 `/opt/gdparse/src/tool/`
- [x] 4.2 确认 `.env` 已包含 `PYTHONUNBUFFERED=1`（已完成）
- [x] 4.3 `sudo systemctl restart gdparse` 重启服务
- [x] 4.4 触发一次流水线运行（前列腺癌指南），验证：日志实时输出、BGE/Reranker 从本地加载（无 CLOSE-WAIT 连接）、Stage 2 匹配置信度正常（药品≥60、检查≥45）
- [x] 4.5 `ss -tnp state close-wait` 确认无卡死连接
