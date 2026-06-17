## ADDED Requirements

### Requirement: GET /api/guide/{disease}/source_text 端点
系统 SHALL 新增 `GET /api/guide/{disease}/source_text` 端点，返回该指南 PDF 提取的纯文本与元数据。

#### Scenario: 指南存在且 parsed_full.json 存在
- **WHEN** GET /api/guide/甲状腺恶性肿瘤/source_text
- **THEN** 系统通过 guide_graphs 表查到 guide_name="甲状腺癌"，读取 `pdf_result/甲状腺癌/parsed_full.json`，返回 200 + `{"text_content": "...", "file_name": "甲状腺癌.pdf", "total_pages": 65, "has_tables": true}`

#### Scenario: 指南存在但 parsed_full.json 缺失
- **WHEN** 指南只有老 text.txt（无 parsed_full.json）
- **THEN** 系统读 text.txt 兜底，返回 200 + `{"text_content": "...", "file_name": null, "total_pages": null, "has_tables": false}`

#### Scenario: 指南不存在
- **WHEN** GET /api/guide/{不存在的疾病}/source_text
- **THEN** 系统返回 404 + `{"detail": "指南不存在"}`

#### Scenario: PDF 提取目录为空
- **WHEN** guide_name 对应的 pdf_result 目录不存在或 parsed_full.json/text.txt 均缺失
- **THEN** 系统返回 404 + `{"detail": "原文未提取，请先运行流水线"}`

### Requirement: 前端"指南原文"Tab
详情页 SHALL 新增第四个 view-tab "指南原文"，与现有"树状视图"/"图谱"/"医保层级"并列。

#### Scenario: Tab 切换显示原文
- **WHEN** 用户点击"指南原文"Tab
- **THEN** 系统首次进入时调用 /api/guide/{disease}/source_text，渲染 text_content 到 `<pre id="source-text">`；后续切换走缓存（除非用户主动刷新）

#### Scenario: 加载中状态
- **WHEN** Tab 切换后 API 请求中
- **THEN** 显示"加载中..."占位

#### Scenario: 加载失败
- **WHEN** API 返回 404 或网络错误
- **THEN** 显示错误提示 "原文未提取，请先运行流水线" 或 "加载失败: {message}"

### Requirement: 指南原文全文搜索
"指南原文" Tab SHALL 提供独立的搜索输入框，输入关键词后高亮所有匹配项。

#### Scenario: 输入关键词触发搜索
- **WHEN** 用户在 `#sourceSearchInput` 输入"甲状腺"
- **THEN** text_content 中所有 "甲状腺" 出现位置被 `<mark>` 包裹高亮显示，匹配数显示在输入框旁边（如 "47 匹配"）

#### Scenario: 当前焦点高亮
- **WHEN** 匹配项存在
- **THEN** 第一个匹配项额外标记 `<mark class="active">`，自动 scrollIntoView 到视口中央

#### Scenario: Enter 跳下一个
- **WHEN** 用户在搜索框按 Enter
- **THEN** active 标记移到下一个匹配项并 scrollIntoView；到末尾后循环回第一个

#### Scenario: Shift+Enter 跳上一个
- **WHEN** 用户在搜索框按 Shift+Enter
- **THEN** active 标记移到上一个匹配项；到第一个时循环到末尾

#### Scenario: Esc 清除
- **WHEN** 用户在搜索框按 Esc
- **THEN** 清空输入，移除所有 `<mark>` 高亮，匹配数清零

#### Scenario: 大小写不敏感（仅英文）
- **WHEN** 搜索词包含英文字母
- **THEN** 匹配时 ignoreCase（对中文字符无影响）

### Requirement: Ctrl+F 快捷键拦截
"指南原文" Tab 处于可视状态时，系统 SHALL 拦截 Ctrl+F (Mac: Cmd+F) 快捷键，聚焦到 `#sourceSearchInput`。

#### Scenario: 在原文 Tab 按 Ctrl+F
- **WHEN** 当前 view=source，用户按 Ctrl+F (或 Cmd+F)
- **THEN** preventDefault 浏览器原生搜索，sourceSearchInput 自动 focus 并 select 现有内容

#### Scenario: 在其他 Tab 按 Ctrl+F 不拦截
- **WHEN** 当前 view ≠ source（如医保层级 Tab）
- **THEN** 不拦截 Ctrl+F，保留浏览器原生行为或现有 treeSearchInput 行为

### Requirement: 搜索结果数与导航
搜索框旁 SHALL 显示 "{当前}/{总数}" 形式的匹配计数，配上下箭头按钮做鼠标导航。

#### Scenario: 显示匹配进度
- **WHEN** 搜索 "甲状腺" 返回 47 个匹配，用户已跳到第 5 个
- **THEN** 显示 "5/47"

#### Scenario: 点击下一个按钮
- **WHEN** 用户点击 ▼ 按钮
- **THEN** 行为同 Enter 键

#### Scenario: 点击上一个按钮
- **WHEN** 用户点击 ▲ 按钮
- **THEN** 行为同 Shift+Enter 键

### Requirement: 搜索性能与边界
对于约 50k 字符级别的指南原文，搜索 SHALL 在 100ms 内完成首次高亮渲染。

#### Scenario: 大文本搜索性能
- **WHEN** text_content 约 30000 字符，搜索一个常见字"的"
- **THEN** 高亮完成耗时 < 100ms（基于现代浏览器主线程 DOM 操作）

#### Scenario: 空搜索词
- **WHEN** 搜索框输入空字符串
- **THEN** 清除所有高亮，匹配数显示 "0 匹配" 或隐藏

#### Scenario: 单字符搜索
- **WHEN** 搜索词长度 = 1（含 CJK 字符）
- **THEN** 正常执行不抛错，但前端可加 200ms debounce 避免每次按键全文重渲染
