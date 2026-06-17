## ADDED Requirements

### Requirement: gcd_guideline_map 表结构
GdParse SQL Server 数据库 SHALL 包含 `gcd_guideline_map` 表，存储指南展开项目与 GCD DIP 组的逐项匹配结果。

表结构：
| 列名 | 类型 | 说明 |
|------|------|------|
| id | INT IDENTITY PK | 自增主键 |
| guideline_name | NVARCHAR(200) NOT NULL | 指南名称 |
| disease_name | NVARCHAR(200) NOT NULL | 疾病名称 |
| icd10_code | VARCHAR(20) NOT NULL | ICD-10 编码 |
| gcd_id | VARCHAR(100) NOT NULL | GCD 路径 ID |
| dip_code | VARCHAR(100) | DIP 分组编码 |
| dip_name | NVARCHAR(300) | DIP 分组名称 |
| item_code | VARCHAR(20) NOT NULL | 医保编码 |
| item_name | NVARCHAR(200) | 项目名称 |
| in_gcd | BIT NOT NULL | 该编码是否在此 GCD 路径中 |
| source | VARCHAR(20) DEFAULT 'code_match' | 匹配来源 |
| created_at | DATETIME DEFAULT GETDATE() | 创建时间 |

#### Scenario: 建表脚本执行
- **WHEN** 运行 `init_gdparse_db.py` 或独立建表脚本
- **THEN** `gcd_guideline_map` 表在 GdParse 数据库中创建（IF NOT EXISTS 幂等）

### Requirement: 四向倒查索引
表 SHALL 包含以下索引以支持高效倒查：
- `ix_gcd_item_code (item_code)` — 按医保编码倒查
- `ix_gcd_gcd_id (gcd_id)` — 按 GCD 组倒查
- `ix_gcd_icd10 (icd10_code)` — 按 ICD 编码倒查
- `ix_gcd_guideline (guideline_name)` — 按指南倒查

#### Scenario: 按医保编码倒查
- **WHEN** 查询 `WHERE item_code = '250310001'`
- **THEN** 返回所有包含该检验项的指南×DIP 组记录

#### Scenario: 按 GCD 组倒查
- **WHEN** 查询 `WHERE gcd_id = 'c73_x_06_2x00'`
- **THEN** 返回该 DIP 组对应的所有指南推荐项匹配记录

### Requirement: Pipeline 自动写入
`enrich_gcd_usage()` 完成频次计算后，SHALL 将匹配结果批量写入 `gcd_guideline_map` 表。

写入前 SHALL 先删除同一 `guideline_name + disease_name` 的旧记录（幂等更新）。

#### Scenario: 正常写入
- **WHEN** pipeline 完成甲状腺恶性肿瘤的 GCD 匹配
- **THEN** 表中写入 52（展开项）× 44（DIP 组）= 2,288 行记录

#### Scenario: 重复执行幂等
- **WHEN** 同一指南同一疾病再次运行 pipeline
- **THEN** 旧记录被删除，新记录写入，总行数不变

#### Scenario: 数据库不可用
- **WHEN** SQL Server 连接失败
- **THEN** 记录 warning 日志 "GCD匹配结果写入数据库失败"，不影响 result JSON 输出和 pipeline 完成

### Requirement: 建表脚本集成
`gcd_guideline_map` 的 DDL SHALL 添加到 `scripts/init_gdparse_db.py` 的 `DDL_STATEMENTS` 列表中，与现有三张表一起执行。

#### Scenario: 增量建表
- **WHEN** 数据库已有 users/guide_graphs/guide_edit_history 三张表
- **THEN** 脚本只创建 gcd_guideline_map（IF NOT EXISTS），不影响现有表
