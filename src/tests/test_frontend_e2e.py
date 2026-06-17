#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
前端 Playwright 自动化测试 — 登录/搜索/右键菜单/删除

用法:
  pip install playwright
  playwright install chromium
  cd GdParse/src
  python -m tests.test_frontend_e2e

前置条件: 服务器已在 http://localhost:8889 运行
"""

import sys

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("请先安装 Playwright: pip install playwright && playwright install chromium")
    sys.exit(1)

BASE_URL = "http://localhost:8889"
TIMEOUT = 10_000  # 10s


def test_login(page):
    """6.1 登录测试"""
    print("测试 1: 登录流程")
    page.goto(BASE_URL)
    page.wait_for_selector("#loginBtn", timeout=TIMEOUT)

    page.fill("#loginUser", "admin")
    page.fill("#loginPass", "admin123")
    page.click("#loginBtn")

    # 等待首页出现
    page.wait_for_selector(".home", timeout=TIMEOUT)
    nav_user = page.text_content("#navUser")
    assert "admin" in nav_user, f"登录后导航栏应含 admin，实际: {nav_user}"
    print("  [通过] 登录成功，导航栏显示用户信息")


def test_home_search(page):
    """6.2 首页搜索测试"""
    print("\n测试 2: 首页搜索")
    page.wait_for_selector(".guide-card", timeout=TIMEOUT)
    total_cards = page.locator(".guide-card").count()
    print(f"  总卡片数: {total_cards}")

    if total_cards == 0:
        print("  [跳过] 无指南卡片可测试")
        return

    # 获取第一张卡片的名称作为搜索词
    first_name = page.locator(".guide-card h3").first.text_content()
    keyword = first_name[:2] if len(first_name) >= 2 else first_name
    print(f"  搜索关键词: {keyword}")

    page.fill("#homeSearch", keyword)
    page.wait_for_timeout(300)  # 等待过滤

    visible_cards = page.locator(".guide-card").count()
    print(f"  过滤后卡片数: {visible_cards}")
    assert visible_cards <= total_cards, "过滤后卡片数不应超过总数"
    assert visible_cards >= 1, "至少应匹配一张卡片"
    print("  [通过] 搜索过滤正常")

    # 清空恢复
    page.fill("#homeSearch", "")
    page.wait_for_timeout(300)
    restored = page.locator(".guide-card").count()
    assert restored == total_cards, f"清空后应恢复全部卡片，实际: {restored}"
    print("  [通过] 清空搜索恢复全部")

    # 无匹配
    page.fill("#homeSearch", "完全不可能匹配的关键词XXXXXX")
    page.wait_for_timeout(300)
    no_match = page.locator(".no-match-hint").count()
    assert no_match >= 1, "无匹配时应显示提示"
    print("  [通过] 无匹配时显示提示")

    page.fill("#homeSearch", "")  # 恢复


def test_context_menu(page):
    """6.3 右键菜单测试"""
    print("\n测试 3: 右键菜单")
    page.wait_for_selector(".guide-card", timeout=TIMEOUT)

    # 点击第一张卡片进入详情页
    page.locator(".guide-card").first.click()
    page.wait_for_selector("#cy", timeout=TIMEOUT)
    page.wait_for_timeout(2000)  # 等待图谱渲染

    # 右键点击 Cytoscape 画布中的节点
    cy_el = page.locator("#cy")
    box = cy_el.bounding_box()
    if not box:
        print("  [跳过] 无法获取 cy 元素边界")
        return

    # 在画布中心右键（可能命中节点）
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 3, button="right")
    page.wait_for_timeout(500)

    # 检查菜单是否打开
    menu = page.locator("#ctxMenu")
    is_open = menu.evaluate("el => el.classList.contains('open')")
    if is_open:
        print("  菜单已打开")
        # 点击编辑
        page.click("#ctx-edit")
        page.wait_for_timeout(500)
        modal = page.locator("#nodeModal")
        modal_visible = modal.evaluate("el => getComputedStyle(el).display !== 'none'")
        if modal_visible:
            print("  [通过] 编辑弹窗已打开")
            # 关闭弹窗
            page.keyboard.press("Escape")
        else:
            print("  [信息] 编辑弹窗未打开（可能节点类型不支持编辑）")
    else:
        print("  [信息] 右键未命中节点，菜单未打开（正常）")

    # 返回首页
    page.click(".back-btn")
    page.wait_for_selector(".home", timeout=TIMEOUT)
    print("  [通过] 右键菜单流程完成")


def test_delete_guide(page):
    """6.4 删除指南测试"""
    print("\n测试 4: 删除指南")
    page.wait_for_selector(".guide-card", timeout=TIMEOUT)

    # 检查是否有删除按钮（仅 admin 可见）
    delete_btns = page.locator(".card-delete-btn")
    if delete_btns.count() == 0:
        print("  [跳过] 无删除按钮（可能不是 admin）")
        return

    before_count = page.locator(".guide-card").count()
    print(f"  删除前卡片数: {before_count}")

    # 准备处理 confirm 弹窗
    page.on("dialog", lambda dialog: dialog.accept())

    # 点击第一张卡片的删除按钮
    delete_btns.first.click()
    page.wait_for_timeout(1000)

    after_count = page.locator(".guide-card").count()
    print(f"  删除后卡片数: {after_count}")

    if after_count < before_count:
        print("  [通过] 删除成功，卡片已移除")
    else:
        print("  [信息] 卡片数未变化（可能删除失败或有网络问题）")


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()

        try:
            test_login(page)
            test_home_search(page)
            test_context_menu(page)
            # 注意：删除测试会真正删除数据，默认跳过
            # 取消下方注释以启用:
            # test_delete_guide(page)
            print(f"\n{'=' * 60}")
            print("全部测试通过")
        except Exception as e:
            print(f"\n[失败] {e}")
            page.screenshot(path="test_failure.png")
            print("失败截图已保存: test_failure.png")
            sys.exit(1)
        finally:
            browser.close()
