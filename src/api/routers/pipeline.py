#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""流水线执行路由 — SSE 进度推送"""

import asyncio
import concurrent.futures
import json
import os
import queue
import re
import sys

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

router = APIRouter(prefix="/api", tags=["流水线"])

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 长任务线程池（避免阻塞默认线程池）
_pipeline_executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)

# SSE 心跳间隔（秒）
_KEEPALIVE_INTERVAL = 15


def normalize_guide_name(filename: str) -> str:
    """文件名规范化：去扩展名 → 去 [PDF]_ 前缀 → 去 _N 数字后缀"""
    name = os.path.splitext(filename)[0]       # "xxx.pdf" → "xxx"
    name = re.sub(r'^\[PDF\]_', '', name)       # "[PDF]_xxx" → "xxx"
    name = re.sub(r'_\d+$', '', name)           # "xxx_1" → "xxx"
    return name.strip()


class PipelineRequest(BaseModel):
    filename: str
    disease: str


def _stage1_result_exists(guide_name: str) -> bool:
    """
    检测 Stage 1 语义解析结果是否可复用。

    v3.10 起：仅当结果含章节级 `路径类型` 字段时复用；老 prompt 产生的记录
    （缺 路径类型）被识别为过期，返回 False 触发 Stage 1 重跑，保证新 prompt
    的路径分类下沉。空指南（无章节）按"复用"处理避免误触。
    """
    path = os.path.join(_SRC_DIR, "result", guide_name, "intermediate",
                        "stage1_semantic_parse_record.json")
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            rec = json.load(f)
    except Exception:
        return True  # 解析失败按存在处理，避免无意义重跑
    chapters = rec.get("parsed_result", {}).get("治疗章节", [])
    if not chapters:
        return True  # 空章节也算复用
    return bool(chapters[0].get("路径类型"))


