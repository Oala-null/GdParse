#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""搜索路由 — Tavily 联网搜索指南 PDF"""

import os
import logging

from fastapi import APIRouter, Query

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["搜索"])

# Tavily 域名白名单
_INCLUDE_DOMAINS = [
    "nhc.gov.cn",        # 国家卫健委
    "cma.org.cn",        # 中华医学会
    "guideline.cn",      # 中国指南网
    "nccn.org",          # NCCN
    "who.int",           # WHO
    "csco.org.cn",       # CSCO
    "pubmed.ncbi.nlm.nih.gov",
]


@router.get("/search")
async def search_guides(q: str = Query(..., description="搜索关键词")):
    """
    联网搜索指南 PDF（Tavily API）
    search_depth=advanced，限定医学权威域名
    """
    from dotenv import load_dotenv
    load_dotenv()

    api_key = os.environ.get("TAVILY_API_KEY", "")
    if not api_key:
        return {
            "query": q,
            "results": [],
            "message": "Tavily API Key 未配置。请在 .env 中设置 TAVILY_API_KEY。",
        }

    search_query = f"{q} 诊疗指南 PDF"

    try:
        from tavily import TavilyClient
        client = TavilyClient(api_key=api_key)
        response = client.search(
            query=search_query,
            search_depth="advanced",
            include_domains=_INCLUDE_DOMAINS,
            max_results=10,
        )
        results = []
        for item in response.get("results", []):
            results.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("content", "")[:200],
                "source": item.get("url", "").split("/")[2] if "/" in item.get("url", "") else "",
            })
        return {"query": search_query, "results": results}

    except ImportError:
        return {
            "query": search_query,
            "results": [],
            "message": "tavily-python 未安装。请运行 pip install tavily-python。",
        }
    except Exception as e:
        error_msg = str(e)
        if "quota" in error_msg.lower() or "limit" in error_msg.lower():
            msg = "搜索服务额度已用尽，请稍后重试"
        else:
            msg = f"搜索服务暂不可用: {error_msg}"
        logger.warning(f"Tavily 搜索失败: {e}")
        return {"query": search_query, "results": [], "message": msg}
