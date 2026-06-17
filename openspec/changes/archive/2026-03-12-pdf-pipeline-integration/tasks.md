## 1. 依赖与基础设施

- [x] 1.1 在 `requirements.txt` 中添加 `pdfplumber>=0.11` 依赖
- [x] 1.2 在 `pipeline.py` 顶部添加 `normalize_guide_name()` 函数：去扩展名 → 去 `[PDF]_` 前缀 → 去 `_N` 数字后缀
- [x] 1.3 **测试 agent**: 用 `["[PDF]_乳腺癌诊疗指南_1.pdf", "[PDF]_乳腺癌诊疗指南.pdf", "急性心肌梗死中西医结合诊疗指南.pdf", "甲状腺癌", "abc_123_4.pdf"]` 验证规范化函数输出

## 2. Stage 0 PDF 提取集成

- [x] 2.1 在 `pipeline.py` 的 `run_pipeline()` 中 Stage 1 之前插入 Stage 0 块：检查 `pdf_result/{guide_name}/text.txt` 是否存在，不存在则调用 `PdfGuideParser.parse_and_save()`
- [x] 2.2 Stage 0 的 SSE 事件推送：running → done/skipped/warning/error 四种状态
- [x] 2.3 处理空文本警告：提取完成后检查 text.txt 字符数 < 100 时推送 warning 事件
- [x] 2.4 确保 `parse_and_save()` 的 output_dir 使用规范化后的 guide_name 作为子目录名（而非原始 filename stem）
- [x] 2.5 将 pipeline 中原有的 `guide_name = os.path.splitext(req.filename)[0]` 替换为 `guide_name = normalize_guide_name(req.filename)`
- [x] 2.6 **测试 agent**: 用 `pdf_source/[PDF]_乳腺癌诊疗指南.pdf` 端到端测试 Stage 0 → Stage 1 串联（验证 text.txt 生成且 Stage 1 能读取）

## 3. 前端 SSE 进度适配

- [x] 3.1 在 `index.html` 的 SSE 处理逻辑中识别 `stage: "0"` 事件，显示"正在提取 PDF 文本..."进度
- [x] 3.2 处理 Stage 0 的 warning 状态（扫描版 PDF），在进度条下方显示橙色警告文字
- [x] 3.3 **测试 agent**: 验证前端 SSE 进度条在 Stage 0 → 1 → 1.5 → 4 全程显示正确

## 4. _count_nodes 诊断日志

- [x] 4.1 在 `graph_db_service.py` 的 `_count_nodes()` 异常分支中添加 `logger.debug(f"_count_nodes failed: {e}, preview={graph_data_str[:200]}")`
- [x] 4.2 **测试 agent**: 启动后端服务，访问 `/api/graph/list`，检查日志输出确认是否有 debug 信息（判断 0 节点根因）

## 5. delete_graph 资源清理补全

- [x] 5.1 在 `graph_db_service.py` 的 `delete_graph()` 末尾添加 `shutil.rmtree(result/{name}/, ignore_errors=False)` 并用 try-except 包裹，失败时 logger.warning
- [x] 5.2 同上添加 `shutil.rmtree(pdf_result/{name}/)` 清理
- [x] 5.3 **测试 agent**: 先创建测试目录 `result/test_delete/` 和 `pdf_result/test_delete/`，然后调用 delete_graph("test_delete") 验证目录被清理；再调用一次验证目录不存在时不报错

## 6. 端到端验收

- [x] 6.1 **测试 agent**: 完整流程测试 — 上传新 PDF → 触发解析 → Stage 0 提取 → Stage 1 语义解析 → 验证 result 文件生成
- [x] 6.2 **测试 agent**: 删除流程测试 — 删除指南 → 验证 DB + result/ + pdf_result/ + web/data/ 全部清理 → 重新上传同名指南 → 验证 Stage 1 不被跳过
