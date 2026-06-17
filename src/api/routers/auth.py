#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""认证路由 — 登录、获取当前用户、创建用户（管理员）"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional

from api.services import auth_service
from api.dependencies import get_current_user

router = APIRouter(prefix="/api/auth", tags=["认证"])


class LoginRequest(BaseModel):
    username: str
    password: str


class CreateUserRequest(BaseModel):
    username: str
    password: str
    display_name: Optional[str] = ""
    role: str = "editor"


@router.post("/login")
async def login(req: LoginRequest):
    """用户登录，返回 JWT token"""
    result = auth_service.authenticate(req.username, req.password)
    if not result:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return result


@router.get("/me")
async def get_me(user: dict = Depends(get_current_user)):
    """获取当前登录用户信息"""
    return {
        "username": user["username"],
        "display_name": user["display_name"],
        "role": user["role"],
    }


@router.post("/users")
async def create_user(req: CreateUserRequest, user: dict = Depends(get_current_user)):
    """创建新用户（仅管理员）"""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可创建用户")
    try:
        new_user = auth_service.create_user(req.username, req.password, req.display_name, req.role)
        return new_user
    except Exception as e:
        if "unique" in str(e).lower() or "duplicate" in str(e).lower():
            raise HTTPException(status_code=409, detail="用户名已存在")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/users")
async def list_users(user: dict = Depends(get_current_user)):
    """获取用户列表（仅管理员）"""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可查看用户列表")
    return auth_service.list_users()
