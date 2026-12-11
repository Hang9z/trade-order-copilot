import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.contract import Contract
from app.models.order import Order
from app.services.quota_engine import SHANGHAI_TZ
from scripts.seed_demo_data import seed_data

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_ASSETS_DIR = REPO_ROOT / "demo_assets"


@pytest_asyncio.fixture(autouse=True)
async def clean_seeded_db() -> None:
    """Reset to clean seeded demo dataset before every M2 test."""
    await seed_data(reset=True)


async def _login_headers(
    client: AsyncClient, username: str = "op_east", password: str = "Demo@2026"
) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_scenario1_steel_nl_chat_to_formal_order(client: AsyncClient) -> None:
    headers = await _login_headers(client, "op_east")
    today = datetime.now(SHANGHAI_TZ).date()
    expected_delivery = (today + timedelta(days=2)).isoformat()

    # 1. Create chat session
    sess_resp = await client.post("/api/v1/chat/sessions", json={}, headers=headers)
    assert sess_resp.status_code == 200, sess_resp.text
    session_id = sess_resp.json()["data"]["id"]

    # 2. Send natural language order prompt
    msg_resp = await client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={
            "content": "给中建八局科技城项目下 200 吨 HRB400E 螺纹钢，走 2026-WZ-089 合同，后天送到一号工地"
        },
        headers=headers,
    )
    assert msg_resp.status_code == 200, msg_resp.text
    draft = msg_resp.json()["data"]["draft"]
    draft_id = draft["id"]

    assert draft["contract_no"] == "2026-WZ-089"
    assert draft["order_type"] == "sales"
    assert draft["biz_name"] == "国内传统贸易"
    assert draft["purchase_mode"] == "直发"
    assert draft["biz_tag"] == "传统贸易"
    assert draft["delivery_date"] == expected_delivery
    assert draft["is_over_quota"] is False
    assert Decimal(draft["total_amount"]) == Decimal("760000.00")
    assert draft["missing_fields"] == []
    assert len(draft["items"]) == 1
    assert draft["items"][0]["std_code"] == "STL-RB-400E-20"
    assert draft["items"][0]["is_corrected"] is True

    # 3. Verify GET /chat/sessions/latest restores same session and draft
    latest_resp = await client.get("/api/v1/chat/sessions/latest", headers=headers)
    assert latest_resp.status_code == 200
    assert latest_resp.json()["data"]["id"] == session_id
    assert latest_resp.json()["data"]["draft"]["id"] == draft_id

    # 4. Submit draft with Idempotency-Key
    submit_resp = await client.post(
        f"/api/v1/drafts/{draft_id}/submit",
        headers={**headers, "Idempotency-Key": "m2-scenario1-steel-001"},
        json={},
    )
    assert submit_resp.status_code == 200, submit_resp.text
    submitted = submit_resp.json()["data"]
    assert submitted["order_no"].startswith("XSDD-WZGS-")
    assert submitted["status"] == "pending_approval"

    # 5. Verify contract 2026-WZ-089 used_amount increased by 760,000 (1,800,000 -> 2,560,000)
    contract_resp = await client.get("/api/v1/contracts/2026-WZ-089", headers=headers)
    assert contract_resp.status_code == 200
    c_data = contract_resp.json()["data"]
    assert Decimal(c_data["used_amount"]) == Decimal("2560000.00")
    assert Decimal(c_data["remaining_amount"]) == Decimal("2440000.00")
    assert c_data["used_order_count"] == 7


