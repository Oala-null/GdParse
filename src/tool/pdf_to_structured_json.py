#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PDF解析工具
专注于PDF文本和表格的提取
"""

import sys
import os
import json
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from parsers.pdf_parser import PdfParser


@dataclass
class ParsedPdfContent:
    """PDF解析结果数据结构"""
    file_path: str
    file_name: str
    total_pages: int
    text_content: str
    tables: List[Dict]
    toc: List[Dict]  # 目录
    recommendations: List[Dict]  # 推荐意见
    metadata: Dict

    def to_dict(self) -> Dict:
        """转换为字典"""
        return asdict(self)

    def to_json(self, output_path: Optional[str] = None) -> str:
        """
        转换为JSON字符串

        :param output_path: 可选，保存到文件路径
        :return: JSON字符串
        """
        json_str = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

        if output_path:
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(json_str)
            print(f"结果已保存: {output_path}")

        return json_str

    def save_text(self, output_path: str):
        """保存纯文本到文件"""
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(self.text_content)
        print(f"文本已保存: {output_path}")

    def save_tables(self, output_path: str):
        """保存表格到JSON文件"""
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(self.tables, f, ensure_ascii=False, indent=2)
        print(f"表格已保存: {output_path}")


class PdfToStructuredJson:
    """
    PDF解析器
    专注于提取PDF的文本、表格、目录和推荐意见
    """

    def __init__(self, pdf_path: str):
        """
        初始化PDF解析器

        :param pdf_path: PDF文件路径
        """
        self.pdf_path = pdf_path
        self._check_dependencies()

    def _check_dependencies(self):
        """检查依赖是否安装"""
        if not PdfParser.is_available():
            raise ImportError(
                "pdfplumber未安装。请运行: pip install pdfplumber"
            )

        if not os.path.exists(self.pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {self.pdf_path}")

    def parse(self, max_pages: Optional[int] = None,
              extract_tables: bool = True,
              extract_toc: bool = True,
              extract_recommendations: bool = True) -> ParsedPdfContent:
        """
        解析PDF文件

        :param max_pages: 最大解析页数（None表示全部）
        :param extract_tables: 是否提取表格
        :param extract_toc: 是否提取目录
        :param extract_recommendations: 是否提取推荐意见
        :return: 解析结果
        """
        print("="*70)
        print("PDF解析工具")
        print("="*70)
        print(f"\n文件: {self.pdf_path}")

        # 1. 提取文本
        print("\n[1/4] 提取文本内容...")
        extract_result = PdfParser.extract_text(self.pdf_path, max_pages=max_pages)
        text_content = extract_result.text if hasattr(extract_result, 'text') else str(extract_result)

        # 2. 提取表格
        tables = []
        if extract_tables:
            print("\n[2/4] 提取表格...")
            tables = PdfParser.extract_tables(self.pdf_path, max_pages=max_pages)

        # 3. 提取目录
        toc = []
        if extract_toc:
            print("\n[3/4] 提取目录...")
            toc = PdfParser.extract_toc(self.pdf_path)

        # 4. 提取推荐意见
        recommendations = []
        if extract_recommendations:
            print("\n[4/4] 提取推荐意见...")
            recommendations = PdfParser.extract_recommendations(self.pdf_path)

        # 获取PDF信息
        pdf_info = PdfParser.analyze_pdf(self.pdf_path)

        # 构建结果
        result = ParsedPdfContent(
            file_path=self.pdf_path,
            file_name=os.path.basename(self.pdf_path),
            total_pages=pdf_info.get('page_count', 0),
            text_content=text_content,
            tables=tables,
            toc=toc,
            recommendations=recommendations,
            metadata={
                'file_size': pdf_info.get('file_size', 0),
                'has_text': pdf_info.get('has_text', False),
                'extractable_pages': pdf_info.get('extractable_pages', 0),
                'parse_time': self._get_timestamp()
            }
        )

        print("\n" + "="*70)
        print("解析完成!")
        print(f"  - 文本长度: {len(text_content)} 字符")
        print(f"  - 表格数量: {len(tables)} 个")
        print(f"  - 目录项: {len(toc)} 个")
        print(f"  - 推荐意见: {len(recommendations)} 条")
        print("="*70)

        return result

    def parse_text_only(self, max_pages: Optional[int] = None) -> str:
        """
        仅解析文本内容

        :param max_pages: 最大解析页数
        :return: 文本内容
        """
        result = PdfParser.extract_text(self.pdf_path, max_pages=max_pages)
        return result.text if hasattr(result, 'text') else str(result)

    def parse_tables_only(self, max_pages: Optional[int] = None) -> List[Dict]:
        """
        仅解析表格

        :param max_pages: 最大解析页数
        :return: 表格列表
        """
        return PdfParser.extract_tables(self.pdf_path, max_pages=max_pages)

    def get_page(self, page_number: int) -> str:
        """
        获取指定页的内容

        :param page_number: 页码（从1开始）
        :return: 页面文本
        """
        return PdfParser.extract_page(self.pdf_path, page_number)

    def get_chapter(self, chapter_title: str) -> str:
        """
        获取指定章节的内容

        :param chapter_title: 章节标题
        :return: 章节文本
        """
        return PdfParser.extract_chapter(self.pdf_path, chapter_title)

    def analyze(self) -> Dict:
        """
        分析PDF文件

        :return: 分析报告
        """
        return PdfParser.analyze_pdf(self.pdf_path)

    @staticmethod
    def _get_timestamp() -> str:
        """获取当前时间戳"""
        from datetime import datetime
        return datetime.now().isoformat()


class PdfGuideParser:
    """
    指南PDF解析便捷类
    提供一键解析和保存功能
    """

    DEFAULT_OUTPUT_DIR = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pdf_result"
    )

    @staticmethod
    def parse_and_save(pdf_path: str,
                       output_dir: Optional[str] = None,
                       max_pages: Optional[int] = None,
                       guide_name: Optional[str] = None) -> Dict[str, str]:
        """
        解析PDF指南并保存结果

        :param pdf_path: PDF文件路径
        :param output_dir: 输出目录（默认: src/pdf_result）
        :param max_pages: 最大解析页数（None表示全部）
        :param guide_name: 指南名称（默认从文件名提取）
        :return: 保存的文件路径字典
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {pdf_path}")

        # 使用默认输出目录
        if output_dir is None:
            output_dir = PdfGuideParser.DEFAULT_OUTPUT_DIR

        # 指南名称：优先使用传入的 guide_name，否则从文件名提取
        if guide_name is None:
            guide_name = Path(pdf_path).stem

        # 创建指南专属子目录: pdf_result/指南名称/
        guide_output_dir = os.path.join(output_dir, guide_name)
        os.makedirs(guide_output_dir, exist_ok=True)

        print(f"\n开始解析指南: {guide_name}")
        print(f"输出目录: {guide_output_dir}")

        # 解析PDF
        parser = PdfToStructuredJson(pdf_path)
        result = parser.parse(
            max_pages=max_pages,
            extract_tables=True,
            extract_toc=True,
            extract_recommendations=True
        )

        # 保存结果
        saved_files = {}

        # 1. 保存完整JSON
        json_path = os.path.join(guide_output_dir, "parsed_full.json")
        result.to_json(json_path)
        saved_files['json'] = json_path

        # 2. 保存纯文本
        text_path = os.path.join(guide_output_dir, "text.txt")
        result.save_text(text_path)
        saved_files['text'] = text_path

        # 3. 保存表格（如果有）
        if result.tables:
            tables_path = os.path.join(guide_output_dir, "tables.json")
            result.save_tables(tables_path)
            saved_files['tables'] = tables_path

        # 4. 保存目录（如果有）
        if result.toc:
            toc_path = os.path.join(guide_output_dir, "toc.json")
            with open(toc_path, 'w', encoding='utf-8') as f:
                json.dump(result.toc, f, ensure_ascii=False, indent=2)
            saved_files['toc'] = toc_path
            print(f"目录已保存: {toc_path}")

        # 5. 保存推荐意见（如果有）
        if result.recommendations:
            rec_path = os.path.join(guide_output_dir, "recommendations.json")
            with open(rec_path, 'w', encoding='utf-8') as f:
                json.dump(result.recommendations, f, ensure_ascii=False, indent=2)
            saved_files['recommendations'] = rec_path
            print(f"推荐意见已保存: {rec_path}")

        print(f"\n指南解析完成，共生成 {len(saved_files)} 个文件")

        return saved_files


def main():
    """
    使用示例
    """
    _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    PDF_PATH = os.path.join(_src_dir, "pdf_file", "甲状腺癌.pdf")

    if os.path.exists(PDF_PATH):
        saved_files = PdfGuideParser.parse_and_save(PDF_PATH)
        print("\n生成的文件:")
        for file_type, file_path in saved_files.items():
            print(f"  - [{file_type}] {file_path}")
    else:
        print(f"PDF文件不存在: {PDF_PATH}")


if __name__ == "__main__":
    main()
