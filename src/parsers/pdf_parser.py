import os
import re
from typing import Callable, Dict, List, Optional
from pathlib import Path
from dataclasses import dataclass

# ===== OCR 懒加载单例 =====
_ocr_engine = None

# 模块级 progress_callback（供 pipeline.py 注入回调，extract_text 调用后自动清除）
_progress_callback: Optional[Callable] = None

# 最近一次提取的统计信息（供上层在 parse_and_save 后获取）
_last_extract_stats: Optional[dict] = None


def _get_ocr_engine():
    """首次调用时初始化 PaddleOCR(use_gpu=False, lang='ch')，后续返回缓存实例"""
    global _ocr_engine
    if _ocr_engine is None:
        print("正在初始化 OCR 引擎（PaddleOCR, CPU模式）...")
        from paddleocr import PaddleOCR
        _ocr_engine = PaddleOCR(use_gpu=False, lang='ch', show_log=False)
        print("OCR 引擎初始化完成")
    return _ocr_engine


def _page_has_large_image(fitz_page) -> bool:
    """
    使用 PyMuPDF 的 get_images() + 图片尺寸检测判定是否为扫描页。
    当图片宽或高 > 页面 50% 时判定为扫描页。
    """
    images = fitz_page.get_images(full=True)
    if not images:
        return False

    page_width = fitz_page.rect.width
    page_height = fitz_page.rect.height

    for img_info in images:
        xref = img_info[0]
        try:
            import fitz
            base_image = fitz.Pixmap(fitz_page.parent, xref)
            img_width = base_image.width
            img_height = base_image.height
            base_image = None  # 释放内存
            if img_width > page_width * 0.5 or img_height > page_height * 0.5:
                return True
        except Exception:
            # 无法读取图片信息时，仅根据有图片这一事实判定
            # 保守策略：有图片但无法检测尺寸时不判定为扫描页
            continue

    return False


def _ocr_page(fitz_page, ocr_engine) -> str:
    """
    PyMuPDF 渲染页面为 300dpi pixmap → 转 numpy → PaddleOCR 识别 → 返回文本
    """
    import numpy as np

    # 渲染为 300dpi 图片
    mat = __import__('fitz').Matrix(300 / 72, 300 / 72)
    pixmap = fitz_page.get_pixmap(matrix=mat)
    # 转换为 numpy 数组 (RGB)
    img_data = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, pixmap.n
    )
    # 如果是 RGBA，转为 RGB
    if pixmap.n == 4:
        img_data = img_data[:, :, :3]

    # PaddleOCR 识别
    result = ocr_engine.ocr(img_data, cls=True)
    if not result or not result[0]:
        return ""

    # 提取文本行
    lines = []
    for line in result[0]:
        text = line[1][0]  # (坐标, (文本, 置信度))
        lines.append(text)

    return "\n".join(lines)


@dataclass
class ExtractResult:
    """PDF 文本提取结果（含统计信息）"""
    text: str
    stats: dict  # {"total_pages": N, "text_pages": N, "ocr_pages": N, "blank_pages": N}

    def __str__(self) -> str:
        return self.text


