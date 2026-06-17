#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
医保层级服务
从图谱数据提取有码展开项 → 查目录补全层级 → SQL Server CRUD → CSV 导出
"""

import csv
import functools
import io
import logging
import os
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import text

from api.services.db_service import get_connection

logger = logging.getLogger(__name__)


# 路径类型 OR 聚合优先级（数值越大优先级越高）
_PATH_TYPE_PRIORITY = {
    "手术操作": 3,
    "非手术操作": 2,
    "通用诊断": 1,
}


def _is_svc_code(code: str) -> bool:
    """纯数字 → 诊疗项目，否则 → 药品"""
    return code.isdigit()


@functools.lru_cache(maxsize=1)
def _surgical_proc_codes_index() -> Set[str]:
    """
    加载 mapping_icd9.csv，返回手术操作项目码集合。

    csv 列：ms_code, ms_name, proc_code, proc_name
    其中 ms_code 是项目码（核心码），proc_code 是 ICD-9-CM 手术操作码。
    返回所有 ms_code 的去重集合，rebuild 时用于命中检查（是否为手术本体）。

    文件缺失时返回空集，并记录 warning，不抛异常。
    """
    src_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    csv_path = os.path.join(src_dir, "base_db", "mapping_icd9.csv")

    if not os.path.exists(csv_path):
        logger.warning(f"mapping_icd9.csv 不存在 ({csv_path})，is_surgical_body 将全部为 false")
        return set()

    codes: Set[str] = set()
    try:
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                code = (row.get("ms_code") or "").strip()
                if code:
                    codes.add(code)
    except Exception as e:
        logger.warning(f"加载 mapping_icd9.csv 失败: {e}，is_surgical_body 将全部为 false")
        return set()

    logger.info(f"mapping_icd9 索引加载完成: {len(codes)} 个手术项目码")
    return codes


@functools.lru_cache(maxsize=1)
def _hierarchy_index() -> Tuple[Dict[str, Dict], Dict[str, Dict]]:
    """
    构建 core_code → row 的字典索引（svc 与 med 各一份），进程级缓存。
    替代原先每次调用都做 df 全表扫描的 O(N) 查询。
    """
    from tool.candidate_builder import CatalogLoader
    loader = CatalogLoader()

    def _build(df, svc: bool) -> Dict[str, Dict]:
        if df is None:
            return {}
        idx: Dict[str, Dict] = {}
        # 只保留我们用得到的列，避免整行 dict 的额外开销
        cols = ["核心码", "二级目录代码", "二级目录", "综合码", "综合名称"]
        if not svc:
            cols += ["一级目录代码", "一级目录"]
        sub = df[[c for c in cols if c in df.columns]].copy()
        sub["_key"] = sub["核心码"].astype(str).str.strip()
        for _, row in sub.iterrows():
            idx[row["_key"]] = {c: (str(row.get(c, "") or "").strip() if c != "核心码" else None)
                                for c in cols}
        return idx

    svc_idx = _build(loader.svc_df, svc=True)
    med_idx = _build(loader.med_df, svc=False)
    logger.info(f"医保层级索引构建完成: svc {len(svc_idx)} 行, med {len(med_idx)} 行")
    return svc_idx, med_idx


def _lookup_hierarchy(core_code: str) -> Dict:
    """
    从内存索引补全层级列。O(1)。
    """
    result: Dict = {
        "catalog_type": "诊疗" if _is_svc_code(core_code) else "药品",
        "l1_code": "", "l1_name": "",
        "l2_code": "", "l2_name": "",
        "comprehensive_code": "", "comprehensive_name": "",
    }
    svc_idx, med_idx = _hierarchy_index()

    if _is_svc_code(core_code):
        row = svc_idx.get(core_code)
        if row:
            result["l2_code"] = row.get("二级目录代码", "") or ""
            result["l2_name"] = row.get("二级目录", "") or ""
            result["comprehensive_code"] = row.get("综合码", "") or ""
            result["comprehensive_name"] = row.get("综合名称", "") or ""
    else:
        row = med_idx.get(core_code)
        if row:
            result["l1_code"] = row.get("一级目录代码", "") or ""
            result["l1_name"] = row.get("一级目录", "") or ""
            result["l2_code"] = row.get("二级目录代码", "") or ""
            result["l2_name"] = row.get("二级目录", "") or ""
            result["comprehensive_code"] = row.get("综合码", "") or ""
            result["comprehensive_name"] = row.get("综合名称", "") or ""

    return result


def _extract_coded_items(graph_data: dict) -> List[Dict]:
    """
    从图谱 JSON 提取所有有医保码的展开项。
    同核心码去重 + 路径类型 OR 聚合：
      - 选最高置信度的行作为主条目（保留原有 best 语义）
      - path_type 按 OR 优先级聚合（手术操作 > 非手术操作 > 通用诊断）
      - path_type_source ∈ {"chapter","override","aggregation","legacy"}:
          chapter: 单章节出现，且无措施级覆盖
          override: 单章节出现，且有措施级覆盖
          aggregation: 多章节出现，聚合后取最高优先级
          legacy: 来自 compat_service 注入（marker 字段携带）
    """
    # 兼容：graph_data 可能有包装层
    if isinstance(graph_data, dict) and "graph_data" in graph_data:
        inner = graph_data["graph_data"]
        if isinstance(inner, dict):
            graph_data = inner

    best: Dict[str, Dict] = {}  # core_code → best item

    for chapter in graph_data.get("治疗章节") or []:
        chapter_name = chapter.get("章节名称", "")
        chapter_path_type = (chapter.get("路径类型") or "").strip()
        chapter_legacy = bool(chapter.get("_legacy_path_type"))  # compat 注入标记
        for treatment in chapter.get("治疗措施") or []:
            treatment_name = treatment.get("治疗名称", "")
            treatment_override = treatment.get("路径类型覆盖") or None
            effective_path_type = (treatment_override or chapter_path_type or "").strip()
            for exp in treatment.get("展开项目") or []:
                core_code = (exp.get("医保核心编码") or "").strip()
                if not core_code:
                    continue
                raw_conf = exp.get("匹配置信度")
                try:
                    confidence = float(raw_conf) if raw_conf is not None else 0.0
                except (TypeError, ValueError):
                    confidence = 0.0

                # 推导本展开项的 source（chapter/override/legacy）
                if chapter_legacy:
                    item_source = "legacy"
                elif treatment_override:
                    item_source = "override"
                else:
                    item_source = "chapter"

                existing = best.get(core_code)
                if existing is None:
                    # 新核心码：直接落入
                    best[core_code] = {
                        "core_code": core_code,
                        "core_name": (exp.get("医保核心名称") or exp.get("展开名称") or "").strip(),
                        "comprehensive_code": (exp.get("医保综合编码") or "").strip(),
                        "comprehensive_name": (exp.get("医保综合名称") or "").strip(),
                        "expand_reason": (exp.get("展开理由") or "").strip(),
                        "source_chapter": chapter_name,
                        "source_treatment": treatment_name,
                        "match_confidence": round(confidence, 2) if raw_conf is not None else None,
                        "path_type": effective_path_type or None,
                        "path_type_source": item_source if effective_path_type else None,
                        "_chapters_seen": {chapter_name} if chapter_name else set(),
                    }
                    continue

                # 已有同核心码：合并置信度（取高）+ 路径类型 OR 聚合
                if confidence > (existing.get("match_confidence") or 0):
                    existing["core_name"] = (exp.get("医保核心名称") or exp.get("展开名称") or "").strip()
                    existing["comprehensive_code"] = (exp.get("医保综合编码") or "").strip()
                    existing["comprehensive_name"] = (exp.get("医保综合名称") or "").strip()
                    existing["expand_reason"] = (exp.get("展开理由") or "").strip()
                    existing["source_chapter"] = chapter_name
                    existing["source_treatment"] = treatment_name
                    existing["match_confidence"] = round(confidence, 2) if raw_conf is not None else None

                # 路径类型 OR 聚合
                old_path = existing.get("path_type") or ""
                new_path = effective_path_type or ""
                old_prio = _PATH_TYPE_PRIORITY.get(old_path, 0)
                new_prio = _PATH_TYPE_PRIORITY.get(new_path, 0)
                if new_prio > old_prio:
                    existing["path_type"] = new_path or None
                    existing["path_type_source"] = item_source if new_path else None

                # 章节追踪（用于判定 aggregation vs single chapter）
                if chapter_name:
                    existing["_chapters_seen"].add(chapter_name)

                # 出现多章节 → 聚合标记
                if len(existing["_chapters_seen"]) > 1 and existing.get("path_type"):
                    # legacy 不被覆盖为 aggregation（保留来源），其他情况合并为 aggregation
                    if existing.get("path_type_source") != "legacy":
                        existing["path_type_source"] = "aggregation"

    # 移除内部追踪字段
    for v in best.values():
        v.pop("_chapters_seen", None)

    return list(best.values())


def rebuild_insurance_hierarchy(
    disease_name: str,
    graph_data: dict,
    updated_by: str = "system",
) -> Dict:
    """
    从图谱数据重建医保层级表。
    merge 逻辑：保留已有行的 label 值。
    返回 {"status": "ok", "count": N}
    """
    items = _extract_coded_items(graph_data)
    surgical_index = _surgical_proc_codes_index()

    # 查询已有 label（用于 merge 保留）
    existing_labels: Dict[str, int] = {}
    try:
        with get_connection() as conn:
            rows = conn.execute(
                text("SELECT core_code, label FROM insurance_hierarchy WHERE disease_name = :d"),
                {"d": disease_name},
            ).fetchall()
            for r in rows:
                existing_labels[r.core_code] = r.label
    except Exception as e:
        logger.warning(f"查询已有 label 失败: {e}")

    # 补全层级信息
    records = []
    for item in items:
        hierarchy = _lookup_hierarchy(item["core_code"])
        # 如果图谱自带综合码，优先使用图谱数据
        if item.get("comprehensive_code"):
            hierarchy["comprehensive_code"] = item["comprehensive_code"]
        if item.get("comprehensive_name"):
            hierarchy["comprehensive_name"] = item["comprehensive_name"]

        label = existing_labels.get(item["core_code"], 0)
        path_type = item.get("path_type")
        is_surgical_body = bool(path_type == "手术操作" and item["core_code"] in surgical_index)

        records.append({
            "disease_name": disease_name,
            "catalog_type": hierarchy["catalog_type"],
            "l1_code": hierarchy["l1_code"],
            "l1_name": hierarchy["l1_name"],
            "l2_code": hierarchy["l2_code"],
            "l2_name": hierarchy["l2_name"],
            "comprehensive_code": hierarchy["comprehensive_code"],
            "comprehensive_name": hierarchy["comprehensive_name"],
            "core_code": item["core_code"],
            "core_name": item["core_name"],
            "expand_reason": item.get("expand_reason", ""),
            "label": label,
            "match_confidence": item.get("match_confidence"),
            "source_chapter": item.get("source_chapter", ""),
            "source_treatment": item.get("source_treatment", ""),
            "path_type": path_type,
            "is_surgical_body": is_surgical_body,
            "path_type_source": item.get("path_type_source"),
            "updated_by": updated_by,
        })

    # 全量替换：DELETE + 批量 INSERT（executemany 单次 round-trip）
    try:
        with get_connection() as conn:
            conn.execute(
                text("DELETE FROM insurance_hierarchy WHERE disease_name = :d"),
                {"d": disease_name},
            )
            if records:
                conn.execute(
                    text("""
                        INSERT INTO insurance_hierarchy
                            (disease_name, catalog_type, l1_code, l1_name, l2_code, l2_name,
                             comprehensive_code, comprehensive_name, core_code, core_name,
                             expand_reason, label, match_confidence,
                             source_chapter, source_treatment,
                             path_type, is_surgical_body, path_type_source,
                             updated_by)
                        VALUES
                            (:disease_name, :catalog_type, :l1_code, :l1_name, :l2_code, :l2_name,
                             :comprehensive_code, :comprehensive_name, :core_code, :core_name,
                             :expand_reason, :label, :match_confidence,
                             :source_chapter, :source_treatment,
                             :path_type, :is_surgical_body, :path_type_source,
                             :updated_by)
                    """),
                    records,
                )
        logger.info(f"医保层级重建完成: {disease_name}, {len(records)} 行")
    except Exception as e:
        logger.error(f"医保层级重建失败: {e}")
        raise

    return {"status": "ok", "count": len(records)}


def get_insurance_hierarchy(disease_name: str) -> List[Dict]:
    """查询 SQL 表并按层级排序返回"""
    try:
        with get_connection() as conn:
            rows = conn.execute(
                text("""
                    SELECT catalog_type, l1_code, l1_name, l2_code, l2_name,
                           comprehensive_code, comprehensive_name,
                           core_code, core_name, expand_reason,
                           label, match_confidence,
                           source_chapter, source_treatment,
                           path_type, is_surgical_body, path_type_source
                    FROM insurance_hierarchy
                    WHERE disease_name = :d
                    ORDER BY catalog_type, l1_code, l2_code, comprehensive_code, core_code
                """),
                {"d": disease_name},
            ).fetchall()
            return [
                {
                    "catalog_type": r.catalog_type,
                    "l1_code": r.l1_code or "",
                    "l1_name": r.l1_name or "",
                    "l2_code": r.l2_code or "",
                    "l2_name": r.l2_name or "",
                    "comprehensive_code": r.comprehensive_code or "",
                    "comprehensive_name": r.comprehensive_name or "",
                    "core_code": r.core_code,
                    "core_name": r.core_name,
                    "expand_reason": r.expand_reason or "",
                    "label": r.label or 0,
                    "match_confidence": float(r.match_confidence) if r.match_confidence is not None else None,
                    "source_chapter": r.source_chapter or "",
                    "source_treatment": r.source_treatment or "",
                    "path_type": r.path_type or "",
                    "is_surgical_body": bool(r.is_surgical_body) if r.is_surgical_body is not None else False,
                    "path_type_source": r.path_type_source or "",
                }
                for r in rows
            ]
    except Exception as e:
        logger.error(f"查询医保层级失败: {e}")
        return []


def update_label(disease_name: str, core_code: str, label: int) -> Optional[Dict]:
    """更新单行 label 字段。返回 None 表示记录不存在。"""
    try:
        with get_connection() as conn:
            result = conn.execute(
                text("""
                    UPDATE insurance_hierarchy
                    SET label = :label, updated_at = GETDATE()
                    WHERE disease_name = :d AND core_code = :c
                """),
                {"label": label, "d": disease_name, "c": core_code},
            )
            if result.rowcount == 0:
                return None
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"更新 label 失败: {e}")
        raise


def export_csv(disease_name: str) -> bytes:
    """生成 UTF-8 BOM 编码 CSV 字节流"""
    rows = get_insurance_hierarchy(disease_name)

    output = io.StringIO()
    writer = csv.writer(output)

    # 表头（v3.10 起加入"路径类型 / 手术本体 / 路径来源"三列）
    writer.writerow([
        "目录类型", "L1代码", "L1名称", "L2代码", "L2名称",
        "综合码", "综合名称", "核心码", "核心名称",
        "展开理由", "标签", "匹配置信度", "原章节", "原治疗措施",
        "路径类型", "手术本体", "路径来源",
    ])

    label_map = {0: "必做", 1: "可做", 2: "不做"}
    source_label_map = {
        "chapter": "章节",
        "override": "措施覆盖",
        "aggregation": "聚合",
        "legacy": "老格式注入",
    }
    for r in rows:
        conf = r.get("match_confidence")
        conf_str = f"{conf:.2f}" if conf is not None else ""
        path_src_raw = r.get("path_type_source") or ""
        path_src_str = source_label_map.get(path_src_raw, path_src_raw)
        writer.writerow([
            r["catalog_type"], r["l1_code"], r["l1_name"],
            r["l2_code"], r["l2_name"],
            r["comprehensive_code"], r["comprehensive_name"],
            r["core_code"], r["core_name"],
            r["expand_reason"], label_map.get(r["label"], str(r["label"])),
            conf_str,
            r["source_chapter"], r["source_treatment"],
            r.get("path_type", ""),
            "✓" if r.get("is_surgical_body") else "",
            path_src_str,
        ])

    # UTF-8 BOM
    content = output.getvalue()
    return b"\xef\xbb\xbf" + content.encode("utf-8")
