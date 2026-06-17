#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""目录数据路由"""

from fastapi import APIRouter, Query
from api.services.catalog_service import load_catalog, search_catalog

router = APIRouter(prefix="/api", tags=["目录"])


@router.get("/catalog/all")
async def get_catalog_all():
    """返回 svc_all + med_all 精简数据（编码+名称）— 流水线/旧接口"""
    return load_catalog()


@router.get("/catalog/search")
async def catalog_search(
    q: str = Query(..., min_length=2, description="搜索关键词"),
    mode: str = Query("name", description="name=名称搜索, code=编码前缀"),
    limit: int = Query(20, ge=1, le=50, description="最大返回条数"),
):
    """从 SQL Server 搜索编码目录（前端联想用）"""
    return search_catalog(q=q, mode=mode, limit=limit)
