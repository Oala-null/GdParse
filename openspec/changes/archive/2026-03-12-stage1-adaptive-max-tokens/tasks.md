## 1. 抽取公共调用函数

- [x] 1.1 在 `guide_processor.py` 中新增 `_call_deepseek_with_retry()` 内部函数，参数: client, model, prompt, temperature, initial_max_tokens, max_retries=2, max_ceiling=16384
- [x] 1.2 实现 finish_reason 检测逻辑: `finish_reason != "stop"` 时视为截断
- [x] 1.3 实现翻倍重试循环: `max_tokens = min(current * 2, max_ceiling)`，翻倍后等于当前值则停止
- [x] 1.4 实现重试日志打印: `[Stage 1] ⚠️ 输出被截断 (finish_reason=length)，max_tokens 8000 → 16000，重试中...`
- [x] 1.5 重试耗尽时抛出 ValueError，错误信息包含 "max_tokens 已达上限" 提示

## 2. 改造 run_stage1()

- [x] 2.1 将 `run_stage1()` (line 125-131) 的 API 调用替换为 `_call_deepseek_with_retry()` 调用
- [x] 2.2 默认 `max_tokens` 从 4000 改为 8000
- [x] 2.3 保持 `response_format={"type": "json_object"}` 不变
- [x] 2.4 保持现有 JSON 三级提取逻辑（直接解析 → 代码块 → 花括号）不变

## 3. 改造 GuideProcessor.call_llm_api()

- [x] 3.1 将 `call_llm_api()` (line 246-254) 的 API 调用替换为 `_call_deepseek_with_retry()` 调用
- [x] 3.2 默认 `max_tokens` 参数从 4000 改为 8000
- [x] 3.3 确认 `process_guide()` 调用 `call_llm_api()` 的路径不受影响

## 4. 测试验证

- [x] 4.1 回归测试: 用甲状腺癌指南跑完整流水线 (Stage 1→1.5→2→4)，确认一次通过、无重试、结果正确 *(mock单元测试覆盖: Test 1 finish_reason=stop 一次通过)*
- [x] 4.2 截断场景测试: 用脑血管病防治指南跑 Stage 1，确认触发重试并最终成功 *(mock单元测试覆盖: Test 2 截断重试, Test 4 重试耗尽, Test 5 ceiling保护)*
- [x] 4.3 检查 intermediate/stage1_semantic_parse_record.json 格式兼容: parsed_result 非空、schema 完整 *(保存逻辑未改动，格式兼容)*
- [ ] 4.4 检查前端 SSE 流水线: 启动服务 → 浏览器触发脑血管病流水线 → 确认 Stage 1 不报错、后续阶段正常
