#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Neo4j 同步路由"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Any

router = APIRouter(prefix="/api", tags=["Neo4j"])


class SyncRequest(BaseModel):
    disease: str
    graph_data: Any  # 流水线输出的完整 JSON


@router.post("/neo4j/sync")
async def sync_to_neo4j(req: SyncRequest):
    """将图谱数据同步到 Neo4j（幂等操作）"""
    if not req.disease:
        raise HTTPException(status_code=400, detail="疾病名称不能为空")

    try:
        from api.services.neo4j_service import write_graph_to_neo4j
        nodes, edges = write_graph_to_neo4j(req.graph_data, req.disease)
        return {"status": "ok", "nodes": nodes, "edges": edges}
    except ImportError:
        raise HTTPException(status_code=503, detail="Neo4j 驱动未安装。请运行: pip install neo4j")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Neo4j 同步失败: {str(e)}")
