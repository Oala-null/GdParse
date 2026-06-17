## Context

GdParse v2.2 是一个 CLI 批处理工具，流水线为 Stage1(Kimi)→Stage1.5(M3-Plus)→Stage2(BGE+Reranker)→Stage4(编码溯源)。前端是 752 行原生 HTML + Mermaid.js 只读 SPA。没有后端服务，没有数据库。

当前问题：
- M3-Plus 60s 超时无重试，失败后原始术语直接进 Stage2 产生低质量匹配
- 无置信度门限，44.9 分的"血液透析"照样输出
- 不能搜索/导入指南、不能编辑图谱、不能同步知识库

已部署基础设施：
- Neo4j 5.26 社区版运行在 `192.168.31.62:7687`（Docker 容器 `gdparse-neo4j`，密码 `<部署时在 .env 设置 NEO4J_PASSWORD>`）
- sglang + Baichuan-M2 运行在同一台服务器 `:30000`
- Kimi API / Baichuan M3-Plus API 可用

## Goals / Non-Goals

**Goals:**
- 修复 M3-Plus 超时和低分匹配问题，提升流水线容错性
- 提供指南 PDF 的联网搜索预览和本地上传双通道
- 用 Cytoscape.js 替换 Mermaid.js，实现可编辑的图谱（增删改、撤销重做）
- 添加节点时从 svc_all/med_all 实时联想推荐
- 图谱数据一键同步到 Neo4j
- 新建 FastAPI 后端承载以上所有能力

**Non-Goals:**
- 不改 Stage1 Kimi 解析逻辑
- 不做用户认证/多用户协作
- 不做指南 PDF 的 OCR（假设 PDF 都是文本可提取的）
- 不与 Zadig 共用 Neo4j 数据库
- 不做移动端适配

## Decisions

### 1. 图引擎: Cytoscape.js（而非 ReactFlow / vis.js / D3）

**选择**: Cytoscape.js + dagre 布局插件

**理由**:
- 无框架依赖，与现有原生 HTML/JS 一致
- 340KB CDN，比 Mermaid(1.5MB) 还小
- 原生支持节点增删、拖拽、compound nodes（分组）
- dagre 插件提供自动树形布局
- JSON 序列化格式天然适合 Neo4j 导入

**否决方案**:
- ReactFlow: 强大但需要引入 React 全家桶，违反轻量原则
- vis.js: 编辑 API 不如 Cytoscape 完善，compound nodes 支持差
- D3 Sankey: 指南结构是树形层级，不是流量比例

### 2. 动态置信度门限: 混合策略

**选择**: `门限 = max(类别基线, 批次中位分 × 0.6)`

**类别基线**:
| 类别 | 基线 |
|------|------|
| 手术类 | 55 |
| 检查类 | 45 |
| 药品类 | 60 |
| 支持类 | 40 |

**理由**:
- 类别基线防止"一批全是30分也放过"
- 批次中位数自适应处理不同疾病的天然差异
- 实现简单，向后兼容（低分项标记 `matched: false` 而非删除）

### 3. 前端架构: 保持单文件 SPA

**选择**: 单个 `index.html` + Cytoscape.js/dagre CDN

**理由**:
- 现有项目无构建工具链（无 webpack/vite）
- 功能集中，不需要路由
- CDN 引入 Cytoscape.js (340KB) + dagre (30KB) 足够
- 后续如需拆分可随时迁移

### 4. 撤销/重做: 命令模式操作历史栈

**选择**: 自定义 `UndoManager` 类，记录每次操作的 `do/undo` 命令对

**理由**:
- Cytoscape.js 不内置 undo/redo
- 命令模式（Command Pattern）是标准做法，每个操作记录：
  - `type`: add/remove/update
  - `data`: 操作前后的节点/边数据
  - `do()`: 执行操作
  - `undo()`: 反转操作
- 栈大小限制 50 步，防止内存膨胀

### 5. 编码联想: 前端预加载 + 前缀索引

**选择**: 启动时从后端加载 svc_all/med_all 精简数据到前端内存，用 Trie 前缀树做即时搜索

**理由**:
- svc_all 4631条 + med_all 9538条 ≈ 14000 条，精简后（编码+名称）约 500KB JSON
- 前端内存搜索延迟 <5ms，无需每次请求后端
- 支持编码前缀搜索（输入 "310403" → 跳出间接喉镜/纤维喉镜...）
- 支持中文名模糊搜索（输入 "喉镜" → 跳出所有含喉镜的项目）

**否决方案**: 每次输入都请求后端 — 延迟高，体验差

### 6. Neo4j 图谱模式

```
(:Disease {name, classification, staging})
  -[:HAS_PHASE {order}]→
(:Phase {name})  // 术前/术中/术后
  -[:HAS_TREATMENT {level, purpose}]→
(:Treatment {name, type, evidence})
  -[:EXPANDS_TO {confidence, necessity, matched}]→
(:InsuranceItem {code, name, category})
  -[:IN_CATALOG]→
(:CatalogEntry {code, name, source})  // svc_all / med_all
```

- 与 Zadig 的 Neo4j 完全独立（不同容器、不同密码）
- 同步时先清除该 Disease 的旧子图，再全量写入（幂等操作）

### 7. 联网搜索: 通用搜索引擎 + filetype:pdf

**选择**: 后端调用搜索 API，查询格式 `"{关键词} 诊疗指南 filetype:pdf"`

**理由**:
- 不依赖特定数据库账号（万方/知网需付费）
- 返回标题、URL、摘要供用户预览选择
- 用户选中后再下载，不自动下载垃圾

### 8. 后端框架: FastAPI

**选择**: FastAPI + uvicorn

**理由**:
- 与 Zadig 技术栈统一
- 原生 SSE 支持（流水线进度推送）
- 自动 OpenAPI 文档
- async 支持，流水线可后台执行

## Risks / Trade-offs

- **[CDN 依赖]** Cytoscape.js 从 CDN 加载，离线环境不可用 → 可选本地 vendor 化
- **[搜索 API 限流]** 通用搜索引擎可能有请求频率限制 → 加缓存，搜索结果存本地
- **[大图谱性能]** 超过 500 节点时 Cytoscape 可能卡顿 → 指南图谱通常 <100 节点，不是问题
- **[Neo4j 网络]** 从 Windows 本机到 Linux 服务器的网络延迟 → 同步是一次性操作，延迟可接受
- **[单文件 SPA 膨胀]** 功能增多后 index.html 可能超过 2000 行 → 可拆分 JS 模块，但当前先不做
