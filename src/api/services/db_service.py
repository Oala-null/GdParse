#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SQL Server 数据库服务
SQLAlchemy Engine 单例 + get_connection 上下文管理器 + 健康检查
"""

import os
import logging
from contextlib import contextmanager
from typing import Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

# ── 连接参数（环境变量可覆盖）──
_SERVER = os.environ.get("GDPARSE_DB_SERVER", "192.168.31.142,1433")
_DATABASE = os.environ.get("GDPARSE_DB_NAME", "GdParse")
_USERNAME = os.environ.get("GDPARSE_DB_USER", "machendong")
_PASSWORD = os.environ.get("GDPARSE_DB_PASSWORD", "")  # 从环境变量/.env 读取，禁止硬编码明文密码
_DRIVER = os.environ.get("GDPARSE_DB_DRIVER", "ODBC Driver 17 for SQL Server")

_engine: Optional[Engine] = None


def get_engine() -> Engine:
    """获取 SQLAlchemy Engine 单例（懒初始化）"""
    global _engine
    if _engine is None:
        url = (
            f"mssql+pyodbc://{_USERNAME}:{_PASSWORD}@{_SERVER}/{_DATABASE}"
            f"?driver={_DRIVER.replace(' ', '+')}&TrustServerCertificate=yes"
        )
        _engine = create_engine(url, pool_size=5, max_overflow=10, pool_recycle=3600)
        logger.info(f"SQL Server Engine 创建完成: {_SERVER}/{_DATABASE}")
    return _engine


@contextmanager
def get_connection():
    """获取数据库连接的上下文管理器"""
    engine = get_engine()
    conn = engine.connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def health_check() -> bool:
    """检查数据库连通性"""
    try:
        with get_connection() as conn:
            result = conn.execute(text("SELECT 1"))
            return result.scalar() == 1
    except Exception as e:
        logger.warning(f"数据库健康检查失败: {e}")
        return False
