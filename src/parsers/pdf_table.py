# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-

# import pdfplumber
# import os
# import json
# import sys


# class PdfTable:

#     @staticmethod
#     def process_pdf_guide(pdf_path, output_dir=None, ignore_bottom=50):
#         """
#         解析 PDF 文件（文本 + 表格），可忽略页面底部区域去掉页码
#         :param pdf_path: PDF 文件路径
#         :param output_dir: 保存结果的目录
#         :param ignore_bottom: 忽略页面底部多少像素（用于去掉页码）
#         """
#         if not os.path.exists(pdf_path):
#             raise FileNotFoundError(f"PDF 文件不存在: {pdf_path}")

#         print("\n" + "=" * 70)
#         print("步骤1/3: 解析PDF文件（文本 + 表格）...")
#         print("=" * 70)

#         pdf_text = ""
#         pdf_tables = []

#         with pdfplumber.open(pdf_path) as pdf:
#             for page_idx, page in enumerate(pdf.pages, start=1):

#                 # ===== 去掉底部 ignore_bottom 像素区域 =====
#                 cropped_page = page.crop((0, 0, page.width, page.height - ignore_bottom))
                
#                 # 保留原始空格
#                 text = cropped_page.extract_text(layout=True)
#                 if text:
#                     pdf_text += text + "\n"

#                 tables = page.extract_tables()
#                 for table_idx, table in enumerate(tables):
#                     if not table:
#                         continue

#                     pdf_tables.append({
#                         "page": page_idx,
#                         "table_index": table_idx,
#                         "rows": table
#                     })

#         if not pdf_text.strip():
#             print("PDF文本解析失败")
#             return None

#         print(f"PDF文本解析成功，共提取 {len(pdf_text)} 字符")
#         print(f"PDF表格解析完成，共提取 {len(pdf_tables)} 个表格")

#         # ===== 统一内容结构 =====
#         pdf_content = {
#             "text": pdf_text,
#             "tables": pdf_tables
#         }

#         # ===== 保存调试文件 =====
#         output_base = output_dir or "result"
#         os.makedirs(output_base, exist_ok=True)

#         raw_text_path = os.path.join(output_base, "raw_guide_text.txt")
#         with open(raw_text_path, "w", encoding="utf-8") as f:
#             f.write(pdf_text)
#         print(f"[FILE] 原始文本已保存: {raw_text_path}")

#         raw_table_path = os.path.join(output_base, "raw_tables.json")
#         with open(raw_table_path, "w", encoding="utf-8") as f:
#             json.dump(pdf_tables, f, ensure_ascii=False, indent=2)
#         print(f"[FILE] 原始表格已保存: {raw_table_path}")

#         return pdf_content


# def main():

#     PDF_PATH = r"G:\独立疾病信息系统\src\pdf_file\脑血管病防治指南.pdf"

#     try:
#         result = PdfTable.process_pdf_guide(
#             PDF_PATH,
#             "result/pdf_guidelines",
#             ignore_bottom=50  # 可以根据实际页码高度调整
#         )
#     except FileNotFoundError as e:
#         print(f"[ERROR] {e}")
#         sys.exit(1)

#     if result:
#         print("\n成功提取结构化数据！")
#     else:
#         print("\n处理失败")
#         sys.exit(1)


# if __name__ == "__main__":
#     main()



#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pdfplumber
import os
import json
import sys
import re


class PdfTable:

    @staticmethod
    def process_pdf_guide(pdf_path, output_dir=None, ignore_bottom=50):
        """
        解析 PDF 文件（文本 + 表格）
        - 忽略页面底部 ignore_bottom 像素去掉页码
        - 清理空行和多余空格
        :param pdf_path: PDF 文件路径
        :param output_dir: 保存结果的目录
        :param ignore_bottom: 忽略页面底部多少像素（去掉页码）
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF 文件不存在: {pdf_path}")

        print("\n" + "=" * 70)
        print("步骤1/3: 解析PDF文件（文本 + 表格）...")
        print("=" * 70)

        pdf_text = ""
        pdf_tables = []

        with pdfplumber.open(pdf_path) as pdf:
            for page_idx, page in enumerate(pdf.pages, start=1):

                # ===== 去掉底部 ignore_bottom 像素区域 =====
                cropped_page = page.crop((0, 0, page.width, page.height - ignore_bottom))

                # ===== 提取文本 =====
                text = cropped_page.extract_text()  # 第一种方法
                if text:
                    pdf_text += text + "\n"

                # ===== 提取表格 =====
                tables = page.extract_tables()
                for table_idx, table in enumerate(tables):
                    if not table:
                        continue

                    pdf_tables.append({
                        "page": page_idx,
                        "table_index": table_idx,
                        "rows": table
                    })

        if not pdf_text.strip():
            print("PDF文本解析失败")
            return None

        print(f"PDF文本解析成功，共提取 {len(pdf_text)} 字符")
        print(f"PDF表格解析完成，共提取 {len(pdf_tables)} 个表格")

        # ===== 清理空行和多余空格 =====
        lines = pdf_text.splitlines()
        clean_lines = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            line = re.sub(r'\s+', ' ', line)  # 多空格替换成单空格
            clean_lines.append(line)

        clean_text = "\n".join(clean_lines)

        # ===== 保存调试文件 =====
        output_base = output_dir or "result"
        os.makedirs(output_base, exist_ok=True)

        # 原始文本
        raw_text_path = os.path.join(output_base, "raw_guide_text.txt")
        with open(raw_text_path, "w", encoding="utf-8") as f:
            f.write(pdf_text)
        print(f"[FILE] 原始文本已保存: {raw_text_path}")

        # 清理后文本
        clean_text_path = os.path.join(output_base, "clean_guide_text.txt")
        with open(clean_text_path, "w", encoding="utf-8") as f:
            f.write(clean_text)
        print(f"[FILE] 清理后文本已保存: {clean_text_path}")

        # 表格 JSON
        raw_table_path = os.path.join(output_base, "raw_tables.json")
        with open(raw_table_path, "w", encoding="utf-8") as f:
            json.dump(pdf_tables, f, ensure_ascii=False, indent=2)
        print(f"[FILE] 原始表格已保存: {raw_table_path}")

        # ===== 返回结构化内容 =====
        pdf_content = {
            "raw_text": pdf_text,
            "clean_text": clean_text,
            "tables": pdf_tables
        }

        return pdf_content


def main():

    PDF_PATH = r"G:\lujing\src\pdf_file\甲状腺癌.pdf"

    try:
        result = PdfTable.process_pdf_guide(
            PDF_PATH,
            "result/pdf_guidelines",
            ignore_bottom=50  # 可根据页脚页码位置调整
        )
    except FileNotFoundError as e:
        print(f"[ERROR] {e}")
        sys.exit(1)

    if result:
        print("\n成功提取结构化数据！")
    else:
        print("\n处理失败")
        sys.exit(1)


if __name__ == "__main__":
    main()
