## Why

GdParse 解析指南后输出的每个展开项目都有医保核心编码，而 Zadig 的 GCD（Greatest Common Divider）路径数据包含 4,595 个 DIP 组的标准消费项目清单（同一套医保编码体系）。目前两者之间没有桥接——无法得知某个指南推荐项在对应 DIP 标准路径中的使用频次。将 GCD 频次匹配集成到 GdParse pipeline，可以让临床编码人员直观看到"这个项目在 44 个甲状腺癌 DIP 组中有 37 个使用了（84.1%）"，辅助判断费用合理性。

## What Changes

- 将 Zadig GCD 数据（`icd10_to_dip.json` + `dip_index.json` + `routes/*.json` + `icd10_dict.xlsx`）拷贝到 `src/base_db/gcd/`
- 新增 `gcd_matcher.py` 模块：ICD-10 查表 → DIP 组加载 → code-to-code 精准匹配 → 频次计算
- Pipeline Stage 4 完成后自动调用 GCD 匹配，将频次数据写入 result JSON 的每个展开项目
- 前端节点 hover 时显示 tooltip：`37/44 (84.1%使用率)`
- 在 GdParse SQL Server 数据库新建 `gcd_guideline_map` 表，存储匹配结果，支持倒查
- ICD-10 查表支持三级 fallback：精确名称匹配 → 四位码 → 三位码 → Stage 4 编码溯源反查

## Capabilities

### New Capabilities
- `gcd-matching`: GCD 频次匹配核心逻辑（ICD 查表、DIP 组加载、code-to-code 匹配、频次计算）
- `gcd-tooltip`: 前端展开项目节点的 GCD 使用率 tooltip 展示
- `gcd-persistence`: SQL Server `gcd_guideline_map` 表的建表、写入、倒查

### Modified Capabilities
（无现有 spec 需要修改——GCD 匹配作为 Stage 4 之后的追加步骤，不改变现有 pipeline 阶段的行为）

## Impact

- **新增文件**: `src/tool/gcd_matcher.py`, `src/base_db/gcd/` 数据目录
- **修改文件**: `src/tool/run_full_pipeline.py`（Stage 4 后追加调用）, `src/web/index.html`（tooltip）
- **数据库**: GdParse SQL Server 新增 `gcd_guideline_map` 表
- **依赖**: 无新 Python 依赖（openpyxl 已有）
- **磁盘**: `src/base_db/gcd/` 约 330MB（routes 目录）
- **部署脚本**: `deploy_to_prod.py` 新增目录上传能力 + `--skip-gcd-data` / `--init-db` 参数
- **Git 仓库**: routes 数据进 git（JSON 压缩后 ~80MB 增量）
