#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
目录数据服务
- search_catalog(): 从 SQL Server 查询编码/名称联想（前端用）
- load_catalog(): 通过 CatalogLoader 加载全量数据（含 ICD 映射，流水线用）
"""

import logging
from typing import Dict, List

from sqlalchemy import text

from api.services.db_service import get_connection

logger = logging.getLogger(__name__)

# ── 内存缓存（流水线用）──
_catalog_cache: Dict[str, List[Dict]] = {}


def search_catalog(
    q: str,
    mode: str = "name",
    limit: int = 20,
) -> List[Dict]:
    """
    从 SQL Server 搜索编码目录（含 ICD 名称搜索）

    :param q: 搜索关键词
    :param mode: "name"=按名称模糊搜索, "code"=按编码前缀搜索
    :param limit: 最大返回条数
    :return: [{"code", "name", "type", "icd_codes", "icd_names", "icd_match"}, ...]
    """
    if not q or len(q) < 2:
        return []

    half = max(limit // 2, 10)
    results: List[Dict] = []

    if mode == "code":
        # 编码前缀搜索
        pattern = f"{q}%"
        svc_sql = """
            SELECT TOP(:limit) code, name, 'svc' AS type,
                   icd_codes, icd_names,
                   '' AS icd_match
            FROM catalog_svc WHERE code LIKE :pattern
        """
        med_sql = """
            SELECT TOP(:limit) code, name, 'med' AS type,
                   NULL AS icd_codes, NULL AS icd_names,
                   '' AS icd_match
            FROM catalog_med WHERE code LIKE :pattern
        """
    else:
        # 名称模糊搜索：核心名称 OR ICD 名称
        pattern = f"%{q}%"
        svc_sql = """
            SELECT code, name, type, icd_codes, icd_names, icd_match FROM (
                SELECT TOP(:half) code, name, 'svc' AS type,
                    icd_codes, icd_names,
                    CASE
                        WHEN name LIKE :pattern THEN ''
                        WHEN icd_names LIKE :pattern THEN icd_names
                        ELSE ''
                    END AS icd_match,
                    CASE WHEN name LIKE :start_pattern THEN 0 ELSE 1 END AS sort_key
                FROM catalog_svc
                WHERE name LIKE :pattern OR icd_names LIKE :pattern
                ORDER BY sort_key, LEN(name)
            ) s
        """
        med_sql = """
            SELECT code, name, type, icd_codes, icd_names, icd_match FROM (
                SELECT TOP(:half) code, name, 'med' AS type,
                    NULL AS icd_codes, NULL AS icd_names,
                    '' AS icd_match,
                    CASE WHEN name LIKE :start_pattern THEN 0 ELSE 1 END AS sort_key
                FROM catalog_med WHERE name LIKE :pattern
                ORDER BY sort_key, LEN(name)
            ) m
        """

    try:
        import json as _json
        with get_connection() as conn:
            params = {"limit": half, "half": half, "pattern": pattern, "start_pattern": f"{q}%"}
            svc_rows = conn.execute(text(svc_sql), params).fetchall()
            med_rows = conn.execute(text(med_sql), params).fetchall()

            for row in svc_rows:
                icd_codes_raw = row[3] or "[]"
                icd_names_raw = row[4] or "[]"
                try:
                    icd_codes = _json.loads(icd_codes_raw)
                except (ValueError, TypeError):
                    icd_codes = []
                try:
                    icd_names = _json.loads(icd_names_raw)
                except (ValueError, TypeError):
                    icd_names = []
                # 提取具体命中的 ICD 名称
                icd_match = ""
                raw_match = row[5] or ""
                if raw_match and icd_names:
                    for i, icd_name in enumerate(icd_names):
                        if q in icd_name:
                            icd_match = f"{icd_codes[i]} {icd_name}" if i < len(icd_codes) else icd_name
                            break
                results.append({
                    "code": row[0], "name": row[1], "type": row[2],
                    "icd_codes": icd_codes, "icd_names": icd_names,
                    "icd_match": icd_match,
                })

            for row in med_rows:
                results.append({
                    "code": row[0], "name": row[1], "type": row[2],
                    "icd_codes": [], "icd_names": [], "icd_match": "",
                })
    except Exception as e:
        logger.error(f"目录搜索失败: {e}")

    return results[:limit]


def load_catalog() -> Dict[str, List[Dict]]:
    """
    从 Excel 加载全量数据（流水线用）

    :return: {"svc": [{"code": "...", "name": "...", "icd_codes": [...], "icd_names": [...]}, ...], "med": [...]}
    """
    if _catalog_cache:
        return _catalog_cache

    # 通过 CatalogLoader 获取已 merge ICD 的 svc_df
    from tool.candidate_builder import CatalogLoader
    loader = CatalogLoader()

    svc_items = []
    svc_df = loader.svc_df
    if svc_df is not None:
        for _, row in svc_df[["核心码", "核心名称", "icd_codes", "icd_names"]].drop_duplicates(subset=["核心码", "核心名称"]).iterrows():
            code = str(row["核心码"]).strip()
            name = str(row["核心名称"]).strip().replace('\n', '')
            if code and name and code != "nan":
                svc_items.append({
                    "code": code,
                    "name": name,
                    "icd_codes": row["icd_codes"] if isinstance(row["icd_codes"], list) else [],
                    "icd_names": row["icd_names"] if isinstance(row["icd_names"], list) else [],
                })

    med_items = []
    med_df = loader.med_df
    if med_df is not None:
        for _, row in med_df[["核心码", "核心名称"]].drop_duplicates().iterrows():
            code = str(row["核心码"]).strip()
            name = str(row["核心名称"]).strip().replace('\n', '')
            if code and name and code != "nan":
                med_items.append({"code": code, "name": name})

    _catalog_cache["svc"] = svc_items
    _catalog_cache["med"] = med_items
    print(f"【目录加载】svc_all: {len(svc_items)} 条, med_all: {len(med_items)} 条")
    return _catalog_cache
