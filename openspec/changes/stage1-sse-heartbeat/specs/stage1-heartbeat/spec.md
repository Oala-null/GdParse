## ADDED Requirements

### Requirement: Stage 1 SSE 心跳保活

Stage 1 执行期间 SHALL 每 15 秒发送一次 SSE 心跳事件，防止连接空闲超时断开。心跳事件格式 SHALL 与现有 Stage 1.5 心跳一致：`stage: "1", status: "running"`，消息包含已等待时间。

#### Scenario: DeepSeek API 调用超过 15 秒
- **WHEN** Stage 1 DeepSeek API 调用耗时超过 15 秒
- **THEN** 系统每隔 15 秒向 SSE 发送心跳事件 `{"stage": "1", "status": "running", "message": "语义解析中... (N秒)"}`

#### Scenario: DeepSeek API 调用在 15 秒内完成
- **WHEN** Stage 1 DeepSeek API 调用耗时不超过 15 秒
- **THEN** 系统不发送心跳事件，直接发送完成事件

### Requirement: 流水线日志实时输出

`run_full_pipeline.py` 中的关键进度 `print()` 调用 SHALL 使用 `flush=True`，确保 gunicorn daemon 模式下日志实时可见。

#### Scenario: gunicorn daemon 模式运行流水线
- **WHEN** 流水线在 gunicorn daemon 模式下执行
- **THEN** 每个阶段的启动/完成/错误日志 SHALL 立即出现在 journalctl 输出中，无需等待缓冲区满
