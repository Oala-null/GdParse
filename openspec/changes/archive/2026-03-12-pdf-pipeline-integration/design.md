## Context

GdParse v3.2 的流水线分为 Stage 1（Kimi/DeepSeek 语义解析）→ Stage 1.5→2→4。Stage 1 读取 `pdf_result/{guide_name}/text.txt` 作为输入，但目前从前端上传 PDF 到 Stage 1 启动之间**缺少自动提取步骤**。

现有提取能力：
- `src/parsers/pdf_parser.py` — PdfParser 类（pdfplumber，552 行）
- `src/tool/pdf_to_structured_json.py` — PdfGuideParser.parse_and_save() 便捷封装

实测：乳腺癌 113 页 PDF → 53666 字符 text.txt，提取正常。

当前数据流断点：
```
/api/upload → pdf_source/{filename}    [✅ 已有]
                    ╳ (断裂)
pdf_result/{guide_name}/text.txt       [❌ 从未自动生成]
                    ↓
Stage 1 run_stage1() 读取 text.txt     [✅ 已有]
```

## Goals / Non-Goals

**Goals:**
- 上传任意 PDF 指南后，点击解析即可端到端跑通全流水线
- 自动处理各种上传文件名格式（`[PDF]_` 前缀、`_N` 重复后缀等）
- 已有 text.txt 时跳过提取（幂等）
- 删除指南时不留残余文件

**Non-Goals:**
- 不改变 Stage 1 的 LLM 调用逻辑和 prompt
- 不处理扫描版 PDF（纯图片 PDF 需要 OCR，超出当前范围）
- 不修改 15000 字符截断策略（已有设计，单独讨论）
- 不实现 PDF 预览或在线阅读功能

## Decisions

### Decision 1: 在 pipeline.py 中内联 Stage 0，而非在 /api/upload 中触发

**选择**：在 `/api/pipeline/run` 的 Stage 1 之前插入 Stage 0 提取步骤。

**替代方案**：在 `/api/upload` 上传完成后自动触发提取。

**理由**：
- 上传时提取会阻塞上传响应（大 PDF 需要 10-30s）
- 用户可能上传后不立即解析
- 把提取放在 pipeline 中，可以和 Stage 1 统一用 SSE 推送进度
- 幂等检测更自然：pipeline 启动时检查 text.txt 是否已存在

### Decision 2: filename → guide_name 规范化策略

**选择**：三步清洗 — ① 去扩展名 → ② 去 `[PDF]_` 前缀 → ③ 去 `_N` 数字后缀。

```python
import re

def normalize_guide_name(filename: str) -> str:
    name = os.path.splitext(filename)[0]       # "xxx.pdf" → "xxx"
    name = re.sub(r'^\[PDF\]_', '', name)       # "[PDF]_xxx" → "xxx"
    name = re.sub(r'_\d+$', '', name)           # "xxx_1" → "xxx"
    return name.strip()
```

**替代方案**：让用户在前端手动输入 guide_name。

**理由**：
- 用户上传的文件名格式不可控，自动清洗降低出错概率
- `_N` 后缀通常是浏览器下载同名文件时自动加的
- 如果规范化结果不对，用户在前端确认时可以修改 disease 参数

### Decision 3: PdfGuideParser 输出目录与 guide_name 对齐

**选择**：调用 `PdfGuideParser.parse_and_save()` 时显式传入 `output_dir`，确保目录名为规范化后的 guide_name 而非原始 filename。

**理由**：
- `parse_and_save()` 默认用 `Path(pdf_path).stem` 作目录名，会把 `[PDF]_乳腺癌诊疗指南` 作为目录名
- 需要让 pdf_result 目录名与 pipeline 后续步骤中使用的 guide_name 一致

### Decision 4: _count_nodes 加诊断日志

**选择**：在 `except Exception` 中加 `logger.debug(f"_count_nodes 解析失败: {e}, data_preview={graph_data_str[:200]}")`

**理由**：
- 0 节点 bug 的根因尚未确认，需要日志数据
- 用 debug 级别避免影响生产日志
- 打印前 200 字符可以快速判断数据结构是否正确

### Decision 5: delete_graph 补全资源清理

**选择**：在现有 SQL + 缓存删除之后，追加清理 `result/{name}/` 和 `pdf_result/{name}/` 目录（shutil.rmtree，容错）。

**替代方案**：也清理 Neo4j 子图。

**理由**：
- result/ 目录残留会导致重新导入时 `_stage1_result_exists()` 返回 True → 跳过 Stage 1 → 使用旧数据
- pdf_result/ 残留不影响功能但浪费磁盘
- Neo4j 清理留给 Change 2（guide-management-enhance），因为需要处理连接失败回滚

## Risks / Trade-offs

| 风险 | 严重性 | 缓解措施 |
|------|--------|---------|
| 大 PDF 提取耗时长（100+页 → 30s+） | 中 | SSE 推送 Stage 0 进度；前端显示"正在提取文本..." |
| 扫描版 PDF 提取空文本 | 中 | Stage 0 完成后检查 text.txt 字符数，< 100 字符时给 SSE 警告 |
| 文件名规范化误杀（如指南名本身含 `_1`） | 低 | `_N` 只匹配末尾纯数字，且用户可通过 disease 参数覆盖 |
| pdfplumber 内存占用（大 PDF） | 低 | pdfplumber 逐页处理，不一次性加载全 PDF |
| Windows 文件路径含方括号 `[PDF]` | 低 | Python os.path 和 pdfplumber 均支持特殊字符路径 |
| delete_graph 中 shutil.rmtree 失败（Windows 文件锁） | 低 | 用 try-except 容错，失败时 logger.warning |
