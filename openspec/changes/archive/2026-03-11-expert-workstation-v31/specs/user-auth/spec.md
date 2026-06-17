## ADDED Requirements

### Requirement: 用户登录
系统 SHALL 提供登录页面，用户输入用户名和密码后获取 JWT token。未登录用户访问任何页面 SHALL 重定向到登录页。

#### Scenario: 登录成功
- **WHEN** 用户输入正确的用户名和密码并提交
- **THEN** 系统返回 JWT token（有效期 24h），前端存储到 localStorage 并跳转到首页

#### Scenario: 登录失败
- **WHEN** 用户输入错误的用户名或密码
- **THEN** 系统返回 401，前端显示"用户名或密码错误"

#### Scenario: 未登录访问
- **WHEN** 用户未携带有效 token 访问 API 或页面
- **THEN** API 返回 401，前端重定向到登录页

### Requirement: 密码安全存储
系统 SHALL 使用 bcrypt 哈希存储密码，禁止明文存储。

#### Scenario: 创建用户时密码哈希
- **WHEN** 管理员创建新用户并设置密码
- **THEN** 系统使用 bcrypt 对密码进行哈希后存入 `users.password_hash`

### Requirement: 角色区分
系统 SHALL 支持两种角色：`admin`（管理员）和 `editor`（编辑者）。

#### Scenario: 管理员创建用户
- **WHEN** admin 角色用户调用 POST /api/auth/users 并提供用户名、密码、角色
- **THEN** 系统创建新用户并返回用户信息（不含密码）

#### Scenario: 编辑者无权管理用户
- **WHEN** editor 角色用户调用 POST /api/auth/users
- **THEN** 系统返回 403 Forbidden

### Requirement: 当前用户信息
系统 SHALL 提供获取当前登录用户信息的接口。

#### Scenario: 获取当前用户
- **WHEN** 已登录用户调用 GET /api/auth/me
- **THEN** 系统返回 `{username, display_name, role}`

### Requirement: 初始管理员账号
系统 SHALL 在建表脚本中创建默认管理员账号 `admin`。

#### Scenario: 首次部署
- **WHEN** 执行数据库初始化脚本
- **THEN** `users` 表中存在 username=`admin`、role=`admin` 的记录
