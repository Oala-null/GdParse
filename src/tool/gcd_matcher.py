"""
GCD 频次匹配模块

将 GdParse pipeline 解析出的展开项目（医保核心编码）与 GCD 临床路径数据
进行 code-to-code 精准匹配，计算每个编码在 DIP 组中的使用频次。

入口函数: enrich_gcd_usage(result_dict, disease_name) -> result_dict
"""

import json
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import openpyxl

logger = logging.getLogger(__name__)

# 数据目录
_BASE_DB_DIR = Path(__file__).resolve().parent.parent / "base_db"
_GCD_DIR = _BASE_DB_DIR / "gcd"

# 模块级缓存
_icd10_dict_cache: Optional[Dict] = None
_icd10_to_dip_cache: Optional[Dict] = None
_dip_index_cache: Optional[Dict] = None


# ──────────────────────────────────────────────
# 数据加载
# ──────────────────────────────────────────────

def _load_icd10_dict() -> Dict[str, Dict]:
    """
    从 icd10_dict.xlsx 构建名称→ICD 映射。

    返回: {疾病名称: {"三位码": "C73", "四位码": "C73.X"}, ...}
    同时构建 三位名称/四位名称 的反向索引。
    """
    global _icd10_dict_cache
    if _icd10_dict_cache is not None:
        return _icd10_dict_cache

    xlsx_path = _BASE_DB_DIR / "icd10_dict.xlsx"
    if not xlsx_path.exists():
        logger.warning(f"ICD-10字典不存在: {xlsx_path}")
        _icd10_dict_cache = {}
        return _icd10_dict_cache

    name_map: Dict[str, Dict] = {}
    wb = openpyxl.load_workbook(str(xlsx_path), read_only=True)
    ws = wb.active
    for row in ws.iter_rows(min_row=2, values_only=True):
        # 列: 章编号, 章名称, 节编码, 节名称, 三位码, 三位名称, 四位码, 四位名称, 疾病编码, 疾病名称
        if len(row) < 10:
            continue
        三位码 = str(row[4] or "").strip()
        三位名称 = str(row[5] or "").strip()
        四位码 = str(row[6] or "").strip()
        四位名称 = str(row[7] or "").strip()
        疾病名称 = str(row[9] or "").strip()

        entry = {"三位码": 三位码, "四位码": 四位码}

        # 按疾病名称索引
        if 疾病名称 and 疾病名称 not in name_map:
            name_map[疾病名称] = entry
        # 按四位名称索引
        if 四位名称 and 四位名称 not in name_map:
            name_map[四位名称] = entry
        # 按三位名称索引
        if 三位名称 and 三位名称 not in name_map:
            name_map[三位名称] = entry

    wb.close()
    logger.info(f"ICD-10字典加载完成: {len(name_map)} 条名称映射")
    _icd10_dict_cache = name_map
    return _icd10_dict_cache


def _load_icd10_to_dip() -> Dict[str, List[str]]:
    """加载 icd10_to_dip.json: {ICD码: [gcd_id, ...]}"""
    global _icd10_to_dip_cache
    if _icd10_to_dip_cache is not None:
        return _icd10_to_dip_cache

    json_path = _GCD_DIR / "icd10_to_dip.json"
    if not json_path.exists():
        logger.warning(f"icd10_to_dip.json 不存在: {json_path}")
        _icd10_to_dip_cache = {}
        return _icd10_to_dip_cache

    with open(json_path, "r", encoding="utf-8") as f:
        _icd10_to_dip_cache = json.load(f)
    logger.info(f"icd10_to_dip 加载完成: {len(_icd10_to_dip_cache)} 条ICD映射")
    return _icd10_to_dip_cache


