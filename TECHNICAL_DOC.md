# GdParse v3.9 技术架构文档

## 1. 系统总览

GdParse 是一个医学临床指南智能解析系统，核心目标是将 PDF 格式的临床诊疗指南自动解析为结构化 JSON，并将指南中的治疗术语精确匹配到中国医保目录编码。

### 1.1 核心问题

指南术语（如"声带功能评估"）与医保目录术语（如"间接喉镜检查"）之间存在**概念层级鸿沟**。v1.x 版本的 BGE-small-zh 向量召回 + 硬编码规则评分无法跨越这种映射关系，导致跨病种匹配准确率仅约 20%。

### 1.2 版本演进

**v2.0 → v2.1**: 在 Stage 1（语义解析）和 Stage 2（编码匹配）之间插入 **Stage 1.5: M3-Plus 术语展开层**，利用 Baichuan M3-Plus 的医学知识将指南术语展开为具体可收费项目；同时引入 **Cross-Encoder Reranker** 精排和**动态权重矩阵**替代硬编码规则评分。v2.1 引入**候选列表锚定**，精确命中率从 18% 提升至 95.6%。

**v2.1 → v2.2**: 新增 **Stage 4 编码溯源预处理**（对每个匹配编码提取同前缀附近编码），**全流水线重跑脚本** `run_full_pipeline.py`（复用 Stage 1 结果，Stage 1.5→2→3→4 一键重跑），以及**前端 Mermaid.js SPA 可视化**（树状图 + 置信度着色 + 编码溯源面板 + 缩放平移），产出可部署的 `dist/` 静态包。

**v3.0 → v3.7**: FastAPI 后端 + Cytoscape.js + JWT + SQL Server + 乐观锁 + Stage 0 PDF 提取 + OCR 降级 + 心跳 + ICD 三层展开 + GCD 频次匹配（详见 README "版本历史"）。

**v3.7 → v3.8**: 开发流程切换到 uv（pyproject.toml / uv.lock），运行时无变化。

**v3.8 → v3.9**: SSE 流水线**健壮性大改**：原本入库逻辑（`save_graph` + `rebuild_insurance_hierarchy`）写在 SSE async generator 末尾，客户端中途断开会让生成器被 starlette 中止 → 流水线孤儿（线程仍在跑但不入库）。修复方案是把入库逻辑下沉到 `_run_pipeline(persist_to_db=True)` 内部，**线程跑完自己 commit**，SSE 只负责推进度事件。Stage 1.5/2/3/4/4.5/save/insurance 改用真实进度回调（`current/total/message`） + 1s 队列 drain + 15s 心跳兜底，前端进度条插值显示 `[N/M]`。`rebuild_insurance_hierarchy` 重构 `_hierarchy_index()` lru_cache + 批量 `executemany`，DB 写入耗时从秒级降到 50ms 量级。schema 加 `match_confidence DECIMAL(5,2)` 持久化匹配置信度，`CHECK (label IN (0,1,2))` 显式三态枚举（0=必做/1=可做/2=不做）。新端点 `/api/graph/load_full` 一次返回图谱 + 医保层级。前端加 Ctrl+F 末级节点搜索 + 医保表置信度列。systemd `--timeout 7200 --graceful-timeout 7200` 与流水线 >1 小时的实际工作量对齐。

---

## 2. 四阶段流水线

