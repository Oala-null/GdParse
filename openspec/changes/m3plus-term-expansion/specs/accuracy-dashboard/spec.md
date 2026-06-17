## ADDED Requirements

### Requirement: 精准度 Dashboard 输出

系统 SHALL 在完成甲状腺癌指南全量匹配后，输出一份精准度 Dashboard，包含：
- 每个治疗项的展开结果和匹配结果对照表
- 匹配置信度分布统计
- 按项目类型（手术/检查/药品/支持）分类的准确率
- 与改进前结果的对比（改进前的 result_甲状腺恶性肿瘤.json 作为 baseline）

#### Scenario: Dashboard 包含对照表
- **WHEN** 甲状腺癌指南的全部 11 个治疗项完成展开和匹配
- **THEN** Dashboard 输出每个治疗项的：原始术语、展开子项列表、每个子项匹配到的医保编码/名称、匹配置信度

#### Scenario: Dashboard 包含 baseline 对比
- **WHEN** Dashboard 生成时
- **THEN** 同时展示改进前（baseline）的匹配结果，标注哪些项目从错误变为正确
