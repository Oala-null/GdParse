#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
迁移脚本: insurance_hierarchy
  1. 加列 match_confidence DECIMAL(5,2) NULL（幂等）
  2. 加 CHECK 约束 ck_insurance_label CHECK (label IN (0,1,2))（幂等，先 NOCHECK 跳过历史校验）
  3. 校验现有 label 是否落在 {0,1,2}，越界打印
  4. 从 guide_graphs.graph_data 回填 match_confidence

用法:
  cd GdParse/src
  python scripts/migrate_add_match_confidence.py            # 全量回填
  python scripts/migrate_add_match_confidence.py --dry-run  # 只打印不写库
"""

import argparse
import json
import os
import sys
from typing import Dict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import text

from api.services.db_service import get_connection


DDL_STEPS = [
    (
        "添加列 match_confidence",
        """
        IF NOT EXISTS (SELECT 1 FROM sys.columns
                       WHERE object_id = OBJECT_ID('insurance_hierarchy') AND name = 'match_confidence')
        BEGIN
            ALTER TABLE insurance_hierarchy ADD match_confidence DECIMAL(5,2) NULL
        END
        """,
    ),
    (
        "添加 CHECK (label IN (0,1,2))",
        """
        IF NOT EXISTS (SELECT 1 FROM sys.check_constraints
                       WHERE parent_object_id = OBJECT_ID('insurance_hierarchy') AND name = 'ck_insurance_label')
        BEGIN
            ALTER TABLE insurance_hierarchy WITH NOCHECK
                ADD CONSTRAINT ck_insurance_label CHECK (label IN (0, 1, 2))
        END
        """,
    ),
]


def extract_confidence_map(graph_json_str: str) -> Dict[str, float]:
    """
    从 guide_graphs.graph_data JSON 提取 core_code → match_confidence。
    同 core_code 取最高分（与 insurance_service._extract_coded_items 一致）。
    """
    try:
        data = json.loads(graph_json_str)
    except Exception:
        return {}

    if isinstance(data, dict) and "graph_data" in data and isinstance(data["graph_data"], dict):
        data = data["graph_data"]

    best: Dict[str, float] = {}
    for chapter in data.get("治疗章节") or []:
        for treatment in chapter.get("治疗措施") or []:
            for exp in treatment.get("展开项目") or []:
                code = (exp.get("医保核心编码") or "").strip()
                if not code:
                    continue
                conf = exp.get("匹配置信度")
                if conf is None:
                    continue
                try:
                    conf = float(conf)
                except (TypeError, ValueError):
                    continue
                if code not in best or conf > best[code]:
                    best[code] = conf
    return best


def validate_labels(conn) -> int:
    """检查现有 label 是否合法。返回越界条数。"""
    rows = conn.execute(text(
        "SELECT disease_name, core_code, label FROM insurance_hierarchy WHERE label NOT IN (0,1,2)"
    )).fetchall()
    if not rows:
        print("[校验] label 全部合法（0/1/2）")
        return 0
    print(f"[校验] 发现 {len(rows)} 条 label 越界：")
    for r in rows:
        print(f"  {r.disease_name} / {r.core_code} → label={r.label}")
    return len(rows)


def backfill(conn, dry_run: bool) -> Dict[str, int]:
    """回填 match_confidence。返回每个指南更新的行数。"""
    guides = conn.execute(text(
        "SELECT disease_name, graph_data FROM guide_graphs ORDER BY disease_name"
    )).fetchall()

    summary: Dict[str, int] = {}
    for g in guides:
        conf_map = extract_confidence_map(g.graph_data)
        if not conf_map:
            summary[g.disease_name] = 0
            continue

        # 查这个指南在 hierarchy 表里有哪些 core_code
        ins_codes = {
            r.core_code for r in conn.execute(text(
                "SELECT core_code FROM insurance_hierarchy WHERE disease_name = :d"
            ), {"d": g.disease_name}).fetchall()
        }

        applied = 0
        for code, conf in conf_map.items():
            if code not in ins_codes:
                continue
            if dry_run:
                applied += 1
                continue
            conn.execute(text("""
                UPDATE insurance_hierarchy
                SET match_confidence = :c
                WHERE disease_name = :d AND core_code = :code
            """), {"c": round(conf, 2), "d": g.disease_name, "code": code})
            applied += 1

        summary[g.disease_name] = applied

    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写库")
    parser.add_argument("--skip-ddl", action="store_true", help="跳过 DDL，仅回填")
    args = parser.parse_args()

    print("=" * 70)
    print(f"insurance_hierarchy 迁移: match_confidence + label CHECK")
    print(f"dry-run = {args.dry_run}")
    print("=" * 70)

    with get_connection() as conn:
        # 1. DDL
        if not args.skip_ddl:
            for name, sql in DDL_STEPS:
                print(f"\n[DDL] {name}")
                if args.dry_run:
                    print("  (dry-run, 跳过执行)")
                    continue
                conn.execute(text(sql))
                print("  ✓")

        # 2. 校验 label
        print("\n[校验 label]")
        validate_labels(conn)

        # 3. 回填 match_confidence
        print("\n[回填 match_confidence]")
        summary = backfill(conn, args.dry_run)
        total = sum(summary.values())
        print(f"\n共 {len(summary)} 个指南, 累计更新 {total} 行")
        for name, n in summary.items():
            if n > 0:
                print(f"  {name}: {n} 行")

    print("\n完成。")


if __name__ == "__main__":
    main()