```
┌──────────────────────────────────────────────────────────────────┐
│ Stage 1: 语义解析 (Kimi moonshot-v1-128k)                        │
│                                                                    │
│   输入: PDF 指南原文 (text.txt)                                   │
│   处理: 128k 上下文 LLM 提取结构化治疗信息                       │
│   输出: 语义级 JSON (疾病信息 + 围手术期方案 + 非手术方案)        │
│   提示词: src/skills/stage1_semantic_parse.txt                    │
│                                                                    │
│   关键参数:                                                        │
│   - model: moonshot-v1-128k                                       │
│   - temperature: 0.0                                              │
│   - max_tokens: 4000                                              │
│   - SSL: disabled (verify=False)                                  │
└──────────────────────────────────────────────────────────────────┘
                                ↓
┌──────────────────────────────────────────────────────────────────┐
│ Stage 1.5: 术语展开 (Baichuan M3-Plus)              [v2.1 升级]   │
│                                                                    │
│   输入: Stage 1 提取的治疗项目列表                                │
│   处理:                                                            │
│     1. CandidateBuilder 按疾病+治疗项筛选候选列表                 │
│     2. 候选列表注入 Prompt，约束 M3-Plus 从列表中选择             │
│     3. 精确字符串命中率 95.6%（v2.0 仅 18%）                      │
│   输出: 展开后的项目列表 (一对多)                                 │
│   提示词: src/skills/stage1_5_term_expansion.txt                  │
│                                                                    │
│   关键参数:                                                        │
│   - model: Baichuan-M3-Plus                                       │
│   - temperature: 0.05 (极低，保证稳定性)                          │
│   - top_p: 0.7                                                    │
│   - web_search: 不开启                                            │
│   - max_tokens: 2048                                              │
│                                                                    │
│   候选锚定机制 (v2.1):                                            │
│   - CandidateBuilder.build_candidates() 动态筛选候选              │
│   - DISEASE_CATALOG_MAP 硬编码疾病→品类映射                       │
│   - [未匹配:描述] 逃生阀 → Stage 2 BGE+Reranker 兜底             │
│                                                                    │
│   展开规则 (4类 few-shot):                                        │
│   - 手术类: 保留原名 (已是具体收费项)                             │
│   - 检查类: 展开为具体检查操作名称                                │
│   - 药品类: 展开为药品通用名                                      │
│   - 支持/聚合类: 展开为多个具体项目                               │
│                                                                    │
│   容错策略:                                                        │
│   1. 直接 JSON 解析                                               │
│   2. 代码块提取 (```json ... ```)                                 │
│   3. 括号定位 ([ ] 或 { })                                        │
│   4. 修复常见格式问题后重试                                       │
│   5. 失败时保留原始术语                                           │
└──────────────────────────────────────────────────────────────────┘
                                ↓
┌──────────────────────────────────────────────────────────────────┐
│ Stage 2: 智能匹配 (BGE + Reranker + 动态权重)            [升级]   │
│                                                                    │
│   输入: 展开后的子项列表 (每个子项独立走匹配)                     │
│                                                                    │
│   Step 1: 宽泛描述检测                                            │
│     "实验室常规检查" → 提取具体项目 ["血常规", "肝功能", ...]     │
│                                                                    │
│   Step 2: 名称结构化                                              │
│     抽取: 主术式 / 部位 / 范围 / 入路 / 医学类别                  │
│                                                                    │
│   Step 3: 向量召回 Top50                                  [扩大]   │
│     BGE-small-zh 编码 → FAISS IndexFlatIP 内积搜索                │
│     召回数: 20 → 50                                               │
│                                                                    │
│   Step 4: Cross-Encoder Reranker 精排                     [NEW]   │
│     bge-reranker-v2-m3 对 (query, candidate) pair 计算相关性      │
│     logit 分数 → Sigmoid 激活 → [0, 1] 概率值                    │
│                                                                    │
│   Step 5: 动态权重评分                                    [NEW]   │
│     根据项目类型选择不同权重矩阵:                                 │
│     total = 100 × (w_sem × reranker + w_dept × dept_match         │
│                    + w_body × body_match + w_action × action_match)│
│                                                                    │
│   Step 6: 决策输出                                                │
│     选最高分，前两名分差<5 标记为模糊                             │
│                                                                    │
│   输出: MatchResult (编码 + 名称 + 评分 + 明细 + Top50候选)       │
└──────────────────────────────────────────────────────────────────┘
                                ↓
┌──────────────────────────────────────────────────────────────────┐
│ Stage 3: 结果整合 (一对多输出)                            [升级]   │
│                                                                    │
│   输入: Stage 1 语义JSON + Stage 2 匹配结果                       │
│   处理: 将展开子项的匹配结果回填到对应的原始治疗项中              │
│   输出: 最终 result JSON                                          │
│                                                                    │
│   输出结构变更 (BREAKING):                                        │
│   - 新增: 展开项目[] 数组 (每个元素独立携带编码)                  │
│   - 保留: 旧字段 (医保核心编码/名称) 取第一个展开项的结果         │
│   - 新增: 匹配统计 (原始项目数 / 展开后项目数 / 匹配率)          │
└──────────────────────────────────────────────────────────────────┘
                                ↓
┌──────────────────────────────────────────────────────────────────┐
│ Stage 4: 编码溯源预处理                              [v2.2 新增]   │
│                                                                    │
│   输入: Stage 3 输出的 result JSON                                │
│   处理:                                                            │
│     1. 遍历所有展开子项的 医保核心编码                            │
│     2. 判断编码类型: 纯数字→svc_all, 其他→med_all                 │
│     3. 取编码前缀 (svc 前6位, med 前5位)                          │
│     4. 从目录中筛选同前缀编码，标记当前匹配项                    │
│   输出: 每个展开子项新增 编码溯源 字段                            │
│                                                                    │
│   数据结构:                                                        │
│   编码溯源: {目录来源, 编码前缀, 附近编码: [{编码, 名称, ?当前匹配}]}│
└──────────────────────────────────────────────────────────────────┘
```

