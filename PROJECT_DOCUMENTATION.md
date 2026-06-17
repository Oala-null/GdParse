# 医学指南解析系统 - 项目文档

## 📋 项目概述

本项目是一个**医学临床指南智能解析与知识提取系统**，支持从多个来源（PDF文档、网络检索）提取结构化医学知识，用于构建医学知识库。

**核心功能：**
- PDF临床指南解析与结构化提取
- 多源网络医学文献检索
- 结构化医学知识生成
- 疾病-手术-药品编码匹配

---

## 🗂️ 项目结构

```
G:\指南解析\
├── .env                              # 环境变量配置（API Keys）
├── .claude/                          # Claude 工作区
│
├── medical_retrievers/               # 【网络检索模块】⭐ 新增
│   ├── __init__.py
│   ├── config.py                     # 检索器配置
│   ├── pubmed_retriever.py           # PubMed文献检索
│   ├── tavily_retriever.py           # Tavily AI搜索
│   ├── nice_retriever.py             # NICE指南检索
│   ├── pedro_retriever.py            # PEDro物理治疗证据
│   ├── icer_retriever.py             # ICER成本效益评估
│   ├── china_nhc_retriever.py        # 国家卫健委指南
│   ├── china_gov_retriever.py        # 中国政府网政策
│   ├── medical_journal_platform_retriever.py  # 医脉通/万方
│   ├── general_surgery_journal_retriever.py   # 外科期刊
│   ├── example_usage.py
│   └── example_usage_fixed.py
│
├── models/                           # 【本地模型】
│   └── bge-small-zh/                 # BGE中文Embedding模型
│
├── src/                              # 【核心源代码】
│   ├── config/                       # API配置目录
│   │   ├── kimi_config.py            # Kimi API配置
│   │   ├── deepseek_config.py        # DeepSeek API配置
│   │   ├── claude_config.py          # Claude API配置
│   │   ├── azure_openai_config.py    # Azure OpenAI配置
│   │   ├── doubao_config.py          # 豆包API配置
│   │   ├── glm_config.py             # 智谱GLM配置
│   │   ├── pubmed_config.py          # PubMed配置
│   │   └── tavily_config.py          # Tavily配置
│   │
│   ├── retrievers/                   # 【检索器】⭐ 新增
│   │   ├── pubmed_retriever.py
│   │   ├── tavily_retriever.py
│   │   ├── nice_retriever.py
│   │   ├── pedro_retriever.py
│   │   ├── icer_retriever.py
│   │   ├── china_nhc_retriever.py
│   │   ├── china_gov_retriever.py
│   │   ├── medical_journal_platform_retriever.py
│   │   └── general_surgery_journal_retriever.py
│   │
│   ├── parsers/                      # 【PDF解析模块】
│   │   ├── pdf_parser.py             # PDF解析主模块
│   │   ├── pdf_table.py              # PDF表格提取
│   │   ├── pdf_grobid.py             # GROBID解析接口
│   │   └── grobid_full_parser.py     # GROBID完整解析
│   │
│   ├── main/                         # 【主程序模块】⭐ 新增
│   │   └── knowledge_extractor.py    # lujing知识提取器(87KB)
│   │
│   ├── tool/                         # 【工具脚本】
│   │   ├── guide_processor.py        # 指南处理主程序 ⭐ 核心(四阶段流水线)
│   │   ├── treatment_matcher.py      # 智能匹配器 ⭐ (Reranker+动态权重)
│   │   ├── term_expander.py          # M3-Plus术语展开 ⭐ v2.0新增
│   │   ├── run_thyroid_dashboard.py  # 全量测试+Dashboard ⭐ v2.0新增
│   │   ├── test_term_expander.py     # 展开稳定性测试 ⭐ v2.0新增
│   │   ├── pdf_to_structured_json.py # PDF转结构化JSON
│   │   ├── pdf_to_structured_json_clean.py  # 清洗版PDF转换
│   │   ├── catalog_searcher.py       # 目录搜索工具
│   │   ├── catalog_example.py        # 目录示例
│   │   ├── generate_prompts.py       # Prompt生成器
│   │   ├── debug_matcher.py          # 匹配调试工具
│   │   ├── test_matcher.py           # 匹配测试工具
│   │   └── check_install.py          # 安装检查
│   │
│   ├── skills/                       # 【技能提示词】
│   │   ├── stage1_semantic_parse.txt # 阶段1：语义解析
│   │   ├── stage1_5_term_expansion.txt # 阶段1.5：术语展开 ⭐ v2.0新增
│   │   ├── stage2_keyword_expansion.txt  # 阶段2：关键词扩展
│   │   └── stage3_code_matching.txt  # 阶段3：编码匹配
│   │
│   ├── base_db/                      # 【基础数据库】
│   │   ├── med_all.xlsx              # 医保药品目录
│   │   └── svc_all.xlsx              # 医疗服务项目目录
│   │
│   ├── docs/                         # 文档目录
│   ├── cache/                        # 缓存目录
│   ├── knowledge_file/               # 【知识文件输出】⭐ 新增
│   ├── pdf_file/                     # 【PDF输入目录】
│   │   ├── 中国糖尿病防治指南（2024版）.pdf
│   │   ├── 原发性骨质疏松症诊疗指南（2022）.pdf
│   │   ├── 急性心肌梗死中西医结合诊疗指南.pdf
│   │   ├── 急性胆道系统感染的诊断和治疗指南（2021版）.pdf
│   │   ├── 甲状腺癌.pdf
│   │   ├── 经皮冠状动脉介入治疗指南.pdf
│   │   └── 脑血管病防治指南.pdf
│   │
│   ├── pdf_result/                   # 【PDF解析结果输出】
│   ├── result/                       # 【最终结果输出】
│   │
│   ├── dual_knowledge_system.py      # 双路知识提取系统
│   ├── knowledge_extractor.py        # 知识提取器（旧版）
│   ├── structured_knowledge_extractor.py  # 结构化知识提取
│   └── run_guide_processor.py        # 指南处理器入口
│
├── extract_knowledge.py              # 【入口】知识提取
├── extract_structured_knowledge.py   # 【入口】结构化知识提取
├── run_knowledge_extraction.py       # 【入口】双路知识提取
├── run_lujing_knowledge.py           # 【入口】lujing风格提取 ⭐ 推荐
├── run_retrieval_only.py             # 【入口】纯检索（无LLM）⭐ 推荐
│
├── KNOWLEDGE_EXTRACTION.md           # 知识提取说明文档
└── PROJECT_DOCUMENTATION.md          # 本文件
```

