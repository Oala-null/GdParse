## ADDED Requirements

### Requirement: Stage 1 章节级路径类型字段
Stage 1 (DeepSeek V3) 解析指南时，系统 SHALL 为每个治疗章节强制输出 `路径类型` 字段，值 MUST ∈ {"手术操作", "非手术操作", "通用诊断"}，并 MUST 输出 `路径归属理由` 字段（1-2 句话）。

#### Scenario: 手术主导章节
- **WHEN** 指南章节标题含"手术"/"术前"/"术中"/"术后"/"围手术期"等强信号词
- **THEN** Stage 1 输出该章节 `路径类型="手术操作"`，`路径归属理由` 引用标题关键词

#### Scenario: 药物/放疗主导章节
- **WHEN** 指南章节标题含"药物治疗"/"靶向"/"化疗"/"放疗"/"放射性碘"等强信号词
- **THEN** Stage 1 输出该章节 `路径类型="非手术操作"`，`路径归属理由` 引用治疗手段性质

#### Scenario: 独立检查章节
- **WHEN** 指南章节标题仅含"检查"/"评估"/"诊断"/"监测"/"随访"且不指向具体治疗手段
- **THEN** Stage 1 输出该章节 `路径类型="通用诊断"`

#### Scenario: 检查章节明确归属某路径
- **WHEN** 指南章节标题明确为"术前评估"或"手术后随访"
- **THEN** Stage 1 应跟随手术路径标"手术操作"，而非"通用诊断"

### Requirement: Stage 1 治疗措施级路径类型覆盖
Stage 1 每个治疗措施 SHALL 支持可选 `路径类型覆盖` 字段。默认值 null（继承所在章节），仅当措施性质与章节主导路径明显不一致时，LLM 单独覆盖并填写 `路径覆盖理由`。

#### Scenario: 默认继承章节
- **WHEN** 治疗措施性质与章节路径类型一致
- **THEN** `路径类型覆盖=null` 且 `路径覆盖理由=""`

#### Scenario: 措施级显式覆盖
- **WHEN** 章节="综合治疗"(路径类型=手术操作)，内含"靶向药物辅助治疗"措施
- **THEN** 该措施 `路径类型覆盖="非手术操作"`，`路径覆盖理由` 说明与章节路径不一致的依据

### Requirement: 路径类型在 Stage 1.5/2/3/4 透传
后续流水线 Stage 1.5 (术语展开)、Stage 2 (BGE 匹配)、Stage 3 (整合)、Stage 4 (溯源) SHALL 透传章节级 `路径类型` 和措施级 `路径类型覆盖` 字段，不做任何修改或丢失。

#### Scenario: 展开项目继承路径类型
- **WHEN** Stage 1.5 把治疗措施展开为多个具体项目
- **THEN** 每个展开项目最终被 rebuild 时能查到生效路径 = 措施覆盖 ?? 章节路径

#### Scenario: 端到端字段保留
- **WHEN** Stage 4 完成输出 final_result 到 result/{guide}/result_{disease}.json
- **THEN** JSON 中每个治疗章节对象包含 `路径类型`、`路径归属理由`，治疗措施对象包含 `路径类型覆盖`、`路径覆盖理由`

### Requirement: mapping_icd9.csv 加载与索引
系统 SHALL 在 `src/base_db/mapping_icd9.csv` 提供 ICD-9-CM 手术操作码↔项目码映射表，运行时通过 lru_cache 加载为 `set[str]` 项目码索引。

#### Scenario: 首次加载建立索引
- **WHEN** rebuild_insurance_hierarchy 首次调用
- **THEN** 读取 csv，建立 `surgical_proc_codes: set[str]` 缓存，包含全部 ms_code 字段值（去重）

#### Scenario: 重复调用走缓存
- **WHEN** 同进程内多次触发 rebuild
- **THEN** csv 文件只被读取一次，后续调用复用 lru_cache 结果

#### Scenario: csv 文件缺失
- **WHEN** `src/base_db/mapping_icd9.csv` 不存在
- **THEN** 系统记录 logger.warning，索引返回空 set，rebuild 继续执行（所有 is_surgical_body=false），不抛异常

### Requirement: rebuild 时同核心码跨章节 OR 聚合
`rebuild_insurance_hierarchy` SHALL 在合并同核心码记录时按 OR 优先级聚合 path_type: 手术操作 > 非手术操作 > 通用诊断。

