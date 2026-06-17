#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
指南管理服务
扫描 pdf_source 和 result 目录，返回指南列表和解析状态
"""

import os
from datetime import datetime
from typing import Dict, List

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PDF_SOURCE_DIR = os.path.join(_SRC_DIR, "pdf_source")
RESULT_DIR = os.path.join(_SRC_DIR, "result")


def ensure_pdf_source_dir():
    """确保 pdf_source 目录存在"""
    os.makedirs(PDF_SOURCE_DIR, exist_ok=True)


def list_guides() -> List[Dict]:
    """
    扫描 pdf_source 和 result 目录，返回指南列表

    :return: [{"filename", "size", "import_time", "status", "result_count"}, ...]
    """
    ensure_pdf_source_dir()
    guides = []

    # 扫描 pdf_source 下所有 PDF
    for fname in os.listdir(PDF_SOURCE_DIR):
        if not fname.lower().endswith(".pdf"):
            continue
        fpath = os.path.join(PDF_SOURCE_DIR, fname)
        stat = os.stat(fpath)
        guide_name = os.path.splitext(fname)[0]

        # 检查是否有解析结果
        result_subdir = os.path.join(RESULT_DIR, guide_name)
        status = "未解析"
        result_count = 0
        if os.path.isdir(result_subdir):
            result_files = [f for f in os.listdir(result_subdir) if f.startswith("result_") and f.endswith(".json")]
            result_count = len(result_files)
            if result_count > 0:
                status = "已解析"

        guides.append({
            "filename": fname,
            "guide_name": guide_name,
            "size": stat.st_size,
            "import_time": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "status": status,
            "result_count": result_count,
        })

    # 也扫描 result 目录中有结果但 pdf_source 中没有 PDF 的
    if os.path.isdir(RESULT_DIR):
        existing_names = {g["guide_name"] for g in guides}
        for dname in os.listdir(RESULT_DIR):
            dpath = os.path.join(RESULT_DIR, dname)
            if not os.path.isdir(dpath) or dname in existing_names:
                continue
            result_files = [f for f in os.listdir(dpath) if f.startswith("result_") and f.endswith(".json")]
            if result_files:
                guides.append({
                    "filename": "",
                    "guide_name": dname,
                    "size": 0,
                    "import_time": "",
                    "status": "已解析(无源PDF)",
                    "result_count": len(result_files),
                })

    return guides