---

## 🔧 模块详解

### 1. 网络检索模块 (`medical_retrievers/`)

**功能：** 从多个医学数据库检索文献和指南

| 文件 | 功能 | 说明 |
|------|------|------|
| `pubmed_retriever.py` | PubMed检索 | NCBI医学文献数据库 |
| `tavily_retriever.py` | Tavily检索 | AI搜索引擎，支持中文 |
| `nice_retriever.py` | NICE指南 | 英国临床指南 |
| `pedro_retriever.py` | PEDro检索 | 物理治疗证据库 |
| `icer_retriever.py` | ICER检索 | 成本效益评估 |
| `china_nhc_retriever.py` | 卫健委检索 | 国家卫健委官网指南 |
| `china_gov_retriever.py` | 政府网检索 | 中国政府网政策文件 |
| `medical_journal_platform_retriever.py` | 期刊平台 | 医脉通、万方医学网 |
| `general_surgery_journal_retriever.py` | 外科期刊 | 中华普通外科等 |

**返回数据结构：**
```python
{
    "url": "文献链接",
    "title": "标题",
    "snippet": "摘要/内容片段",
    "source": "来源标识",
    "pmid": "PubMed ID",          # PubMed特有
    "authors": [],                 # 作者列表
    "journal": "期刊名",
    "publication_date": "发表日期"
}
```

---

### 2. PDF解析模块 (`src/parsers/`)

**功能：** 解析PDF临床指南，提取结构化内容

| 文件 | 功能 | 说明 |
|------|------|------|
| `pdf_parser.py` | PDF解析主模块 | 文本、表格、结构提取 |
| `pdf_table.py` | 表格提取 | 专门处理PDF中的表格 |
| `pdf_grobid.py` | GROBID接口 | 调用GROBID服务解析 |
| `grobid_full_parser.py` | GROBID完整解析 | 完整解析学术文档 |

---

### 3. 核心处理工具 (`src/tool/`)

**功能：** 指南处理的核心业务逻辑

| 文件 | 功能 | 说明 |
|------|------|------|
| `guide_processor.py` | 指南处理主程序 | **核心模块**，整合PDF解析+LLM提取 |
| `treatment_matcher.py` | 手术编码匹配 | 将手术名称匹配到医保编码 |
| `pdf_to_structured_json.py` | PDF转JSON | 提取结构化数据 |
| `catalog_searcher.py` | 目录搜索 | 在药品/服务目录中搜索 |
| `generate_prompts.py` | Prompt生成 | 生成LLM提示词 |

---

### 4. 知识提取模块

#### 4.1 `run_retrieval_only.py` ⭐ **推荐**
**功能：** 纯网络检索，无LLM处理
```bash
python run_retrieval_only.py --disease 糖尿病
```
**输出：** `糖尿病_20240227_xxxxxx.json`

#### 4.2 `run_lujing_knowledge.py`
**功能：** 检索 + LLM结构化提取（照搬lujing）
```bash
python run_lujing_knowledge.py --disease 糖尿病 --api kimi
```

#### 4.3 `extract_knowledge.py`
**功能：** 双路知识提取（PDF + 网络）
```bash
python extract_knowledge.py --mode web --diseases 糖尿病,高血压
```

---

### 5. 配置模块 (`src/config/`)

**功能：** 统一管理各类API配置

