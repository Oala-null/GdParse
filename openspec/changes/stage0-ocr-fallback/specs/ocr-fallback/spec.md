## ADDED Requirements

### Requirement: 逐页混合检测与 OCR 降级
系统 SHALL 在提取 PDF 文本时对每一页执行混合检测：先用 pdfplumber 提取文本，当文本不足且页面含图片对象时自动降级到 OCR 识别。

#### Scenario: 纯文本页正常提取
- **WHEN** pdfplumber 对某页提取的文本 ≥ 50 字符
- **THEN** 系统采用 pdfplumber 提取结果，不触发 OCR

#### Scenario: 扫描页自动 OCR
- **WHEN** pdfplumber 对某页提取的文本 < 50 字符，且该页含有占页面面积 50% 以上的图片对象
- **THEN** 系统将该页渲染为 300dpi 图片，使用 PaddleOCR 识别文字，采用 OCR 结果

#### Scenario: 空白/分隔页跳过
- **WHEN** pdfplumber 对某页提取的文本 < 50 字符，且该页不含符合尺寸条件的图片对象
- **THEN** 系统跳过该页，不做 OCR

#### Scenario: 混合 PDF 逐页处理
- **WHEN** PDF 中部分页面为文本页、部分页面为扫描页
- **THEN** 系统对每页独立判定，文本页用 pdfplumber 结果，扫描页用 OCR 结果，最终合并为完整文本

### Requirement: OCR 引擎懒加载
系统 SHALL 仅在首次遇到需要 OCR 的扫描页时初始化 PaddleOCR 引擎，且在进程生命周期内复用同一实例。

#### Scenario: 纯文本 PDF 不加载 OCR
- **WHEN** 整份 PDF 所有页面均为文本页（pdfplumber 提取 ≥ 50 字符）
- **THEN** PaddleOCR 引擎不被初始化，无额外内存和时间开销

#### Scenario: 首次扫描页触发加载
- **WHEN** 遍历到第一个扫描页
- **THEN** 系统初始化 PaddleOCR 引擎（use_gpu=False），后续扫描页复用该实例

### Requirement: 提取结果统计
`PdfParser.extract_text()` SHALL 返回包含文本内容和提取统计的结构化结果。

#### Scenario: 返回逐页统计
- **WHEN** PDF 提取完成
- **THEN** 返回结果包含 `text`（完整文本）和 `stats` 字典，stats 包含 `total_pages`、`text_pages`、`ocr_pages`、`blank_pages` 四个整数字段

#### Scenario: 向后兼容 str 调用
- **WHEN** 外部代码将 `extract_text()` 返回值作为字符串使用
- **THEN** `ExtractResult` 类 SHALL 实现 `__str__()` 方法返回 `self.text`

### Requirement: OCR 进度回调
`PdfParser.extract_text()` SHALL 接受可选的 `progress_callback` 参数，用于在 OCR 过程中通知调用方当前进度。

#### Scenario: OCR 逐页回调
- **WHEN** 系统对某页执行 OCR
- **THEN** 调用 `progress_callback(current_page, total_pages, message)` 通知进度，message 包含"OCR识别中"字样

#### Scenario: 无回调时静默运行
- **WHEN** 调用方未提供 `progress_callback`
- **THEN** 系统通过 print() 输出进度日志，行为与当前一致

### Requirement: PaddleOCR 依赖声明
`requirements.txt` SHALL 包含 `PyMuPDF`、`paddlepaddle`、`paddleocr` 依赖项。

#### Scenario: 新环境安装依赖
- **WHEN** 在新环境执行 `pip install -r requirements.txt`
- **THEN** PyMuPDF 和 PaddleOCR 被自动安装，OCR 功能可用
