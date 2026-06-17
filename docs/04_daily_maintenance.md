# 04 · 日常维护

| 项目 | 值 |
|---|---|
| 适用读者 | 已经能本地启动服务、读过 03 的同事 |
| 读完你能做到 | 高频任务全部独立完成，不用回头读源码 |
| 最后验证 | 2026-05-12（v3.9）|

---

## 任务 A：新增一本指南 PDF

1. **拿 PDF**：找原始文件或在工作站里点 "联网搜索" 让 Tavily 找一份
2. **上传**：浏览器 → 工作站 → "上传 PDF" → 选文件
   - 文件落到 `src/pdf_source/<文件名>.pdf`
3. **触发流水线**：选指南 → "运行流水线" → 看 SSE 进度
   - Stage 1.5/2 期间会显示 `[N/M]` 真实进度（v3.9 加的），不是只有计时器
   - 没事件时每 15s 心跳兜底
   - Stage 0 → 1 → 1.5 → 2 → 2.5 → 3 → 4 → 4.5 全跑完约 5 分钟–1 小时（取决于 PDF 大小、子项数、LLM 响应）
   - **v3.9**: 中途关页面/刷新页面也不要紧，后台流水线会跑完并自动入库（`save_graph` + `rebuild_insurance_hierarchy`）
4. **校对**：图谱出来后人工看每个治疗节点的编码匹配是否合理
   - 不准的节点：右键 → 重新匹配 / 手工编辑
   - **v3.9**: 图谱 tab 按 `Ctrl+F`（Mac `Cmd+F`）可搜末级节点（按名称/编码），`Enter` 跳下一条，`Esc` 清空
5. **保存**：点 "保存"
   - 触发 `POST /api/graph/save`，写 `guide_graphs` + `guide_edit_history`（带乐观锁）
   - v3.9: 医保层级走 `BackgroundTasks` 异步重建，保存响应立即返回
6. **医保层级**：切到"医保层级"tab
   - v3.9: 命中前端 `cachedInsRows` 缓存，**零延迟**；表格新增"置信度"列（绿/黄/红/灰 NULL）
   - label 列下拉框：0=必做 / 1=可做 / 2=不做（DB CHECK 约束）

---

## 任务 B：某条匹配不准，怎么排查

按下面顺序一层层往下扒：

| 层 | 看哪 | 看什么 |
|---|---|---|
| 1. 前端 | 节点的"匹配置信度"+"匹配来源" | 置信度 < 0.6 大概率不准；`match_source: comprehensive` 比 `core` 不准 |
| 2. 编码溯源面板 | "附近编码" 列表 | 正确编码是不是被 reranker 排到第二第三了？ |
| 3. 后端日志 | 本地 `logs/`（gunicorn 才有，dev 模式直接看终端） | 找该术语对应的 Stage 2 日志，看 reranker Top-5 |
| 4. Stage 2 候选 | 在 `treatment_matcher.py` 里加一条 `print` 看 BGE Top-50 | 是不是召回阶段就漏了？ |
| 5. Stage 1.5 候选 | `candidate_builder.py` 看 `CatalogLoader._candidates` | 候选构造逻辑漏了某分类？ |
| 6. Prompt | `src/skills/stage1_5_term_expansion.txt` | LLM 是被 prompt 误导了吗？ |

**典型剧本**：
- 召回有但精排排错 → 调 reranker 阈值或加权重
- 召回就没有 → 检查候选过滤（疾病过滤、临床科室）
- LLM 选了 `[未匹配:...]` → prompt 里"必须从候选选"的约束写得不够强

---

## 任务 C：改 prompt 后的验证闭环

1. 改 `src/skills/stage1_semantic_parse.txt`（举例）
2. **小步验证**（不必跑完整流水线）：
   ```bash
   uv run python src/tool/test_deepseek_stage1.py
   ```
   只跑 Stage 1，输入是固定指南，看输出 JSON 结构变化
3. **中步**：用 `run_full_pipeline.py` 跳过 Stage 1 重跑后续：
   ```bash
   uv run python src/tool/run_full_pipeline.py --guide 甲状腺癌 --disease 甲状腺恶性肿瘤
   ```
4. **完整闭环**：在工作站点该指南"重新跑流水线"，看图谱差异
5. **回归看精准度**：
   ```bash
   uv run python src/tool/run_thyroid_dashboard.py
   ```
   会跑全量测试 + 输出 dashboard，对比上一次结果

---

## 任务 D：用户管理

### D1. 新建用户（API 方式，需要 admin token）

```bash
TOKEN=$(curl -sX POST http://localhost:8889/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}' | python -c "import json,sys;print(json.load(sys.stdin)['access_token'])")

curl -X POST http://localhost:8889/api/auth/users \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"username":"zhangsan","password":"abc123","display_name":"张三","role":"editor"}'
```

`role` 可选：`admin`、`editor`。`editor` 不能建用户。

### D2. 改密码（直接改 SQL 最快）

```python
# 在本地：
from passlib.context import CryptContext
print(CryptContext(schemes=["bcrypt"]).hash("新密码"))
# 输出 $2b$12$...
```

然后：

```sql
UPDATE users SET password_hash = '$2b$12$...' WHERE username = 'zhangsan';
```

### D3. 禁用用户

```sql
UPDATE users SET is_active = 0 WHERE username = 'zhangsan';
```

---

## 任务 E：查日志

| 场景 | 路径 |
|---|---|
| 本地 dev (`uv run uvicorn …`) | 直接看终端 stdout |
| 本地 gunicorn 模拟生产 | `logs/access.log` + `logs/error.log` |
| 生产服务器 | `/opt/gdparse/logs/access.log` + `error.log` |
| 流水线 SSE 事件流 | 浏览器 DevTools → Network → 找 `pipeline/run` → EventStream |
| systemd 日志（生产） | `sudo journalctl -u gdparse -f`（实时） / `-n 200`（最近 200 行） |

---

## 任务 F：升级单个 Python 依赖

```bash
# 升一个包到指定版本
uv add 'fastapi>=0.110'

# 或者不改约束，只升锁定版本
uv lock --upgrade-package fastapi

# 然后让 venv 同步
uv sync
```

**升级后必做**：

```bash
uv run uvicorn api.main:app --reload --port 8889 --app-dir src
# 启动 → 登录 → 跑一次小流水线 → 没崩 = 安全
```

⚠️ **bcrypt 不要升**：pyproject.toml 钉死 `==4.0.1`，4.1+ 与 passlib 不兼容会让登录炸。

---

## 任务 G：手动重置某指南（删了重新跑）

工作站里有删除按钮，但如果想纯 SQL 清干净：

```sql
DELETE FROM gcd_guideline_map WHERE guideline_name = '甲状腺癌';
DELETE FROM guide_edit_history WHERE disease_name = '甲状腺恶性肿瘤';
DELETE FROM guide_graphs WHERE disease_name = '甲状腺恶性肿瘤';
```

然后删本地缓存：

```bash
rm -rf src/result/result_甲状腺恶性肿瘤.json
rm -rf src/pdf_result/甲状腺癌
```

下次再跑流水线就是从头开始。

---

## 任务 H：本地新增一个 router

1. 新建 `src/api/routers/<name>.py`：
   ```python
   from fastapi import APIRouter
   router = APIRouter(prefix="/api/<name>", tags=["<name>"])

   @router.get("/ping")
   def ping():
       return {"ok": True}
   ```
2. 在 `src/api/main.py` 加：
   ```python
   from api.routers import <name>
   app.include_router(<name>.router)
   ```
3. dev 模式下 `--reload` 自动生效，访问 http://localhost:8889/api/<name>/ping
