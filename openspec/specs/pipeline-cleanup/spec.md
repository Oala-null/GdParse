## ADDED Requirements

### Requirement: 删除指南时清理 result 目录
`delete_graph()` SHALL 在删除数据库记录和缓存文件后，同步删除 `result/{disease_name}/` 整个目录。

#### Scenario: 正常清理 result 目录
- **WHEN** 删除指南 "甲状腺癌" 且 `result/甲状腺癌/` 目录存在
- **THEN** 系统使用 shutil.rmtree 删除整个目录，删除成功后无日志

#### Scenario: result 目录不存在
- **WHEN** 删除指南 "甲状腺癌" 但 `result/甲状腺癌/` 目录不存在
- **THEN** 系统跳过此步骤，不报错

#### Scenario: result 目录删除失败
- **WHEN** 删除指南 "甲状腺癌" 但 `result/甲状腺癌/` 因文件锁等原因删除失败
- **THEN** 系统记录 `logger.warning` 日志，不影响整体删除流程的成功返回

### Requirement: 删除指南时清理 pdf_result 目录
`delete_graph()` SHALL 在删除数据库记录后，同步删除 `pdf_result/{disease_name}/` 目录。

#### Scenario: 正常清理 pdf_result 目录
- **WHEN** 删除指南 "甲状腺癌" 且 `pdf_result/甲状腺癌/` 目录存在
- **THEN** 系统使用 shutil.rmtree 删除整个目录

#### Scenario: pdf_result 目录不存在
- **WHEN** 删除指南但对应 pdf_result 目录不存在
- **THEN** 系统跳过此步骤，不报错

### Requirement: 删除后重新导入不跳过 Stage 1
删除指南后重新导入同名指南时，流水线 SHALL 正常执行 Stage 1 而非跳过。

#### Scenario: 删除后重新导入
- **WHEN** 用户删除指南 "甲状腺癌" 后再次上传并解析
- **THEN** `_stage1_result_exists()` 返回 False（因为 `result/甲状腺癌/intermediate/` 已被清理），Stage 1 正常执行
