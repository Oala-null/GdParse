## MODIFIED Requirements

### Requirement: 搜索结果可下载
搜索结果中的指南 PDF SHALL 支持一键下载到系统，下载前用户可自定义文件名。

#### Scenario: 下载搜索结果
- **WHEN** 用户点击搜索结果旁的"下载"按钮
- **THEN** 系统调用 POST /api/download 下载 PDF 到 pdf_source/ 目录，使用用户自定义的文件名（或解码后的默认文件名），下载完成后刷新指南列表

#### Scenario: 下载面板显示文件名输入框
- **WHEN** 搜索结果渲染完成
- **THEN** 每条搜索结果卡片包含一个可编辑的文件名输入框，默认值为搜索结果标题的清洗版本
