## ADDED Requirements

### Requirement: Cross-Encoder Reranker 精排

系统 SHALL 在 BGE-small-zh 向量召回之后，使用 bge-reranker-v2-m3 Cross-Encoder 对候选项进行精排。

向量召回数量 SHALL 扩大到 Top50（从当前 Top20）。

Reranker 输出的 logit 分数 SHALL 经过 Sigmoid 激活转换为 [0, 1] 概率值。

#### Scenario: Reranker 精排流程
- **WHEN** BGE 向量召回返回 50 个候选项
- **THEN** 系统将查询与每个候选项组成 pair，送入 Cross-Encoder 计算相关性分数，按分数降序排列

#### Scenario: 精排结果取代规则评分
- **WHEN** Reranker 完成精排
- **THEN** 最终匹配分数基于 Reranker 概率值 + 动态权重，而非硬编码规则评分

### Requirement: 动态权重策略

系统 SHALL 根据展开项目的 `项目类别` 和 `临床科室` 选择不同的评分权重矩阵。

手术类项目：语义权重 40%，科室 15%，部位 25%，术式 20%。
检查类项目：语义权重 50%，科室 30%，部位 15%，术式 5%。
药品类项目：语义权重 70%，科室 20%，部位 10%，术式 0%。
支持治疗类项目：语义权重 60%，科室 25%，部位 15%，术式 0%。

#### Scenario: 检查类项目使用检查权重
- **WHEN** 展开项目类别为 "诊疗项目" 且临床科室为 "检验科" 或 "耳鼻喉科"
- **THEN** 系统使用检查类权重矩阵（语义50%，科室30%，部位15%，术式5%）

#### Scenario: 药品类项目使用药品权重
- **WHEN** 展开项目类别为 "药品"
- **THEN** 系统使用药品类权重矩阵（语义70%，科室20%，部位10%，术式0%）
