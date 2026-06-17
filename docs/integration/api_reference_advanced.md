# GdParse API 进阶参考

非 90% 主用例字段 / 内部规则 / 调试与开发开关。主用例查 `api_reference.md`。

## 1. mapping_icd9.csv 与 path_type 聚合规则（v3.10）

### 1.1 文件位置与加载

- 位置：`src/base_db/mapping_icd9.csv`
- 列：`ms_code`(项目码)、`ms_name`、`proc_code`(ICD-9-CM)、`proc_name`
- 加载入口：`insurance_service._surgical_proc_codes_index()`
  - `@functools.lru_cache(maxsize=1)`，进程级单例
  - 返回 `set[str]`，仅取 `ms_code` 字段去重
  - 文件缺失时 `logger.warning` 并返回空 set，rebuild 继续，所有 is_surgical_body=false
- 部署：通过 `scripts/deploy_to_prod.py` 的 DEPLOY_FILES 显式列表上传（v3.10 起加入）

### 1.2 path_type OR 聚合算法（rebuild 时）

入口：`insurance_service._extract_coded_items(graph_data)` 在 `best: Dict[str, Dict]` 合并循环里执行。

```
优先级表：
  手术操作: 3
  非手术操作: 2
  通用诊断: 1
  ""(未分类): 0

同核心码出现多次时，最终 path_type = max(已记录 path_type, 新出现 path_type)（按上表优先级）
```

### 1.3 path_type_source 取值规则

| 值 | 触发条件 |
|----|---------|
| `chapter` | 单章节出现，且无措施级 `路径类型覆盖` |
| `override` | 单章节出现，且有措施级覆盖 |
| `aggregation` | 跨章节出现（≥2 个不同章节名），且至少一个非 legacy |
| `legacy` | 单章节出现且来自 `_legacy_path_type` 注入（compat_service v3→v4 转换） |

注意：legacy 与新规则合并时（即跨章节出现），转为 `aggregation`，避免误标为 legacy。

### 1.4 is_surgical_body 计算

```python
is_surgical_body = (path_type == "手术操作") and (core_code in surgical_proc_codes_index)
```

- path_type=非手术操作 或 通用诊断 时一律 false（即使 core_code 命中 mapping_icd9）
- 业务语义：仅在手术路径里讨论"本体"vs"配套"，非手术路径不打本体标记

## 2. Stage 1 LLM 路径分类契约（v3.10）

### 2.1 章节级字段（必填）

每个治疗章节对象 SHALL 含：

```json
{
  "章节名称": "...",
  "路径类型": "手术操作" | "非手术操作" | "通用诊断",
  "路径归属理由": "（1-2 句话引用标题关键词或治疗手段性质）",
  "治疗措施": [...]
}
```

### 2.2 治疗措施级字段（可选）

```json
{
  "治疗名称": "...",
  "路径类型覆盖": null | "手术操作" | "非手术操作" | "通用诊断",
  "路径覆盖理由": "（覆盖时必填，否则空串）",
  ...
}
```

`路径类型覆盖=null` 表示继承所在章节路径。

### 2.3 强信号词参考

- **手术操作**："手术"、"切除"、"术前"、"术中"、"术后"、"围手术期"、"清扫"、"消融"、"介入"、"穿刺活检"
- **非手术操作**："药物治疗"、"靶向"、"化疗"、"免疫治疗"、"放疗"、"放射性碘"、"内分泌治疗"、"激素"、"营养"、"康复"
- **通用诊断**："检查"、"评估"、"诊断"、"监测"、"随访"、"筛查"（且未明确归属于"术前"/"术后"）

详见 `src/skills/stage1_semantic_parse.txt` 末尾的"路径分类要求"章节 + 6 个 Few-Shot 边界示例。

## 3. SSE 流水线进度回调

- 端点：`POST /api/pipeline/run`（需 Bearer JWT）
- 返回：`text/event-stream`
- 事件类型：
  - `progress`：`{stage, current, total, message}`
  - `heartbeat`：每 15 秒，防连接空闲断开
  - `error`：异常时发送 `{detail}`
  - `done`：流水线完成
- 入库：`_run_pipeline(persist_to_db=True)` 内部完成 save_graph + rebuild_insurance_hierarchy，**客户端中途断开 SSE 也不会丢库**

## 4. compat_service 内部字段

- `_legacy_path_type: bool` — compat 注入路径类型时打的章节级标记，rebuild 时被 `_extract_coded_items` 识别用于设置 `path_type_source="legacy"`；不会回写 graph_data 到 DB
- 老指南 graph_data 加载时 lazy 转换（v3→v4），下次保存才持久化新格式

## 5. label CHECK 约束

```sql
CONSTRAINT ck_insurance_label CHECK (label IN (0, 1, 2))
-- 0=必做, 1=可做, 2=不做
```

迁移脚本 `migrate_add_match_confidence.py` 与 `init_gdparse_db.py` 均会幂等添加。

## 6. 内部 / 调试字段（一般 API 不返回）

| 字段 | 出现位置 | 说明 |
|------|---------|------|
| `_chapters_seen` | `_extract_coded_items` 内部 dict | 用于 aggregation 判定，函数返回前删除 |
| `_legacy_path_type` | 兼容层注入到 graph_data 的章节对象 | 仅 rebuild 读取，不写回 DB |
| `匹配评分明细` | result_*.json 展开项目对象 | Stage 2 各规则得分明细，前端可显示 hover tooltip |
| `编码溯源` | result_*.json 展开项目对象 | Stage 4 同前缀附近编码列表，前端面板用 |

## 7. 路径类型字段在 result_*.json 的位置

```json
{
  "治疗章节": [
    {
      "章节名称": "...",
      "路径类型": "手术操作",
      "路径归属理由": "...",
      "治疗措施": [
        {
          "治疗名称": "...",
          "路径类型覆盖": null,
          "路径覆盖理由": "",
          "展开项目": [
            {
              "展开名称": "...",
              "医保核心编码": "...",
              "路径类型": "手术操作",   // 章节继承或措施覆盖后的最终值
              "路径类型覆盖": null,
              ...
            }
          ]
        }
      ]
    }
  ]
}
```

注：展开项目级的 `路径类型` 是"生效路径"（措施覆盖 ?? 章节路径），方便下游不再二次推导。