async def test_scenario2_cement_ocr_over_quota_special_approval(client: AsyncClient) -> None:
    headers = await _login_headers(client, "op_east")
    png_path = DEMO_ASSETS_DIR / "demo_delivery_note_cement.png"
    assert png_path.exists()

    # 1. Upload cement delivery note PNG for OCR parsing
    with png_path.open("rb") as f:
        upload_resp = await client.post(
            "/api/v1/ocr/upload",
            files={"file": (png_path.name, f, "image/png")},
            headers=headers,
        )
    assert upload_resp.status_code == 200, upload_resp.text
    task_data = upload_resp.json()["data"]
    task_id = task_data["id"]
    file_sha256 = task_data["file_sha256"]
    assert len(file_sha256) == 64

    # 2. Poll GET /ocr/tasks/{task_id}
    task_resp = await client.get(f"/api/v1/ocr/tasks/{task_id}", headers=headers)
    assert task_resp.status_code == 200
    t_info = task_resp.json()["data"]
    assert t_info["status"] == "completed"
    assert t_info["image_url"]
    assert len(t_info["blocks"]) >= 5

    # 3. Apply OCR result to draft
    apply_resp = await client.post(f"/api/v1/ocr/tasks/{task_id}/apply", headers=headers)
    assert apply_resp.status_code == 200, apply_resp.text
    draft = apply_resp.json()["data"]
    draft_id = draft["id"]

    assert draft["contract_no"] == "2026-CG-042"
    assert draft["items"][0]["std_code"] == "CEM-PO-425-BULK"
    assert draft["items"][0]["is_corrected"] is True
    assert Decimal(draft["total_amount"]) == Decimal("220000.00")
    assert draft["is_over_quota"] is True
    assert Decimal(draft["over_quota_amount"]) == Decimal("70000.00")

    # 4. Submitting over-quota draft without over_quota_reason must fail (400)
    bad_submit = await client.post(
        f"/api/v1/drafts/{draft_id}/submit",
        headers={**headers, "Idempotency-Key": "m2-scenario2-cement-001"},
        json={},
    )
    assert bad_submit.status_code == 400

    # 5. Patch over_quota_reason and submit successfully -> pending_special_approval
    patch_resp = await client.patch(
        f"/api/v1/drafts/{draft_id}",
        json={"over_quota_reason": "项目追加采购"},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["data"]["over_quota_reason"] == "项目追加采购"

    ok_submit = await client.post(
        f"/api/v1/drafts/{draft_id}/submit",
        headers={**headers, "Idempotency-Key": "m2-scenario2-cement-001"},
        json={},
    )
    assert ok_submit.status_code == 200, ok_submit.text
    submitted = ok_submit.json()["data"]
    assert submitted["order_no"].startswith("CGDD-WZGS-")
    assert submitted["status"] == "pending_special_approval"
    assert any(
        log["action"] == "order.submit"
        and log["file_sha256"] == file_sha256
        and log["over_quota_flag"] is True
        for log in submitted["audit_logs"]
    )


async def test_anomaly_validation_and_vlm_fallback(client: AsyncClient) -> None:
    headers = await _login_headers(client, "op_east")
    today = datetime.now(SHANGHAI_TZ).date()
    past_date = (today - timedelta(days=2)).isoformat()

    # 1. Create a draft via chat and edit it with missing tax_price + past delivery_date
    sess_resp = await client.post("/api/v1/chat/sessions", json={}, headers=headers)
    session_id = sess_resp.json()["data"]["id"]
    msg_resp = await client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={"content": "2026-WZ-089 要 50 吨 20螺纹钢，后天送到一号工地"},
        headers=headers,
    )
    draft_id = msg_resp.json()["data"]["draft"]["id"]

    patch_resp = await client.patch(
        f"/api/v1/drafts/{draft_id}",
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
    assert patch_resp.status_code == 200, patch_resp.text
    patched = patch_resp.json()["data"]
    assert patched["status"] == "pending_confirm"
    assert "tax_price" in patched["missing_fields"]
    warning_codes = {w["code"] for w in patched["field_warnings"]}
    assert "missing_tax_price" in warning_codes
    assert "past_delivery_date" in warning_codes

    # 2. Verify VLM fallback triggers when OCR encounters arithmetic mismatch
    png_path = DEMO_ASSETS_DIR / "demo_delivery_note_cement.png"
    with png_path.open("rb") as f:
        vlm_resp = await client.post(
            "/api/v1/ocr/upload",
            files={"file": ("delivery_note_mismatch_vlm_test.png", f, "image/png")},
            headers=headers,
        )
    assert vlm_resp.status_code == 200, vlm_resp.text
    vlm_task = vlm_resp.json()["data"]
    assert vlm_task["vlm_fallback_used"] is True
    assert Decimal(vlm_task["extracted_result"]["total_amount"]) == Decimal("220000.00")


async def test_concurrent_idempotent_submit(client: AsyncClient) -> None:
    headers = await _login_headers(client, "op_east")
    sess_resp = await client.post("/api/v1/chat/sessions", json={}, headers=headers)
    session_id = sess_resp.json()["data"]["id"]
    msg_resp = await client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={"content": "给中建八局科技城项目下 100 吨 20螺纹钢，走 2026-WZ-089 合同，明天送到一号工地"},
        headers=headers,
    )
    assert msg_resp.status_code == 200
    draft_id = msg_resp.json()["data"]["draft"]["id"]

    idem_key = "concurrent-idem-key-5x"
    responses = await asyncio.gather(
        *[
            client.post(
                f"/api/v1/drafts/{draft_id}/submit",
                headers={**headers, "Idempotency-Key": idem_key},
                json={},
            )
            for _ in range(5)
        ]
    )

    order_nos = set()
    for r in responses:
        assert r.status_code == 200, r.text
        order_nos.add(r.json()["data"]["order_no"])
    assert len(order_nos) == 1

    async with AsyncSessionLocal() as db:
        order_count = (
            await db.execute(
                select(func.count(Order.id)).where(Order.idempotency_key == idem_key)
            )
        ).scalar_one()
        assert order_count == 1

        contract = (
            await db.execute(select(Contract).where(Contract.contract_no == "2026-WZ-089"))
        ).scalar_one()
        # 100 * 3800 = 380,000 added once to 1,800,000 -> 2,180,000; count 6 -> 7
        assert contract.used_amount == Decimal("2180000.00")
        assert contract.used_order_count == 7


