#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
旧格式兼容层
v2 → v3.0 展开层包装 + v3 → v4 自由章节转换（串联执行）
"""

import logging
from typing import Dict, List

logger = logging.getLogger(__name__)


def normalize_treatment(item: dict) -> dict:
    """
    v2 治疗项无展开层时，将自身包装为虚拟展开项。
    v3.0 格式（已有展开项目）不做修改。
    """
    if "展开项目" not in item or not item["展开项目"]:
        item["展开项目"] = [{
            "展开名称": item.get("治疗名称", ""),
            "医保核心编码": item.get("医保核心编码", ""),
            "医保核心名称": item.get("医保核心名称", ""),
            "匹配置信度": item.get("匹配评分", 0) or (item.get("语义相似度", 0) * 100),
            "matched": True,
            "项目类别": item.get("治疗类型", ""),
            "必要性": item.get("实施级别", "常规"),
            "展开理由": "原始匹配项（v2格式自动转换）",
        }]
    return item


def _normalize_v2_to_v3(data: dict) -> dict:
    """v2→v3: 为所有治疗项补全展开层（仅对旧章节结构生效）"""
    surgical = data.get("围手术期治疗方案", {})
    for phase_key in ("术前治疗", "术中治疗", "术后治疗"):
        phase = surgical.get(phase_key, {})
        for item in phase.get("治疗措施", []):
            normalize_treatment(item)

    non_surgical = data.get("非手术治疗方案", {})
    for item in non_surgical.get("治疗措施", []):
        normalize_treatment(item)

    return data


def _normalize_v3_to_v4(data: dict) -> dict:
    """
    v3→v4: 旧章节结构（围手术期+非手术）→ 治疗章节数组。
    已有 治疗章节 的数据跳过。

    v3.10 起：转换时按老固定章节名注入 `路径类型`（手术操作/非手术操作），
    并打 `_legacy_path_type=True` 标记，给下游 rebuild 用以标 path_type_source="legacy"。
    """
    if "治疗章节" in data and isinstance(data["治疗章节"], list):
        return data  # 已是新格式

    if "围手术期治疗方案" not in data and "非手术治疗方案" not in data:
        return data  # 无旧结构可转换

    chapters = []

    # 围手术期三阶段 → 独立章节，注入路径类型=手术操作
    surgical = data.get("围手术期治疗方案", {})
    for phase_key in ("术前治疗", "术中治疗", "术后治疗"):
        phase = surgical.get(phase_key, {})
        treatments = phase.get("治疗措施", [])
        if not treatments:
            continue  # 跳过空章节
        # 治疗措施补默认覆盖字段（无覆盖，沿用章节路径）
        for t in treatments:
            if "路径类型覆盖" not in t:
                t["路径类型覆盖"] = None
            if "路径覆盖理由" not in t:
                t["路径覆盖理由"] = ""
        chapters.append({
            "章节名称": phase_key,
            "适用条件": phase.get("适用条件", ""),
            "路径类型": "手术操作",
            "路径归属理由": f"(legacy) 围手术期治疗方案{phase_key}章节",
            "_legacy_path_type": True,
            "治疗措施": treatments,
        })

    # 非手术治疗 → 独立章节，注入路径类型=非手术操作
    non_surgical = data.get("非手术治疗方案", {})
    non_treatments = non_surgical.get("治疗措施", [])
    if non_treatments:
        for t in non_treatments:
            if "路径类型覆盖" not in t:
                t["路径类型覆盖"] = None
            if "路径覆盖理由" not in t:
                t["路径覆盖理由"] = ""
        chapters.append({
            "章节名称": "非手术治疗",
            "适用条件": non_surgical.get("适用人群说明", ""),
            "路径类型": "非手术操作",
            "路径归属理由": "(legacy) 非手术治疗方案章节",
            "_legacy_path_type": True,
            "治疗措施": non_treatments,
        })

    data["治疗章节"] = chapters

    # 清理旧 key
    data.pop("围手术期治疗方案", None)
    data.pop("非手术治疗方案", None)

    # 清理治疗方案总览中的旧字段
    overview = data.get("治疗方案总览", {})
    overview.pop("是否涉及手术治疗", None)
    overview.pop("是否涉及非手术治疗", None)

    logger.info(f"兼容层: 旧章节结构已转换为 {len(chapters)} 个治疗章节 (注入路径类型=legacy)")
    return data


def normalize_graph_data(data: dict) -> dict:
    """
    串联执行两层兼容转换:
    v2→v3（展开层补全）→ v4（自由章节）。
    对已是 v4 格式的数据无副作用。
    """
    # 第一层: v2→v3 展开层补全（仅对含旧章节结构的数据生效）
    if "围手术期治疗方案" in data or "非手术治疗方案" in data:
        _normalize_v2_to_v3(data)

    # 对已有治疗章节的 v4 数据，也补全展开层（v2 数据直接到 v4 的情况）
    if "治疗章节" in data and isinstance(data["治疗章节"], list):
        for chapter in data["治疗章节"]:
            for item in chapter.get("治疗措施", []):
                normalize_treatment(item)

    # 第二层: v3→v4 章节结构转换
    _normalize_v3_to_v4(data)

    return data
