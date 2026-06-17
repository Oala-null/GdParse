## Context

Stage 1 通过 `run_stage1()` (guide_processor.py:65) 和 `GuideProcessor.call_llm_api()` (guide_processor.py:233) 两个入口调用 DeepSeek V3 API。两处均硬编码 `max_tokens=4000`，且不检查 `finish_reason`。

当前调用链:
```
pipeline.py SSE → run_stage1() → OpenAI.chat.completions.create(max_tokens=4000)
                                   → response.choices[0].message.content  # 不检查 finish_reason
                                   → json.loads / regex 提取 JSON
                                   → 截断时 raise ValueError
```

脑血管病防治指南已复现此问题: API 返回 10362/11232/10745 字符（恰好撞 4000 token 天花板），JSON 被截断，三种提取方式全部失败。

## Goals / Non-Goals

**Goals:**
- 检测 DeepSeek API 输出截断（`finish_reason == "length"`）
- 自动翻倍 `max_tokens` 重试，让大型指南也能完成 Stage 1
- 提升默认 `max_tokens` 减少常规重试
- 两个调用入口行为一致

**Non-Goals:**
- 不拆分 Stage 1 提取逻辑（不按亚型/schema 分段调用）
- 不修改 prompt 模板或 JSON schema
- 不改变下游 Stage 1.5/2/3/4 的任何接口
- 不修改前端 SSE 事件格式

## Decisions

### Decision 1: 重试策略 — 指数翻倍 + 硬上限

**选择**: `max_tokens` 每次重试翻倍，最多重试 2 次，上限 16384。

重试序列: `8000 → 16000 → 放弃`

**原因**:
- DeepSeek V3 `max_tokens` 上限为 8192（标准）/ 16384（扩展），翻倍策略最多 2 次即可覆盖
- 替代方案"每次 +2000 线性增长"需要更多重试次数，延迟更高
- 如果 16000 tokens 仍不够（约 40000 中文字符），说明指南确实需要拆分方案，重试无意义

### Decision 2: 默认 max_tokens 提升到 8000

**选择**: 初始值从 4000 改为 8000。

**原因**:
- 4000 tokens 对多数内科综合指南偏紧，8000 可覆盖大部分场景
- DeepSeek V3 按实际生成 token 计费，设高上限不会增加正常指南的成本
- 减少不必要的重试，降低延迟

### Decision 3: 抽取公共函数，不重复实现

**选择**: 将重试逻辑封装为内部函数 `_call_deepseek_with_retry()`，`run_stage1()` 和 `call_llm_api()` 都调用它。

**原因**:
- 现有两处调用逻辑几乎相同（构建 client → create → 取 content）
- 避免 explore 阶段发现的 P2 问题 #11（两份代码不同步）
- 替代方案"各自内联重试"会导致代码重复且维护成本高

### Decision 4: finish_reason 防御性检查

**选择**: `finish_reason` 不是 `"stop"` 时一律视为截断（而非仅检查 `== "length"`）。

**原因**:
- DeepSeek API 兼容 OpenAI 格式，但返回值可能有细微差异
- 防御性检查避免 `finish_reason` 为 `None`、`"error"` 或其他未知值时漏检

## Risks / Trade-offs

| 风险 | 缓解 |
|------|------|
| DeepSeek API 不返回 `finish_reason` 或返回 `None` | 防御性检查: `finish_reason != "stop"` 时视为截断，同时保留现有 JSON 解析兜底（截断但碰巧合法的 JSON 也能用） |
| 重试 2 次后仍截断 | 最终 raise 原有 ValueError，错误信息中增加 `max_tokens` 已达上限提示，引导用户考虑拆分方案 |
| 重试增加 API 调用成本 | 仅在截断时触发，正常指南（甲状腺癌等）一次即成功；日志中打印重试原因，可监控频率 |
| `max_tokens=16384` 超出 DeepSeek 当前限制 | 用 `min(doubled, MAX_CEILING)` 保护，如果翻倍后等于当前值则不重试直接报错 |