#### Scenario: 跨章节同码取最高优先级
- **WHEN** 核心码 X 在章节 A（手术操作）和章节 B（非手术操作）都出现
- **THEN** 最终入库 `path_type="手术操作"`，`path_type_source="aggregation"`

#### Scenario: 单章节出现
- **WHEN** 核心码 Y 只在一个章节出现
- **THEN** `path_type=该章节路径类型`，`path_type_source` ∈ {"chapter","override"}（按措施级是否覆盖）

#### Scenario: 全是通用诊断
- **WHEN** 核心码 Z 在多个"通用诊断"章节出现，无其他路径
- **THEN** `path_type="通用诊断"`，`path_type_source="chapter"` 或 `"aggregation"`

### Requirement: rebuild 时手术本体识别
`rebuild_insurance_hierarchy` SHALL 对每个核心码检查是否在 mapping_icd9 索引中，若 `path_type="手术操作"` 且命中索引，置 `is_surgical_body=true`，否则 `false`。

#### Scenario: 手术本体识别
- **WHEN** 核心码 "330300010"（甲状腺全切术）命中 mapping_icd9 且最终 path_type=手术操作
- **THEN** `is_surgical_body=true`

#### Scenario: 手术配套不打本体标记
- **WHEN** 核心码 "200100001"（全身麻醉）path_type=手术操作 但未命中 mapping_icd9
- **THEN** `is_surgical_body=false`

#### Scenario: 非手术路径不打本体标记
- **WHEN** 核心码 path_type=非手术操作 或 通用诊断
- **THEN** `is_surgical_body=false`（即使命中 mapping_icd9 也忽略 —— 业务语义上只在手术路径里讨论本体）

### Requirement: insurance_hierarchy 表新增字段
`insurance_hierarchy` 表 SHALL 包含 `path_type VARCHAR(20)`、`is_surgical_body BIT`、`path_type_source VARCHAR(20)` 三列。

#### Scenario: 全新部署建表
- **WHEN** 执行 init_gdparse_db.py
- **THEN** insurance_hierarchy CREATE TABLE DDL 包含新三列，新列允许 NULL

#### Scenario: 已存在表迁移
- **WHEN** 执行 scripts/migrate_add_path_type.py
- **THEN** 检测三列是否存在，缺哪列就 ALTER ADD 哪列，幂等可重复运行

### Requirement: GET /api/insurance/{disease} 返回路径字段
`/api/insurance/{disease}` 端点 SHALL 在返回的每行记录中包含 `path_type`、`is_surgical_body`、`path_type_source` 字段。

#### Scenario: API 响应字段完整
- **WHEN** GET /api/insurance/甲状腺恶性肿瘤
- **THEN** 返回 JSON 数组中每个对象包含 `path_type`、`is_surgical_body`(布尔)、`path_type_source` 三个字段

#### Scenario: CSV 导出包含路径列
- **WHEN** GET /api/insurance/{disease}/export
- **THEN** 导出的 CSV 表头含"路径类型"、"手术本体"、"路径来源"三列

### Requirement: 前端医保表展示路径类型与本体标记
前端 `insTableContainer` 渲染 SHALL 新增"路径类型"列（显示中文文本），手术本体在该列加 ★ 前缀标识。

#### Scenario: 普通项目显示路径类型
- **WHEN** 渲染一行 path_type=非手术操作, is_surgical_body=false
- **THEN** 路径类型单元格显示 "非手术操作"

#### Scenario: 手术本体加星标
- **WHEN** 渲染一行 path_type=手术操作, is_surgical_body=true
- **THEN** 路径类型单元格显示 "★ 手术操作"，★ 部分带高亮样式

#### Scenario: 手术配套不加星标
- **WHEN** 渲染一行 path_type=手术操作, is_surgical_body=false
- **THEN** 路径类型单元格显示 "手术操作"（无 ★）

### Requirement: 前端医保表按路径类型筛选
前端 SHALL 在医保表头新增"路径类型"筛选下拉，支持 {全部, 手术操作, 非手术操作, 通用诊断} 四个选项，仅作客户端过滤。

#### Scenario: 选择"手术操作"筛选
- **WHEN** 用户选择下拉=手术操作
- **THEN** 表格只显示 path_type=手术操作 的行，其他隐藏；记录数同步更新

#### Scenario: 选择"全部"重置
- **WHEN** 用户选择下拉=全部
- **THEN** 表格显示所有行
