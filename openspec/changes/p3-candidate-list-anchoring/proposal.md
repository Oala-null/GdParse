## Why

Stage 1.5 (M3-Plus 术语展开) 的精确字符串一致率仅 18%——根因是模型"自由生成"项目名称，导致命名变体 (60%)、伞状术语 (25%)、概念越界 (15%)。而实际目录中 91 个 M3-Plus 生成的术语精确命中率仅 6.6%。将 Stage 1.5 从"自由生成"转变为"从目录候选列表中选择"，可从根源消除不稳定性，目标精确字符串一致率 ≥ 93%。

## What Changes

- **新增候选列表构建器**: 基于疾病名硬编码映射，从 svc_all/med_all 动态筛选该治疗项相关的目录品类条目，注入 M3-Plus prompt
- **Stage 1.5 Prompt 改版**: 从"自由展开"模式改为"从候选列表中选择"模式，Few-Shot 示例全部替换为真实目录名称
- **目录数据预清洗**: svc_all/med_all 的 `核心名称` 字段含 `\n` 换行符污染，需清洗后缓存
- **[未匹配] 逃生阀**: 候选列表未覆盖时输出 `[未匹配:描述]` 标记，交由 Stage 2 BGE+Reranker 兜底
- **修复硬编码路径**: 全部 `G:\指南解析\` 路径改为基于 `src/` 的相对路径（P0 阻塞性问题）

## Capabilities

### New Capabilities
- `candidate-list-builder`: 疾病→目录品类硬编码映射 + 动态候选列表构建，为每个治疗项生成精准候选集
- `catalog-data-cleaner`: 目录数据预清洗（去 `\n`、去空白），生成清洗后缓存供全流水线使用
- `relative-path-migration`: 全代码库 `G:\指南解析\` 硬编码路径迁移为相对路径

### Modified Capabilities
<!-- 无已有 spec 需要修改 -->

## Impact

- **代码变更**: `term_expander.py` (prompt 构建逻辑)、`stage1_5_term_expansion.txt` (prompt 模板)、`guide_processor.py` / `treatment_matcher.py` / `catalog_searcher.py` 等 ~10 个文件的硬编码路径
- **新增文件**: `src/tool/candidate_builder.py`（候选列表构建器）
- **数据依赖**: `src/base_db/svc_all.xlsx` (4631条) + `src/base_db/med_all.xlsx` (9538条)
- **API 影响**: M3-Plus 每次调用 input token 从 ~2K 增至 ~2.3K-6.2K（注入候选列表），调用次数不变（11次/指南）
- **下游兼容**: Stage 2, Stage 3 接口不变；`[未匹配]` 标记项由 Stage 2 处理
