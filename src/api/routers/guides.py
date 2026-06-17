#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""指南管理路由"""

import os
import re
import shutil
import urllib.parse
from typing import Optional

from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel

from api.services.guide_service import list_guides, PDF_SOURCE_DIR, ensure_pdf_source_dir
from api.services.source_text_service import load_source_text

router = APIRouter(prefix="/api", tags=["指南"])

# 文件名非法字符正则（Windows + 通用安全）
_UNSAFE_CHARS = re.compile(r'[/\\:*?"<>|]')


def _sanitize_filename(name: str) -> str:
    """清洗文件名中的非法字符，替换为 _"""
    return _UNSAFE_CHARS.sub('_', name).strip()


def _resolve_conflict(directory: str, filename: str) -> str:
    """文件名冲突检测：同名时自动加 _1、_2 后缀"""
    base, ext = os.path.splitext(filename)
    candidate = filename
    counter = 1
    while os.path.exists(os.path.join(directory, candidate)):
        candidate = f"{base}_{counter}{ext}"
        counter += 1
    return candidate


@router.get("/guides")
async def get_guides():
    """返回已导入的指南列表和解析状态"""
    return list_guides()


@router.get("/guide/{disease}/source_text")
async def get_guide_source_text(disease: str):
    """
    返回指南 PDF 提取的纯文本与元数据，供前端"指南原文"Tab 使用。

    返回结构: {"text_content": str, "file_name": str|None, "total_pages": int|None, "has_tables": bool}
    404 情况:
      - 指南不存在: {"detail": "指南不存在"}
      - 原文未提取（目录或文件均不存在）: {"detail": "原文未提取，请先运行流水线"}
    """
    result = load_source_text(disease)
    if result is None:
        raise HTTPException(status_code=404, detail="指南不存在")
    if not result.get("text_content"):
        raise HTTPException(status_code=404, detail="原文未提取，请先运行流水线")
    return result


@router.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """上传 PDF 文件到 pdf_source 目录"""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="仅支持 PDF 格式")

    ensure_pdf_source_dir()
    dest = os.path.join(PDF_SOURCE_DIR, file.filename)
    with open(dest, "wb") as f:
        content = await file.read()
        f.write(content)

    return {
        "filename": file.filename,
        "size": len(content),
        "status": "ok",
    }


class DownloadRequest(BaseModel):
    url: str
    custom_filename: Optional[str] = None


@router.post("/download")
async def download_pdf(req: DownloadRequest):
    """从 URL 下载 PDF 到 pdf_source 目录"""
    import urllib.request
    import urllib.error

    ensure_pdf_source_dir()

    # 确定文件名：优先使用 custom_filename
    if req.custom_filename:
        filename = _sanitize_filename(req.custom_filename)
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
    else:
        # 从 URL 推断并 URL 解码
        raw_name = req.url.split("/")[-1].split("?")[0]
        filename = urllib.parse.unquote(raw_name)
        filename = _sanitize_filename(filename)
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"

    # 冲突检测
    filename = _resolve_conflict(PDF_SOURCE_DIR, filename)
    dest = os.path.join(PDF_SOURCE_DIR, filename)

    try:
        urllib.request.urlretrieve(req.url, dest)
        size = os.path.getsize(dest)
        return {"filename": filename, "size": size, "status": "ok"}
    except Exception as e:
        # 清理失败的部分下载
        if os.path.exists(dest):
            os.remove(dest)
        raise HTTPException(status_code=502, detail=f"下载失败: {str(e)}")
