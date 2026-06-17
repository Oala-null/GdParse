#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成三阶段AI处理的Prompt
可以复制到Kimi网页版或其他AI平台使用
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from guide_processor import GuideProcessor


def main():
    # 指定指南名称和目标疾病
    guide_name = "甲状腺癌"
    target_disease = "甲状腺恶性肿瘤"

    # 创建处理器（只用于生成Prompt，不调用API）
    processor = GuideProcessor()

    # 加载指南原文
    processor.load_guide_text(guide_name)

    print("="*70)
    print("三阶段AI处理Prompt生成器")
    print("="*70)
    print(f"\n指南: {guide_name}")
    print(f"目标疾病: {target_disease}")

    # ========== 第1阶段Prompt ==========
    print("\n" + "="*70)
    print("【第1阶段】语义解析 - Prompt")
    print("="*70)
    print("\n请复制以下内容到Kimi：\n")

    prompt1 = processor.stage1_semantic_parse_prompt(
        target_disease=target_disease,
        max_chars=15000
    )

    # 保存到文件
    with open(f"prompt_stage1_{guide_name}.txt", "w", encoding="utf-8") as f:
        f.write(prompt1)
    print(f"已保存到: prompt_stage1_{guide_name}.txt")

    # 显示前500字符
    print("\n" + "-"*70)
    print("Prompt预览（前500字符）：")
    print("-"*70)
    print(prompt1[:500] + "...")

    # ========== 等待用户输入第1阶段结果 ==========
    input("\n\n>>> 请将第1阶段的Prompt复制到Kimi，获得结果后按回车继续...")

    # 这里应该读取第1阶段的结果
    # 为演示，我们使用模拟数据
    semantic_result = processor._mock_stage1_result(target_disease)
    processor.semantic_result = semantic_result

    treatment_names = processor._extract_treatment_names(semantic_result)

    # ========== 第2阶段Prompt ==========
    print("\n" + "="*70)
    print("【第2阶段】关键词拓展 - Prompt")
    print("="*70)
    print("\n请复制以下内容到Kimi：\n")

    prompt2 = processor.stage2_keyword_expansion_prompt(treatment_names)

    # 保存到文件
    with open(f"prompt_stage2_{guide_name}.txt", "w", encoding="utf-8") as f:
        f.write(prompt2)
    print(f"已保存到: prompt_stage2_{guide_name}.txt")

    # 显示完整内容
    print("\n" + "-"*70)
    print("完整Prompt：")
    print("-"*70)
    print(prompt2)

    input("\n\n>>> 请将第2阶段的Prompt复制到Kimi，获得结果后按回车继续...")

    # ========== 第3阶段Prompt ==========
    print("\n" + "="*70)
    print("【第3阶段】编码匹配 - Prompt")
    print("="*70)
    print("\n（需要先用第2阶段的关键词检索医保目录，然后提供检索结果）")

    # 模拟第2阶段执行
    keyword_mapping = processor._mock_stage2_result(treatment_names)
    search_results = processor.execute_stage2_search(keyword_mapping)

    prompt3 = processor.stage3_code_matching_prompt(semantic_result, search_results)

    # 保存到文件
    with open(f"prompt_stage3_{guide_name}.txt", "w", encoding="utf-8") as f:
        f.write(prompt3)
    print(f"已保存到: prompt_stage3_{guide_name}.txt")

    # 显示前800字符
    print("\n" + "-"*70)
    print("Prompt预览（前800字符）：")
    print("-"*70)
    print(prompt3[:800] + "...")

    print("\n" + "="*70)
    print("所有Prompt已生成完毕！")
    print("="*70)


if __name__ == "__main__":
    main()
