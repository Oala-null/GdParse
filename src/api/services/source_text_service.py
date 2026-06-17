#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
指南原文服务
通过 disease_name 查找 guide_name，读取 pdf_result/{guide_name}/parsed_full.json
（兜底 text.txt），暴露给前端"指南原文"Tab。
"""

import json
import logging
import os
from typing import Dict, Optional

from sqlalchemy import text

from api.services.db_service import get_connection

logger = logging.getLogger(__name__)

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PDF_RESULT_DIR = os.path.join(_SRC_DIR, "pdf_result")


def _resolve_guide_name(disease_name: str) -> Optional[str]:
    """
    通过 guide_graphs 表查 guide_name；查不到时返回 None。
    设计：disease_name → guide_graphs.guide_name（v3.0 起持久化的 PDF 指南名）。
    历史数据可能 guide_name 为空，此时回退到 disease_name 自身作为目录名。
    """
    try:
        with get_connection() as conn:
            row = conn.execute(
                text("SELECT guide_name FROM guide_graphs WHERE disease_name = :d"),
                {"d": disease_name},
            ).fetchone()
        if row is None:
            return None
        return (row.guide_name or disease_name).strip() or disease_name
    except Exception as e:
        logger.warning(f"查询 guide_name 失败 (disease={disease_name}): {e}")
        return None


def load_source_text(disease_name: str) -> Optional[Dict]:
    """
    返回指南原文 + 元数据。

    :return: None 表示指南不存在（404）；返回 dict 时若 text_content 为空，
        调用方应转 404 "原文未提取，请先运行流水线"。
    """
    guide_name = _resolve_guide_name(disease_name)
    if guide_name is None:
        return None  # 指南不存在

    guide_dir = os.path.join(PDF_RESULT_DIR, guide_name)
    if not os.path.isdir(guide_dir):
        # 目录不存在 → 当作未提取
        return {
            "text_content": "",
            "file_name": None,
            "total_pages": None,
            "has_tables": False,
        }

    parsed_path = os.path.join(guide_dir, "parsed_full.json")
    text_path = os.path.join(guide_dir, "text.txt")

    # 优先 parsed_full.json；text_content 为空时回退到 text.txt
    parsed_meta = {"file_name": None, "total_pages": None, "has_tables": False}
    if os.path.exists(parsed_path):
        try:
            with open(parsed_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            content = data.get("text_content", "") or ""
            # 元数据（即使 text_content 为空，也保留下来供下一步合并）
            parsed_meta = {
                "file_name": data.get("file_name"),
                "total_pages": data.get("total_pages"),
                "has_tables": bool(data.get("tables")),
            }
            if content:
                return {"text_content": content, **parsed_meta}
            # text_content 为空 → 落到 text.txt 兜底（保留 parsed_full 的 file_name/pages）
        except Exception as e:
            logger.warning(f"读取 parsed_full.json 失败 ({parsed_path}): {e}")

    # 兜底 text.txt（老指南或 parsed_full.json text_content 为空）
    if os.path.exists(text_path):
        try:
            with open(text_path, "r", encoding="utf-8") as f:
                content = f.read()
            return {"text_content": content, **parsed_meta}
        except Exception as e:
            logger.warning(f"读取 text.txt 失败 ({text_path}): {e}")

    # 都没有
    return {"text_content": "", **parsed_meta}
