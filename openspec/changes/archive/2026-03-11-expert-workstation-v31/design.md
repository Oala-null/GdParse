## Context

GdParse v3.0 工作站已有完整的指南解析流水线（Stage 1→4）和 Cytoscape.js 前端可视化，但数据仅存储在本地 `web/data/*.json` 文件中，无用户系统、无持久化、无版本管理。目前有 3 个已解析指南（甲状腺癌/骨质疏松症/急性胆囊炎），其中只有甲状腺癌使用了 v3.0 完整流水线输出。

**现有基础设施**:
- SQL Server 192.168.31.142,1433 — 已建库 `GdParse`，账号 `machendong` / `<部署时在 .env 设置 GDPARSE_DB_PASSWORD>`
- Neo4j bolt://192.168.31.62:7687 — 已有连接代码 `neo4j_service.py`
- Tavily API key 已在 `.env` 中配置
- Zadig 项目已有成熟的 SQLAlchemy + pyodbc 连接模式可参考

**约束**: 全中文开发，前端为单文件 SPA（index.html），不引入前端构建工具。

## Goals / Non-Goals

**Goals:**
- 专家每次编辑保存后，数据持久化到 SQL Server，重启/换机器后仍可复现
- 支持多人协作，每次保存标记修改人和时间
- 每个病种保留最近 3 个编辑版本，可追溯
- 首页动态展示所有已保存指南，含修改时间和修改人
- 联网搜索可用（Tavily），指南列表可点击导航
- 前端和 Neo4j 同时兼容 v2/v3.0 两种 JSON 格式

**Non-Goals:**
- 不做实时协同编辑（Google Docs 式）——谁最后保存谁生效
- 不做复杂权限控制（仅 admin/editor 两级）
- 不做前端框架迁移（保持单文件 SPA）
- 不做版本 diff 对比 UI（仅保留历史快照）
- 不做 HTTPS/OAuth——内网环境，简单 JWT 即可

## Decisions

### D1: 认证方案 — JWT + bcrypt

**选择**: 无状态 JWT token，密码 bcrypt 哈希存储

**理由**:
- 比 session 简单，无需 Redis/session store
- FastAPI 原生支持 `python-jose` + `passlib`
- 内网环境安全要求不高，JWT 足够

**替代方案**:
- Session-based: 需要额外存储，对单文件 SPA 更复杂
- OAuth2/OIDC: 过度工程，内网无 IdP

**实现**: token 有效期 24h，存 localStorage，每次 API 请求 `Authorization: Bearer <token>`

### D2: 数据存储架构 — SQL Server 为 SSOT

**选择**: SQL Server `guide_graphs` 表为权威数据源（SSOT），`web/data/` 降级为缓存

```
保存流程:
  前端编辑 → POST /api/graph/save
    → 1. UPSERT guide_graphs (主记录)
    → 2. INSERT guide_edit_history (版本快照)
    → 3. DELETE 超过3个的旧版本
    → 4. 写 web/data/{disease}.json (缓存)

加载流程:
  GET /api/graph/load?disease=xxx
    → 1. 查 SQL Server guide_graphs
    → 2. 有 → 返回 graph_data
    → 3. 无 → 读 result/{guide}/result_*.json (初始数据)
    → 4. 都没有 → 404
```

**替代方案**:
- 纯文件系统: 无版本管理，多人协作冲突
- PostgreSQL: 需要额外部署，SQL Server 已有

### D3: 乐观锁 — 版本号冲突检测

**选择**: `guide_graphs.version` 字段，保存时检查版本号

```
保存请求: { disease, graph_data, expected_version }
  → SELECT version FROM guide_graphs WHERE disease_name = ?
  → version != expected_version → 409 Conflict
  → version == expected_version → UPDATE, version += 1
```

**理由**: 多人协作最简单的冲突检测方式，避免静默覆盖。

### D4: 旧格式兼容 — 虚拟展开层包装

**选择**: 在数据加载时（后端）统一将 v2 格式转为 v3.0 格式

