#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
PDF指南结构化抽取工具
将PDF格式的医学临床指南解析并结构化提取为JSON格式
"""

import sys
import os
import json
from pathlib import Path
from datetime import datetime

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.parsers.pdf_parser import PdfParser
from src.config.kimi_config import KIMI_CONFIG

def create_json_structure_template():
    """创建JSON结构模板（空值版本）"""
    return {
  "疾病基础信息": {
    "疾病名称": "",
    "疾病分类": [],
    "疾病分型": [],
    "风险分型": [],
    "疾病分期": [],
    "疾病症状": [],
    "体征表现": [],
    "侵犯与转移情况": "",
    "常见并发症": []
  },

  "诊断依据与证据": {
    "确诊所需证据与方法": [],
    "实验室检查": [],
    "超声检查": [],
    "影像学检查": [],
    "病理学检查": [],
    "其他辅助检查": []
  },

  "治疗方案形成的前提条件": {
    "分期相关条件": [],
    "分型或风险分层条件": [],
    "患者状态或功能评估": [],
    "其他决策前提": []
  },

  "诊疗路径": [
    {
      "临床阶段": "",
      "阶段定义或适用说明": "",
      "诊断相关措施": [],
      "治疗策略描述": "",
      "治疗措施": {
        "药物治疗语义": [],
        "手术治疗语义": [],
        "放疗或其他治疗语义": []
      },
      "不推荐或避免事项": [],
      "阶段备注": ""
    }
  ],

  "治疗后管理": {
    "治疗后照护": [],
    "术后随访": [],
    "长期监测要求": []
  },

  "原文溯源": [
    {
      "对应内容摘要": "",
      "指南原文摘录": "",
      "章节或页码": ""
    }
  ]
}


def build_complete_prompt(prompt_template_path, guide_content):
    """
    构建完整的prompt

    :param prompt_template_path: prompt模板文件路径
    :param guide_content: PDF指南内容
    :return: 完整的prompt
    """
    try:
        with open(prompt_template_path, 'r', encoding='utf-8') as f:
            template = f.read()

        # 创建空值JSON结构
        json_structure = create_json_structure_template()
        json_structure_str = json.dumps(json_structure, ensure_ascii=False, indent=2)

        # 替换JSON结构占位符
        complete_prompt = template.replace(
            '<在此粘贴你的正式 JSON 结构（空值版本）>',
            json_structure_str
        )

        # 替换指南内容占位符（在<<<和>>>之间的文本）
        complete_prompt = complete_prompt.replace(
            '在此粘贴完整的指南正文文本',
            guide_content
        )

        return complete_prompt

    except Exception as e:
        print(f"构建prompt失败: {e}")
        return None

def call_llm_api(prompt, api_config):
    """
    调用LLM API获取结构化输出

    :param prompt: 完整的prompt
    :param api_config: API配置
    :return: AI响应内容
    """
    try:
        from openai import OpenAI
        import httpx

        # 配置HTTP客户端（处理SSL验证和代理）
        verify = api_config.get("verify", True)
        use_proxy = api_config.get("use_proxy", False)
        timeout = httpx.Timeout(api_config.get("timeout", 300))

        # 配置代理
        if use_proxy:
            # 从环境变量读取代理
            import os
            proxy = os.getenv("HTTP_PROXY") or os.getenv("HTTPS_PROXY")
            http_client = httpx.Client(
                verify=verify,
                timeout=timeout,
                proxy=proxy
            )
        else:
            # 禁用代理（直接连接）- 强制不使用任何代理
            http_client = httpx.Client(
                verify=verify,
                timeout=timeout,
                proxy=None,  # 显式设置无代理
                trust_env=False  # 禁用自动代理检测
            )

        client = OpenAI(
            api_key=api_config["api_key"],
            base_url=api_config["base_url"],
            http_client=http_client
        )

        print(f"正在调用AI API ({api_config['model']})...")
        print(f"Prompt长度: {len(prompt)} 字符")
        print(f"SSL验证: {'已启用' if verify else '已禁用（测试模式）'}")
        print(f"代理设置: {'使用系统代理' if use_proxy else '已禁用'}")

        response = client.chat.completions.create(
            model=api_config["model"],
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=api_config.get("temperature", 0.0),
            max_tokens=api_config.get("max_tokens", 4000)
        )

        content = response.choices[0].message.content
        print(f"[OK] API调用成功，返回内容长度: {len(content)} 字符")

        return content

    except Exception as e:
        print(f"[ERROR] API调用失败: {e}")
        import traceback
        traceback.print_exc()
        return None

def parse_json_response(response_content):
    """
    从AI响应中提取JSON

    :param response_content: AI响应的原始内容
    :return: 解析后的JSON对象
    """
    def repair_json_string(json_str):
        """
        修复JSON字符串中的引号问题（特别是中文引号和嵌套引号）
        """
        import re

        # 步骤1: 预处理 - 标准化换行符并去除注释
        json_str = re.sub(r'#.*$', '', json_str, flags=re.MULTILINE)

        # 步骤2: 替换所有中文引号为英文引号
        # 这包括全角左右引号和全角单引号
        json_str = json_str.replace('"', '"')  # 替换 左双引号
        json_str = json_str.replace('"', '"')  # 替换 右双引号
        json_str = json_str.replace('\'', '"')  # 替换 左单引号
        json_str = json_str.replace('\'', '"')  # 替换 右单引号

        # 步骤3: 修复字符串中的嵌套引号
        # 先处理已转义的引号，避免双重转义
        json_str = json_str.replace(r'\"', r'\uffff')  # 临时保存已转义的
        json_str = json_str.replace(r'\\"', r'\ufffe')  # 临时保存双重转义的

        # 步骤4: 逐个处理冒号后面的字符串值中的嵌套引号
        lines = json_str.split('\n')
        fixed_lines = []

        for line in lines:
            # 检查这行是否包含字符串值（在冒号后面）
            if ':' in line and '"' in line:
                # 分割冒号前后部分
                parts = line.split(':', 1)
                key_part = parts[0]
                value_part = parts[1] if len(parts) > 1 else ''

                # 统计value_part中的引号数量
                unescaped_quotes = re.findall(r'(?<!\\)"', value_part)
                if len(unescaped_quotes) > 2:
                    # 这个字符串值中有多个引号，需要转义内部的
                    # 提取所有未转义的引号位置
                    quote_positions = [m.start() for m in re.finditer(r'(?<!\\)"', value_part)]

                    if len(quote_positions) >= 2:
                        # 保留第一个和最后一个作为字符串边界
                        # 转义中间所有的引号
                        result_value = ''
                        last_pos = 0

                        for i, pos in enumerate(quote_positions):
                            if i == 0 or i == len(quote_positions) - 1:
                                # 第一个是字符串开始，最后一个是字符串结束
                                result_value += value_part[last_pos:pos+1]
                            else:
                                # 这些是内部的引号，需要转义
                                result_value += value_part[last_pos:pos] + r'\' '+ value_part[pos]
                            last_pos = pos + 1

                        if last_pos < len(value_part):
                            result_value += value_part[last_pos:]

                        value_part = result_value

                fixed_lines.append(key_part + ':' + value_part)
            else:
                fixed_lines.append(line)

        json_str = '\n'.join(fixed_lines)

        # 步骤5: 还原临时保存的已转义引号
        json_str = json_str.replace(r'\uffff', r'\"')
        json_str = json_str.replace(r'\ufffe', r'\\"')

        # 步骤6: 修复缺失的键引号（仅适用于键）
        json_str = re.sub(
            r'(^|[\n,][ \t]*)\n?([ \t]*)([^"\s\[\{][^:\n]*?)(:\s*)',
            r'\1\n\2"\3"\4',
            json_str,
            flags=re.MULTILINE
        )

        # 步骤7: 处理多余的逗号（在 } 或 ] 前的最后一个逗号）
        json_str = re.sub(r',\s*([}\]])', r'\1', json_str)

        # 步骤8: 移除非JSON内容（保留结构完整性）
        # 移除trailing commas（尾随逗号）
        json_str = re.sub(r',(\s*[}\]])', r'\1', json_str)

        return json_str

    json_str_to_parse = None

    try:
        # 尝试直接解析
        return json.loads(response_content)
    except:
        try:
            # 如果包含markdown代码块，提取其中的JSON
            import re
            json_match = re.search(r'```json\s*(.*?)\s*```', response_content, re.DOTALL)
            if not json_match:
                json_match = re.search(r'```\s*(.*?)\s*```', response_content, re.DOTALL)

            if json_match:
                json_str_to_parse = json_match.group(1)
            else:
                # 如果不是代码块格式，使用整个响应
                json_str_to_parse = response_content

            # 尝试解析提取的JSON
            try:
                return json.loads(json_str_to_parse)
            except:
                # 如果解析失败，尝试修复
                print("[INFO] JSON格式有误，尝试自动修复...")
                repaired_json = repair_json_string(json_str_to_parse)

                try:
                    return json.loads(repaired_json)
                except Exception as repair_error:
                    print(f"[ERROR] 修复后JSON解析失败: {repair_error}")
 
                    # 保存调试信息
                    import os
                    debug_dir = "result/pdf_guidelines"
                    os.makedirs(debug_dir, exist_ok=True)

                    # 保存原始响应
                    raw_file = os.path.join(debug_dir, "raw_response.txt")
                    with open(raw_file, 'w', encoding='utf-8') as f:
                        f.write(response_content)

                    # 保存提取的JSON
                    if json_str_to_parse:
                        extracted_file = os.path.join(debug_dir, "extracted_json.txt")
                        with open(extracted_file, 'w', encoding='utf-8') as f:
                            f.write(json_str_to_parse)

                    # 保存修复后的JSON
                    repaired_file = os.path.join(debug_dir, "repaired_json.txt")
                    with open(repaired_file, 'w', encoding='utf-8') as f:
                        f.write(repaired_json)

                    print(f"\n[DEBUG] 已保存调试文件:")
                    print(f"  - 原始响应: {raw_file}")
                    print(f"  - 提取的JSON: {extracted_file}")
                    print(f"  - 修复后的JSON: {repaired_file}")
                    print(f"\n[建议] 可以尝试运行: python json_repair_tool.py 进行手动修复")
                    return None

        except Exception as e:
            print(f"[ERROR] JSON处理失败: {e}")
            import traceback
            traceback.print_exc()
            return None

def save_result(result, output_path):
    """
    保存结果到文件

    :param result: 结果数据
    :param output_path: 输出路径
    """
    try:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        print(f"\n[SAVED] 结果已保存: {output_path}")
        print(f"[FILE] 文件大小: {os.path.getsize(output_path) / 1024:.1f} KB")

    except Exception as e:
        print(f"[ERROR] 保存结果失败: {e}")

def process_pdf_guide(pdf_path, prompt_path, api_config, output_dir=None):
    """
    主流程：处理PDF指南并提取结构化数据

    :param pdf_path: PDF文件路径
    :param prompt_path: Prompt模板路径
    :param api_config: API配置
    :param output_dir: 输出目录
    :return: 处理结果
    """
    print("="*70)
    print("PDF指南结构化抽取工具")
    print("="*70)
    print(f"\nPDF文件: {pdf_path}")
    print(f"Prompt模板: {prompt_path}")
    print(f"AI模型: {api_config['model']}")

    # 步骤1: 解析PDF
    print("\n" + "="*70)
    print("步骤1/3: 解析PDF文件...")
    print("="*70)

    _extract_result = PdfParser.extract_text(pdf_path, max_pages=None)
    pdf_content = _extract_result.text if hasattr(_extract_result, 'text') else str(_extract_result)

    if not pdf_content:
        print("PDF解析失败")
        return None

    print(f"PDF解析成功，共提取 {len(pdf_content)} 字符")

    # 保存原始文本（调试用）
    raw_text_path = os.path.join(output_dir or "result", "raw_guide_text.txt")
    os.makedirs(os.path.dirname(raw_text_path), exist_ok=True)
    with open(raw_text_path, 'w', encoding='utf-8') as f:
        f.write(pdf_content)
    print(f"[FILE] 原始文本已保存: {raw_text_path}")
    # =========================

    
# 步骤1: 解析PDF（文本 + 表格）
# =========================
#     print("\n" + "="*70)
#     print("步骤1/3: 解析PDF文件（文本 + 表格）...")
#     print("="*70)

#     pdf_text = PdfParser.extract_text(pdf_path, max_pages=None)
#     pdf_tables = PdfParser.extract_tables(pdf_path, max_pages=None)

#     if not pdf_text:
#         print("PDF文本解析失败")
#         return None

#     print(f"PDF文本解析成功，共提取 {len(pdf_text)} 字符")
#     print(f"PDF表格解析完成，共提取 {len(pdf_tables)} 个表格")

# # ===== 统一内容结构 =====
#     pdf_content = {
#         "text": pdf_text,
#         "tables": pdf_tables
#     }

#     # ===== 保存调试文件 =====
#     output_base = output_dir or "result"
#     os.makedirs(output_base, exist_ok=True)

#     raw_text_path = os.path.join(output_base, "raw_guide_text.txt")
#     with open(raw_text_path, 'w', encoding='utf-8') as f:
#         f.write(pdf_text)
#     print(f"[FILE] 原始文本已保存: {raw_text_path}")

#     raw_table_path = os.path.join(output_base, "raw_tables.json")
#     with open(raw_table_path, "w", encoding="utf-8") as f:
#         json.dump(pdf_tables, f, ensure_ascii=False, indent=2)
#     print(f"[FILE] 原始表格已保存: {raw_table_path}")


    

    # 步骤2: 构建Prompt
    print("\n" + "="*70)
    print("步骤2/3: 构建Prompt...")
    print("="*70)

    complete_prompt = build_complete_prompt(prompt_path, pdf_content)

    if not complete_prompt:
        print("[ERROR] Prompt构建失败")
        return None

    print(f"[OK] Prompt构建成功，长度: {len(complete_prompt)} 字符")

    # 保存prompt（调试用）
    prompt_path_debug = os.path.join(output_dir or "result", "complete_prompt.txt")
    with open(prompt_path_debug, 'w', encoding='utf-8') as f:
        f.write(complete_prompt)
    print(f"Prompt已保存: {prompt_path_debug}")

    # 步骤3: 调用AI API
    print("\n" + "="*70)
    print("步骤3/3: 调用AI API获取结构化数据...")
    print("="*70)

    response = call_llm_api(complete_prompt, api_config)

    if not response:
        print("AI API调用失败")
        return None

    # 解析响应
    structured_data = parse_json_response(response)

    if not structured_data:
        print("无法解析结构化数据")
        # 保存原始响应以便调试
        raw_response_path = os.path.join(output_dir or "result", "raw_response.txt")
        with open(raw_response_path, 'w', encoding='utf-8') as f:
            f.write(response)
        print(f"原始响应已保存: {raw_response_path}")
        return None

    # 添加元数据
    structured_data["_meta"] = {
        "source_pdf": pdf_path,
        "extracted_at": datetime.now().isoformat(),
        "model": api_config["model"],
        "pdf_char_count": len(pdf_content)
    }

    # 保存结果
    if not output_dir:
        output_dir = "result"

    disease_name = Path(pdf_path).stem
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(output_dir, f"{disease_name}_结构化指南_{timestamp}.json")

    save_result(structured_data, output_path)

    print("\n" + "="*70)
    print("处理完成！")
    print("="*70)
    print(f"结构化数据概览:")
    print(f"  - 指南名称: {structured_data.get('指南基本信息', {}).get('指南名称', 'N/A')}")
    print(f"  - 发布机构: {structured_data.get('指南基本信息', {}).get('发布机构', 'N/A')}")
    print(f"  - 推荐意见数: {len(structured_data.get('推荐意见', []))}")
    print(f"  - 临床问题数: {len(structured_data.get('临床问题', []))}")

    return structured_data

def main():
    """
    主函数
    """
    # 配置参数
    PDF_PATH = "src/pdf_file/急性胆道系统感染的诊断和治疗指南（2021版）.pdf"
    PROMPT_PATH = "docs/指南prompt.txt"

    # 选择API配置（可以使用Kimi、DeepSeek等）
    API_CONFIG = KIMI_CONFIG  # 或 DEEPSEEK_CONFIG
    OUTPUT_DIR = "result/pdf_guidelines"

    # 检查PDF文件
    if not os.path.exists(PDF_PATH):
        print(f"[ERROR] PDF文件不存在: {PDF_PATH}")
        return

    if not os.path.exists(PROMPT_PATH):
        print(f"[ERROR] Prompt模板不存在: {PROMPT_PATH}")
        return

    # 检查pdfplumber
    if not PdfParser.is_available():
        print("[WARNING]  pdfplumber未安装，请先安装:")
        print("     pip install pdfplumber")
        return

    # 执行处理
    result = process_pdf_guide(PDF_PATH, PROMPT_PATH, API_CONFIG, OUTPUT_DIR)

    if result:
        print(f"\n成功提取结构化数据！")
    else:
        print(f"\n处理失败")
        sys.exit(1)

if __name__ == "__main__":
    main()