async def test_excel_batch_import_fix_and_concurrent_submit(client: AsyncClient) -> None:
    headers = await _login_headers(client, "op_east")

    # 1. Template download
    tpl_resp = await client.get("/api/v1/batch/template", headers=headers)
    assert tpl_resp.status_code == 200
    assert len(tpl_resp.content) > 2000

    # 2. Upload demo_batch_orders.xlsx (5 rows: 2 valid, 3 anomalous)
    xlsx_path = DEMO_ASSETS_DIR / "demo_batch_orders.xlsx"
    assert xlsx_path.exists()
    with xlsx_path.open("rb") as f:
        upload_resp = await client.post(
            "/api/v1/batch/upload",
            files={
                "file": (
                    xlsx_path.name,
                    f,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            headers=headers,
        )
    assert upload_resp.status_code == 200, upload_resp.text
    batch = upload_resp.json()["data"]
    batch_id = batch["batch_id"]
    assert batch["summary"]["total_rows"] == 5
    assert batch["summary"]["valid_rows"] == 2
    assert batch["summary"]["error_rows"] == 3

    rows = {r["row_id"]: r for r in batch["rows"]}
    assert rows[3]["status"] == "error"  # 2026-XX-999 missing contract
    assert rows[4]["status"] == "error"  # missing tax_price
    assert rows[5]["status"] == "error"  # over quota without reason

    # 3. Fix all 3 error rows inline
    fix3 = await client.patch(
        f"/api/v1/batch/{batch_id}/rows/3",
        json={"contract_no": "2026-WZ-089"},
        headers=headers,
    )
    assert fix3.status_code == 200, fix3.text
    assert fix3.json()["data"]["rows"][2]["can_submit"] is True

    fix4 = await client.patch(
        f"/api/v1/batch/{batch_id}/rows/4",
        json={"tax_price": 115},
        headers=headers,
    )
    assert fix4.status_code == 200, fix4.text
    assert fix4.json()["data"]["rows"][3]["can_submit"] is True

    fix5 = await client.patch(
        f"/api/v1/batch/{batch_id}/rows/5",
        json={"over_quota_reason": "项目追加采购"},
        headers=headers,
    )
    assert fix5.status_code == 200, fix5.text
    row5_fixed = fix5.json()["data"]["rows"][4]
    assert row5_fixed["status"] == "warning"
    assert row5_fixed["can_submit"] is True
    assert row5_fixed["is_over_quota"] is True

    # 4. Concurrent batch submit all 5 rows
    submit_resp = await client.post(
        f"/api/v1/batch/{batch_id}/submit",
        json={},
        headers=headers,
    )
    assert submit_resp.status_code == 200, submit_resp.text
    submitted_batch = submit_resp.json()["data"]
    assert submitted_batch["summary"]["submitted_rows"] == 5
    assert submitted_batch["summary"]["error_rows"] == 0
    for r in submitted_batch["rows"]:
        assert r["status"] == "submitted"
        assert r["submitted_order_no"] is not None
    assert submitted_batch["rows"][4]["order_status"] == "pending_special_approval"
