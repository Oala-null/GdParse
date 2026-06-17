# GdParse 集成 Quickstart

5 分钟跑通：登录 → 加载指南 → 查询医保层级 → 取指南原文。

## 前置

- 服务地址（开发）：`http://localhost:8889`
- 服务地址（生产）：`http://192.168.31.62:8889`
- 默认账号：`admin / admin123`（首次部署后建议改密）

## 1. 登录获取 JWT

```bash
curl -s -X POST http://localhost:8889/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}'
# → {"access_token":"eyJ...","token_type":"bearer","role":"admin",...}
```

## 2. 列出指南

```bash
curl -s http://localhost:8889/api/graph/list | jq
```

## 3. 一次拉回图谱 + 医保层级（推荐，详情页用）

```bash
curl -s "http://localhost:8889/api/graph/load_full?disease=甲状腺恶性肿瘤" | jq '.insurance_hierarchy | length'
```

## 4. 仅查医保层级（含 path_type / is_surgical_body / path_type_source，v3.10+）

```bash
curl -s http://localhost:8889/api/insurance/甲状腺恶性肿瘤 | jq '.[0]'
# → {
#   "catalog_type": "诊疗", "core_code": "330300010", ...
#   "path_type": "手术操作", "is_surgical_body": true, "path_type_source": "chapter",
#   ...
# }
```

## 5. 取指南原文（v3.10 新增）

```bash
curl -s http://localhost:8889/api/guide/甲状腺恶性肿瘤/source_text | jq '{file_name, total_pages, has_tables, length: (.text_content|length)}'
# → {"file_name":"甲状腺癌.pdf","total_pages":65,"has_tables":true,"length":32052}
```

## 6. CSV 导出（v3.10 起含"路径类型 / 手术本体 / 路径来源"三列）

```bash
curl -sO "http://localhost:8889/api/insurance/甲状腺恶性肿瘤/export"
```

## 浏览器入口

打开 `http://localhost:8889/`，登录后：
- 详情页有 3 个 Tab：**知识图谱 / 医保层级 / 指南原文 (v3.10 新)**
- 医保层级 Tab：表头新增"路径类型"列，★ 为手术本体；上方下拉可按路径类型筛选
- 指南原文 Tab：Ctrl+F (Cmd+F) 全文搜索，Enter 跳下一个，Shift+Enter 跳上一个，Esc 清空
