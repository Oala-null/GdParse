## Context

`pipeline.py` 中三个长任务阶段的执行模式不一致：

```
Stage 0 (PDF提取):    _pipeline_executor.submit() + while/sleep(1)   ← 有心跳 ✅
Stage 1 (DeepSeek):   await loop.run_in_executor(None, ...)          ← 无心跳 ❌
Stage 1.5→4 (匹配):   _pipeline_executor.submit() + while/sleep(15) ← 有心跳 ✅
```

Stage 1 的 DeepSeek API 调用通常耗时 2-3 分钟，期间 SSE 连接空闲，触发超时断开。连接断开后 `yield` 静默失败（不抛异常），后续代码继续执行但前端永远收不到事件。

同时 `run_full_pipeline.py` 的 `print()` 在 gunicorn daemon 模式下因 stdout 全缓冲（~8KB buffer）不可见。

## Goals / Non-Goals

**Goals:**
- Stage 1 执行期间 SSE 连接保活，前端能看到实时进度
- 后台日志实时输出，运维可判断流水线真实状态
- 三个 Stage 使用统一的执行模式

**Non-Goals:**
- SSE 断线重连机制（心跳解决了根因，不需要重连）
- 流水线与 SSE 生命周期解耦（过度设计）
- 前端 UI 改动（现有 SSE 事件格式不变）

## Decisions

### 1. Stage 1 改用 `_pipeline_executor.submit()` + 心跳循环

与 Stage 0 和 Stage 1.5→4 一致，不再使用 `await loop.run_in_executor()`。

**替代方案**: 保留 `run_in_executor` 但用 `asyncio.wait_for` 包装 + 定时心跳 → 复杂度更高，不如直接统一模式。

### 2. 心跳间隔复用 `_KEEPALIVE_INTERVAL`（15秒）

与 Stage 1.5→4 一致。15 秒足够防止任何常见的空闲超时（浏览器/代理通常 60-120 秒）。

### 3. `print(..., flush=True)` 而非 `PYTHONUNBUFFERED=1`

逐点加 `flush=True` 比改 gunicorn 启动参数更精确，不影响其他输出行为。只在 `run_full_pipeline.py` 的关键进度节点加。

## Risks / Trade-offs

- **`_pipeline_executor` 并发**: max_workers=2，Stage 1 现在也用这个 executor。如果同时有两个流水线请求，第三个的 Stage 0/1 会排队 → 风险低，生产环境基本不会并发跑流水线
- **心跳消息格式**: 复用 `stage: "1", status: "running"`，前端无需改动 → 无风险