def _load_dip_index() -> Dict[str, Dict]:
    """加载 dip_index.json: {gcd_id: {dip_code, dip_name, ...}}"""
    global _dip_index_cache
    if _dip_index_cache is not None:
        return _dip_index_cache

    json_path = _GCD_DIR / "dip_index.json"
    if not json_path.exists():
        logger.warning(f"dip_index.json 不存在: {json_path}")
        _dip_index_cache = {}
        return _dip_index_cache

    with open(json_path, "r", encoding="utf-8") as f:
        _dip_index_cache = json.load(f)
    logger.info(f"dip_index 加载完成: {len(_dip_index_cache)} 个DIP组")
    return _dip_index_cache


def _load_route_codes(gcd_id: str) -> Set[str]:
    """
    加载单个 route 文件的所有 standard_items 编码集合。

    返回: set of code strings (如 {"250305007", "310403012", ...})
    """
    route_path = _GCD_DIR / "routes" / f"{gcd_id}.json"
    if not route_path.exists():
        return set()

    try:
        with open(route_path, "r", encoding="utf-8") as f:
            route = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"route文件解析失败 {gcd_id}: {e}")
        return set()

    codes: Set[str] = set()
    for item in route.get("standard_items", []):
        code = item.get("code", "").strip()
        if code:
            codes.add(code)
    return codes


# ──────────────────────────────────────────────
# ICD-10 解析（四级 fallback）
# ──────────────────────────────────────────────

def _resolve_icd10(disease_name: str, result_dict: dict) -> Tuple[Optional[str], List[str], str]:
    """
    四级 fallback 解析疾病名称到 ICD-10 编码 + GCD ID 列表。

    返回: (icd10_code, gcd_ids, source)
      source: "name_match_l2" / "name_match_l3" / "tracing_l2" / "tracing_l3" / None
    """
    icd_dict = _load_icd10_dict()
    icd_to_dip = _load_icd10_to_dip()

    # Level 1: 精确名称匹配
    entry = icd_dict.get(disease_name)
    if entry:
        四位码 = entry["四位码"]
        三位码 = entry["三位码"]

        # Level 2: 四位码查表
        if 四位码 and 四位码 in icd_to_dip:
            gcd_ids = icd_to_dip[四位码]
            logger.info(f"ICD解析 Level 2 命中: {disease_name} → {四位码} → {len(gcd_ids)}个DIP组")
            return 四位码, gcd_ids, "name_match_l2"

        # Level 3: 三位码查表
        if 三位码 and 三位码 in icd_to_dip:
            gcd_ids = icd_to_dip[三位码]
            logger.info(f"ICD解析 Level 3 命中: {disease_name} → {三位码} → {len(gcd_ids)}个DIP组")
            return 三位码, gcd_ids, "name_match_l3"

    # Level 4: 从 result_dict 编码溯源反查 ICD
    icd_codes = _extract_icd_from_tracing(result_dict)
    if icd_codes:
        for icd_code in icd_codes:
            if icd_code in icd_to_dip:
                gcd_ids = icd_to_dip[icd_code]
                logger.info(f"ICD解析 Level 4(编码溯源) 命中: {icd_code} → {len(gcd_ids)}个DIP组")
                return icd_code, gcd_ids, "tracing_l2"
            # 尝试三位码
            三位码 = icd_code[:3] if len(icd_code) >= 3 else icd_code
            if 三位码 in icd_to_dip:
                gcd_ids = icd_to_dip[三位码]
                logger.info(f"ICD解析 Level 4(编码溯源三位码) 命中: {三位码} → {len(gcd_ids)}个DIP组")
                return 三位码, gcd_ids, "tracing_l3"

    logger.warning(f"ICD解析失败: {disease_name} 所有级别均无匹配")
    return None, [], ""


