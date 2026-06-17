#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
术语展开模块 - 稳定性测试 (Task 1.4)
用甲状腺癌的11个治疗项调用展开模块，验证输出稳定性（连续3次调用对比）
"""

import json
import os
import sys
import time
from collections import Counter

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tool.term_expander import TermExpander
from tool.candidate_builder import CandidateBuilder


# 甲状腺癌指南的11个治疗项（从 final_result_甲状腺恶性肿瘤.json 提取）
THYROID_TREATMENT_ITEMS = [
    {"治疗名称": "声带功能评估", "治疗类型": "诊疗项目",
     "指南依据": "甲状腺癌患者术前应常规评估双侧声带活动情况。"},
    {"治疗名称": "实验室常规检查", "治疗类型": "诊疗项目",
     "指南依据": "包括血常规、肝肾功能、甲状腺功能等。"},
    {"治疗名称": "甲状腺激素、甲状腺自身抗体及肿瘤标志物检查", "治疗类型": "诊疗项目",
     "指南依据": "TSH检测是明确甲状腺功能的重要初筛试验。"},
    {"治疗名称": "术中冰冻病理诊断", "治疗类型": "诊疗项目",
     "指南依据": "术中冰冻病理诊断：目的是对术前未做穿刺病理诊断或病理诊断不明确的甲状腺结节定性"},
    {"治疗名称": "甲状腺切除术", "治疗类型": "诊疗项目",
     "指南依据": "甲状腺全切除术或近全切除术"},
    {"治疗名称": "颈部淋巴结清扫术", "治疗类型": "诊疗项目",
     "指南依据": "中央区淋巴结清扫术"},
    {"治疗名称": "TSH抑制治疗", "治疗类型": "药品",
     "指南依据": "DTC术后TSH抑制治疗"},
    {"治疗名称": "放射性碘治疗", "治疗类型": "诊疗项目",
     "指南依据": "131I治疗"},
    {"治疗名称": "甲状腺超声检查", "治疗类型": "诊疗项目",
     "指南依据": "超声检查是甲状腺结节的首选影像学检查"},
    {"治疗名称": "细针穿刺活检", "治疗类型": "诊疗项目",
     "指南依据": "超声引导下细针穿刺活检(FNA)"},
    {"治疗名称": "颈部CT/MRI检查", "治疗类型": "诊疗项目",
     "指南依据": "评估甲状腺癌侵犯范围、颈部淋巴结转移情况"},
]


def run_stability_test(n_runs: int = 3):
    """
    运行稳定性测试

    :param n_runs: 连续调用次数
    """
    print("=" * 70)
    print(f"术语展开稳定性测试 - 连续 {n_runs} 次调用对比")
    print("=" * 70)

    expander = TermExpander()
    builder = CandidateBuilder()

    # 存储每次运行的结果
    all_runs = []  # [run_results, ...]

    for run_idx in range(n_runs):
        print(f"\n{'─' * 70}")
        print(f"第 {run_idx + 1}/{n_runs} 次运行")
        print(f"{'─' * 70}")

        run_results = []
        for item in THYROID_TREATMENT_ITEMS:
            # 构建候选列表
            candidates = builder.build_candidates(
                "甲状腺恶性肿瘤", item["治疗名称"], item["治疗类型"]
            )
            result = expander.expand_term(
                treatment_name=item["治疗名称"],
                treatment_type=item["治疗类型"],
                guide_reference=item["指南依据"],
                disease_name="甲状腺恶性肿瘤",
                candidates=candidates if candidates else None,
            )
            names = sorted([e.项目名称 for e in result.展开项目])
            # 计算精确匹配率
            exact_hits = sum(1 for n in names if n in (candidates or []))
            unmatched_tags = sum(1 for n in names if n.startswith("[未匹配:"))
            out_of_list = len(names) - exact_hits - unmatched_tags

            run_results.append({
                "治疗名称": item["治疗名称"],
                "展开项目": names,
                "候选数": len(candidates) if candidates else 0,
                "精确命中": exact_hits,
                "未匹配标记": unmatched_tags,
                "列表外": out_of_list,
                "耗时ms": result.api_耗时ms,
            })
            tag = "✅" if out_of_list == 0 else "⚠️"
            print(f"  {tag} {item['治疗名称']} → {names} [命中{exact_hits}/{len(names)}]")

        all_runs.append(run_results)

        if run_idx < n_runs - 1:
            print("\n  等待2秒后进行下一次调用...")
            time.sleep(2)

    # 分析一致性
    print("\n" + "=" * 70)
    print("稳定性分析")
    print("=" * 70)

    total_items = len(THYROID_TREATMENT_ITEMS)
    consistent_count = 0

    for i in range(total_items):
        name = THYROID_TREATMENT_ITEMS[i]["治疗名称"]
        # 收集每次运行的展开结果集合
        all_expansions = [tuple(all_runs[r][i]["展开项目"]) for r in range(n_runs)]
        # 计算一致率
        counter = Counter(all_expansions)
        most_common, most_count = counter.most_common(1)[0]
        consistency = most_count / n_runs * 100

        status = "✅" if consistency >= 90 else "⚠️"
        print(f"\n  {status} {name}")
        print(f"     一致率: {consistency:.0f}%")

        if consistency < 100:
            for r in range(n_runs):
                print(f"     第{r+1}次: {all_runs[r][i]['展开项目']}")
        else:
            print(f"     结果: {list(most_common)}")

        if consistency >= 90:
            consistent_count += 1

    overall = consistent_count / total_items * 100
    print(f"\n{'=' * 70}")
    print(f"总体一致率: {consistent_count}/{total_items} ({overall:.0f}%)")

    # 统计精确字符串一致率
    total_expanded = 0
    total_exact_hits = 0
    total_out_of_list = 0
    for run in all_runs:
        for item in run:
            total_expanded += len(item["展开项目"])
            total_exact_hits += item["精确命中"]
            total_out_of_list += item["列表外"]
    exact_rate = total_exact_hits / total_expanded * 100 if total_expanded > 0 else 0
    print(f"精确字符串一致率: {total_exact_hits}/{total_expanded} ({exact_rate:.1f}%)")
    print(f"列表外项目: {total_out_of_list}")
    print(f"{'=' * 70}")

    # 保存结果
    output_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "result", "甲状腺癌", "tests"
    )
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "stability_test_result.json")

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump({
            "测试时间": time.strftime("%Y-%m-%d %H:%M:%S"),
            "运行次数": n_runs,
            "总体一致率": f"{overall:.0f}%",
            "详细结果": all_runs,
        }, f, ensure_ascii=False, indent=2)

    print(f"\n结果已保存: {output_path}")


if __name__ == "__main__":
    run_stability_test(n_runs=3)
