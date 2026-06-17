#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用户认证服务
bcrypt 密码哈希 + JWT 签发/验证 + 用户 CRUD
"""

import os
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List

import jwt
from passlib.context import CryptContext
from sqlalchemy import text

from api.services.db_service import get_connection

logger = logging.getLogger(__name__)

# ── JWT 配置 ──
JWT_SECRET = os.environ.get("JWT_SECRET", "gdparse-secret-key-2026")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

# ── 密码哈希 ──
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain: str, hashed: str) -> bool:
    """验证密码"""
    return pwd_ctx.verify(plain, hashed)


def hash_password(plain: str) -> str:
    """哈希密码"""
    return pwd_ctx.hash(plain)


def create_token(username: str, role: str) -> str:
    """签发 JWT token（有效期 24h）"""
    payload = {
        "sub": username,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> Optional[Dict]:
    """验证并解析 JWT token"""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        logger.debug("Token 已过期")
        return None
    except jwt.InvalidTokenError as e:
        logger.debug(f"Token 无效: {e}")
        return None


def authenticate(username: str, password: str) -> Optional[Dict]:
    """验证用户名密码，成功返回用户信息 + token"""
    with get_connection() as conn:
        row = conn.execute(
            text("SELECT id, username, password_hash, display_name, role, is_active FROM users WHERE username = :u"),
            {"u": username},
        ).fetchone()

    if not row:
        return None
    if not row.is_active:
        return None
    if not verify_password(password, row.password_hash):
        return None

    token = create_token(row.username, row.role)
    return {
        "username": row.username,
        "display_name": row.display_name,
        "role": row.role,
        "token": token,
    }


def get_user(username: str) -> Optional[Dict]:
    """获取用户信息"""
    with get_connection() as conn:
        row = conn.execute(
            text("SELECT id, username, display_name, role, created_at, is_active FROM users WHERE username = :u"),
            {"u": username},
        ).fetchone()
    if not row:
        return None
    return {
        "username": row.username,
        "display_name": row.display_name,
        "role": row.role,
        "created_at": str(row.created_at),
        "is_active": row.is_active,
    }


def create_user(username: str, password: str, display_name: str = "", role: str = "editor") -> Dict:
    """创建新用户"""
    hashed = hash_password(password)
    with get_connection() as conn:
        conn.execute(
            text("""
                INSERT INTO users (username, password_hash, display_name, role)
                VALUES (:u, :p, :d, :r)
            """),
            {"u": username, "p": hashed, "d": display_name or username, "r": role},
        )
    return {"username": username, "display_name": display_name or username, "role": role}


def list_users() -> List[Dict]:
    """列出所有用户"""
    with get_connection() as conn:
        rows = conn.execute(
            text("SELECT username, display_name, role, created_at, is_active FROM users ORDER BY id")
        ).fetchall()
    return [
        {
            "username": r.username,
            "display_name": r.display_name,
            "role": r.role,
            "created_at": str(r.created_at),
            "is_active": r.is_active,
        }
        for r in rows
    ]
