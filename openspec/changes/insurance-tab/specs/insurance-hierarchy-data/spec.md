## ADDED Requirements

### Requirement: SQL Server 表结构
系统 SHALL 在 SQL Server 中创建 `insurance_hierarchy` 表，以 `(disease_name, core_code)` 为唯一约束。

#### Scenario: 表创建
- **WHEN** 执行数据库初始化脚本
- **THEN** `insurance_hierarchy` 表被创建，包含字段：id, disease_name, catalog_type, l1_code, l1_name, l2_code, l2_name, comprehensive_code, comprehensive_name, core_code, core_name, expand_reason, label, source_chapter, source_treatment, updated_at, updated_by

#### Scenario: 唯一约束
- **WHEN** 插入 `(disease_name, core_code)` 已存在的记录
- **THEN** 操作被唯一约束拒绝

### Requirement: 从图谱数据重建医保层级
系统 SHALL 提供 `rebuild_insurance_hierarchy(disease_name)` 操作，从最新图谱数据提取有码展开项，查医保目录补全层级信息，去重后写入 SQL 表。

#### Scenario: 正常重建
- **WHEN** 调用重建操作，图谱中有 N 个有码展开项（去重后 M 个核心码）
- **THEN** 系统从 `svc_all.xlsx` 和 `med_all.xlsx` 查表补全 L1、L2、综合码等层级列，对同核心码保留置信度最高的行，INSERT M 行到 `insurance_hierarchy`

#### Scenario: 重建保留用户标签
- **WHEN** 重建时 `insurance_hierarchy` 中已有该病种的记录且用户修改过 `label`
- **THEN** 重建后同 `core_code` 的行保留原有 `label` 值，新增的 `core_code` 默认 `label=0`

#### Scenario: 图谱无有码项
- **WHEN** 图谱中所有展开项均无医保码
- **THEN** 该病种在 `insurance_hierarchy` 中无记录（空表）

### Requirement: 层级查表补全
重建时 SHALL 根据核心码判断编码类型（纯数字=诊疗，否则=药品），从对应目录 Excel 查表补全层级字段。

#### Scenario: 诊疗项目层级补全
- **WHEN** 核心码为纯数字（如 `250302003`）
- **THEN** 从 `svc_all.xlsx` 查找匹配行，填充 `catalog_type=诊疗`、`l2_code`、`l2_name`、`comprehensive_code`、`comprehensive_name`，`l1_code` 和 `l1_name` 为空

#### Scenario: 药品层级补全
- **WHEN** 核心码非纯数字（如 `XA10BAE021`）
- **THEN** 从 `med_all.xlsx` 查找匹配行，填充 `catalog_type=药品`、`l1_code`、`l1_name`、`l2_code`、`l2_name`、`comprehensive_code`、`comprehensive_name`

#### Scenario: 核心码在目录中未找到
- **WHEN** 核心码在两个 Excel 中均未找到
- **THEN** 仍创建记录，层级列填充为空，`catalog_type` 根据编码格式推断

### Requirement: 查询 API
系统 SHALL 提供 `GET /api/insurance/{disease_name}` 端点返回该病种的医保层级扁平数据。

#### Scenario: 查询已有数据
- **WHEN** 请求 `GET /api/insurance/2型糖尿病`，表中有该病种的记录
- **THEN** 返回 JSON 数组，每项包含所有列字段，按 `catalog_type → l1_code → l2_code → comprehensive_code → core_code` 排序

#### Scenario: 查询无数据
- **WHEN** 请求 `GET /api/insurance/不存在的病种`
- **THEN** 返回空数组 `[]`

### Requirement: 更新标签 API
系统 SHALL 提供 `PATCH /api/insurance/{disease_name}/{core_code}` 端点更新单行的 `label` 字段。

#### Scenario: 更新标签成功
- **WHEN** 请求 `PATCH /api/insurance/2型糖尿病/250302003` body `{"label": 1}`
- **THEN** 系统更新该行 `label=1`、`updated_at=当前时间`，返回 `{"status": "ok"}`

#### Scenario: 记录不存在
- **WHEN** 请求的 `disease_name + core_code` 在表中不存在
- **THEN** 返回 404

### Requirement: 重建 API
系统 SHALL 提供 `POST /api/insurance/{disease_name}/rebuild` 端点触发重建。

#### Scenario: 触发重建
- **WHEN** 请求 `POST /api/insurance/2型糖尿病/rebuild`
- **THEN** 系统执行重建流程，返回 `{"status": "ok", "count": M}`（M=去重后行数）