---

## 3. 核心模块详解

### 3.1 TermExpander (`src/tool/term_expander.py`)

术语展开器，负责调用 Baichuan M3-Plus API 将指南术语展开为医保项目。

**数据结构:**

```python
@dataclass
class ExpandedItem:
    项目名称: str      # 展开后的具体项目名
    项目类别: str      # 诊疗项目 / 药品
    临床科室: str      # 耳鼻喉科 / 检验科 等
    必要性: str        # 核心 / 常规 / 可选
    展开理由: str

@dataclass
class TermExpansionResult:
    原始名称: str
    治疗类型: str
    展开项目: List[ExpandedItem]
    展开成功: bool
    错误信息: str
    api_耗时ms: float
```

**API 调用:**
- 使用 `urllib.request` 直接调用（避免额外依赖）
- API Key 加载顺序: 环境变量 `BAICHUAN_API_KEY` → `Zadig/configs/baichuanapi`
- 超时: 60秒

**JSON 解析容错 (`_parse_expansion_json`):**
1. 直接 `json.loads(raw_text)`
2. 正则提取 ` ```json ... ``` ` 代码块
3. 定位 `[...]` 或 `{...}` 括号范围
4. 修复 trailing commas、单引号等常见问题后重试
5. 所有策略失败时抛出 `ValueError`

**失败兜底:** 展开失败时保留原始术语作为唯一展开项。

### 3.2 TreatmentMatcher (`src/tool/treatment_matcher.py`)

智能匹配器，实现"语义召回 + Cross-Encoder精排 + 动态权重"的三层决策。

**初始化流程:**
1. `_load_catalogs()`: 加载 svc_all.xlsx / med_all.xlsx，展开核心+综合名称
2. `_init_embeddings()`: 加载 BGE-small-zh，构建/加载 FAISS 索引
3. `_init_reranker()`: 加载 bge-reranker-v2-m3 (FlagReranker)

**名称结构化 (`_structure_treatment_name`):**
```
"腹腔镜下甲状腺全切除术"
→ StructuredName(
    main_action="切除",
    body_part="甲状腺",
    scope="全",
    approach="腹腔镜",
    medical_category="普外科"
  )
```

**Reranker 精排 (`_rerank`):**
```python
pairs = [[query, candidate_name], ...]
logit_scores = reranker.compute_score(pairs, normalize=False)
sigmoid_scores = [1/(1+exp(-s)) for s in logit_scores]  # → [0, 1]
```

**动态权重矩阵:**

| 项目类型 | 语义(Reranker) | 科室匹配 | 部位匹配 | 术式匹配 |
|---------|---------------|---------|---------|---------|
| 手术类   | 40%           | 15%     | 25%     | 20%     |
| 检查类   | 50%           | 30%     | 15%     | 5%      |
| 药品类   | 70%           | 20%     | 10%     | 0%      |
| 支持类   | 60%           | 25%     | 15%     | 0%      |

项目类型由 `_classify_item_type()` 自动判断，优先使用展开模块的元数据（`item_category` / `department`）。

