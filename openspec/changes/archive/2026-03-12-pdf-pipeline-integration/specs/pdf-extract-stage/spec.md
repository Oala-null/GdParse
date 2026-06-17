## ADDED Requirements

### Requirement: 流水线自动提取 PDF 文本
当用户触发流水线解析时，系统 SHALL 在 Stage 1 之前自动将 `pdf_source/` 中的 PDF 文件提取为纯文本，保存到 `pdf_result/{guide_name}/text.txt`。

#### Scenario: 正常 PDF 提取
- **WHEN** 用户触发流水线解析，且 `pdf_source/{filename}` 存在，且 `pdf_result/{guide_name}/text.txt` 不存在
- **THEN** 系统调用 PdfGuideParser.parse_and_save() 提取文本，通过 SSE 推送 `{"stage": "0", "status": "done", "message": "文本提取完成 (N 字符)"}` 事件

#### Scenario: text.txt 已存在时跳过
- **WHEN** 用户触发流水线解析，且 `pdf_result/{guide_name}/text.txt` 已存在
- **THEN** 系统跳过提取步骤，通过 SSE 推送 `{"stage": "0", "status": "skipped"}` 事件

#### Scenario: PDF 文件不存在
- **WHEN** 用户触发流水线解析，但 `pdf_source/{filename}` 不存在
- **THEN** 系统通过 SSE 推送 `{"stage": "error", "status": "failed", "message": "PDF 文件不存在: ..."}` 事件并终止流水线

#### Scenario: 提取结果为空文本
- **WHEN** PDF 提取完成，但 text.txt 字符数 < 100
- **THEN** 系统通过 SSE 推送 `{"stage": "0", "status": "warning", "message": "提取文本过短(N字符)，可能为扫描版PDF"}` 警告事件，但不终止流水线

### Requirement: 上传文件名规范化
系统 SHALL 将上传的 PDF 文件名规范化为干净的 guide_name，用于后续所有目录和数据存储。

#### Scenario: 去除 [PDF]_ 前缀
- **WHEN** filename 为 `"[PDF]_乳腺癌诊疗指南.pdf"`
- **THEN** guide_name 规范化为 `"乳腺癌诊疗指南"`

#### Scenario: 去除 _N 数字后缀
- **WHEN** filename 为 `"[PDF]_乳腺癌诊疗指南_1.pdf"`
- **THEN** guide_name 规范化为 `"乳腺癌诊疗指南"`

#### Scenario: 普通文件名不变
- **WHEN** filename 为 `"急性心肌梗死中西医结合诊疗指南.pdf"`
- **THEN** guide_name 规范化为 `"急性心肌梗死中西医结合诊疗指南"`

#### Scenario: 无扩展名文件名
- **WHEN** filename 为 `"甲状腺癌"`（无 .pdf 后缀）
- **THEN** guide_name 规范化为 `"甲状腺癌"`

### Requirement: pdfplumber 依赖声明
`requirements.txt` SHALL 包含 `pdfplumber>=0.11` 依赖项。

#### Scenario: 新环境安装依赖
- **WHEN** 在新环境执行 `pip install -r requirements.txt`
- **THEN** pdfplumber 被自动安装，`PdfParser.is_available()` 返回 True

### Requirement: _count_nodes 诊断日志
`_count_nodes()` 的异常处理 SHALL 记录 debug 级别日志，包含异常信息和 graph_data 前 200 字符预览。

#### Scenario: JSON 解析异常
- **WHEN** `_count_nodes` 因 JSON 解析失败进入 except 分支
- **THEN** 日志记录 `logger.debug(f"_count_nodes 解析失败: {e}, data_preview=...")` 并返回 0
