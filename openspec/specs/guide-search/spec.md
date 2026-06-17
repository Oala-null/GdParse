## ADDED Requirements

### Requirement: Tavily 联网搜索指南
搜索 API SHALL 使用 Tavily 搜索引擎搜索临床指南 PDF，限定医学权威域名。

#### Scenario: 搜索返回结果
- **WHEN** 用户输入疾病名称（如"2型糖尿病"）并点击搜索
- **THEN** 系统调用 Tavily API（search_depth=advanced），返回最多 10 条结果，每条含标题、URL、摘要

#### Scenario: 搜索无结果
- **WHEN** Tavily 返回空结果
- **THEN** 前端显示"未找到相关指南，请尝试其他关键词"

#### Scenario: Tavily API 异常
- **WHEN** Tavily API 调用失败（网络错误、额度耗尽等）
- **THEN** 系统返回错误信息，前端显示"搜索服务暂不可用"

### Requirement: 搜索域名白名单
搜索 SHALL 优先返回权威医学来源的结果。

#### Scenario: 限定搜索域名
- **WHEN** 系统调用 Tavily API
- **THEN** 请求中包含 `include_domains` 参数，至少包含 nhc.gov.cn、cma.org.cn、guideline.cn

### Requirement: 搜索结果可下载
搜索结果中的指南 PDF SHALL 支持一键下载到系统。

#### Scenario: 下载搜索结果
- **WHEN** 用户点击搜索结果旁的"下载"按钮
- **THEN** 系统调用 POST /api/download 下载 PDF 到 pdf_source/ 目录，下载完成后刷新指南列表
