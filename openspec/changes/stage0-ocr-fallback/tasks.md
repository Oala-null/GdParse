## 1. 依赖安装

- [x] 1.1 在 `requirements.txt` 中新增 `PyMuPDF`、`paddlepaddle`、`paddleocr` 依赖项（锁定兼容版本）
- [x] 1.2 本地 `pip install` 验证安装成功，确认 `import fitz` 和 `from paddleocr import PaddleOCR` 可用

## 2. 核心改造 — PdfParser.extract_text()

- [x] 2.1 在 `src/parsers/pdf_parser.py` 中新增 `ExtractResult` dataclass（含 `text: str`、`stats: dict`、`__str__()` 方法）
- [x] 2.2 新增模块级 OCR 懒加载函数 `_get_ocr_engine()` — 首次调用时初始化 PaddleOCR(use_gpu=False, lang='ch')，后续返回缓存实例
- [x] 2.3 新增辅助函数 `_page_has_large_image(fitz_page)` — 使用 PyMuPDF 的 `get_images()` + 图片尺寸检测（宽或高 > 页面 50%）判定是否为扫描页
- [x] 2.4 新增辅助函数 `_ocr_page(fitz_page, ocr_engine)` — PyMuPDF 渲染页面为 300dpi pixmap → 转 PIL Image/numpy → PaddleOCR 识别 → 返回文本
- [x] 2.5 改造 `extract_text()` 方法：新增 `progress_callback` 可选参数；逐页执行三级判定（文本页/扫描页/空白页）；返回 `ExtractResult`
- [x] 2.6 更新 `extract_text()` 内部的进度输出：文本页 print 常规日志，扫描页调用 `progress_callback`（如有）+ print OCR 进度

## 3. 上层适配

- [x] 3.1 更新 `src/tool/pdf_to_structured_json.py` 中 `PdfToStructuredJson.parse()` 的 `extract_text()` 调用：从 `text = extract_text()` 改为 `result = extract_text(); text = result.text`
- [x] 3.2 更新 `src/api/routers/pipeline.py` Stage 0 部分：传入 `progress_callback` 生成 SSE 进度事件；完成后使用 `stats` 生成精确的完成消息
- [x] 3.3 更新 `pipeline.py` 中"提取文本过短"的警告消息：从"可能为扫描版PDF"改为"OCR未能识别有效内容"

## 4. 验证

- [x] 4.1 用已有的纯文本 PDF（甲状腺癌.pdf）测试：确认行为不变，OCR 引擎不被初始化
- [x] 4.2 用扫描版或混合 PDF 测试：确认 OCR 降级正常工作，text.txt 非空
- [x] 4.3 端到端测试：启动 uvicorn → 前端上传 PDF → 流水线 Stage 0 → 确认 SSE 事件包含 OCR 进度和统计信息
- [x] 4.4 确认 SSE 心跳在 OCR 长任务期间正常发送，连接不断开

## 5. 部署

- [x] 5.1 在生产服务器 (192.168.31.62) 安装新依赖：`pip install PyMuPDF paddlepaddle paddleocr`
- [x] 5.2 预下载 PaddleOCR 模型：运行一次 OCR 触发自动下载，确认模型缓存到位
- [x] 5.3 重启 gdparse 服务并用扫描版 PDF 验证 OCR 降级生效
