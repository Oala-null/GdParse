## ADDED Requirements

### Requirement: FastAPI 应用结构
系统 SHALL 在 `src/api/` 目录下创建 FastAPI 应用，提供指南搜索、文件上传、流水线执行、目录检索、图谱管理和 Neo4j 同步的 REST API。

#### Scenario: 启动 API 服务
- **WHEN** 执行 `python -m uvicorn src.api.main:app --reload --port 8889`
- **THEN** FastAPI 服务在 8889 端口启动，API 文档可访问 `http://localhost:8889/docs`，前端 SPA 可访问 `http://localhost:8889/`

### Requirement: 指南搜索 API
系统 SHALL 提供 `GET /api/search` 接口，接受 `q` 查询参数，返回互联网搜索结果。

#### Scenario: 搜索成功
- **WHEN** 请求 `GET /api/search?q=甲状腺癌诊疗指南`
- **THEN** 返回 JSON 数组，每个元素包含 `title`, `url`, `snippet`, `source`（域名）

### Requirement: PDF 下载 API
系统 SHALL 提供 `POST /api/download` 接口，接受 PDF URL，下载到本地。

#### Scenario: 下载成功
- **WHEN** 请求 `POST /api/download` body 为 `{"url": "https://example.com/guide.pdf"}`
- **THEN** 下载 PDF 到 `src/pdf_source/`，返回 `{"filename": "guide.pdf", "size": 2345678, "status": "ok"}`

### Requirement: 文件上传 API
系统 SHALL 提供 `POST /api/upload` 接口，接受 multipart/form-data 上传的 PDF 文件。

#### Scenario: 上传 PDF
- **WHEN** 请求 `POST /api/upload` 带 PDF 文件
- **THEN** 文件保存到 `src/pdf_source/`，返回文件名和大小

### Requirement: 流水线执行 API（SSE）
系统 SHALL 提供 `POST /api/pipeline/run` 接口，启动全流水线解析，通过 SSE 推送各阶段进度。

#### Scenario: 执行流水线
- **WHEN** 请求 `POST /api/pipeline/run` body 为 `{"filename": "甲状腺癌.pdf", "disease": "甲状腺恶性肿瘤"}`
- **THEN** 返回 SSE 流，依次推送：`{"stage": "1", "status": "running"}`, `{"stage": "1", "status": "done", "items": 12}`, `{"stage": "1.5", "status": "running"}`, ... 直到全部完成，最后推送完整结果 JSON

### Requirement: 目录数据 API
系统 SHALL 提供 `GET /api/catalog/all` 接口，返回 svc_all + med_all 的精简数据（编码和名称）。

#### Scenario: 获取目录数据
- **WHEN** 请求 `GET /api/catalog/all`
- **THEN** 返回 JSON `{"svc": [{"code": "310403012", "name": "间接喉镜检查"}, ...], "med": [{"code": "XA01AAA", "name": "xx药"}, ...]}`

### Requirement: 图谱保存 API
系统 SHALL 提供 `POST /api/graph/save` 接口，保存编辑后的图谱 JSON 数据到本地文件。

#### Scenario: 保存图谱
- **WHEN** 请求 `POST /api/graph/save` body 为 Cytoscape JSON 格式的图谱数据 + 疾病名称
- **THEN** 数据保存到 `src/web/data/{疾病名称}.json`，返回 `{"status": "ok"}`

### Requirement: Neo4j 同步 API
系统 SHALL 提供 `POST /api/neo4j/sync` 接口，将图谱数据同步到 Neo4j。

#### Scenario: 同步成功
- **WHEN** 请求 `POST /api/neo4j/sync` body 为图谱 JSON 数据
- **THEN** 数据写入 Neo4j，返回 `{"status": "ok", "nodes": 45, "edges": 52}`

### Requirement: 静态文件服务
FastAPI 应用 SHALL 挂载 `src/web/` 目录为静态文件根目录，使前端 SPA 可以通过根路径访问。

#### Scenario: 访问前端
- **WHEN** 浏览器访问 `http://localhost:8889/`
- **THEN** 返回 `src/web/index.html`

### Requirement: 已导入指南列表 API
系统 SHALL 提供 `GET /api/guides` 接口，返回已导入的指南列表及其解析状态。

#### Scenario: 列出指南
- **WHEN** 请求 `GET /api/guides`
- **THEN** 返回 `src/pdf_source/` 下所有 PDF 文件和 `src/result/` 下对应的解析结果状态
