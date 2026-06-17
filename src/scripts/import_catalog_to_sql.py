#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一次性脚本：将 svc_all.xlsx / med_all.xlsx 导入 SQL Server
表结构：catalog_svc(id, code, name, icd_codes, icd_names)、catalog_med(id, code, name)

用法：
  cd GdParse/src
  python scripts/import_catalog_to_sql.py
"""

import json
import os
import sys

import pandas as pd
from sqlalchemy import text

# 复用项目已有的 db_service
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from api.services.db_service import get_connection

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SVC_PATH = os.path.join(_SRC_DIR, "base_db", "svc_all.xlsx")
MED_PATH = os.path.join(_SRC_DIR, "base_db", "med_all.xlsx")
ICD_PATH = os.path.join(_SRC_DIR, "base_db", "核心码映射icd.xlsx")


def _clean_df(path: str) -> pd.DataFrame:
    """读取 Excel 并提取去重后的 (核心码, 核心名称)"""
    df = pd.read_excel(path)
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].str.replace('\n', '', regex=False)
    sub = df[["核心码", "核心名称"]].drop_duplicates()
    sub["核心码"] = sub["核心码"].astype(str).str.strip()
    sub["核心名称"] = sub["核心名称"].astype(str).str.strip()
    sub = sub[(sub["核心码"] != "") & (sub["核心码"] != "nan")]
    return sub


def _load_icd_mapping() -> dict:
    """加载 ICD 映射表，返回 {核心码: {"icd_codes": [...], "icd_names": [...]}}"""
    if not os.path.exists(ICD_PATH):
        print(f"  警告: ICD 映射表不存在 ({ICD_PATH})，ICD 列将为空")
        return {}

    icd_df = pd.read_excel(ICD_PATH)
    # 清洗浮点 core_cd
    icd_df["core_cd"] = icd_df["core_cd"].apply(
        lambda x: str(int(x)) if pd.notna(x) and isinstance(x, float) else str(x)
    )
    icd_df["proc_code"] = icd_df["proc_code"].astype(str).str.strip()
    icd_df["proc_name"] = icd_df["proc_name"].astype(str).str.strip()

    # 去重后聚合
    icd_dedup = icd_df.drop_duplicates(subset=["core_cd", "proc_code", "proc_name"])
    mapping = {}
    for core_cd, group in icd_dedup.groupby("core_cd"):
        mapping[core_cd] = {
            "icd_codes": group["proc_code"].tolist(),
            "icd_names": group["proc_name"].tolist(),
        }
    print(f"  ICD 映射: {len(mapping)} 个核心码")
    return mapping


def main():
    print("读取 Excel ...")
    svc_df = _clean_df(SVC_PATH)
    med_df = _clean_df(MED_PATH)
    icd_mapping = _load_icd_mapping()
    print(f"  svc: {len(svc_df)} 条, med: {len(med_df)} 条")

    with get_connection() as conn:
        # ── 建表（如果已存在先删除重建）──
        print("建表 catalog_svc, catalog_med ...")
        conn.execute(text("""
            IF OBJECT_ID('catalog_svc', 'U') IS NOT NULL DROP TABLE catalog_svc;
            CREATE TABLE catalog_svc (
                id         INT IDENTITY(1,1) PRIMARY KEY,
                code       NVARCHAR(20)  NOT NULL,
                name       NVARCHAR(200) NOT NULL,
                icd_codes  NVARCHAR(MAX) NULL,
                icd_names  NVARCHAR(MAX) NULL
            );
            CREATE INDEX ix_catalog_svc_name ON catalog_svc(name);
            CREATE INDEX ix_catalog_svc_code ON catalog_svc(code);
        """))
        conn.execute(text("""
            IF OBJECT_ID('catalog_med', 'U') IS NOT NULL DROP TABLE catalog_med;
            CREATE TABLE catalog_med (
                id   INT IDENTITY(1,1) PRIMARY KEY,
                code NVARCHAR(20)  NOT NULL,
                name NVARCHAR(200) NOT NULL
            );
            CREATE INDEX ix_catalog_med_name ON catalog_med(name);
            CREATE INDEX ix_catalog_med_code ON catalog_med(code);
        """))

        # ── 批量插入 svc（含 ICD 列）──
        print("导入 svc ...")
        for _, row in svc_df.iterrows():
            code = row["核心码"]
            icd_info = icd_mapping.get(code, {})
            icd_codes_json = json.dumps(icd_info.get("icd_codes", []), ensure_ascii=False)
            icd_names_json = json.dumps(icd_info.get("icd_names", []), ensure_ascii=False)
            conn.execute(
                text("INSERT INTO catalog_svc(code, name, icd_codes, icd_names) "
                     "VALUES(:code, :name, :icd_codes, :icd_names)"),
                {"code": code, "name": row["核心名称"],
                 "icd_codes": icd_codes_json, "icd_names": icd_names_json},
            )

        print("导入 med ...")
        for _, row in med_df.iterrows():
            conn.execute(
                text("INSERT INTO catalog_med(code, name) VALUES(:code, :name)"),
                {"code": row["核心码"], "name": row["核心名称"]},
            )

    # 验证
    with get_connection() as conn:
        svc_count = conn.execute(text("SELECT COUNT(*) FROM catalog_svc")).scalar()
        med_count = conn.execute(text("SELECT COUNT(*) FROM catalog_med")).scalar()
        icd_count = conn.execute(text(
            "SELECT COUNT(*) FROM catalog_svc WHERE icd_names IS NOT NULL AND icd_names != '[]'"
        )).scalar()
        print(f"\n导入完成！catalog_svc: {svc_count} 条 (含ICD映射: {icd_count}), catalog_med: {med_count} 条")

        # 试查一下
        rows = conn.execute(
            text("SELECT TOP 3 code, name, icd_names FROM catalog_svc WHERE name LIKE N'%甲状腺%'")
        ).fetchall()
        print(f"验证查询 (svc LIKE '甲状腺'):")
        for r in rows:
            print(f"  {r[0]} {r[1]} → ICD: {r[2]}")

        rows = conn.execute(
            text("SELECT TOP 3 code, name FROM catalog_med WHERE name LIKE N'%甲状腺%'")
        ).fetchall()
        print(f"验证查询 (med LIKE '甲状腺'): {[(r[0], r[1]) for r in rows]}")


if __name__ == "__main__":
    main()
