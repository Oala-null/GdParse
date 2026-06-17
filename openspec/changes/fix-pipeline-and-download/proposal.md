## Why

前端点击"解析"新 PDF 时，SSE 流水线只调用 `run_full_pipeline`（Stage 1.5→4），但新指南从未跑过 Stage 1（DeepSeek V3 语义解析），导致每次必报 "Stage 1 结果不存在"。用户被迫手动跑命令行 `guide_processor.py`，体验断裂。

同时，联网搜索（Tavily）下载的 PDF 文件名未做 URL 解码，保存为 `%E7%94%B2%E7%8A%B6...pdf` 乱码，且用户无法自定义文件名。乱码文件名会传播到 `guide_name`、结果目录、中间产物路径，进一步加剧 Stage 1 找不到文件的问题。

此外，Stage 1 已从 Kimi 切换到 DeepSeek V3（`deepseek-chat`），但尚未验证输出质量，需要在集成前先做端到端测试。

## What Changes

- **Stage 1 集成到 SSE 流水线**：`/api/pipeline/run` 检测 Stage 1 结果是否存在，不存在时自动调用 `guide_processor` 的 Stage 1 逻辑（DeepSeek V3），再续跑 Stage 1.5→4
- **SSE 进度补全**：新增 Stage 1 进度事件推送（"语义解析中..."），前端进度条覆盖全流程
- **文件名 URL 解码**：下载路由中对 URL 提取的文件名做 `urllib.parse.unquote` 解码
- **自定义文件名功能**：下载面板增加文件名编辑输入框，后端 `/api/download` 接受可选 `custom_filename` 参数
- **DeepSeek V3 Stage 1 质量测试**：用已有指南（甲状腺癌）跑 Stage 1，对比原 Kimi 输出，验证 JSON 结构完整性和语义解析质量

## Capabilities

### New Capabilities
- `stage1-integration`: 将 Stage 1（DeepSeek V3 语义解析）集成到前端 SSE 流水线，实现一键从零解析
- `custom-download-filename`: 联网搜索下载时支持自定义文件名，解决 URL 编码乱码问题
- `deepseek-stage1-test`: DeepSeek V3 作为 Stage 1 LLM 的端到端质量验证

### Modified Capabilities
- `guide-search`: 下载流程增加文件名解码和自定义文件名支持

## Impact

- **后端**：`api/routers/pipeline.py`（Stage 1 集成 + SSE 事件扩展）、`api/routers/guides.py`（下载路由改造）
- **前端**：`web/index.html`（进度条扩展 Stage 1、下载面板文件名输入框）
- **依赖**：`tool/guide_processor.py` 的 Stage 1 逻辑需可独立调用（当前是整体方法，需拆分或提取）
- **配置**：`config/deepseek_config.py` 已就绪，需确认 `.env` 中 `DEEPSEEK_API_KEY` 可用
- **测试数据**：使用甲状腺癌指南的已有 Stage 1 结果（Kimi 版本）作为基准对比
