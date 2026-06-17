## Why

GdParse 目前是一个命令行批处理工具：手动放入 PDF → 跑脚本 → 生成静态 JSON → 只读 Mermaid 图。存在三个核心问题：

1. **M3-Plus API 超时无重试**，导致展开失败的术语直接进入语义匹配，产生低质量结果（如"实验室常规检查"→"血液透析"，置信度 44.9）
2. **无质量门限**，低分匹配直接输出，前端无法区分好坏
3. **没有交互能力**，不能搜索/导入指南、不能编辑图谱、不能同步知识库

需要将 GdParse 从 CLI 工具升级为**交互式指南解析工作站**。

## What Changes

- **M3-Plus 超时重试**: 3次指数退避重试，解决偶发超时
- **动态置信度门限**: 混合策略（类别基线 + 批次中位数自适应），低分匹配标记为未匹配而非硬凑编码
- **指南导入双通道**: 联网搜索（关键词 + filetype:pdf）预览选择 + 本地拖拽上传
- **可编辑图谱**: 从只读 Mermaid 切换到 Cytoscape.js，支持节点增删改、拖拽布局、撤销/重做
- **编码联想推荐**: 添加节点时从 svc_all/med_all 按编码前缀或中文名模糊搜索，实时推荐
- **Neo4j 知识图谱同步**: 图谱数据一键推送到 Neo4j（`bolt://192.168.31.62:7687`，独立于 Zadig）
- **FastAPI 后端**: 新增 Web API 层，支撑搜索、流水线执行（SSE进度推送）、目录检索、图谱存储/同步

## Capabilities

### New Capabilities
- `pipeline-resilience`: M3-Plus 超时重试 + 动态置信度门限，提升流水线容错和输出质量
- `guideline-import`: 联网搜索指南 PDF（预览选择）+ 本地文件拖拽上传
- `interactive-graph`: Cytoscape.js 可编辑图谱（增/删/改节点、拖拽、撤销重做、置信度着色）
- `catalog-suggest`: 添加节点时从 svc_all/med_all 实时联想推荐（编码前缀 + 中文模糊搜索）
- `neo4j-sync`: 图谱数据同步到 Neo4j 知识库（Disease→Phase→Treatment→InsuranceItem 模式）
- `web-api`: FastAPI 后端，提供搜索/导入/流水线/目录/图谱/Neo4j 全部 API

### Modified Capabilities
（无现有 spec 需要修改）

## Impact

- **前端**: `src/web/index.html` 全面重写，从 Mermaid 静态渲染切换到 Cytoscape.js 交互编辑器
- **后端**: 新增 `src/api/` FastAPI 应用
- **流水线**: `src/tool/term_expander.py` 增加重试逻辑；`src/tool/guide_processor.py` / `run_full_pipeline.py` 增加动态门限
- **依赖**: 新增 `fastapi`, `uvicorn`, `neo4j`, `python-multipart`（文件上传）
- **基础设施**: Neo4j 5.26 已部署在 `192.168.31.62:7687`（容器 `gdparse-neo4j`）
- **数据格式**: 输出 JSON 新增 `matched: false` 标记（低分拦截），向后兼容
