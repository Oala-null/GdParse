## ADDED Requirements

### Requirement: CatalogLoader 加载 ICD 映射表
CatalogLoader 初始化时 SHALL 额外加载 `base_db/核心码映射icd.xlsx`，按 `core_cd` 聚合为 list 列，通过 LEFT JOIN merge 到 svc_df。merge 后 svc_df 行数 MUST 与原始行数一致。med_df MUST NOT 被修改。

#### Scenario: 正常加载 merge
- **WHEN** CatalogLoader 初始化且映射表文件存在
- **THEN** svc_df 新增 `icd_codes: List[str]` 和 `icd_names: List[str]` 两列，无 ICD 映射的行值为空列表 `[]`

#### Scenario: 映射表不存在时降级
- **WHEN** CatalogLoader 初始化但 `核心码映射icd.xlsx` 文件不存在
- **THEN** svc_df 仍正常加载，`icd_codes` 和 `icd_names` 列填充为空列表 `[]`，打印警告日志，不抛异常

#### Scenario: 浮点编码清洗
- **WHEN** 映射表 `core_cd` 列值为浮点数（如 `120100015.0`）
- **THEN** 清洗为字符串 `"120100015"` 后再与 svc_df 的 `核心码` 列 merge

### Requirement: catalog_service.load_catalog 包含 ICD 信息
`load_catalog()` 返回的 svc_items 中每个条目 SHALL 包含 `icd_codes` 和 `icd_names` 字段。

#### Scenario: 流水线内部缓存含 ICD
- **WHEN** 流水线调用 `load_catalog()` 获取 svc 条目
- **THEN** 每个条目结构为 `{"code": str, "name": str, "icd_codes": List[str], "icd_names": List[str]}`

### Requirement: SQL Server catalog_svc 表扩展
`catalog_svc` 表 SHALL 新增 `icd_codes NVARCHAR(MAX)` 和 `icd_names NVARCHAR(MAX)` 列，存储 JSON 数组字符串。`import_catalog_to_sql.py` 脚本 SHALL 在导入时填充这两列。

#### Scenario: 导入脚本写入 ICD 列
- **WHEN** 运行 `import_catalog_to_sql.py` 导入 svc 数据
- **THEN** catalog_svc 表每行的 `icd_codes` 列包含该核心码对应的 ICD 编码 JSON 数组（如 `["96.0100","96.0200"]`），无映射时为 `[]`

### Requirement: 一对多聚合去重
映射表中同一 `core_cd` + `proc_code` 组合可能有重复行（数据分析已发现）。聚合时 SHALL 对 `(proc_code, proc_name)` 对去重。

#### Scenario: 重复映射行去重
- **WHEN** 映射表中 `core_cd=120300001` 有 4 行 `proc_code=93.5901`
- **THEN** 聚合后该核心码的 ICD 列表中 `93.5901` 只出现一次
