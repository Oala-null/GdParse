#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
指南处理器命令行入口 - 完整流程：PDF/TXT → 解析 → 匹配 → 输出

完整流程: 输入文件 → 文本提取 → 语义解析 → 医保匹配 → 结果输出

用法:
    # 方式1: 输入PDF文件（自动提取文本）
    python run_guide_processor.py --pdf "原发性骨质疏松症诊疗指南.pdf" --disease 骨质疏松症

    # 方式2: 输入已解析的TXT文件
    python run_guide_processor.py --txt "原发性骨质疏松症诊疗指南.txt" --disease 骨质疏松症

    # 方式3: 输入指南名称（从已有文本加载）
    python run_guide_processor.py --guide 甲状腺癌 --disease 甲状腺恶性肿瘤
"""

import argparse
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tool.guide_processor import GuideProcessor
from tool.pdf_to_structured_json import PdfToStructuredJson


# 默认搜索路径（基于 src/ 目录的相对路径）
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PDF_DIR = os.path.join(_SRC_DIR, 'pdf_file')
DEFAULT_TXT_DIR = os.path.join(_SRC_DIR, 'txt_file')
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, 'data')


def extract_text_from_pdf(pdf_path: str) -> str:
    """从PDF提取文本"""
    print(f"📄 正在提取PDF文本: {pdf_path}")

    # 按优先级搜索文件
    search_dirs = [
        os.path.dirname(os.path.abspath(__file__)),  # 当前目录
        DEFAULT_PDF_DIR,  # pdf_file目录
        DEFAULT_DATA_DIR,  # data目录
    ]

    if not os.path.exists(pdf_path):
        for search_dir in search_dirs:
            alt_path = os.path.join(search_dir, pdf_path)
            if os.path.exists(alt_path):
                pdf_path = alt_path
                break
        else:
            raise FileNotFoundError(f"PDF文件不存在: {pdf_path}（已搜索: {search_dirs}）")

    parser = PdfToStructuredJson(pdf_path)
    result = parser.parse(max_pages=None, extract_tables=True, extract_toc=True, extract_recommendations=True)

    print(f"   ✓ 共 {result.total_pages} 页，{len(result.text_content)} 字符")
    return result.text_content


def load_text_file(txt_path: str) -> str:
    """加载TXT文本文件"""
    print(f"📄 正在加载文本文件: {txt_path}")

    # 按优先级搜索文件
    search_dirs = [
        os.path.dirname(os.path.abspath(__file__)),  # 当前目录
        DEFAULT_TXT_DIR,  # txt_file目录
        DEFAULT_DATA_DIR,  # data目录
    ]

    if not os.path.exists(txt_path):
        for search_dir in search_dirs:
            alt_path = os.path.join(search_dir, txt_path)
            if os.path.exists(alt_path):
                txt_path = alt_path
                break
        else:
            raise FileNotFoundError(f"文本文件不存在: {txt_path}（已搜索: {search_dirs}）")

    with open(txt_path, 'r', encoding='utf-8') as f:
        text = f.read()

    print(f"   ✓ 已加载 {len(text)} 字符")
    return text


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description='指南处理器 - 从诊疗指南中提取治疗项目并匹配医保编码',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  python run_guide_processor.py --pdf "指南.pdf" --disease 疾病名称
  python run_guide_processor.py --txt "指南.txt" --disease 疾病名称
  python run_guide_processor.py --guide 指南名称 --disease 疾病名称
        '''
    )

    # 输入方式（三选一）
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument('--pdf', '-p', type=str, help='PDF文件路径')
    input_group.add_argument('--txt', '-t', type=str, help='TXT文本文件路径')
    input_group.add_argument('--guide', '-g', type=str, help='指南名称')

    # 其他参数
    parser.add_argument('--disease', '-d', type=str, default=None, help='目标疾病名称')
    parser.add_argument('--max-chars', '-m', type=int, default=12000, help='AI处理最大字符数')
    parser.add_argument('--output-dir', '-o', type=str, default=os.path.join(_SRC_DIR, 'result'), help='输出目录')

    args = parser.parse_args()

    # 根据输入方式获取文本和名称
    if args.pdf:
        guide_name = os.path.splitext(os.path.basename(args.pdf))[0]
        disease_name = args.disease or guide_name.replace("诊疗指南", "").replace("2022", "").replace("2023", "").replace("2024", "").strip("（）()")
        guide_text = extract_text_from_pdf(args.pdf)
        mode = "PDF"
    elif args.txt:
        guide_name = os.path.splitext(os.path.basename(args.txt))[0]
        disease_name = args.disease or guide_name.replace("诊疗指南", "").replace("2022", "").replace("2023", "").replace("2024", "").strip("（）()")
        guide_text = load_text_file(args.txt)
        mode = "TXT"
    else:
        guide_name = args.guide
        disease_name = args.disease or args.guide
        guide_text = None
        mode = "指南名称"

    print(f"\n{'='*70}")
    print(f"指南处理器启动 [{mode}模式]")
    print(f"{'='*70}")
    print(f"指南名称: {guide_name}")
    print(f"目标疾病: {disease_name}")
    print(f"{'='*70}\n")

    try:
        processor = GuideProcessor(output_dir=args.output_dir)
        result = processor.process_guide(
            guide_name=guide_name,
            target_disease=disease_name,
            max_text_chars=args.max_chars,
            guide_text=guide_text
        )

        output_path = processor.save_result(result, guide_name, disease_name)

        print(f"\n{'='*70}")
        print("✅ 处理完成！")
        print(f"结果文件: {output_path}")

        if "匹配统计" in result:
            stats = result["匹配统计"]
            print(f"\n📊 匹配统计: {stats.get('成功匹配', 'N/A')}/{stats.get('总项目数', 'N/A')} ({stats.get('匹配率', 'N/A')})")

        return 0

    except Exception as e:
        print(f"\n❌ 处理失败: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())


