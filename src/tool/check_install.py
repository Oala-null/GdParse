#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
验证安装是否完整
"""

import sys
import os

print("="*70)
print("验证 TreatmentMatcher 依赖安装")
print("="*70)
print()

# 检查路径
print("【Python路径】")
for i, p in enumerate(sys.path[:5]):
    print(f"  {i+1}. {p}")
print()

# 检查关键包
print("【核心依赖检查】")

checks = [
    ("pandas", "pandas", "数据处理"),
    ("numpy", "numpy", "数值计算"),
    ("sklearn", "scikit-learn", "机器学习"),
    ("openpyxl", "openpyxl", "Excel读取"),
    ("faiss", "faiss-cpu", "向量检索"),
    ("sentence_transformers", "sentence-transformers", "语义模型"),
    ("torch", "torch", "深度学习框架"),
]

all_ok = True
for module_name, pkg_name, desc in checks:
    try:
        __import__(module_name)
        print(f"  ✓ {pkg_name:20s} - {desc}")
    except ImportError:
        print(f"  ✗ {pkg_name:20s} - {desc} [未安装]")
        if pkg_name in ["faiss-cpu", "sentence-transformers", "torch"]:
            all_ok = False

print()

# 尝试初始化匹配器
print("【TreatmentMatcher 初始化测试】")
try:
    # 添加项目路径
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from tool.treatment_matcher import TreatmentMatcher, EMBEDDING_AVAILABLE, FAISS_AVAILABLE

    print(f"  EMBEDDING_AVAILABLE: {EMBEDDING_AVAILABLE}")
    print(f"  FAISS_AVAILABLE: {FAISS_AVAILABLE}")

    if EMBEDDING_AVAILABLE and FAISS_AVAILABLE:
        print("  ✓ 完整版环境就绪")
        print()
        print("正在初始化匹配器（首次需要下载模型，约400MB）...")
        matcher = TreatmentMatcher()
        print("  ✓ 匹配器初始化成功")

        # 简单测试
        print()
        print("【功能测试】")
        result = matcher.match("甲状腺全切除术", "诊疗项目")
        print(f"  输入: 甲状腺全切除术")
        print(f"  输出: {result.selected_name}")
        print(f"  编码: {result.selected_code}")
        print(f"  总分: {result.total_score:.2f}")
        print(f"  语义相似度: {result.semantic_similarity:.4f}")

        if result.semantic_similarity > 0.5:
            print("  ✓ 语义模型工作正常")
        else:
            print("  ⚠ 语义相似度偏低，可能模型未加载")

    elif EMBEDDING_AVAILABLE:
        print("  ⚠ 半完整版：有语义模型，无FAISS（使用暴力搜索）")
    else:
        print("  ✗ 精简版：无语义模型，仅使用规则匹配")
        print("    建议安装完整版以获得更好效果")

except Exception as e:
    print(f"  ✗ 初始化失败: {e}")
    import traceback
    traceback.print_exc()

print()
print("="*70)

if all_ok:
    print("✓ 完整版安装验证通过")
else:
    print("✗ 缺少关键依赖，请安装: pip install faiss-cpu sentence-transformers")
    print("  如果C盘空间不足，请使用 D:\AI\config 作为安装目标")

print("="*70)
