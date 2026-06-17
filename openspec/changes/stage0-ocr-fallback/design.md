## Context

GdParse Stage 0 当前使用 pdfplumber 提取 PDF 文本。pdfplumber 通过解析 PDF 内嵌文字流对象工作，对原生文本 PDF 效果优秀（甲状腺癌 82K 字符、乳腺癌 142K 字符）。但扫描版 PDF（页面为图片、无文字层）提取结果为 0 字符。

用户上传的网络下载指南有三种情况：
- 原生文本 PDF — pdfplumber 正常工作
- 纯扫描 PDF — 全部页面为图片，pdfplumber 提取 0 字符
- 混合 PDF — 部分页面（封面、图表）为图片，正文为文本

当前代码在 `pipeline.py:113` 检测到 `< 100 字符` 时仅发出 warning，不做任何补救。

调用链：
```
pipeline.py → PdfGuideParser.parse_and_save() → PdfToStructuredJson.parse()
  → PdfParser.extract_text()  ← 改造点
       → pdfplumber 逐页提取
```

生产环境：192.168.31.62, Ubuntu 24.10, RTX 5880 Ada 48GB (sglang 占用 ~90% VRAM)。

## Goals / Non-Goals

**Goals:**
- 用户上传任意 PDF（文本/扫描/混合），Stage 0 均能提取出可用文本
- 逐页动态检测：文本页用 pdfplumber，扫描页用 OCR，空白页跳过
- OCR 引擎懒加载：纯文本 PDF 零额外开销
- SSE 进度反馈：OCR 过程可观测，用户知道系统在工作
- 对上层代码（PdfToStructuredJson、pipeline.py）侵入最小

**Non-Goals:**
- 不处理加密/密码保护 PDF（需要解密密钥，超出范围）
- 不追求 OCR 100% 准确率（医学术语可能有误，Stage 1 LLM 有一定纠错能力）
- 不替换 pdfplumber（文本 PDF 用 pdfplumber 速度更快、质量更好）
- 不改变 Stage 1 及后续阶段的逻辑

## Decisions

### Decision 1: OCR 引擎选择 PaddleOCR (CPU 模式)

**选择**：PaddleOCR + `use_gpu=False`

**替代方案**：
- RapidOCR — 更轻量 (~30MB)，但中文医学文本精度略低于 PaddleOCR
- Tesseract — 需要安装系统包 + 中文语言包，部署复杂
- Marker — 输出 markdown 格式，需要二次清洗；模型 2GB+，过重
- EasyOCR — 依赖 PyTorch，与 PaddleOCR 相比中文质量无优势

**理由**：
- PaddleOCR 中文识别质量业界最强，特别适合医学文献的密集文字
- CPU 模式避免与 sglang 竞争 GPU VRAM（sglang 预分配 90%）
- OCR 使用频率低（仅扫描版 PDF），CPU 速度可接受（46 页 ≈ 3-5 分钟）
- OCR 在 Stage 0，LLM 在 Stage 1，时间上串行，不存在资源竞争

### Decision 2: 页面渲染使用 PyMuPDF

**选择**：`PyMuPDF (fitz)` 渲染 PDF 页为图片

**替代方案**：`pdf2image` + poppler

**理由**：
- PyMuPDF 纯 Python 包，pip install 即可，无系统依赖
- pdf2image 依赖 poppler 系统包，Windows 需额外下载配置
- PyMuPDF 还提供 `page.get_images()` API 用于检测页面是否含图片对象

### Decision 3: 逐页混合检测策略

**选择**：三级判定逻辑

```
每页:
  1. pdfplumber.extract_text()
  2. if 字符数 >= 50 → 采用文本结果（文本页）
  3. elif PyMuPDF page.get_images() 有图片 → OCR 该页（扫描页）
  4. else → 跳过（空白/分隔页）
```

**替代方案**：
- 全局检测（整个 PDF 提取 < 100 字符才 OCR 全部页面）→ 混合 PDF 会对文本页做无意义 OCR
- 用户手动选择 OCR 模式 → 用户无法判断 PDF 类型，增加操作负担

**理由**：
- 逐页检测可精确处理混合 PDF（封面 OCR + 正文 pdfplumber）
- 50 字符阈值：一行中文约 20-40 字符，< 50 基本可判定该页无有效文本
- `get_images()` 检测避免对真正空白页做无意义 OCR

### Decision 4: 改造点定在 PdfParser.extract_text() 内部

**选择**：在 `pdf_parser.py` 的 `extract_text()` 方法内部增加 OCR 降级

**替代方案**：在 `pipeline.py` 中检测并调用独立 OCR 模块

**理由**：
- `extract_text()` 是唯一的文本提取入口，在此处改造对上层完全透明
- `PdfToStructuredJson.parse()`、`PdfGuideParser.parse_and_save()` 和 `pipeline.py` 均不需要修改
- 保持单一职责：`PdfParser` 负责"从 PDF 提取文本"，OCR 是实现细节

### Decision 5: 进度回调 + 返回统计

**选择**：`extract_text()` 新增可选 `progress_callback` 参数 + 返回值从 `str` 改为 `ExtractResult` dataclass

```python
@dataclass
class ExtractResult:
    text: str
    stats: dict  # {"total_pages": 46, "text_pages": 40, "ocr_pages": 5, "blank_pages": 1}
```

**替代方案**：仅保留 print() 日志

**理由**：
- 回调解决实时进度问题（OCR 可能耗时 3-5 分钟，用户需要看到进度）
- stats 让 pipeline.py 能生成精确的 SSE 消息："文本提取完成 (40页文本 + 5页OCR, 共12345字符)"
- 返回值类型变更需要更新 `PdfToStructuredJson.parse()` 中的调用方（从 `text = extract_text()` 改为 `result = extract_text(); text = result.text`）

### Decision 6: OCR 引擎懒加载 + 模块级单例

**选择**：模块级 `_ocr_engine = None`，首次遇到扫描页时初始化，后续复用

**理由**：
- PaddleOCR 初始化加载模型需要 ~5 秒
- 懒加载保证纯文本 PDF 零额外开销
- 单例避免多次初始化浪费

## Risks / Trade-offs

| 风险 | 严重性 | 缓解措施 |
|------|--------|---------|
| PaddleOCR CPU 模式下 OCR 速度慢（3-5 分钟/份） | 中 | SSE 逐页进度回调；OCR 不频繁，用户可接受 |
| PaddleOCR 首次运行自动下载模型 (~100MB) | 低 | 部署时预下载；或在部署脚本中加 `paddleocr --help` 触发下载 |
| OCR 中文医学术语识别不精确 | 中 | Stage 1 DeepSeek V3 有语义纠错能力；用户可在前端编辑图谱 |
| `extract_text()` 返回类型从 str → ExtractResult（Breaking） | 中 | 同时更新 `PdfToStructuredJson.parse()` 调用处；该方法仅内部使用，无外部 API |
| PyMuPDF + PaddleOCR 增加约 200MB 磁盘依赖 | 低 | 生产服务器磁盘充足 |
| PaddleOCR 与 paddlepaddle 版本兼容性 | 低 | requirements.txt 锁定兼容版本 |
| `get_images()` 误判：某些 PDF 嵌入装饰性小图标 | 低 | 同时检查图片尺寸（宽或高 > 页面 50%）才判定为扫描页 |