**无 Reranker 降级:**
如果 FlagEmbedding 未安装或模型加载失败，自动回退到传统的规则加权评分（与 v1.x 行为一致）。

### 3.3 GuideProcessor (`src/tool/guide_processor.py`)

流水线控制器，串联四个阶段。

**关键方法:**

| 方法 | 阶段 | 说明 |
|------|------|------|
| `stage1_semantic_parse_prompt()` | 1 | 生成 Kimi 提示词 |
| `execute_stage1_5_expansion()` | 1.5 | 调用 TermExpander 批量展开 |
| `execute_stage2_matching()` | 2 | 调用 TreatmentMatcher 逐项匹配 |
| `integrate_matching_results()` | 3 | 整合为一对多输出 |
| `process_guide()` | 全部 | 串联四阶段完整流程 |

**Stage 1.5 → Stage 2 数据流:**
```
Stage 1 输出: [{"治疗名称": "声带功能评估", ...}]
                ↓ CandidateBuilder.build_candidates("甲状腺恶性肿瘤", "声带功能评估")
候选列表: ["间接喉镜检查", "纤维喉镜检查", "纤维鼻咽镜检查", ...]  (16条)
                ↓ execute_stage1_5_expansion() — 候选列表注入 Prompt
展开后: [
  {"治疗名称": "间接喉镜检查", "原始治疗名称": "声带功能评估",
   "展开项目类别": "诊疗项目", "展开临床科室": "耳鼻喉科", ...},
  {"治疗名称": "纤维喉镜检查", "原始治疗名称": "声带功能评估", ...},
]
                ↓ execute_stage2_matching()
匹配结果: {"间接喉镜检查": MatchResult(...), "纤维喉镜检查": MatchResult(...)}
                ↓ integrate_matching_results()
最终输出: {"治疗名称": "声带功能评估", "展开项目": [{...}, {...}]}
```

### 3.4 CandidateBuilder (`src/tool/candidate_builder.py`) [v2.1 新增]

候选列表构建器，按疾病和治疗项动态筛选医保目录候选，注入 Stage 1.5 Prompt 约束 M3-Plus 输出。

**CatalogLoader（单例）:**
- 加载 svc_all.xlsx（4631条）+ med_all.xlsx（9538条）
- 清洗 `核心名称` 字段中的 `\n` 和首尾空白
- 单例模式，内存缓存，避免重复加载

**DISEASE_CATALOG_MAP:**
- 硬编码 `疾病名 → {svc_rules, med_rules}` 映射
- 每条规则: `{keyword_regex, 二级目录/三级目录 过滤条件}`
- 当前支持: 甲状腺恶性肿瘤（10条 svc_rules + 3条 med_rules）

**核心方法:**
```python
def build_candidates(self, disease_name, treatment_name, treatment_type="诊疗项目") -> List[str]:
    # 1. 查找疾病映射 → 无则返回空列表（回退）
    # 2. 遍历规则，keyword_regex 匹配 treatment_name
    # 3. 按二级/三级目录过滤 DataFrame
    # 4. 返回 sorted(set(核心名称列表))
```

**未知疾病回退:** 返回空列表 → Prompt 不注入候选 → M3-Plus 自由生成（与 v2.0 行为一致）

**`[未匹配:描述]` 逃生阀:**
- 当候选列表无法覆盖某项时，M3-Plus 输出 `[未匹配:项目描述]`
- guide_processor.py 提取描述文本，作为 Stage 2 搜索查询进行兜底匹配

---

### 3.5 run_full_pipeline (`src/tool/run_full_pipeline.py`) [v2.2 新增]

全流水线重跑脚本，复用已有 Stage 1 结果，重跑 Stage 1.5→2→3→4。

**用法:**
```bash
python tool/run_full_pipeline.py --guide 甲状腺癌 --disease 甲状腺恶性肿瘤
```

**核心函数:**

