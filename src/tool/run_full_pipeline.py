#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
甲状腺癌指南全流水线重跑脚本 (Stage 1.5 → 2 → 3 → 4)

复用已有 Stage 1 (Kimi) 语义解析结果，重跑:
  Stage 1.5: M3-Plus 术语展开（候选锚定）
  Stage 2: BGE 召回 + Reranker 精排
  Stage 3: 结果整合（一对多输出）
  Stage 4: 编码溯源预处理（附近编码提取）

用法:
  python tool/run_full_pipeline.py --guide 甲状腺癌 --disease 甲状腺恶性肿瘤
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from typing import Dict, List, Optional

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Windows UTF-8 编码修复（必须在其他中文 print 之前）
import tool.encoding_fix  # noqa: F401

from tool.term_expander import TermExpander, TermExpansionResult, ExpandedItem
from tool.treatment_matcher import TreatmentMatcher, MatchResult, get_confidence_baseline
from tool.candidate_builder import CandidateBuilder, CatalogLoader


# ============================================================
# Stage 4: 编码溯源预处理
# ============================================================

def build_code_tracing(expanded_items: List[Dict], catalog: CatalogLoader) -> List[Dict]:
    """
    对每个展开子项的医保编码，从 svc_all/med_all 提取同前缀附近编码。

    :param expanded_items: 展开+匹配后的项目列表，每个含 医保核心编码 字段
    :param catalog: CatalogLoader 实例
    :return: 带 编码溯源 字段的项目列表
    """
    svc_df = catalog.svc_df
    med_df = catalog.med_df

    # 预构建 svc 核心码 → ICD 映射（仅 svc 有 ICD）
    has_icd_col = svc_df is not None and "icd_codes" in svc_df.columns
    icd_lookup: Dict[str, List[str]] = {}
    if has_icd_col:
        for _, row in svc_df[["核心码", "icd_codes", "icd_names"]].drop_duplicates(subset=["核心码"]).iterrows():
            code_str = str(row["核心码"])
            codes_list = row["icd_codes"] if isinstance(row["icd_codes"], list) else []
            names_list = row["icd_names"] if isinstance(row["icd_names"], list) else []
            if codes_list:
                icd_lookup[code_str] = [
                    f"{c} {n}" for c, n in zip(codes_list, names_list)
                ]

    for item in expanded_items:
        code = item.get("医保核心编码", "")
        if not code:
            item["编码溯源"] = None
            continue

        # 判断编码类型：纯数字 → svc，否则 → med
        if code.isdigit():
            prefix = code[:6]
            source = "svc_all"
            df = svc_df
        else:
            prefix = code[:5]
            source = "med_all"
            df = med_df

        # 筛选同前缀编码
        mask = df["核心码"].astype(str).str.startswith(prefix)
        nearby = df[mask][["核心码", "核心名称"]].drop_duplicates()

        nearby_list = []
        for _, row in nearby.iterrows():
            entry = {
                "编码": str(row["核心码"]),
                "名称": str(row["核心名称"]),
            }
            if str(row["核心码"]) == code:
                entry["当前匹配"] = True
            # 附加 ICD 映射信息
            icd_mapping = icd_lookup.get(str(row["核心码"]), [])
            if icd_mapping:
                entry["ICD映射"] = icd_mapping
            nearby_list.append(entry)

        item["编码溯源"] = {
            "目录来源": source,
            "编码前缀": prefix,
            "附近编码": nearby_list,
        }

    return expanded_items


# ============================================================
# 主流水线
# ============================================================

def load_stage1_result(guide_name: str, result_dir: str) -> Dict:
    """加载 Stage 1 语义解析结果"""
    path = os.path.join(result_dir, guide_name, "intermediate", "stage1_semantic_parse_record.json")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Stage 1 结果不存在: {path}\n请先运行 guide_processor.py 完成 Stage 1 语义解析")
    with open(path, 'r', encoding='utf-8') as f:
        record = json.load(f)
    parsed = record.get("parsed_result")
    if not parsed:
        raise ValueError(f"Stage 1 结果中 parsed_result 为空: {path}")
    return parsed


