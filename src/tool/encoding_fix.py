#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Windows 编码修复 — 强制 stdout/stderr 为 UTF-8

在 Windows cp1252 环境下，print() 中文字符会触发:
  UnicodeEncodeError: 'charmap' codec can't encode characters

本模块在导入时自动修复。在关键入口文件顶部添加:
  import tool.encoding_fix  # noqa: F401
"""

import io
import os
import sys

def apply():
    """强制 stdout/stderr 使用 UTF-8 编码"""
    if sys.platform != 'win32':
        return

    os.environ['PYTHONUTF8'] = '1'

    for stream_name in ('stdout', 'stderr'):
        stream = getattr(sys, stream_name, None)
        if stream is None:
            continue
        # 已经是 UTF-8 则跳过
        if hasattr(stream, 'encoding') and stream.encoding and stream.encoding.lower().replace('-', '') == 'utf8':
            continue
        # 方法 1: reconfigure
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
            continue
        except (AttributeError, io.UnsupportedOperation):
            pass
        except Exception:
            pass
        # 方法 2: 包装 buffer
        if hasattr(stream, 'buffer'):
            try:
                setattr(sys, stream_name, io.TextIOWrapper(
                    stream.buffer, encoding='utf-8', errors='replace', line_buffering=True))
            except Exception:
                pass

# 导入时自动执行
apply()