| 函数 | 说明 |
|------|------|
| `load_stage1_result()` | 从 `intermediate/stage1_semantic_parse_record.json` 加载 Stage 1 |
| `extract_treatment_items()` | 提取治疗项列表（含治疗阶段） |
| `integrate_results()` | Stage 3 整合（等同 GuideProcessor.integrate_matching_results） |
| `build_code_tracing()` | Stage 4 编码溯源（前缀匹配 svc_all/med_all） |
| `add_code_tracing_to_result()` | 遍历 result JSON 批量添加溯源 |

**甲状腺癌实测:** 11 原始项 → 61 展开子项，匹配率 100%，编码溯源 61/61，耗时约 20 分钟。

### 3.6 前端可视化 SPA (`src/web/index.html`) [v2.2 新增]

纯静态单页应用，无后端依赖，唯一外部资源为 Mermaid.js CDN。

**功能:**
- **Mermaid flowchart LR**: 疾病→治疗阶段→治疗项→展开子项 水平树状图
- **置信度分段着色**: ≥80 绿 / 50-79 黄 / <50 红 / 模糊虚线框
- **置信度筛选**: 按区间过滤节点，切换后重新渲染
- **编码溯源面板**: 点击节点弹出侧边面板，展示同前缀编码列表
- **自由缩放平移**: 鼠标滚轮/拖拽/键盘 (+ - 0 1)
- **Hash 路由**: `#甲状腺癌` 直达指南详情

