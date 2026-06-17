# 06 · SQL Server 数据管理

| 项目 | 值 |
|---|---|
| 适用读者 | 需要看 / 改 / 清 数据库的人 |
| 读完你能做到 | 用 GUI 工具连上、写常用查询、清单条指南数据 |
| 最后验证 | 2026-04-19 |

---

## 1. 连接信息

| 字段 | 值 |
|---|---|
| Host | `192.168.31.142` |
| Port | `1433` |
| Database | `GdParse` |
| User | `machendong` |
| Password | `<本地 src/.env 的 GDPARSE_DB_PASSWORD，向 Shane 索取>` |
| 加密 | TrustServerCertificate=yes（自签证书） |

---

## 2. 装 GUI 工具

### 2a. Azure Data Studio（推荐，跨平台）

下载：https://learn.microsoft.com/sql/azure-data-studio/download-azure-data-studio

新建连接：
- Connection type: `Microsoft SQL Server`
- Server: `192.168.31.142,1433`
- Authentication type: `SQL Login`
- User: `machendong`
- Password: `<.env 的密码>`
- Database: `GdParse`
- 高级 → Trust server certificate: `True`

### 2b. DBeaver（备选）

下载 DBeaver Community → New Connection → SQL Server。同样的字段，记得勾 "Trust server certificate"。

### 2c. 命令行（无 GUI）

```bash
# Mac (装了 msodbcsql18 之后)
isql -v "DRIVER={ODBC Driver 18 for SQL Server};SERVER=192.168.31.142,1433;DATABASE=GdParse;UID=machendong;PWD=<pwd>;TrustServerCertificate=yes"

# 或 sqlcmd（如果装了）
sqlcmd -S 192.168.31.142,1433 -d GdParse -U machendong -P "<pwd>" -C
```

---

## 3. 表结构速查

| 表 | 用途 | 关键字段 |
|---|---|---|
| `users` | 工作站登录账号 | `id`, `username`, `password_hash` (bcrypt), `role` (`admin`/`editor`), `is_active` |
| `guide_graphs` | 指南图谱主表（SSOT） | `disease_name` (UNIQUE), `guide_name`, `graph_data` (NVARCHAR(MAX) JSON), `version` (乐观锁), `pipeline_version`, `updated_by`, `updated_at` |
| `guide_edit_history` | 每次保存的快照 | `disease_name`, `graph_data`, `version`, `updated_by`, `created_at` |
| `gcd_guideline_map` | Stage 4.5 GCD 频次匹配结果 | `guideline_name`, `disease_name`, `icd10_code`, `gcd_id`, `dip_code`, `item_code`, `in_gcd` (BIT), `source` |
| `catalog_svc` | 诊疗服务编码（svc_all + ICD merge） | `code`, `name`, `category`, `icd_codes`, `icd_names` |
| `catalog_med` | 药品编码 | `code`, `name`, `…` |
| `insurance_hierarchy` | 医保层级（CRUD 接口用） | `code`, `parent_code`, `level`, `name` |

---

## 4. 常用查询 cookbook

### 4.1 最近更新的 10 个指南
```sql
SELECT TOP 10 disease_name, guide_name, version, updated_by, updated_at
FROM guide_graphs
ORDER BY updated_at DESC;
```

### 4.2 某疾病当前最新版本
```sql
SELECT disease_name, version, pipeline_version, updated_at, LEN(graph_data) AS json_size
FROM guide_graphs
WHERE disease_name = '甲状腺恶性肿瘤';
```

### 4.3 某用户的全部编辑历史
```sql
SELECT disease_name, version, created_at
FROM guide_edit_history
WHERE updated_by = 'admin'
ORDER BY created_at DESC;
```

### 4.4 catalog_svc 编码 + ICD 联想
```sql
SELECT TOP 20 code, name, icd_codes, icd_names
FROM catalog_svc
WHERE name LIKE N'%甲状腺%' OR icd_names LIKE N'%甲状腺%';
```

