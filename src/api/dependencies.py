#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FastAPI 依赖注入 — 认证中间件"""

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from api.services import auth_service

_security = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(_security),
) -> dict:
    """从 Authorization header 解析 JWT，返回用户信息"""
    if not credentials:
        raise HTTPException(status_code=401, detail="未提供认证信息")

    payload = auth_service.decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="Token 无效或已过期")

    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=401, detail="Token 格式错误")

    user = auth_service.get_user(username)
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    if not user.get("is_active"):
        raise HTTPException(status_code=401, detail="用户已禁用")

    return user
