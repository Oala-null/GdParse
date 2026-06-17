## 1. DeepSeek V3 Stage 1 质量验证（先行）

- [x] 1.1 编写 `tool/test_deepseek_stage1.py`：加载甲状腺癌 `text.txt`，调用 DeepSeek V3 API，保存输出到 `result/甲状腺癌/intermediate/stage1_deepseek_test.json`
- [x] 1.2 对比 DeepSeek V3 输出与 Kimi 基准（`stage1_semantic_parse_record.json`）：JSON 结构完整性、治疗项目数量差异、项目名称清单
- [x] 1.3 确认 `response_format: json_object` 在 DeepSeek V3 上生效，输出可被 `_extract_json_from_response()` 正确解析

## 2. Stage 1 独立函数提取

- [x] 2.1 在 `tool/guide_processor.py` 中提取 `run_stage1(guide_name, disease_name) -> Dict` 独立函数，包含：加载 `text.txt`、构建 prompt、调用 DeepSeek V3、保存 `stage1_semantic_parse_record.json`
- [x] 2.2 添加 `text.txt` 不存在时的明确错误提示："PDF 文本文件不存在，请先上传并提取 PDF"
- [x] 2.3 确保原有 `process_guide()` 方法内部调用新提取的 `run_stage1()`，行为不变

## 3. SSE 流水线集成 Stage 1

- [x] 3.1 修改 `api/routers/pipeline.py`：在调用 `run_full_pipeline` 前检测 `stage1_semantic_parse_record.json` 是否存在
- [x] 3.2 不存在时：SSE 推送 `{stage: "1", status: "running"}`，调用 `run_stage1()`，完成后推送 `{stage: "1", status: "done"}`
- [x] 3.3 已存在时：SSE 推送 `{stage: "1", status: "skipped"}`，直接续跑 `run_full_pipeline`
- [x] 3.4 Stage 1 失败时：SSE 推送 `{stage: "error", message: "Stage 1 语义解析失败: {具体错误}"}`

## 4. 前端进度条扩展

- [x] 4.1 `index.html` 中 `stageMap` 补充 `'1': 10`，调整后续阶段百分比（1→10%, 1.5→25%, 2→50%, 2.5→65%, 3→80%, 4→90%, complete→100%）
- [x] 4.2 前端正确显示 Stage 1 的 running/skipped/done 状态文字

## 5. 下载文件名修复

- [x] 5.1 `api/routers/guides.py` 的 `download_pdf()` 中添加 `urllib.parse.unquote()` 解码文件名
- [x] 5.2 `DownloadRequest` 模型新增 `custom_filename: Optional[str] = None` 字段
- [x] 5.3 后端优先使用 `custom_filename`，无则用 URL 解码后的文件名
- [x] 5.4 添加文件名安全清洗：替换 `/\:*?"<>|` 等非法字符为 `_`
- [x] 5.5 添加文件名冲突检测：同名时自动加 `_1`、`_2` 后缀

## 6. 前端自定义文件名 UI

- [x] 6.1 搜索结果卡片中每条结果添加文件名输入框，默认值为搜索结果 `title` 的清洗版本
- [x] 6.2 修改 `downloadPdf()` 函数，将输入框的值作为 `custom_filename` 传入请求 body
- [x] 6.3 下载完成后 toast 提示显示实际保存的文件名

## 7. 端到端验证

- [x] 7.1 测试完整流程：联网搜索 → 自定义文件名下载 → 点击解析 → Stage 1 自动执行 → 流水线完成 → 图谱显示
- [x] 7.2 测试 Stage 1 已存在的情况：跳过 Stage 1 直接续跑，进度条正确显示 "skipped"
