## ADDED Requirements

### Requirement: 复用 Stage 1 结果重跑 Stage 1.5-3
系统 SHALL 提供 `run_full_pipeline.py` 脚本，从 `intermediate/stage1_semantic_parse_record.json` 加载已有的 Stage 1 语义解析结果，依次执行 Stage 1.5（M3-Plus 术语展开）、Stage 2（BGE+Reranker 匹配）、Stage 3（结果整合），产出含 `展开项目[]` 数组的新 result JSON。

#### Scenario: 甲状腺癌全流程重跑
- **WHEN** 执行 `python tool/run_full_pipeline.py --guide 甲状腺癌 --disease 甲状腺恶性肿瘤`
- **THEN** 系统加载 `result/甲状腺癌/intermediate/stage1_semantic_parse_record.json` 中的 `parsed_result`，提取 11 个治疗项，经 Stage 1.5 展开后经 Stage 2 匹配，产出 `result/甲状腺癌/result_甲状腺恶性肿瘤.json`

#### Scenario: Stage 1 结果不存在时报错
- **WHEN** 指定的指南没有 `stage1_semantic_parse_record.json` 文件
- **THEN** 系统输出明确错误信息并退出，不回退到 mock 数据

### Requirement: 输出 JSON 包含展开项目数组
result JSON 中每个治疗措施 SHALL 包含 `展开项目` 数组字段，每个展开子项 SHALL 独立携带 `医保核心编码`、`医保核心名称`、`匹配置信度`、`匹配模糊标记`、`项目类别`、`临床科室`、`必要性`、`展开理由` 字段。

#### Scenario: 展开项目结构完整性
- **WHEN** 结果 JSON 中任一治疗措施有展开结果
- **THEN** 其 `展开项目` 数组非空，每个元素包含上述全部字段，`匹配置信度` 为 0-100 的数值

### Requirement: 编码溯源预处理
系统 SHALL 在 Stage 3 之后执行编码溯源预处理，对每个展开子项的 `医保核心编码`，从 svc_all.xlsx 或 med_all.xlsx 中提取同编码前缀的所有编码，写入 `编码溯源` 字段。

#### Scenario: 诊疗项目编码溯源
- **WHEN** 展开子项的编码为 svc 类型（纯数字编码如 "310403012"）
- **THEN** `编码溯源.目录来源` 为 "svc_all"，`编码溯源.附近编码` 包含同前缀（前6位）的所有编码，当前匹配编码标记 `当前匹配: true`

#### Scenario: 药品编码溯源
- **WHEN** 展开子项的编码为 med 类型（以 X 开头如 "XH03AAZ057"）
- **THEN** `编码溯源.目录来源` 为 "med_all"，`编码溯源.附近编码` 包含同前缀（前5位）的所有编码
