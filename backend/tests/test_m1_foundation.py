from decimal import Decimal
from pathlib import Path

from httpx import AsyncClient
from openpyxl import load_workbook
from PIL import Image

from app.core.storage import storage_client

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_ASSETS_DIR = REPO_ROOT / "demo_assets"


async def _login(client: AsyncClient, username: str, password: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 0
    return body["data"]


async def test_four_preset_accounts_login_and_me(client: AsyncClient) -> None:
    expected = [
        ("op_east", "Demo@2026", "operator", "DEPT_EAST", "华东物资经营部"),
        ("op_south", "Demo@2026", "operator", "DEPT_SOUTH", "华南物资经营部"),
        ("approver_east", "Demo@2026", "approver", "DEPT_EAST", "华东物资经营部"),
        ("admin", "Admin@2026", "admin", "DEPT_HQ", "集团信息中心"),
    ]
    for username, password, role, dept_id, dept_name in expected:
        login_data = await _login(client, username, password)
        token = login_data["access_token"]
        assert token
        assert login_data["user"]["role"] == role
        assert login_data["user"]["dept_id"] == dept_id
        assert login_data["user"]["dept_name"] == dept_name

        me_resp = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_resp.status_code == 200, me_resp.text
        me_data = me_resp.json()["data"]
        assert me_data["username"] == username
        assert me_data["role"] == role
        assert me_data["dept_id"] == dept_id


async def test_department_isolation_and_cross_dept_403(client: AsyncClient) -> None:
    east_token = (await _login(client, "op_east", "Demo@2026"))["access_token"]
    south_token = (await _login(client, "op_south", "Demo@2026"))["access_token"]
    admin_token = (await _login(client, "admin", "Admin@2026"))["access_token"]

    east_headers = {"Authorization": f"Bearer {east_token}"}
    south_headers = {"Authorization": f"Bearer {south_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. op_east sees only DEPT_EAST orders & contracts
    east_orders_resp = await client.get("/api/v1/orders", headers=east_headers)
    assert east_orders_resp.status_code == 200, east_orders_resp.text
    east_orders = east_orders_resp.json()["data"]["items"]
    assert len(east_orders) >= 5
    assert all(o["dept_id"] == "DEPT_EAST" for o in east_orders)

    # Filter test on op_east orders
    filtered_resp = await client.get(
        "/api/v1/orders",
        params={"type": "purchase", "contract_no": "2026-CG-042"},
        headers=east_headers,
    )
    assert filtered_resp.status_code == 200
    assert all(o["contract_no"] == "2026-CG-042" for o in filtered_resp.json()["data"]["items"])

    east_contracts_resp = await client.get("/api/v1/contracts", headers=east_headers)
    assert east_contracts_resp.status_code == 200
    east_contracts = east_contracts_resp.json()["data"]
    assert {c["contract_no"] for c in east_contracts} == {
        "2026-WZ-089",
        "2026-CG-042",
        "2026-WZ-105",
    }

    # 2. op_east attempts to access DEPT_SOUTH contract 2026-CG-088 -> 403 Forbidden
    forbidden_contract = await client.get(
        "/api/v1/contracts/2026-CG-088", headers=east_headers
    )
    assert forbidden_contract.status_code == 403

    # 3. op_east attempts to inspect DEPT_SOUTH order -> 403 Forbidden
    south_orders_resp = await client.get("/api/v1/orders", headers=south_headers)
    assert south_orders_resp.status_code == 200
    south_orders = south_orders_resp.json()["data"]["items"]
    assert len(south_orders) >= 1
    south_order_id = south_orders[0]["id"]

    forbidden_order = await client.get(
        f"/api/v1/orders/{south_order_id}", headers=east_headers
    )
    assert forbidden_order.status_code == 403

    # 4. admin can view all 4 contracts and all orders across departments
    admin_contracts_resp = await client.get("/api/v1/contracts", headers=admin_headers)
    assert admin_contracts_resp.status_code == 200
    assert len(admin_contracts_resp.json()["data"]) == 4

    admin_south_order = await client.get(
        f"/api/v1/orders/{south_order_id}", headers=admin_headers
    )
    assert admin_south_order.status_code == 200


async def test_seed_data_demo_assets_and_minio_storage(client: AsyncClient) -> None:
    admin_token = (await _login(client, "admin", "Admin@2026"))["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Verify 4 contracts & quota calculations
    contracts_resp = await client.get("/api/v1/contracts", headers=admin_headers)
    assert contracts_resp.status_code == 200
    contracts = {c["contract_no"]: c for c in contracts_resp.json()["data"]}
    assert len(contracts) == 4
    assert Decimal(contracts["2026-WZ-089"]["remaining_amount"]) == Decimal("3200000.00")
    assert contracts["2026-WZ-089"]["remaining_order_count"] == 14
    assert Decimal(contracts["2026-CG-042"]["remaining_amount"]) == Decimal("150000.00")
    assert contracts["2026-CG-042"]["remaining_order_count"] == 3

    # Verify 4 standard materials
    materials_resp = await client.get("/api/v1/materials", headers=admin_headers)
    assert materials_resp.status_code == 200
    materials = materials_resp.json()["data"]
    assert len(materials) == 4

    # Verify 6 seeded orders
    orders_resp = await client.get("/api/v1/orders", headers=admin_headers)
    assert orders_resp.status_code == 200
    assert orders_resp.json()["data"]["total"] >= 6

    # Verify generated demo assets exist, non-empty, and structurally valid
    png_path = DEMO_ASSETS_DIR / "demo_delivery_note_cement.png"
    xlsx_path = DEMO_ASSETS_DIR / "demo_batch_orders.xlsx"
    assert png_path.exists() and png_path.stat().st_size > 10_000
    assert xlsx_path.exists() and xlsx_path.stat().st_size > 3_000

    with Image.open(png_path) as im:
        assert im.format == "PNG"
        assert im.size[0] >= 1000 and im.size[1] >= 700

    wb = load_workbook(xlsx_path)
    ws = wb.active
    assert ws.max_row == 6  # 1 header + 5 mixed test rows

    # Verify MinIO storage client upload & SHA-256
    upload_res = storage_client.upload_bytes(
        png_path.read_bytes(),
        filename=png_path.name,
        content_type="image/png",
        prefix="test-m1",
    )
    assert upload_res.bucket == "trade-docs"
    assert upload_res.object_key.startswith("test-m1/")
    assert len(upload_res.file_sha256) == 64


async def test_approver_east_review_and_audit_log(client: AsyncClient) -> None:
    op_east_token = (await _login(client, "op_east", "Demo@2026"))["access_token"]
    approver_token = (await _login(client, "approver_east", "Demo@2026"))["access_token"]

    op_headers = {"Authorization": f"Bearer {op_east_token}"}
    approver_headers = {"Authorization": f"Bearer {approver_token}"}

    # Find an unreviewed pending_approval order in DEPT_EAST
    pending_resp = await client.get(
        "/api/v1/orders",
        params={"status": "pending_approval"},
        headers=approver_headers,
    )
    assert pending_resp.status_code == 200
    pending_orders = pending_resp.json()["data"]["items"]
    assert len(pending_orders) >= 1
    target_order_id = pending_orders[0]["id"]

    # Operator cannot review -> 403
    op_review_resp = await client.post(
        f"/api/v1/orders/{target_order_id}/review",
        json={"action": "approve", "comment": "越权审批尝试"},
        headers=op_headers,
    )
    assert op_review_resp.status_code == 403

    # Approver approves the order -> 200 & writes audit log
    review_resp = await client.post(
        f"/api/v1/orders/{target_order_id}/review",
        json={"action": "approve", "comment": "华东审批人核验通过"},
        headers=approver_headers,
    )
    assert review_resp.status_code == 200, review_resp.text
    detail = review_resp.json()["data"]
    assert detail["status"] == "approved"
    assert detail["reviewer_name"] == "王审批（华东）"
    assert detail["contract_quota"] is not None
    assert any(
        log["action"] == "order.review.approve"
        and log["detail"].get("comment") == "华东审批人核验通过"
        for log in detail["audit_logs"]
    )
