# GdParse API 参考（主用例 90%）

覆盖外部系统/前端最常用的端点字段。进阶字段（聚合规则、SSE 心跳、调试开关等）见 `api_reference_advanced.md`。

## 鉴权

- 多数读端点：无鉴权
- 写端点（save/rename/delete/upload/pipeline.run）：`Authorization: Bearer <JWT>`
- 获取 JWT：`POST /api/auth/login`

## 端点清单

| 方法 | 路径 | 鉴权 | 说明 |
|------|------|------|------|
| POST | `/api/auth/login` | 无 | 登录拿 JWT |
| GET | `/api/graph/list` | 无 | 指南列表 |
| GET | `/api/graph/load?disease=` | 无 | 加载图谱 |
| GET | `/api/graph/load_full?disease=` | 无 | 一次返回 图谱 + 医保层级（推荐） |
| POST | `/api/graph/save` | Bearer | 保存图谱（乐观锁，医保层级走异步重建） |
| GET | `/api/insurance/{disease}` | 无 | 医保层级扁平数据 |
| PATCH | `/api/insurance/{disease}/{core_code}` | 无 | 更新 label（0/1/2 = 必做/可做/不做） |
| POST | `/api/insurance/{disease}/rebuild` | 无 | 强制重建医保层级 |
| GET | `/api/insurance/{disease}/export` | 无 | CSV 导出 |
| **GET** | **`/api/guide/{disease}/source_text`** | **无** | **v3.10 新：返回 PDF 提取的原文文本 + 元数据** |
| POST | `/api/pipeline/run` | Bearer | SSE 流水线（Stage 0→4.5） |

## `/api/insurance/{disease}` — 90% 用例字段

返回数组，每行字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| catalog_type | string | "诊疗" / "药品" |
| l1_code / l1_name | string | 一级目录 |
| l2_code / l2_name | string | 二级目录 |
| comprehensive_code / comprehensive_name | string | 综合码 / 名称 |
| core_code / core_name | string | 核心码 / 名称 |
| expand_reason | string | M3-Plus 展开理由 |
| label | int | 0=必做 / 1=可做 / 2=不做（CHECK 约束） |
| match_confidence | float \| null | Stage 2 匹配置信度（v3.9+） |
| source_chapter / source_treatment | string | 来源章节 / 治疗措施名 |
| **path_type** | **string** | **v3.10 新：路径类型 ∈ {"手术操作","非手术操作","通用诊断",""}** |
| **is_surgical_body** | **bool** | **v3.10 新：是否手术本体（path_type=手术操作 且命中 mapping_icd9）** |
| **path_type_source** | **string** | **v3.10 新：路径来源 ∈ {"chapter","override","aggregation","legacy",""}** |

## `/api/guide/{disease}/source_text` — v3.10 新

返回结构：

```json
{
  "text_content": "（PDF 提取的纯文本，UTF-8）",
  "file_name": "甲状腺癌.pdf",
  "total_pages": 65,
  "has_tables": true
}
```

### 状态码

| 状态码 | 场景 | 响应体 |
|--------|------|--------|
| 200 | 正常返回 | 见上 |
| 404 | 指南不存在 | `{"detail":"指南不存在"}` |
| 404 | 原文未提取 | `{"detail":"原文未提取，请先运行流水线"}` |

### 设计说明

- disease 通过 `guide_graphs.guide_name` 反查目录名
- 优先读 `pdf_result/{guide_name}/parsed_full.json`（Stage 0 提取结果，含表格/页数/TOC 等元数据）
- 老指南兜底读 `pdf_result/{guide_name}/text.txt`（此时 file_name/total_pages 返回 null，has_tables=false）

## 错误响应通用结构

```json
{ "detail": "错误说明（中文）" }
```

| 状态码 | 含义 |
|--------|------|
| 200 | 成功 |
| 400 | 请求格式错误（如 label 越界、参数类型） |
| 401 | 未鉴权 / JWT 失效 |
| 403 | 权限不足（如 editor 调用 admin 端点） |
| 404 | 资源不存在 |
| 409 | 乐观锁冲突（save 时 version 不匹配） |
| 500 | 服务端异常（含数据库连接失败） |

## 状态码速查（端点 × 关键错误）

| 端点 | 200 | 404 | 401/403 |
|------|-----|-----|---------|
| `/api/graph/load_full` | 图谱+医保 | 指南不存在 | — |
| `/api/insurance/{disease}` | 数组 | （空数组而非 404） | — |
| `/api/insurance/{disease}/{core_code}` PATCH | label 已更新 | core_code 不存在 | — |
| `/api/guide/{disease}/source_text` | 文本+元数据 | 指南不存在 / 原文未提取 | — |
| `/api/graph/save` | version 新值 | — | 401 未登录 / 409 版本冲突 |
| `/api/pipeline/run` (SSE) | event-stream | — | 401 未登录 |
