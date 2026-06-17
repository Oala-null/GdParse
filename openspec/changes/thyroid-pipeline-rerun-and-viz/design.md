## Context

GdParse v2.1 四阶段流水线（Kimi → CandidateBuilder+M3-Plus → BGE+Reranker → 整合）已验证可行，甲状腺癌 dashboard 精确命中率 95.6%。但现有 result JSON 仍是旧格式（无展开项目数组、药品匹配错误），需要用新流水线重跑并产出可供前端消费的完整数据。

现有架构：
- `guide_processor.py` 串联 Stage 0-3，但没有"从 Stage 1.5 恢复"的能力
- `run_thyroid_dashboard.py` 直接调用 TermExpander + TreatmentMatcher，绕过 guide_processor
- Stage 1 结果保存在 `intermediate/stage1_semantic_parse_record.json`，可直接复用
- svc_all.xlsx (4631条) / med_all.xlsx (9538条) 是编码溯源的数据源

## Goals / Non-Goals

**Goals:**
- 用 v2.1 流水线重跑甲状腺癌，产出含 `展开项目[]` + 编码溯源的完整 result JSON
- 构建纯静态 SPA，展示 Mermaid 结构化图 + 置信度分段 + 编码溯源跳转
- 提供端到端运行脚本，为后续扩展其他指南铺路

**Non-Goals:**
- 本轮不处理急性胆道、急性心梗指南（后续扩展）
- 不改动 CandidateBuilder 的 DISEASE_CATALOG_MAP（甲状腺癌已够用）
- 不引入构建工具或框架（纯 HTML+JS+CSS，Mermaid CDN）
- 不做后端服务（纯静态文件，无 API）

## Decisions

### 决策 1：复用 Stage 1，只重跑 Stage 1.5-3

**选择**: 写一个 `run_full_pipeline.py` 脚本，从 `stage1_semantic_parse_record.json` 加载 Stage 1 结果，然后走 Stage 1.5 → 2 → 3 → 溯源预处理。

**理由**: Stage 1 (Kimi) 的语义解析结果已正确提取了 11 个治疗项及类型，不需要重新调用 Kimi API（节省时间和费用）。问题只在 Stage 1.5-3 的展开和匹配。

**替代方案**: 直接调用 `guide_processor.process_guide()`（全量重跑含 Stage 1）——被否决，因为 Kimi API 调用不必要，且 Stage 1 结果稳定。

### 决策 2：编码溯源走预处理写入 JSON

**选择**: 在 Stage 3 之后新增"Stage 4 溯源预处理"步骤，对每个匹配编码从 svc_all/med_all 提取同编码前缀的附近编码（±20条），写入 result JSON 的 `编码溯源` 字段。

**理由**: 前端是纯静态 SPA，不能运行时查询 Excel。预处理后前端只读 JSON，加载快、无依赖。

**数据结构**:
```json
{
  "展开名称": "间接喉镜检查",
  "医保核心编码": "310403012",
  "编码溯源": {
    "目录来源": "svc_all",
    "编码前缀": "310403",
    "附近编码": [
      {"编码": "310403003", "名称": "喉电图测试"},
      {"编码": "310403009", "名称": "纤维喉镜检查"},
      {"编码": "310403010", "名称": "喉动态镜检查"},
      {"编码": "310403012", "名称": "间接喉镜检查", "当前匹配": true}
    ]
  }
}
```

**前缀策略**: 取编码前6位作为分类前缀（svc 编码均为 9 位数字格式）；med 编码取前 5 位字母数字前缀。

### 决策 3：前端用 Mermaid.js flowchart + 原生 JS

**选择**: 纯 HTML + Mermaid.js (CDN) + 原生 CSS/JS，无框架。

**理由**:
- 只有 1-3 个指南的静态数据，无交互复杂度
- Mermaid flowchart TD 天然适合 疾病→阶段→治疗项→展开子项 的树状结构
- 节点按置信度着色（绿/黄/红三段），点击节点触发溯源面板

**置信度分段**:
| 区间 | 颜色 | 含义 |
|------|------|------|
| ≥80 | 绿色 | 高置信度，可直接使用 |
| 50-79 | 黄色 | 中等置信度，建议复核 |
| <50 | 红色 | 低置信度或模糊标记 |

### 决策 4：SPA 路由用 hash 导航

**选择**: `index.html#甲状腺癌` 格式，JS 监听 hashchange 切换指南。

**理由**: 纯静态文件部署，无需服务器路由支持。每个指南的数据通过 `fetch()` 按需加载对应 JSON 文件。

## Risks / Trade-offs

- **[Mermaid 节点数量]** 甲状腺癌 11 个治疗项展开后约 70-80 个子项，Mermaid 渲染可能较慢 → 缓解：按治疗阶段（术前/术中/术后/非手术）分 4 张子图，点击展开
- **[编码溯源数据量]** 每个匹配编码附近 ±20 条，70 个展开项 × 20 = 1400 条溯源数据，JSON 可能偏大 → 缓解：只保留同前缀编码（通常 5-15 条），不做 ±20 硬限制
- **[Stage 1 结果复用]** 如果 Stage 1 格式有变需手动适配 → 风险低，已确认 `stage1_semantic_parse_record.json` 的 `parsed_result` 字段结构与 `process_guide` 的输入一致
- **[M3-Plus API 可用性]** 重跑需 Baichuan API 在线 → 缓解：脚本加重试 + 增量保存
