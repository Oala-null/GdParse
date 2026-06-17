## ADDED Requirements

### Requirement: 已解析指南可点击跳转
导入面板中状态为"已解析"的指南列表项 SHALL 支持点击，点击后跳转到该指南的详情页。

#### Scenario: 点击已解析指南
- **WHEN** 用户在导入面板中点击状态为"已解析"的指南项
- **THEN** 前端导航到该指南的详情页（`location.hash = guideName`），加载并渲染图谱

#### Scenario: 首页卡片点击
- **WHEN** 用户在首页点击动态加载的指南卡片
- **THEN** 前端导航到该指南的详情页

### Requirement: 未解析指南触发流水线
导入面板中状态为"未解析"的指南列表项 SHALL 支持点击，点击后提示用户并触发解析流水线。

#### Scenario: 点击未解析指南
- **WHEN** 用户在导入面板中点击状态为"未解析"的指南项
- **THEN** 弹出确认对话框"该指南尚未解析，是否运行解析流水线？"

#### Scenario: 确认运行流水线
- **WHEN** 用户在确认对话框中点击"确定"
- **THEN** 系统调用 POST /api/pipeline/run（SSE），前端显示实时进度条，完成后自动跳转到详情页

#### Scenario: 取消运行
- **WHEN** 用户在确认对话框中点击"取消"
- **THEN** 关闭对话框，无操作

### Requirement: 导入面板与首页联动
上传或下载新 PDF 后 SHALL 自动刷新导入面板和首页的指南列表。

#### Scenario: 上传 PDF 后刷新
- **WHEN** 用户通过导入面板上传 PDF 成功
- **THEN** 导入面板自动刷新列表，新 PDF 显示为"未解析"状态
