## ADDED Requirements

### Requirement: 疾病→目录品类硬编码映射

系统 SHALL 维护一个 `DISEASE_CATALOG_MAP` 字典，以疾病名为键，以治疗项关键词正则→目录品类列表为值。初版 MUST 包含"甲状腺恶性肿瘤"的完整映射，覆盖以下治疗项类型：手术、淋巴结清扫、超声、CT/MRI、穿刺活检、冰冻病理、喉/声带评估、放射性碘治疗、检验、药品。

#### Scenario: 甲状腺恶性肿瘤映射覆盖度
- **WHEN** 疾病名为"甲状腺恶性肿瘤"，治疗项为"甲状腺切除术"
- **THEN** 返回的候选品类 MUST 包含 svc 二级目录"内分泌系统手术"和"麻醉"

#### Scenario: 关键词正则匹配
- **WHEN** 治疗项名称为"声带功能评估"
- **THEN** 匹配到关键词规则"喉|声带"，返回 svc 三级目录"咽喉部诊疗"

#### Scenario: 未知疾病回退
- **WHEN** 疾病名不在 DISEASE_CATALOG_MAP 中
- **THEN** 系统 SHALL 回退到返回空候选列表，使 Stage 1.5 以原有自由生成模式运行

### Requirement: 动态候选列表构建

系统 SHALL 提供 `build_candidates(disease_name, treatment_name, treatment_type)` 方法，返回一个排序去重的标准名称列表。

#### Scenario: 诊疗项目候选构建
- **WHEN** 输入 disease="甲状腺恶性肿瘤", treatment="甲状腺超声检查", type="诊疗项目"
- **THEN** 从 svc_all 中筛选"彩色多普勒超声检查"和"B超"二级目录下的全部核心名称，返回去重排序列表

#### Scenario: 药品类候选构建
- **WHEN** 输入 treatment_type="药品"
- **THEN** 从 med_all 中按映射关键词筛选，返回药品核心名称列表

#### Scenario: 候选列表格式
- **WHEN** 构建完成
- **THEN** 返回值 MUST 为 `List[str]`，每项为 svc_all/med_all 的清洗后核心名称原文

### Requirement: Prompt 候选注入

`term_expander.py` 的 `_build_prompt()` 方法 SHALL 接受可选参数 `candidates: List[str]`。当候选列表非空时，prompt MUST 包含候选列表文本块和"只从列表中选择"的约束指令。

#### Scenario: 有候选列表时的 prompt 结构
- **WHEN** candidates 包含 21 条名称
- **THEN** prompt MUST 包含"【候选项目列表】"段落，列出全部 21 条名称，且包含约束指令"你必须且只能从列表中选择项目名称"

#### Scenario: 无候选列表时的回退
- **WHEN** candidates 为空或 None
- **THEN** prompt SHALL 使用原有自由生成模式（向后兼容）

### Requirement: [未匹配] 逃生阀

Prompt MUST 告知模型：如果某个临床必要项目不在候选列表中，用格式 `[未匹配:项目描述]` 标记。下游处理 MUST 识别此标记。

#### Scenario: 模型输出未匹配标记
- **WHEN** M3-Plus 返回 `{"项目名称": "[未匹配:术中甲状旁腺自体荧光检测]"}`
- **THEN** `term_expander.py` 的解析逻辑 SHALL 保留此名称原样，不做过滤

#### Scenario: guide_processor 处理未匹配项
- **WHEN** 展开项目名称以 `[未匹配:` 开头
- **THEN** guide_processor SHALL 提取描述文本作为 Stage 2 的搜索查询，跳过候选锚定

### Requirement: Few-Shot 示例标准化

`stage1_5_term_expansion.txt` 中全部 4 个 Few-Shot 示例的输出 MUST 替换为 svc_all/med_all 中的真实标准名称。不得出现伞状术语。

#### Scenario: 示例4替换
- **WHEN** 示例4 输入为"实验室常规检查"
- **THEN** 输出中的"血常规"MUST 替换为具体项目如"血红蛋白测定"、"红细胞计数"等 svc_all 中存在的条目

#### Scenario: 示例1保留
- **WHEN** 示例1 输入为"甲状腺切除术"（已是具体手术名）
- **THEN** 输出中的项目名称 MUST 为 svc_all 中的标准名称（如"甲状腺全切术"而非"甲状腺全切除术"）
