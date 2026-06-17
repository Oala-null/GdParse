## ADDED Requirements

### Requirement: 右键菜单操作 SHALL 正确传递目标节点

右键菜单的添加、编辑、删除按钮点击后 MUST 将正确的 Cytoscape 节点对象传递给对应的操作函数，不得传入 null。

#### Scenario: 点击"添加子节点"按钮
- **WHEN** 用户右键单击节点打开菜单，点击"添加子节点"
- **THEN** `openAddModal` 接收到正确的父节点对象，弹出添加表单

#### Scenario: 点击"编辑节点"按钮
- **WHEN** 用户右键单击节点打开菜单，点击"编辑节点"
- **THEN** `openEditModal` 接收到正确的目标节点对象，弹出编辑表单并预填当前值

#### Scenario: 点击"删除节点"按钮
- **WHEN** 用户右键单击节点打开菜单，点击"删除节点"
- **THEN** `deleteNode` 接收到正确的目标节点对象，执行删除操作

### Requirement: document.click 监听器 SHALL 只注册一次

`closeCtxMenu` 的 document.click 监听器 MUST 在应用生命周期内只注册一次，不随 `buildCytoscapeGraph()` 调用次数累积。

#### Scenario: 多次路由切换后右键菜单仍正常工作
- **WHEN** 用户在首页和详情页之间切换 5 次后，右键单击节点并点击菜单项
- **THEN** 菜单操作正常执行，无重复的 closeCtxMenu 调用导致的竞态条件

#### Scenario: 多次筛选后右键菜单仍正常工作
- **WHEN** 用户在详情页连续切换筛选条件（全部/高/中/低）3 次后，右键单击节点
- **THEN** 菜单正常弹出，点击按钮后正确执行操作