### 4.5 GCD 使用率 Top 10（某指南）
```sql
SELECT item_code, item_name,
       SUM(CAST(in_gcd AS INT)) AS hit_count,
       COUNT(*) AS total_groups,
       1.0 * SUM(CAST(in_gcd AS INT)) / COUNT(*) AS usage_rate
FROM gcd_guideline_map
WHERE guideline_name = '甲状腺癌'
GROUP BY item_code, item_name
HAVING COUNT(*) >= 10
ORDER BY usage_rate DESC;
```

### 4.6 编辑历史记录数（看活跃程度）
```sql
SELECT disease_name, COUNT(*) AS edit_count, MAX(created_at) AS last_edit
FROM guide_edit_history
GROUP BY disease_name
ORDER BY edit_count DESC;
```

### 4.7 找一本指南的全部 DIP 路径覆盖
```sql
SELECT DISTINCT icd10_code, gcd_id, dip_code, dip_name
FROM gcd_guideline_map
WHERE guideline_name = '甲状腺癌';
```

### 4.8 graph_data 的实际大小（找异常大的图谱）
```sql
SELECT disease_name, version, LEN(graph_data) AS bytes
FROM guide_graphs
ORDER BY bytes DESC;
```

### 4.9 查所有可登录账号
```sql
SELECT id, username, display_name, role, is_active, created_at
FROM users
ORDER BY id;
```

---

## 5. 编码目录导入（首次部署 / 编码目录更新时用）

```bash
cd /Users/shane/26er/GdParse
GDPARSE_DB_DRIVER="ODBC Driver 18 for SQL Server" \
  uv run python src/scripts/import_catalog_to_sql.py
```

前置：`src/base_db/svc_all.xlsx` / `med_all.xlsx` / `核心码映射icd.xlsx` 必须存在；`.env` 数据库连接配好。

会做的事：
- 清 `catalog_svc` / `catalog_med` 表
- 重新读 Excel + merge ICD 映射 → 灌库
- 完成后 `/api/catalog/search` 立即生效

---

## 6. 完整清掉一本指南的 SQL（级联）

⚠️ **执行前务必确认 disease_name 拼写完全一致**（包括全/半角符号）。

```sql
BEGIN TRANSACTION;

DECLARE @disease NVARCHAR(100) = N'甲状腺恶性肿瘤';
DECLARE @guideline NVARCHAR(200) = N'甲状腺癌';

DELETE FROM gcd_guideline_map   WHERE guideline_name = @guideline;
DELETE FROM guide_edit_history  WHERE disease_name   = @disease;
DELETE FROM guide_graphs        WHERE disease_name   = @disease;

-- 检查影响行数后再决定 COMMIT 还是 ROLLBACK
SELECT @@ROWCOUNT AS last_delete_rows;
-- COMMIT;
-- ROLLBACK;
```

文件系统也要清：

```bash
rm -rf src/result/result_甲状腺恶性肿瘤.json
rm -rf src/pdf_result/甲状腺癌
```

---

## 7. 备份建议

**生产 SQL Server 的 Maintenance Plan 由 DBA 负责**（运维侧）。如果你要主动申请：
- 找 DBA / IT 申请：`GdParse` 库每日全备 + 1 小时增量
- 备份位置：DBA 那边的备份盘

**临时本地导出**（手工备份某次大改之前）：

```sql
-- Azure Data Studio 里执行 BACKUP（需要 sysadmin 权限，可能没有）
BACKUP DATABASE GdParse
TO DISK = '/var/opt/mssql/backup/GdParse_20260419.bak'
WITH FORMAT, COMPRESSION;
```

或者 export 单表为 CSV：Azure Data Studio 右键 `guide_graphs` → "Export" → CSV。

---

## 8. 看版本号、Schema 元信息

```sql
-- SQL Server 版本
SELECT @@VERSION;

-- 某表的字段
SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_NAME = 'guide_graphs';

-- 表的索引
EXEC sp_helpindex 'guide_graphs';
```
