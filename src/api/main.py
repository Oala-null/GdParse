#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GdParse 指南解析工作站 — FastAPI 后端 (v3.1)

启动命令:
  cd GdParse/src
  python -m uvicorn api.main:app --reload --port 8889

访问:
  API 文档: http://localhost:8889/docs
  前端 SPA: http://localhost:8889/
"""

import io
import os
import sys

# Windows 环境下强制 UTF-8 编码，避免 cp1252 charmap 错误
# 必须在所有其他导入之前执行
os.environ['PYTHONUTF8'] = '1'

# 添加 src 和 tool 路径，确保 encoding_fix 可导入
_SRC_DIR_INIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR_INIT not in sys.path:
    sys.path.insert(0, _SRC_DIR_INIT)
_TOOL_DIR_INIT = os.path.join(_SRC_DIR_INIT, "tool")
if _TOOL_DIR_INIT not in sys.path:
    sys.path.insert(0, _TOOL_DIR_INIT)

from tool.encoding_fix import apply as _apply_encoding_fix
_apply_encoding_fix()

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.routers import catalog, guides, search, pipeline, graph, neo4j_sync, auth, insurance

# FastAPI 实例
app = FastAPI(
    title="GdParse 指南解析工作站",
    description="临床指南智能解析 → 医保编码匹配 → 知识图谱",
    version="3.1",
)

# CORS 配置
# 生产环境（内网）可收窄为 allow_origins=["http://192.168.31.62:8889"]
# 当前前端为同源 SPA（FastAPI 直接 serve index.html），CORS 仅影响跨域调用
# 内网环境保持 ["*"] 可接受，风险低
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(auth.router)          # 认证（无需鉴权）
app.include_router(catalog.router)
app.include_router(guides.router)
app.include_router(search.router)
app.include_router(pipeline.router)
app.include_router(graph.router)         # 含鉴权（save 需登录）
app.include_router(neo4j_sync.router)
app.include_router(insurance.router)     # 医保层级 CRUD

# 挂载静态文件（前端 SPA）
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_WEB_DIR = os.path.join(_SRC_DIR, "web")
if os.path.isdir(_WEB_DIR):
    app.mount("/", StaticFiles(directory=_WEB_DIR, html=True), name="frontend")
