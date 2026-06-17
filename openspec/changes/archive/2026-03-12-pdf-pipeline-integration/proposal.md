## Why

用户上传 PDF 指南后点击"解析"，流水线立即在 Stage 1 报错：`PDF 文本文件不存在`。原因是 `/api/upload` 只把 PDF 存入 `pdf_source/`，而 Stage 1 期望从 `pdf_result/{guide_name}/text.txt` 读取预提取的纯文本——**中间的 PDF→text 提取步骤从未被自动调用**。目前只有甲状腺癌指南因手工准备了 text.txt 才能跑通，所有新上传的 PDF 都会失败。

实测确认 `PdfGuideParser.parse_and_save()` 能正常提取（乳腺癌 113 页 → 53666 字符），问题仅在于流水线没有串联这一步。

## What Changes

- **新增 Stage 0（PDF 提取）**：在 `pipeline.py` 的 Stage 1 之前自动调用 `PdfGuideParser.parse_and_save()`，从 `pdf_source/{filename}` 提取文本到 `pdf_result/{guide_name}/text.txt`
- **新增 filename → guide_name 规范化**：清洗上传文件名中的 `[PDF]_` 前缀和 `_N` 后缀，得到干净的 guide_name（如 `"[PDF]_乳腺癌诊疗指南_1.pdf"` → `"乳腺癌诊疗指南"`）
- **补充 pdfplumber 依赖**：requirements.txt 中添加 `pdfplumber>=0.11`
- **补充 `_count_nodes` 诊断日志**：在静默 `except Exception: return 0` 处添加 `logger.debug`，为后续 0 节点 bug 定位提供数据
- **补全 `delete_graph` 资源清理**：删除指南时同步清理 `result/{name}/` 目录和 `pdf_result/{name}/` 目录，防止残留数据导致重新导入时跳过 Stage 1

## Capabilities

### New Capabilities
- `pdf-extract-stage`: PDF 上传后的自动文本提取能力（Stage 0），包括文件名规范化和幂等检测
- `pipeline-cleanup`: 删除指南时完整清理所有关联资源（DB 记录 + 文件系统）

### Modified Capabilities
_(无现有 spec 需要修改)_

## Impact

- **后端代码**：`src/api/routers/pipeline.py`（新增 Stage 0 逻辑）、`src/api/services/graph_db_service.py`（delete_graph 补全 + _count_nodes 日志）
- **依赖**：requirements.txt 新增 pdfplumber
- **文件系统**：`pdf_result/` 目录会被自动创建和填充
- **前端**：SSE 进度条需要处理新的 Stage 0 事件
- **衍生风险**：filename 规范化逻辑需要覆盖多种上传文件名格式；Stage 0 执行时间取决于 PDF 页数（大指南可能 30s+）
