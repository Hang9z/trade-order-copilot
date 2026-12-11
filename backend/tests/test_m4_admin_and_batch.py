from decimal import Decimal

import pytest_asyncio
from httpx import AsyncClient

from app.core.config import get_settings
from scripts.seed_demo_data import seed_data


@pytest_asyncio.fixture(autouse=True)
async def clean_seeded_db() -> None:
    await seed_data(reset=True)


async def _login_headers(
    client: AsyncClient, username: str, password: str
) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


async def test_non_admin_forbidden_on_admin_endpoints(client: AsyncClient) -> None:
    op_headers = await _login_headers(client, "op_east", "Demo@2026")
    approver_headers = await _login_headers(client, "approver_east", "Demo@2026")

    endpoints = [
        ("GET", "/api/v1/admin/contracts"),
        ("GET", "/api/v1/admin/materials"),
        ("GET", "/api/v1/admin/configs"),
        ("GET", "/api/v1/admin/audit-logs"),
        ("POST", "/api/v1/admin/demo/reset"),
    ]
    for headers in (op_headers, approver_headers):
        for method, url in endpoints:
            resp = await client.request(method, url, headers=headers)
            assert resp.status_code == 403, f"{method} {url} unexpectedly returned {resp.status_code}"


async def test_admin_contracts_and_materials_alias_immediate_effect(
    client: AsyncClient,
) -> None:
    admin_headers = await _login_headers(client, "admin", "Admin@2026")
    op_headers = await _login_headers(client, "op_east", "Demo@2026")

    # 1. Contract CRUD
    create_c = await client.post(
        "/api/v1/admin/contracts",
        json={
            "contract_no": "2026-WZ-900",
            "contract_type": "sales",
            "dept_id": "DEPT_EAST",
            "dept_name": "华东物资经营部",
            "counterparty": "测试建设集团",
            "project_name": "测试新城项目",
            "delivery_address": "测试工地A区",
            "total_amount": 2000000,
            "used_amount": 0,
            "max_order_count": 10,
            "used_order_count": 0,
            "status": "active",
        },
        headers=admin_headers,
    )
    assert create_c.status_code == 200, create_c.text
    new_contract = create_c.json()["data"]
    assert new_contract["contract_no"] == "2026-WZ-900"

    update_c = await client.put(
        f"/api/v1/admin/contracts/{new_contract['id']}",
        json={"used_amount": 250000, "used_order_count": 1},
        headers=admin_headers,
    )
    assert update_c.status_code == 200
    assert Decimal(update_c.json()["data"]["remaining_amount"]) == Decimal("1750000.00")

    del_c = await client.delete(
        f"/api/v1/admin/contracts/{new_contract['id']}", headers=admin_headers
    )
    assert del_c.status_code == 200

    # Deleting a contract linked to seeded orders must return 400
    all_contracts = (await client.get("/api/v1/admin/contracts", headers=admin_headers)).json()["data"]
    c089 = next(c for c in all_contracts if c["contract_no"] == "2026-WZ-089")
    del_linked = await client.delete(
        f"/api/v1/admin/contracts/{c089['id']}", headers=admin_headers
    )
    assert del_linked.status_code == 400

    # 2. Material alias update takes effect immediately in NL extractor
    mats = (await client.get("/api/v1/admin/materials", headers=admin_headers)).json()["data"]
    steel = next(m for m in mats if m["std_code"] == "STL-RB-400E-20")
    new_aliases = list(steel["aliases"]) + ["特供抗震钢20号"]

    upd_m = await client.put(
        f"/api/v1/admin/materials/{steel['id']}",
        json={"aliases": new_aliases},
        headers=admin_headers,
    )
    assert upd_m.status_code == 200
    assert "特供抗震钢20号" in upd_m.json()["data"]["aliases"]

    # Operator sends NL chat using newly added alias
    sess_id = (await client.post("/api/v1/chat/sessions", json={}, headers=op_headers)).json()["data"]["id"]
    turn = await client.post(
        f"/api/v1/chat/sessions/{sess_id}/messages",
        json={"content": "2026-WZ-089 要 10 吨 特供抗震钢20号，明天送到一号工地"},
        headers=op_headers,
    )
    assert turn.status_code == 200, turn.text
    draft = turn.json()["data"]["draft"]
    assert draft["items"][0]["std_code"] == "STL-RB-400E-20"
    assert draft["items"][0]["raw_material_text"] == "特供抗震钢20号"
    assert draft["items"][0]["is_corrected"] is True


