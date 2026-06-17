#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图谱保存/加载/列表路由（SQL Server 持久化 + 本地缓存）"""

import json
import os

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel
from typing import Any, Optional

from api.dependencies import get_current_user
from api.services import graph_db_service, insurance_service
from api.services.compat_service import normalize_graph_data

import logging
_logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["图谱"])

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEB_DATA_DIR = os.path.join(_SRC_DIR, "web", "data")


class GraphSaveRequest(BaseModel):
    disease: str
    graph_data: Any  # Cytoscape JSON 格式
    guide_name: Optional[str] = ""
    expected_version: Optional[int] = None  # 乐观锁


class GraphRenameRequest(BaseModel):
    old_name: str
    new_name: str


def _rebuild_insurance_safe(disease: str, graph_data: Any, updated_by: str) -> None:
    """BackgroundTasks 包装：医保层级重建失败仅记 warning，不抛"""
    try:
        insurance_service.rebuild_insurance_hierarchy(
            disease_name=disease,
            graph_data=graph_data,
            updated_by=updated_by,
        )
    except Exception as e:
        _logger.warning(f"医保层级重建失败（不阻断保存）: {e}")


@router.post("/graph/save")
async def save_graph(
    req: GraphSaveRequest,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
):
    """保存编辑后的图谱 JSON 到 SQL Server + 本地文件。医保层级重建走后台任务，不阻塞响应。"""
    if not req.disease:
        raise HTTPException(status_code=400, detail="疾病名称不能为空")

    result = graph_db_service.save_graph(
        disease_name=req.disease,
        graph_data=req.graph_data,
        updated_by=user["username"],
        guide_name=req.guide_name or "",
        expected_version=req.expected_version,
    )

    if result["status"] == "conflict":
        raise HTTPException(status_code=409, detail=result["message"])

    # 后台异步重建医保层级，立即返回保存结果
    background_tasks.add_task(
        _rebuild_insurance_safe,
        req.disease, req.graph_data, user["username"],
    )

    return result


@router.get("/graph/load")
async def load_graph(disease: str):
    """加载指南图谱数据（SQL Server → result 目录 → 404）"""
    if not disease:
        raise HTTPException(status_code=400, detail="疾病名称不能为空")

    data = graph_db_service.load_graph(disease)
    if not data:
        raise HTTPException(status_code=404, detail="指南数据不存在")

    # 兼容层: v2 → v3.0
    data["graph_data"] = normalize_graph_data(data["graph_data"])
    return data


@router.get("/graph/load_full")
async def load_graph_full(disease: str):
    """
    一次返回：图谱 + 医保层级（含 match_confidence）。
    详情页用此端点，避免切换 tab 再次发请求。
    """
    if not disease:
        raise HTTPException(status_code=400, detail="疾病名称不能为空")

    data = graph_db_service.load_graph(disease)
    if not data:
        raise HTTPException(status_code=404, detail="指南数据不存在")

    data["graph_data"] = normalize_graph_data(data["graph_data"])
    try:
        data["insurance_hierarchy"] = insurance_service.get_insurance_hierarchy(disease)
    except Exception as e:
        _logger.warning(f"载入医保层级失败（不阻断 load_full）: {e}")
        data["insurance_hierarchy"] = []
    return data


@router.delete("/graph/delete")
async def delete_graph(disease: str, user: dict = Depends(get_current_user)):
    """删除指南数据（需 admin 权限）"""
    if not disease:
        raise HTTPException(status_code=400, detail="疾病名称不能为空")
    if user.get("role") not in ("admin", "editor"):
        raise HTTPException(status_code=403, detail="仅管理员或编辑者可删除指南")

    result = graph_db_service.delete_graph(disease)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail="指南不存在")
    return result


@router.post("/graph/rename")
async def rename_graph(req: GraphRenameRequest, user: dict = Depends(get_current_user)):
    """重命名指南（需 editor/admin 权限）"""
    if not req.old_name or not req.new_name:
        raise HTTPException(status_code=400, detail="名称不能为空")
    if req.old_name == req.new_name:
        raise HTTPException(status_code=400, detail="新旧名称相同")
    if user.get("role") not in ("admin", "editor"):
        raise HTTPException(status_code=403, detail="仅管理员或编辑者可重命名指南")

    result = graph_db_service.rename_graph(req.old_name, req.new_name)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail="指南不存在")
    if result["status"] == "conflict":
        raise HTTPException(status_code=409, detail=result["message"])
    return result


@router.get("/graph/list")
async def list_guides():
    """获取所有已保存指南的摘要列表（首页动态加载用）"""
    return graph_db_service.list_guides()
