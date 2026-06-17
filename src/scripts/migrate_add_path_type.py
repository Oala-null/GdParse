#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
迁移脚本: insurance_hierarchy 路径分类三列
  1. 加列 path_type NVARCHAR(20) NULL（幂等）
  2. 加列 is_surgical_body BIT NULL（幂等）
  3. 加列 path_type_source NVARCHAR(20) NULL（幂等）

用法:
  cd GdParse/src
  python scripts/migrate_add_path_type.py             # 执行 DDL
  python scripts/migrate_add_path_type.py --dry-run   # 只打印不写库
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import text

from api.services.db_service import get_connection


DDL_STEPS = [
    (
        "添加列 path_type",
        """
        IF NOT EXISTS (SELECT 1 FROM sys.columns
                       WHERE object_id = OBJECT_ID('insurance_hierarchy') AND name = 'path_type')
        BEGIN
            ALTER TABLE insurance_hierarchy ADD path_type NVARCHAR(20) NULL
        END
        """,
    ),
    (
        "添加列 is_surgical_body",
        """
        IF NOT EXISTS (SELECT 1 FROM sys.columns
                       WHERE object_id = OBJECT_ID('insurance_hierarchy') AND name = 'is_surgical_body')
        BEGIN
            ALTER TABLE insurance_hierarchy ADD is_surgical_body BIT NULL
        END
        """,
    ),
    (
        "添加列 path_type_source",
        """
        IF NOT EXISTS (SELECT 1 FROM sys.columns
                       WHERE object_id = OBJECT_ID('insurance_hierarchy') AND name = 'path_type_source')
        BEGIN
            ALTER TABLE insurance_hierarchy ADD path_type_source NVARCHAR(20) NULL
        END
        """,
    ),
]


def check_columns(conn) -> dict:
    """检查三列当前是否存在。"""
    cols = ["path_type", "is_surgical_body", "path_type_source"]
    state = {}
    for c in cols:
        row = conn.execute(text(
            "SELECT 1 FROM sys.columns "
            "WHERE object_id = OBJECT_ID('insurance_hierarchy') AND name = :n"
        ), {"n": c}).fetchone()
        state[c] = bool(row)
    return state


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写库")
    args = parser.parse_args()

    print("=" * 70)
    print("insurance_hierarchy 迁移: 路径分类三列 (path_type / is_surgical_body / path_type_source)")
    print(f"dry-run = {args.dry_run}")
    print("=" * 70)

    with get_connection() as conn:
        # 1. 状态前检
        print("\n[前检] 三列存在状态：")
        before = check_columns(conn)
        for k, v in before.items():
            print(f"  {k}: {'存在' if v else '缺失'}")

        # 2. DDL
        for name, sql in DDL_STEPS:
            print(f"\n[DDL] {name}")
            if args.dry_run:
                print("  (dry-run, 跳过执行)")
                continue
            conn.execute(text(sql))
            print("  ✓")

        # 3. 状态后检
        if not args.dry_run:
            print("\n[后检] 三列存在状态：")
            after = check_columns(conn)
            for k, v in after.items():
                marker = "✓" if v else "✗"
                print(f"  {marker} {k}: {'存在' if v else '仍缺失'}")
            if not all(after.values()):
                print("\n⚠️ 有列仍缺失，请人工排查权限或脚本日志")
                sys.exit(1)

    print("\n完成。")


if __name__ == "__main__":
    main()
