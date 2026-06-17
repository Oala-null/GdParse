## ADDED Requirements

### Requirement: 展开项目节点 hover 显示 GCD 使用率
前端 SHALL 在用户鼠标悬停到展开项目（`level="expanded"`）Cytoscape 节点上时，显示一个浮动 tooltip，内容为该项目的 GCD 使用率。

Tooltip 格式：`{hit_count}/{total_groups} ({usage_rate}%使用率)`
示例：`37/44 (84.1%使用率)`

#### Scenario: 有 gcd_usage 数据的节点
- **WHEN** 用户鼠标悬停到一个包含 `gcd_usage` 数据的展开项目节点
- **THEN** 在鼠标位置附近显示 tooltip，内容为 `37/44 (84.1%使用率)`

#### Scenario: 无 gcd_usage 数据的节点
- **WHEN** 用户鼠标悬停到一个不含 `gcd_usage` 数据的展开项目节点
- **THEN** 不显示 tooltip（或显示 "无DIP数据"）

#### Scenario: 鼠标移出节点
- **WHEN** 用户鼠标从展开项目节点移出
- **THEN** tooltip 立即隐藏

### Requirement: Tooltip 数据来源
前端 SHALL 从 result JSON 的展开项目对象的 `gcd_usage` 字段读取 tooltip 数据。数据在 `addTreatments()` 构建 Cytoscape 节点时存入 `nodeDataMap`。

#### Scenario: 数据传递链路
- **WHEN** pipeline 结果加载并渲染图谱
- **THEN** 每个展开项目节点的 `nodeDataMap` 中包含 `expData.gcd_usage` 对象（若有）

### Requirement: Tooltip 样式
Tooltip SHALL 使用固定样式：白色背景、1px 边框、圆角、小字号、带阴影。不引入第三方 tooltip 库。

#### Scenario: 视觉一致性
- **WHEN** tooltip 显示
- **THEN** tooltip 不遮挡节点本身，位于节点上方或右侧，z-index 高于图谱层
