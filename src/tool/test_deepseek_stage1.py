#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DeepSeek V3 Stage 1 质量验证脚本

使用甲状腺癌指南的 text.txt 调用 DeepSeek V3 API，
对比 Kimi 基准（stage1_semantic_parse_record.json），
输出对比报告。

用法:
  cd GdParse/src
  python tool/test_deepseek_stage1.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tool.guide_processor import run_stage1


def count_treatment_items(parsed: dict) -> list[str]:
    """从语义解析结果中提取所有治疗名称"""
    names = []
    for chapter in parsed.get("治疗章节", []):
        for item in chapter.get("治疗措施", []):
            name = item.get("治疗名称", "")
            if name:
                names.append(name)
    return names


def main():
    _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    guide_name = "甲状腺癌"
    disease_name = "甲状腺恶性肿瘤"
    result_dir = os.path.join(_src_dir, "result")

    # ========== 1. 调用 DeepSeek V3 Stage 1 ==========
    print("=" * 70)
    print("DeepSeek V3 Stage 1 质量验证")
    print("=" * 70)

    print("\n【步骤 1】调用 DeepSeek V3 执行 Stage 1 ...")
    deepseek_result = run_stage1(guide_name, disease_name)

    # 另存一份测试输出
    test_output_dir = os.path.join(result_dir, guide_name, "intermediate")
    os.makedirs(test_output_dir, exist_ok=True)
    test_output_path = os.path.join(test_output_dir, "stage1_deepseek_test.json")
    with open(test_output_path, 'w', encoding='utf-8') as f:
        json.dump(deepseek_result, f, ensure_ascii=False, indent=2)
    print(f"  DeepSeek 输出已保存: {test_output_path}")

    # ========== 2. 加载 Kimi 基准 ==========
    print("\n【步骤 2】加载 Kimi 基准 ...")
    kimi_record_path = os.path.join(result_dir, guide_name, "intermediate",
                                     "stage1_semantic_parse_record.json")
    kimi_result = None
    if os.path.exists(kimi_record_path):
        with open(kimi_record_path, 'r', encoding='utf-8') as f:
            record = json.load(f)
        kimi_result = record.get("parsed_result")
        print(f"  Kimi 基准已加载")
    else:
        print(f"  ⚠️ Kimi 基准文件不存在: {kimi_record_path}")
        print(f"     将仅展示 DeepSeek 输出（无对比）")

    # ========== 3. 对比报告 ==========
    print("\n" + "=" * 70)
    print("对比报告")
    print("=" * 70)

    # 3a. JSON 结构完整性
    print("\n--- JSON 结构完整性 ---")
    print(f"  DeepSeek 返回: ✅ JSON 可解析 (response_format: json_object 生效)")
    ds_keys = set(deepseek_result.keys())
    print(f"  顶层字段: {sorted(ds_keys)}")

    expected_keys = {"疾病信息", "治疗章节"}
    missing = expected_keys - ds_keys
    if missing:
        print(f"  ⚠️ 缺少预期字段: {missing}")
    else:
        print(f"  ✅ 必要字段齐全")

    # 3b. 治疗项目数量
    ds_names = count_treatment_items(deepseek_result)
    print(f"\n--- 治疗项目数量 ---")
    print(f"  DeepSeek V3: {len(ds_names)} 个项目")

    if kimi_result:
        kimi_names = count_treatment_items(kimi_result)
        print(f"  Kimi 基准:   {len(kimi_names)} 个项目")
        if len(kimi_names) > 0:
            diff_pct = abs(len(ds_names) - len(kimi_names)) / len(kimi_names) * 100
            status = "PASS" if diff_pct <= 30 else "WARN"
            print(f"  差异: {diff_pct:.1f}% — [{status}] (阈值 ±30%)")
        else:
            print(f"  Kimi 基准项目数为 0，无法计算差异")

    # 3c. 项目名称清单
    print(f"\n--- DeepSeek V3 提取的治疗项目名称 ---")
    for i, name in enumerate(ds_names, 1):
        print(f"  {i:2d}. {name}")

    if kimi_result:
        kimi_names = count_treatment_items(kimi_result)
        ds_set = set(ds_names)
        kimi_set = set(kimi_names)
        only_ds = ds_set - kimi_set
        only_kimi = kimi_set - ds_set
        common = ds_set & kimi_set
        print(f"\n--- 名称交集分析 ---")
        print(f"  共同项目: {len(common)}")
        if only_ds:
            print(f"  仅 DeepSeek: {sorted(only_ds)}")
        if only_kimi:
            print(f"  仅 Kimi:     {sorted(only_kimi)}")

    print(f"\n{'=' * 70}")
    print("验证完成")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
