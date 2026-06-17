## ADDED Requirements

### Requirement: parsed_full.json 作为对外资源暴露
`pdf_result/{guide_name}/parsed_full.json` SHALL 从内部 Stage 0 中间产物升级为对外资源，通过 `/api/guide/{disease}/source_text` 端点可访问，但保留原本的内部使用（Stage 1 输入等）不变。

#### Scenario: 流水线产物可被 API 访问
- **WHEN** 运行完流水线后访问 GET /api/guide/{disease}/source_text
- **THEN** API 返回 parsed_full.json 中的 text_content + 元数据，文件本身位置和格式保持不变

#### Scenario: Stage 0 输出契约稳定
- **WHEN** PdfGuideParser 完成 PDF 解析
- **THEN** 系统继续按现有契约生成 parsed_full.json（含 file_path, file_name, total_pages, text_content, tables, toc, recommendations, metadata 字段），下游 Stage 1 用法不变

### Requirement: text.txt 作为 parsed_full.json 缺失时的兜底
当 `parsed_full.json` 不存在但 `text.txt` 存在时，系统 SHALL 用 text.txt 作为兜底返回给 source_text API。

#### Scenario: 老指南只有 text.txt
- **WHEN** 老指南目录只有 text.txt（v3.0 之前未生成 parsed_full.json）
- **THEN** API 从 text.txt 读取作为 text_content，返回 200，但 file_name/total_pages/has_tables 字段返回 null/false
