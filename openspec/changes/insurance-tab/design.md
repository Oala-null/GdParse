## Context

GdParse v3.8 的病种详情页当前仅有 Cytoscape 知识图谱视图，按指南章节组织节点。用户需要一个按医保编码层级（二级目录→综合码→核心码）展开的扁平表视图，用于医保审核和编码管理。

现有数据结构中，每个展开项已携带 `医保核心编码`、`医保综合编码`、`展开理由` 等字段。医保目录层级信息存在于 `svc_all.xlsx`（诊疗）和 `med_all.xlsx`（药品）中。

## Goals / Non-Goals

**Goals:**
- 在病种详情页新增"医保层级"Tab，与现有"知识图谱"Tab 并列
- 从图谱数据中提取有码展开项，按医保目录层级重组为扁平表
- 同核心码去重，标签列使用方案A（0=核心/1=推荐/2=可选）
- 新建 SQL Server 表 `insurance_hierarchy` 持久化，支持编辑回写
- 支持 CSV 导出（扁平表，上级列重复填充）

**Non-Goals:**
- 不修改现有知识图谱 Tab 的任何功能
- 不处理无码展开项（医保层级 Tab 仅展示有码项）
- 不做树形折叠 UI（纯扁平表格）
- 不做药品和诊疗的分离 Tab（统一在一个表格中，通过 `目录类型` 列区分）

## Decisions

### 1. 层级数据来源：运行时从 Excel 查表补全

**决策**：医保层级 Tab 的数据在"重建"时从图谱 JSON 提取有码展开项，然后查 `svc_all.xlsx` / `med_all.xlsx` 补全层级列（二级目录、综合码、综合名称等）。

**理由**：展开项已有核心码和综合码，但缺少二级目录等上级信息。CatalogLoader 单例已在内存中缓存完整 DataFrame，查表成本极低。不需要额外存储层级映射关系。

**备选方案**：在 Stage 4 就写入层级信息 → 需要修改流水线，侵入性大，排除。

### 2. 去重策略：同核心码取最高置信度行

**决策**：同一核心码出现多次时，保留置信度最高的那行。`原章节` 和 `原治疗措施` 取自该行。

**理由**：去重后仍需保留出处信息，取最高置信度行保证展示的是最佳匹配结果。

### 3. SQL 表设计：每行一个核心码 + 病种维度

**决策**：`insurance_hierarchy` 表按 `(disease_name, core_code)` 为联合主键，每行存储一个核心码的完整层级信息和标签。

**理由**：扁平表结构直接映射到 SQL 行，查询和导出都很简单。编辑操作只需 UPDATE 单行。

```
insurance_hierarchy (
    id              INT IDENTITY PRIMARY KEY,
    disease_name    NVARCHAR(200) NOT NULL,     -- 病种名
    catalog_type    NVARCHAR(10) NOT NULL,       -- '药品' / '诊疗'
    l1_code         NVARCHAR(20),                -- 一级目录代码（药品有，诊疗为空）
    l1_name         NVARCHAR(100),               -- 一级目录名称
    l2_code         NVARCHAR(20),                -- 二级目录代码
    l2_name         NVARCHAR(100),               -- 二级目录名称
    comprehensive_code  NVARCHAR(20),            -- 综合码
    comprehensive_name  NVARCHAR(200),           -- 综合名称
    core_code       NVARCHAR(20) NOT NULL,       -- 核心码
    core_name       NVARCHAR(200) NOT NULL,      -- 核心名称
    expand_reason   NVARCHAR(MAX),               -- 展开理由
    label           TINYINT DEFAULT 0,           -- 0=核心 1=推荐 2=可选
    source_chapter  NVARCHAR(200),               -- 原章节名
    source_treatment NVARCHAR(200),              -- 原治疗措施名
    updated_at      DATETIME DEFAULT GETDATE(),
    updated_by      NVARCHAR(50),

    CONSTRAINT uq_disease_core UNIQUE (disease_name, core_code)
)
```

### 4. 重建触发时机：图谱保存时 + 手动触发

**决策**：
- 自动：图谱保存成功后，异步触发 `rebuild_insurance_hierarchy(disease_name)`，从最新图谱数据提取有码项重建表数据
- 手动：医保层级 Tab 提供"刷新"按钮，可手动重建
- 重建为全量替换（DELETE + INSERT），保留用户修改的 `label` 字段需要 merge 逻辑

**理由**：保持医保层级数据与图谱数据一致。用户修改的 `label` 值通过 merge（对已存在的 core_code 保留 label）来避免丢失。

### 5. CSV 导出列定义

```
目录类型, L1代码, L1名称, L2代码, L2名称, 综合码, 综合名称, 核心码, 核心名称, 展开理由, 标签, 原章节, 原治疗措施
```

标签列值：0/1/2（对应核心/推荐/可选）。UTF-8 BOM 编码确保 Excel 正确打开中文。

### 6. 前端：纯 HTML 表格 + 内联编辑

**决策**：使用原生 HTML `<table>` 渲染扁平表，按 `目录类型 → L2 → 综合码` 分组排序。标签列可通过下拉选择编辑（0/1/2），编辑后自动保存到后端。

**理由**：保持与现有 index.html 单文件 SPA 的风格一致，不引入新的 UI 框架。表格天然适合扁平数据展示。

## Risks / Trade-offs

- **[重建覆盖用户编辑]** → 重建时用 merge 逻辑保留 `label` 值；其他字段（理由、层级信息）以图谱数据为准
- **[svc 层级扁平]** → 诊疗项目的二级目录代码和综合码经常相同，表格中 L1 列为空、L2 和综合码可能重复。接受此现实，不强行补层级
- **[大量核心码的表格渲染]** → 单个病种的有码展开项通常 < 200 行，原生表格足以处理
- **[CatalogLoader 内存占用]** → 已有单例缓存，不增加额外内存开销
