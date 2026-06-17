## ADDED Requirements

### Requirement: SSE 输出 SHALL 在 Windows 环境正确传输中文

Pipeline SSE 事件流 MUST 在 Windows cp1252 默认编码环境下正常传输包含中文字符的消息，不得触发 charmap 编码错误。

#### Scenario: Stage 1 解析失败时显示中文错误消息
- **WHEN** Stage 1 语义解析抛出包含中文的异常（如网络错误、JSON 解析失败）
- **THEN** SSE 事件流正常返回 JSON 数据，前端 toast 显示完整的中文错误消息，不出现 charmap 编码错误

#### Scenario: 流水线各阶段正常运行时的中文进度消息
- **WHEN** 流水线正常执行各阶段（Stage 1→1.5→2→4）
- **THEN** 每个阶段的中文进度消息（如"语义解析中"、"术语展开中"）通过 SSE 正确传输到前端

### Requirement: 进程级 UTF-8 编码配置

FastAPI 应用启动时 MUST 将标准输出和标准错误流配置为 UTF-8 编码，确保所有输出路径编码一致。

#### Scenario: 服务器启动时自动配置编码
- **WHEN** 通过 `uvicorn api.main:app` 启动服务
- **THEN** `sys.stdout` 和 `sys.stderr` 编码为 UTF-8，后续所有输出不受 Windows 默认编码影响