@router.post("/pipeline/run")
async def run_pipeline(req: PipelineRequest):
    """
    后台执行全流水线（Stage1→1.5→2→4），通过 SSE 推送各阶段进度。
    自动检测 Stage 1 结果，不存在时先调用 DeepSeek V3 执行语义解析。
    """
    guide_name = normalize_guide_name(req.filename)

    async def event_stream():
        def _safe_str(obj) -> str:
            """安全转换异常消息，避免二次编码错误"""
            try:
                return str(obj)
            except Exception:
                return repr(obj).encode('utf-8', errors='replace').decode('utf-8')

        def send_event(data: dict):
            # 确保 message 字段安全编码
            if 'message' in data and isinstance(data['message'], str):
                data['message'] = _safe_str(data['message'])
            return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

        try:
            # 动态导入
            tool_dir = os.path.join(_SRC_DIR, "tool")
            if tool_dir not in sys.path:
                sys.path.insert(0, tool_dir)
            if _SRC_DIR not in sys.path:
                sys.path.insert(0, _SRC_DIR)

            # ===== Stage 0: PDF 文本提取 =====
            text_txt_path = os.path.join(_SRC_DIR, "pdf_result", guide_name, "text.txt")
            if os.path.exists(text_txt_path):
                yield send_event({
                    "stage": "0", "status": "skipped",
                    "message": "PDF 文本已存在，跳过提取",
                })
            else:
                pdf_path = os.path.join(_SRC_DIR, "pdf_source", req.filename)
                if not os.path.exists(pdf_path):
                    yield send_event({
                        "stage": "error", "status": "failed",
                        "message": f"PDF 文件不存在: {req.filename}",
                    })
                    return

                yield send_event({
                    "stage": "0", "status": "running",
                    "message": "正在提取 PDF 文本...",
                })

                try:
                    from tool.pdf_to_structured_json import PdfGuideParser
                    import parsers.pdf_parser as _pdf_parser_mod

                    pdf_result_dir = os.path.join(_SRC_DIR, "pdf_result")

                    # OCR 进度事件队列（线程安全）
                    ocr_progress_queue: queue.Queue = queue.Queue()

                    def _ocr_progress_cb(current_page, total_pages, message):
                        ocr_progress_queue.put({
                            "stage": "0", "status": "running",
                            "message": message,
                        })

                    def _do_extract():
                        # 注入模块级回调，parse_and_save 内部调 extract_text 时会自动使用
                        _pdf_parser_mod._progress_callback = _ocr_progress_cb
                        try:
                            PdfGuideParser.parse_and_save(
                                pdf_path, output_dir=pdf_result_dir, guide_name=guide_name,
                            )
                        finally:
                            _pdf_parser_mod._progress_callback = None

                    future = _pipeline_executor.submit(_do_extract)

                    # 非阻塞等待，不阻塞事件循环
                    while not future.done():
                        await asyncio.sleep(1)
                        # 排出 OCR 进度事件
                        while not ocr_progress_queue.empty():
                            try:
                                yield send_event(ocr_progress_queue.get_nowait())
                            except queue.Empty:
                                break

                    future.result()  # 触发异常（如有）

                    # 排出剩余事件
                    while not ocr_progress_queue.empty():
                        try:
                            yield send_event(ocr_progress_queue.get_nowait())
                        except queue.Empty:
                            break

                    # 检查提取结果
                    if os.path.exists(text_txt_path):
                        with open(text_txt_path, "r", encoding="utf-8") as f:
                            char_count = len(f.read())

                        stats = _pdf_parser_mod._last_extract_stats or {}
                        text_pages = stats.get('text_pages', 0)
                        ocr_pages = stats.get('ocr_pages', 0)

                        if char_count < 100:
                            yield send_event({
                                "stage": "0", "status": "warning",
                                "message": f"提取文本过短({char_count}字符)，OCR未能识别有效内容",
                            })
                        else:
                            if ocr_pages > 0:
                                msg = f"文本提取完成 ({text_pages}页文本 + {ocr_pages}页OCR, 共{char_count}字符)"
                            else:
                                msg = f"文本提取完成 ({char_count} 字符)"
                            yield send_event({
                                "stage": "0", "status": "done",
                                "message": msg,
                            })
                    else:
                        yield send_event({
                            "stage": "0", "status": "done",
                            "message": "文本提取完成",
                        })
                except Exception as e:
                    yield send_event({
                        "stage": "error", "status": "failed",
                        "message": f"Stage 0 PDF 提取失败: {_safe_str(e)}",
                    })
                    return

            # ===== Stage 1: 检测并按需执行 =====
            if _stage1_result_exists(guide_name):
                yield send_event({
                    "stage": "1", "status": "skipped",
                    "message": "Stage 1 结果已存在，跳过",
                })
            else:
                yield send_event({
                    "stage": "1", "status": "running",
                    "message": "语义解析中（DeepSeek V3）...",
                })

                try:
                    from tool.guide_processor import run_stage1
                    future = _pipeline_executor.submit(run_stage1, guide_name, req.disease)
                    elapsed = 0
                    while not future.done():
                        await asyncio.sleep(_KEEPALIVE_INTERVAL)
                        if not future.done():
                            elapsed += _KEEPALIVE_INTERVAL
                            minutes = elapsed // 60
                            seconds = elapsed % 60
                            yield send_event({
                                "stage": "1", "status": "running",
                                "message": f"语义解析中... ({minutes}分{seconds}秒)",
                            })
                    future.result()  # 触发异常（如有）
                except Exception as e:
                    yield send_event({
                        "stage": "error", "status": "failed",
                        "message": f"Stage 1 语义解析失败: {_safe_str(e)}",
                    })
                    return

            # ===== Stage 1.5→4: 立即 submit 后台线程，再 yield 客户端事件 =====
            # v3.10.2: 修复 SSE 入库孤儿（第二种）—— 之前 Stage 1 完成后先 yield
            # "stage 1 done" / "stage 1.5 running"，再 submit _run_pipeline。
            # 若客户端在两个 yield 之间断开 SSE，async generator 抛 CancelledError，
            # _run_pipeline 永远没机会 submit → 后台线程没启动 → 不入库 → 流水线孤儿。
            # 修复：先 submit 让后台线程立即跑，yield 失败也无所谓（_run_pipeline
            # 已经在跑，会按 persist_to_db=True 走完 + 入库）。
            from tool.run_full_pipeline import run_pipeline as _run_pipeline

            progress_q: queue.Queue = queue.Queue()
            def _progress_cb(stage, current, total, message):
                progress_q.put({
                    "stage": str(stage), "status": "running",
                    "current": current, "total": total, "message": message,
                })

            future = _pipeline_executor.submit(
                _run_pipeline, guide_name, req.disease, _progress_cb,
                True, "pipeline",
            )

            # 此时后台 _run_pipeline 已在跑（即使下面 yield 失败也保证入库）
            yield send_event({"stage": "1", "status": "done", "message": "语义解析完成"})
            yield send_event({"stage": "1.5", "status": "running", "message": "术语展开中..."})
            elapsed = 0
            last_msg_at = 0
            poll_interval = 1  # 秒，1s 一轮 drain，避免事件循环长时间挂起
            while not future.done():
                await asyncio.sleep(poll_interval)
                # 1. 排空进度队列
                drained = False
                while True:
                    try:
                        ev = progress_q.get_nowait()
                    except queue.Empty:
                        break
                    yield send_event(ev)
                    drained = True
                    last_msg_at = elapsed
                elapsed += poll_interval
                # 2. 兜底心跳：超过 _KEEPALIVE_INTERVAL 仍无消息 → 推一条时间戳，防止连接空闲断
                if not drained and (elapsed - last_msg_at) >= _KEEPALIVE_INTERVAL:
                    minutes = elapsed // 60
                    seconds = elapsed % 60
                    yield send_event({
                        "stage": "1.5", "status": "running",
                        "message": f"处理中... ({minutes}分{seconds}秒)",
                    })
                    last_msg_at = elapsed

            # 排空最后一批进度事件
            while True:
                try:
                    yield send_event(progress_q.get_nowait())
                except queue.Empty:
                    break

            result = future.result()

            # 入库已在 _run_pipeline 内部完成（persist_to_db=True），
            # 这里只需推一个收尾事件。即使客户端在 Stage 2 中途断开，DB 也已写入。
            yield send_event({"stage": "4", "status": "done", "message": "流水线完成"})

            # 最终结果
            stats = result.get("匹配统计", {})
            yield send_event({
                "stage": "complete",
                "status": "done",
                "stats": stats,
                "result_path": f"result/{guide_name}/result_{req.disease}.json",
            })

        except Exception as e:
            yield send_event({"stage": "error", "status": "failed", "message": _safe_str(e)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
