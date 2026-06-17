## 1. Stage 1 心跳保活

- [x] 1.1 `pipeline.py`：将 Stage 1 的 `await loop.run_in_executor(None, run_stage1, ...)` 改为 `_pipeline_executor.submit()` + 非阻塞心跳循环（复用 `_KEEPALIVE_INTERVAL`），与 Stage 0 / Stage 1.5→4 模式一致
- [x] 1.2 验证心跳事件格式 `{"stage": "1", "status": "running", "message": "语义解析中... (N秒)"}` 与前端兼容

## 2. 日志实时输出

- [x] 2.1 `run_full_pipeline.py`：在所有关键进度 `print()` 调用中添加 `flush=True`（阶段标题、展开进度、匹配进度、完成统计）

## 3. 部署验证

- [x] 3.1 部署到生产服务器 (192.168.31.62)，重启 gdparse 服务
- [ ] 3.2 跑一个新指南的完整流水线，确认前端 SSE 在 Stage 1 期间持续更新进度，日志实时可见
