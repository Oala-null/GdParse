## ADDED Requirements

### Requirement: v2 JSON 自动转换为 v3.0 格式
加载指南数据时，系统 SHALL 自动检测 v2 格式并转换为 v3.0 格式，确保前端统一渲染。

#### Scenario: v2 治疗项无展开层
- **WHEN** 加载的 JSON 中某治疗项没有"展开项目"字段或为空数组
- **THEN** 系统自动将该治疗项的编码信息包装为一个虚拟展开项，填入"展开项目"数组

#### Scenario: 虚拟展开项字段映射
- **WHEN** 系统创建虚拟展开项
- **THEN** 字段映射为：展开名称←治疗名称，医保核心编码←医保核心编码，匹配置信度←匹配评分或语义相似度×100，matched←True，展开理由←"原始匹配项（v2格式自动转换）"

#### Scenario: v3.0 格式不受影响
- **WHEN** 加载的 JSON 中治疗项已有非空"展开项目"数组
- **THEN** 系统不做任何转换，原样返回

### Requirement: Neo4j 兼容旧格式同步
Neo4j 同步 SHALL 支持 v2 格式的 JSON，无展开层时直接从治疗项创建 InsuranceItem 节点。

#### Scenario: v2 格式同步到 Neo4j
- **WHEN** 同步的 JSON 中治疗项无"展开项目"字段
- **THEN** 系统从治疗项自身提取编码信息，创建 Treatment → InsuranceItem 关系（跳过 EXPANDS_TO 层）

#### Scenario: v3.0 格式正常同步
- **WHEN** 同步的 JSON 中治疗项有"展开项目"
- **THEN** 按现有逻辑创建 Treatment → EXPANDS_TO → InsuranceItem → IN_CATALOG → CatalogEntry

### Requirement: 旧指南 v3.0 重跑
骨质疏松症和急性胆囊炎 SHALL 使用 v3.0 流水线重新处理，复用现有 Stage 1 结果。

#### Scenario: 重跑骨质疏松症
- **WHEN** 执行 `run_full_pipeline.py --guide "原发性骨质疏松症诊疗指南（2022）" --disease "骨质疏松症"`
- **THEN** 从 Stage 1.5 开始运行（复用 stage1_semantic_parse_record.json），输出包含展开项目、匹配置信度、编码溯源的 v3.0 格式 JSON

#### Scenario: 重跑急性胆囊炎
- **WHEN** 执行 `run_full_pipeline.py --guide "急性胆道系统感染的诊断和治疗指南（2021版）" --disease "急性胆囊炎"`
- **THEN** 同上，输出 v3.0 格式 JSON
