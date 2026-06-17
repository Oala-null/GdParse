## 1. M3-Plus 术语展开模块

- [x] 1.1 创建 `src/tool/term_expander.py`，封装 Baichuan M3-Plus API 调用（model=Baichuan-M3-Plus, temperature=0.05, top_p=0.7, 不开 web_search）
- [x] 1.2 编写 few-shot 提示词模板 `src/skills/stage1_5_term_expansion.txt`，包含4类示例（手术/检查/药品/支持治疗）
- [x] 1.3 实现展开结果 JSON 解析和容错（处理 M3-Plus 非严格 JSON 输出）
- [x] 1.4 单独测试：用甲状腺癌的11个治疗项调用展开模块，验证输出稳定性（连续3次调用对比）

## 2. Reranker 精排集成

- [x] 2.1 在 `treatment_matcher.py` 中集成 bge-reranker-v2-m3 Cross-Encoder，实现 recall(Top50) → rerank 流程
- [x] 2.2 实现 Sigmoid 激活 + 动态权重矩阵（按项目类型选择手术/检查/药品/支持治疗权重）
- [x] 2.3 将向量召回数从 Top20 扩大到 Top50

## 3. 流水线集成

- [x] 3.1 在 `guide_processor.py` 中新增 Stage 1.5 调用入口，串联 Stage 1 输出 → term_expander → Stage 2
- [x] 3.2 修改 Stage 2 匹配逻辑：接受展开后的子项列表，每个子项独立走召回+精排
- [x] 3.3 修改 Stage 3 结果整合：输出结构改为一对多（`展开项目` 数组）

## 4. 测试与 Dashboard

- [x] 4.1 跑甲状腺癌指南全量测试（11个治疗项 → 展开 → 匹配）
- [x] 4.2 生成精准度 Dashboard：对照表 + 置信度分布 + 分类准确率 + baseline 对比
- [x] 4.3 输出 Dashboard 结果供人工审核
