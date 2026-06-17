# GdParse 集成 API CHANGELOG

外部对接需要关注的变更（端点 / 字段 / 行为）。内部实现变更（性能 / 重构）见 `MEMORY.md`。

## v3.10 (2026-05-28) — 路径分类 + 指南原文 Tab

**非 BREAKING**（仅新增字段与端点，旧消费者向前兼容）。

### 新端点

- **`GET /api/guide/{disease}/source_text`** — 返回 PDF 提取的原文文本 + 元数据。

```bash
curl -s http://localhost:8889/api/guide/甲状腺恶性肿瘤/source_text | jq
# {
#   "text_content": "（全文）",
#   "file_name": "甲状腺癌.pdf",
#   "total_pages": 65,
#   "has_tables": true
# }
```

404 情况：`{"detail": "指南不存在"}` 或 `{"detail": "原文未提取，请先运行流水线"}`。

### `/api/insurance/{disease}` 新增三字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `path_type` | string | 路径类型 ∈ {"手术操作","非手术操作","通用诊断",""} |
| `is_surgical_body` | bool | 是否手术本体（path_type=手术操作 且命中 mapping_icd9） |
| `path_type_source` | string | 路径来源 ∈ {"chapter","override","aggregation","legacy",""} |

#### diff 示例（同一行）

**v3.9 返回：**
```json
{
  "catalog_type": "诊疗", "l2_code": "33", "core_code": "330300010",
  "core_name": "甲状腺全切除术", "label": 0,
  "match_confidence": 92.5, "source_chapter": "手术治疗"
}
```

**v3.10 返回（新增三字段）：**
```json
{
  "catalog_type": "诊疗", "l2_code": "33", "core_code": "330300010",
  "core_name": "甲状腺全切除术", "label": 0,
  "match_confidence": 92.5, "source_chapter": "手术治疗",
  "path_type": "手术操作",
  "is_surgical_body": true,
  "path_type_source": "chapter"
}
```

### `/api/insurance/{disease}/export`（CSV 导出）

CSV 表头追加三列：`路径类型 / 手术本体（✓ 或 空）/ 路径来源（章节/措施覆盖/聚合/老格式注入）`。

### 数据库 schema 变更

`insurance_hierarchy` 表 ALTER ADD 三列（脚本：`scripts/migrate_add_path_type.py`，幂等）：
- `path_type NVARCHAR(20) NULL`
- `is_surgical_body BIT NULL`
- `path_type_source NVARCHAR(20) NULL`

### 流水线 schema（result_*.json）

- 治疗章节对象新增：`路径类型`、`路径归属理由`
- 治疗措施对象新增：`路径类型覆盖`(可空)、`路径覆盖理由`
- 展开项目对象新增：`路径类型`（生效值）、`路径类型覆盖`

### 老指南兼容

不需重跑 Stage 1。`compat_service.py` 在 v3→v4 转换时自动按老固定章节注入路径类型：
- 围手术期治疗方案（术前/术中/术后）→ 手术操作
- 非手术治疗方案 → 非手术操作

`path_type_source` 标记为 `"legacy"`，前端展示"L"角标 + tooltip。

### 前端 SPA 新功能

- 详情页 view-tabs 增加第四个："**指南原文**"（Ctrl+F 全文搜索 + 上下跳转 + Esc 清空 + 匹配计数）
- 医保层级表新增"路径类型"列（紧跟"目录类型"），★ 标记手术本体；上方下拉支持按路径类型筛选

---

## v3.9 (2026-05-12) — 医保层级置信度 + SSE 入库孤儿修复

**非 BREAKING**（新增字段）。

- `/api/insurance/{disease}` 新增 `match_confidence` 字段
- 新端点：`/api/graph/load_full` — 一次返回图谱 + 医保层级
- `insurance_hierarchy` 新增 `match_confidence DECIMAL(5,2) NULL` 列（`scripts/migrate_add_match_confidence.py` 迁移）
- SSE 流水线：`_run_pipeline(persist_to_db=True)` 内部完成入库，客户端断开 SSE 也不丢库
- `label` 显式 CHECK 约束 `(label IN (0,1,2))` —— 0=必做 / 1=可做 / 2=不做
- 前端 SPA：Ctrl+F 末级搜索 + 医保表"置信度"列（绿 ≥80 / 黄 50-79 / 红 <50 / 灰 NULL）

---

## v3.0 之前

历史变更见 `MEMORY.md` 的"版本演进"章节。
