## Context

GdParse v3.1 前端 SSE 流水线（`/api/pipeline/run`）只调用 `run_full_pipeline`（Stage 1.5→4），假定 Stage 1 结果已存在。但用户通过联网搜索下载新 PDF 后直接点击"解析"，Stage 1 从未执行，导致必然报错。

同时，下载路由从 URL 提取文件名时未做 URL 解码，中文文件名保存为 `%E7%94%B2%E7%8A%B6...pdf` 乱码，且无自定义文件名入口。

Stage 1 LLM 已从 Kimi 切换到 DeepSeek V3（`deepseek-chat`，128K），配置就绪但未验证效果。

**当前调用链：**
```
前端 runPipelineSSE()
  → POST /api/pipeline/run
    → run_full_pipeline.run_pipeline(guide_name, disease)
      → load_stage1_result()  ← 💥 FileNotFoundError
```

**关键文件：**
- `src/api/routers/pipeline.py` — SSE 流水线路由
- `src/api/routers/guides.py` — 下载路由（第 45-65 行）
- `src/tool/run_full_pipeline.py` — Stage 1.5→4 流水线
- `src/tool/guide_processor.py` — 含 Stage 1 的完整流水线
- `src/config/deepseek_config.py` — DeepSeek V3 配置
- `src/web/index.html` — 前端 SPA

## Goals / Non-Goals

**Goals:**
- 前端点击"解析"新 PDF 时自动完成全流程（Stage 1→1.5→2→2.5→3→4），无需手动跑命令行
- 下载 PDF 时文件名正确解码，支持用户自定义
- 验证 DeepSeek V3 Stage 1 输出质量，确保可用于生产

**Non-Goals:**
- 不重写 `guide_processor.py` 或 `run_full_pipeline.py` 的核心逻辑
- 不做 Stage 1 LLM 的 A/B 测试框架
- 不支持同时解析多个 PDF（保持当前单任务模式）
- 不做 PDF 文本提取（`pdf_result/` 中 `text.txt` 的生成仍需另行处理）

## Decisions

### D1: Stage 1 集成方式 — 在 pipeline 路由中检测并自动补跑

**选择**：在 `pipeline.py` 路由中检测 `stage1_semantic_parse_record.json` 是否存在，不存在时从 `guide_processor.py` 提取 Stage 1 逻辑独立调用。

**备选方案**：
- 前端分流（先查状态再调不同接口）→ 增加前端复杂度，用户不需要感知这个细节
- 直接调 `guide_processor.process_guide()` 全流程 → 该方法内部也跑 Stage 1.5→4，会和 `run_full_pipeline` 重复

**做法**：从 `guide_processor.py` 提取 `run_stage1()` 为独立函数，`pipeline.py` 按需调用：
```
if stage1_exists(guide_name):
    直接调 run_full_pipeline()
else:
    先调 run_stage1() → 再调 run_full_pipeline()
```

**理由**：最小改动，职责清晰，Stage 1 可独立测试。

### D2: Stage 1 前置 — PDF 文本提取检查

Stage 1 依赖 `pdf_result/{guide_name}/text.txt`（PDF 提取的纯文本）。`guide_processor.load_guide_text()` 负责加载。

**做法**：pipeline 路由在调 Stage 1 前检查 `text.txt` 是否存在，不存在则先调用 PDF 文本提取（`pdfplumber` 或现有提取逻辑）。如果提取逻辑不在当前代码中，则报明确错误："请先上传并提取 PDF 文本"。

### D3: 文件名处理 — URL 解码 + 可选自定义

**选择**：双层修复
1. 后端 `download_pdf()` 中加 `urllib.parse.unquote()` 解码
2. `DownloadRequest` 模型新增可选字段 `custom_filename: Optional[str]`，优先使用

**前端交互**：
```
搜索结果卡片：
  标题: 甲状腺癌诊疗指南 (2024版)
  来源: nhc.gov.cn
  文件名: [甲状腺癌诊疗指南_2024    ] ← 可编辑输入框
                              [下载]
```

默认值取搜索结果 `title`（清洗掉非法文件名字符），用户可修改后再点下载。

### D4: SSE 进度事件扩展

当前 SSE 只推 Stage 1.5 开始的事件。新增 Stage 1 事件：

```
Stage 1 存在时:
  → {stage: "1", message: "Stage 1 结果已存在，跳过"}
  → {stage: "1.5", ...}  （正常继续）

Stage 1 不存在时:
  → {stage: "1", status: "running", message: "语义解析中（DeepSeek V3）..."}
  → {stage: "1", status: "done", message: "语义解析完成"}
  → {stage: "1.5", ...}  （正常继续）
```

前端 `stageMap` 补充 `'1': 10`。

### D5: DeepSeek V3 测试方案

**方法**：用甲状腺癌指南的已有 `text.txt` 调用 DeepSeek V3 Stage 1，对比 Kimi 版本的 `stage1_semantic_parse_record.json`。

**验证维度**：
1. JSON 结构完整性（是否能被 `_extract_json_from_response` 正确解析）
2. 治疗项目数量（和 Kimi 版本差异在 ±20% 以内可接受）
3. 项目名称质量（医学术语准确性）
4. `response_format: json_object` 是否生效（DeepSeek V3 支持此参数）

**产出**：测试脚本 `tool/test_deepseek_stage1.py`，输出对比报告。

## Risks / Trade-offs

- **[DeepSeek API 不稳定]** → Stage 1 调用超时或失败时，SSE 推送 error 事件并提示用户稍后重试。不做自动重试（避免重复扣费）
- **[Stage 1 耗时长]** → DeepSeek V3 处理长文本可能需 30-60 秒，前端进度条需让用户知道在等待，而非卡死。SSE 事件中标明预计耗时
- **[PDF 文本提取缺失]** → 新下载的 PDF 可能还没有 `text.txt`，需要在 Stage 1 前先做文本提取。如果提取逻辑不完整则阻断流水线，而非产生垃圾结果
- **[文件名冲突]** → 自定义文件名可能与已有文件重名 → 后端检查重名，存在则加 `_1`、`_2` 后缀
