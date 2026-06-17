## Why

甲状腺癌指南的 v2.1 流水线大改已完成（CandidateBuilder 锚定 + M3-Plus 展开 + Reranker 精排），dashboard 测试精确命中率 95.6%。但现有 `result_甲状腺恶性肿瘤.json` 仍是旧流水线产物——没有 `展开项目[]` 数组，药品匹配完全错误（TSH抑制治疗→阿巴西普注射液）。需要用新流水线重跑甲状腺癌，并基于正确的结果 JSON 构建可溯源的前端可视化 SPA。

## What Changes

- **重跑甲状腺癌全流水线**：复用已有 Stage 1（Kimi 语义解析）结果，重跑 Stage 1.5→2→3，产出含 `展开项目[]` 的新 result JSON
- **编码溯源预处理**：对每个匹配编码，从 svc_all/med_all 中提取同分类附近编码，写入结果 JSON 的 `编码溯源` 字段
- **前端 SPA 可视化页面**：静态单页应用，展示指南→治疗阶段→治疗项→展开子项的 Mermaid 树状图，支持按置信度分段着色、点击编码跳转溯源面板
- **端到端运行脚本**：统一 PDF 解析 + 全流水线 + 溯源预处理的一键运行入口，为后续扩展胆道/心梗指南铺路

## Capabilities

### New Capabilities
- `pipeline-rerun`: 甲状腺癌流水线重跑，复用 Stage 1 + 重跑 Stage 1.5-3 + 编码溯源预处理，输出前端可消费的完整 JSON
- `guideline-viz-spa`: 基于 Mermaid 的指南结构化可视化 SPA，包含置信度分段着色、编码溯源跳转

### Modified Capabilities

（无已有 spec 需修改）

## Impact

- **数据文件**: `src/result/甲状腺癌/result_甲状腺恶性肿瘤.json` 将被新格式覆盖（含 `展开项目[]` + `编码溯源`）
- **新增文件**: `src/web/` 目录（SPA 静态页面）、`src/tool/run_full_pipeline.py`（端到端脚本）
- **依赖**: 前端纯静态（Mermaid.js CDN），无新 Python 依赖
- **API 调用**: 重跑需调用 Baichuan M3-Plus API（Stage 1.5），约 8-9 分钟