def _extract_icd_from_tracing(result_dict: dict) -> List[str]:
    """
    从 result_dict 的展开项目编码溯源中提取出现频率最高的 ICD-10 三位码前缀。
    """
    from collections import Counter
    icd_counter: Counter = Counter()

    for chapter in result_dict.get("治疗章节", []):
        for treat in chapter.get("治疗措施", []):
            if not isinstance(treat, dict):
                continue
            for exp in treat.get("展开项目", []):
                if not isinstance(exp, dict):
                    continue
                # 从 ICD编码列表 字段提取
                for icd_code in exp.get("ICD编码列表", []):
                    if icd_code and len(icd_code) >= 3:
                        icd_counter[icd_code[:3]] += 1
                # 从 编码溯源.selected_icd_codes 字段提取
                tracing = exp.get("编码溯源", {})
                if isinstance(tracing, dict):
                    for nearby in tracing.get("附近编码", []):
                        if isinstance(nearby, dict):
                            for icd_info in nearby.get("ICD映射", []):
                                if isinstance(icd_info, str) and len(icd_info) >= 3:
                                    # 格式: "ICD码 名称"
                                    code_part = icd_info.split()[0] if " " in icd_info else icd_info
                                    if len(code_part) >= 3:
                                        icd_counter[code_part[:3]] += 1

    # 按频率降序返回
    return [code for code, _ in icd_counter.most_common()]


# ──────────────────────────────────────────────
# 频次计算
# ──────────────────────────────────────────────

def _compute_frequency(item_codes: Set[str], gcd_ids: List[str]) -> Dict[str, Dict]:
    """
    code-to-code 批量匹配，返回每个编码在 DIP 组中的使用频次。

    返回: {code: {"hit_count": N, "total_groups": M, "usage_rate": N/M}, ...}
    """
    total_groups = len(gcd_ids)
    if total_groups == 0:
        return {}

    # 初始化计数
    freq_map: Dict[str, int] = {code: 0 for code in item_codes}

    # 遍历每个 GCD route
    loaded_count = 0
    for gcd_id in gcd_ids:
        route_codes = _load_route_codes(gcd_id)
        if not route_codes:
            continue
        loaded_count += 1
        # 集合交集
        hits = item_codes & route_codes
        for code in hits:
            freq_map[code] += 1

    # 构建结果（以实际加载成功的 route 数为分母）
    actual_total = loaded_count if loaded_count > 0 else total_groups
    result: Dict[str, Dict] = {}
    for code, hit_count in freq_map.items():
        result[code] = {
            "hit_count": hit_count,
            "total_groups": actual_total,
            "usage_rate": round(hit_count / actual_total, 3) if actual_total > 0 else 0.0,
        }

    return result


# ──────────────────────────────────────────────
# 入口函数
# ──────────────────────────────────────────────

def enrich_gcd_usage(result_dict: dict, disease_name: str) -> dict:
    """
    遍历 result_dict 中所有展开项目，注入 gcd_usage 字段。

    参数:
        result_dict: pipeline Stage 4 输出的完整结果字典
        disease_name: 疾病名称（如 "甲状腺恶性肿瘤"）

    返回:
        注入 gcd_usage 后的 result_dict（原地修改）
    """
    # 检查 GCD 数据是否存在
    if not (_GCD_DIR / "icd10_to_dip.json").exists():
        logger.warning("GCD数据缺失，跳过频次匹配")
        return result_dict

    # 1. 解析 ICD-10 → GCD ID 列表
    icd10_code, gcd_ids, source = _resolve_icd10(disease_name, result_dict)
    if not gcd_ids:
        logger.warning(f"无法解析 {disease_name} 的DIP组，跳过GCD频次匹配")
        return result_dict

    print(f"  GCD匹配: {disease_name} → {icd10_code} → {len(gcd_ids)}个DIP组 (来源: {source})")

    # 2. 收集所有展开项目的编码
    all_items = _collect_expanded_items(result_dict)
    item_codes: Set[str] = set()
    for item in all_items:
        code = item.get("医保核心编码", "").strip()
        if code:
            item_codes.add(code)

    if not item_codes:
        logger.warning("无有效展开项目编码，跳过GCD频次匹配")
        return result_dict

    print(f"  待匹配编码: {len(item_codes)}个")

    # 3. 计算频次
    freq_map = _compute_frequency(item_codes, gcd_ids)

    # 4. 注入 gcd_usage 字段
    enriched_count = 0
    for item in all_items:
        code = item.get("医保核心编码", "").strip()
        if not code or code not in freq_map:
            continue
        freq = freq_map[code]
        item["gcd_usage"] = {
            "hit_count": freq["hit_count"],
            "total_groups": freq["total_groups"],
            "usage_rate": freq["usage_rate"],
            "icd10": icd10_code,
            "source": source,
        }
        enriched_count += 1

    # 5. 统计
    hit_codes = sum(1 for f in freq_map.values() if f["hit_count"] > 0)
    print(f"  ✅ GCD频次匹配完成: {enriched_count}个项目注入, {hit_codes}/{len(item_codes)}个编码命中")

    # 6. 持久化到数据库（best-effort）
    try:
        _persist_to_db(
            guideline_name=result_dict.get("疾病信息", {}).get("指南名称", disease_name),
            disease_name=disease_name,
            icd10=icd10_code,
            gcd_ids=gcd_ids,
            all_items=all_items,
            frequency_map=freq_map,
        )
    except Exception as e:
        logger.warning(f"GCD匹配结果写入数据库失败: {e}")

    return result_dict


