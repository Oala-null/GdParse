#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
术语展开模块 (Stage 1.5)
使用 Baichuan M3-Plus API 将指南治疗术语展开为具体的医保可收费项目名称

流水线位置:
  Stage 1 输出 → [Stage 1.5 M3-Plus 展开] → Stage 2 输入

每个治疗项独立调用一次 M3-Plus:
  输入: {治疗名称, 治疗类型, 指南上下文, 疾病名, 治疗阶段}
  输出: {展开项目: [{项目名称, 项目类别, 临床科室, 必要性, 展开理由}]}
"""

import json
import os
import re
import sys
import time
from typing import Dict, List, Optional
from dataclasses import dataclass, field

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@dataclass
class ExpandedItem:
    """展开后的单个项目"""
    项目名称: str = ""
    项目类别: str = ""        # 诊疗项目 / 药品
    临床科室: str = ""        # 耳鼻喉科 / 检验科 / 普外科 等
    必要性: str = ""          # 核心 / 常规 / 可选
    展开理由: str = ""
    路径类型覆盖: Optional[str] = None  # 措施级覆盖：手术操作 / 非手术操作 / 通用诊断 / None(继承章节)
    路径覆盖理由: str = ""               # 覆盖时的依据说明（覆盖为 None 时为空串）


@dataclass
class TermExpansionResult:
    """术语展开结果"""
    原始名称: str = ""
    治疗类型: str = ""
    展开项目: List[ExpandedItem] = field(default_factory=list)
    展开成功: bool = True
    错误信息: str = ""
    api_耗时ms: float = 0.0
    路径类型: str = ""  # 章节级路径类型：手术操作 / 非手术操作 / 通用诊断（继承自所在章节）


# Baichuan M3-Plus API 配置
BAICHUAN_CONFIG = {
    "api_key": "",  # 从文件加载
    "base_url": "https://api.baichuan-ai.com/v1/chat/completions",
    "model": "Baichuan-M3-Plus",
    "temperature": 0.05,
    "top_p": 0.7,
    "max_tokens": 2048,
    "stream": False,
}


def _load_baichuan_api_key() -> str:
    """加载 Baichuan API Key"""
    # 优先从环境变量
    key = os.environ.get("BAICHUAN_API_KEY", "")
    if key:
        return key

    # 从 Zadig 配置文件读取（第一行是 key）
    key_paths = [
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                     "..", "Zadig", "configs", "baichuanapi"),
        r"D:\26er\Zadig\configs\baichuanapi",
    ]
    for path in key_paths:
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                first_line = f.readline().strip()
                if first_line.startswith("sk-"):
                    return first_line

    raise ValueError("无法找到 Baichuan API Key，请设置环境变量 BAICHUAN_API_KEY 或确保 Zadig/configs/baichuanapi 文件存在")


class TermExpander:
    """
    术语展开器
    使用 Baichuan M3-Plus 将指南治疗术语展开为具体医保可收费项目
    """

    def __init__(self, api_key: str = None):
        """
        初始化术语展开器

        :param api_key: Baichuan API Key，不传则自动加载
        """
        self.api_key = api_key or _load_baichuan_api_key()
        self.config = BAICHUAN_CONFIG.copy()
        self.config["api_key"] = self.api_key

        # 加载提示词模板
        self.prompt_template = self._load_prompt_template()

        print(f"【初始化】术语展开器 (Baichuan M3-Plus) 已就绪")

    def _load_prompt_template(self) -> str:
        """加载 Stage 1.5 提示词模板"""
        template_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "skills",
            "stage1_5_term_expansion.txt"
        )

        if not os.path.exists(template_path):
            raise FileNotFoundError(f"提示词模板不存在: {template_path}")

        with open(template_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _build_prompt(self, treatment_name: str, treatment_type: str,
                      guide_reference: str = "", disease_name: str = "",
                      treatment_phase: str = "",
                      candidates: List[str] = None) -> str:
        """
        构建 M3-Plus 调用的完整提示词

        :param treatment_name: 治疗名称
        :param treatment_type: 治疗类型（诊疗项目/药品）
        :param guide_reference: 指南依据上下文
        :param disease_name: 疾病名称
        :param treatment_phase: 治疗阶段（术前/术中/术后/非手术）
        :param candidates: 候选项目名称列表（非空时注入 prompt 启用锚定模式）
        """
        prompt = self.prompt_template
        prompt = prompt.replace("{treatment_name}", treatment_name)
        prompt = prompt.replace("{treatment_type}", treatment_type)
        prompt = prompt.replace("{guide_reference}", guide_reference or "无")
        prompt = prompt.replace("{disease_name}", disease_name or "未指定")
        prompt = prompt.replace("{treatment_phase}", treatment_phase or "未指定")

        # 候选列表注入
        if candidates:
            candidate_block = "【候选项目列表】\n" + "\n".join(candidates)
            prompt = prompt.replace("{candidate_list}", candidate_block)
        else:
            prompt = prompt.replace("{candidate_list}", "")

        return prompt

    def _call_m3plus(self, prompt: str) -> str:
        """
        调用 Baichuan M3-Plus API（含 3 次指数退避重试）

        仅对超时和网络错误重试，HTTP 4xx 不重试。
        退避间隔: 1s, 2s, 4s

        :param prompt: 完整提示词
        :return: API 返回的文本内容
        """
        import urllib.request
        import urllib.error

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config['api_key']}"
        }

        payload = {
            "model": self.config["model"],
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": self.config["temperature"],
            "top_p": self.config["top_p"],
            "max_tokens": self.config["max_tokens"],
            "stream": self.config["stream"],
        }

        data = json.dumps(payload).encode("utf-8")

        max_retries = 3
        for attempt in range(1, max_retries + 1):
            req = urllib.request.Request(
                self.config["base_url"],
                data=data,
                headers=headers,
                method="POST"
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    result = json.loads(resp.read().decode("utf-8"))
                    return result["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as e:
                error_body = e.read().decode("utf-8") if e.fp else ""
                if 400 <= e.code < 500:
                    # HTTP 4xx 客户端错误不重试
                    raise RuntimeError(f"M3-Plus API 调用失败 (HTTP {e.code}): {error_body}")
                # 5xx 服务端错误可重试
                if attempt < max_retries:
                    wait = 2 ** (attempt - 1)  # 1s, 2s, 4s
                    print(f"    ⚠️ M3-Plus API 服务端错误 (HTTP {e.code})，{wait}s 后重试 ({attempt}/{max_retries})...")
                    time.sleep(wait)
                    continue
                raise RuntimeError(f"M3-Plus API 调用失败 (HTTP {e.code}, {max_retries}次重试后): {error_body}")
            except (TimeoutError, OSError, ConnectionError) as e:
                # 超时和网络错误可重试
                if attempt < max_retries:
                    wait = 2 ** (attempt - 1)  # 1s, 2s, 4s
                    print(f"    ⚠️ M3-Plus API 超时/网络错误，{wait}s 后重试 ({attempt}/{max_retries})...")
                    time.sleep(wait)
                    continue
                raise RuntimeError(f"M3-Plus API 调用失败 ({max_retries}次重试后仍超时): {e}")
            except Exception as e:
                raise RuntimeError(f"M3-Plus API 调用失败: {e}")

    def _parse_expansion_json(self, raw_text: str) -> List[Dict]:
        """
        解析 M3-Plus 返回的展开结果 JSON（容错处理）

        M3-Plus 不支持 response_format: json_object，
        所以需要从文本中提取 JSON 并处理非严格格式。

        :param raw_text: API 返回的原始文本
        :return: 展开项目列表
        """
        # 策略1: 直接解析整个文本
        try:
            parsed = json.loads(raw_text)
            if isinstance(parsed, dict) and "展开项目" in parsed:
                return parsed["展开项目"]
            if isinstance(parsed, list):
                return parsed
            return [parsed]
        except json.JSONDecodeError:
            pass

        # 策略2: 提取 ```json ... ``` 代码块
        code_block_pattern = r'```(?:json)?\s*([\s\S]*?)\s*```'
        matches = re.findall(code_block_pattern, raw_text)
        for match in matches:
            try:
                parsed = json.loads(match)
                if isinstance(parsed, dict) and "展开项目" in parsed:
                    return parsed["展开项目"]
                if isinstance(parsed, list):
                    return parsed
                return [parsed]
            except json.JSONDecodeError:
                continue

        # 策略3: 找到第一个 { 或 [ 到最后一个 } 或 ]
        # 优先找数组
        bracket_start = raw_text.find('[')
        bracket_end = raw_text.rfind(']')
        if bracket_start != -1 and bracket_end != -1 and bracket_end > bracket_start:
            try:
                parsed = json.loads(raw_text[bracket_start:bracket_end + 1])
                if isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                pass

        # 再找对象
        brace_start = raw_text.find('{')
        brace_end = raw_text.rfind('}')
        if brace_start != -1 and brace_end != -1 and brace_end > brace_start:
            try:
                parsed = json.loads(raw_text[brace_start:brace_end + 1])
                if isinstance(parsed, dict) and "展开项目" in parsed:
                    return parsed["展开项目"]
                return [parsed]
            except json.JSONDecodeError:
                pass

        # 策略4: 修复常见 JSON 问题后重试
        cleaned = raw_text
        # 移除行尾多余的逗号 (trailing commas)
        cleaned = re.sub(r',\s*([\]}])', r'\1', cleaned)
        # 将单引号替换为双引号
        cleaned = cleaned.replace("'", '"')

        for start_char, end_char in [('[', ']'), ('{', '}')]:
            s = cleaned.find(start_char)
            e = cleaned.rfind(end_char)
            if s != -1 and e != -1 and e > s:
                try:
                    parsed = json.loads(cleaned[s:e + 1])
                    if isinstance(parsed, dict) and "展开项目" in parsed:
                        return parsed["展开项目"]
                    if isinstance(parsed, list):
                        return parsed
                    return [parsed]
                except json.JSONDecodeError:
                    continue

        # 所有策略都失败
        raise ValueError(f"无法从 M3-Plus 返回中解析 JSON。原始输出:\n{raw_text[:500]}")

    def expand_term(self, treatment_name: str, treatment_type: str = "诊疗项目",
                    guide_reference: str = "", disease_name: str = "",
                    treatment_phase: str = "",
                    candidates: List[str] = None,
                    chapter_path_type: str = "",
                    path_type_override: Optional[str] = None,
                    path_override_reason: str = "") -> TermExpansionResult:
        """
        展开单个治疗术语

        :param treatment_name: 治疗名称（指南语义级）
        :param treatment_type: 治疗类型（诊疗项目/药品）
        :param guide_reference: 指南依据上下文
        :param disease_name: 疾病名称
        :param treatment_phase: 治疗阶段
        :param candidates: 候选项目名称列表（非空时启用锚定模式）
        :param chapter_path_type: 章节级路径类型（手术操作 / 非手术操作 / 通用诊断）
        :param path_type_override: 措施级路径覆盖（None 时继承章节）
        :param path_override_reason: 覆盖原因
        :return: TermExpansionResult
        """
        result = TermExpansionResult(
            原始名称=treatment_name,
            治疗类型=treatment_type,
            路径类型=chapter_path_type,
        )

        start_time = time.time()

        try:
            # 构建提示词
            prompt = self._build_prompt(
                treatment_name, treatment_type,
                guide_reference, disease_name, treatment_phase,
                candidates=candidates,
            )

            # 调用 M3-Plus
            raw_response = self._call_m3plus(prompt)

            # 解析 JSON
            items = self._parse_expansion_json(raw_response)

            # 转换为 ExpandedItem
            for item_dict in items:
                expanded = ExpandedItem(
                    项目名称=item_dict.get("项目名称", item_dict.get("name", "")),
                    项目类别=item_dict.get("项目类别", item_dict.get("category", treatment_type)),
                    临床科室=item_dict.get("临床科室", item_dict.get("department", "")),
                    必要性=item_dict.get("必要性", item_dict.get("necessity", "常规")),
                    展开理由=item_dict.get("展开理由", item_dict.get("reason", "")),
                    路径类型覆盖=path_type_override,
                    路径覆盖理由=path_override_reason or "",
                )
                if expanded.项目名称:  # 忽略空名称
                    result.展开项目.append(expanded)

            result.展开成功 = len(result.展开项目) > 0

            # 如果没有展开出任何项目，将原始名称作为唯一展开项
            if not result.展开项目:
                result.展开项目.append(ExpandedItem(
                    项目名称=treatment_name,
                    项目类别=treatment_type,
                    必要性="核心",
                    展开理由="M3-Plus 未返回有效展开项，保留原始术语",
                    路径类型覆盖=path_type_override,
                    路径覆盖理由=path_override_reason or "",
                ))

        except Exception as e:
            result.展开成功 = False
            result.错误信息 = str(e)
            # 失败时保留原始术语
            result.展开项目.append(ExpandedItem(
                项目名称=treatment_name,
                项目类别=treatment_type,
                必要性="核心",
                展开理由=f"展开失败({str(e)[:50]})，保留原始术语",
                路径类型覆盖=path_type_override,
                路径覆盖理由=path_override_reason or "",
            ))

        result.api_耗时ms = (time.time() - start_time) * 1000
        return result

    def expand_batch(self, treatment_items: List[Dict],
                     disease_name: str = "",
                     candidate_builder=None) -> List[TermExpansionResult]:
        """
        批量展开治疗术语

        :param treatment_items: 治疗项目列表，每个元素含:
            治疗名称, 治疗类型, 指南依据, 治疗目的, 适用条件, 治疗阶段(可选)
        :param disease_name: 疾病名称
        :param candidate_builder: CandidateBuilder 实例（非空时启用候选锚定）
        :return: 展开结果列表
        """
        results = []
        total = len(treatment_items)

        for i, item in enumerate(treatment_items, 1):
            name = item.get("治疗名称", "")
            ttype = item.get("治疗类型", "诊疗项目")
            guide_ref = item.get("指南依据", "")
            purpose = item.get("治疗目的", "")
            phase = item.get("治疗阶段", "")
            chapter_path_type = item.get("章节路径类型", "")
            path_type_override = item.get("路径类型覆盖", None)
            path_override_reason = item.get("路径覆盖理由", "")

            # 合并上下文
            context = guide_ref
            if purpose:
                context = f"{context} 治疗目的: {purpose}" if context else f"治疗目的: {purpose}"

            # 构建候选列表
            candidates = None
            if candidate_builder is not None:
                candidates = candidate_builder.build_candidates(disease_name, name, ttype)
                if candidates:
                    print(f"  [{i}/{total}] 展开: {name} ({ttype}) [候选{len(candidates)}条]", flush=True)
                else:
                    print(f"  [{i}/{total}] 展开: {name} ({ttype}) [无候选，自由生成]", flush=True)
            else:
                print(f"  [{i}/{total}] 展开: {name} ({ttype})", flush=True)

            result = self.expand_term(
                treatment_name=name,
                treatment_type=ttype,
                guide_reference=context,
                disease_name=disease_name,
                treatment_phase=phase,
                candidates=candidates,
                chapter_path_type=chapter_path_type,
                path_type_override=path_type_override,
                path_override_reason=path_override_reason,
            )

            expanded_names = [e.项目名称 for e in result.展开项目]
            if result.展开成功:
                print(f"    ✅ 展开为 {len(result.展开项目)} 项: {expanded_names}")
            else:
                print(f"    ⚠️ 展开失败: {result.错误信息}")

            results.append(result)

        return results

    @staticmethod
    def to_dict(result: TermExpansionResult) -> Dict:
        """将 TermExpansionResult 转换为字典"""
        return {
            "原始名称": result.原始名称,
            "治疗类型": result.治疗类型,
            "展开成功": result.展开成功,
            "错误信息": result.错误信息,
            "api_耗时ms": round(result.api_耗时ms, 1),
            "路径类型": result.路径类型,
            "展开项目": [
                {
                    "项目名称": item.项目名称,
                    "项目类别": item.项目类别,
                    "临床科室": item.临床科室,
                    "必要性": item.必要性,
                    "展开理由": item.展开理由,
                    "路径类型覆盖": item.路径类型覆盖,
                    "路径覆盖理由": item.路径覆盖理由,
                }
                for item in result.展开项目
            ]
        }
