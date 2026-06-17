## ADDED Requirements

### Requirement: 一键同步图谱到 Neo4j
系统 SHALL 提供"同步到 Neo4j"按钮，将当前图谱数据推送到 Neo4j 知识库。同步操作 SHALL 是幂等的（重复同步同一疾病不会产生重复数据）。

#### Scenario: 首次同步
- **WHEN** 用户点击"同步到 Neo4j"按钮，当前图谱为"甲状腺恶性肿瘤"
- **THEN** 后端将图谱数据写入 Neo4j，创建 Disease、Phase、Treatment、InsuranceItem 节点及其关系，前端显示同步成功和节点/边数量

#### Scenario: 重复同步（幂等）
- **WHEN** 用户对已同步过的"甲状腺恶性肿瘤"再次点击同步
- **THEN** 后端先删除该疾病的旧子图（DETACH DELETE），再全量写入新数据，最终结果与首次同步一致

#### Scenario: 同步失败
- **WHEN** Neo4j 服务不可用（网络断开或服务停止）
- **THEN** 前端显示同步失败提示和错误信息，图谱数据不受影响

### Requirement: Neo4j 图谱模式
系统 SHALL 使用以下节点和关系模式存储图谱数据：

- `(:Disease {name, classification, staging})` - 疾病节点
- `(:Phase {name})` - 治疗阶段（术前/术中/术后）
- `(:Treatment {name, type, level, purpose, evidence})` - 治疗项
- `(:InsuranceItem {code, name, category, confidence, necessity, matched})` - 展开项/医保编码
- `(:CatalogEntry {code, name, source})` - 目录条目（svc_all/med_all）
- `[:HAS_PHASE {order}]` - 疾病→阶段
- `[:HAS_TREATMENT]` - 阶段→治疗项
- `[:EXPANDS_TO]` - 治疗项→展开项
- `[:IN_CATALOG]` - 展开项→目录条目

#### Scenario: 验证节点结构
- **WHEN** 同步完成后查询 Neo4j
- **THEN** 每个 Disease 节点通过 HAS_PHASE 连接到 Phase 节点，Phase 通过 HAS_TREATMENT 连接到 Treatment，Treatment 通过 EXPANDS_TO 连接到 InsuranceItem

### Requirement: Neo4j 连接配置
系统 SHALL 从配置中读取 Neo4j 连接信息，默认配置为：
- URI: `bolt://192.168.31.62:7687`
- 用户名: `neo4j`
- 密码: `<部署时在 .env 设置 NEO4J_PASSWORD>`
- 数据库: `neo4j`

#### Scenario: 连接验证
- **WHEN** 后端启动时
- **THEN** 验证 Neo4j 连接可用，不可用时记录警告日志但不阻止启动
