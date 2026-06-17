#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图谱持久化服务（SQL Server）
save_graph / load_graph / list_guides / 版本历史管理
"""

import json
import os
import logging
import shutil
from typing import Optional, Dict, List
from datetime import datetime

from sqlalchemy import text

from api.services.db_service import get_connection

logger = logging.getLogger(__name__)

# result 目录，用于 fallback 加载
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_RESULT_DIR = os.path.join(_SRC_DIR, "result")
_PDF_RESULT_DIR = os.path.join(_SRC_DIR, "pdf_result")
_WEB_DATA_DIR = os.path.join(_SRC_DIR, "web", "data")


def save_graph(
    disease_name: str,
    graph_data: dict,
    updated_by: str = "system",
    guide_name: str = "",
    expected_version: Optional[int] = None,
) -> Dict:
    """
    保存图谱到 SQL Server（UPSERT）+ 写入历史 + 清理旧版本 + 写本地缓存

    :param expected_version: 乐观锁——如果非 None，与数据库版本不一致则返回 409
    :return: {"status": "ok", "version": N} 或 {"status": "conflict", "current_version": N}
    """
    graph_json = json.dumps(graph_data, ensure_ascii=False)

    with get_connection() as conn:
        # 查当前版本
        row = conn.execute(
            text("SELECT version FROM guide_graphs WHERE disease_name = :d"),
            {"d": disease_name},
        ).fetchone()

        if row:
            current_version = row.version
            # 乐观锁检查
            if expected_version is not None and expected_version != current_version:
                return {
                    "status": "conflict",
                    "current_version": current_version,
                    "message": "该指南已被其他人修改，请刷新后重试",
                }

            new_version = current_version + 1
            conn.execute(
                text("""
                    UPDATE guide_graphs
                    SET graph_data = :data, guide_name = :gn, version = :v,
                        updated_by = :by, updated_at = GETDATE()
                    WHERE disease_name = :d
                """),
                {"data": graph_json, "gn": guide_name, "v": new_version, "by": updated_by, "d": disease_name},
            )
        else:
            new_version = 1
            conn.execute(
                text("""
                    INSERT INTO guide_graphs (disease_name, guide_name, graph_data, version, updated_by)
                    VALUES (:d, :gn, :data, 1, :by)
                """),
                {"d": disease_name, "gn": guide_name, "data": graph_json, "by": updated_by},
            )

        # 写入历史
        conn.execute(
            text("""
                INSERT INTO guide_edit_history (disease_name, graph_data, version, updated_by)
                VALUES (:d, :data, :v, :by)
            """),
            {"d": disease_name, "data": graph_json, "v": new_version, "by": updated_by},
        )

        # 清理超过 3 条的旧历史
        conn.execute(
            text("""
                DELETE FROM guide_edit_history
                WHERE disease_name = :d
                  AND id NOT IN (
                    SELECT TOP 3 id FROM guide_edit_history
                    WHERE disease_name = :d
                    ORDER BY created_at DESC
                  )
            """),
            {"d": disease_name},
        )

    # 写本地 JSON 缓存
    try:
        os.makedirs(_WEB_DATA_DIR, exist_ok=True)
        path = os.path.join(_WEB_DATA_DIR, f"{disease_name}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(graph_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"本地缓存写入失败: {e}")

    return {"status": "ok", "version": new_version}


def load_graph(disease_name: str) -> Optional[Dict]:
    """
    加载指南数据（三级 fallback）:
    1. SQL Server guide_graphs
    2. result 目录的 result_*.json
    3. None (404)
    """
    # 第 1 级: SQL Server
    try:
        with get_connection() as conn:
            row = conn.execute(
                text("""
                    SELECT disease_name, guide_name, graph_data, version,
                           updated_by, updated_at, pipeline_version
                    FROM guide_graphs WHERE disease_name = :d
                """),
                {"d": disease_name},
            ).fetchone()
        if row:
            return {
                "disease_name": row.disease_name,
                "guide_name": row.guide_name,
                "graph_data": json.loads(row.graph_data),
                "version": row.version,
                "updated_by": row.updated_by,
                "updated_at": str(row.updated_at) if row.updated_at else None,
                "pipeline_version": row.pipeline_version,
            }
    except Exception as e:
        logger.warning(f"SQL Server 加载失败，降级到 result 目录: {e}")

    # 第 2 级: result 目录
    if os.path.isdir(_RESULT_DIR):
        for d in os.listdir(_RESULT_DIR):
            result_dir = os.path.join(_RESULT_DIR, d)
            if not os.path.isdir(result_dir):
                continue
            for f in sorted(os.listdir(result_dir), reverse=True):
                if f.startswith("result_") and f.endswith(".json"):
                    filepath = os.path.join(result_dir, f)
                    try:
                        with open(filepath, "r", encoding="utf-8") as fp:
                            data = json.load(fp)
                        # 检查疾病名是否匹配
                        if data.get("疾病名") == disease_name or disease_name in d:
                            return {
                                "disease_name": disease_name,
                                "guide_name": d,
                                "graph_data": data,
                                "version": 0,
                                "updated_by": "pipeline",
                                "updated_at": None,
                                "pipeline_version": "v3.0",
                            }
                    except Exception:
                        continue

    # 第 3 级: 无数据
    return None


def _count_nodes(graph_data_str: str) -> int:
    """从 graph_data JSON 中提取节点数量，异常时默认 0"""
    try:
        data = json.loads(graph_data_str)

        # 处理包装层：如果顶层有 graph_data 键，则展开
        if isinstance(data, dict) and "graph_data" in data and isinstance(data["graph_data"], dict):
            data = data["graph_data"]

        # 兼容新旧结构
        from api.services.compat_service import normalize_graph_data
        data = normalize_graph_data(data)

        count = 0
        for chapter in data.get("治疗章节") or []:
            for item in chapter.get("治疗措施") or []:
                count += 1
                count += len(item.get("展开项目") or [])

        if count == 0:
            logger.debug(f"_count_nodes returned 0, top-level keys={list(data.keys())[:10]}")
        return count
    except Exception as e:
        logger.debug(f"_count_nodes failed: type={type(e).__name__}, msg={e}, preview={str(graph_data_str)[:200]}")
        return 0


def list_guides() -> List[Dict]:
    """返回所有已保存指南的摘要（含 node_count）"""
    try:
        with get_connection() as conn:
            rows = conn.execute(
                text("""
                    SELECT disease_name, guide_name, graph_data, updated_by,
                           updated_at, version, pipeline_version
                    FROM guide_graphs
                    ORDER BY updated_at DESC
                """)
            ).fetchall()
        return [
            {
                "disease_name": r.disease_name,
                "guide_name": r.guide_name,
                "updated_by": r.updated_by,
                "updated_at": str(r.updated_at) if r.updated_at else None,
                "version": r.version,
                "pipeline_version": r.pipeline_version,
                "node_count": _count_nodes(r.graph_data) if r.graph_data else 0,
            }
            for r in rows
        ]
    except Exception as e:
        logger.warning(f"获取指南列表失败: {e}")
        return []


def delete_graph(disease_name: str) -> Dict:
    """
    删除指南数据：guide_graphs + guide_edit_history + 本地 JSON 缓存
    :return: {"status": "ok"} 或 {"status": "not_found"}
    """
    try:
        with get_connection() as conn:
            # 检查是否存在
            row = conn.execute(
                text("SELECT 1 FROM guide_graphs WHERE disease_name = :d"),
                {"d": disease_name},
            ).fetchone()
            if not row:
                return {"status": "not_found"}

            # 删除编辑历史
            conn.execute(
                text("DELETE FROM guide_edit_history WHERE disease_name = :d"),
                {"d": disease_name},
            )
            # 删除主记录
            conn.execute(
                text("DELETE FROM guide_graphs WHERE disease_name = :d"),
                {"d": disease_name},
            )
    except Exception as e:
        logger.error(f"删除指南失败: {e}")
        raise

    # 删除本地 JSON 缓存
    cache_path = os.path.join(_WEB_DATA_DIR, f"{disease_name}.json")
    if os.path.exists(cache_path):
        try:
            os.remove(cache_path)
        except Exception as e:
            logger.warning(f"本地缓存删除失败: {e}")

    # 清理 result/{disease_name}/ 目录
    result_dir = os.path.join(_RESULT_DIR, disease_name)
    if os.path.isdir(result_dir):
        try:
            shutil.rmtree(result_dir)
        except Exception as e:
            logger.warning(f"result 目录清理失败: {e}")

    # 清理 pdf_result/{disease_name}/ 目录
    pdf_result_dir = os.path.join(_PDF_RESULT_DIR, disease_name)
    if os.path.isdir(pdf_result_dir):
        try:
            shutil.rmtree(pdf_result_dir)
        except Exception as e:
            logger.warning(f"pdf_result 目录清理失败: {e}")

    return {"status": "ok"}


def rename_graph(old_name: str, new_name: str) -> Dict:
    """
    重命名指南：事务性 SQL UPDATE + 文件系统重命名（容错）
    :return: {"status": "ok", "warnings": [...]} / {"status": "not_found"} / {"status": "conflict"}
    """
    warnings: List[str] = []

    # 数据库事务
    with get_connection() as conn:
        # 检查旧名是否存在
        row = conn.execute(
            text("SELECT 1 FROM guide_graphs WHERE disease_name = :d"),
            {"d": old_name},
        ).fetchone()
        if not row:
            return {"status": "not_found"}

        # 检查新名是否冲突
        conflict = conn.execute(
            text("SELECT 1 FROM guide_graphs WHERE disease_name = :d"),
            {"d": new_name},
        ).fetchone()
        if conflict:
            return {"status": "conflict", "message": "目标名称已存在"}

        # 事务性更新
        conn.execute(
            text("UPDATE guide_graphs SET disease_name = :new, updated_at = GETDATE() WHERE disease_name = :old"),
            {"new": new_name, "old": old_name},
        )
        conn.execute(
            text("UPDATE guide_edit_history SET disease_name = :new WHERE disease_name = :old"),
            {"new": new_name, "old": old_name},
        )

    # 文件系统重命名（每步独立容错）
    # 1. web/data/ 缓存
    old_cache = os.path.join(_WEB_DATA_DIR, f"{old_name}.json")
    new_cache = os.path.join(_WEB_DATA_DIR, f"{new_name}.json")
    if os.path.exists(old_cache):
        try:
            os.rename(old_cache, new_cache)
        except Exception as e:
            warnings.append(f"web/data 缓存重命名失败: {e}")

    # 2. result/ 目录
    old_result = os.path.join(_RESULT_DIR, old_name)
    new_result = os.path.join(_RESULT_DIR, new_name)
    if os.path.isdir(old_result):
        try:
            os.rename(old_result, new_result)
        except Exception as e:
            warnings.append(f"result 目录重命名失败: {e}")

    # 3. result/{new}/result_{old}.json → result_{new}.json
    if os.path.isdir(new_result):
        old_result_file = os.path.join(new_result, f"result_{old_name}.json")
        new_result_file = os.path.join(new_result, f"result_{new_name}.json")
        if os.path.exists(old_result_file):
            try:
                os.rename(old_result_file, new_result_file)
            except Exception as e:
                warnings.append(f"result JSON 文件重命名失败: {e}")

    # 4. pdf_result/ 目录
    old_pdf = os.path.join(_PDF_RESULT_DIR, old_name)
    new_pdf = os.path.join(_PDF_RESULT_DIR, new_name)
    if os.path.isdir(old_pdf):
        try:
            os.rename(old_pdf, new_pdf)
        except Exception as e:
            warnings.append(f"pdf_result 目录重命名失败: {e}")

    if warnings:
        logger.warning(f"重命名 '{old_name}' → '{new_name}' 文件系统警告: {warnings}")

    return {"status": "ok", "warnings": warnings}


def get_history(disease_name: str) -> List[Dict]:
    """获取指定病种的编辑历史"""
    try:
        with get_connection() as conn:
            rows = conn.execute(
                text("""
                    SELECT TOP 3 id, version, updated_by, created_at
                    FROM guide_edit_history
                    WHERE disease_name = :d
                    ORDER BY created_at DESC
                """),
                {"d": disease_name},
            ).fetchall()
        return [
            {
                "id": r.id,
                "version": r.version,
                "updated_by": r.updated_by,
                "created_at": str(r.created_at),
            }
            for r in rows
        ]
    except Exception as e:
        logger.warning(f"获取历史失败: {e}")
        return []
