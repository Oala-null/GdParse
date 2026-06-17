## Context

GdParse v3.6 pipeline 已能将临床指南解析为结构化展开项目，每项带医保核心编码（9-10位数字）。Zadig 项目有 4,595 个 DIP 临床路径（routes/*.json），每条路径的 items 使用同一套医保编码体系。探索阶段验证了甲状腺癌场景下 code-to-code 精准匹配率为 67.3%（35/52 编码命中），无需语义 fallback。

现有 pipeline 调用链：`run_pipeline()` → Stage 1.5 → 2 → 3 → 4 → 保存 JSON → 存库。SSE 路由 `pipeline.py` 在线程池中调用 `run_pipeline()`，拿到 result dict 后存入 `guide_graphs` 表。

GdParse SQL Server 数据库 `GdParse`（192.168.31.142:1433），已有 `users` / `guide_graphs` / `guide_edit_history` 三张表，通过 `db_service.py` 的 `get_engine()` 单例访问。

## Goals / Non-Goals

**Goals:**
- GCD 数据拷贝到 `src/base_db/gcd/`，作为 GdParse 自有数据
- 新增 `gcd_matcher.py` 单文件模块，实现 ICD 查表 + DIP 路径加载 + code-to-code 频次计算
- Stage 4 完成后自动调用，频次数据注入到 result JSON 每个展开项目的 `gcd_usage` 字段
- 前端 hover tooltip 显示 `37/44 (84.1%使用率)`
- `gcd_guideline_map` 表持久化匹配结果，支持四向倒查
- ICD-10 查表三级 fallback + Stage 4 编码溯源兜底

**Non-Goals:**
- 不做语义近似匹配（纯 code-to-code）
- 不修改 Stage 1-4 任何现有逻辑
- 不修改 Zadig 项目代码
- 不引入新 Python 依赖

## Decisions

### D1: GCD 数据存放 — `src/base_db/gcd/` 静态拷贝

拷贝三个文件到 `src/base_db/gcd/`：
- `icd10_to_dip.json`（214KB）
- `dip_index.json`（1.1MB）
- `routes/` 目录（4,595 个 JSON，~327MB）

加上 `icd10_dict.xlsx` 拷贝到 `src/base_db/`（已有 svc_all.xlsx 同级）。

**Why not 符号链接/路径引用**: Windows 符号链接需管理员权限，且跨项目引用脆弱。拷贝虽占空间但独立可控，GCD 数据本身变更频率极低。

### D2: 单文件模块 `src/tool/gcd_matcher.py`

不创建独立包或子目录。原因：
- 整个逻辑是纯查表 + 集合交集，估计 150-200 行
- 与 `term_expander.py`、`treatment_matcher.py` 同级，风格一致
- 对外暴露唯一入口函数 `enrich_gcd_usage(result_dict, disease_name) -> result_dict`

### D3: ICD-10 解析链 — 四级 fallback

```
Level 1: icd10_dict.xlsx 精确名称匹配 → 取三位码/四位码
Level 2: icd10_to_dip.json 四位码查表（如 C18.6 → 4个DIP组）
Level 3: icd10_to_dip.json 三位码查表（如 C73 → 44个DIP组，兜住 .X 格式）
Level 4: 从 result JSON 的「编码溯源」字段反查 ICD 编码（Stage 4 已产出）
```

验证数据：95.4%（2,358/2,471）DIP 键可通过 Level 2+3 直接命中。113 个 `.X` 格式键全部被 Level 3 三位码兜住。

### D4: 频次注入位置 — 展开项目的 `gcd_usage` 字段

在 result JSON 每个展开项目对象中注入：
```json
{
  "展开名称": "间接喉镜检查",
  "医保核心编码": "310403012",
  "gcd_usage": {
    "hit_count": 6,
    "total_groups": 44,
    "usage_rate": 0.136,
    "icd10": "C73",
    "source": "name_match"
  }
}
```

**Why 嵌入而非独立段落**: 前端 Cytoscape 节点创建时已遍历展开项目数组（L1273），嵌入字段可直接读取，无需额外 join。

### D5: Pipeline 注入点 — Stage 4 之后、保存之前

在 `run_full_pipeline.py` 的 L399（编码溯源完成）和 L401（保存结果）之间插入：
```python
# ========== Stage 4.5: GCD频次匹配 ==========
from tool.gcd_matcher import enrich_gcd_usage
result = enrich_gcd_usage(result, disease_name)
```

这是最小侵入点——不改变任何现有 Stage 的输入/输出契约。

### D6: SQL 表设计 — 粒度为「指南×展开项×DIP组」

```sql
CREATE TABLE gcd_guideline_map (
    id              INT IDENTITY PRIMARY KEY,
    guideline_name  NVARCHAR(200) NOT NULL,
    disease_name    NVARCHAR(200) NOT NULL,
    icd10_code      VARCHAR(20)   NOT NULL,
    gcd_id          VARCHAR(100)  NOT NULL,
    dip_code        VARCHAR(100),
    dip_name        NVARCHAR(300),
    item_code       VARCHAR(20)   NOT NULL,
    item_name       NVARCHAR(200),
    in_gcd          BIT           NOT NULL,
    source          VARCHAR(20)   DEFAULT 'code_match',
    created_at      DATETIME      DEFAULT GETDATE()
);
```

倒查索引：`item_code`、`gcd_id`、`icd10_code`、`guideline_name`。

**Why 每行一个 item×gcd 组合（而非聚合行）**: 细粒度存储支持任意维度倒查（"这个编码在哪些 DIP 组中？"），聚合在查询时计算即可。

### D7: 前端 tooltip — 纯 CSS + mouseover，无额外库

在 Cytoscape 的 `mouseover` 事件中创建浮动 div，显示：
```
37/44 (84.1%使用率)
```

不引入 popper.js/tippy.js——现有前端无任何第三方 tooltip 库，保持一致。

### D8: 部署策略 — 增量部署加目录上传能力

现有两套部署脚本：
- `deploy_remote.py`（全量初装）：tar.gz 方式，`cp -r src/` 自动包含 routes/，无需改动
- `deploy_to_prod.py`（增量热更）：逐文件 SFTP，需要扩展

增量部署改动：
1. `DEPLOY_FILES` 追加 `gcd_matcher.py` + 小数据文件（~2.5MB）
2. 新增 `DEPLOY_DIRS` 列表 + `_upload_dir()` 递归上传，用于 `base_db/gcd/routes/`
3. `--skip-gcd-data` 参数：日常代码部署跳过 327MB 数据
4. `--init-db` 参数：在远程执行 `init_gdparse_db.py`（确保新表存在）

**Why 不每次都传 routes/**: 静态数据极少变更，首次部署传一次即可。日常热更只传代码文件。

GCD 数据直接进 git（不加 .gitignore）。理由：静态公共标准数据、一次性提交后几乎不变、JSON 压缩后 ~80MB、消除手动同步步骤。

## Risks / Trade-offs

**[磁盘占用 ~330MB]** → GCD routes 数据量较大。可接受：数据不频繁更新，JSON 压缩后 git 仓库增量 ~80MB。

**[ICD 名称匹配歧义]** → "恶性肿瘤" 等通用词可能匹配到多个 ICD 码。→ 优先取精确匹配（`disease_name == 名称`），多结果时取三位码最短的。Level 4 fallback 从 Stage 4 编码溯源中提取 ICD，可避免名称歧义。

**[route 数据与 Zadig 不同步]** → 静态拷贝存在版本漂移风险。→ 可接受：GCD 路径数据来自医保局标准，变更频率极低（年度更新）。在 `src/base_db/gcd/` 放 `VERSION.txt` 记录拷贝日期。

**[SQL 写入失败不阻断 pipeline]** → DB 写入作为 best-effort，失败只 log warning，不影响 result JSON 输出。
