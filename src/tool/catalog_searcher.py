#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
医保目录检索工具
支持药品目录和诊疗目录的关键词搜索及编码验证
"""

import pandas as pd
from typing import List, Dict, Optional, Union
from pathlib import Path


class MedicalCatalogSearcher:
    """
    医保目录检索器
    支持药品目录和诊疗项目目录的搜索与编码验证
    """

    def __init__(self,
                 med_catalog_path: str = None,
                 svc_catalog_path: str = None):
        _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        med_catalog_path = med_catalog_path or os.path.join(_src_dir, "base_db", "med_all.xlsx")
        svc_catalog_path = svc_catalog_path or os.path.join(_src_dir, "base_db", "svc_all.xlsx")
        """
        初始化检索器，加载医保目录数据

        :param med_catalog_path: 药品目录Excel路径
        :param svc_catalog_path: 诊疗目录Excel路径
        """
        self.med_catalog_path = med_catalog_path
        self.svc_catalog_path = svc_catalog_path

        self.med_df = None
        self.svc_df = None

        self._load_data()

    def _load_data(self):
        """加载目录数据"""
        try:
            if Path(self.med_catalog_path).exists():
                self.med_df = pd.read_excel(self.med_catalog_path)
                print(f"药品目录加载成功: {len(self.med_df)} 条记录")
            else:
                print(f"药品目录文件不存在: {self.med_catalog_path}")

            if Path(self.svc_catalog_path).exists():
                self.svc_df = pd.read_excel(self.svc_catalog_path)
                print(f"诊疗目录加载成功: {len(self.svc_df)} 条记录")
            else:
                print(f"诊疗目录文件不存在: {self.svc_catalog_path}")

        except Exception as e:
            print(f"加载目录数据失败: {e}")
            raise

    # 默认输出列：综合码、综合名称、核心码、核心名称
    DEFAULT_COLUMNS = ['综合码', '综合名称', '核心码', '核心名称']

    def search_medicine(self, keywords: str) -> pd.DataFrame:
        """
        按关键词搜索药品

        :param keywords: 关键词（支持多个，用 | 分隔，如："阿莫西林|头孢"）
        :return: 匹配的药品数据DataFrame（只包含综合码、综合名称、核心码、核心名称）
        """
        if self.med_df is None:
            raise ValueError("药品目录未加载")

        # 在"核心名称"列中搜索关键词
        results = self.med_df[
            self.med_df['核心名称'].str.contains(keywords, na=False, case=False, regex=True)
        ]

        # 只保留默认列
        available_cols = [col for col in self.DEFAULT_COLUMNS if col in results.columns]
        results = results[available_cols]

        print(f"药品关键词 '{keywords}' 搜索完成，找到 {len(results)} 条记录")
        return results

    def search_medicine_by_code(self, code: str) -> pd.DataFrame:
        """
        按编码搜索药品

        :param code: 药品编码（核心码）
        :return: 匹配的药品数据DataFrame
        """
        if self.med_df is None:
            raise ValueError("药品目录未加载")

        results = self.med_df[self.med_df['核心码'] == code]
        return results

    def search_service(self, keywords: str) -> pd.DataFrame:
        """
        按关键词搜索诊疗项目

        :param keywords: 关键词（支持多个，用 | 分隔，如："检查|化验"）
        :return: 匹配的诊疗项目数据DataFrame（只包含综合码、综合名称、核心码、核心名称）
        """
        if self.svc_df is None:
            raise ValueError("诊疗目录未加载")

        # 在"核心名称"列中搜索关键词
        results = self.svc_df[
            self.svc_df['核心名称'].str.contains(keywords, na=False, case=False, regex=True)
        ]

        # 只保留默认列
        available_cols = [col for col in self.DEFAULT_COLUMNS if col in results.columns]
        results = results[available_cols]

        print(f"诊疗项目关键词 '{keywords}' 搜索完成，找到 {len(results)} 条记录")
        return results

    def validate_code(self, code: str, catalog_type: str = 'svc') -> bool:
        """
        验证编码是否存在

        :param code: 编码（核心码）
        :param catalog_type: 目录类型 ('svc'=诊疗, 'med'=药品)
        :return: 是否存在
        """
        if catalog_type == 'svc':
            if self.svc_df is None:
                raise ValueError("诊疗目录未加载")
            exists = code in self.svc_df['核心码'].values
        elif catalog_type == 'med':
            if self.med_df is None:
                raise ValueError("药品目录未加载")
            exists = code in self.med_df['核心码'].values
        else:
            raise ValueError("catalog_type 必须是 'svc' 或 'med'")

        type_name = '诊疗' if catalog_type == 'svc' else '药品'
        print(f"编码 '{code}' 在{type_name}目录中{'存在' if exists else '不存在'}")
        return exists

    def get_code_detail(self, code: str, catalog_type: str = 'svc') -> Optional[pd.DataFrame]:
        """
        获取编码详细信息

        :param code: 编码（核心码）
        :param catalog_type: 目录类型 ('svc'=诊疗, 'med'=药品)
        :return: 编码详细信息DataFrame（只包含综合码、综合名称、核心码、核心名称），不存在则返回None
        """
        if catalog_type == 'svc':
            if self.svc_df is None:
                raise ValueError("诊疗目录未加载")
            result = self.svc_df[self.svc_df['核心码'] == code]

            if not result.empty:
                # 只保留默认列
                available_cols = [col for col in self.DEFAULT_COLUMNS if col in result.columns]
                result_display = result[available_cols]
                print(f"\n诊疗项目编码 {code} 详细信息:")
                print(result_display.to_string(index=False))
                return result_display

        elif catalog_type == 'med':
            if self.med_df is None:
                raise ValueError("药品目录未加载")
            result = self.med_df[self.med_df['核心码'] == code]

            if not result.empty:
                # 只保留默认列
                available_cols = [col for col in self.DEFAULT_COLUMNS if col in result.columns]
                result_display = result[available_cols]
                print(f"\n药品编码 {code} 详细信息:")
                print(result_display.to_string(index=False))
                return result_display
        else:
            raise ValueError("catalog_type 必须是 'svc' 或 'med'")

        return None

    def quick_search(self, keywords: str, catalog_type: str = 'both') -> Dict[str, pd.DataFrame]:
        """
        快速搜索（支持同时搜索药品和诊疗）

        :param keywords: 关键词
        :param catalog_type: 搜索类型 ('svc'=仅诊疗, 'med'=仅药品, 'both'=两者)
        :return: 搜索结果字典
        """
        results = {}

        print(f"\n{'='*70}")
        print(f"关键词 '{keywords}' 快速搜索")
        print('='*70)

        if catalog_type in ['svc', 'both']:
            svc_results = self.search_service(keywords)
            results['service'] = svc_results

        if catalog_type in ['med', 'both']:
            med_results = self.search_medicine(keywords)
            results['medicine'] = med_results

        total = sum(len(df) for df in results.values())
        print(f"\n总计找到 {total} 条记录")

        return results


def main():
    """
    使用示例
    """
    # 初始化检索器
    searcher = MedicalCatalogSearcher()

    # ==================== 示例1: 搜索药品 ====================
    print("\n" + "="*70)
    print("示例1: 搜索药品（关键词：含片）")
    print("="*70)
    med_results = searcher.search_medicine("含片")
    print(f"\n前5条结果:")
    print(med_results.head(5).to_string(index=False))

    # ==================== 示例2: 搜索诊疗项目 ====================
    print("\n" + "="*70)
    print("示例2: 搜索诊疗项目（关键词：检查|化验）")
    print("="*70)
    svc_results = searcher.search_service("检查|化验")
    print(f"\n前5条结果:")
    print(svc_results.head(5).to_string(index=False))

    # ==================== 示例3: 验证编码是否存在 ====================
    print("\n" + "="*70)
    print("示例3: 验证编码并获取详情")
    print("="*70)
    # 使用一个实际存在的诊疗编码
    test_code = "110200001"
    exists = searcher.validate_code(test_code, catalog_type="svc")
    if exists:
        detail = searcher.get_code_detail(test_code, catalog_type="svc")

    # ==================== 示例4: 快速搜索（同时搜索两者）====================
    print("\n" + "="*70)
    print("示例4: 快速搜索（关键词：抗生素）")
    print("="*70)
    results = searcher.quick_search("抗生素", catalog_type="both")

    # 显示诊疗搜索结果（已只包含默认四列）
    if 'service' in results and not results['service'].empty:
        print("\n诊疗项目结果:")
        print(results['service'].head(5).to_string(index=False))


if __name__ == "__main__":
    main()