def extract_treatment_items(semantic_json: Dict) -> List[Dict]:
    """从语义解析结果中提取治疗项目列表（遍历治疗章节数组）"""
    items = []
    for chapter in semantic_json.get("治疗章节", []):
        chapter_name = chapter.get("章节名称", "")
        chapter_path_type = chapter.get("路径类型", "")
        for item in chapter.get("治疗措施", []):
            if item.get("治疗名称"):
                items.append({
                    "治疗名称": item["治疗名称"],
                    "治疗类型": item.get("治疗类型", "诊疗项目"),
                    "指南依据": item.get("指南依据", ""),
                    "治疗目的": item.get("治疗目的", ""),
                    "适用条件": item.get("适用条件", ""),
                    "治疗阶段": chapter_name,
                    "章节路径类型": chapter_path_type,
                    "路径类型覆盖": item.get("路径类型覆盖", None),
                    "路径覆盖理由": item.get("路径覆盖理由", ""),
                })
    # 去重
    seen = set()
    unique = []
    for item in items:
        if item["治疗名称"] not in seen:
            seen.add(item["治疗名称"])
            unique.append(item)
    return unique


def integrate_results(semantic_json: Dict,
                      expansion_results: Dict[str, TermExpansionResult],
                      matching_results: Dict[str, MatchResult]) -> Dict:
    """
    Stage 3: 将展开+匹配结果整合到语义 JSON 中，输出一对多结构。
    """
    result = json.loads(json.dumps(semantic_json, ensure_ascii=False))  # deep copy

    # 构建 原始名称 → [(展开名称, MatchResult)] 映射
    original_to_expanded: Dict[str, List] = {}
    for name, mr in matching_results.items():
        original_name = None
        for orig, er in expansion_results.items():
            for exp_item in er.展开项目:
                # 匹配展开名称（可能经过 [未匹配:] 清理）
                exp_name = exp_item.项目名称
                if exp_name.startswith("[未匹配:") and exp_name.endswith("]"):
                    exp_name = exp_name[len("[未匹配:"):-1]
                if exp_name == name:
                    original_name = orig
                    break
            if original_name:
                break
        if original_name is None:
            original_name = name
        original_to_expanded.setdefault(original_name, []).append((name, mr))

    def _fill(item: Dict, chapter_path_type: str = ""):
        treatment_name = item.get("治疗名称", "")
        treatment_path_override = item.get("路径类型覆盖", None)
        effective_path_type = treatment_path_override or chapter_path_type

        expanded_matches = original_to_expanded.get(treatment_name, [])
        if not expanded_matches and treatment_name in matching_results:
            expanded_matches = [(treatment_name, matching_results[treatment_name])]
        if not expanded_matches:
            return

        expanded_items_output = []
        for exp_name, mr in expanded_matches:
            # 获取展开元数据
            exp_meta = {}
            if treatment_name in expansion_results:
                for exp_item in expansion_results[treatment_name].展开项目:
                    clean_name = exp_item.项目名称
                    if clean_name.startswith("[未匹配:") and clean_name.endswith("]"):
                        clean_name = clean_name[len("[未匹配:"):-1]
                    if clean_name == exp_name:
                        exp_meta = {
                            "项目类别": exp_item.项目类别,
                            "临床科室": exp_item.临床科室,
                            "必要性": exp_item.必要性,
                            "展开理由": exp_item.展开理由,
                        }
                        break

            expanded_items_output.append({
                "展开名称": exp_name,
                **exp_meta,
                "医保核心编码": mr.selected_code,
                "医保核心名称": mr.selected_name,
                "医保综合编码": mr.selected_comprehensive_code,
                "医保综合名称": mr.selected_comprehensive_name,
                "匹配置信度": round(mr.total_score, 2),
                "匹配模糊标记": mr.flag_ambiguous,
                "匹配评分明细": mr.score_detail,
                "ICD编码列表": mr.selected_icd_codes,
                "ICD名称列表": mr.selected_icd_names,
                "匹配来源": mr.match_source,
                "路径类型": effective_path_type,
                "路径类型覆盖": treatment_path_override,
            })

        item["展开项目"] = expanded_items_output
        # 向后兼容
        first_mr = expanded_matches[0][1]
        item["医保核心编码"] = first_mr.selected_code
        item["医保核心名称"] = first_mr.selected_name
        item["医保综合编码"] = first_mr.selected_comprehensive_code
        item["医保综合名称"] = first_mr.selected_comprehensive_name
        item["匹配评分"] = round(first_mr.total_score, 2)
        item["语义相似度"] = round(first_mr.semantic_similarity, 4)
        item["匹配模糊标记"] = first_mr.flag_ambiguous

    # 填充治疗章节（章节级 路径类型 / 路径归属理由 已在 Stage 1 写入，原样保留）
    for chapter in result.get("治疗章节", []):
        chapter_path_type = chapter.get("路径类型", "")
        for item in chapter.get("治疗措施", []):
            _fill(item, chapter_path_type=chapter_path_type)

    # 匹配统计
    total_original = len(expansion_results)
    total_expanded = len(matching_results)
    matched = sum(1 for r in matching_results.values() if r.selected_code)
    ambiguous = sum(1 for r in matching_results.values() if r.flag_ambiguous)

    result["匹配统计"] = {
        "原始项目数": total_original,
        "展开后项目数": total_expanded,
        "成功匹配": matched,
        "匹配率": f"{matched/total_expanded*100:.1f}%" if total_expanded > 0 else "0%",
        "模糊标记数": ambiguous,
        "匹配方法": "M3-Plus术语展开 + 语义召回Top50 + Reranker精排 + 动态权重评分",
    }

    return result


