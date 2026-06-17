## Why

Stage 1 的 prompt 模板硬编码了"围手术期治疗方案（术前/术中/术后）+ 非手术治疗方案"的固定四节点结构。这导致所有指南——无论内科还是外科——都被强塞进同一个手术模板。内科病（如骨质疏松症）生成三个空的术前/中/后节点，外科病的指南章节结构也被扭曲（如乳腺癌指南本身按"局部治疗/全身治疗/辅助治疗"组织，却被压成术前/中/后）。知识图谱应忠实反映指南原文的章节结构。

## What Changes

- **BREAKING**: Stage 1 JSON Schema 中删除 `围手术期治疗方案`（含 `术前治疗`/`术中治疗`/`术后治疗`）和 `非手术治疗方案` 两个固定 key，替换为 `治疗章节` 数组，每个元素包含 `章节名称`/`适用条件`/`治疗措施`，章节名称由 LLM 按指南原文自由命名
- **BREAKING**: `治疗方案总览` 中删除 `是否涉及手术治疗: 是/否` 字段（自由章节下此二分法不再适用）
- Stage 1 prompt 添加章节命名引导语，指导 DeepSeek V3 按指南原文章节组织节点
- 流水线遍历代码（`run_full_pipeline.py`、`guide_processor.py`）从硬编码 phase 列表改为遍历 `治疗章节` 数组
- 前端从硬编码 phases 数组改为动态读取 `治疗章节` 生成 Cytoscape 节点
- 新增兼容层：读取旧结构数据时自动转换为新的 `治疗章节` 格式（惰性迁移）
- 删除骨质疏松症结果数据（纯内科，旧模板下三个空节点无价值）
- Stage 1.5 prompt 的 `{treatment_phase}` 变量说明更新为接受自由章节名

## Capabilities

### New Capabilities
- `free-chapter-schema`: Stage 1 自由章节 JSON Schema 及 prompt 引导，替代硬编码的术前/术中/术后模板
- `chapter-compat-layer`: 旧结构（围手术期+非手术）→ 新结构（治疗章节数组）的自动转换兼容层

### Modified Capabilities
- `legacy-compat`: 需在现有 v2→v3 兼容逻辑之上叠加 v3→v4（自由章节）转换

## Impact

- **Stage 1 prompt** (`src/skills/stage1_semantic_parse.txt`): JSON Schema 重写
- **Stage 1.5 prompt** (`src/skills/stage1_5_term_expansion.txt`): `{treatment_phase}` 说明微调
- **流水线** (`src/tool/run_full_pipeline.py`, `src/tool/guide_processor.py`): ~15 处硬编码遍历改为动态遍历
- **兼容层** (`src/api/services/compat_service.py`): 新增旧→新转换逻辑
- **图谱服务** (`src/api/services/graph_db_service.py`): 节点计数逻辑适配
- **前端** (`src/web/index.html`): 图谱渲染逻辑从硬编码改为动态
- **数据** (`src/result/原发性骨质疏松症诊疗指南（2022）/`): 删除
- **SQL Server**: `guide_graphs` 中骨质疏松症记录删除
- Stage 2/3/4/4.5 不受影响（按治疗措施逐项处理，不依赖章节结构）
