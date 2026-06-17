## 1. Stage 1 Prompt 改造

- [x] 1.1 重写 `src/skills/stage1_semantic_parse.txt` 的 JSON Schema：删除 `围手术期治疗方案` 和 `非手术治疗方案`，替换为 `治疗章节` 数组结构
- [x] 1.2 删除 `治疗方案总览` 中的 `是否涉及手术治疗` 和 `是否涉及非手术治疗` 字段
- [x] 1.3 添加章节命名引导语和多类型指南示例（外科/内科/混合）
- [x] 1.4 更新 `src/skills/stage1_5_term_expansion.txt` 的 `{treatment_phase}` 变量说明

## 2. 兼容层

- [x] 2.1 在 `src/api/services/compat_service.py` 的 `normalize_graph_data()` 中新增旧→新章节结构转换逻辑（检测 `围手术期治疗方案` key → 转换为 `治疗章节` 数组，跳过空章节）
- [x] 2.2 确保 v2→v3（展开层）和 v3→v4（章节）两层转换串联执行
- [x] 2.3 验证兼容层对 4 个已有外科指南数据的转换正确性（甲状腺癌、乳腺癌、急性胆道感染、脑血管病）（需启动服务验证）

## 3. 流水线遍历适配

- [x] 3.1 改造 `src/tool/run_full_pipeline.py`：`extract_treatment_items()` (L127) 从遍历固定 phase 改为遍历 `治疗章节` 数组
- [x] 3.2 改造 `src/tool/run_full_pipeline.py`：`integrate_results()` (L239) 适配新结构
- [x] 3.3 改造 `src/tool/run_full_pipeline.py`：编码溯源遍历 (L276) 适配新结构
- [x] 3.4 改造 `src/tool/run_full_pipeline.py`：GCD 相关遍历 (L433) 适配新结构
- [x] 3.5 改造 `src/tool/guide_processor.py`：所有 `for phase in [...]` 遍历 (~4处) 改为遍历 `治疗章节`
- [x] 3.6 更新 `src/tool/guide_processor.py` 的 `_mock_stage1_result()` 方法为新结构

## 4. 图谱服务适配

- [x] 4.1 改造 `src/api/services/graph_db_service.py` (L187) 节点计数逻辑为遍历 `治疗章节` 数组

## 5. 前端渲染适配

- [x] 5.1 改造 `src/web/index.html` (L1162-1189)：删除硬编码 phases 数组，改为动态遍历 `data["治疗章节"]` 生成 Cytoscape phase 节点
- [x] 5.2 改造 `src/web/index.html` (L1129-1140)：表格/列表视图的遍历逻辑同步适配

## 6. 数据清理

- [x] 6.1 删除 `src/result/原发性骨质疏松症诊疗指南（2022）/` 目录
- [x] 6.2 删除 SQL Server `guide_graphs` 表中骨质疏松症记录（需要连接数据库执行）

## 7. 本地验证

- [x] 7.1 启动本地 API 服务，验证 4 个已有外科指南通过兼容层正确加载（图谱渲染正常，节点计数正确）
- [ ] 7.2 用一个内科指南 PDF 跑完整流水线（Stage 0→1→1.5→2→4），验证自由章节生成正确（需要 DeepSeek API 在线）
- [x] 7.3 验证前端编辑保存后数据以新格式持久化（惰性迁移）
