## Why

当前 GdParse 的治疗项目匹配准确率极低（跨3病种仅~20%正确），根因是指南术语（如"声带功能评估"）与医保目录术语（如"间接喉镜检查"）之间存在**概念层级鸿沟**，BGE-small-zh 向量召回无法跨越这种映射关系。需要在 Stage 1（语义解析）和 Stage 2（编码匹配）之间插入一个 LLM 驱动的术语展开层，利用 Baichuan M3-Plus 的医学知识将指南术语展开为具体可收费项目，同时引入 Reranker 精排和一对多输出结构。

## What Changes

- 新增 **Stage 1.5: M3-Plus 术语展开**，将每个指南术语展开为 1~N 个具体医保项目名称
- 设计 few-shot 提示词模板，覆盖4类项目（手术/检查/药品/支持治疗），锚定输出格式和展开粒度
- 引入 **Cross-Encoder Reranker** 层（借鉴 Zadig 的 bge-reranker-v2-m3），替代当前纯规则评分
- **输出结构改为一对多**：一个指南术语 → N 个医保编码项目
- 评分权重按项目类型（手术/检查/药品/支持）动态调整
- 集成后跑甲状腺癌指南全量测试，输出精准度 Dashboard

## Capabilities

### New Capabilities
- `term-expansion`: Baichuan M3-Plus 驱动的指南术语→医保项目展开，含 few-shot 提示词设计、API 调用、输出稳定性保障
- `reranker-scoring`: Cross-Encoder Reranker 精排 + 动态权重评分策略，替代当前硬编码规则评分
- `accuracy-dashboard`: 甲状腺癌指南匹配结果的精准度检测 Dashboard，对比改进前后效果

### Modified Capabilities

## Impact

- **核心文件**: `src/tool/guide_processor.py`（新增 Stage 1.5 调用）、`src/tool/treatment_matcher.py`（Reranker + 一对多输出）
- **新增文件**: 术语展开模块、M3-Plus 提示词模板、Dashboard 脚本
- **依赖新增**: Baichuan M3-Plus API（`https://api.baichuan-ai.com/v1`）、bge-reranker-v2-m3 模型
- **输出结构变更**: result JSON 的每个治疗项从单编码变为 `展开项目[]` 数组（**BREAKING**）
- **配置**: 需要 Baichuan API Key（已有，存于 `Zadig/configs/baichuanapi`）
