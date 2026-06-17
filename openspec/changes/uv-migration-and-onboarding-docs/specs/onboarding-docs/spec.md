## ADDED Requirements

### Requirement: 文档目录结构
仓库 SHALL 在根目录存在 `docs/` 目录，包含六份核心文档，均为 Markdown 且版本化：

- `docs/01_onboarding_windows.md`
- `docs/01b_onboarding_mac.md`
- `docs/02_architecture_tour.md`
- `docs/03_ai_pipeline_explained.md`
- `docs/04_daily_maintenance.md`
- `docs/05_server_ops.md`
- `docs/06_sql_server_guide.md`

#### Scenario: 文档齐全
- **WHEN** 检查 `docs/` 目录
- **THEN** 上述 7 份文件（01 + 01b + 02-06）全部存在且非空

### Requirement: Windows 入职文档自包含可复现
`docs/01_onboarding_windows.md` SHALL 指引一位**从未接触过本项目且无 AI 开发经验**的 Windows 开发者完成从零到"在浏览器里登录专家工作站"的全流程，预期时间不超过 2 小时（不含模型下载等待）。

#### Scenario: 新同事独立走流程
- **WHEN** 新同事按文档顺序执行，每一步都照抄命令
- **THEN** 在不向 Shane 额外提问的情况下完成启动；任何需要向 Shane 索取的内容（`.env` 文件）在文档中明确标注"找 Shane 索取"

#### Scenario: 文档步骤可核对
- **WHEN** 文档描述某命令会产生输出
- **THEN** 同时说明"看到 X 表示成功 / 看到 Y 表示失败，去 `docs/04_daily_maintenance.md` 的故障排查一节"

### Requirement: Mac 入职文档独立成篇
`docs/01b_onboarding_mac.md` SHALL 为 ARM/Intel macOS 用户提供一次性入职指引，内容与 Windows 版对称但使用 zsh 和 brew 语法。

#### Scenario: Mac 同事能独立跑通
- **WHEN** 一位新 Mac 开发者按文档执行
- **THEN** 在不参考 Windows 文档的情况下完成启动

### Requirement: 架构导览建立全局视角
`docs/02_architecture_tour.md` SHALL 包含：(1) 目录树注释 (2) 从浏览器点击到数据库落盘的请求旅程 (3) 所有外部服务清单（DeepSeek / Baichuan / Tavily / SQL Server / Neo4j）(4) 本地开发端口与生产端口的区别（8889 vs 8000）。

#### Scenario: 回答"这个项目干什么"
- **WHEN** 任何人读完本文档
- **THEN** 能用一段话复述项目输入输出，并指出 Stage 0→4.5 每步的代码位置

### Requirement: AI 流水线文档面向零基础
`docs/03_ai_pipeline_explained.md` SHALL 以"给一位聪明但从未接触过 AI 开发的工程师"为受众，建立以下名词表并每个都给出**本项目里的具体例子**：

- LLM（本项目用 DeepSeek V3 和 Baichuan M3-Plus）
- Prompt（存在 `src/skills/*.txt`）
- Embedding / 向量相似度（BGE-small-zh）
- Reranker / 精排（bge-reranker-v2-m3）
- ICD-10 / ICD-9-CM / DIP / 医保编码 / GCD（领域名词）

并逐步骤说明 Stage 0 → Stage 4.5 每一步的输入、输出、报错去哪看。

#### Scenario: 零基础读者能理解为什么需要 reranker
- **WHEN** 读者读完 Embedding 和 Reranker 两节
- **THEN** 能用自己的话解释"为什么不能只用 Embedding，为什么要再加一步 Reranker"

#### Scenario: 读者能定位"改 prompt"的操作位置
- **WHEN** 读者想调整 Stage 1 的语义解析 prompt
- **THEN** 能立刻找到 `src/skills/stage1_semantic_parse.txt`，并知道修改后如何验证

### Requirement: 日常维护文档覆盖高频任务
`docs/04_daily_maintenance.md` SHALL 提供以下任务的 step-by-step 指引：

- 新增一本指南 PDF（上传 → 流水线 → 校对 → 保存）
- 某条匹配不准时的排查路径（从前端 → 日志 → Stage 2 候选列表 → prompt）
- 修改 prompt 后的验证闭环
- 新增 / 删除 / 改密 用户
- 查看日志（本地与服务器两种场景）
- 升级单个 Python 依赖

#### Scenario: 完成常见任务无需查源码
- **WHEN** 维护者要执行上述任一任务
- **THEN** 文档步骤足以完成，不需要回到源码阅读实现

### Requirement: 服务器运维文档
`docs/05_server_ops.md` SHALL 覆盖：(1) SSH 连接方式（用户 `admin2`，密码从本地 `.env` 读取，文档内绝不出现明文密码）(2) `systemctl gdparse {status|start|stop|restart}` 使用 (3) 日志路径（`/opt/gdparse/logs/{access,error}.log`）(4) `scripts/deploy_to_prod.py` 用法与常用参数 (5) 生产环境回滚策略。

#### Scenario: 文档不泄露密码
- **WHEN** 在文档中搜索 SSH 密码字面值
- **THEN** 字面值不存在；文档仅出现 "向 Shane 索取" 或 "参考本地 .env 的 `GDPARSE_SSH_PASSWORD`"

#### Scenario: 新手能重启服务
- **WHEN** 同事收到"服务挂了"告警
- **THEN** 按文档能完成 SSH 登录 → 查 systemctl 状态 → 看日志 → 重启 → 验证

### Requirement: SQL Server 数据管理文档
`docs/06_sql_server_guide.md` SHALL 覆盖：(1) 所有表的字段用途一览（`users` / `guide_graphs` / `guide_edit_history` / `catalog_svc` / `catalog_med` / `gcd_guideline_map`）(2) 用跨平台工具（Azure Data Studio 或 DBeaver）连接数据库的步骤 (3) 常见查询 cookbook（列出指南、按疾病筛选、统计编辑历史、清理某指南的所有数据）(4) 编码目录导入（`scripts/import_catalog_to_sql.py`）(5) 数据库连接信息从 `.env` 读，文档内占位。

#### Scenario: 同事能连上数据库看指南列表
- **WHEN** 同事按文档在 Azure Data Studio 中配置连接
- **THEN** 能执行 `SELECT TOP 10 disease, version FROM guide_graphs ORDER BY updated_at DESC` 并看到数据

#### Scenario: 文档给出清理某指南的完整 SQL
- **WHEN** 运维者需要删除某本错误上传的指南
- **THEN** 文档提供完整 SQL 片段（含 `guide_graphs` + `guide_edit_history` + `gcd_guideline_map` 的级联删除）

### Requirement: 敏感信息占位统一
所有入库文档 SHALL 使用统一占位模式引用敏感信息：
- SSH 密码：`<本地 .env 的 GDPARSE_SSH_PASSWORD，向 Shane 索取>`
- API key：`<本地 .env 的 DEEPSEEK_API_KEY，与 zadig_agent 同一份>`

#### Scenario: 文档扫描无明文敏感信息
- **WHEN** 对 `docs/` 目录执行正则扫描（匹配 `sk-*`、`Yc!`、常见 API key 前缀）
- **THEN** 扫描结果为空

### Requirement: 所有文档标注最后验证日期
每份 `docs/*.md` 顶部 SHALL 包含元信息块，记录"最后一次由人按文档步骤走通的日期"。

#### Scenario: 读者判断文档新鲜度
- **WHEN** 读者打开任意一份文档
- **THEN** 文档顶部能看到如 `最后验证: 2026-04-19 (Shane, Mac ARM)` 的元信息
