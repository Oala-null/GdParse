## Why

当前 Stage 0 使用 pdfplumber 提取 PDF 文本，但 pdfplumber 只能解析内嵌文字流对象。用户从网络下载的临床指南 PDF 有相当比例是扫描版（页面为图片），或封面/图表页为图片而正文为文本的混合版。这些 PDF 提取出 0 字符，触发"提取文本过短"警告后流水线实质失效。用户无法区分 PDF 类型，系统需要自动处理。

## What Changes

- 在 `PdfParser.extract_text()` 内部增加**逐页混合检测**：先用 pdfplumber 提取，字符数不足且页面含图片对象时自动降级到 OCR
- 新增 OCR 提取能力：PyMuPDF 渲染页面为图片 → PaddleOCR 识别文字
- OCR 引擎**懒加载**：仅在首次遇到扫描页时初始化，纯文本 PDF 零额外开销
- SSE 进度增强：OCR 过程逐页推送进度 + 最终统计区分文本页/OCR页/空白页
- `requirements.txt` 新增 PyMuPDF、PaddleOCR 依赖

## Capabilities

### New Capabilities
- `ocr-fallback`: 逐页动态检测扫描页并自动 OCR 降级，覆盖纯扫描、混合、带保护等 PDF 类型

### Modified Capabilities
- `pdf-extract-stage`: 原"提取结果为空文本"场景变更为自动 OCR 降级而非仅警告；新增 OCR 相关 SSE 事件和统计信息

## Impact

- **代码**: `src/parsers/pdf_parser.py` (核心改造)、`src/api/routers/pipeline.py` (SSE 进度增强)
- **依赖**: 新增 `PyMuPDF`、`paddlepaddle`、`paddleocr` (requirements.txt)
- **部署**: 生产服务器需 `pip install` 新依赖；PaddleOCR 首次运行自动下载模型 (~100MB)；OCR 使用 CPU 模式，不影响 sglang GPU 分配
- **前端**: 无变更，SSE 事件格式向后兼容
