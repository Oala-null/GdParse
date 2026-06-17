#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
后端集成测试 — Pipeline SSE 端到端 + DELETE API 验证

用法:
  cd GdParse/src
  python -m tests.test_pipeline_e2e

前置条件: 服务器已在 http://localhost:8889 运行
"""

import json
import time
import sys
import requests

BASE_URL = "http://localhost:8889"


def get_admin_token() -> str:
    """获取 admin JWT token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "username": "admin", "password": "admin123",
    })
    assert resp.status_code == 200, f"登录失败: {resp.text}"
    return resp.json()["token"]


def test_pipeline_sse():
    """测试 Pipeline SSE 事件流完整性和延迟"""
    print("=" * 60)
    print("测试 1: Pipeline SSE 端到端")
    print("=" * 60)

    # 检查是否有可用的 PDF（使用已有的 Stage 1 结果跳过 Kimi 调用）
    start = time.time()
    resp = requests.post(
        f"{BASE_URL}/api/pipeline/run",
        json={"filename": "乳腺癌诊疗指南.pdf", "disease": "乳腺恶性肿瘤"},
        stream=True,
        timeout=300,
    )
    assert resp.status_code == 200, f"Pipeline 启动失败: {resp.status_code}"

    events = []
    first_event_time = None
    for line in resp.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "):
            continue
        now = time.time()
        if first_event_time is None:
            first_event_time = now
            print(f"  首个事件延迟: {now - start:.2f}s")

        data = json.loads(line[6:])
        events.append({"time": now, "data": data})
        stage = data.get("stage", "?")
        status = data.get("status", "?")
        msg = data.get("message", "")
        elapsed = now - start
        print(f"  [{elapsed:.1f}s] stage={stage} status={status} msg={msg[:60]}")

    total = time.time() - start
    print(f"\n  总耗时: {total:.1f}s, 事件数: {len(events)}")

    # 验证: 无 error 事件（或允许 Stage 1 失败但后续阶段正常）
    error_events = [e for e in events if e["data"].get("stage") == "error"]
    if error_events:
        print(f"  [警告] 收到 {len(error_events)} 个 error 事件")
    else:
        print("  [通过] 无 error 事件")

    # 验证: SSE 传输中文正常（无 charmap 错误）
    for e in events:
        msg = e["data"].get("message", "")
        assert isinstance(msg, str), f"message 不是字符串: {type(msg)}"
    print("  [通过] 所有 message 字段类型正确")

    return len(error_events) == 0


def test_delete_api():
    """测试 DELETE /api/graph/delete API"""
    print("\n" + "=" * 60)
    print("测试 2: DELETE API")
    print("=" * 60)

    token = get_admin_token()
    headers = {"Authorization": f"Bearer {token}"}
    test_disease = "__测试指南_自动化测试__"

    # 1. 创建测试数据
    save_resp = requests.post(f"{BASE_URL}/api/graph/save", json={
        "disease": test_disease,
        "graph_data": {"疾病名": test_disease, "治疗章节": []},
        "guide_name": "测试",
    }, headers=headers)
    assert save_resp.status_code == 200, f"保存测试数据失败: {save_resp.text}"
    print(f"  保存测试数据: {save_resp.json()}")

    # 2. 验证存在
    load_resp = requests.get(f"{BASE_URL}/api/graph/load", params={"disease": test_disease})
    assert load_resp.status_code == 200, "测试数据应存在"
    print("  [通过] 测试数据已保存")

    # 3. 删除
    del_resp = requests.delete(f"{BASE_URL}/api/graph/delete",
                               params={"disease": test_disease}, headers=headers)
    assert del_resp.status_code == 200, f"删除失败: {del_resp.text}"
    print(f"  删除响应: {del_resp.json()}")

    # 4. 验证 404
    load_resp2 = requests.get(f"{BASE_URL}/api/graph/load", params={"disease": test_disease})
    assert load_resp2.status_code == 404, f"删除后应 404，实际: {load_resp2.status_code}"
    print("  [通过] 删除后 load 返回 404")

    # 5. 重复删除应 404
    del_resp2 = requests.delete(f"{BASE_URL}/api/graph/delete",
                                params={"disease": test_disease}, headers=headers)
    assert del_resp2.status_code == 404, f"重复删除应 404，实际: {del_resp2.status_code}"
    print("  [通过] 重复删除返回 404")

    # 6. 非 admin 应 403
    # 跳过（需要 editor 账号）

    return True


if __name__ == "__main__":
    passed = 0
    total = 0

    total += 1
    try:
        if test_pipeline_sse():
            passed += 1
    except Exception as e:
        print(f"  [失败] {e}")

    total += 1
    try:
        if test_delete_api():
            passed += 1
    except Exception as e:
        print(f"  [失败] {e}")

    print(f"\n{'=' * 60}")
    print(f"结果: {passed}/{total} 通过")
    sys.exit(0 if passed == total else 1)
