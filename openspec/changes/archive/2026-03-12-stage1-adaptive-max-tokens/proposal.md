## Why

Stage 1 语义解析调用 DeepSeek V3 时硬编码 `max_tokens=4000`。对于内容丰富的伞状指南（如"脑血管病防治指南"涵盖脑梗死、脑出血、蛛网膜下腔出血等多个亚型），生成的 JSON 远超 4000 tokens，导致输出被截断、JSON 不完整、解析失败，整条流水线中断。

现有代码未检查 `finish_reason`，无法区分"输出完成"和"输出被截断"，截断后直接报错 `无法从 AI 响应中提取 JSON`，没有任何恢复机制。

## What Changes

- **自适应重试机制**: 调用 DeepSeek 后检查 `finish_reason`，若为 `"length"`（截断），自动翻倍 `max_tokens` 并重试，最多重试 2 次
- **提升默认 max_tokens**: 从 4000 提升到 8000，减少不必要的重试
- **截断日志**: 重试时打印警告日志，记录截断信息和重试参数
- **max_tokens 上限保护**: 设置 ceiling（如 16384），防止翻倍后超出 API 限制
- **双入口同步修复**: `run_stage1()` 独立函数和 `GuideProcessor.call_llm_api()` 类方法两处调用点统一改造

## Capabilities

### New Capabilities
- `adaptive-retry`: Stage 1 DeepSeek API 调用的自适应 max_tokens 重试机制，包括 finish_reason 检测、指数退避翻倍、上限保护、重试日志

### Modified Capabilities
(无已有 spec 需修改)

## Impact

- **代码文件**: `src/tool/guide_processor.py` — `run_stage1()` 函数 (line 125-161) 和 `call_llm_api()` 方法 (line 233-258)
- **API 成本**: 重试时会多消耗 1-2 次 API 调用，但仅在截断时触发，不影响正常指南
- **兼容性**: 输出格式不变 (`stage1_semantic_parse_record.json`)，下游 Stage 1.5/2/3/4 无需改动
- **已有指南**: 甲状腺癌等短指南不受影响（4000 tokens 即可完成，不会触发重试）
