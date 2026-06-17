## MODIFIED Requirements

### Requirement: 图谱保存到 SQL Server
保存操作 SHALL 将图谱 JSON 写入 SQL Server `guide_graphs` 表，同时记录修改人和时间。保存成功后 SHALL 异步触发医保层级表重建。

#### Scenario: 首次保存新指南
- **WHEN** 用户编辑图谱后点击保存，且该病种在数据库中无记录
- **THEN** 系统 INSERT 新记录（version=1, updated_by=当前用户），同时写入 `web/data/{disease}.json` 作为缓存，并触发 `rebuild_insurance_hierarchy`

#### Scenario: 更新已有指南
- **WHEN** 用户编辑图谱后点击保存，且该病种已有记录
- **THEN** 系统 UPDATE 主记录（version+1, updated_by=当前用户, updated_at=当前时间），同时更新本地缓存，并触发 `rebuild_insurance_hierarchy`

#### Scenario: 重建失败不阻断保存
- **WHEN** 图谱保存成功但医保层级重建失败
- **THEN** 图谱保存仍然成功返回，重建失败仅记录日志警告