```python
def normalize_treatment(item: dict) -> dict:
    """v2 治疗项无展开层时，将自身包装为虚拟展开项"""
    if "展开项目" not in item or not item["展开项目"]:
        item["展开项目"] = [{
            "展开名称": item.get("治疗名称", ""),
            "医保核心编码": item.get("医保核心编码", ""),
            "医保核心名称": item.get("医保核心名称", ""),
            "匹配置信度": item.get("匹配评分", 0) or (item.get("语义相似度", 0) * 100),
            "matched": True,
            "项目类别": item.get("治疗类型", ""),
            "必要性": item.get("实施级别", "常规"),
            "展开理由": "原始匹配项（v2格式自动转换）",
        }]
    return item
```

**理由**: 在后端统一处理，前端和 Neo4j 都无需关心格式差异。

### D5: 联网搜索 — Tavily + 域名白名单

**选择**: Tavily `search_depth: advanced`，限定医学指南权威域名

```python
include_domains = [
    "nhc.gov.cn",        # 国家卫健委
    "cma.org.cn",        # 中华医学会
    "guideline.cn",      # 中国指南网
    "nccn.org",          # NCCN
    "who.int",           # WHO
]
```

**理由**: 专家只需要稳定的权威指南，不需要泛搜索。

### D6: 表结构设计

```sql
-- 用户表
CREATE TABLE users (
    id          INT IDENTITY PRIMARY KEY,
    username    NVARCHAR(50) UNIQUE NOT NULL,
    password_hash NVARCHAR(200) NOT NULL,
    display_name NVARCHAR(100),
    role        NVARCHAR(20) DEFAULT 'editor',  -- admin / editor
    created_at  DATETIME DEFAULT GETDATE(),
    is_active   BIT DEFAULT 1
);

-- 图谱主表 (SSOT)
CREATE TABLE guide_graphs (
    id              INT IDENTITY PRIMARY KEY,
    disease_name    NVARCHAR(100) UNIQUE NOT NULL,
    guide_name      NVARCHAR(200),
    graph_data      NVARCHAR(MAX) NOT NULL,       -- 完整 JSON
    source_pdf      NVARCHAR(500),
    pipeline_version NVARCHAR(20) DEFAULT 'v3.0',
    version         INT DEFAULT 1,
    updated_by      NVARCHAR(50),
    created_at      DATETIME DEFAULT GETDATE(),
    updated_at      DATETIME DEFAULT GETDATE()
);

-- 编辑历史表 (每病种最多保留3条)
CREATE TABLE guide_edit_history (
    id              INT IDENTITY PRIMARY KEY,
    disease_name    NVARCHAR(100) NOT NULL,
    graph_data      NVARCHAR(MAX) NOT NULL,
    version         INT NOT NULL,
    updated_by      NVARCHAR(50),
    created_at      DATETIME DEFAULT GETDATE()
);

-- 初始管理员
INSERT INTO users (username, password_hash, display_name, role)
VALUES ('admin', '<bcrypt_hash>', '管理员', 'admin');
```

## Risks / Trade-offs

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| SQL Server 不可用时无法保存 | 数据丢失 | 保存失败时前端提示，数据仍在内存；同时写本地 JSON 作为备份 |
| JWT token 泄露 | 未授权访问 | 内网环境风险低；token 24h 过期；不存敏感医疗数据 |
| 多人同时编辑同一指南 | 数据覆盖 | 乐观锁检测冲突，后保存者需刷新后重试 |
| NVARCHAR(MAX) 性能 | 大 JSON 查询慢 | 单条记录 <1MB，SQL Server 可承受；不做 JSON 内部查询 |
| Tavily 免费额度耗尽 | 搜索不可用 | 搜索非核心功能，降级为提示"额度已尽" |
| 旧指南重跑需要 M3-Plus API | Stage 1.5 可能失败 | M3-Plus 有 3 次重试机制；失败时保留 v2 结果 |

## Migration Plan

1. **建表**: 执行 DDL 脚本创建 3 张表 + 初始管理员
2. **后端部署**: 新增路由和服务，重启 FastAPI
3. **数据迁移**: 将现有 `web/data/*.json` 导入 `guide_graphs` 表
4. **前端更新**: 替换 `index.html`
5. **旧指南重跑**: 执行 `run_full_pipeline.py` 重跑骨质疏松症和胆囊炎
6. **验证**: 登录→查看首页→编辑→保存→刷新→确认持久化

**回滚**: 所有改动在代码层面，SQL Server 表可 DROP 重建。前端保留旧版 `index.html.bak`。
