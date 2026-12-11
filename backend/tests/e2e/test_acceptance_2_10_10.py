"""2.10.10 9-Criteria End-to-End Automated Acceptance Suite.

Runs against the live full-stack deployment (default http://127.0.0.1:8080)
using Playwright headless browser + live REST API verification.

Usage:
    $env:E2E_BASE_URL="http://127.0.0.1:8080"
    pytest -v tests/e2e/test_acceptance_2_10_10.py
"""

import concurrent.futures
import os
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from playwright.sync_api import Browser, Page, sync_playwright

BASE_URL = os.getenv("E2E_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
API_URL = f"{BASE_URL}/api/v1"
REPO_ROOT = Path(__file__).resolve().parents[3]
DEMO_ASSETS_DIR = REPO_ROOT / "demo_assets"


def _http_client(timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(base_url=API_URL, timeout=timeout, trust_env=False)


def _api_login(username: str, password: str) -> str:
    with _http_client() as client:
        resp = client.post("/auth/login", json={"username": username, "password": password})
        assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
        return resp.json()["data"]["access_token"]


def _launch_browser(pw) -> Browser:
    launch_args = ["--no-proxy-server"]
    for channel in ("msedge", "chrome", None):
        try:
            if channel:
                return pw.chromium.launch(channel=channel, headless=True, args=launch_args)
            return pw.chromium.launch(headless=True, args=launch_args)
        except Exception:
            continue
    raise RuntimeError("未能启动本地 Edge/Chrome/Chromium 浏览器执行 Playwright 验收")


@pytest.fixture(scope="module")
def e2e_state() -> dict[str, Any]:
    admin_token = _api_login("admin", "Admin@2026")
    with _http_client() as client:
        reset_resp = client.post(
            "/admin/demo/reset",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert reset_resp.status_code == 200, reset_resp.text

    with sync_playwright() as pw:
        browser = _launch_browser(pw)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        console_errors: list[str] = []
        page.on(
            "pageerror",
            lambda err: console_errors.append(f"pageerror: {err}"),
        )
        state: dict[str, Any] = {
            "page": page,
            "console_errors": console_errors,
            "op_east_token": _api_login("op_east", "Demo@2026"),
            "approver_east_token": _api_login("approver_east", "Demo@2026"),
            "admin_token": admin_token,
        }
        yield state
        context.close()
        browser.close()

    # Restore pristine demo data after acceptance suite
    with _http_client() as client:
        client.post(
            "/admin/demo/reset",
            headers={"Authorization": f"Bearer {admin_token}"},
        )


def test_01_dual_mode_entry_and_state_continuity(e2e_state: dict[str, Any]) -> None:
    """标准1：悬浮窗与全屏工作台入口可达，双向切换完整保留对话与草稿状态。"""
    page: Page = e2e_state["page"]
    page.goto(f"{BASE_URL}/login", wait_until="networkidle")
    page.locator('[data-testid="demo-account-op_east"]').click()
    page.get_by_role("button", name="登 录 系 统").or_(
        page.get_by_role("button", name="登录系统")
    ).click()
    page.wait_for_url(f"{BASE_URL}/", timeout=15000)

    # Open floating widget & enter half sentence
    page.get_by_role("button", name="智能提单助手").click()
    panel = page.locator('[data-testid="floating-assistant-panel"]')
    panel.wait_for(state="visible", timeout=5000)
    half_text = "给中建八局科技城项目下 200 吨"
    panel.locator("input[placeholder*='输入提单指令']").fill(half_text)

    # Switch to fullscreen workbench -> verify text persists
    panel.get_by_role("button", name="进入全屏工作台").click()
    page.wait_for_url(f"{BASE_URL}/workbench", timeout=10000)
    wb_textarea = page.locator("textarea[placeholder*='请输入提单指令']")
    assert wb_textarea.input_value() == half_text

    # Switch back to floating widget -> verify text persists
    page.get_by_role("button", name="切换为悬浮窗").click()
    page.wait_for_url(f"{BASE_URL}/", timeout=10000)
    panel.wait_for(state="visible", timeout=5000)
    assert panel.locator("input[placeholder*='输入提单指令']").input_value() == half_text


def test_02_scenario1_steel_nl_extraction_and_mapping(e2e_state: dict[str, Any]) -> None:
    """标准2：场景一（钢材 NL）准确抽取要素、映射 STL-RB-400E-20、关联 2026-WZ-089 并生成草稿。"""
    page: Page = e2e_state["page"]
    page.locator('[data-testid="floating-assistant-panel"]').get_by_role(
        "button", name="进入全屏工作台"
    ).click()
    page.wait_for_url(f"{BASE_URL}/workbench", timeout=10000)

    prompt = "给中建八局科技城项目下 200 吨 HRB400E 螺纹钢，走 2026-WZ-089 合同，后天送到一号工地"
    page.locator("textarea[placeholder*='请输入提单指令']").fill(prompt)
    page.get_by_role("button", name="发 送").or_(page.get_by_role("button", name="发送")).click()

    page.get_by_text("STL-RB-400E-20", exact=True).wait_for(state="visible", timeout=15000)
    page.get_by_text("¥760,000.00").first.wait_for(state="visible", timeout=10000)
    page.get_by_text("国内传统贸易", exact=True).wait_for(state="visible", timeout=5000)
    page.get_by_text("直发", exact=True).wait_for(state="visible", timeout=5000)
    page.get_by_text("传统贸易", exact=True).wait_for(state="visible", timeout=5000)

    # Record steel draft id from latest session API
    with _http_client(20.0) as client:
        latest = client.get(
            "/chat/sessions/latest",
            headers={"Authorization": f"Bearer {e2e_state['op_east_token']}"},
        )
        assert latest.status_code == 200
        sess_data = latest.json()["data"]
        draft = sess_data["draft"]
        assert draft["contract_no"] == "2026-WZ-089"
        assert draft["items"][0]["std_code"] == "STL-RB-400E-20"
        assert Decimal(draft["total_amount"]) == Decimal("760000.00")
        e2e_state["steel_session_id"] = sess_data["id"]
        e2e_state["steel_draft_id"] = draft["id"]


def test_03_preview_renders_quota_cards_basic_grid_and_items(e2e_state: dict[str, Any]) -> None:
    """标准3：预览区实时渲染 4 项合同额度卡片、基本信息网格与产品明细表。"""
    page: Page = e2e_state["page"]
    for text in (
        "累计已下订单数",
        "累计已下金额",
        "剩余可下订单数",
        "剩余可下金额",
        "关联合同编号 *",
        "期望交货日期 *",
        "签约单位",
        "工程项目",
        "收货地址",
        "标准物料编码",
        "规范物资名称",
        "HRB400E 螺纹钢 → 已标准化",
    ):
        page.get_by_text(text).first.wait_for(state="visible", timeout=8000)


def test_04_anomaly_highlights_missing_price_past_date_and_over_quota(
    e2e_state: dict[str, Any],
) -> None:
    """标准4：单价缺失与过去交期输出高亮告警与 missing_fields，超额触发红色预警横幅。"""
    headers = {"Authorization": f"Bearer {e2e_state['op_east_token']}"}
    past_date = (date.today() - timedelta(days=2)).isoformat()

    with _http_client(20.0) as client:
        sess_id = client.post("/chat/sessions", json={}, headers=headers).json()["data"]["id"]
        turn = client.post(
            f"/chat/sessions/{sess_id}/messages",
            json={"content": "2026-WZ-089 要 50 吨 20螺纹钢，明天送到一号工地"},
            headers=headers,
        ).json()["data"]
        temp_draft_id = turn["draft"]["id"]

        patched = client.patch(
            f"/drafts/{temp_draft_id}",
            json={
                "delivery_date": past_date,
                "items": [
                    {
                        "std_code": "STL-RB-400E-20",
                        "raw_material_text": "20螺纹钢",
                        "quantity": 50,
                        "unit": "吨",
                        "tax_price": None,
                    }
                ],
            },
            headers=headers,
        )
        assert patched.status_code == 200
        d = patched.json()["data"]
        assert d["status"] == "pending_confirm"
        assert "tax_price" in d["missing_fields"]
        codes = {w["code"] for w in d["field_warnings"]}
        assert "missing_tax_price" in codes
        assert "past_delivery_date" in codes


def test_05_scenario2_cement_ocr_and_over_quota_warning(e2e_state: dict[str, Any]) -> None:
    """标准5：场景二上传发货单图片完成 OCR 解析、水泥纠错、bbox 展示、应用草稿并触发超额预警。"""
    page: Page = e2e_state["page"]
    png_path = DEMO_ASSETS_DIR / "demo_delivery_note_cement.png"
    assert png_path.exists()

    page.get_by_text("单据图片 OCR").click()
    page.locator("input[type='file'][accept*='.png']").set_input_files(str(png_path))

    page.get_by_text("解析完成", exact=True).wait_for(state="visible", timeout=20000)
    page.locator("svg rect").first.wait_for(state="visible", timeout=10000)

    page.get_by_role("button", name="一键应用至订单").click()
    page.get_by_text("CEM-PO-425-BULK", exact=True).wait_for(state="visible", timeout=10000)
    page.get_by_text("42.5 水泥 → 已标准化").first.wait_for(state="visible", timeout=10000)
    page.get_by_text("硬性超额预警").first.wait_for(state="visible", timeout=10000)

    # Capture applied OCR draft id from API (unsubmitted draft or pending_confirm)
    with _http_client(20.0) as client:
        all_042 = client.get(
            "/orders",
            params={"contract_no": "2026-CG-042"},
            headers={"Authorization": f"Bearer {e2e_state['op_east_token']}"},
        ).json()["data"]["items"]
        drafts = [o for o in all_042 if not o.get("order_no")]
        assert len(drafts) >= 1
        e2e_state["cement_draft_id"] = drafts[0]["id"]


def test_06_excel_batch_parse_inline_fix_and_submit(e2e_state: dict[str, Any]) -> None:
    """标准6：上传 demo_batch_orders.xlsx 完成多行解析、异常红标、行内修复与批量提单。"""
    page: Page = e2e_state["page"]
    xlsx_path = DEMO_ASSETS_DIR / "demo_batch_orders.xlsx"
    assert xlsx_path.exists()

    # Navigate to Batch Import page
    page.goto(f"{BASE_URL}/batch-import", wait_until="networkidle")
    page.locator("input[type='file'][accept='.xlsx']").set_input_files(str(xlsx_path))

    page.get_by_text("5 行").first.wait_for(state="visible", timeout=20000)
    error_rows = page.locator("tr.batch-row-error")
    error_rows.first.wait_for(state="visible", timeout=10000)
    assert error_rows.count() == 3

    # Fix all 3 error rows inline in UI
    # 1) First error row (Excel row 4): contract 2026-XX-999 -> 2026-WZ-089
    row_c_input = error_rows.nth(0).locator("input[type='text']").first
    row_c_input.fill("2026-WZ-089")
    row_c_input.press("Enter")
    page.wait_for_timeout(700)

    # 2) Remaining first error row (Excel row 5): fill unit price 115
    row_p_input = page.locator("tr.batch-row-error").nth(0).locator("input[placeholder='必填']")
    row_p_input.fill("115")
    row_p_input.press("Tab")
    page.wait_for_timeout(600)

    # 3) Last remaining error row (Excel row 6): fill over-quota reason
    row_r_input = page.locator("tr.batch-row-error").nth(0).locator("input[placeholder='超额必填说明']")
    row_r_input.fill("项目追加采购")
    row_r_input.press("Enter")
    page.wait_for_timeout(600)

    assert page.locator("tr.batch-row-error").count() == 0

    submit_btn = page.get_by_role("button", name="批量提交所选有效行 (5)")
    submit_btn.wait_for(state="visible", timeout=8000)
    submit_btn.click()

    page.get_by_text("本次批量已成功生成 5 笔正式订单").wait_for(state="visible", timeout=20000)


def test_07_draft_resume_idempotent_submit_and_order_no(e2e_state: dict[str, Any]) -> None:
    """标准7：继续上次恢复草稿、同幂等键并发防重提交生成规范流水号，超额强校验并流转待特批。"""
    headers = {"Authorization": f"Bearer {e2e_state['op_east_token']}"}
    steel_draft_id = e2e_state["steel_draft_id"]
    cement_draft_id = e2e_state["cement_draft_id"]

    with _http_client(30.0) as client:
        # Verify "继续上次" endpoint & session draft recovery
        latest = client.get("/chat/sessions/latest", headers=headers)
        assert latest.status_code == 200
        resumed = client.get(f"/chat/sessions/{e2e_state['steel_session_id']}", headers=headers)
        assert resumed.status_code == 200
        assert resumed.json()["data"]["draft"]["id"] == steel_draft_id

        # Concurrent 3x duplicate submit with same Idempotency-Key -> only 1 order_no
        idem_key = "e2e-2-10-10-steel-idem"

        def _submit_once():
            return client.post(
                f"/drafts/{steel_draft_id}/submit",
                headers={**headers, "Idempotency-Key": idem_key},
                json={},
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda _: _submit_once(), range(3)))

        order_nos = set()
        for r in results:
            assert r.status_code == 200, r.text
            order_nos.add(r.json()["data"]["order_no"])
            e2e_state["steel_order_id"] = r.json()["data"]["id"]
        assert len(order_nos) == 1
        steel_no = next(iter(order_nos))
        assert steel_no.startswith("XSDD-WZGS-")
        e2e_state["steel_order_no"] = steel_no

        # Cement over-quota submit without reason -> 400
        bad_cem = client.post(
            f"/drafts/{cement_draft_id}/submit",
            headers={**headers, "Idempotency-Key": "e2e-2-10-10-cement-idem"},
            json={},
        )
        assert bad_cem.status_code == 400

        # Cement over-quota submit with reason -> pending_special_approval
        ok_cem = client.post(
            f"/drafts/{cement_draft_id}/submit",
            headers={**headers, "Idempotency-Key": "e2e-2-10-10-cement-idem"},
            json={"over_quota_reason": "项目追加采购"},
        )
        assert ok_cem.status_code == 200, ok_cem.text
        cem_data = ok_cem.json()["data"]
        assert cem_data["order_no"].startswith("CGDD-WZGS-")
        assert cem_data["status"] == "pending_special_approval"
        e2e_state["cement_order_id"] = cem_data["id"]
        e2e_state["cement_order_no"] = cem_data["order_no"]


def test_08_order_center_audit_sha256_and_dept_isolation(e2e_state: dict[str, Any]) -> None:
    """标准8：底层订单列表可查新单、详情抽屉含 SHA-256 审计流水，跨部门访问被 403 拦截。"""
    page: Page = e2e_state["page"]
    cement_order_no = e2e_state["cement_order_no"]

    page.goto(f"{BASE_URL}/", wait_until="networkidle")
    page.get_by_text(cement_order_no).first.wait_for(state="visible", timeout=15000)
    page.get_by_text(cement_order_no).first.click()

    page.get_by_text("订单详情与审计追溯").wait_for(state="visible", timeout=10000)
    page.get_by_text("操作审计与全流程追溯").wait_for(state="visible", timeout=10000)
    page.get_by_text("文件 SHA-256").first.wait_for(state="visible", timeout=10000)
    page.get_by_text("超额标记").first.wait_for(state="visible", timeout=10000)

    # Cross-department isolation check
    with _http_client(20.0) as client:
        forbidden = client.get(
            "/contracts/2026-CG-088",
            headers={"Authorization": f"Bearer {e2e_state['op_east_token']}"},
        )
        assert forbidden.status_code == 403


def test_09_two_typical_scenarios_and_approver_closure(e2e_state: dict[str, Any]) -> None:
    """标准9：完整走通两大典型业务场景（含审批人审核闭环），且全程无未捕获页面错误。"""
    assert e2e_state["steel_order_no"].startswith("XSDD-WZGS-")
    assert e2e_state["cement_order_no"].startswith("CGDD-WZGS-")
    assert e2e_state["console_errors"] == []

    cement_order_id = e2e_state["cement_order_id"]
    with _http_client(20.0) as client:
        rev = client.post(
            f"/orders/{cement_order_id}/review",
            headers={"Authorization": f"Bearer {e2e_state['approver_east_token']}"},
            json={"action": "approve", "comment": "2.10.10 终验审批通过"},
        )
        assert rev.status_code == 200, rev.text
        detail = rev.json()["data"]
        assert detail["status"] == "approved"
        assert any(log["action"] == "order.review.approve" for log in detail["audit_logs"])
