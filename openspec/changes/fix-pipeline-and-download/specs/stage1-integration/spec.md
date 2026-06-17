## ADDED Requirements

### Requirement: SSE 流水线自动执行 Stage 1
当用户从前端触发解析且 Stage 1 结果不存在时，系统 SHALL 自动调用 DeepSeek V3 执行 Stage 1 语义解析，然后继续 Stage 1.5→4。

#### Scenario: 新指南首次解析（Stage 1 不存在）
- **WHEN** 用户点击未解析的指南并确认运行流水线
- **AND** `result/{guide_name}/intermediate/stage1_semantic_parse_record.json` 不存在
- **THEN** 系统自动调用 DeepSeek V3 执行 Stage 1 语义解析，生成 `stage1_semantic_parse_record.json`，然后续跑 Stage 1.5→2→2.5→3→4

#### Scenario: 已有 Stage 1 结果（跳过）
- **WHEN** 用户点击已有 Stage 1 结果的指南并确认运行流水线
- **AND** `result/{guide_name}/intermediate/stage1_semantic_parse_record.json` 已存在
- **THEN** 系统跳过 Stage 1，直接从 Stage 1.5 开始执行

### Requirement: Stage 1 独立函数
Stage 1 语义解析逻辑 SHALL 从 `guide_processor.py` 提取为可独立调用的函数 `run_stage1(guide_name, disease_name)`。

#### Scenario: 独立调用 Stage 1
- **WHEN** `run_stage1("甲状腺癌", "甲状腺恶性肿瘤")` 被调用
- **THEN** 函数加载 `pdf_result/{guide_name}/text.txt`，调用 DeepSeek V3 API，将结果保存到 `result/{guide_name}/intermediate/stage1_semantic_parse_record.json`

#### Scenario: PDF 文本缺失时报错
- **WHEN** `run_stage1()` 被调用但 `pdf_result/{guide_name}/text.txt` 不存在
- **THEN** 函数抛出明确错误："PDF 文本文件不存在，请先上传并提取 PDF"

### Requirement: SSE 推送 Stage 1 进度
流水线 SHALL 通过 SSE 推送 Stage 1 执行状态。

#### Scenario: Stage 1 执行中推送进度
- **WHEN** Stage 1 开始执行
- **THEN** SSE 推送 `{stage: "1", status: "running", message: "语义解析中（DeepSeek V3）..."}`

#### Scenario: Stage 1 完成推送进度
- **WHEN** Stage 1 执行成功
- **THEN** SSE 推送 `{stage: "1", status: "done", message: "语义解析完成"}`

#### Scenario: Stage 1 跳过推送进度
- **WHEN** Stage 1 结果已存在被跳过
- **THEN** SSE 推送 `{stage: "1", status: "skipped", message: "Stage 1 结果已存在，跳过"}`

### Requirement: 前端进度条覆盖 Stage 1
前端进度条 SHALL 包含 Stage 1 阶段的进度映射。

#### Scenario: 进度条显示 Stage 1
- **WHEN** 收到 `stage: "1"` 的 SSE 事件
- **THEN** 进度条填充到 10%，文字显示"语义解析中..."
