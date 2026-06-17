## ADDED Requirements

### Requirement: CSV 下载端点
系统 SHALL 提供 `GET /api/insurance/{disease_name}/export` 端点，返回 CSV 文件下载。

#### Scenario: 正常导出
- **WHEN** 请求 `GET /api/insurance/2型糖尿病/export`
- **THEN** 返回 `Content-Type: text/csv; charset=utf-8`，文件名为 `{disease_name}_医保层级.csv`，内容为 UTF-8 BOM 编码的扁平表

#### Scenario: CSV 列定义
- **WHEN** CSV 文件被生成
- **THEN** 列顺序为：目录类型, L1代码, L1名称, L2代码, L2名称, 综合码, 综合名称, 核心码, 核心名称, 展开理由, 标签, 原章节, 原治疗措施

#### Scenario: 空数据导出
- **WHEN** 该病种无医保层级数据
- **THEN** CSV 仅包含表头行，无数据行

### Requirement: 前端导出按钮
医保层级 Tab SHALL 在右上角提供"导出CSV"按钮。

#### Scenario: 点击导出
- **WHEN** 用户点击"导出CSV"按钮
- **THEN** 浏览器触发 CSV 文件下载

#### Scenario: 无数据时按钮禁用
- **WHEN** 当前病种无医保层级数据
- **THEN** 导出按钮显示为禁用状态
