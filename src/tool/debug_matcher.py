#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
调试匹配器 - 检查评分细节
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, r"D:\AI\config")

from tool.treatment_matcher import TreatmentMatcher

def debug_match(matcher, treatment_name):
    """详细调试单个匹配"""
    print("\n" + "="*70)
    print(f"调试: {treatment_name}")
    print("="*70)

    # Step 1: 结构化
    structured = matcher._structure_treatment_name(treatment_name)
    print(f"\n【Step 1: 结构化结果】")
    print(f"  主术式: '{structured.main_action}'")
    print(f"  部位: '{structured.body_part}'")
    print(f"  范围: '{structured.scope}'")
    print(f"  入路: '{structured.approach}'")

    # Step 2: 语义召回
    print(f"\n【Step 2: 语义召回 Top5】")
    recall_results = matcher._semantic_recall(treatment_name, top_k=5)

    for i, (idx, sim) in enumerate(recall_results[:5], 1):
        if idx < len(matcher.svc_structured):
            item = matcher.svc_structured[idx]
            print(f"  {i}. {item['name']}")
            print(f"     编码: {item['code']}")
            print(f"     语义相似度: {sim:.4f}")

            # 显示候选的结构化
            cand_structured = item['structured']
            print(f"     候选结构化: 术式='{cand_structured.main_action}' 部位='{cand_structured.body_part}' 范围='{cand_structured.scope}' 入路='{cand_structured.approach}'")

    # Step 3: 完整匹配结果
    print(f"\n【Step 3: 完整匹配结果】")
    result = matcher.match_service(treatment_name)

    print(f"  选中: {result.selected_name}")
    print(f"  编码: {result.selected_code}")
    print(f"  总分: {result.total_score:.2f}")
    print(f"  规则分: {result.rule_score}")
    print(f"  语义分: {result.semantic_score:.2f}")
    print(f"  语义相似度: {result.semantic_similarity:.4f}")

    print(f"\n  评分明细:")
    for detail in result.score_detail:
        status = "✓" if detail.get('matched') else "✗"
        print(f"    {status} {detail['rule']}: {detail['score']}")

    # 显示Top3候选的详细评分
    print(f"\n【Top3 候选详细对比】")
    for i, cand in enumerate(result.top_candidates[:3], 1):
        print(f"\n  #{i}: {cand.name}")
        print(f"      总分: {cand.total_score:.2f} = 规则({cand.rule_score}) + 语义({cand.semantic_score:.2f})")
        print(f"      语义相似度: {cand.semantic_similarity:.4f}")
        print(f"      规则匹配: {cand.score_detail}")

        # 对比结构化
        cand_struct = cand.structured
        print(f"      对比结构化:")
        match_main = "✓" if structured.main_action == cand_struct.main_action else "✗"
        match_body = "✓" if structured.body_part == cand_struct.body_part or (structured.body_part in cand_struct.body_part or cand_struct.body_part in structured.body_part) else "✗"
        match_scope = "✓" if structured.scope == cand_struct.scope else "✗"
        match_approach = "✓" if structured.approach == cand_struct.approach else "✗"
        print(f"        {match_main} 主术式: '{structured.main_action}' vs '{cand_struct.main_action}'")
        print(f"        {match_body} 部位: '{structured.body_part}' vs '{cand_struct.body_part}'")
        print(f"        {match_scope} 范围: '{structured.scope}' vs '{cand_struct.scope}'")
        print(f"        {match_approach} 入路: '{structured.approach}' vs '{cand_struct.approach}'")

    return result


def main():
    print("="*70)
    print("治疗名称匹配器 - 详细调试")
    print("="*70)

    # 初始化
    print("\n初始化匹配器...")
    matcher = TreatmentMatcher()
    print("✓ 初始化完成")

    # 测试用例
    test_cases = [
        "甲状腺全切除术",
        "腹腔镜下盆腔淋巴结清扫术",
        "细针穿刺活检",
    ]

    for name in test_cases:
        debug_match(matcher, name)

    print("\n" + "="*70)
    print("调试完成")
    print("="*70)


if __name__ == "__main__":
    main()