class PdfParser:
    """
    PDF解析器
    使用pdfplumber提取PDF文本内容
    """

    @staticmethod
    def is_available():
        """
        检查pdfplumber是否可用
        """
        try:
            import pdfplumber
            return True
        except ImportError:
            return False

    @staticmethod
    def extract_text(
        pdf_path: str,
        max_pages: int = None,
        progress_callback: Optional[Callable] = None,
    ) -> "ExtractResult":
        """
        从PDF文件中提取文本（支持扫描页 OCR 降级）

        逐页三级判定：
        1. pdfplumber 提取 ≥ 50 字符 → 文本页
        2. < 50 字符且含大图片 → OCR 扫描页
        3. < 50 字符且无大图片 → 空白/分隔页，跳过

        :param pdf_path: PDF文件路径
        :param max_pages: 最大页数限制（可选）
        :param progress_callback: OCR 进度回调 callback(current_page, total_pages, message)
        :return: ExtractResult（含文本和统计）
        """
        global _progress_callback, _last_extract_stats

        # 如果没传参数但模块级回调有值，使用模块级回调
        if progress_callback is None and _progress_callback is not None:
            progress_callback = _progress_callback

        empty_result = ExtractResult(text="", stats={
            "total_pages": 0, "text_pages": 0, "ocr_pages": 0, "blank_pages": 0,
        })

        if not os.path.exists(pdf_path):
            print(f"PDF文件不存在: {pdf_path}")
            return empty_result

        if not PdfParser.is_available():
            print("错误: pdfplumber未安装。请运行: pip install pdfplumber")
            return empty_result

        try:
            import pdfplumber
            import fitz as pymupdf

            text_parts: list[str] = []
            stats = {"total_pages": 0, "text_pages": 0, "ocr_pages": 0, "blank_pages": 0}

            plumber_pdf = pdfplumber.open(pdf_path)
            fitz_doc = pymupdf.open(pdf_path)

            try:
                total_pages = len(plumber_pdf.pages)
                pages_to_process = min(total_pages, max_pages) if max_pages else total_pages
                stats["total_pages"] = pages_to_process

                print(f"正在解析PDF（共 {total_pages} 页，处理 {pages_to_process} 页）...")

                for page_num in range(pages_to_process):
                    try:
                        # Step 1: pdfplumber 提取
                        plumber_page = plumber_pdf.pages[page_num]
                        page_text = plumber_page.extract_text() or ""

                        if len(page_text) >= 50:
                            # 文本页
                            text_parts.append(page_text)
                            stats["text_pages"] += 1

                            if (page_num + 1) % 10 == 0:
                                print(f"  已处理 {page_num + 1}/{pages_to_process} 页")
                        else:
                            # Step 2: 检测是否有大图片（扫描页）
                            fitz_page = fitz_doc[page_num]
                            if _page_has_large_image(fitz_page):
                                # 扫描页 → OCR
                                msg = f"OCR识别中 (第{page_num + 1}/{pages_to_process}页)..."
                                print(f"  {msg}")
                                if progress_callback:
                                    progress_callback(page_num + 1, pages_to_process, msg)

                                ocr_engine = _get_ocr_engine()
                                ocr_text = _ocr_page(fitz_page, ocr_engine)
                                if ocr_text:
                                    text_parts.append(ocr_text)
                                stats["ocr_pages"] += 1
                            else:
                                # 空白/分隔页
                                stats["blank_pages"] += 1

                    except Exception as e:
                        print(f"  解析第 {page_num + 1} 页失败: {e}")
                        continue

            finally:
                plumber_pdf.close()
                fitz_doc.close()

            full_text = "\n\n".join(text_parts)
            print(
                f"PDF解析完成，共提取 {len(full_text)} 个字符 "
                f"({stats['text_pages']}页文本 + {stats['ocr_pages']}页OCR + "
                f"{stats['blank_pages']}页空白)"
            )

            result = ExtractResult(text=full_text, stats=stats)
            _last_extract_stats = stats
            return result

        except Exception as e:
            print(f"PDF解析失败: {e}")
            return empty_result

    @staticmethod
    def extract_page(pdf_path: str, page_number: int) -> str:
        """
        提取PDF的指定页

        :param pdf_path: PDF文件路径
        :param page_number: 页码（从1开始）
        :return: 该页文本
        """
        if not os.path.exists(pdf_path):
            return ""

        if not PdfParser.is_available():
            print("错误: pdfplumber未安装。请运行: pip install pdfplumber")
            return ""

        try:
            import pdfplumber

            with pdfplumber.open(pdf_path) as pdf:
                if page_number > len(pdf.pages):
                    print(f"页码超出范围: {page_number}/{len(pdf.pages)}")
                    return ""

                page = pdf.pages[page_number - 1]
                return page.extract_text() or ""

        except Exception as e:
            print(f"提取PDF第 {page_number} 页失败: {e}")
            return ""

    @staticmethod
    def extract_toc(pdf_path: str) -> List[Dict]:
        """
        提取PDF目录（目录页）

        :param pdf_path: PDF文件路径
        :return: 目录项列表
        """
        if not os.path.exists(pdf_path):
            return []

        if not PdfParser.is_available():
            print("错误: pdfplumber未安装。请运行: pip install pdfplumber")
            return []

        try:
            import pdfplumber
            toc = []

            with pdfplumber.open(pdf_path) as pdf:
                # 通常目录在前10页
                for page_num in range(min(10, len(pdf.pages))):
                    try:
                        page = pdf.pages[page_num]
                        text = page.extract_text()

                        if not text:
                            continue

                        # 寻找目录特征
                        toc_keywords = ['目录', 'Contents', 'CONTENTS', '目录页',
                                      'Table of Contents', '目次']

                        is_toc_page = any(keyword in text[:1000] for keyword in toc_keywords)

                        if not is_toc_page:
                            continue

                        # 提取目录行（匹配序号、标题和页码的模式）
                        lines = text.split('\n')
                        for line in lines:
                            line = line.strip()

                            # 匹配模式：数字. 标题 ............ 页码
                            # 或：第一章 标题 ............ 页码
                            toc_pattern = r'([\d一二三四五六七八九十]+[\.\s])(.+?)(\.+\s*\d+)'

                            match = re.search(toc_pattern, line)
                            if match and len(line) > 5:
                                chapter_num = match.group(1).strip()
                                chapter_title = match.group(2).strip()
                                page_num = re.search(r'\d+', match.group(3))

                                if chapter_title and page_num:
                                    toc.append({
                                        'chapter_num': chapter_num,
                                        'title': chapter_title,
                                        'page': int(page_num.group()),
                                        'page_in_pdf': page_num
                                    })

                    except Exception as e:
                        continue

            return toc

        except Exception as e:
            print(f"提取目录失败: {e}")
            return []

    @staticmethod
    def extract_recommendations(pdf_path: str) -> List[Dict]:
        """
        提取PDF中的推荐意见（通常包含★、▲、●等特殊标记）

        :param pdf_path: PDF文件路径
        :return: 推荐意见列表
        """
        if not os.path.exists(pdf_path):
            return []

        if not PdfParser.is_available():
            print("错误: pdfplumber未安装。请运行: pip install pdfplumber")
            return []

        try:
            import pdfplumber

            extract_result = PdfParser.extract_text(pdf_path, max_pages=50)
            full_text = extract_result.text if hasattr(extract_result, 'text') else str(extract_result)

            if not full_text:
                return []

            recommendations = []
            lines = full_text.split('\n')

            # 推荐标记模式
            recommendation_patterns = [
                (r'[★☆]', '强烈推荐'),
                (r'[▲△]', '推荐'),
                (r'[●○]', '专家建议'),
                (r'推荐等级[:：]?\s*[A-D]', '推荐等级'),
                (r'证据级别[:：]?\s*[I-IV]', '证据级别'),
                (r'强推荐|弱推荐|中等推荐', '推荐'),
                (r'（推荐）|（建议）', '推荐')
            ]

            current_recommendation = []

            for line in lines:
                line = line.strip()

                if not line:
                    continue

                # 查找推荐标记
                has_recommendation_mark = False
                rec_type = ""

                for pattern, rec_type_name in recommendation_patterns:
                    if re.search(pattern, line):
                        has_recommendation_mark = True
                        rec_type = rec_type_name
                        break

                # 推荐通常是一条完整语句
                if has_recommendation_mark:
                    if current_recommendation:
                        # 保存上一条推荐
                        recommendations.append({
                            'type': rec_type,
                            'content': ' '.join(current_recommendation)
                        })
                        current_recommendation = []

                if has_recommendation_mark or current_recommendation:
                    current_recommendation.append(line)

            # 添加最后一条推荐
            if current_recommendation:
                recommendations.append({
                    'type': '推荐',
                    'content': ' '.join(current_recommendation)
                })

            return recommendations

        except Exception as e:
            print(f"提取推荐意见失败: {e}")
            return []

    @staticmethod
    def extract_chapter(pdf_path: str, chapter_title: str) -> str:
        """
        提取特定章节的文本

        :param pdf_path: PDF文件路径
        :param chapter_title: 章节标题
        :return: 章节文本
        """
        if not os.path.exists(pdf_path):
            return ""

        if not PdfParser.is_available():
            return ""

        try:
            import pdfplumber

            full_text = ""
            found_chapter = False

            with pdfplumber.open(pdf_path) as pdf:
                for page_num in range(len(pdf.pages)):
                    page = pdf.pages[page_num]
                    text = page.extract_text()

                    if not text:
                        continue

                    lines = text.split('\n')

                    for line in lines:
                        line = line.strip()

                        # 查找章节标题（允许模糊匹配）
                        if chapter_title in line or (len(chapter_title) > 5 and chapter_title[:15] in line):
                            found_chapter = True

                        if found_chapter:
                            full_text += line + "\n"

                            # 如果下一行是另一个章节（以数字或特定词开头），停止
                            next_line_index = lines.index(line) + 1
                            if next_line_index < len(lines):
                                next_line = lines[next_line_index].strip()
                                if re.match(r'^(\d+[\.\s]|第[一二三四]章|附录)', next_line):
                                    return full_text

            return full_text if found_chapter else ""

        except Exception as e:
            print(f"提取章节失败: {e}")
            return ""

    @staticmethod
    def save_text(content: str, save_path: str):
        """
        保存提取的文本到文件

        :param content: 文本内容
        :param save_path: 保存路径
        """
        try:
            import io

            os.makedirs(os.path.dirname(save_path), exist_ok=True)

            with open(save_path, 'w', encoding='utf-8') as f:
                f.write(content)

            print(f"文本已保存: {save_path}")

        except Exception as e:
            print(f"保存文本失败: {e}")

    @staticmethod
    def analyze_pdf(pdf_path: str) -> Dict:
        """
        分析PDF文件的整体情况

        :param pdf_path: PDF文件路径
        :return: 分析报告
        """
        if not os.path.exists(pdf_path):
            return {}

        if not PdfParser.is_available():
            print("错误: pdfplumber未安装。请运行: pip install pdfplumber")
            return {}

        try:
            import pdfplumber

            with pdfplumber.open(pdf_path) as pdf:
                info = {
                    'page_count': len(pdf.pages),
                    'file_size': os.path.getsize(pdf_path),
                    'has_text': False,
                    'extractable_pages': 0
                }

                for i, page in enumerate(pdf.pages):
                    text = page.extract_text()
                    if text and len(text.strip()) > 10:
                        info['extractable_pages'] += 1
                        info['has_text'] = True

                info['extract_success_rate'] = f"{info['extractable_pages']}/{info['page_count']}"

                return info

        except Exception as e:
            print(f"分析PDF失败: {e}")
            return {}
    # PDF表格提取功能
    @staticmethod
    def extract_tables(pdf_path: str, max_pages: int = None) -> List[Dict]:
        """
        从PDF中提取表格（原始结构，不做语义判断）

        返回结构：
        [
            {
                "page": 3,
                "table_index": 0,
                "rows": [[...], [...]]
            }
        ]
        """
        if not os.path.exists(pdf_path):
            print(f"PDF文件不存在: {pdf_path}")
            return []

        if not PdfParser.is_available():
            print("错误: pdfplumber未安装。请运行: pip install pdfplumber")
            return []

        try:
            import pdfplumber

            tables = []

            with pdfplumber.open(pdf_path) as pdf:
                total_pages = len(pdf.pages)
                pages_to_process = min(total_pages, max_pages) if max_pages else total_pages

                print(f"正在提取PDF表格（共 {total_pages} 页，处理 {pages_to_process} 页）...")

                for page_num in range(pages_to_process):
                    try:
                        page = pdf.pages[page_num]
                        page_tables = page.extract_tables()

                        if not page_tables:
                            continue

                        for table_idx, table in enumerate(page_tables):
                            # 过滤空表 / 全 None 表
                            if not table:
                                continue

                            if all(
                                all(cell is None or str(cell).strip() == "" for cell in row)
                                for row in table
                            ):
                                continue

                            tables.append({
                                "page": page_num + 1,
                                "table_index": table_idx,
                                "rows": table
                            })

                    except Exception as e:
                        print(f"  提取第 {page_num + 1} 页表格失败: {e}")
                        continue

                print(f"表格提取完成，共提取 {len(tables)} 个表格")

            return tables

        except Exception as e:
            print(f"PDF表格提取失败: {e}")
            return []


