## ADDED Requirements

### Requirement: 消除 G 盘硬编码路径

代码库中全部 `G:\指南解析\` 硬编码路径 SHALL 替换为基于 `src/` 目录的相对路径。路径计算 MUST 使用 `os.path.dirname(os.path.abspath(__file__))` 动态推导，不得硬编码任何驱动器盘符。

#### Scenario: treatment_matcher.py 目录路径
- **WHEN** TreatmentMatcher 初始化
- **THEN** svc_catalog_path 默认值 SHALL 为相对于 `src/` 的 `base_db/svc_all.xlsx`，而非 `G:\指南解析\src\base_db\svc_all.xlsx`

#### Scenario: treatment_matcher.py 缓存路径
- **WHEN** TreatmentMatcher 创建缓存目录
- **THEN** cache_dir 默认值 SHALL 为相对于 `src/` 的 `cache/`，而非 `G:\指南解析\src\cache`

#### Scenario: guide_processor.py 输入输出路径
- **WHEN** GuideProcessor 初始化
- **THEN** guide_source_dir 和 output_dir 默认值 SHALL 为相对于 `src/` 的 `pdf_result/` 和 `result/`

#### Scenario: 模型路径回退
- **WHEN** treatment_matcher.py 中 BGE 模型路径列表包含 `G:\指南解析\models\bge-small-zh`
- **THEN** SHALL 替换为 `D:\models\bge-small-zh`（保留本地模型路径）或使用 HuggingFace 自动下载

### Requirement: 受影响文件清单

以下文件 MUST 全部完成路径迁移：
- `src/tool/treatment_matcher.py`（3处）
- `src/tool/guide_processor.py`（2处）
- `src/tool/catalog_searcher.py`（2处）
- `src/tool/pdf_to_structured_json.py`（2处）
- `src/run_guide_processor.py`（4处）
- `src/knowledge_extractor.py`（2处）
- `src/dual_knowledge_system.py`（2处）

#### Scenario: 全量路径替换验证
- **WHEN** 在 src/ 目录下执行 grep 搜索 `G:\\指南解析` 或 `G:/指南解析`
- **THEN** MUST 返回零结果（文档文件 `docs/` 除外，文档中的路径可保留为历史参考）
