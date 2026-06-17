#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
医保目录检索使用示例
"""

from catalog_searcher import MedicalCatalogSearcher


def main():
    # ========== 第一步：初始化检索器 ==========
    print("正在加载医保目录...")
    searcher = MedicalCatalogSearcher()
    print("加载完成！\n")

    # ========== 示例1：搜索药品 ==========
    print("=" * 60)
    print("示例1：搜索药品（关键词：胰岛素）")
    print("=" * 60)

    med_results = searcher.search_medicine("胰岛素")
    print(f"找到 {len(med_results)} 条记录\n")

    # 显示结果
    if not med_results.empty:
        print(med_results[['核心码', '核心名称', '一级目录', '二级目录']].head(10).to_string(index=False))
    print()

    # ========== 示例2：搜索诊疗项目 ==========
    print("=" * 60)
    print("示例2：搜索诊疗项目（关键词：手术）")
    print("=" * 60)

    svc_results = searcher.search_service("手术")
    print(f"找到 {len(svc_results)} 条记录\n")

    # 显示结果
    if not svc_results.empty:
        print(svc_results[['核心码', '核心名称', '二级目录', '费用类别']].head(10).to_string(index=False))
    print()

    # ========== 示例3：验证编码是否存在 ==========
    print("=" * 60)
    print("示例3：验证编码是否存在")
    print("=" * 60)

    # 验证诊疗项目编码
    test_code = "331001003"  # 阑尾切除术
    exists = searcher.validate_code(test_code, catalog_type="svc")
    print()

    # ========== 示例4：获取编码详细信息 ==========
    print("=" * 60)
    print("示例4：获取编码详细信息")
    print("=" * 60)

    if exists:
        detail = searcher.get_code_detail(test_code, catalog_type="svc")
        print(f"\n完整信息：\n{detail.to_string(index=False)}")
    print()

    # ========== 示例5：多关键词搜索 ==========
    print("=" * 60)
    print("示例5：多关键词搜索（关键词：CT|核磁|超声）")
    print("=" * 60)

    results = searcher.quick_search("CT|核磁|超声", catalog_type="svc")
    print(f"\n诊疗项目找到 {len(results.get('service', []))} 条")
    print(f"药品找到 {len(results.get('medicine', []))} 条")
    print()

    # ========== 示例6：搜索并导出结果 ==========
    print("=" * 60)
    print("示例6：搜索结果导出为DataFrame，可自行处理")
    print("=" * 60)

    results = searcher.search_medicine("阿莫西林")
    if not results.empty:
        # 你可以在这里对结果进行任何处理
        print(f"搜索到 {len(results)} 条阿莫西林相关药品")
        print("\n第一条记录的所有字段：")
        for col in results.columns:
            print(f"  {col}: {results.iloc[0][col]}")


if __name__ == "__main__":
    main()