def add_code_tracing_to_result(result: Dict, catalog: CatalogLoader) -> Dict:
    """
    Stage 4: 遍历 result JSON 中所有展开项目，添加编码溯源字段。
    """
    def _trace_items(items: List[Dict]):
        for item in items:
            expanded = item.get("展开项目", [])
            if expanded:
                build_code_tracing(expanded, catalog)

    for chapter in result.get("治疗章节", []):
        _trace_items(chapter.get("治疗措施", []))

    return result


def run_pipeline(guide_name: str, disease_name: str, progress_callback=None,
                 persist_to_db: bool = False, persist_updated_by: str = "pipeline"):
    """
    运行完整重跑流水线。

    :param progress_callback: 可选回调 (stage, current, total, message) → None
        外部（如 SSE 流水线）通过它获取细粒度进度，避免长任务期间无事件输出。
    :param persist_to_db: True 时在写完本地 result JSON 后自动 save_graph + rebuild_insurance。
        SSE 调用方设 True，可保证客户端断开也不会丢入库。CLI 默认 False。
    :param persist_updated_by: 入库 updated_by 字段。
    """
    _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    result_dir = os.path.join(_src_dir, "result")

    def _emit(stage, current, total, message):
        if progress_callback is None:
            return
        try:
            progress_callback(stage, current, total, message)
        except Exception:
            pass  # 回调失败不影响流水线

    print("=" * 70, flush=True)
    print(f"全流水线重跑: {guide_name} → {disease_name}")
    print(f"复用 Stage 1 结果，重跑 Stage 1.5 → 2 → 3 → 4")
    print("=" * 70, flush=True)

    start_time = time.time()

    # ========== 加载 Stage 1 ==========
    print("\n【加载 Stage 1 结果】")
    semantic_json = load_stage1_result(guide_name, result_dir)
    treatment_items = extract_treatment_items(semantic_json)
    print(f"  ✅ 已加载 {len(treatment_items)} 个治疗项目")
    for item in treatment_items:
        print(f"    - {item['治疗名称']} ({item['治疗类型']}, {item['治疗阶段']})")

    # v3.10.3: Stage 1.5/2 增加 partial JSON 持久化 + ETA 日志，避免长时跑动黑盒
    intermediate_dir = os.path.join(result_dir, guide_name, "intermediate")
    os.makedirs(intermediate_dir, exist_ok=True)
    stage1_5_partial = os.path.join(intermediate_dir, "stage1_5_partial.json")
    stage2_partial = os.path.join(intermediate_dir, "stage2_partial.json")

    def _dump_json_safe(path, data):
        """容错 dump：失败不阻断流水线"""
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as ex:
            print(f"  ⚠️ partial 写入失败 {path}: {ex}", flush=True)

    # ========== Stage 1.5: 术语展开 ==========
    print("\n【Stage 1.5】术语展开（候选列表锚定）...", flush=True)
    print(f"  [Stage 1.5] 开始 {time.strftime('%H:%M:%S')}，{len(treatment_items)} 个治疗项目", flush=True)
    _emit("1.5", 0, len(treatment_items), f"术语展开中（共 {len(treatment_items)} 个治疗项目）")
    s15_start = time.time()
    expander = TermExpander()
    candidate_builder = CandidateBuilder()

    expansion_results_list = expander.expand_batch(
        treatment_items, disease_name=disease_name,
        candidate_builder=candidate_builder,
    )

    # 缓存为 dict
    expansion_results: Dict[str, TermExpansionResult] = {}
    for item, er in zip(treatment_items, expansion_results_list):
        expansion_results[item["治疗名称"]] = er

    total_expanded = sum(len(er.展开项目) for er in expansion_results_list)
    s15_elapsed = time.time() - s15_start
    print(f"  ✅ 展开完成: {len(treatment_items)} 项 → {total_expanded} 子项 (耗时 {s15_elapsed/60:.1f} 分钟)", flush=True)
    _emit("1.5", len(treatment_items), len(treatment_items),
          f"展开完成: {len(treatment_items)} 项 → {total_expanded} 子项")

    # 持久化 Stage 1.5 partial（供 Stage 2 卡时排查 / 重启续跑）
    _dump_json_safe(stage1_5_partial, {
        name: {
            "原始名称": er.原始名称,
            "治疗类型": er.治疗类型,
            "路径类型": er.路径类型,
            "展开项目": [{"项目名称": e.项目名称, "项目类别": e.项目类别,
                       "路径类型覆盖": e.路径类型覆盖, "路径覆盖理由": e.路径覆盖理由}
                      for e in er.展开项目],
        }
        for name, er in expansion_results.items()
    })
    print(f"  💾 Stage 1.5 partial 已写: {stage1_5_partial}", flush=True)

    # ========== Stage 2: 智能匹配 ==========
    print(f"\n【Stage 2】智能匹配（Reranker 精排 + 动态权重）开始 {time.strftime('%H:%M:%S')}...", flush=True)
    _emit("2", 0, total_expanded, f"开始匹配 {total_expanded} 个子项")
    s2_init_start = time.time()
    matcher = TreatmentMatcher()
    print(f"  [Stage 2] TreatmentMatcher 初始化耗时 {time.time()-s2_init_start:.1f}s (BGE + Reranker)", flush=True)
    matching_results: Dict[str, MatchResult] = {}

    done = 0
    s2_loop_start = time.time()
    for item, exp_result in zip(treatment_items, expansion_results_list):
        original_name = item["治疗名称"]
        for expanded in exp_result.展开项目:
            exp_name = expanded.项目名称
            # 清理 [未匹配:] 标记
            search_name = exp_name
            if search_name.startswith("[未匹配:") and search_name.endswith("]"):
                search_name = search_name[len("[未匹配:"):-1]

            match_start = time.time()
            match_result = matcher.match(
                search_name,
                expanded.项目类别 or item["治疗类型"],
                guide_reference=item["指南依据"],
                item_category=expanded.项目类别,
                department=expanded.临床科室,
            )
            matching_results[search_name] = match_result
            done += 1
            match_dt = time.time() - match_start
            elapsed = time.time() - s2_loop_start
            avg = elapsed / done
            eta = (total_expanded - done) * avg
            print(f"  [Stage 2 {done}/{total_expanded}] '{search_name[:25]}' "
                  f"→ {match_result.selected_name[:25]} ({match_result.selected_code}, "
                  f"置信={match_result.total_score:.1f}) "
                  f"耗时{match_dt:.1f}s, avg={avg:.1f}s/项, ETA {eta/60:.1f}min",
                  flush=True)
            _emit("2", done, total_expanded,
                  f"匹配 {done}/{total_expanded}: {search_name[:30]}")

            # 每 5 个或最后一个 dump 一次 partial
            if done % 5 == 0 or done == total_expanded:
                _dump_json_safe(stage2_partial, {
                    n: {"code": mr.selected_code, "name": mr.selected_name,
                        "comprehensive_name": mr.selected_comprehensive_name,
                        "score": round(mr.total_score, 2),
                        "ambiguous": mr.flag_ambiguous}
                    for n, mr in matching_results.items()
                })

    s2_total = time.time() - s2_loop_start
    print(f"\n  ✅ Stage 2 匹配完成: {len(matching_results)} 个子项 (循环耗时 {s2_total/60:.1f} 分钟, 平均 {s2_total/max(1,done):.1f}s/项)", flush=True)
    _emit("2", total_expanded, total_expanded, f"匹配完成: {len(matching_results)} 个子项")

    # ========== Stage 2.5: 动态置信度门限 ==========
    print("\n【Stage 2.5】动态置信度门限...", flush=True)
    if matching_results:
        import statistics
        scores = [mr.total_score for mr in matching_results.values()]
        batch_median = statistics.median(scores)
        filtered_count = 0

        for name, mr in matching_results.items():
            # 推断类别：药品→药品类，诊疗项目→根据名称推断
            category = "药品类" if mr.treatment_type == "药品" else "检查类"
            # 简单的类别推断：含手术/切除/清扫→手术类，含检查/检验→检查类
            input_lower = mr.input_name
            if any(kw in input_lower for kw in ["手术", "切除", "清扫", "根治", "修复", "缝合", "置换"]):
                category = "手术类"
            elif any(kw in input_lower for kw in ["支持", "护理", "康复", "心理"]):
                category = "支持类"
            elif any(kw in input_lower for kw in ["检查", "检验", "化验", "监测", "影像", "超声", "CT", "MRI"]):
                category = "检查类"

            baseline = get_confidence_baseline(category)
            threshold = max(baseline, batch_median * 0.6)

            if mr.total_score < threshold:
                mr.matched = False
                mr.match_reason = f"置信度({mr.total_score:.1f})低于门限({threshold:.1f})，未匹配"
                mr.selected_code = ""
                mr.selected_name = ""
                mr.selected_comprehensive_code = ""
                mr.selected_comprehensive_name = ""
                filtered_count += 1
                print(f"  ❌ {name}: 置信度 {mr.total_score:.1f} < 门限 {threshold:.1f} ({category}基线{baseline}) → 标记未匹配")
            else:
                mr.matched = True
                mr.match_reason = f"置信度({mr.total_score:.1f})通过门限({threshold:.1f})"

        print(f"  ✅ 门限过滤完成: 批次中位分 {batch_median:.1f}, 拦截 {filtered_count}/{len(matching_results)} 个低分结果")

    # ========== Stage 3: 结果整合 ==========
    print("\n【Stage 3】结果整合...", flush=True)
    _emit("3", 0, 1, "结果整合中...")
    result = integrate_results(semantic_json, expansion_results, matching_results)
    print(f"  ✅ 整合完成")
    _emit("3", 1, 1, "结果整合完成")

    # ========== Stage 4: 编码溯源 ==========
    print("\n【Stage 4】编码溯源预处理...", flush=True)
    _emit("4", 0, 1, "编码溯源预处理中...")
    catalog = CatalogLoader()
    result = add_code_tracing_to_result(result, catalog)
    print(f"  ✅ 编码溯源完成")

    # ========== Stage 4.5: GCD频次匹配 ==========
    try:
        print("\n【Stage 4.5】GCD频次匹配...", flush=True)
        _emit("4.5", 0, 1, "GCD 频次匹配中...")
        from tool.gcd_matcher import enrich_gcd_usage
        result = enrich_gcd_usage(result, disease_name)
        _emit("4.5", 1, 1, "GCD 频次匹配完成")
    except Exception as e:
        print(f"  ⚠️ GCD频次匹配失败（不影响后续流程）: {e}")
        _emit("4.5", 1, 1, f"GCD 频次匹配跳过: {e}")

    # ========== 保存结果 ==========
    output_path = os.path.join(result_dir, guide_name, f"result_{disease_name}.json")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    # ========== 自动入库（持久化到 SQL Server）==========
    # 故意放在 run_pipeline 内部、写完本地文件之后：即使外层 SSE 客户端已断开，
    # 入库依然会发生，避免"流水线孤儿"导致 DB 与本地 result/ 不一致。
    if persist_to_db:
        try:
            from api.services.graph_db_service import save_graph
            print("\n【入库】保存到 SQL Server...", flush=True)
            _emit("save", 0, 1, "保存到数据库...")
            save_res = save_graph(
                disease_name=guide_name,
                graph_data=result,
                updated_by=persist_updated_by,
                guide_name=guide_name,
            )
            print(f"  ✅ save_graph: {save_res}", flush=True)
            _emit("save", 1, 1, f"已保存到数据库（版本 {save_res.get('version','?')}）")

            try:
                from api.services.insurance_service import rebuild_insurance_hierarchy
                print("【医保层级】重建...", flush=True)
                _emit("insurance", 0, 1, "重建医保层级...")
                ins_res = rebuild_insurance_hierarchy(
                    disease_name=guide_name,
                    graph_data=result,
                    updated_by=persist_updated_by,
                )
                print(f"  ✅ insurance: {ins_res}", flush=True)
                _emit("insurance", 1, 1, f"医保层级已生成（{ins_res.get('count', 0)} 条）")
            except Exception as ie:
                print(f"  ⚠️ 医保层级重建失败: {ie}", flush=True)
                _emit("insurance", 1, 1, f"医保层级重建失败: {ie}")
        except Exception as se:
            print(f"  ⚠️ 入库失败（本地 result JSON 已写）: {se}", flush=True)
            _emit("save", 1, 1, f"入库失败: {se}（本地结果已保存）")

    total_time = time.time() - start_time

    # ========== 摘要 ==========
    print("\n" + "=" * 70, flush=True)
    print("流水线完成!")
    print("=" * 70, flush=True)
    print(f"  输出: {output_path}")
    print(f"  耗时: {total_time:.1f} 秒")

    stats = result.get("匹配统计", {})
    print(f"  原始项: {stats.get('原始项目数', 0)}")
    print(f"  展开后: {stats.get('展开后项目数', 0)}")
    print(f"  匹配率: {stats.get('匹配率', '?')}")
    print(f"  模糊标记: {stats.get('模糊标记数', 0)}")

    # 验证关键字段
    print("\n【验证】")
    ok = True
    for chapter in result.get("治疗章节", []):
        for item in chapter.get("治疗措施", []):
            name = item.get("治疗名称", "")
            expanded = item.get("展开项目", [])
            if not expanded:
                print(f"  ⚠️ {name}: 展开项目为空")
                ok = False
            else:
                for ei in expanded:
                    if not ei.get("医保核心编码"):
                        print(f"  ⚠️ {name}/{ei.get('展开名称')}: 编码为空")
                        ok = False
                    if not ei.get("编码溯源"):
                        print(f"  ⚠️ {name}/{ei.get('展开名称')}: 编码溯源为空")
                        ok = False

    if ok:
        print("  ✅ 所有治疗项都有展开结果和编码溯源")

    return result


def main():
    parser = argparse.ArgumentParser(description="指南全流水线重跑")
    parser.add_argument("--guide", default="甲状腺癌", help="指南名称")
    parser.add_argument("--disease", default="甲状腺恶性肿瘤", help="目标疾病名称")
    args = parser.parse_args()

    run_pipeline(args.guide, args.disease)


if __name__ == "__main__":
    main()
