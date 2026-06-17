## ADDED Requirements

### Requirement: 下载文件名 URL 解码
系统 SHALL 对从 URL 提取的文件名进行 URL 解码（`urllib.parse.unquote`），确保中文文件名正确保存。

#### Scenario: URL 编码的中文文件名
- **WHEN** 用户下载 URL 为 `https://example.com/%E7%94%B2%E7%8A%B6%E8%85%BA%E7%99%8C.pdf`
- **THEN** 保存的文件名为 `甲状腺癌.pdf`，而非 `%E7%94%B2%E7%8A%B6%E8%85%BA%E7%99%8C.pdf`

#### Scenario: 纯 ASCII 文件名不受影响
- **WHEN** 用户下载 URL 为 `https://example.com/guideline_2024.pdf`
- **THEN** 保存的文件名仍为 `guideline_2024.pdf`

### Requirement: 自定义文件名输入
下载面板 SHALL 提供文件名编辑输入框，用户可在下载前自定义文件名。

#### Scenario: 默认文件名由搜索结果标题生成
- **WHEN** 搜索结果返回标题为"甲状腺癌诊疗指南 (2024版)"
- **THEN** 文件名输入框默认值为"甲状腺癌诊疗指南_2024版"（清洗非法字符）

#### Scenario: 用户修改文件名后下载
- **WHEN** 用户将文件名修改为"甲状腺癌_NCCN_2024"并点击下载
- **THEN** PDF 保存为 `甲状腺癌_NCCN_2024.pdf`

#### Scenario: 用户不修改直接下载
- **WHEN** 用户不修改默认文件名直接点击下载
- **THEN** 使用默认文件名保存

### Requirement: 后端接受自定义文件名
`POST /api/download` SHALL 接受可选的 `custom_filename` 参数。

#### Scenario: 带自定义文件名的下载请求
- **WHEN** 请求 body 为 `{url: "...", custom_filename: "甲状腺癌_2024"}`
- **THEN** 保存为 `甲状腺癌_2024.pdf`（自动补 `.pdf` 后缀）

#### Scenario: 不带自定义文件名的下载请求
- **WHEN** 请求 body 为 `{url: "..."}`（无 custom_filename）
- **THEN** 从 URL 提取文件名并 URL 解码后使用

### Requirement: 文件名冲突处理
系统 SHALL 在文件名重复时自动添加数字后缀。

#### Scenario: 同名文件已存在
- **WHEN** 下载文件名为 `甲状腺癌.pdf` 但 `pdf_source/甲状腺癌.pdf` 已存在
- **THEN** 保存为 `甲状腺癌_1.pdf`

### Requirement: 文件名安全清洗
系统 SHALL 清洗文件名中的非法字符。

#### Scenario: 文件名含特殊字符
- **WHEN** 文件名包含 `/`、`\`、`:`、`*`、`?`、`"`、`<`、`>`、`|` 等字符
- **THEN** 这些字符被替换为 `_`