| 文件 | 配置项 | 用途 |
|------|--------|------|
| `kimi_config.py` | KIMI_API_KEY | Moonshot AI |
| `deepseek_config.py` | DEEPSEEK_API_KEY | DeepSeek AI |
| `claude_config.py` | ANTHROPIC_API_KEY | Claude AI |
| `tavily_config.py` | TAVILY_API_KEY | Tavily搜索 |
| `pubmed_config.py` | PUBMED_API_KEY | PubMed（可选） |

**配置来源：** 所有配置优先从 `.env` 文件读取

---

### 6. 基础数据 (`src/base_db/`)

| 文件 | 内容 | 用途 |
|------|------|------|
| `med_all.xlsx` | 医保药品目录 | 药品编码匹配 |
| `svc_all.xlsx` | 医疗服务项目目录 | 手术/诊疗编码匹配 |

---

### 7. 技能提示词 (`src/skills/`)

**功能：** LLM处理的阶段性提示词

| 文件 | 阶段 | 功能 |
|------|------|------|
| `stage1_semantic_parse.txt` | 阶段1 | 语义解析，提取关键信息 |
| `stage2_keyword_expansion.txt` | 阶段2 | 关键词扩展 |
| `stage3_code_matching.txt` | 阶段3 | 编码匹配 |

---

## 🚀 快速开始

### 1. 纯网络检索（推荐）
```bash
cd G:\指南解析
python run_retrieval_only.py --disease 糖尿病
```

### 2. PDF解析
```bash
cd G:\指南解析\src
python run_guide_processor.py
```

### 3. 双路提取（PDF + 网络）
```bash
python extract_knowledge.py --mode dual
```

---

## 📊 数据流

```
┌─────────────────────────────────────────────────────────────┐
│                        输入层                               │
├─────────────────────────────────────────────────────────────┤
│  PDF文件          网络检索          用户查询               │
│  (pdf_file/)      (9个检索源)       (疾病名称)              │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                      处理层                                 │
├─────────────────────────────────────────────────────────────┤
│  PDF解析 → 文本/表格提取                                   │
│  网络检索 → 多源文献获取                                    │
│  LLM处理 → 结构化知识提取                                   │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                      输出层                                 │
├─────────────────────────────────────────────────────────────┤
│  knowledge_file/        结构化知识JSON                     │
│  pdf_result/            PDF解析中间结果                    │
│  result/                最终处理结果                       │
└─────────────────────────────────────────────────────────────┘
```

---

## ⚙️ 环境配置

### 必需配置（.env文件）
```env
# LLM API
KIMI_API_KEY=your_key
DEEPSEEK_API_KEY=your_key

# 搜索API
TAVILY_API_KEY=your_key

# PubMed（可选）
PUBMED_API_KEY=your_key
PUBMED_EMAIL=your_email
```

### 依赖安装
```bash
pip install requests beautifulsoup4 openai anthropic tavily python-dotenv
```

---

## 📝 输出文件命名规范

| 入口脚本 | 输出文件名格式 | 示例 |
|----------|---------------|------|
| `run_retrieval_only.py` | `{疾病名}_{时间戳}.json` | `糖尿病_20240227_115931.json` |
| `run_lujing_knowledge.py` | `lujing_{疾病名}_{时间戳}.json` | `lujing_糖尿病_20240227_xxxx.json` |
| `extract_knowledge.py` | `web_{疾病名}_{时间戳}.json` | `web_糖尿病_20240227_xxxx.json` |

---

## 🔗 模块依赖关系

```
run_retrieval_only.py
    └── medical_retrievers/
        ├── pubmed_retriever.py → config/pubmed_config.py
        ├── tavily_retriever.py → config/tavily_config.py
        └── ...

extract_knowledge.py
    └── src/dual_knowledge_system.py
        ├── medical_retrievers/
        └── src/retrievers/ (lujing版)

src/tool/guide_processor.py
    ├── parsers/pdf_parser.py
    ├── base_db/med_all.xlsx
    └── base_db/svc_all.xlsx
```

---

## 📌 核心使用场景

| 场景 | 推荐入口 | 说明 |
|------|----------|------|
| 快速网络检索 | `run_retrieval_only.py` | 纯检索，无LLM，速度快 |
| 完整知识提取 | `run_lujing_knowledge.py` | 检索+LLM结构化 |
| PDF指南解析 | `src/tool/guide_processor.py` | 解析本地PDF |
| 双路整合 | `extract_knowledge.py` | PDF+网络双路 |

---

## 🐛 常见问题

| 问题 | 原因 | 解决 |
|------|------|------|
| 国内检索器返回0条 | 网站反爬/改版 | 正常现象，依赖Tavily覆盖 |
| PubMed返回0条 | 中文查询 | 系统会自动转英文，但可能不匹配 |
| API连接错误 | 网络/Key失效 | 检查.env配置 |

---

**最后更新：** 2026-03-08 (v2.0: M3-Plus术语展开 + Reranker精排)
