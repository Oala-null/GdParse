## Why

Stage 1（DeepSeek V3 语义解析）是流水线中唯一使用"裸 `await run_in_executor`"的阶段，API 调用通常耗时 2-3 分钟，期间 SSE 零输出。浏览器/代理因空闲超时断开连接，导致前端永远卡在"语义解析中..."，后续 Stage 1.5→4 的进度事件全部丢失。同时 `_run_pipeline` 中的 `print()` 在 gunicorn daemon 模式下因 stdout 全缓冲而不可见，运维无法判断流水线真实状态。

## What Changes

- **Stage 1 心跳**：将 `await loop.run_in_executor()` 改为 `_pipeline_executor.submit()` + 非阻塞心跳循环，与 Stage 0 和 Stage 1.5→4 保持一致，每 15 秒发送 SSE 心跳事件
- **日志实时可见**：在 `run_full_pipeline.py` 的关键 `print()` 调用中添加 `flush=True`，使 gunicorn daemon 模式下日志实时输出

## Capabilities

### New Capabilities
- `stage1-heartbeat`: Stage 1 SSE 心跳保活机制，防止长时间 API 调用导致连接断开

### Modified Capabilities

## Impact

- `src/api/routers/pipeline.py`：Stage 1 执行模式从裸 await 改为线程池 + 心跳循环（~10 行）
- `src/tool/run_full_pipeline.py`：关键 print 语句添加 `flush=True`（~8 处）
- 无 API 变更、无依赖变更、无数据库变更
