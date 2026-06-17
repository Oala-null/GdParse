## Why

现有知识图谱按指南章节组织（生活方式干预/药物治疗/注射类…），适合临床视角，但无法直接对应医保编码层级体系。医保审核、编码管理和费用分析场景下，需要按医保目录层级（二级目录→综合码→核心码）展开数据。在每个病种详情页新增"医保层级"Tab，提供按编码层级排列的扁平表视图，支持编辑和 CSV 导出。

## What Changes

- 病种详情页新增 Tab 切换机制（知识图谱 | 医保层级），现有图谱视图不变
- 医保层级 Tab 展示扁平表格，仅包含有医保码的展开项，按编码层级排序
- 同一核心码去重（多次出现只保留一行）
- 标签列（方案A）：0=核心（有码精确匹配）、1=推荐、2=可选
- 药品层级：二级目录→综合码→核心码（3层）；诊疗项目层数自然少一层，统一处理
- 新建 SQL Server 表持久化医保层级数据，支持编辑后回写
- 右上角 CSV 导出按钮，输出扁平表（上级列重复填充）
- 新增后端 API 端点支持医保层级数据的 CRUD 和 CSV 下载

## Capabilities

### New Capabilities
- `insurance-hierarchy-view`: 前端医保层级 Tab 视图 — Tab 切换、层级分组表格渲染、标签显示
- `insurance-hierarchy-data`: 后端数据层 — SQL Server 新表、从图谱数据提取有码项并按层级重组、CRUD API
- `insurance-csv-export`: CSV 导出 — 扁平表生成与下载端点

### Modified Capabilities
- `graph-persistence`: 图谱保存时需同步触发医保层级表的重建（从最新图谱数据提取有码项）

## Impact

- **前端**: `src/web/index.html` — 新增 Tab 切换 UI、层级表格渲染、CSV 下载按钮、编辑交互
- **后端路由**: `src/api/routers/` — 新增 insurance 路由（CRUD + CSV 下载）
- **后端服务**: `src/api/services/` — 新增 insurance_service.py（层级重组逻辑、SQL 读写）
- **数据库**: SQL Server 新建 `insurance_hierarchy` 表
- **依赖**: 新增 CSV 生成逻辑（Python 标准库 csv 模块，无额外依赖）
- **现有代码**: graph_service 保存流程需要在保存成功后触发医保层级表重建
