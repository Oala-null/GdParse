#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GdParse 数据库初始化脚本
创建 users / guide_graphs / guide_edit_history / gcd_guideline_map / insurance_hierarchy 五张表 + 索引 + 初始管理员

用法:
  cd GdParse/src
  python scripts/init_gdparse_db.py
"""

import sys
import os

# 加 src 到路径，方便引用 db_service
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from passlib.context import CryptContext
import pyodbc

# ── SQL Server 连接参数（环境变量可覆盖）──
SERVER = os.environ.get("GDPARSE_DB_SERVER", "192.168.31.142,1433")
DATABASE = os.environ.get("GDPARSE_DB_NAME", "GdParse")
USERNAME = os.environ.get("GDPARSE_DB_USER", "machendong")
PASSWORD = os.environ.get("GDPARSE_DB_PASSWORD", "")  # 从环境变量/.env 读取，禁止硬编码明文密码
_driver_name = os.environ.get("GDPARSE_DB_DRIVER", "ODBC Driver 17 for SQL Server")
DRIVER = f"{{{_driver_name}}}" if not _driver_name.startswith("{") else _driver_name

# ── bcrypt 上下文 ──
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

DDL_STATEMENTS = [
    # 1. 用户表
    """
    IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='users' AND xtype='U')
    BEGIN
        CREATE TABLE users (
            id           INT IDENTITY PRIMARY KEY,
            username     NVARCHAR(50)  UNIQUE NOT NULL,
            password_hash NVARCHAR(200) NOT NULL,
            display_name NVARCHAR(100),
            role         NVARCHAR(20)  DEFAULT 'editor',
            created_at   DATETIME      DEFAULT GETDATE(),
            is_active    BIT           DEFAULT 1
        )
    END
    """,
    # 2. 图谱主表 (SSOT)
    """
    IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='guide_graphs' AND xtype='U')
    BEGIN
        CREATE TABLE guide_graphs (
            id               INT IDENTITY PRIMARY KEY,
            disease_name     NVARCHAR(100) UNIQUE NOT NULL,
            guide_name       NVARCHAR(200),
            graph_data       NVARCHAR(MAX) NOT NULL,
            source_pdf       NVARCHAR(500),
            pipeline_version NVARCHAR(20)  DEFAULT 'v3.0',
            version          INT           DEFAULT 1,
            updated_by       NVARCHAR(50),
            created_at       DATETIME      DEFAULT GETDATE(),
            updated_at       DATETIME      DEFAULT GETDATE()
        )
    END
    """,
    # 3. 编辑历史表
    """
    IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='guide_edit_history' AND xtype='U')
    BEGIN
        CREATE TABLE guide_edit_history (
            id           INT IDENTITY PRIMARY KEY,
            disease_name NVARCHAR(100) NOT NULL,
            graph_data   NVARCHAR(MAX) NOT NULL,
            version      INT           NOT NULL,
            updated_by   NVARCHAR(50),
            created_at   DATETIME      DEFAULT GETDATE()
        )
    END
    """,
    # 4. GCD 指南匹配表
    """
    IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='gcd_guideline_map' AND xtype='U')
    BEGIN
        CREATE TABLE gcd_guideline_map (
            id              INT IDENTITY PRIMARY KEY,
            guideline_name  NVARCHAR(200) NOT NULL,
            disease_name    NVARCHAR(200) NOT NULL,
            icd10_code      VARCHAR(20)   NOT NULL,
            gcd_id          VARCHAR(100)  NOT NULL,
            dip_code        VARCHAR(100),
            dip_name        NVARCHAR(300),
            item_code       VARCHAR(20)   NOT NULL,
            item_name       NVARCHAR(200),
            in_gcd          BIT           NOT NULL,
            source          VARCHAR(20)   DEFAULT 'code_match',
            created_at      DATETIME      DEFAULT GETDATE()
        )
    END
    """,
    # 5. 医保层级表
    """
    IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='insurance_hierarchy' AND xtype='U')
    BEGIN
        CREATE TABLE insurance_hierarchy (
            id                  INT IDENTITY PRIMARY KEY,
            disease_name        NVARCHAR(200) NOT NULL,
            catalog_type        NVARCHAR(10)  NOT NULL,
            l1_code             NVARCHAR(20),
            l1_name             NVARCHAR(100),
            l2_code             NVARCHAR(20),
            l2_name             NVARCHAR(100),
            comprehensive_code  NVARCHAR(20),
            comprehensive_name  NVARCHAR(200),
            core_code           NVARCHAR(20)  NOT NULL,
            core_name           NVARCHAR(200) NOT NULL,
            expand_reason       NVARCHAR(MAX),
            label               TINYINT       DEFAULT 0,
            match_confidence    DECIMAL(5,2)  NULL,
            source_chapter      NVARCHAR(200),
            source_treatment    NVARCHAR(200),
            path_type           NVARCHAR(20)  NULL,
            is_surgical_body    BIT           NULL,
            path_type_source    NVARCHAR(20)  NULL,
            updated_at          DATETIME      DEFAULT GETDATE(),
            updated_by          NVARCHAR(50),

            CONSTRAINT uq_disease_core UNIQUE (disease_name, core_code),
            CONSTRAINT ck_insurance_label CHECK (label IN (0, 1, 2))
        )
    END
    """,
    # ── ALTER 兼容（已存在表的渐进升级，重复执行幂等）──
    """
    IF NOT EXISTS (SELECT 1 FROM sys.columns
                   WHERE object_id = OBJECT_ID('insurance_hierarchy') AND name = 'match_confidence')
    BEGIN
        ALTER TABLE insurance_hierarchy ADD match_confidence DECIMAL(5,2) NULL
    END
    """,
    """
    IF NOT EXISTS (SELECT 1 FROM sys.columns
                   WHERE object_id = OBJECT_ID('insurance_hierarchy') AND name = 'path_type')
    BEGIN
        ALTER TABLE insurance_hierarchy ADD path_type NVARCHAR(20) NULL
    END
    """,
    """
    IF NOT EXISTS (SELECT 1 FROM sys.columns
                   WHERE object_id = OBJECT_ID('insurance_hierarchy') AND name = 'is_surgical_body')
    BEGIN
        ALTER TABLE insurance_hierarchy ADD is_surgical_body BIT NULL
    END
    """,
    """
    IF NOT EXISTS (SELECT 1 FROM sys.columns
                   WHERE object_id = OBJECT_ID('insurance_hierarchy') AND name = 'path_type_source')
    BEGIN
        ALTER TABLE insurance_hierarchy ADD path_type_source NVARCHAR(20) NULL
    END
    """,
    """
    IF NOT EXISTS (SELECT 1 FROM sys.check_constraints
                   WHERE parent_object_id = OBJECT_ID('insurance_hierarchy') AND name = 'ck_insurance_label')
    BEGIN
        ALTER TABLE insurance_hierarchy WITH NOCHECK
            ADD CONSTRAINT ck_insurance_label CHECK (label IN (0, 1, 2))
    END
    """,
    # 索引
    "IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='idx_users_username') CREATE UNIQUE INDEX idx_users_username ON users(username)",
    "IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='idx_guide_graphs_disease') CREATE UNIQUE INDEX idx_guide_graphs_disease ON guide_graphs(disease_name)",
    "IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='idx_history_disease') CREATE INDEX idx_history_disease ON guide_edit_history(disease_name)",
    "IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='idx_history_created') CREATE INDEX idx_history_created ON guide_edit_history(disease_name, created_at DESC)",
    # GCD 倒查索引
    "IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='ix_gcd_item_code') CREATE INDEX ix_gcd_item_code ON gcd_guideline_map(item_code)",
    "IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='ix_gcd_gcd_id') CREATE INDEX ix_gcd_gcd_id ON gcd_guideline_map(gcd_id)",
    "IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='ix_gcd_icd10') CREATE INDEX ix_gcd_icd10 ON gcd_guideline_map(icd10_code)",
    "IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='ix_gcd_guideline') CREATE INDEX ix_gcd_guideline ON gcd_guideline_map(guideline_name)",
    # 医保层级索引
    "IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='ix_insurance_disease') CREATE INDEX ix_insurance_disease ON insurance_hierarchy(disease_name)",
]



# ── 初始用户列表 ──
INITIAL_USERS = [
    {"username": "admin", "password": "admin123", "display_name": "管理员", "role": "admin"},
    {"username": "editor1", "password": "Editor@2026", "display_name": "编辑1", "role": "editor"},
    {"username": "editor2", "password": "Editor@2026", "display_name": "编辑2", "role": "editor"},
    {"username": "editor3", "password": "Editor@2026", "display_name": "编辑3", "role": "editor"},
    {"username": "editor4", "password": "Editor@2026", "display_name": "编辑4", "role": "editor"},
    {"username": "editor5", "password": "Editor@2026", "display_name": "编辑5", "role": "editor"},
]


def main():
    conn_str = (
        f"DRIVER={DRIVER};"
        f"SERVER={SERVER};"
        f"DATABASE={DATABASE};"
        f"UID={USERNAME};"
        f"PWD={PASSWORD};"
        "TrustServerCertificate=yes;"
    )

    print(f"连接 SQL Server: {SERVER}/{DATABASE} ...")
    try:
        conn = pyodbc.connect(conn_str, timeout=10)
    except Exception as e:
        print(f"连接失败: {e}")
        sys.exit(1)

    cursor = conn.cursor()

    # ── 执行 DDL ──
    print("执行建表 DDL ...")
    for i, stmt in enumerate(DDL_STATEMENTS):
        stmt = stmt.strip()
        if not stmt:
            continue
        try:
            cursor.execute(stmt)
            conn.commit()
            print(f"  DDL #{i+1} 执行成功")
        except Exception as e:
            if "already exists" in str(e).lower():
                print(f"  DDL #{i+1} 已存在，跳过")
                continue
            print(f"  DDL #{i+1} 失败: {e}")
    print("建表完成")

    # ── 批量创建用户 ──
    print("\n创建初始用户...")
    created = 0
    skipped = 0
    failed = 0
    for user in INITIAL_USERS:
        pw_hash = pwd_ctx.hash(user["password"])
        try:
            cursor.execute("""
                IF NOT EXISTS (SELECT 1 FROM users WHERE username = ?)
                BEGIN
                    INSERT INTO users (username, password_hash, display_name, role)
                    VALUES (?, ?, ?, ?)
                END
            """, user["username"],
                 user["username"], pw_hash,
                 user["display_name"], user["role"])
            conn.commit()
            # 检查是否实际插入了行
            if cursor.rowcount > 0:
                print(f"  ✓ 创建 {user['username']} ({user['role']})")
                created += 1
            else:
                print(f"  - 跳过 {user['username']}（已存在）")
                skipped += 1
        except Exception as e:
            print(f"  ✗ 失败 {user['username']}: {e}")
            failed += 1

    # ── 结果摘要 ──
    print(f"\n用户创建摘要: 成功 {created} / 跳过 {skipped} / 失败 {failed}")
    print(f"  admin  密码: admin123")
    print(f"  editor1-5 初始密码: Editor@2026（建议首次登录后修改）")

    cursor.close()
    conn.close()
    print("\n数据库初始化完毕")


if __name__ == "__main__":
    main()
