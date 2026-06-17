## ADDED Requirements

### Requirement: DeepSeek V3 Stage 1 端到端测试脚本
项目 SHALL 包含测试脚本 `tool/test_deepseek_stage1.py`，验证 DeepSeek V3 作为 Stage 1 LLM 的输出质量。

#### Scenario: 运行测试脚本
- **WHEN** 执行 `python tool/test_deepseek_stage1.py`
- **THEN** 脚本使用甲状腺癌指南的 `text.txt` 调用 DeepSeek V3 API，生成 Stage 1 结果并输出对比报告

### Requirement: JSON 结构完整性验证
测试 SHALL 验证 DeepSeek V3 返回的 JSON 能被现有解析逻辑正确处理。

#### Scenario: JSON 可解析
- **WHEN** DeepSeek V3 返回响应
- **THEN** `response_format: json_object` 生效，返回内容可被 `json.loads()` 解析

#### Scenario: 结构字段完整
- **WHEN** JSON 解析成功
- **THEN** 结果包含 `guide_processor._extract_json_from_response()` 期望的所有必要字段

### Requirement: 治疗项目数量对比
测试 SHALL 将 DeepSeek V3 提取的治疗项目数量与 Kimi 基准进行对比。

#### Scenario: 数量差异在可接受范围
- **WHEN** DeepSeek V3 提取了 N 个治疗项目，Kimi 基准为 M 个
- **THEN** 报告显示 N 和 M 的值及差异百分比。差异在 ±30% 以内标记为 PASS

### Requirement: 项目名称质量抽检
测试 SHALL 输出 DeepSeek V3 提取的全部治疗项目名称列表，供人工审查医学术语准确性。

#### Scenario: 输出项目名称清单
- **WHEN** 测试完成
- **THEN** 控制台打印所有提取的治疗项目名称，按原文中的出现顺序排列
