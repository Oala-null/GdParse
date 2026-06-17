#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
候选列表构建器
基于疾病→目录品类硬编码映射，从 svc_all/med_all 动态筛选候选项目名称，
注入 Stage 1.5 M3-Plus prompt，将"自由生成"转变为"从候选列表中选择"。

用法:
    builder = CandidateBuilder()
    candidates = builder.build_candidates("甲状腺恶性肿瘤", "声带功能评估", "诊疗项目")
    # → ["纤维喉镜检查", "间接喉镜检查", "直达喉镜检查", ...]
"""

import os
import re
from typing import Dict, List, Optional

import pandas as pd


# ============================================================
# 目录数据加载与清洗（内存缓存单例）
# ============================================================

class CatalogLoader:
    """
    加载 svc_all + med_all，清洗核心名称中的 \\n 和首尾空白，内存缓存。
    同一进程内只读取一次 Excel。
    """

    _instance: Optional["CatalogLoader"] = None
    _svc_df: Optional[pd.DataFrame] = None
    _med_df: Optional[pd.DataFrame] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self,
                 svc_path: str = None,
                 med_path: str = None):
        # 只在首次初始化时加载
        if CatalogLoader._svc_df is not None and CatalogLoader._med_df is not None:
            return

        _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        svc_path = svc_path or os.path.join(_src_dir, "base_db", "svc_all.xlsx")
        med_path = med_path or os.path.join(_src_dir, "base_db", "med_all.xlsx")

        # 加载并清洗 svc
        svc = pd.read_excel(svc_path)
        svc["核心名称"] = svc["核心名称"].astype(str).str.replace("\n", "", regex=False).str.strip()

        # 加载 ICD 映射表并 merge 到 svc
        icd_path = os.path.join(_src_dir, "base_db", "核心码映射icd.xlsx")
        svc = self._merge_icd_mapping(svc, icd_path)

        CatalogLoader._svc_df = svc

        # 加载并清洗 med
        med = pd.read_excel(med_path)
        med["核心名称"] = med["核心名称"].astype(str).str.replace("\n", "", regex=False).str.strip()
        CatalogLoader._med_df = med

    @staticmethod
    def _merge_icd_mapping(svc: pd.DataFrame, icd_path: str) -> pd.DataFrame:
        """
        加载 核心码映射icd.xlsx，聚合后 LEFT JOIN 到 svc_df。
        映射表不存在时降级：打印警告，svc_df 加空列表列，不抛异常。
        """
        original_len = len(svc)

        if not os.path.exists(icd_path):
            print(f"【CatalogLoader】警告: ICD 映射表不存在 ({icd_path})，跳过 ICD 展开")
            svc["icd_codes"] = [[] for _ in range(len(svc))]
            svc["icd_names"] = [[] for _ in range(len(svc))]
            return svc

        icd_df = pd.read_excel(icd_path)

        # 清洗浮点 core_cd → 字符串（去 .0）
        icd_df["core_cd"] = icd_df["core_cd"].apply(
            lambda x: str(int(x)) if pd.notna(x) and isinstance(x, float) else str(x)
        )
        icd_df["proc_code"] = icd_df["proc_code"].astype(str).str.strip()
        icd_df["proc_name"] = icd_df["proc_name"].astype(str).str.strip()

        # 按 (proc_code, proc_name) 去重后，按 core_cd 聚合为 list
        icd_dedup = icd_df.drop_duplicates(subset=["core_cd", "proc_code", "proc_name"])
        icd_agg = icd_dedup.groupby("core_cd").agg(
            icd_codes=("proc_code", list),
            icd_names=("proc_name", list),
        ).reset_index()

        # 确保 svc 的核心码为字符串
        svc["核心码_str"] = svc["核心码"].astype(str).str.strip()

        # LEFT JOIN
        merged = svc.merge(icd_agg, left_on="核心码_str", right_on="core_cd", how="left")
        merged.drop(columns=["核心码_str", "core_cd"], inplace=True)

        # 无映射行填充空列表
        merged["icd_codes"] = merged["icd_codes"].apply(lambda x: x if isinstance(x, list) else [])
        merged["icd_names"] = merged["icd_names"].apply(lambda x: x if isinstance(x, list) else [])

        assert len(merged) == original_len, (
            f"ICD merge 后行数变化: {original_len} → {len(merged)}，可能存在一对多问题"
        )

        icd_covered = (merged["icd_codes"].str.len() > 0).sum()
        print(f"【CatalogLoader】ICD 映射加载完成: {len(icd_agg)} 个核心码有映射，"
              f"svc 覆盖 {icd_covered}/{original_len} ({icd_covered/original_len*100:.1f}%)")

        return merged

    @property
    def svc_df(self) -> pd.DataFrame:
        return CatalogLoader._svc_df

    @property
    def med_df(self) -> pd.DataFrame:
        return CatalogLoader._med_df


# ============================================================
# 疾病 → 目录品类 硬编码映射
# ============================================================

# 每个规则:
#   keywords: 匹配治疗项名称的正则
#   level:    目录筛选层级（"二级目录" / "三级目录"）
#   categories: 筛选值列表

DISEASE_CATALOG_MAP: Dict[str, Dict] = {
    "甲状腺恶性肿瘤": {
        "svc_rules": [
            # 手术类（甲状腺切除、根治术等）
            {
                "keywords": r"切除|手术|清扫|根治",
                "level": "二级目录",
                "categories": ["内分泌系统手术", "麻醉"],
            },
            # 淋巴结清扫
            {
                "keywords": r"淋巴",
                "level": "二级目录",
                "categories": ["造血及淋巴系统手术", "内分泌系统手术"],
            },
            # 超声检查
            {
                "keywords": r"超声|B超",
                "level": "二级目录",
                "categories": ["彩色多普勒超声检查", "B超"],
            },
            # CT / MRI
            {
                "keywords": r"CT|MRI|磁共振|断层|影像",
                "level": "二级目录",
                "categories": ["X线计算机体层（CT）扫描", "磁共振扫描（MRI）"],
            },
            # 穿刺活检
            {
                "keywords": r"穿刺|活检",
                "level": "二级目录",
                "categories": [
                    "内分泌系统手术",
                    "组织病理学检查与诊断",
                    "细胞病理学检查与诊断",
                ],
            },
            # 冰冻 / 病理
            {
                "keywords": r"冰冻|病理",
                "level": "二级目录",
                "categories": [
                    "冰冻切片与快速石蜡切片检查与诊断",
                    "组织病理学检查与诊断",
                    "细胞病理学检查与诊断",
                    "特殊染色诊断技术",
                ],
            },
            # 喉 / 声带评估
            {
                "keywords": r"喉|声带",
                "level": "三级目录",
                "categories": ["咽喉部诊疗"],
            },
            # 放射性碘 / 核素治疗
            {
                "keywords": r"碘|放射|核素|131I|RAI",
                "level": "二级目录",
                "categories": ["核素内照射治疗", "核素功能检查", "伽玛照相"],
            },
            # 甲状腺功能检验
            {
                "keywords": r"甲状腺功能|甲功|TSH|T3|T4|甲状腺激素|降钙素|甲状旁腺",
                "level": "三级目录",
                "categories": ["激素测定", "自身免疫病的实验诊断"],
            },
            # 实验室常规检查（检验聚合类）
            {
                "keywords": r"检验|化验|血常规|血液|肝功|肾功|凝血|生化|常规检查|实验室",
                "level": "二级目录",
                "categories": [
                    "临床检验",
                    "临床化学检查",
                    "临床血液学检查",
                    "临床免疫学检查",
                ],
            },
        ],
        "med_rules": [
            # 甲状腺药品（TSH抑制、碘剂等）
            {
                "keywords": r"甲状腺|TSH|碘|抑制治疗",
                "level": "二级目录",
                "categories": ["甲状腺治疗用药", "垂体和下丘脑激素及类似物", "诊断用药"],
            },
            # 镇痛 / 止痛
            {
                "keywords": r"止痛|镇痛|疼痛",
                "level": "一级目录",
                "categories": ["神经系统药物"],
            },
            # 抗肿瘤 / 靶向
            {
                "keywords": r"抗肿瘤|化疗|靶向|免疫治疗",
                "level": "一级目录",
                "categories": ["抗肿瘤药及免疫调节剂"],
            },
        ],
    },
}


# ============================================================
# 候选列表构建器
# ============================================================

class CandidateBuilder:
    """
    根据疾病 + 治疗项名称 + 治疗类型，从 svc_all / med_all 中
    筛选出候选项目的清洗后核心名称列表。
    """

    def __init__(self,
                 svc_path: str = None,
                 med_path: str = None):
        self.loader = CatalogLoader(svc_path=svc_path, med_path=med_path)

    def build_candidates(self,
                         disease_name: str,
                         treatment_name: str,
                         treatment_type: str = "诊疗项目") -> List[str]:
        """
        构建候选列表。

        :param disease_name: 疾病名称（需在 DISEASE_CATALOG_MAP 中存在）
        :param treatment_name: 治疗项名称（用于关键词匹配）
        :param treatment_type: 治疗类型（诊疗项目 / 药品）
        :return: 排序去重的标准名称列表；疾病不在映射中则返回空列表
        """
        mapping = DISEASE_CATALOG_MAP.get(disease_name)
        if mapping is None:
            return []

        # 根据治疗类型决定使用 svc 还是 med 规则
        if treatment_type == "药品":
            rules = mapping.get("med_rules", [])
            df = self.loader.med_df
            level_col_map = {
                "一级目录": "一级目录",
                "二级目录": "二级目录",
                "三级目录": "三级目录",
                "四级目录": "四级目录",
            }
        else:
            rules = mapping.get("svc_rules", [])
            df = self.loader.svc_df
            level_col_map = {
                "二级目录": "二级目录",
                "三级目录": "三级目录",
            }

        # 匹配关键词规则
        matched_categories: List[tuple] = []  # [(level_col, category_value), ...]
        for rule in rules:
            if re.search(rule["keywords"], treatment_name, re.IGNORECASE):
                level = rule["level"]
                col = level_col_map.get(level)
                if col and col in df.columns:
                    for cat in rule["categories"]:
                        matched_categories.append((col, cat))

        if not matched_categories:
            return []

        # 从 DataFrame 中筛选
        mask = pd.Series(False, index=df.index)
        for col, cat in matched_categories:
            mask = mask | (df[col] == cat)

        names = df.loc[mask, "核心名称"].dropna().unique().tolist()

        # 排序去重
        return sorted(set(names))
