#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
GROBID Fulltext XML → 指南结构化 JSON
"""

import xml.etree.ElementTree as ET
import json
from pathlib import Path

# =========================
# 配置区
# =========================
XML_PATH = r"G:\lujing\src\parsers\result.xml"
OUTPUT_JSON = "guide_structured.json"

NS = {
    "tei": "http://www.tei-c.org/ns/1.0"
}


# =========================
# 工具函数
# =========================
def clean_text(text: str) -> str:
    """清理多余空白"""
    if not text:
        return ""
    return " ".join(text.split())


def get_all_text(elem) -> str:
    """递归获取节点内全部文本"""
    texts = []
    if elem.text:
        texts.append(elem.text)
    for child in elem:
        texts.append(get_all_text(child))
        if child.tail:
            texts.append(child.tail)
    return clean_text(" ".join(texts))


# =========================
# 表格解析
# =========================
def parse_table(table_elem):
    rows = []
    for row in table_elem.findall(".//tei:row", NS):
        cells = []
        for cell in row.findall(".//tei:cell", NS):
            cells.append(get_all_text(cell))
        rows.append(cells)
    return rows


# =========================
# 段落解析
# =========================
def parse_paragraphs(div_elem):
    paragraphs = []

    for p in div_elem.findall(".//tei:p", NS):
        text = get_all_text(p)
        if text:
            paragraphs.append(text)

    return paragraphs


# =========================
# 章节解析（递归）
# =========================
def parse_div(div_elem, level=1):
    section = {
        "level": level,
        "title": "",
        "paragraphs": [],
        "tables": [],
        "subsections": []
    }

    # 标题
    head = div_elem.find("tei:head", NS)
    if head is not None:
        section["title"] = get_all_text(head)

    # 段落
    section["paragraphs"] = parse_paragraphs(div_elem)

    # 表格
    for table in div_elem.findall(".//tei:table", NS):
        section["tables"].append(parse_table(table))

    # 子章节
    for sub_div in div_elem.findall("tei:div", NS):
        section["subsections"].append(parse_div(sub_div, level + 1))

    return section


# =========================
# 主流程
# =========================
def main():
    xml_path = Path(XML_PATH)
    if not xml_path.exists():
        raise FileNotFoundError(f"XML 文件不存在: {xml_path}")

    tree = ET.parse(xml_path)
    root = tree.getroot()

    print("Root:", root.tag)

    body = root.find(".//tei:text/tei:body", NS)
    if body is None:
        raise RuntimeError("❌ XML 中未找到 body")

    print("Body exists:", body is not None)

    top_divs = body.findall("tei:div", NS)
    print("Top div count:", len(top_divs))

    guide = {
        "source": "GROBID",
        "structure": []
    }

    for div in top_divs:
        guide["structure"].append(parse_div(div))

    # 输出 JSON
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(guide, f, ensure_ascii=False, indent=2)

    print(f"✅ 指南结构化解析完成: {OUTPUT_JSON}")


if __name__ == "__main__":
    main()
