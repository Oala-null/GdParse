#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""医保层级 CRUD + CSV 导出路由"""

import logging
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from api.services import insurance_service
from api.services import graph_db_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/insurance", tags=["医保层级"])


class LabelUpdate(BaseModel):
    label: int


@router.get("/{disease_name}")
async def get_hierarchy(disease_name: str):
    """查询医保层级扁平数据"""
    return insurance_service.get_insurance_hierarchy(disease_name)


@router.patch("/{disease_name}/{core_code}")
async def patch_label(disease_name: str, core_code: str, body: LabelUpdate):
    """更新单行 label"""
    if body.label not in (0, 1, 2):
        raise HTTPException(status_code=400, detail="label 必须为 0/1/2")
    result = insurance_service.update_label(disease_name, core_code, body.label)
    if result is None:
        raise HTTPException(status_code=404, detail="记录不存在")
    return result


@router.post("/{disease_name}/rebuild")
async def rebuild(disease_name: str):
    """
    从最新图谱数据重建医保层级。

    v3.10 起调用 compat normalize → 老指南（围手术期+非手术结构）会被自动转换为
    治疗章节数组并注入 路径类型 (legacy 来源)，再走 OR 聚合 + mapping_icd9 命中。
    """
    from api.services.compat_service import normalize_graph_data

    data = graph_db_service.load_graph(disease_name)
    if not data:
        raise HTTPException(status_code=404, detail="指南数据不存在")

    graph_data = normalize_graph_data(data["graph_data"])
    result = insurance_service.rebuild_insurance_hierarchy(
        disease_name=disease_name,
        graph_data=graph_data,
        updated_by="manual",
    )
    return result


@router.get("/{disease_name}/export")
async def export_csv(disease_name: str):
    """导出 CSV 文件"""
    csv_bytes = insurance_service.export_csv(disease_name)
    filename = f"{disease_name}_医保层级.csv"
    encoded_filename = quote(filename)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
        },
    )
