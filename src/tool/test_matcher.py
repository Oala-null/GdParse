#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TreatmentMatcher 测试脚本
用于验证治疗名称智能匹配功能
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tool.treatment_matcher import TreatmentMatcher


def test_structure_extraction():
    """测试治疗名称结构化抽取"""
    print("=" * 70)
    print("测试1: 治疗名称结构化抽取")
    print("=" * 70)

    matcher = TreatmentMatcher()

    test_names = [
        "甲状腺全切除术",
        "腹腔镜下盆腔淋巴结清扫术",
        "乳腺癌根治术",
        "经内镜气管内肿瘤切除术",
        "部分胃切除术",
        "开放性前列腺切除术",
        "细针穿刺活检",
    ]

    for name in test_names:
        structured = matcher._structure_treatment_name(name)
        print(f"\n输入: {name}")
        print(f"  主术式: {structured.main_action}")
        print(f"  部位: {structured.body_part}")
        print(f"  范围: {structured.scope}")
        print(f"  入路: {structured.approach}")


def test_matching():
    """测试完整匹配流程"""
    print("\n" + "=" * 70)
    print("测试2: 完整匹配流程")
    print("=" * 70)

    matcher = TreatmentMatcher()

    test_cases = [
        ("甲状腺全切除术", "诊疗项目"),
        ("细针穿刺活检", "诊疗项目"),
        ("左甲状腺素钠", "药品"),
    ]

    for name, ttype in test_cases:
        print(f"\n测试: {name} ({ttype})")
        print("-" * 50)

        result = matcher.match(name, ttype)

        print(f"  选中编码: {result.selected_code}")
        print(f"  选中名称: {result.selected_name}")
        print(f"  总分: {result.total_score:.2f}")
        print(f"  规则分: {result.rule_score}")
        print(f"  语义分: {result.semantic_score:.2f}")
        print(f"  语义相似度: {result.semantic_similarity:.4f}")
        print(f"  模糊标记: {result.flag_ambiguous}")

        if result.score_detail:
            print("  评分明细:")
            for detail in result.score_detail:
                status = "✓" if detail.get("matched") else "✗"
                print(f"    {status} {detail['rule']}: {detail['score']}")


def test_to_dict():
    """测试结果转字典"""
    print("\n" + "=" * 70)
    print("测试3: 结果转字典（用于JSON输出）")
    print("=" * 70)

    matcher = TreatmentMatcher()

    result = matcher.match("甲状腺全切除术", "诊疗项目")
    result_dict = matcher.to_dict(result)

    import json
    print("\nJSON输出:")
    print(json.dumps(result_dict, ensure_ascii=False, indent=2))


def main():
    """主函数"""
    print("\n")
    print("█" * 70)
    print("█" + " " * 68 + "█")
    print("█" + "   TreatmentMatcher 测试".center(68) + "█")
    print("█" + " " * 68 + "█")
    print("█" * 70)

    try:
        test_structure_extraction()
        test_matching()
        test_to_dict()

        print("\n" + "=" * 70)
        print("所有测试完成！")
        print("=" * 70)

    except Exception as e:
        print(f"\n测试失败: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == "__main__":
    exit(main())
