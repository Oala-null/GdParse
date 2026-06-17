#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
医疗指南结构化处理器
三阶段AI协作流程：
1. 语义解析 -> 2. 智能匹配（语义召回+规则评分）-> 3. 结果整合

修改说明：
- 第2、3阶段已替换为基于TreatmentMatcher的智能匹配
- 使用"语义召回+规则加权排序"替代AI直接决策
- 可解释、可复现、符合医疗场景要求
"""

import json
import os
import sys
import urllib3
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

# Windows UTF-8 编码修复（必须在其他中文 print 之前）
import tool.encoding_fix  # noqa: F401

# 禁用SSL警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 添加外部包路径（如果安装在D盘）
EXTERNAL_PACKAGE_DIR = r"D:\AI\config"
if os.path.exists(EXTERNAL_PACKAGE_DIR):
    sys.path.insert(0, EXTERNAL_PACKAGE_DIR)
    print(f"[INFO] 已加载外部包目录: {EXTERNAL_PACKAGE_DIR}")

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tool.catalog_searcher import MedicalCatalogSearcher
from tool.treatment_matcher import TreatmentMatcher, MatchResult
from tool.term_expander import TermExpander, TermExpansionResult
from tool.candidate_builder import CandidateBuilder
from config.deepseek_config import DEEPSEEK_CONFIG

# 导入OpenAI客户端（DeepSeek API兼容OpenAI格式）
try:
    from openai import OpenAI
except ImportError:
    print("请先安装OpenAI SDK: pip install openai")
    raise


def _call_deepseek_with_retry(client, model: str, prompt: str,
                               temperature: float = 0.0,
                               initial_max_tokens: int = 8000,
                               max_retries: int = 2,
                               max_ceiling: int = 16384) -> str:
    """
    调用 DeepSeek API，自适应 max_tokens 重试。

    检测 finish_reason，若输出被截断则翻倍 max_tokens 重试。

    :param client: OpenAI 兼容客户端
    :param model: 模型名称
    :param prompt: 提示词
    :param temperature: 温度参数
    :param initial_max_tokens: 初始 max_tokens
    :param max_retries: 最大重试次数
    :param max_ceiling: max_tokens 上限
    :return: AI 返回的文本内容
    """
    current_max_tokens = initial_max_tokens

    for attempt in range(max_retries + 1):
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            max_tokens=current_max_tokens,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content
        finish_reason = response.choices[0].finish_reason

        print(f"[Stage 1] API 返回 {len(content)} 字符 (finish_reason={finish_reason})")

        # 正常完成
        if finish_reason == "stop":
            return content

        # finish_reason 非 "stop"（截断或未知），尝试 JSON 解析兜底
        # 如果截断但碰巧是合法 JSON，仍然可用
        try:
            json.loads(content)
            print(f"[Stage 1] finish_reason={finish_reason}，但 JSON 解析成功，继续使用")
            return content
        except (json.JSONDecodeError, TypeError):
            pass

        # 需要重试
        if attempt >= max_retries:
            break

        next_max_tokens = min(current_max_tokens * 2, max_ceiling)
        if next_max_tokens == current_max_tokens:
            # 已达上限，翻倍无效
            break

        print(f"[Stage 1] ⚠️ 输出被截断 (finish_reason={finish_reason})，"
              f"max_tokens {current_max_tokens} → {next_max_tokens}，重试中...")
        current_max_tokens = next_max_tokens

    raise ValueError(
        f"Stage 1: 无法从 AI 响应中提取完整输出，max_tokens 已达上限 ({current_max_tokens})。"
        f"指南内容可能过长，建议考虑拆分提取方案。响应前200字符: {content[:200]}..."
    )


@dataclass
class TreatmentItem:
    """治疗项目数据结构"""
    treatment_name: str  # 治疗名称（语义级）
    treatment_type: str  # 诊疗项目 / 药品
    implementation_level: str  # 必做 / 可做 / 不推荐做
    applicable_conditions: str  # 适用条件
    treatment_purpose: str  # 治疗目的
    guide_reference: str  # 指南依据
    search_keywords: List[str] = None  # 拓展的检索关键词
    matched_codes: List[Dict] = None  # 检索到的候选编码
    final_code: str = ""  # 最终确定的医保编码
    final_name: str = ""  # 最终确定的医保名称


def run_stage1(guide_name: str, disease_name: str,
               guide_source_dir: str = None,
               output_dir: str = None,
               max_text_chars: int = 15000) -> Dict:
    """
    独立执行 Stage 1 语义解析（DeepSeek V3）。

    轻量调用，不初始化 TreatmentMatcher / TermExpander 等重型组件。

    :param guide_name: 指南名称（如"甲状腺癌"）
    :param disease_name: 目标疾病名称（如"甲状腺恶性肿瘤"）
    :param guide_source_dir: PDF 文本目录，默认 src/pdf_result
    :param output_dir: 结果输出目录，默认 src/result
    :param max_text_chars: 指南原文最大字符数
    :return: 语义解析结果 dict
    """
    _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    guide_source_dir = guide_source_dir or os.path.join(_src_dir, "pdf_result")
    output_dir = output_dir or os.path.join(_src_dir, "result")

    # 1. 加载指南原文
    text_path = os.path.join(guide_source_dir, guide_name, "text.txt")
    if not os.path.exists(text_path):
        raise FileNotFoundError(f"PDF 文本文件不存在，请先上传并提取 PDF: {text_path}")

    with open(text_path, 'r', encoding='utf-8') as f:
        guide_text = f.read()
    print(f"[Stage 1] 已加载指南原文: {guide_name} ({len(guide_text)} 字符)")

    # 2. 加载 skill 模板
    skill_path = os.path.join(_src_dir, "skills", "stage1_semantic_parse.txt")
    if not os.path.exists(skill_path):
        raise FileNotFoundError(f"Skill 文件不存在: {skill_path}")
    with open(skill_path, 'r', encoding='utf-8') as f:
        skill_template = f.read()

    # 3. 构建 prompt
    guide_content = guide_text[:max_text_chars]
    is_truncated = len(guide_text) > max_text_chars
    truncated_notice = f"(原文已截断，仅显示前 {max_text_chars} 字符)" if is_truncated else ""

    prompt = skill_template
    prompt = prompt.replace('{guide_name}', guide_name)
    prompt = prompt.replace('{target_disease}', disease_name or guide_name)
    prompt = prompt.replace('{guide_content}', guide_content)
    prompt = prompt.replace('{total_length}', str(len(guide_text)))
    prompt = prompt.replace('{truncated_length}', str(max_text_chars if is_truncated else len(guide_text)))
    prompt = prompt.replace('{truncated_notice}', truncated_notice)

    # 4. 调用 DeepSeek V3 API（自适应 max_tokens 重试）
    import httpx
    http_client = httpx.Client(timeout=DEEPSEEK_CONFIG.get("timeout", 300))
    client = OpenAI(
        api_key=DEEPSEEK_CONFIG["api_key"],
        base_url=DEEPSEEK_CONFIG["base_url"],
        http_client=http_client,
    )
    model = DEEPSEEK_CONFIG["model"]
    print(f"[Stage 1] 调用 DeepSeek API (模型: {model})，Prompt 长度: {len(prompt)} 字符")

    ai_response = _call_deepseek_with_retry(
        client=client,
        model=model,
        prompt=prompt,
        temperature=DEEPSEEK_CONFIG.get("temperature", 0.0),
        initial_max_tokens=8000,
    )

    # 5. 解析 JSON
    import re
    parsed = None
    # 直接解析
    try:
        parsed = json.loads(ai_response)
    except json.JSONDecodeError:
        pass
    # 代码块
    if parsed is None:
        for m in re.findall(r'```(?:json)?\s*([\s\S]*?)\s*```', ai_response):
            try:
                parsed = json.loads(m)
                break
            except json.JSONDecodeError:
                continue
    # 花括号
    if parsed is None:
        start = ai_response.find('{')
        end = ai_response.rfind('}')
        if start != -1 and end != -1:
            try:
                parsed = json.loads(ai_response[start:end + 1])
            except json.JSONDecodeError:
                pass
    if parsed is None:
        raise ValueError(f"Stage 1: 无法从 AI 响应中提取 JSON: {ai_response[:200]}...")

    # 6. 保存中间结果
    intermediate_dir = os.path.join(output_dir, guide_name, "intermediate")
    os.makedirs(intermediate_dir, exist_ok=True)

    from datetime import datetime
    record = {
        "stage": "stage1_semantic_parse",
        "timestamp": datetime.now().isoformat(),
        "prompt": prompt,
        "ai_response": ai_response,
        "parsed_result": parsed,
    }
    record_path = os.path.join(intermediate_dir, "stage1_semantic_parse_record.json")
    with open(record_path, 'w', encoding='utf-8') as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    print(f"[Stage 1] 结果已保存: {record_path}")
    return parsed


class GuideProcessor:
    """
    指南处理器
    实现三阶段AI协作流程
    """

    def __init__(self,
                 guide_source_dir: str = None,
                 output_dir: str = None):
        _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        guide_source_dir = guide_source_dir or os.path.join(_src_dir, "pdf_result")
        output_dir = output_dir or os.path.join(_src_dir, "result")
        self.catalog_searcher = MedicalCatalogSearcher()
        self.guide_source_dir = guide_source_dir  # 指南原文来源目录
        self.output_dir = output_dir  # 结果输出目录
        self.semantic_result = None  # 第1轮结果
        self.matching_results = {}  # 第2轮结果 {治疗名称: MatchResult}
        self.final_result = None  # 第3轮结果
        self.current_guide_name = None  # 当前处理的指南名称
        self.guide_text = None  # 当前指南的原文

        # 初始化TreatmentMatcher（新的智能匹配器）
        print("【初始化】加载治疗名称智能匹配器...")
        self.matcher = TreatmentMatcher()
        print("  ✅ 智能匹配器加载完成")

        # 初始化TermExpander（Stage 1.5 术语展开）
        print("【初始化】加载术语展开器 (M3-Plus)...")
        try:
            self.term_expander = TermExpander()
            print("  ✅ 术语展开器加载完成")
        except Exception as e:
            print(f"  ⚠️ 术语展开器加载失败: {e}")
            self.term_expander = None

        # 展开结果缓存 {治疗名称: TermExpansionResult}
        self.expansion_results = {}

        # 初始化 DeepSeek API 客户端（OpenAI兼容格式）
        import httpx
        http_client = httpx.Client(
            timeout=DEEPSEEK_CONFIG.get("timeout", 300)
        )

        self.llm_client = OpenAI(
            api_key=DEEPSEEK_CONFIG["api_key"],
            base_url=DEEPSEEK_CONFIG["base_url"],
            http_client=http_client
        )

    def call_llm_api(self, prompt: str, max_tokens: int = 8000) -> str:
        """
        调用 DeepSeek API（Stage 1 语义解析），支持自适应 max_tokens 重试。

        :param prompt: 提示词
        :param max_tokens: 初始最大返回token数
        :return: AI返回的文本
        """
        model = DEEPSEEK_CONFIG["model"]
        try:
            print(f"\n  正在调用 DeepSeek API (模型: {model})...")
            print(f"  Prompt长度: {len(prompt)} 字符")

            content = _call_deepseek_with_retry(
                client=self.llm_client,
                model=model,
                prompt=prompt,
                temperature=DEEPSEEK_CONFIG.get("temperature", 0.0),
                initial_max_tokens=max_tokens,
            )

            print(f"  ✅ API调用成功，返回内容长度: {len(content)} 字符")
            return content

        except Exception as e:
            print(f"  ❌ API调用失败: {e}")
            import traceback
            traceback.print_exc()
            raise

    def load_guide_text(self, guide_name: str) -> str:
        """
        加载指定指南的原文（从pdf_result目录中读取text.txt）

        :param guide_name: 指南名称（如：甲状腺癌）
        :return: 指南原文文本
        """
        text_file_path = os.path.join(self.guide_source_dir, guide_name, "text.txt")

        if not os.path.exists(text_file_path):
            raise FileNotFoundError(f"指南原文不存在: {text_file_path}")

        with open(text_file_path, 'r', encoding='utf-8') as f:
            guide_text = f.read()

        self.current_guide_name = guide_name
        self.guide_text = guide_text

        print(f"已加载指南原文: {guide_name}")
        print(f"  - 文件路径: {text_file_path}")
        print(f"  - 文本长度: {len(guide_text)} 字符")

        return guide_text

    def _load_skill(self, skill_name: str) -> str:
        """
        从外部文件加载skill

        :param skill_name: skill文件名（不含路径）
        :return: skill内容
        """
        skill_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "skills",
            skill_name
        )

        if not os.path.exists(skill_path):
            raise FileNotFoundError(f"Skill文件不存在: {skill_path}")

        with open(skill_path, 'r', encoding='utf-8') as f:
            return f.read()

    # ========== 第1阶段：语义解析（从外部加载Skill）==========
    def stage1_semantic_parse_prompt(self, target_disease: str = None, max_chars: int = 12000) -> str:
        """
        生成第1轮语义解析的Prompt

        使用已加载的指南原文（self.guide_text）
        支持指定目标疾病，只提取该疾病相关的治疗信息

        :param target_disease: 目标疾病名称（如：甲状腺恶性肿瘤），为None则提取全部
        :param max_chars: 指南原文最大字符数
        :return: Prompt文本
        """
        if not self.guide_text:
            raise ValueError("指南原文未加载，请先调用 load_guide_text()")

        # 加载外部skill
        skill_template = self._load_skill("stage1_semantic_parse.txt")

        # 智能截断：尽量保留完整章节
        guide_content = self.guide_text[:max_chars]

        # 构建截断提示
        is_truncated = len(self.guide_text) > max_chars
        truncated_notice = "(原文已截断，仅显示前 " + str(max_chars) + " 字符)" if is_truncated else ""

        # 填充变量（使用replace避免与JSON中的花括号冲突）
        prompt = skill_template
        prompt = prompt.replace('{guide_name}', self.current_guide_name)
        prompt = prompt.replace('{target_disease}', target_disease or self.current_guide_name)
        prompt = prompt.replace('{guide_content}', guide_content)
        prompt = prompt.replace('{total_length}', str(len(self.guide_text)))
        prompt = prompt.replace('{truncated_length}', str(max_chars if is_truncated else len(self.guide_text)))
        prompt = prompt.replace('{truncated_notice}', truncated_notice)

        return prompt

    # ========== 第1.5阶段：术语展开（M3-Plus）==========
    def execute_stage1_5_expansion(self, treatment_items: List[Dict],
                                    disease_name: str = "") -> List[Dict]:
        """
        执行第1.5阶段：使用 M3-Plus 将指南术语展开为具体医保项目

        :param treatment_items: 治疗项目列表 [{"治疗名称": "", "治疗类型": "", ...}]
        :param disease_name: 疾病名称
        :return: 展开后的治疗项目列表（每个原始项可能展开为多个子项）
        """
        if self.term_expander is None:
            print("  ⚠️ 术语展开器不可用，跳过 Stage 1.5")
            return treatment_items

        # 初始化候选列表构建器（锚定模式）
        try:
            candidate_builder = CandidateBuilder()
            print(f"  ✅ 候选列表构建器已就绪 (疾病: {disease_name})")
        except Exception as e:
            print(f"  ⚠️ 候选列表构建器初始化失败: {e}，回退到自由生成模式")
            candidate_builder = None

        print(f"\n  开始术语展开 ({len(treatment_items)} 个项目)...")
        expansion_results = self.term_expander.expand_batch(
            treatment_items, disease_name,
            candidate_builder=candidate_builder,
        )

        # 缓存展开结果
        for er in expansion_results:
            self.expansion_results[er.原始名称] = er

        # 构建展开后的项目列表（每个子项独立走 Stage 2 匹配）
        expanded_items = []
        for item, exp_result in zip(treatment_items, expansion_results):
            original_name = item.get("治疗名称", "")

            for expanded in exp_result.展开项目:
                expanded_item = item.copy()
                expanded_item["原始治疗名称"] = original_name
                # [未匹配:描述] → 提取描述文本作为 Stage 2 搜索查询
                exp_name = expanded.项目名称
                if exp_name.startswith("[未匹配:") and exp_name.endswith("]"):
                    exp_name = exp_name[len("[未匹配:"):-1]
                expanded_item["治疗名称"] = exp_name
                expanded_item["展开项目类别"] = expanded.项目类别
                expanded_item["展开临床科室"] = expanded.临床科室
                expanded_item["展开必要性"] = expanded.必要性
                expanded_item["展开理由"] = expanded.展开理由
                # 透传路径分类信息（章节级 + 措施级覆盖）
                expanded_item["章节路径类型"] = exp_result.路径类型
                expanded_item["路径类型覆盖"] = expanded.路径类型覆盖
                expanded_item["路径覆盖理由"] = expanded.路径覆盖理由
                # 如果展开模块将类型改为药品，更新治疗类型
                if expanded.项目类别 == "药品":
                    expanded_item["治疗类型"] = "药品"
                expanded_items.append(expanded_item)

        print(f"  ✅ 术语展开完成: {len(treatment_items)} 项 → {len(expanded_items)} 项")
        return expanded_items

    # ========== 第2阶段：智能匹配（语义召回+规则评分）==========
    def execute_stage2_matching(self, treatment_items: List[Dict]) -> Dict[str, MatchResult]:
        """
        执行第2阶段：使用TreatmentMatcher对每个治疗项目进行智能匹配

        匹配流程：
        1. 治疗名称结构化（抽取主术式、部位、范围、入路）
        2. 语义召回Top20候选
        3. 规则加权评分（主术式40/部位30/范围20/入路10/语义30）
        4. 选出唯一最高分

        :param treatment_items: 治疗项目列表 [{"治疗名称": "", "治疗类型": ""}, ...]
        :return: {治疗名称: MatchResult}
        """
        matching_results = {}

        for item in treatment_items:
            treatment_name = item.get("治疗名称", "")
            treatment_type = item.get("治疗类型", "诊疗项目")
            guide_reference = item.get("指南依据", "")
            treatment_purpose = item.get("治疗目的", "")
            applicable_conditions = item.get("适用条件", "")

            if not treatment_name:
                continue

            print(f"\n  匹配: {treatment_name} ({treatment_type})")
            if guide_reference:
                print(f"       指南依据: {guide_reference[:50]}..." if len(guide_reference) > 50 else f"       指南依据: {guide_reference}")

            # 使用TreatmentMatcher进行匹配（传入指南依据和展开元数据作为上下文）
            try:
                result = self.matcher.match(
                    treatment_name,
                    treatment_type,
                    guide_reference=guide_reference,
                    treatment_purpose=treatment_purpose,
                    applicable_conditions=applicable_conditions,
                    item_category=item.get("展开项目类别", ""),
                    department=item.get("展开临床科室", ""),
                )
                matching_results[treatment_name] = result

                # 显示匹配结果摘要
                print(f"    ✅ 选中: {result.selected_name}")
                print(f"       核心编码: {result.selected_code}")
                if result.selected_comprehensive_code:
                    print(f"       综合编码: {result.selected_comprehensive_code}")
                    print(f"       综合名称: {result.selected_comprehensive_name}")
                print(f"       总分: {result.total_score:.2f} (规则{result.rule_score} + 语义{result.semantic_score:.2f})")
                if result.flag_ambiguous:
                    print(f"       ⚠️ 警告: 匹配结果模糊（前两名分差<5）")

            except Exception as e:
                print(f"    ❌ 匹配失败: {e}")
                # 创建空结果
                from treatment_matcher import MatchResult
                matching_results[treatment_name] = MatchResult(
                    input_name=treatment_name,
                    treatment_type=treatment_type,
                    selected_code="",
                    selected_name="",
                    selected_comprehensive_code="",
                    selected_comprehensive_name="",
                    total_score=0,
                    semantic_similarity=0,
                    rule_score=0,
                    semantic_score=0,
                    flag_ambiguous=True,
                    score_detail=[],
                    top_candidates=[],
                    match_log={"error": str(e)}
                )

        return matching_results

    # ========== 第3阶段：结果整合（一对多输出结构）==========
    def integrate_matching_results(self,
                                   semantic_json: Dict,
                                   matching_results: Dict[str, MatchResult]) -> Dict:
        """
        整合匹配结果到最终的JSON结构中

        一对多输出结构：
        每个治疗措施包含 `展开项目` 数组，每个展开子项独立携带医保编码匹配结果。
        同时保留旧字段（医保核心编码/名称）以保持向后兼容（取第一个展开项的结果）。
        """
        result = semantic_json.copy()

        # 构建 原始名称 → [展开子项匹配结果] 的映射
        original_to_expanded = {}  # {原始名称: [(展开名称, MatchResult), ...]}
        for name, mr in matching_results.items():
            # 从展开结果中查找原始名称
            original_name = None
            for orig, er in self.expansion_results.items():
                for exp_item in er.展开项目:
                    if exp_item.项目名称 == name:
                        original_name = orig
                        break
                if original_name:
                    break

            if original_name is None:
                # 没有展开记录，说明名称未经展开
                original_name = name

            if original_name not in original_to_expanded:
                original_to_expanded[original_name] = []
            original_to_expanded[original_name].append((name, mr))

        def _fill_treatment_item(item: Dict, chapter_path_type: str = ""):
            """为单个治疗措施填充展开+匹配结果"""
            treatment_name = item.get("治疗名称", "")
            # 措施级路径覆盖：优先 item 自带（来自 Stage 1）→ 否则继承章节
            treatment_path_override = item.get("路径类型覆盖", None)
            effective_path_type = treatment_path_override or chapter_path_type

            # 查找展开后的匹配结果
            expanded_matches = original_to_expanded.get(treatment_name, [])

            if not expanded_matches:
                # 没有匹配结果（可能未展开也未匹配到）
                # 尝试直接从 matching_results 中查找
                if treatment_name in matching_results:
                    mr = matching_results[treatment_name]
                    expanded_matches = [(treatment_name, mr)]

            if not expanded_matches:
                return

            # 构建展开项目数组（一对多）
            expanded_items_output = []
            for exp_name, mr in expanded_matches:
                # 从展开结果中获取元数据
                exp_meta = {}
                if treatment_name in self.expansion_results:
                    for exp_item in self.expansion_results[treatment_name].展开项目:
                        if exp_item.项目名称 == exp_name:
                            exp_meta = {
                                "项目类别": exp_item.项目类别,
                                "临床科室": exp_item.临床科室,
                                "必要性": exp_item.必要性,
                                "展开理由": exp_item.展开理由,
                            }
                            break

                expanded_item = {
                    "展开名称": exp_name,
                    **exp_meta,
                    "医保核心编码": mr.selected_code,
                    "医保核心名称": mr.selected_name,
                    "医保综合编码": mr.selected_comprehensive_code,
                    "医保综合名称": mr.selected_comprehensive_name,
                    "匹配置信度": round(mr.total_score, 2),
                    "匹配评分明细": mr.score_detail,
                    "匹配模糊标记": mr.flag_ambiguous,
                    "路径类型": effective_path_type,
                    "路径类型覆盖": treatment_path_override,
                }
                expanded_items_output.append(expanded_item)

            # 写入展开项目数组
            item["展开项目"] = expanded_items_output

            # 向后兼容：保留旧字段（取第一个展开项的结果）
            first = expanded_matches[0][1]
            item["医保核心编码"] = first.selected_code
            item["医保核心名称"] = first.selected_name
            item["医保综合编码"] = first.selected_comprehensive_code
            item["医保综合名称"] = first.selected_comprehensive_name
            item["匹配评分"] = round(first.total_score, 2)
            item["语义相似度"] = round(first.semantic_similarity, 4)
            item["评分明细"] = first.score_detail
            item["匹配模糊标记"] = first.flag_ambiguous

            if first.match_log and "input_info" in first.match_log:
                input_info = first.match_log["input_info"]
                if input_info.get("enhanced_query"):
                    item["匹配使用的查询"] = input_info["enhanced_query"]

            if first.flag_ambiguous:
                item["备注"] = "匹配结果不确定，建议人工复核"

        # 整合治疗章节（章节级 路径类型/路径归属理由 已在 Stage 1 写入，原样保留）
        for chapter in result.get("治疗章节", []):
            chapter_path_type = chapter.get("路径类型", "")
            for item in chapter.get("治疗措施", []):
                _fill_treatment_item(item, chapter_path_type=chapter_path_type)

        # 添加匹配统计信息
        total_original = len(self.expansion_results) if self.expansion_results else len(matching_results)
        total_expanded = len(matching_results)
        matched_items = sum(1 for r in matching_results.values() if r.selected_code)
        ambiguous_items = sum(1 for r in matching_results.values() if r.flag_ambiguous)

        result["匹配统计"] = {
            "原始项目数": total_original,
            "展开后项目数": total_expanded,
            "成功匹配": matched_items,
            "匹配率": f"{matched_items/total_expanded*100:.1f}%" if total_expanded > 0 else "0%",
            "模糊标记数": ambiguous_items,
            "匹配方法": "M3-Plus术语展开 + 语义召回Top50 + Reranker精排 + 动态权重评分",
            "评分权重": {
                "手术类": "语义40% + 科室15% + 部位25% + 术式20%",
                "检查类": "语义50% + 科室30% + 部位15% + 术式5%",
                "药品类": "语义70% + 科室20% + 部位10% + 术式0%",
                "支持类": "语义60% + 科室25% + 部位15% + 术式0%",
            }
        }

        return result

    # ========== 完整处理流程 ==========
    def process_guide(self,
                      guide_name: str,
                      target_disease: str = None,
                      max_text_chars: int = 12000,
                      guide_text: str = None) -> Dict:
        """
        完整的三阶段处理流程

        :param guide_name: 指南名称（如：甲状腺癌）
        :param target_disease: 目标疾病名称（如：甲状腺恶性肿瘤），只提取该疾病相关的治疗
        :param max_text_chars: 指南原文最大字符数（避免超出AI token限制）
        :param guide_text: 可选，直接传入指南文本（PDF已解析的文本），如果不传则从文件加载
        :return: 完整的结构化JSON
        """
        print("="*70)
        print("开始三阶段指南处理流程")
        if target_disease:
            print(f"目标疾病: {target_disease}（从《{guide_name}》指南中提取）")
        print("="*70)

        # ========== 第0步：加载指南原文 ==========
        print("\n【第0步】加载指南原文...")
        if guide_text:
            # 直接传入的文本（PDF已解析）
            self.guide_text = guide_text
            self.current_guide_name = guide_name
            print(f"  ✓ 使用传入的指南文本（{len(guide_text)} 字符）")
        else:
            # 从文件加载
            self.load_guide_text(guide_name)

        # ========== 第1阶段：语义解析（调用独立 run_stage1）==========
        print("\n【第1阶段】语义解析...")
        if target_disease:
            print(f"- 只提取与【{target_disease}】相关的治疗信息...")
        else:
            print("- 提取所有疾病类型的治疗信息...")

        try:
            semantic_result = run_stage1(
                guide_name=guide_name,
                disease_name=target_disease or guide_name,
                guide_source_dir=self.guide_source_dir,
                output_dir=self.output_dir,
                max_text_chars=max_text_chars,
            )
            self.semantic_result = semantic_result
            print(f"  ✅ 第1阶段完成，提取到治疗方案")
        except Exception as e:
            print(f"  ⚠️ 第1阶段失败，使用备用方案: {e}")
            semantic_result = self._mock_stage1_result(target_disease)
            self.semantic_result = semantic_result

        # 提取所有治疗项目信息（包含名称和类型）用于第1.5阶段
        treatment_items = self._extract_treatment_items(semantic_result)
        print(f"\n提取到 {len(treatment_items)} 个治疗项目")

        # ========== 第1.5阶段：术语展开（M3-Plus）==========
        print("\n【第1.5阶段】术语展开 (M3-Plus)...")
        print("- 将指南术语展开为具体医保可收费项目...")

        try:
            expanded_items = self.execute_stage1_5_expansion(
                treatment_items, disease_name=target_disease or guide_name
            )
            print(f"  ✅ 第1.5阶段完成")

            # 保存第1.5阶段中间结果
            expansion_dicts = {
                name: TermExpander.to_dict(er)
                for name, er in self.expansion_results.items()
            }
            self.save_intermediate_result(
                stage_name="stage1_5_term_expansion",
                prompt="使用 Baichuan M3-Plus 进行术语展开",
                ai_response=json.dumps(expansion_dicts, ensure_ascii=False, indent=2),
                parsed_result=expansion_dicts,
                guide_name=guide_name
            )
        except Exception as e:
            print(f"  ⚠️ 第1.5阶段失败: {e}")
            import traceback
            traceback.print_exc()
            expanded_items = treatment_items  # 回退到未展开的项目

        # ========== 第2阶段：智能匹配（语义召回+规则评分）==========
        print("\n【第2阶段】智能匹配（语义召回+Reranker精排+动态权重评分）...")
        print("- 对每个治疗项目进行结构化分析...")
        print("- 语义召回Top50候选...")
        print("- Cross-Encoder Reranker 精排...")
        print("- 动态权重评分选择最佳匹配...")

        try:
            matching_results = self.execute_stage2_matching(expanded_items)
            self.matching_results = matching_results
            print(f"\n  ✅ 第2阶段完成，完成 {len(matching_results)} 个治疗项目的匹配")

            # 保存第2阶段中间结果（包含详细匹配日志）
            self.save_matching_intermediate_result(
                stage_name="stage2_intelligent_matching",
                matching_results=matching_results,
                guide_name=guide_name
            )
        except Exception as e:
            print(f"  ⚠️ 第2阶段失败: {e}")
            import traceback
            traceback.print_exc()
            # 创建空的匹配结果
            matching_results = {}

        # ========== 第3阶段：结果整合 ==========
        print("\n【第3阶段】结果整合...")
        print("- 将匹配结果整合到结构化JSON中...")

        try:
            final_result = self.integrate_matching_results(semantic_result, matching_results)
            self.final_result = final_result
            print(f"  ✅ 第3阶段完成，已生成最终结果")

            # 保存第3阶段中间结果
            self.save_intermediate_result(
                stage_name="stage3_result_integration",
                prompt="使用TreatmentMatcher.match()进行智能匹配，整合匹配结果到最终JSON",
                ai_response=f"已整合 {len(matching_results)} 个治疗项目的匹配结果",
                parsed_result=final_result,
                guide_name=guide_name
            )
        except Exception as e:
            print(f"  ⚠️ 第3阶段失败: {e}")
            final_result = semantic_result  # 回退到仅语义解析结果
            self.final_result = final_result

        print("\n" + "="*70)
        print("三阶段处理完成！")
        print("="*70)

        return final_result

    def get_output_path(self, guide_name: str, target_disease: str = None) -> str:
        """
        生成输出文件路径

        :param guide_name: 指南名称
        :param target_disease: 目标疾病名称
        :return: 输出文件完整路径
        """
        # 构建指南专属输出目录: result/{指南名称}/
        guide_output_dir = os.path.join(self.output_dir, guide_name)
        os.makedirs(guide_output_dir, exist_ok=True)

        # 构建文件名
        if target_disease and target_disease != guide_name:
            filename = f"result_{target_disease}.json"
        else:
            filename = "result.json"

        return os.path.join(guide_output_dir, filename)

    def save_result(self, result: Dict, guide_name: str, target_disease: str = None) -> str:
        """
        保存处理结果到文件

        :param result: 处理结果字典
        :param guide_name: 指南名称
        :param target_disease: 目标疾病名称
        :return: 保存的文件路径
        """
        output_path = self.get_output_path(guide_name, target_disease)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        print(f"\n结果已保存: {output_path}")
        return output_path

    @staticmethod
    def _get_timestamp() -> str:
        """获取当前时间戳"""
        from datetime import datetime
        return datetime.now().isoformat()

    def save_intermediate_result(self, stage_name: str, prompt: str, ai_response: str,
                                  parsed_result: Dict = None, guide_name: str = None):
        """
        保存中间结果（每次AI交互的完整记录）

        :param stage_name: 阶段名称（如：stage1_semantic_parse）
        :param prompt: 发送给AI的Prompt
        :param ai_response: AI返回的原始响应
        :param parsed_result: 解析后的结果（如果有）
        :param guide_name: 指南名称
        """
        # 构建中间结果目录
        if guide_name:
            intermediate_dir = os.path.join(self.output_dir, guide_name, "intermediate")
        else:
            intermediate_dir = os.path.join(self.output_dir, "intermediate")

        os.makedirs(intermediate_dir, exist_ok=True)

        # 保存完整记录
        record = {
            "stage": stage_name,
            "timestamp": self._get_timestamp(),
            "prompt": prompt,
            "ai_response": ai_response,
            "parsed_result": parsed_result
        }

        # 保存为JSON文件
        json_path = os.path.join(intermediate_dir, f"{stage_name}_record.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(record, f, ensure_ascii=False, indent=2)

        # 同时保存为易读的文本文件
        txt_path = os.path.join(intermediate_dir, f"{stage_name}.txt")
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(f"=" * 70 + "\n")
            f.write(f"阶段: {stage_name}\n")
            f.write(f"时间: {self._get_timestamp()}\n")
            f.write(f"=" * 70 + "\n\n")

            f.write("【PROMPT】\n")
            f.write(prompt)
            f.write("\n\n" + "=" * 70 + "\n\n")

            f.write("【AI响应】\n")
            f.write(ai_response)
            f.write("\n\n" + "=" * 70 + "\n\n")

            if parsed_result:
                f.write("【解析后的结果】\n")
                f.write(json.dumps(parsed_result, ensure_ascii=False, indent=2))

        print(f"  中间结果已保存: {json_path}")
        return json_path, txt_path

    def save_matching_intermediate_result(self,
                                           stage_name: str,
                                           matching_results: Dict[str, MatchResult],
                                           guide_name: str = None):
        """
        保存匹配中间结果（包含详细匹配日志）

        :param stage_name: 阶段名称
        :param matching_results: 匹配结果字典 {治疗名称: [MatchResult, ...]}
        :param guide_name: 指南名称
        """
        # 构建中间结果目录
        if guide_name:
            intermediate_dir = os.path.join(self.output_dir, guide_name, "intermediate")
        else:
            intermediate_dir = os.path.join(self.output_dir, "intermediate")

        os.makedirs(intermediate_dir, exist_ok=True)

        # 将MatchResult转换为可序列化的字典
        results_dict = {}
        for name, result in matching_results.items():
            results_dict[name] = self.matcher.to_dict(result)
            # 添加完整匹配日志
            results_dict[name]["_完整日志"] = result.match_log

        # 计算统计信息
        total_items = len(matching_results)
        matched_items = sum(1 for r in matching_results.values() if r.selected_code)
        ambiguous_items = sum(1 for r in matching_results.values() if r.flag_ambiguous)

        # 保存完整记录
        record = {
            "stage": stage_name,
            "timestamp": self._get_timestamp(),
            "matching_results": results_dict,
            "summary": {
                "总项目数": total_items,
                "成功匹配": matched_items,
                "模糊标记": ambiguous_items
            }
        }

        # 保存为JSON文件
        json_path = os.path.join(intermediate_dir, f"{stage_name}_record.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(record, f, ensure_ascii=False, indent=2)

        # 同时保存为易读的文本文件
        txt_path = os.path.join(intermediate_dir, f"{stage_name}.txt")
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(f"=" * 70 + "\n")
            f.write(f"阶段: {stage_name}\n")
            f.write(f"时间: {self._get_timestamp()}\n")
            f.write(f"=" * 70 + "\n\n")

            f.write(f"【匹配统计】\n")
            summary = record["summary"]
            f.write(f"  总项目数: {summary['总项目数']}\n")
            f.write(f"  成功匹配: {summary['成功匹配']}\n")
            f.write(f"  模糊标记: {summary['模糊标记']}\n\n")

            f.write("=" * 70 + "\n")
            f.write("【详细匹配结果】\n")
            f.write("=" * 70 + "\n\n")

            for name, result in matching_results.items():
                f.write(f"\n{'─' * 70}\n")
                f.write(f"治疗名称: {name}\n")
                f.write(f"{'─' * 70}\n")
                # 写入指南依据（如果有）
                if result.match_log and "input_info" in result.match_log:
                    input_info = result.match_log["input_info"]
                    if input_info.get("guide_reference"):
                        guide_ref = input_info["guide_reference"]
                        if len(guide_ref) > 80:
                            guide_ref = guide_ref[:77] + "..."
                        f.write(f"  指南依据: {guide_ref}\n")
                f.write(f"  核心编码: {result.selected_code}\n")
                f.write(f"  核心名称: {result.selected_name}\n")
                if result.selected_comprehensive_code:
                    f.write(f"  综合编码: {result.selected_comprehensive_code}\n")
                    f.write(f"  综合名称: {result.selected_comprehensive_name}\n")
                f.write(f"  总分: {result.total_score:.2f}\n")
                f.write(f"  规则分: {result.rule_score}\n")
                f.write(f"  语义分: {result.semantic_score:.2f}\n")
                f.write(f"  语义相似度: {result.semantic_similarity:.4f}\n")
                f.write(f"  模糊标记: {result.flag_ambiguous}\n")

                if result.score_detail:
                    f.write(f"\n  评分明细:\n")
                    for detail in result.score_detail:
                        status = "✓" if detail.get("matched") else "✗"
                        f.write(f"    {status} {detail['rule']}: {detail['score']}\n")

                # 写入Top20候选（如果存在）
                if result.top_candidates and len(result.top_candidates) > 0:
                    f.write(f"\n  Top20候选:\n")
                    for i, cand in enumerate(result.top_candidates[:5], 1):  # 只显示前5
                        f.write(f"    {i}. {cand.name} ({cand.code}) - 总分:{cand.total_score:.2f}")
                        if cand.comprehensive_name:
                            f.write(f" [综合:{cand.comprehensive_name}]")
                        f.write("\n")

        print(f"  中间结果已保存: {json_path}")
        return json_path, txt_path

    # ========== 辅助方法 ==========
    def _extract_treatment_items(self, semantic_json: Dict) -> List[Dict]:
        """
        从语义解析结果中提取所有治疗项目信息（包括名称和类型）

        :return: [{"治疗名称": "", "治疗类型": ""}, ...]
        """
        items = []

        # 遍历治疗章节
        for chapter in semantic_json.get("治疗章节", []):
            chapter_path_type = chapter.get("路径类型", "")
            for item in chapter.get("治疗措施", []):
                if item.get("治疗名称"):
                    items.append({
                        "治疗名称": item["治疗名称"],
                        "治疗类型": item.get("治疗类型", "诊疗项目"),
                        "指南依据": item.get("指南依据", ""),
                        "治疗目的": item.get("治疗目的", ""),
                        "适用条件": item.get("适用条件", ""),
                        "章节路径类型": chapter_path_type,
                        "路径类型覆盖": item.get("路径类型覆盖", None),
                        "路径覆盖理由": item.get("路径覆盖理由", ""),
                    })

        # 去重（基于治疗名称）
        seen = set()
        unique_items = []
        for item in items:
            if item["治疗名称"] not in seen:
                seen.add(item["治疗名称"])
                unique_items.append(item)

        return unique_items

    def _extract_treatment_names(self, semantic_json: Dict) -> List[str]:
        """从语义解析结果中提取所有治疗名称（向后兼容）"""
        items = self._extract_treatment_items(semantic_json)
        return [item["治疗名称"] for item in items]

    # ========== 辅助方法 ==========
    def _extract_json_from_response(self, response: str) -> Dict:
        """
        从AI响应中提取JSON

        :param response: AI返回的文本
        :return: 解析后的JSON字典
        """
        import re

        # 尝试直接解析
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            pass

        # 尝试提取代码块中的JSON
        json_pattern = r'```(?:json)?\s*([\s\S]*?)\s*```'
        matches = re.findall(json_pattern, response)

        for match in matches:
            try:
                return json.loads(match)
            except json.JSONDecodeError:
                continue

        # 尝试提取花括号中的内容
        try:
            start = response.find('{')
            end = response.rfind('}')
            if start != -1 and end != -1:
                return json.loads(response[start:end+1])
        except json.JSONDecodeError:
            pass

        raise ValueError(f"无法从AI响应中提取有效的JSON: {response[:200]}...")

    def _merge_results_manually(self, semantic_json: Dict, search_results: Dict) -> Dict:
        """
        手动合并结果（当第3阶段AI调用失败时使用）

        :param semantic_json: 语义解析结果
        :param search_results: 检索结果
        :return: 合并后的JSON
        """
        result = semantic_json.copy()

        # 为每个治疗措施匹配第一个候选编码
        for chapter in result.get("治疗章节", []):
            for item in chapter.get("治疗措施", []):
                treatment_name = item.get("治疗名称", "")
                if treatment_name in search_results:
                    candidates = search_results[treatment_name].get("候选结果", [])
                    if candidates:
                        best_match = candidates[0]
                        item["医保编码"] = best_match.get("核心码", "")
                        item["医保名称"] = best_match.get("核心名称", "")
                        item["编码级别"] = "核心码" if best_match.get("核心码") else ""

        return result

    # ========== 模拟数据（实际应替换为AI调用）==========
    def _mock_stage1_result(self, target_disease: str = None) -> Dict:
        """模拟第1阶段结果"""
        # 根据目标疾病返回不同的模拟数据
        disease_name = target_disease if target_disease else "甲状腺癌"

        return {
            "疾病信息": {
                "疾病名称": disease_name,
                "疾病分类": "恶性肿瘤",
                "疾病分型": target_disease if target_disease else "未指定",
                "疾病症状": ["颈部肿块", "声音嘶哑"],
            },
            "治疗方案总览": {
                "治疗策略概述": f"{disease_name}的综合治疗方案"
            },
            "治疗章节": [
                {
                    "章节名称": "术前检查",
                    "适用条件": f"适用于{disease_name}患者",
                    "治疗措施": [
                        {
                            "治疗名称": "甲状腺超声检查",
                            "治疗类型": "诊疗项目",
                            "实施级别": "必做",
                            "治疗目的": "明确诊断",
                            "指南依据": f"《{self.current_guide_name}》相关章节"
                        },
                        {
                            "治疗名称": "细针穿刺活检",
                            "治疗类型": "诊疗项目",
                            "实施级别": "必做",
                            "治疗目的": "病理确诊",
                            "指南依据": f"《{self.current_guide_name}》相关章节"
                        }
                    ]
                },
                {
                    "章节名称": "手术治疗",
                    "适用条件": f"适用于{disease_name}患者",
                    "治疗措施": [
                        {
                            "治疗名称": "甲状腺全切除术",
                            "治疗类型": "诊疗项目",
                            "实施级别": "必做",
                            "治疗目的": "切除病灶",
                            "指南依据": f"《{self.current_guide_name}》相关章节"
                        }
                    ]
                },
                {
                    "章节名称": "术后治疗",
                    "适用条件": f"适用于{disease_name}患者",
                    "治疗措施": [
                        {
                            "治疗名称": "左甲状腺素钠",
                            "治疗类型": "药品",
                            "实施级别": "必做",
                            "治疗目的": "替代治疗",
                            "指南依据": f"《{self.current_guide_name}》相关章节"
                        }
                    ]
                }
            ],
            "治疗禁忌与不推荐事项": [],
            "备注与不确定性说明": {
                "语义不明确内容": [],
                "医保匹配不确定点": [],
                "需结合临床判断说明": f"本提取结果仅针对{disease_name}，已从《{self.current_guide_name}》指南中筛选"
            }
        }

    def _mock_stage2_result(self, treatment_names: List[str]) -> List[Dict]:
        """模拟第2阶段结果"""
        mapping = {
            "甲状腺超声检查": ["甲状腺超声", "超声检查", "B超"],
            "细针穿刺活检": ["细针穿刺", "穿刺活检", "活检"],
            "甲状腺全切除术": ["甲状腺全切除", "甲状腺切除", "甲状腺手术"],
            "左甲状腺素钠": ["左甲状腺素", "甲状腺素", "优甲乐"]
        }

        result = []
        for name in treatment_names:
            is_med = "素" in name or "药" in name  # 简单判断
            result.append({
                "治疗名称": name,
                "治疗类型": "药品" if is_med else "诊疗项目",
                "检索关键词": mapping.get(name, [name])
            })
        return result

    def _mock_stage3_result(self, semantic_json: Dict, search_results: Dict) -> Dict:
        """模拟第3阶段结果"""
        # 简化处理：直接返回原始JSON（实际应填充编码）
        return semantic_json


def main():
    """
    实际运行示例：甲状腺癌指南 -> 甲状腺恶性肿瘤
    """
    # 创建处理器
    processor = GuideProcessor()

    try:
        print("\n" + "="*70)
        print("实际运行：甲状腺癌指南 -> 提取甲状腺恶性肿瘤治疗方案")
        print("="*70)

        # 设置要处理的指南和目标疾病
        guide_name = "甲状腺癌"
        target_disease = "甲状腺恶性肿瘤"

        # 运行完整的三阶段流程
        final_result = processor.process_guide(
            guide_name=guide_name,
            target_disease=target_disease,
            max_text_chars=15000  # 使用15000字符，充分利用128k模型
        )

        # 保存最终结果到新的result目录
        output_path = processor.save_result(final_result, guide_name, target_disease)

        print("\n" + "="*70)
        print("处理完成！")
        print("="*70)

        # 显示结果摘要
        print("\n结果摘要:")
        print(f"  疾病名称: {final_result.get('疾病信息', {}).get('疾病名称', 'N/A')}")

        # 统计治疗措施数量
        total_treatments = 0
        for chapter in final_result.get("治疗章节", []):
            count = len(chapter.get("治疗措施", []))
            total_treatments += count
            print(f"  {chapter.get('章节名称', '未知章节')}: {count} 项治疗")
        print(f"  总计: {total_treatments} 项治疗")

        # 显示匹配统计
        if "匹配统计" in final_result:
            stats = final_result["匹配统计"]
            print("\n匹配统计:")
            print(f"  匹配方法: {stats.get('匹配方法', 'N/A')}")
            print(f"  总项目数: {stats.get('总项目数', 0)}")
            print(f"  成功匹配: {stats.get('成功匹配', 0)}")
            print(f"  匹配率: {stats.get('匹配率', '0%')}")
            print(f"  模糊标记: {stats.get('模糊标记数', 0)} 项需要人工复核")

    except FileNotFoundError as e:
        print(f"错误: {e}")
        print("请确保PDF解析已完成，且 pdf_result/甲状腺癌/text.txt 文件存在")
    except Exception as e:
        print(f"运行失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
