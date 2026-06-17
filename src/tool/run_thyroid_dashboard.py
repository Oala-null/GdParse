#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
甲状腺癌指南全量测试 + 精准度 Dashboard (Tasks 4.1-4.3)

功能：
1. 跑甲状腺癌指南全量测试（11个治疗项 → 展开 → 匹配）
2. 生成精准度 Dashboard（对照表 + 置信度分布 + 分类准确率 + baseline 对比）
3. 输出 Dashboard 结果供人工审核
"""

import json
import os
import sys
import time
from datetime import datetime
from typing import Dict, List

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tool.term_expander import TermExpander
from tool.treatment_matcher import TreatmentMatcher
from tool.candidate_builder import CandidateBuilder


# 甲状腺癌指南的治疗项（同 test_term_expander.py）
THYROID_ITEMS = [
    {"治疗名称": "声带功能评估", "治疗类型": "诊疗项目",
     "指南依据": "甲状腺癌患者术前应常规评估双侧声带活动情况。",
     "治疗阶段": "术前"},
    {"治疗名称": "实验室常规检查", "治疗类型": "诊疗项目",
     "指南依据": "包括血常规、肝肾功能、甲状腺功能等。",
     "治疗阶段": "术前"},
    {"治疗名称": "甲状腺激素、甲状腺自身抗体及肿瘤标志物检查", "治疗类型": "诊疗项目",
     "指南依据": "TSH检测是明确甲状腺功能的重要初筛试验。",
     "治疗阶段": "术前"},
    {"治疗名称": "术中冰冻病理诊断", "治疗类型": "诊疗项目",
     "指南依据": "术中冰冻病理诊断",
     "治疗阶段": "术中"},
    {"治疗名称": "甲状腺切除术", "治疗类型": "诊疗项目",
     "指南依据": "甲状腺全切除术或近全切除术",
     "治疗阶段": "术中"},
    {"治疗名称": "颈部淋巴结清扫术", "治疗类型": "诊疗项目",
     "指南依据": "中央区淋巴结清扫术",
     "治疗阶段": "术中"},
    {"治疗名称": "TSH抑制治疗", "治疗类型": "药品",
     "指南依据": "DTC术后TSH抑制治疗",
     "治疗阶段": "术后"},
    {"治疗名称": "放射性碘治疗", "治疗类型": "诊疗项目",
     "指南依据": "131I治疗",
     "治疗阶段": "术后"},
    {"治疗名称": "甲状腺超声检查", "治疗类型": "诊疗项目",
     "指南依据": "超声检查是甲状腺结节的首选影像学检查",
     "治疗阶段": "术前"},
    {"治疗名称": "细针穿刺活检", "治疗类型": "诊疗项目",
     "指南依据": "超声引导下细针穿刺活检(FNA)",
     "治疗阶段": "术前"},
    {"治疗名称": "颈部CT/MRI检查", "治疗类型": "诊疗项目",
     "指南依据": "评估甲状腺癌侵犯范围、颈部淋巴结转移情况",
     "治疗阶段": "术前"},
]


def load_baseline() -> Dict:
    """加载改进前的 baseline 结果"""
    baseline_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "pdf_result", "甲状腺癌", "final_result_甲状腺恶性肿瘤.json"
    )
    if os.path.exists(baseline_path):
        with open(baseline_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def extract_baseline_matches(baseline: Dict) -> Dict[str, Dict]:
    """从 baseline 中提取每个治疗项的匹配结果"""
    matches = {}
    for chapter in baseline.get("治疗章节", []):
        for item in chapter.get("治疗措施", []):
            name = item.get("治疗名称", "")
            if name:
                matches[name] = {
                    "医保编码": item.get("医保编码", item.get("医保核心编码", "")),
                    "医保名称": item.get("医保名称", item.get("医保核心名称", "")),
                    "匹配评分": item.get("匹配评分", 0),
                }
    return matches


def run_full_test():
    """运行甲状腺癌指南全量测试"""
    print("=" * 70)
    print("甲状腺癌指南全量测试 + 精准度 Dashboard")
    print("=" * 70)

    start_time = time.time()

    # 1. 初始化
    print("\n【初始化】")
    expander = TermExpander()
    matcher = TreatmentMatcher()
    candidate_builder = CandidateBuilder()

    # 2. 加载 baseline
    print("\n【加载Baseline】")
    baseline = load_baseline()
    baseline_matches = extract_baseline_matches(baseline)
    print(f"  Baseline包含 {len(baseline_matches)} 个匹配结果")

    # 3. Stage 1.5 术语展开（带候选列表锚定）
    print("\n【Stage 1.5】术语展开（候选列表锚定模式）...")
    expansion_results = expander.expand_batch(
        THYROID_ITEMS, disease_name="甲状腺恶性肿瘤",
        candidate_builder=candidate_builder,
    )

    # 4. Stage 2 每个子项独立匹配
    print("\n【Stage 2】逐项匹配...")
    dashboard_rows = []  # Dashboard 数据行

    for item, exp_result in zip(THYROID_ITEMS, expansion_results):
        original_name = item["治疗名称"]
        treatment_type = item["治疗类型"]

        for expanded in exp_result.展开项目:
            print(f"\n  匹配: {expanded.项目名称} (展开自: {original_name})")

            match_result = matcher.match(
                expanded.项目名称,
                expanded.项目类别 or treatment_type,
                guide_reference=item["指南依据"],
                item_category=expanded.项目类别,
                department=expanded.临床科室,
            )

            row = {
                "原始术语": original_name,
                "展开子项": expanded.项目名称,
                "项目类别": expanded.项目类别,
                "临床科室": expanded.临床科室,
                "必要性": expanded.必要性,
                "展开理由": expanded.展开理由,
                "匹配编码": match_result.selected_code,
                "匹配名称": match_result.selected_name,
                "匹配置信度": round(match_result.total_score, 2),
                "语义相似度": round(match_result.semantic_similarity, 4),
                "模糊标记": match_result.flag_ambiguous,
            }
            dashboard_rows.append(row)

            print(f"    → {match_result.selected_name} ({match_result.selected_code})")
            print(f"      置信度: {match_result.total_score:.2f}")

    total_time = time.time() - start_time

    # 5. 生成 Dashboard
    print("\n" + "=" * 70)
    print("精准度 Dashboard")
    print("=" * 70)

    # 5.1 对照表
    print("\n【对照表】")
    print(f"{'原始术语':<20} {'展开子项':<20} {'匹配名称':<25} {'置信度':>8}")
    print("─" * 80)
    for row in dashboard_rows:
        orig = row["原始术语"][:18]
        exp = row["展开子项"][:18]
        matched = row["匹配名称"][:23]
        score = row["匹配置信度"]
        print(f"{orig:<20} {exp:<20} {matched:<25} {score:>8.2f}")

    # 5.2 置信度分布
    scores = [r["匹配置信度"] for r in dashboard_rows]
    high = sum(1 for s in scores if s >= 80)
    medium = sum(1 for s in scores if 50 <= s < 80)
    low = sum(1 for s in scores if s < 50)
    total = len(scores)

    print(f"\n【置信度分布】")
    print(f"  高置信 (≥80):   {high}/{total} ({high/total*100:.0f}%)")
    print(f"  中置信 (50-80):  {medium}/{total} ({medium/total*100:.0f}%)")
    print(f"  低置信 (<50):    {low}/{total} ({low/total*100:.0f}%)")

    # 5.3 按项目类型分类统计
    print(f"\n【按项目类型统计】")
    type_stats = {}
    for row in dashboard_rows:
        cat = row["项目类别"] or "未分类"
        if cat not in type_stats:
            type_stats[cat] = {"total": 0, "matched": 0, "scores": []}
        type_stats[cat]["total"] += 1
        type_stats[cat]["scores"].append(row["匹配置信度"])
        if row["匹配编码"]:
            type_stats[cat]["matched"] += 1

    for cat, stats in type_stats.items():
        avg_score = sum(stats["scores"]) / len(stats["scores"]) if stats["scores"] else 0
        print(f"  {cat}: {stats['matched']}/{stats['total']} 匹配成功, 平均置信度 {avg_score:.1f}")

    # 5.4 Baseline 对比
    print(f"\n【Baseline 对比】")
    print(f"{'原始术语':<20} {'改进前':<25} {'改进后(第一展开项)':<25} {'变化':>6}")
    print("─" * 80)

    improved = 0
    degraded = 0
    for item in THYROID_ITEMS:
        name = item["治疗名称"]
        baseline_match = baseline_matches.get(name, {})
        baseline_name = baseline_match.get("医保名称", "（无）")

        # 取改进后的第一个匹配
        new_matches = [r for r in dashboard_rows if r["原始术语"] == name]
        new_name = new_matches[0]["匹配名称"] if new_matches else "（无）"

        if baseline_name != new_name:
            change = "✨改进" if (not baseline_name or baseline_name == "（无）") else "🔄变更"
            if baseline_name and baseline_name != "（无）":
                # 如果baseline有值但新的也有值，需要人工判断
                pass
            else:
                improved += 1
        else:
            change = "━ 相同"

        print(f"{name[:18]:<20} {baseline_name[:23]:<25} {new_name[:23]:<25} {change:>6}")

    print(f"\n  总结: {improved} 项新增/改进, {degraded} 项降级")

    # 6. 保存 Dashboard 结果
    output_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "result", "甲状腺癌", "dashboard"
    )
    os.makedirs(output_dir, exist_ok=True)

    dashboard_output = {
        "生成时间": datetime.now().isoformat(),
        "总耗时秒": round(total_time, 1),
        "对照表": dashboard_rows,
        "置信度分布": {
            "高置信(≥80)": high,
            "中置信(50-80)": medium,
            "低置信(<50)": low,
            "总计": total,
        },
        "按类型统计": {
            cat: {
                "匹配成功": stats["matched"],
                "总数": stats["total"],
                "平均置信度": round(sum(stats["scores"]) / len(stats["scores"]), 1) if stats["scores"] else 0,
            }
            for cat, stats in type_stats.items()
        },
        "baseline对比": {
            item["治疗名称"]: {
                "改进前": baseline_matches.get(item["治疗名称"], {}).get("医保名称", ""),
                "改进后": [r["匹配名称"] for r in dashboard_rows if r["原始术语"] == item["治疗名称"]],
            }
            for item in THYROID_ITEMS
        },
        "展开详情": [TermExpander.to_dict(r) for r in expansion_results],
    }

    output_path = os.path.join(output_dir, "accuracy_dashboard.json")
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(dashboard_output, f, ensure_ascii=False, indent=2)

    print(f"\n{'=' * 70}")
    print(f"Dashboard 已保存: {output_path}")
    print(f"总耗时: {total_time:.1f} 秒")
    print(f"{'=' * 70}")

    return dashboard_output


if __name__ == "__main__":
    run_full_test()