class HtmlParser:
    """
    HTML解析器
    从HTML文件中提取文本内容
    """

    @staticmethod
    def extract_text(html_path: str) -> str:
        """
        从HTML文件中提取文本

        :param html_path: HTML文件路径
        :return: 文本内容
        """
        if not os.path.exists(html_path):
            print(f"HTML文件不存在: {html_path}")
            return ""

        try:
            from bs4 import BeautifulSoup

            with open(html_path, 'r', encoding='utf-8') as f:
                html_content = f.read()

            soup = BeautifulSoup(html_content, 'html.parser')

            # 移除script和style标签
            for script in soup(["script", "style"]):
                script.decompose()

            # 提取文本
            text = soup.get_text()

            # 清理文本（移除多余空行）
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = '\n'.join(chunk for chunk in chunks if chunk)

            print(f"HTML解析完成，共提取 {len(text)} 个字符")

            return text

        except Exception as e:
            print(f"HTML解析失败: {e}")
            return ""

    @staticmethod
    def extract_main_content(html_path: str) -> str:
        """
        提取HTML主要内容（排除导航、页眉、页脚等）

        :param html_path: HTML文件路径
        :return: 主要内容文本
        """
        if not os.path.exists(html_path):
            return ""

        try:
            from bs4 import BeautifulSoup

            with open(html_path, 'r', encoding='utf-8') as f:
                html_content = f.read()

            soup = BeautifulSoup(html_content, 'html.parser')

            # 尝试查找主要内容区域
            main_content = None

            # 常见的正文容器ID
            common_ids = ['content', 'main', 'article', 'post', 'news-content']
            for content_id in common_ids:
                main_content = soup.find(id=content_id)
                if main_content:
                    break

            # 如果按ID找不到，按class找
            if not main_content:
                common_classes = ['content', 'main', 'article', 'post-content', 'news-content', 'body']
                for class_name in common_classes:
                    main_content = soup.find(class_=class_name)
                    if main_content:
                        break

            # 如果还是找不到，使用body
            if not main_content:
                main_content = soup.body

            # 移除不需要的标签
            if main_content:
                for tag in main_content(["script", "style", "nav", "header", "footer", "sidebar", "aside"]):
                    tag.decompose()

                # 提取文本
                text = main_content.get_text()

                # 清理文本
                lines = (line.strip() for line in text.splitlines())
                chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                text = '\n'.join(chunk for chunk in chunks if chunk)

                return text

            # 如果找不到主要内容区域，使用基础提取
            return HtmlParser.extract_text(html_path)

        except Exception as e:
            print(f"提取HTML主要内容失败: {e}")
            return ""