async def test_admin_configs_masking_audit_logs_and_demo_reset(
    client: AsyncClient,
) -> None:
    admin_headers = await _login_headers(client, "admin", "Admin@2026")
    op_headers = await _login_headers(client, "op_east", "Demo@2026")

    # 1. Config GET masks sensitive API keys
    cfg_resp = await client.get("/api/v1/admin/configs", headers=admin_headers)
    assert cfg_resp.status_code == 200, cfg_resp.text
    cfg_map = {c["config_key"]: c["config_value"] for c in cfg_resp.json()["data"]}
    endpoints_val = cfg_map["ai.endpoints"]
    raw_mineru_key = get_settings().MINERU_API_KEY
    if endpoints_val.get("mineru_api_key"):
        assert "****" in endpoints_val["mineru_api_key"]
        if raw_mineru_key and len(raw_mineru_key) > 8:
            assert endpoints_val["mineru_api_key"] != raw_mineru_key

    # 2. Config PUT updates threshold & preserves masked secret
    put_resp = await client.put(
        "/api/v1/admin/configs",
        json={
            "items": [
                {
                    "config_key": "risk.price_deviation_threshold_pct",
                    "category": "risk",
                    "config_value": {"default_pct": 12.0, "hard_warning_pct": 20.0},
                },
                {
                    "config_key": "ai.endpoints",
                    "category": "ai",
                    "config_value": endpoints_val,
                },
            ]
        },
        headers=admin_headers,
    )
    assert put_resp.status_code == 200
    updated_map = {c["config_key"]: c["config_value"] for c in put_resp.json()["data"]}
    assert updated_map["risk.price_deviation_threshold_pct"]["default_pct"] == 12.0

    # 3. Audit logs query with over_quota_flag filter
    audit_resp = await client.get(
        "/api/v1/admin/audit-logs",
        params={"over_quota_flag": True},
        headers=admin_headers,
    )
    assert audit_resp.status_code == 200
    audit_items = audit_resp.json()["data"]["items"]
    assert len(audit_items) >= 1
    assert all(item["over_quota_flag"] is True for item in audit_items)

    # 4. Mutate contract quota via NL order submit, then test /admin/demo/reset
    sess_id = (await client.post("/api/v1/chat/sessions", json={}, headers=op_headers)).json()["data"]["id"]
    turn = await client.post(
        f"/api/v1/chat/sessions/{sess_id}/messages",
        json={"content": "2026-WZ-089 下 50 吨 HRB400E 螺纹钢，后天送到一号工地"},
        headers=op_headers,
    )
    draft_id = turn.json()["data"]["draft"]["id"]
    sub = await client.post(
        f"/api/v1/drafts/{draft_id}/submit",
        headers={**op_headers, "Idempotency-Key": "m4-reset-test-001"},
        json={},
    )
    assert sub.status_code == 200

    reset_resp = await client.post("/api/v1/admin/demo/reset", headers=admin_headers)
    assert reset_resp.status_code == 200, reset_resp.text
    assert reset_resp.json()["data"]["contracts_count"] == 4
    assert reset_resp.json()["data"]["orders_count"] == 6

    # Confirm admin JWT remains valid after reset and 2026-WZ-089 quota is restored
    c_resp = await client.get("/api/v1/admin/contracts", headers=admin_headers)
    assert c_resp.status_code == 200
    c089 = next(c for c in c_resp.json()["data"] if c["contract_no"] == "2026-WZ-089")
    assert Decimal(c089["used_amount"]) == Decimal("1800000.00")
    assert c089["used_order_count"] == 6

    # 5. Demo asset downloads work
    png_resp = await client.get(
        "/api/v1/admin/demo/assets/demo_delivery_note_cement.png",
        headers=admin_headers,
    )
    assert png_resp.status_code == 200
    assert png_resp.content[:8] == b"\x89PNG\r\n\x1a\n"