**部署:**
- `dist/` 目录为可直接部署的静态包（index.html + data/*.json）
- 支持 Nginx / Apache / Caddy / Vercel / GitHub Pages

---

## 4. 动态权重评分公式

当 Reranker 可用时:

```
total_score = 100 × (
    w_semantic × sigmoid(reranker_logit) +
    w_department × I(科室匹配) +
    w_body_part × I(部位匹配) +
    w_action × I(术式匹配)
)
```

其中 `I()` 为指示函数（匹配=1，不匹配=0），权重 `w` 由项目类型决定。

当 Reranker 不可用时（降级）:

```
total_score = rule_score + semantic_score
rule_score = Σ(结构化字段匹配分)  # 主术式40 + 部位30 + 类别25 + 范围20 + 入路10
semantic_score = normalize(cosine_sim) × 30
```

---

## 5. 输出结构

### 5.1 result JSON (v2.0)

```json
{
  "疾病信息": { "疾病名称": "甲状腺恶性肿瘤", ... },
  "围手术期治疗方案": {
    "术前治疗": {
      "治疗措施": [
        {
          "治疗名称": "声带功能评估",
          "治疗类型": "诊疗项目",
          "实施级别": "必做",
          "指南依据": "...",

          "展开项目": [
            {
              "展开名称": "间接喉镜检查",
              "项目类别": "诊疗项目",
              "临床科室": "耳鼻喉科",
              "必要性": "核心",
              "展开理由": "...",
              "医保核心编码": "240100008",
              "医保核心名称": "间接喉镜检查",
              "匹配置信度": 95.2,
              "匹配评分明细": [...],
              "匹配模糊标记": false
            },
            ...
          ],

          "医保核心编码": "240100008",
          "医保核心名称": "间接喉镜检查",
          "匹配评分": 95.2
        }
      ]
    }
  },
  "匹配统计": {
    "原始项目数": 11,
    "展开后项目数": 28,
    "成功匹配": 26,
    "匹配率": "92.9%",
    "匹配方法": "M3-Plus术语展开 + 语义召回Top50 + Reranker精排 + 动态权重评分"
  }
}
```

### 5.2 中间结果

所有中间结果保存在 `src/result/{指南名}/intermediate/`:

| 文件 | 内容 |
|------|------|
| `stage1_semantic_parse_record.json` | Stage 1 完整记录 (prompt + response + parsed) |
| `stage1_5_term_expansion_record.json` | Stage 1.5 展开结果 |
| `stage2_intelligent_matching_record.json` | Stage 2 匹配日志 (含 Top50 候选) |
| `stage3_result_integration_record.json` | Stage 3 整合记录 |

---

## 6. 提示词设计

### 6.1 Stage 1.5 提示词结构

```
角色设定 → 候选列表 → 输入变量 → 展开规则 → 4类 few-shot 示例 → 任务指令 → 输出约束
```

**变量:**
- `{treatment_name}` — 治疗名称
- `{treatment_type}` — 诊疗项目/药品
- `{guide_reference}` — 指南依据上下文
- `{disease_name}` — 疾病名称
- `{treatment_phase}` — 术前/术中/术后/非手术
- `{candidate_list}` — 候选项目列表（v2.1 新增，由 CandidateBuilder 动态生成）

**输出约束:**
- 严格 JSON 格式
- `{"展开项目": [{"项目名称": "", "项目类别": "", "临床科室": "", "必要性": "", "展开理由": ""}]}`
- 项目名称**必须**从候选列表中选择（v2.1 锚定约束）
- 候选列表无法覆盖时使用 `[未匹配:项目描述]` 逃生阀

---

## 7. 测试与验证

### 7.1 稳定性测试 (`test_term_expander.py`)

对甲状腺癌的 11 个治疗项连续调用 3 次 M3-Plus（带候选列表锚定），计算展开结果的一致率和精确命中率。
- 目标: 一致率 ≥ 90%，精确字符串命中率 ≥ 93%
- v2.1 实测: 精确命中率 95.6% (195/204)，列表外项目 0
- 输出: `src/result/甲状腺癌/tests/stability_test_result.json`

### 7.2 全量测试 + Dashboard (`run_thyroid_dashboard.py`)

完整跑 11 个治疗项的展开→匹配流程（带候选列表锚定），生成:
- 对照表: 原始术语 / 展开子项 / 匹配名称 / 置信度
- 置信度分布: 高(≥80) / 中(50-80) / 低(<50)
- 按类型统计: 手术/检查/药品/支持 各类匹配率
- Baseline 对比: 与 `final_result_甲状腺恶性肿瘤.json` 逐项对比
- v2.1 实测: 79项全部匹配成功，10项改进0项降级，高置信度58%

输出: `src/result/甲状腺癌/dashboard/accuracy_dashboard.json`

---

## 8. 依赖与环境

### 8.1 Python 依赖

| 包 | 版本 | 用途 |
|---|------|------|
| `sentence-transformers` | ≥2.2.0 | BGE-small-zh 向量嵌入 |
| `FlagEmbedding` | latest | bge-reranker-v2-m3 精排 |
| `faiss-cpu` | ≥1.7.0 | 向量索引 |
| `pandas` | ≥1.3.0 | Excel 目录加载 |
| `numpy` | ≥1.21.0 | 向量运算 |
| `openai` | latest | Kimi API 客户端 |
| `httpx` | latest | HTTP 客户端 |
| `scikit-learn` | ≥1.0.0 | 余弦相似度 (fallback) |

### 8.2 模型文件

| 模型 | 大小 | 路径 | 来源 |
|------|------|------|------|
| BGE-small-zh | ~90MB | `D:\models\bge-small-zh` | BAAI/bge-small-zh |
| bge-reranker-v2-m3 | ~1.1GB | 自动下载到缓存 | BAAI/bge-reranker-v2-m3 |

### 8.3 API 密钥

| 服务 | 来源 |
|------|------|
| Kimi | `.env` → `KIMI_API_KEY` |
| Baichuan | `D:\26er\Zadig\configs\baichuanapi` 或 `BAICHUAN_API_KEY` 环境变量 |

---

## 9. 已知限制与后续计划

### 9.1 已知限制

- M3-Plus 不支持 `response_format: json_object`，依赖提示词约束+代码端容错
- 每个治疗项独立调用 M3-Plus（11项≈11次调用，约30-60秒）
- Reranker 首次加载约需30秒，后续使用缓存
- 输出结构变更为 BREAKING CHANGE（`展开项目[]` 数组），当前无下游消费者

### 9.2 降级策略

| 组件不可用 | 降级行为 |
|-----------|---------|
| M3-Plus API 失败 | 跳过 Stage 1.5，使用原始术语直接匹配 |
| FlagEmbedding 未安装 | 跳过 Reranker，使用传统规则评分 |
| FAISS 未安装 | 使用 sklearn cosine_similarity 暴力搜索 |
| BGE-small-zh 未加载 | 使用关键词召回（字符串匹配） |

---

**文档版本:** v3.9
**最后更新:** 2026-05-12
