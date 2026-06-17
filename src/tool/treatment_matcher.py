#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
治疗名称智能匹配器
实现"语义召回 + 规则加权排序"的双层决策结构

核心原则：
- 语义负责召回（Top20候选）
- 规则负责裁决（结构化字段比对加权）
- 严禁大模型直接决策最终项目
"""

import json
import os
import re
import pickle
import platform

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field
from datetime import datetime

# 尝试导入sentence-transformers，如未安装则给出提示
try:
    from sentence_transformers import SentenceTransformer
    EMBEDDING_AVAILABLE = True
except ImportError:
    EMBEDDING_AVAILABLE = False
    print("警告: sentence-transformers未安装，将使用备用方案")
    print("安装命令: pip install sentence-transformers")

# 尝试导入FAISS
try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    print("警告: faiss未安装，将使用暴力搜索")
    print("安装命令: pip install faiss-cpu")

# 尝试导入FlagReranker（Cross-Encoder精排）
try:
    from FlagEmbedding import FlagReranker
    RERANKER_AVAILABLE = True
except ImportError:
    RERANKER_AVAILABLE = False
    print("提示: FlagEmbedding未安装，将跳过Cross-Encoder精排")
    print("安装命令: pip install FlagEmbedding")


@dataclass
class StructuredName:
    """结构化治疗名称"""
    main_action: str = ""      # 主术式/动作（切除、清扫、根治、检查等）
    body_part: str = ""        # 部位（甲状腺、乳腺、淋巴结等）
    scope: str = ""            # 范围（全、部分、双侧等）
    approach: str = ""         # 入路（腹腔镜、开放、经内镜等）
    medical_category: str = "" # 医学类别（影像科、眼科、外科、内科等）
    raw_name: str = ""         # 原始名称


@dataclass
class MatchCandidate:
    """匹配候选结果"""
    code: str                          # 核心码（主键）
    name: str                          # 核心名称
    comprehensive_code: str = ""       # 综合码
    comprehensive_name: str = ""       # 综合名称
    structured: StructuredName = field(default_factory=StructuredName)  # 结构化后的目录项
    semantic_similarity: float = 0.0   # 语义相似度(0-1)
    rule_score: int = 0                # 规则评分
    semantic_score: float = 0.0        # 语义评分(归一化后*30)
    total_score: float = 0.0           # 总分
    score_detail: List[Dict] = field(default_factory=list)  # 评分明细
    match_source: str = "core"         # 匹配来源：core / comprehensive / icd


@dataclass
class MatchResult:
    """匹配结果"""
    input_name: str                    # 输入的治疗名称
    treatment_type: str                # 治疗类型（诊疗项目/药品）
    selected_code: str                 # 选中的核心编码
    selected_name: str                 # 选中的核心名称
    selected_comprehensive_code: str = ""   # 选中的综合编码
    selected_comprehensive_name: str = ""   # 选中的综合名称
    total_score: float = 0.0           # 总分
    semantic_similarity: float = 0.0   # 原始语义相似度
    rule_score: int = 0                # 规则评分
    semantic_score: float = 0.0        # 语义评分
    flag_ambiguous: bool = False       # 是否模糊（前两名分差<5）
    matched: bool = True               # 是否通过置信度门限（False = 低分拦截）
    match_reason: str = ""             # 匹配/拦截原因
    score_detail: List[Dict] = field(default_factory=list)  # 评分明细
    top_candidates: List[MatchCandidate] = field(default_factory=list)  # Top20候选列表
    match_log: Dict = field(default_factory=dict)  # 完整匹配日志
    selected_icd_codes: List[str] = field(default_factory=list)  # 选中核心码对应的 ICD 编码列表
    selected_icd_names: List[str] = field(default_factory=list)  # 选中核心码对应的 ICD 名称列表
    match_source: str = "core"         # 匹配来源：core / comprehensive / icd


# 动态置信度门限 — 类别基线常量
# 用于 Stage 2 匹配后拦截低分结果：门限 = max(类别基线, 批次中位分 × 0.6)
CONFIDENCE_BASELINES: Dict[str, float] = {
    "手术类": 55,
    "检查类": 45,
    "药品类": 60,
    "支持类": 40,
}
CONFIDENCE_BASELINE_DEFAULT: float = 50


def get_confidence_baseline(category: str) -> float:
    """根据类别获取置信度基线值"""
    return CONFIDENCE_BASELINES.get(category, CONFIDENCE_BASELINE_DEFAULT)


class TreatmentMatcher:
    """
    治疗名称智能匹配器

    实现流程：
    1. 治疗名称结构化（抽取主术式、部位、范围、入路）
    2. 语义召回（向量相似度Top20）
    3. 规则评分（结构化字段比对）
    4. 决策输出（最高分+模糊标记）
    """

    # 默认权重配置（可外部覆盖）
    DEFAULT_WEIGHTS = {
        "main_action": 40,      # 主术式一致
        "body_part": 30,        # 部位一致
        "scope": 20,            # 范围一致
        "approach": 10,         # 入路一致
        "semantic_max": 30      # 语义相似度上限
    }

    # 手术/操作相关关键词
    ACTION_KEYWORDS = [
        # 切除类
        "切除", "摘除", "剔除", "挖出", "剜出",
        # 清扫类
        "清扫", "清除", "清理",
        # 根治类
        "根治", "根除",
        # 重建类
        "重建", "成形", "修复",
        # 检查类
        "检查", "探查", "活检", "穿刺",
        # 治疗类
        "消融", "介入", "灌注", "化疗", "放疗",
        # 吻合类
        "吻合", "缝合", "移植",
        # 其他
        "造口", "引流", "固定", "松解", "切开", "结扎"
    ]

    # 入路关键词
    APPROACH_KEYWORDS = {
        "腹腔镜": ["腹腔镜"],
        "胸腔镜": ["胸腔镜"],
        "内镜": ["内镜", "内窥镜", "胃镜", "肠镜", "气管镜", "支气管镜"],
        "经皮": ["经皮"],
        "开放": ["开放", "开胸", "开腹"],
        "微创": ["微创"],
        "机器人": ["机器人", "达芬奇"]
    }

    # 范围关键词
    SCOPE_KEYWORDS = {
        "全": ["全", "全部", "完整"],
        "部分": ["部分", "大部", "次全", "局部"],
        "单侧": ["单侧", "单", "左", "右"],
        "双侧": ["双侧", "双"],
        "根治性": ["根治性", "根治"]
    }

    # 医学类别关键词（用于区分不同专业领域）
    MEDICAL_CATEGORY_KEYWORDS = {
        # 影像学相关
        "影像科": ["影像", "放射", "CT", "MRI", "核磁", "X光", "X线", "超声", "B超", "造影", "透视", "摄片", "断层", "PET", "核素"],
        # 眼科相关
        "眼科": ["眼", "视力", "视野", "眼底", "角膜", "晶状体", "玻璃体", "视网膜", "青光眼", "白内障", "屈光"],
        # 耳鼻喉相关
        "耳鼻喉科": ["耳", "鼻", "喉", "听", "嗅觉", "鼻咽", "喉镜", "耳镜"],
        # 口腔科相关
        "口腔科": ["牙", "齿", "口腔", "颌", "牙周", "义齿", "拔牙", "补牙"],
        # 心血管相关
        "心血管科": ["心", "血管", "冠脉", "心脏", "心血管", "心电图", "心超", "起搏器"],
        # 消化科相关
        "消化科": ["胃", "肠", "消化", "肝", "胆", "胰", "胃镜", "肠镜", "结肠镜", "直肠镜"],
        # 呼吸科相关
        "呼吸科": ["肺", "支气管", "呼吸", "气管", "胸腔", "支气管镜", "肺功能"],
        # 泌尿外科相关
        "泌尿外科": ["肾", "膀胱", "输尿管", "尿道", "前列腺", "尿", "泌尿"],
        # 妇产科相关
        "妇产科": ["子宫", "卵巢", "输卵管", "阴道", "宫颈", "产", "胎", "妊娠", "分娩"],
        # 骨科相关
        "骨科": ["骨", "关节", "脊柱", "椎", "骨折", "韧带", "肌腱", "髓", "置换"],
        # 神经外科相关
        "神经外科": ["脑", "神经", "颅", "脊髓", "神经外科"],
        # 普外科相关
        "普外科": ["甲状腺", "乳腺", "疝", "阑尾", "胆囊", "脾", "普外"],
        # 检验科相关
        "检验科": ["血", "尿", "粪", "痰", "检验", "化验", "生化", "免疫", "细菌", "培养",
                   "常规", "实验室", "筛查", "体检"],
        # 病理科相关
        "病理科": ["病理", "活检", "切片", "免疫组化", "细胞学"],
        # 功能检查相关
        "功能检查": ["心电图", "脑电图", "肌电图", "动态血压", "动态心电", "Holter"],
        # 介入治疗相关
        "介入科": ["介入", "导管", "支架", "栓塞", "消融", "射频"],
        # 放疗相关
        "放疗科": ["放疗", "放射治疗", "伽马刀", "质子", "直线加速器"],
        # 麻醉相关
        "麻醉科": ["麻醉", "镇痛", "镇静", "全麻", "局麻", "椎管内"],
    }

    # 更新权重配置（增加医学类别匹配权重）
    DEFAULT_WEIGHTS = {
        "main_action": 40,      # 主术式一致
        "body_part": 30,        # 部位一致
        "scope": 20,            # 范围一致
        "approach": 10,         # 入路一致
        "medical_category": 25, # 医学类别一致（新增，解决跨科室误匹配）
        "semantic_max": 30      # 语义相似度上限
    }

    # 动态权重矩阵：按项目类型选择不同权重配比
    # 语义(Reranker) / 科室匹配 / 部位匹配 / 术式匹配
    DYNAMIC_WEIGHT_MATRIX = {
        "手术类": {"semantic": 0.40, "department": 0.15, "body_part": 0.25, "action": 0.20},
        "检查类": {"semantic": 0.50, "department": 0.30, "body_part": 0.15, "action": 0.05},
        "药品类": {"semantic": 0.70, "department": 0.20, "body_part": 0.10, "action": 0.00},
        "支持类": {"semantic": 0.60, "department": 0.25, "body_part": 0.15, "action": 0.00},
    }

    # Reranker 配置
    RERANKER_MODEL_NAME = "BAAI/bge-reranker-v2-m3"
    RECALL_TOP_K = 50   # 向量召回数（从20扩大到50）

    def __init__(self,
                 svc_catalog_path: str = None,
                 med_catalog_path: str = None,
                 cache_dir: str = None,
                 weights: Dict = None):
        """
        初始化匹配器

        :param svc_catalog_path: 诊疗目录路径
        :param med_catalog_path: 药品目录路径
        :param cache_dir: 缓存目录（存储向量索引）
        :param weights: 自定义权重配置
        """
        _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.svc_catalog_path = svc_catalog_path or os.path.join(_src_dir, "base_db", "svc_all.xlsx")
        self.med_catalog_path = med_catalog_path or os.path.join(_src_dir, "base_db", "med_all.xlsx")
        self.cache_dir = cache_dir or os.path.join(_src_dir, "cache")
        self.weights = weights or self.DEFAULT_WEIGHTS.copy()

        # 加载目录数据
        self.svc_df = None          # 诊疗目录DataFrame
        self.med_df = None          # 药品目录DataFrame
        self.svc_structured = []    # 结构化后的诊疗目录
        self.med_names = []         # 药品名称列表

        # 向量相关
        self.embedding_model = None
        self.svc_index = None       # 诊疗目录FAISS索引
        self.svc_vectors = None     # 诊疗目录向量
        self.med_index = None       # 药品目录FAISS索引

        # Reranker相关
        self.reranker = None        # Cross-Encoder精排模型

        # 初始化
        os.makedirs(self.cache_dir, exist_ok=True)
        self._load_catalogs()
        self._init_embeddings()
        self._init_reranker()

    def _load_catalogs(self):
        """加载医保目录数据（通过 CatalogLoader 获取含 ICD 的 svc_df）"""
        print("【初始化】加载医保目录...")

        # 通过 CatalogLoader 获取含 ICD 映射的 svc_df
        from tool.candidate_builder import CatalogLoader
        _loader = CatalogLoader(svc_path=self.svc_catalog_path, med_path=self.med_catalog_path)

        # 加载诊疗目录
        if _loader.svc_df is not None:
            self.svc_df = _loader.svc_df
            print(f"  诊疗目录: {len(self.svc_df)} 条")

            # 预结构化所有诊疗项目（同时处理核心名称和综合名称）
            self.svc_structured = []
            for idx, row in self.svc_df.iterrows():
                core_code = row.get("核心码", "")
                core_name = row.get("核心名称", "")
                comp_code = row.get("综合码", "") if "综合码" in row else ""
                comp_name = row.get("综合名称", "") if "综合名称" in row else ""

                if pd.notna(core_name) and core_name:
                    # 核心名称条目
                    structured_core = self._structure_treatment_name(str(core_name))
                    self.svc_structured.append({
                        "code": str(core_code),
                        "name": str(core_name),
                        "comprehensive_code": str(comp_code) if pd.notna(comp_code) else "",
                        "comprehensive_name": str(comp_name) if pd.notna(comp_name) else "",
                        "structured": structured_core,
                        "match_source": "core"
                    })

                # 如果综合名称存在且与核心名称不同，也作为独立条目加入匹配
                if pd.notna(comp_name) and comp_name and str(comp_name) != str(core_name):
                    structured_comp = self._structure_treatment_name(str(comp_name))
                    self.svc_structured.append({
                        "code": str(core_code),  # 核心码作为主键
                        "name": str(comp_name),  # 综合名称用于匹配
                        "comprehensive_code": str(comp_code) if pd.notna(comp_code) else "",
                        "comprehensive_name": str(comp_name) if pd.notna(comp_name) else "",
                        "structured": structured_comp,
                        "match_source": "comprehensive"
                    })

            # 第三层：ICD 名称展开（如 svc_df 含 icd_names/icd_codes 列）
            icd_count = 0
            if "icd_names" in self.svc_df.columns and "icd_codes" in self.svc_df.columns:
                for idx, row in self.svc_df.iterrows():
                    core_code = row.get("核心码", "")
                    core_name = row.get("核心名称", "")
                    comp_code = row.get("综合码", "") if "综合码" in row else ""
                    comp_name = row.get("综合名称", "") if "综合名称" in row else ""
                    icd_names = row.get("icd_names", [])
                    icd_codes = row.get("icd_codes", [])
                    if not isinstance(icd_names, list) or not icd_names:
                        continue
                    for i, icd_name in enumerate(icd_names):
                        if not icd_name or str(icd_name) == str(core_name):
                            continue
                        structured_icd = self._structure_treatment_name(str(icd_name))
                        self.svc_structured.append({
                            "code": str(core_code),
                            "name": str(icd_name),
                            "comprehensive_code": str(comp_code) if pd.notna(comp_code) else "",
                            "comprehensive_name": str(comp_name) if pd.notna(comp_name) else "",
                            "structured": structured_icd,
                            "match_source": "icd",
                            "icd_code": str(icd_codes[i]) if i < len(icd_codes) else "",
                        })
                        icd_count += 1

            print(f"  展开后匹配条目: {len(self.svc_structured)} 条（核心+综合+ICD名称, ICD新增{icd_count}条）")
        else:
            raise FileNotFoundError(f"诊疗目录不存在: {self.svc_catalog_path}")

        # 加载药品目录
        if _loader.med_df is not None:
            self.med_df = _loader.med_df
            print(f"  药品目录: {len(self.med_df)} 条")

            # 构建药品匹配列表（包含核心名称和综合名称）
            self.med_entries = []  # 存储完整信息用于匹配
            for _, row in self.med_df.iterrows():
                core_code = row.get("核心码", "")
                core_name = row.get("核心名称", "")
                comp_code = row.get("综合码", "") if "综合码" in row else ""
                comp_name = row.get("综合名称", "") if "综合名称" in row else ""

                if pd.notna(core_name) and core_name:
                    self.med_entries.append({
                        "core_code": str(core_code),
                        "core_name": str(core_name),
                        "comp_code": str(comp_code) if pd.notna(comp_code) else "",
                        "comp_name": str(comp_name) if pd.notna(comp_name) else "",
                        "match_name": str(core_name),
                        "match_source": "core"
                    })

                if pd.notna(comp_name) and comp_name and str(comp_name) != str(core_name):
                    self.med_entries.append({
                        "core_code": str(core_code),
                        "core_name": str(core_name),
                        "comp_code": str(comp_code) if pd.notna(comp_code) else "",
                        "comp_name": str(comp_name) if pd.notna(comp_name) else "",
                        "match_name": str(comp_name),
                        "match_source": "comprehensive"
                    })

            self.med_names = [e["match_name"] for e in self.med_entries]
            print(f"  展开后匹配条目: {len(self.med_entries)} 条（核心+综合名称）")
        else:
            raise FileNotFoundError(f"药品目录不存在: {self.med_catalog_path}")

    def _init_embeddings(self):
        """初始化embedding模型和向量索引"""
        if not EMBEDDING_AVAILABLE:
            print("【警告】embedding不可用，将使用关键词匹配")
            return

        print("【初始化】加载embedding模型...")

        # 平台感知的本地模型加载策略
        if platform.system() == "Windows":
            # Windows: 直接使用本地目录路径
            local_model_path = r"D:\models\bge-small-zh"
            if os.path.exists(local_model_path):
                local_cache_folders = [(local_model_path, None)]  # (model_id, cache_folder)
            else:
                local_cache_folders = []
        else:
            # Linux: 通过 cache_folder 让 SentenceTransformer 自动解析 HF cache 格式
            local_cache_folders = []
            for cache_dir in [
                "/opt/gdparse/src/cache/sentence_transformers",
                os.path.expanduser("~/.cache/huggingface/hub"),
            ]:
                model_dir = os.path.join(cache_dir, "models--BAAI--bge-small-zh")
                if os.path.isdir(model_dir):
                    local_cache_folders.append(("BAAI/bge-small-zh", cache_dir))

        # 国产模型配置（按优先级）
        model_sources = [
            ("local", None, "本地模型"),
            ("modelscope", "AI-ModelScope/bge-small-zh", "ModelScope(国产平台)"),
            ("modelscope_alt", "iic/nlp_corom_sentence-embedding_chinese-base", "ModelScope备用"),
            ("hf_mirror", "BAAI/bge-small-zh", "HF-Mirror镜像"),
        ]

        for source_type, model_id, source_name in model_sources:
            try:
                if source_type == "local":
                    if not local_cache_folders:
                        print(f"  本地模型缓存不存在，跳过")
                        continue
                    for local_model_id, local_cache_folder in local_cache_folders:
                        try:
                            if local_cache_folder:
                                print(f"  尝试从本地缓存加载: {local_cache_folder}")
                            else:
                                print(f"  尝试从本地加载: {local_model_id}")
                            # 临时设置离线模式，防止访问 HuggingFace Hub
                            old_transformers = os.environ.get('TRANSFORMERS_OFFLINE')
                            os.environ['TRANSFORMERS_OFFLINE'] = '1'
                            try:
                                kwargs = {
                                    "local_files_only": True,
                                    "device": "cpu",
                                }
                                if local_cache_folder:
                                    kwargs["cache_folder"] = local_cache_folder
                                self.embedding_model = SentenceTransformer(
                                    local_model_id, **kwargs
                                )
                            finally:
                                # 恢复环境变量
                                if old_transformers is None:
                                    os.environ.pop('TRANSFORMERS_OFFLINE', None)
                                else:
                                    os.environ['TRANSFORMERS_OFFLINE'] = old_transformers
                            print(f"  ✅ 本地模型加载成功（离线模式）")
                            break
                        except Exception as e:
                            print(f"    ❌ 本地加载失败: {e}")
                            continue
                    else:
                        # 所有本地路径都失败
                        continue
                    break  # 成功加载，跳出外层循环

                elif source_type.startswith("modelscope"):
                    # ModelScope 国产平台
                    print(f"  尝试从 {source_name} 加载: {model_id}")
                    try:
                        from modelscope import snapshot_download
                        model_dir = snapshot_download(model_id, cache_dir=self.cache_dir)
                        self.embedding_model = SentenceTransformer(model_dir)
                        print(f"  ✅ ModelScope模型加载成功")
                        break
                    except ImportError:
                        print(f"    modelscope未安装，尝试安装: pip install modelscope")
                        continue

                elif source_type == "hf_mirror":
                    # HF Mirror 镜像
                    print(f"  尝试从 {source_name} 加载: {model_id}")
                    os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'
                    os.environ['HF_HUB_DISABLE_SYMLINKS_WARNING'] = '1'
                    cache_folder = os.path.join(self.cache_dir, "sentence_transformers")
                    self.embedding_model = SentenceTransformer(model_id, cache_folder=cache_folder)
                    print(f"  ✅ HF-Mirror模型加载成功")
                    break

            except Exception as e:
                print(f"    ❌ 失败: {e}")
                continue
        else:
            print(f"  ⚠️ 所有模型源都失败，将使用关键词匹配（无需模型）")
            return

        # 检查缓存或创建索引
        self._build_or_load_index()

    def _build_or_load_index(self):
        """构建或加载向量索引"""
        svc_cache = os.path.join(self.cache_dir, "svc_index.faiss")
        med_cache = os.path.join(self.cache_dir, "med_index.faiss")
        vectors_cache = os.path.join(self.cache_dir, "svc_vectors.pkl")

        # 尝试加载缓存
        if os.path.exists(svc_cache) and os.path.exists(vectors_cache):
            try:
                print("【初始化】加载缓存的向量索引...")
                self.svc_index = faiss.read_index(svc_cache) if FAISS_AVAILABLE else None
                with open(vectors_cache, 'rb') as f:
                    self.svc_vectors = pickle.load(f)
                print(f"  已加载 {self.svc_index.ntotal if self.svc_index else 0} 条诊疗索引")
                return
            except Exception as e:
                print(f"  加载缓存失败: {e}，重新构建")

        # 构建索引
        print("【初始化】构建向量索引...")

        # 诊疗目录向量
        svc_names = [s["name"] for s in self.svc_structured]
        print(f"  正在编码 {len(svc_names)} 条诊疗项目...")
        self.svc_vectors = self.embedding_model.encode(svc_names, show_progress_bar=True)

        if FAISS_AVAILABLE:
            # 创建FAISS索引
            dim = self.svc_vectors.shape[1]
            self.svc_index = faiss.IndexFlatIP(dim)  # 内积索引（用于余弦相似度）

            # 归一化向量（使内积=余弦相似度）
            faiss.normalize_L2(self.svc_vectors)
            self.svc_index.add(self.svc_vectors)

            # 保存缓存（FAISS不支持中文路径，使用临时英文路径）
            try:
                faiss.write_index(self.svc_index, svc_cache)
            except RuntimeError as e:
                if "No such file or directory" in str(e):
                    # 中文路径问题，使用临时目录
                    import tempfile
                    import shutil
                    temp_dir = tempfile.mkdtemp(prefix="faiss_")
                    temp_cache = os.path.join(temp_dir, "svc_index.faiss")
                    faiss.write_index(self.svc_index, temp_cache)
                    shutil.move(temp_cache, svc_cache)
                    os.rmdir(temp_dir)
                else:
                    raise

            with open(vectors_cache, 'wb') as f:
                pickle.dump(self.svc_vectors, f)

            print(f"  索引构建完成，维度: {dim}")
        else:
            # 无FAISS时使用暴力搜索
            print("  使用暴力搜索模式（无FAISS）")

    def _init_reranker(self):
        """初始化 Cross-Encoder Reranker 模型"""
        if not RERANKER_AVAILABLE:
            print("【初始化】Reranker不可用，将使用规则评分")
            return

        print(f"【初始化】加载Reranker模型 {self.RERANKER_MODEL_NAME} ...")
        try:
            import torch
            cuda_available = torch.cuda.is_available()

            # 查找本地 Reranker 快照，避免 huggingface_hub 联网解析
            reranker_model_id = self.RERANKER_MODEL_NAME
            reranker_base = os.path.expanduser(
                "~/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/snapshots"
            )
            if os.path.isdir(reranker_base):
                snapshots = sorted(os.listdir(reranker_base))
                if snapshots:
                    reranker_model_id = os.path.join(reranker_base, snapshots[-1])
                    print(f"  使用本地快照: {reranker_model_id}")

            if reranker_model_id == self.RERANKER_MODEL_NAME:
                print(f"  ⚠️ 本地Reranker快照不存在，将从Hub加载（可能触发联网）")

            # v3.10.7: 在 v3.10.6 GPU 加载基础上加入 OOM 防护：
            # 1. batch_size=128 默认 + max_length=512 在 sglang 共享 GPU (剩 ~2GB free) 时
            #    forward activation memory ~5GB → OOM → PyTorch 静默 fallback CPU。
            # 2. 减小 batch_size=8 + max_length=256 → activation memory 缩 32× 到 ~150MB ✓。
            # 3. init 后 empty_cache 释放 fp32→fp16 转换的临时 buffer。
            # 4. 实测 GPU fp16 batch=8/max=256: 5850 pairs / 8 = 731 batches × ~10ms = ~7 秒。
            if cuda_available:
                try:
                    self.reranker = FlagReranker(
                        reranker_model_id,
                        use_fp16=True,
                        devices=["cuda:0"],
                        batch_size=8,
                        max_length=256,
                    )
                    # 手动迁移到 GPU + fp16（FlagEmbedding 1.3.5 init 参数本身无效）
                    self.reranker.model = self.reranker.model.to("cuda:0").half()
                    import torch as _torch
                    _torch.cuda.empty_cache()  # 释放 fp32 转换残留 buffer
                    free_mb = _torch.cuda.mem_get_info()[0] / 1024 / 1024
                    actual_dev = next(self.reranker.model.parameters()).device
                    actual_dt = next(self.reranker.model.parameters()).dtype
                    print(f"  ✅ Reranker 加载完成 (device={actual_dev}, dtype={actual_dt}, "
                          f"batch=8/max=256, GPU 剩余 {free_mb:.0f}MB)")
                except Exception as gpu_err:
                    print(f"  ⚠️ Reranker GPU 加载失败 ({type(gpu_err).__name__}: {gpu_err})，回退 CPU")
                    self.reranker = FlagReranker(
                        reranker_model_id, use_fp16=False,
                        batch_size=8, max_length=256,
                    )
                    print(f"  ✅ Reranker fallback 加载完成 (CPU, batch=8/max=256)")
            else:
                self.reranker = FlagReranker(
                    reranker_model_id, use_fp16=False,
                    batch_size=8, max_length=256,
                )
                print(f"  ✅ Reranker 加载完成 (CPU, 无 CUDA, batch=8/max=256)")
        except Exception as e:
            print(f"  ⚠️ Reranker加载失败: {e}，将使用规则评分")
            self.reranker = None

    def _rerank(self, query: str, candidate_names: List[str]) -> List[float]:
        """
        使用 Cross-Encoder 对候选项进行精排

        :param query: 查询文本
        :param candidate_names: 候选名称列表
        :return: Sigmoid 激活后的概率值列表 [0, 1]
        """
        if self.reranker is None or not candidate_names:
            return [0.0] * len(candidate_names)

        pairs = [[query, name] for name in candidate_names]
        # compute_score 返回 logit 分数
        scores = self.reranker.compute_score(pairs, normalize=False)
        if not isinstance(scores, list):
            scores = [scores]

        # Sigmoid 激活：logit → 概率 [0, 1]
        import math
        sigmoid_scores = []
        for s in scores:
            try:
                sigmoid_scores.append(1.0 / (1.0 + math.exp(-float(s))))
            except (OverflowError, ValueError):
                sigmoid_scores.append(0.0 if float(s) < 0 else 1.0)

        return sigmoid_scores

    def _classify_item_type(self, treatment_name: str, treatment_type: str = "",
                            item_category: str = "", department: str = "") -> str:
        """
        判断项目类型，用于选择动态权重矩阵

        :return: "手术类" / "检查类" / "药品类" / "支持类"
        """
        if treatment_type == "药品" or item_category == "药品":
            return "药品类"

        # 手术类关键词
        surgery_kws = ["切除", "清扫", "根治", "修复", "重建", "吻合", "移植",
                       "造口", "引流", "固定", "松解", "结扎", "缝合"]
        if any(kw in treatment_name for kw in surgery_kws):
            return "手术类"

        # 检查类关键词
        check_kws = ["检查", "检测", "检验", "测定", "化验", "监测", "筛查",
                      "评估", "诊断", "镜检", "造影", "扫描", "活检", "穿刺"]
        if any(kw in treatment_name for kw in check_kws):
            return "检查类"

        # 支持/聚合类关键词
        support_kws = ["常规", "全套", "综合", "护理", "康复", "营养", "对症"]
        if any(kw in treatment_name for kw in support_kws):
            return "支持类"

        # 默认按科室推断
        if department in ("检验科", "病理科", "影像科", "功能检查"):
            return "检查类"

        return "手术类"  # 默认

    def _get_dynamic_weights(self, item_type: str) -> Dict[str, float]:
        """获取动态权重配比"""
        return self.DYNAMIC_WEIGHT_MATRIX.get(item_type, self.DYNAMIC_WEIGHT_MATRIX["手术类"])

    def _structure_treatment_name(self, name: str) -> StructuredName:
        """
        将治疗名称拆解为结构化字段

        抽取逻辑：
        1. 医学类别：匹配影像科、眼科等专业领域（新增）
        2. 入路：匹配腹腔镜、内镜等关键词
        3. 主术式：匹配切除、清扫等动作关键词
        4. 范围：全、部分、单侧/双侧等
        5. 部位：剩余部分或特定模式匹配
        """
        structured = StructuredName(raw_name=name)
        remaining = name

        # Step 1: 抽取医学类别（新增 - 用于区分不同专业领域）
        # 优先匹配最长的关键词，避免"眼"匹配到"眼科"前被"眼底"干扰
        category_matches = []
        for category, keywords in self.MEDICAL_CATEGORY_KEYWORDS.items():
            for kw in sorted(keywords, key=len, reverse=True):
                if kw in name:
                    category_matches.append((category, kw, len(kw)))
                    break

        # 选择匹配到的最长关键词的类别
        if category_matches:
            category_matches.sort(key=lambda x: x[2], reverse=True)
            structured.medical_category = category_matches[0][0]

        # Step 3: 抽取入路
        for approach, keywords in self.APPROACH_KEYWORDS.items():
            for kw in keywords:
                if kw in remaining:
                    structured.approach = approach
                    remaining = remaining.replace(kw, "")
                    break
            if structured.approach:
                break

        # Step 4: 抽取范围
        for scope, keywords in self.SCOPE_KEYWORDS.items():
            for kw in keywords:
                if kw in remaining:
                    structured.scope = scope
                    remaining = remaining.replace(kw, "")
                    break
            if structured.scope:
                break

        # Step 5: 抽取主术式（按优先级）
        # 优先匹配长的、具体的词
        sorted_actions = sorted(self.ACTION_KEYWORDS, key=len, reverse=True)
        for action in sorted_actions:
            if action in remaining:
                structured.main_action = action
                remaining = remaining.replace(action, "")
                break

        # Step 6: 抽取部位（清理后的剩余部分）
        # 移除常见连接词和修饰词
        cleaned = remaining.replace("术", "").replace("式", "").replace("下", "")
        cleaned = cleaned.replace("的", "").replace("性", "").replace("后", "")
        cleaned = cleaned.strip(" ").strip("、").strip("-")

        if cleaned:
            structured.body_part = cleaned

        return structured

    def _extract_specific_items_from_context(self, treatment_name: str,
                                             guide_reference: str = "",
                                             treatment_purpose: str = "") -> List[str]:
        """
        从指南依据中提取具体的检查/治疗项目（解决"常规检查"等宽泛描述问题）

        示例：
        - "实验室常规检查" + "包括血常规、肝肾功能、甲状腺功能"
          → ["血常规", "肝功能", "肾功能", "甲状腺功能"]

        :return: 提取的具体项目列表，如果不是宽泛描述则返回空列表
        """
        # 宽泛检查关键词（需要拆分的描述）
        VAGUE_CHECK_KEYWORDS = [
            "常规", "全套", "全面", "系列", "套餐", "组合", "筛查", "体检",
            "实验室检查", "辅助检查", "术前检查", "入院检查"
        ]

        # 检测是否为宽泛描述
        is_vague = any(kw in treatment_name for kw in VAGUE_CHECK_KEYWORDS)
        if not is_vague:
            return []

        # 常见检查项目名称（用于从文本中匹配）
        # 格式: (关键词, 标准化名称)
        COMMON_CHECK_ITEMS = [
            # 血液检查
            ("血常规", "血常规"),
            ("血生化", "血生化"),
            ("肝肾功能", "肝肾功能"),
            ("肝功能", "肝功能"),
            ("肾功能", "肾功能"),
            ("电解质", "电解质"),
            ("血糖", "血糖"),
            ("血脂", "血脂"),
            ("凝血功能", "凝血功能"),
            ("凝血", "凝血功能"),
            ("血沉", "血沉"),
            ("C反应蛋白", "C反应蛋白"),
            ("CRP", "C反应蛋白"),
            ("降钙素原", "降钙素原"),
            ("PCT", "降钙素原"),
            ("甲状腺功能", "甲状腺功能"),
            ("甲功", "甲状腺功能"),
            ("甲状腺激素", "甲状腺功能"),
            ("性激素", "性激素"),
            ("肿瘤标志物", "肿瘤标志物"),
            ("免疫指标", "免疫指标"),
            # 尿液检查
            ("尿常规", "尿常规"),
            ("尿生化", "尿生化"),
            ("尿蛋白", "尿蛋白"),
            ("尿微量白蛋白", "尿微量白蛋白"),
            # 粪便检查
            ("便常规", "便常规"),
            ("粪便常规", "粪便常规"),
            ("便潜血", "便潜血"),
            ("粪便潜血", "粪便潜血"),
            # 影像检查
            ("超声", "超声"),
            ("B超", "超声"),
            ("CT", "CT"),
            ("MRI", "MRI"),
            ("核磁", "MRI"),
            ("X线", "X线"),
            ("X光", "X线"),
            ("造影", "造影"),
            # 功能检查
            ("心电图", "心电图"),
            ("心超", "超声心动图"),
            ("超声心动图", "超声心动图"),
            ("肺功能", "肺功能"),
            ("脑电图", "脑电图"),
            ("肌电图", "肌电图"),
            # 其他常见检查
            ("血压", "血压"),
            ("血糖监测", "血糖监测"),
            ("血气分析", "血气分析"),
            ("病理活检", "病理活检"),
            ("细胞学检查", "细胞学检查")
        ]

        # 合并所有文本内容
        full_text = f"{treatment_name} {guide_reference} {treatment_purpose}"

        # 提取匹配的具体项目
        found_items = []
        for keyword, standard_name in COMMON_CHECK_ITEMS:
            if keyword in full_text:
                found_items.append(standard_name)

        # 去重并保持顺序
        seen = set()
        unique_items = []
        for item in found_items:
            if item not in seen:
                seen.add(item)
                unique_items.append(item)

        # 调试输出
        if unique_items:
            print(f"      [项目提取] 从文本中提取到: {unique_items}")

        return unique_items

    def _semantic_recall(self, enhanced_query: str, original_name: str = "", top_k: int = None) -> List[Tuple[int, float]]:
        """
        语义召回：返回TopK候选的索引和相似度

        :param enhanced_query: 增强后的查询文本（包含指南依据等上下文）
        :param original_name: 原始治疗名称（用于关键词召回降级）
        :param top_k: 返回数量，默认使用 RECALL_TOP_K (50)
        :return: [(索引, 相似度), ...]
        """
        if top_k is None:
            top_k = self.RECALL_TOP_K

        if self.embedding_model is None:
            # 无embedding时使用简单关键词匹配（使用原始名称）
            query_for_keyword = original_name if original_name else enhanced_query
            return self._keyword_recall(query_for_keyword, top_k)

        # 编码增强后的查询（包含指南依据上下文）
        query_vector = self.embedding_model.encode([enhanced_query])

        if FAISS_AVAILABLE and self.svc_index is not None:
            # FAISS搜索
            faiss.normalize_L2(query_vector)
            scores, indices = self.svc_index.search(query_vector, top_k)
            return [(int(idx), float(score)) for idx, score in zip(indices[0], scores[0])]
        else:
            # 暴力搜索（计算所有余弦相似度）
            from sklearn.metrics.pairwise import cosine_similarity
            similarities = cosine_similarity(query_vector, self.svc_vectors)[0]
            top_indices = np.argsort(similarities)[::-1][:top_k]
            return [(int(idx), float(similarities[idx])) for idx in top_indices]

    def _keyword_recall(self, query: str, top_k: int = 20) -> List[Tuple[int, float]]:
        """
        关键词召回（备用方案 - 无embedding时使用）

        使用简单的字符串包含关系计算匹配度
        返回归一化的相似度分数（0-1范围），与语义召回保持一致
        """
        query_structured = self._structure_treatment_name(query)

        scores = []
        for idx, item in enumerate(self.svc_structured):
            score = 0
            catalog_name = item["name"]
            catalog_structured = item["structured"]

            # 主术式匹配（权重最高）
            if query_structured.main_action:
                if query_structured.main_action == catalog_structured.main_action:
                    score += 40
                elif query_structured.main_action in catalog_name:
                    score += 20

            # 部位匹配
            if query_structured.body_part:
                if query_structured.body_part == catalog_structured.body_part:
                    score += 30
                elif query_structured.body_part in catalog_name:
                    score += 15
                elif catalog_structured.body_part and catalog_structured.body_part in query:
                    score += 10

            # 范围匹配
            if query_structured.scope:
                if query_structured.scope == catalog_structured.scope:
                    score += 20
                elif query_structured.scope in catalog_name:
                    score += 10

            # 入路匹配
            if query_structured.approach:
                if query_structured.approach == catalog_structured.approach:
                    score += 10
                elif query_structured.approach in catalog_name:
                    score += 5

            # 医学类别匹配（新增 - 用于区分不同专业领域）
            if query_structured.medical_category and catalog_structured.medical_category:
                if query_structured.medical_category == catalog_structured.medical_category:
                    score += 25  # 类别一致给予较高权重
                else:
                    score -= 15  # 类别不匹配给予惩罚（避免影像科匹配到眼科）

            # 完全包含匹配（额外奖励）
            if query in catalog_name or catalog_name in query:
                score += 25

            # 归一化到0-1范围（最高分约175，所以除以175）
            normalized_score = min(score / 175.0, 1.0)
            scores.append((idx, normalized_score))

        # 按分数排序，返回TopK
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:top_k]

    def _calculate_rule_score(self,
                              query_structured: StructuredName,
                              candidate_structured: StructuredName) -> Tuple[int, List[Dict]]:
        """
        计算规则评分

        :return: (总分, 评分明细)
        """
        score_detail = []
        total_score = 0

        # 主术式一致
        if (query_structured.main_action and candidate_structured.main_action and
            query_structured.main_action == candidate_structured.main_action):
            total_score += self.weights["main_action"]
            score_detail.append({"rule": "主术式匹配", "score": self.weights["main_action"]})

        # 部位一致（支持包含关系）
        body_part_match = False
        if query_structured.body_part and candidate_structured.body_part:
            q_part = query_structured.body_part
            c_part = candidate_structured.body_part
            if q_part == c_part or q_part in c_part or c_part in q_part:
                body_part_match = True
                total_score += self.weights["body_part"]
                score_detail.append({"rule": "部位匹配", "score": self.weights["body_part"]})

        # 范围一致
        if (query_structured.scope and candidate_structured.scope and
            query_structured.scope == candidate_structured.scope):
            total_score += self.weights["scope"]
            score_detail.append({"rule": "范围匹配", "score": self.weights["scope"]})

        # 入路一致
        if (query_structured.approach and candidate_structured.approach and
            query_structured.approach == candidate_structured.approach):
            total_score += self.weights["approach"]
            score_detail.append({"rule": "入路匹配", "score": self.weights["approach"]})

        # 医学类别一致（新增 - 用于区分不同专业领域，避免"影像学检查"匹配到"视野检查"）
        if (query_structured.medical_category and candidate_structured.medical_category and
            query_structured.medical_category == candidate_structured.medical_category):
            total_score += self.weights["medical_category"]
            score_detail.append({"rule": "医学类别匹配", "score": self.weights["medical_category"]})

        return total_score, score_detail

    def match_service(self, treatment_name: str,
                      guide_reference: str = "",
                      treatment_purpose: str = "",
                      applicable_conditions: str = "",
                      item_category: str = "",
                      department: str = "") -> MatchResult:
        """
        匹配诊疗项目

        完整流程：
        1. 结构化输入名称（结合指南依据等上下文）
        2. 检测宽泛检查描述，提取具体项目用于增强查询
        3. 语义召回Top50
        4. Cross-Encoder Reranker 精排（如果可用）
        5. 动态权重评分
        6. 决策输出

        :param treatment_name: 治疗名称
        :param guide_reference: 指南依据（用于辅助语义匹配）
        :param treatment_purpose: 治疗目的（用于辅助语义匹配）
        :param applicable_conditions: 适用条件（用于辅助语义匹配）
        :param item_category: 项目类别（来自展开模块，如"诊疗项目"/"药品"）
        :param department: 临床科室（来自展开模块，如"耳鼻喉科"/"检验科"）
        :return: MatchResult
        """
        start_time = datetime.now()

        # Step 1: 检测宽泛检查描述，提取具体项目
        specific_items = self._extract_specific_items_from_context(
            treatment_name, guide_reference, treatment_purpose
        )

        # 确定实际用于匹配的名称
        match_name = treatment_name
        if specific_items:
            # 使用第一个具体项目作为主匹配名称
            match_name = specific_items[0]
            print(f"      [宽泛检查识别] '{treatment_name}' → 使用具体项目: {match_name}")

        # Step 2: 结构化输入（使用匹配名称）
        query_structured = self._structure_treatment_name(match_name)

        # 构建增强查询文本
        enhanced_query = match_name
        context_parts = []
        if guide_reference and len(guide_reference) > 5:
            context_parts.append(guide_reference)
        if treatment_purpose and len(treatment_purpose) > 3:
            context_parts.append(treatment_purpose)
        if applicable_conditions and len(applicable_conditions) > 3:
            context_parts.append(applicable_conditions)

        # 如果有多个具体项目，构建增强查询
        if specific_items and len(specific_items) > 1:
            enhanced_query = " ".join(specific_items[:3])
        elif context_parts:
            context_text = " ".join(context_parts)
            max_context_len = min(len(context_text), 100)
            enhanced_query = f"{match_name} [上下文: {context_text[:max_context_len]}]"

        # 判断项目类型，选择动态权重
        item_type = self._classify_item_type(
            match_name, "诊疗项目", item_category, department
        )
        dynamic_w = self._get_dynamic_weights(item_type)

        # Step 3: 语义召回Top50（使用增强查询）
        recall_results = self._semantic_recall(enhanced_query, treatment_name)

        # Step 4: Cross-Encoder Reranker 精排（如果可用）
        reranker_scores = {}
        if self.reranker is not None and recall_results:
            candidate_names = []
            candidate_indices = []
            for idx, _ in recall_results:
                if idx < len(self.svc_structured):
                    candidate_names.append(self.svc_structured[idx]["name"])
                    candidate_indices.append(idx)

            if candidate_names:
                rr_scores = self._rerank(match_name, candidate_names)
                for ci, rs in zip(candidate_indices, rr_scores):
                    reranker_scores[ci] = rs

        # Step 5: 规则评分 + 动态权重整合
        candidates = []
        for idx, semantic_sim in recall_results:
            if idx >= len(self.svc_structured):
                continue

            item = self.svc_structured[idx]

            # 结构化候选
            candidate_structured = item["structured"]

            # 计算规则评分
            rule_score, score_detail = self._calculate_rule_score(
                query_structured, candidate_structured
            )

            # 计算语义评分
            if semantic_sim < 0:
                normalized_sim = (semantic_sim + 1) / 2
            else:
                normalized_sim = semantic_sim
            semantic_score = normalized_sim * self.weights["semantic_max"]

            # Reranker 分数（如果有）
            rr_score = reranker_scores.get(idx, 0.0)

            # 动态权重整合总分
            if self.reranker is not None and idx in reranker_scores:
                # 有Reranker时使用动态权重矩阵
                # 总分 = 100 * (semantic_w * reranker + dept_w * dept_match + body_w * body_match + action_w * action_match)
                dept_match = 1.0 if any(d["rule"] == "医学类别匹配" for d in score_detail) else 0.0
                body_match = 1.0 if any(d["rule"] == "部位匹配" for d in score_detail) else 0.0
                action_match = 1.0 if any(d["rule"] == "主术式匹配" for d in score_detail) else 0.0

                total_score = 100 * (
                    dynamic_w["semantic"] * rr_score +
                    dynamic_w["department"] * dept_match +
                    dynamic_w["body_part"] * body_match +
                    dynamic_w["action"] * action_match
                )
                score_detail.append({"rule": "Reranker精排", "score": round(rr_score * 100, 2)})
                score_detail.append({"rule": f"动态权重({item_type})", "score": round(total_score, 2)})
            else:
                # 无Reranker时使用传统评分
                total_score = rule_score + semantic_score

            candidate = MatchCandidate(
                code=item["code"],
                name=item["name"],
                comprehensive_code=item.get("comprehensive_code", ""),
                comprehensive_name=item.get("comprehensive_name", ""),
                structured=candidate_structured,
                semantic_similarity=float(semantic_sim),
                rule_score=rule_score,
                semantic_score=semantic_score,
                total_score=total_score,
                score_detail=score_detail,
                match_source=item.get("match_source", "core")
            )
            candidates.append(candidate)

        # 按总分排序
        candidates.sort(key=lambda x: x.total_score, reverse=True)

        # Step 6: 决策
        if not candidates:
            return self._create_empty_result(treatment_name, "诊疗项目")

        best = candidates[0]

        # 模糊检测：前两名分差<5
        flag_ambiguous = False
        if len(candidates) >= 2:
            score_diff = candidates[0].total_score - candidates[1].total_score
            flag_ambiguous = score_diff < 5

        # 构建评分明细（用于输出）
        output_score_detail = [
            {"rule": "主术式匹配", "score": self.weights["main_action"], "matched": any(d["rule"] == "主术式匹配" for d in best.score_detail)},
            {"rule": "部位匹配", "score": self.weights["body_part"], "matched": any(d["rule"] == "部位匹配" for d in best.score_detail)},
            {"rule": "范围匹配", "score": self.weights["scope"], "matched": any(d["rule"] == "范围匹配" for d in best.score_detail)},
            {"rule": "入路匹配", "score": self.weights["approach"], "matched": any(d["rule"] == "入路匹配" for d in best.score_detail)},
            {"rule": "医学类别匹配", "score": self.weights["medical_category"], "matched": any(d["rule"] == "医学类别匹配" for d in best.score_detail)},
        ]
        # 如果有Reranker评分，添加到明细
        if self.reranker is not None:
            rr_detail = [d for d in best.score_detail if d["rule"] in ("Reranker精排", f"动态权重({item_type})")]
            output_score_detail.extend(rr_detail)

        # 构建完整日志
        match_log = {
            "timestamp": start_time.isoformat(),
            "duration_ms": (datetime.now() - start_time).total_seconds() * 1000,
            "scoring_mode": "reranker+dynamic_weights" if self.reranker else "rule+semantic",
            "item_type": item_type,
            "dynamic_weights": dynamic_w if self.reranker else None,
            "input_info": {
                "original_name": treatment_name,
                "match_name": match_name,
                "treatment_purpose": treatment_purpose,
                "applicable_conditions": applicable_conditions,
                "enhanced_query": enhanced_query,
                "is_vague_check": bool(specific_items),
                "guide_reference": guide_reference,
            },
            "input_structured": {
                "main_action": query_structured.main_action,
                "body_part": query_structured.body_part,
                "scope": query_structured.scope,
                "approach": query_structured.approach,
                "medical_category": query_structured.medical_category
            },
            "top_candidates": [
                {
                    "code": c.code,
                    "name": c.name,
                    "comprehensive_code": c.comprehensive_code,
                    "comprehensive_name": c.comprehensive_name,
                    "match_source": c.match_source,
                    "semantic_similarity": c.semantic_similarity,
                    "reranker_score": reranker_scores.get(recall_results[i][0], None) if i < len(recall_results) else None,
                    "rule_score": c.rule_score,
                    "semantic_score": c.semantic_score,
                    "total_score": c.total_score,
                    "score_detail": c.score_detail
                }
                for i, c in enumerate(candidates)
            ]
        }

        # 构建显示名称（如果是宽泛检查，添加备注）
        display_name = treatment_name
        if specific_items:
            display_name = f"{treatment_name} [匹配项目:{match_name}]"

        # 查找该核心码对应的 ICD 信息
        selected_icd_codes = []
        selected_icd_names = []
        best_match_source = best.match_source
        if self.svc_df is not None and "icd_codes" in self.svc_df.columns:
            icd_rows = self.svc_df[self.svc_df["核心码"].astype(str) == str(best.code)]
            if not icd_rows.empty:
                row_icd = icd_rows.iloc[0]
                if isinstance(row_icd.get("icd_codes"), list):
                    selected_icd_codes = row_icd["icd_codes"]
                if isinstance(row_icd.get("icd_names"), list):
                    selected_icd_names = row_icd["icd_names"]

        return MatchResult(
            input_name=display_name,
            treatment_type="诊疗项目",
            selected_code=best.code,
            selected_name=best.name,
            selected_comprehensive_code=best.comprehensive_code,
            selected_comprehensive_name=best.comprehensive_name,
            total_score=best.total_score,
            semantic_similarity=best.semantic_similarity,
            rule_score=best.rule_score,
            semantic_score=best.semantic_score,
            flag_ambiguous=flag_ambiguous,
            score_detail=output_score_detail,
            top_candidates=candidates,
            match_log=match_log,
            selected_icd_codes=selected_icd_codes,
            selected_icd_names=selected_icd_names,
            match_source=best_match_source,
        )

    def _match_medicine_by_keywords(self, treatment_name: str) -> Tuple[int, float, Dict]:
        """
        使用关键词匹配药品（备用方案）

        :return: (最佳匹配索引, 相似度分数0-1, 匹配条目详情)
        """
        best_idx = 0
        best_score = 0

        for idx, entry in enumerate(self.med_entries):
            med_name = entry["match_name"]
            score = 0

            # 完全匹配
            if treatment_name == med_name:
                score = 1.0
            # 包含关系
            elif treatment_name in med_name or med_name in treatment_name:
                score = 0.8
            else:
                # 计算共同子串长度
                # 简单的字符重叠度计算
                treatment_chars = set(treatment_name)
                med_chars = set(med_name)
                if treatment_chars and med_chars:
                    intersection = treatment_chars & med_chars
                    union = treatment_chars | med_chars
                    score = len(intersection) / len(union) * 0.5

            if score > best_score:
                best_score = score
                best_idx = idx

        return best_idx, best_score, self.med_entries[best_idx] if self.med_entries else None

    def match_medicine(self, treatment_name: str) -> MatchResult:
        """
        匹配药品（简化版，主要用语义相似度）

        药品不适合"主术式/部位/范围/入路"这种结构
        主要使用语义相似度+名称匹配
        """
        start_time = datetime.now()

        if self.med_df is None:
            return self._create_empty_result(treatment_name, "药品")

        # 如果没有embedding模型，使用关键词匹配
        if self.embedding_model is None:
            best_idx, best_score, best_entry = self._match_medicine_by_keywords(treatment_name)

            semantic_score = best_score * 100

            return MatchResult(
                input_name=treatment_name,
                treatment_type="药品",
                selected_code=best_entry["core_code"] if best_entry else "",
                selected_name=best_entry["core_name"] if best_entry else "",
                selected_comprehensive_code=best_entry["comp_code"] if best_entry else "",
                selected_comprehensive_name=best_entry["comp_name"] if best_entry else "",
                total_score=semantic_score,
                semantic_similarity=best_score,
                rule_score=0,
                semantic_score=semantic_score,
                flag_ambiguous=best_score < 0.8,  # 分数低时标记模糊
                score_detail=[{"rule": "关键词相似度", "score": round(semantic_score, 2), "matched": True}],
                top_candidates=[],
                match_log={"method": "keyword_fallback", "timestamp": start_time.isoformat()}
            )

        # 药品使用纯语义匹配
        query_vector = self.embedding_model.encode([treatment_name])
        med_names = self.med_names

        if FAISS_AVAILABLE and self.med_index is not None:
            # 如果药品索引存在则使用
            faiss.normalize_L2(query_vector)
            scores, indices = self.med_index.search(query_vector, 1)
            best_idx = int(indices[0][0])
            best_score = float(scores[0][0])
        else:
            # 暴力搜索
            from sklearn.metrics.pairwise import cosine_similarity
            med_vectors = self.embedding_model.encode(med_names)
            similarities = cosine_similarity(query_vector, med_vectors)[0]
            best_idx = int(np.argmax(similarities))
            best_score = float(similarities[best_idx])

        best_entry = self.med_entries[best_idx] if best_idx < len(self.med_entries) else None

        # 计算归一化语义评分
        normalized_sim = (best_score + 1) / 2 if best_score < 0 else best_score
        semantic_score = normalized_sim * 100  # 药品总分100

        # 药品评分细则
        score_detail = [
            {"rule": "语义相似度", "score": round(semantic_score, 2), "matched": True}
        ]

        # 模糊检测（查询第二名的分差）
        flag_ambiguous = False
        if FAISS_AVAILABLE and self.med_index is not None:
            scores, _ = self.med_index.search(query_vector, 2)
            if len(scores[0]) >= 2:
                # 归一化后比较
                s1 = (scores[0][0] + 1) / 2 if scores[0][0] < 0 else scores[0][0]
                s2 = (scores[0][1] + 1) / 2 if scores[0][1] < 0 else scores[0][1]
                flag_ambiguous = (s1 - s2) * 100 < 5  # 分差<5分视为模糊

        return MatchResult(
            input_name=treatment_name,
            treatment_type="药品",
            selected_code=best_entry["core_code"] if best_entry else "",
            selected_name=best_entry["core_name"] if best_entry else "",
            selected_comprehensive_code=best_entry["comp_code"] if best_entry else "",
            selected_comprehensive_name=best_entry["comp_name"] if best_entry else "",
            total_score=semantic_score,
            semantic_similarity=best_score,
            rule_score=0,
            semantic_score=semantic_score,
            flag_ambiguous=flag_ambiguous,
            score_detail=score_detail,
            top_candidates=[],
            match_log={"method": "semantic_only", "timestamp": start_time.isoformat()}
        )

    def match(self, treatment_name: str, treatment_type: str = "诊疗项目",
              guide_reference: str = "", treatment_purpose: str = "",
              applicable_conditions: str = "",
              item_category: str = "", department: str = "") -> MatchResult:
        """
        通用匹配入口

        :param treatment_name: 治疗名称
        :param treatment_type: 类型（"诊疗项目"或"药品"）
        :param guide_reference: 指南依据（用于辅助匹配）
        :param treatment_purpose: 治疗目的（用于辅助匹配）
        :param applicable_conditions: 适用条件（用于辅助匹配）
        :param item_category: 项目类别（来自展开模块）
        :param department: 临床科室（来自展开模块）
        :return: MatchResult
        """
        if treatment_type == "药品":
            return self.match_medicine(treatment_name)
        else:
            return self.match_service(treatment_name, guide_reference=guide_reference,
                                      treatment_purpose=treatment_purpose,
                                      applicable_conditions=applicable_conditions,
                                      item_category=item_category,
                                      department=department)

    def _create_empty_result(self, treatment_name: str, treatment_type: str) -> MatchResult:
        """创建空结果（匹配失败时）"""
        return MatchResult(
            input_name=treatment_name,
            treatment_type=treatment_type,
            selected_code="",
            selected_name="",
            selected_comprehensive_code="",
            selected_comprehensive_name="",
            total_score=0,
            semantic_similarity=0,
            rule_score=0,
            semantic_score=0,
            flag_ambiguous=True,
            score_detail=[],
            top_candidates=[],
            match_log={"error": "匹配失败，目录或模型未加载"}
        )

    def to_dict(self, result: MatchResult) -> Dict:
        """将MatchResult转换为字典（用于JSON输出）"""
        return {
            "input_name": result.input_name,
            "treatment_type": result.treatment_type,
            "selected_code": result.selected_code,
            "selected_name": result.selected_name,
            "selected_comprehensive_code": result.selected_comprehensive_code,
            "selected_comprehensive_name": result.selected_comprehensive_name,
            "total_score": round(result.total_score, 2),
            "semantic_similarity": round(result.semantic_similarity, 4),
            "rule_score": result.rule_score,
            "semantic_score": round(result.semantic_score, 2),
            "flag_ambiguous": result.flag_ambiguous,
            "score_detail": result.score_detail
        }


def main():
    """测试示例"""
    print("="*70)
    print("治疗名称智能匹配器 - 测试")
    print("="*70)

    # 初始化匹配器
    matcher = TreatmentMatcher()

    # 测试案例
    test_cases = [
        ("甲状腺全切除术", "诊疗项目"),
        ("腹腔镜下盆腔淋巴结清扫术", "诊疗项目"),
        ("乳腺癌根治术", "诊疗项目"),
        ("左甲状腺素钠", "药品"),
        ("细针穿刺活检", "诊疗项目"),
    ]

    for name, ttype in test_cases:
        print(f"\n测试: {name} ({ttype})")
        print("-"*50)

        result = matcher.match(name, ttype)

        print(f"  选中编码: {result.selected_code}")
        print(f"  选中名称: {result.selected_name}")
        print(f"  总分: {result.total_score:.2f}")
        print(f"  规则分: {result.rule_score}")
        print(f"  语义分: {result.semantic_score:.2f}")
        print(f"  语义相似度: {result.semantic_similarity:.4f}")
        print(f"  模糊标记: {result.flag_ambiguous}")

        if result.score_detail:
            print("  评分明细:")
            for detail in result.score_detail:
                status = "✓" if detail.get("matched") else "✗"
                print(f"    {status} {detail['rule']}: {detail['score']}")


if __name__ == "__main__":
    main()