def _collect_expanded_items(result_dict: dict) -> List[dict]:
    """收集 result_dict 中所有展开项目对象的引用列表。"""
    items: List[dict] = []

    for chapter in result_dict.get("治疗章节", []):
        for treat in chapter.get("治疗措施", []):
            if not isinstance(treat, dict):
                continue
            for exp in treat.get("展开项目", []):
                if isinstance(exp, dict):
                    items.append(exp)

    return items


# ──────────────────────────────────────────────
# 数据库持久化
# ──────────────────────────────────────────────

def _persist_to_db(
    guideline_name: str,
    disease_name: str,
    icd10: str,
    gcd_ids: List[str],
    all_items: List[dict],
    frequency_map: Dict[str, Dict],
) -> None:
    """
    将匹配结果批量写入 gcd_guideline_map 表。
    先删除同一 guideline_name + disease_name 的旧记录，再批量插入。
    """
    try:
        from api.services.db_service import get_connection
    except ImportError:
        logger.warning("db_service 不可用，跳过数据库写入")
        return

    dip_index = _load_dip_index()

    # 构建插入行
    rows = []
    for item in all_items:
        code = item.get("医保核心编码", "").strip()
        if not code or code not in frequency_map:
            continue
        item_name = item.get("展开名称", "")
        for gcd_id in gcd_ids:
            dip_info = dip_index.get(gcd_id, {})
            route_codes = _load_route_codes(gcd_id)
            in_gcd = 1 if code in route_codes else 0
            rows.append({
                "guideline_name": guideline_name,
                "disease_name": disease_name,
                "icd10_code": icd10,
                "gcd_id": gcd_id,
                "dip_code": dip_info.get("dip_code", ""),
                "dip_name": dip_info.get("dip_name", ""),
                "item_code": code,
                "item_name": item_name,
                "in_gcd": in_gcd,
                "source": "code_match",
            })

    if not rows:
        return

    try:
        from sqlalchemy import text
        with get_connection() as conn:
            # 先删旧记录
            conn.execute(
                text("DELETE FROM gcd_guideline_map WHERE guideline_name = :gn AND disease_name = :dn"),
                {"gn": guideline_name, "dn": disease_name},
            )
            # 批量插入
            conn.execute(
                text("""
                    INSERT INTO gcd_guideline_map
                        (guideline_name, disease_name, icd10_code, gcd_id,
                         dip_code, dip_name, item_code, item_name, in_gcd, source)
                    VALUES
                        (:guideline_name, :disease_name, :icd10_code, :gcd_id,
                         :dip_code, :dip_name, :item_code, :item_name, :in_gcd, :source)
                """),
                rows,
            )
        logger.info(f"GCD匹配结果写入数据库: {len(rows)}行")
        print(f"  ✅ 数据库写入: {len(rows)}行")
    except Exception as e:
        logger.warning(f"GCD匹配结果写入数据库失败: {e}")
