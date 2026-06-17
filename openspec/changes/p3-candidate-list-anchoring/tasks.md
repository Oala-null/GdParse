## 1. P0 路径迁移（阻塞性前置）

- [x] 1.1 替换 `src/tool/treatment_matcher.py` 中 3 处 `G:\指南解析\` 路径为相对路径（svc_catalog_path, med_catalog_path, cache_dir）
- [x] 1.2 替换 `src/tool/guide_processor.py` 中 2 处路径（guide_source_dir, output_dir）
- [x] 1.3 替换 `src/tool/catalog_searcher.py` 中 2 处路径（med_catalog_path, svc_catalog_path）
- [x] 1.4 替换 `src/tool/pdf_to_structured_json.py` 中 2 处路径（DEFAULT_OUTPUT_DIR, PDF_PATH）
- [x] 1.5 替换 `src/run_guide_processor.py` 中 4 处路径
- [x] 1.6 替换 `src/knowledge_extractor.py` 中 2 处路径
- [x] 1.7 替换 `src/dual_knowledge_system.py` 中 2 处路径
- [x] 1.8 替换 `src/tool/treatment_matcher.py` 中 BGE 模型路径 `G:\指南解析\models\bge-small-zh` → `D:\models\bge-small-zh`
- [x] 1.9 验证：grep `G:\\指南解析` src/ 返回零结果（docs/ 除外）

## 2. 目录数据清洗模块

- [x] 2.1 在 `src/tool/candidate_builder.py` 中实现 `CatalogLoader` 类：加载 svc_all + med_all，清洗 `\n` 和首尾空白，内存缓存
- [x] 2.2 验证清洗后条目数 = 原始条目数（svc 4631, med 9538）

## 3. 候选列表构建器

- [x] 3.1 在 `src/tool/candidate_builder.py` 中实现 `DISEASE_CATALOG_MAP` 硬编码映射（甲状腺恶性肿瘤）
- [x] 3.2 实现 `CandidateBuilder.build_candidates(disease_name, treatment_name, treatment_type) -> List[str]`，基于关键词正则匹配治疗项→品类，从清洗后目录中筛选
- [x] 3.3 实现未知疾病回退逻辑（返回空列表）
- [x] 3.4 单元验证：甲状腺切除术→包含"甲状腺全切术"，声带功能评估→包含"纤维喉镜检查"+"间接喉镜检查"

## 4. Prompt 改版

- [x] 4.1 修改 `src/skills/stage1_5_term_expansion.txt`：新增 `{candidate_list}` 占位符和"从列表中选择"约束指令
- [x] 4.2 替换示例1输出："甲状腺切除术"→"甲状腺全切术"（svc_all 标准名）
- [x] 4.3 替换示例2输出：确认"间接喉镜检查"和"纤维喉镜检查"在 svc_all 中存在（已确认），补充"纤维鼻咽镜检查"对齐
- [x] 4.4 替换示例4输出："血常规"→"血红蛋白测定"+"红细胞计数"等真实 svc_all 条目；"肝功能检查"→"丙氨酸氨基转移酶测定"+"血清白蛋白测定"等
- [x] 4.5 新增 `[未匹配:描述]` 逃生阀说明到 prompt 的输出要求段

## 5. term_expander.py 集成

- [x] 5.1 `_build_prompt()` 新增 `candidates: List[str] = None` 参数，非空时将候选列表格式化注入 prompt
- [x] 5.2 `expand_term()` 新增 `candidates` 参数透传
- [x] 5.3 `expand_batch()` 中调用 `CandidateBuilder.build_candidates()` 获取每项候选，传入 `expand_term()`
- [x] 5.4 `_parse_expansion_json()` 保留 `[未匹配:...]` 格式的项目名称不过滤

## 6. guide_processor.py 适配

- [x] 6.1 在 `execute_stage1_5_expansion()` 中初始化 CandidateBuilder，传入疾病名
- [x] 6.2 对 `[未匹配:...]` 项目，Stage 2 传入时提取描述文本作为搜索查询

## 7. 验证

- [x] 7.1 快速验证：用"声带功能评估"（16条候选）调用 M3-Plus 3次，精确字符串一致率 100%（全部命中或使用[未匹配]逃生阀）
- [x] 7.2 全量验证：运行 `test_term_expander.py` 稳定性测试 3 次，精确字符串一致率 95.6% (195/204) ≥ 93% ✅，列表外项目 0
- [x] 7.3 端到端验证：运行 `run_thyroid_dashboard.py` 完整流水线（Zadig venv），79项全部匹配成功，10项改进0项降级，高置信度58%
