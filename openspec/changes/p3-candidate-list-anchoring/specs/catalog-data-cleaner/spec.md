## ADDED Requirements

### Requirement: 目录数据清洗

系统 SHALL 在加载 svc_all.xlsx 和 med_all.xlsx 时自动清洗 `核心名称` 字段：去除 `\n` 换行符、去除首尾空白。清洗结果 MUST 缓存在内存中，同一进程内不重复加载。

#### Scenario: 换行符清洗
- **WHEN** svc_all 中某条目的核心名称为 `"左甲状腺素钠\n片"`
- **THEN** 清洗后 MUST 返回 `"左甲状腺素钠片"`

#### Scenario: 多处换行符
- **WHEN** med_all 中某条目的核心名称为 `"甲状腺球蛋白\n抗体及甲状腺\n微粒体抗体诊\n断试剂盒"`
- **THEN** 清洗后 MUST 返回 `"甲状腺球蛋白抗体及甲状腺微粒体抗体诊断试剂盒"`

#### Scenario: 内存缓存
- **WHEN** 同一进程内第二次调用目录数据
- **THEN** SHALL 直接返回缓存结果，不重新读取 Excel 文件

### Requirement: 清洗后数据完整性

清洗过程 MUST NOT 删除或合并任何条目。清洗后的条目数量 SHALL 等于原始条目数量。

#### Scenario: 条目数一致
- **WHEN** svc_all 原始有 4631 条
- **THEN** 清洗后 MUST 仍为 4631 条
