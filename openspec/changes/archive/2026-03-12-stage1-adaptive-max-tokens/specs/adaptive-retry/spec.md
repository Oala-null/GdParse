## ADDED Requirements

### Requirement: 检测 API 输出截断
系统在每次 DeepSeek API 调用后 SHALL 检查 `response.choices[0].finish_reason`。当 `finish_reason` 不等于 `"stop"` 时，系统 MUST 将该响应视为截断输出。

#### Scenario: 正常完成
- **WHEN** DeepSeek API 返回 `finish_reason == "stop"`
- **THEN** 系统正常提取 JSON，不触发重试

#### Scenario: 输出被截断
- **WHEN** DeepSeek API 返回 `finish_reason == "length"`
- **THEN** 系统将该响应标记为截断，触发重试机制

#### Scenario: finish_reason 为 None 或未知值
- **WHEN** DeepSeek API 返回 `finish_reason` 为 `None` 或非 `"stop"` 的未知值
- **THEN** 系统仍尝试 JSON 解析，若解析失败则触发重试机制

### Requirement: 自适应 max_tokens 重试
当检测到输出截断时，系统 SHALL 自动将 `max_tokens` 翻倍并重新调用 API，最多重试 2 次。

#### Scenario: 首次截断后重试成功
- **WHEN** 初始调用 (max_tokens=8000) 返回 `finish_reason == "length"`
- **THEN** 系统以 `max_tokens=16000` 重新调用 API
- **AND** 若第二次返回 `finish_reason == "stop"`，正常提取 JSON

#### Scenario: 重试次数耗尽
- **WHEN** 已重试 2 次仍返回 `finish_reason != "stop"` 且 JSON 解析失败
- **THEN** 系统抛出 ValueError，错误信息中包含 "max_tokens 已达上限" 提示

#### Scenario: 翻倍后触达上限
- **WHEN** `max_tokens` 翻倍后超过 MAX_CEILING (16384)
- **THEN** 系统使用 `min(doubled, 16384)` 作为重试值
- **AND** 若重试值等于上一次值，则不再重试，直接报错

### Requirement: 默认 max_tokens 提升
`run_stage1()` 和 `call_llm_api()` 的默认 `max_tokens` SHALL 从 4000 提升为 8000。

#### Scenario: 短指南一次通过
- **WHEN** 处理甲状腺癌等短指南（输出 < 8000 tokens）
- **THEN** 一次调用即完成，无重试，行为与改动前一致

#### Scenario: 长指南首次即通过
- **WHEN** 处理脑血管病等长指南，输出在 4000-8000 tokens 之间
- **THEN** 提升后的默认值 8000 一次即可完成，无需重试

### Requirement: 重试日志
每次重试 SHALL 打印警告日志，包含截断原因、当前 max_tokens 值、即将重试的 max_tokens 值。

#### Scenario: 重试时打印日志
- **WHEN** 检测到截断并准备重试
- **THEN** 打印 `[Stage 1] ⚠️ 输出被截断 (finish_reason={reason})，max_tokens {current} → {next}，重试中...`

### Requirement: 公共调用函数
重试逻辑 SHALL 封装为公共内部函数，`run_stage1()` 和 `GuideProcessor.call_llm_api()` 两个入口 MUST 共用同一实现。

#### Scenario: 两个入口行为一致
- **WHEN** 分别通过 `run_stage1()` (SSE 流水线) 和 `GuideProcessor.process_guide()` (CLI) 处理同一指南
- **THEN** 两者的重试行为、日志格式、max_tokens 默认值完全一致
