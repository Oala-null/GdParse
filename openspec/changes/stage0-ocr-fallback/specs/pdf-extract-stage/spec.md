## MODIFIED Requirements

### Requirement: 流水线自动提取 PDF 文本
当用户触发流水线解析时，系统 SHALL 在 Stage 1 之前自动将 `pdf_source/` 中的 PDF 文件提取为纯文本（支持文本 PDF 和扫描版 PDF），保存到 `pdf_result/{guide_name}/text.txt`。

#### Scenario: 正常 PDF 提取
- **WHEN** 用户触发流水线解析，且 `pdf_source/{filename}` 存在，且 `pdf_result/{guide_name}/text.txt` 不存在
- **THEN** 系统调用 PdfGuideParser.parse_and_save() 提取文本（自动处理文本页和扫描页），通过 SSE 推送 `{"stage": "0", "status": "done", "message": "文本提取完成 (N页文本 + M页OCR, 共X字符)"}` 事件

#### Scenario: text.txt 已存在时跳过
- **WHEN** 用户触发流水线解析，且 `pdf_result/{guide_name}/text.txt` 已存在
- **THEN** 系统跳过提取步骤，通过 SSE 推送 `{"stage": "0", "status": "skipped"}` 事件

#### Scenario: PDF 文件不存在
- **WHEN** 用户触发流水线解析，但 `pdf_source/{filename}` 不存在
- **THEN** 系统通过 SSE 推送 `{"stage": "error", "status": "failed", "message": "PDF 文件不存在: ..."}` 事件并终止流水线

#### Scenario: OCR 降级后仍无文本
- **WHEN** PDF 提取完成（含 OCR 降级），但 text.txt 字符数仍 < 100
- **THEN** 系统通过 SSE 推送 `{"stage": "0", "status": "warning", "message": "提取文本过短(N字符)，OCR未能识别有效内容"}` 警告事件，但不终止流水线

#### Scenario: OCR 过程中推送进度
- **WHEN** 系统检测到扫描页并开始 OCR
- **THEN** 通过 SSE 推送 `{"stage": "0", "status": "running", "message": "OCR识别中 (第N/M页)..."}` 进度事件
