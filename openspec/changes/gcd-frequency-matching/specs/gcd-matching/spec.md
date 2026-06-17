## ADDED Requirements

### Requirement: GCD 数据本地化
系统 SHALL 在 `src/base_db/gcd/` 目录下包含以下静态数据文件：
- `icd10_to_dip.json` — ICD-10 → GCD ID 列表映射
- `dip_index.json` — DIP 组元数据索引
- `routes/` — 4,595 个临床路径 JSON 文件
- `VERSION.txt` — 记录数据拷贝日期和来源

`icd10_dict.xlsx` SHALL 存放在 `src/base_db/`（与 svc_all.xlsx 同级）。

#### Scenario: 数据文件完整性
- **WHEN** 系统启动或 gcd_matcher 首次调用
- **THEN** `src/base_db/gcd/icd10_to_dip.json` 和 `src/base_db/gcd/dip_index.json` 文件存在且可被 JSON 解析

#### Scenario: route 文件按需加载
- **WHEN** 查询 GCD ID `c73_x_06_2x00` 的路径数据
- **THEN** 系统加载 `src/base_db/gcd/routes/c73_x_06_2x00.json` 并返回 stages 结构

### Requirement: ICD-10 四级 fallback 查表
`resolve_icd10(disease_name, result_dict)` SHALL 按以下顺序解析疾病名称到 ICD-10 编码：
1. Level 1: 在 `icd10_dict.xlsx` 中按疾病名称精确匹配，提取三位码和四位码
2. Level 2: 用四位码查 `icd10_to_dip.json`
3. Level 3: 用三位码查 `icd10_to_dip.json`（fallback，兜住 `.X` 格式）
4. Level 4: 从 result_dict 展开项目的「编码溯源」字段反查 ICD 编码

系统 SHALL 返回第一个命中的 ICD 码及其对应的 GCD ID 列表。

#### Scenario: 精确名称匹配
- **WHEN** disease_name 为 "甲状腺恶性肿瘤"
- **THEN** Level 1 匹配到 icd10_dict 的 `C73`（三位码），Level 3 返回 44 个 GCD ID

#### Scenario: 四位码优先
- **WHEN** disease_name 为 "降结肠恶性肿瘤"
- **THEN** Level 1 匹配到四位码 `C18.6`，Level 2 返回 4 个 GCD ID（比三位码 `C18` 的 55 个更精准）

#### Scenario: 名称无法匹配，fallback 到 Stage 4 编码溯源
- **WHEN** disease_name 在 icd10_dict 中无精确匹配
- **THEN** 系统从 result_dict 中提取所有展开项目的 `编码溯源.selected_icd_codes`，取出现频率最高的 ICD-10 三位码前缀，用于查 `icd10_to_dip.json`

#### Scenario: 所有级别均无匹配
- **WHEN** disease_name 和编码溯源均无法解析出有效 ICD-10
- **THEN** 系统记录 warning 日志，result_dict 中的展开项目不添加 `gcd_usage` 字段，pipeline 正常完成

### Requirement: code-to-code 精准频次计算
`enrich_gcd_usage(result_dict, disease_name)` SHALL 对 result_dict 中每个带有非空 `医保核心编码` 的展开项目：
1. 遍历所有关联 GCD route 文件
2. 检查该编码是否出现在 route 的 items[].code 中（精确字符串匹配）
3. 统计命中的 route 数量（hit_count）和总 route 数量（total_groups）
4. 将结果写入展开项目的 `gcd_usage` 字段

系统 SHALL NOT 使用语义相似度、编辑距离或任何模糊匹配。

#### Scenario: 编码在所有 DIP 组中存在
- **WHEN** 展开项目编码为 `250305007`（血清丙氨酸氨基转移酶测定），ICD 为 C73
- **THEN** `gcd_usage.hit_count` = 44, `gcd_usage.total_groups` = 44, `gcd_usage.usage_rate` = 1.0

#### Scenario: 编码在部分 DIP 组中存在
- **WHEN** 展开项目编码为 `330300011`（甲状腺癌根治术），ICD 为 C73
- **THEN** `gcd_usage.hit_count` > 0 且 < 44, `gcd_usage.usage_rate` 在 0-1 之间

#### Scenario: 编码在所有 DIP 组中不存在
- **WHEN** 展开项目编码为 `XL01EXS290`（塞普替尼胶囊），ICD 为 C73
- **THEN** `gcd_usage.hit_count` = 0, `gcd_usage.usage_rate` = 0.0

#### Scenario: 编码为空的展开项目
- **WHEN** 展开项目的 `医保核心编码` 为空字符串或缺失
- **THEN** 该项目不添加 `gcd_usage` 字段

### Requirement: Pipeline 自动集成
`run_pipeline()` SHALL 在 Stage 4（编码溯源）完成后、result JSON 保存前，自动调用 `enrich_gcd_usage(result, disease_name)`。

调用失败（任何异常）SHALL 仅记录 warning 日志，不阻断 pipeline 后续流程（保存 JSON、存库）。

#### Scenario: 正常执行
- **WHEN** pipeline 运行到 Stage 4 完成
- **THEN** 自动执行 GCD 频次匹配，result JSON 包含 `gcd_usage` 字段，控制台输出匹配统计

#### Scenario: GCD 数据缺失
- **WHEN** `src/base_db/gcd/icd10_to_dip.json` 不存在
- **THEN** 记录 warning "GCD数据缺失，跳过频次匹配"，result JSON 无 `gcd_usage` 字段，pipeline 正常完成

#### Scenario: GCD 匹配中途异常
- **WHEN** 某个 route 文件损坏导致 JSON 解析失败
- **THEN** 跳过该 route，继续处理其余 route，最终结果中 total_groups 为实际成功加载的数量
