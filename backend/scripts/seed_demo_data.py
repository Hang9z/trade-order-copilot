"""Idempotent demo data seeder for Smart Trade Order Assistant (M1).

Usage:
    python scripts/seed_demo_data.py          # Idempotent upsert
    python scripts/seed_demo_data.py --reset  # Truncate and re-seed cleanly
"""

import argparse
import asyncio
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, select

# Ensure backend/ is on sys.path when executed as `python scripts/seed_demo_data.py`
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import (  # noqa: E402
    AuditLog,
    ChatMessage,
    ChatSession,
    Contract,
    Material,
    Order,
    OrderItem,
    OutboxEvent,
    ParseTask,
    SystemConfig,
    SysUser,
)


USERS_DATA = [
    {
        "username": "op_east",
        "password": "Demo@2026",
        "full_name": "张经办（华东）",
        "role": "operator",
        "dept_id": "DEPT_EAST",
        "dept_name": "华东物资经营部",
        "email": "op_east@trade-demo.local",
    },
    {
        "username": "op_south",
        "password": "Demo@2026",
        "full_name": "李经办（华南）",
        "role": "operator",
        "dept_id": "DEPT_SOUTH",
        "dept_name": "华南物资经营部",
        "email": "op_south@trade-demo.local",
    },
    {
        "username": "approver_east",
        "password": "Demo@2026",
        "full_name": "王审批（华东）",
        "role": "approver",
        "dept_id": "DEPT_EAST",
        "dept_name": "华东物资经营部",
        "email": "approver_east@trade-demo.local",
    },
    {
        "username": "admin",
        "password": "Admin@2026",
        "full_name": "系统管理员",
        "role": "admin",
        "dept_id": "DEPT_HQ",
        "dept_name": "集团信息中心",
        "email": "admin@trade-demo.local",
    },
]

CONTRACTS_DATA = [
    {
        "contract_no": "2026-WZ-089",
        "contract_type": "sales",
        "dept_id": "DEPT_EAST",
        "dept_name": "华东物资经营部",
        "counterparty": "中建八局第一建设有限公司",
        "project_name": "科技城项目",
        "delivery_address": "科技城一号工地",
        "contact_name": "陈工",
        "contact_phone": "13800138089",
        "total_amount": Decimal("5000000.00"),
        "used_amount": Decimal("1800000.00"),
        "max_order_count": 20,
        "used_order_count": 6,
        "status": "active",
        "signed_date": date(2026, 3, 15),
        "expiry_date": date(2027, 3, 14),
    },
    {
        "contract_no": "2026-CG-042",
        "contract_type": "purchase",
        "dept_id": "DEPT_EAST",
        "dept_name": "华东物资经营部",
        "counterparty": "安徽海螺水泥销售公司",
        "project_name": "科技城项目",
        "delivery_address": "科技城混凝土搅拌站",
        "contact_name": "周经理",
        "contact_phone": "13900139042",
        "total_amount": Decimal("1000000.00"),
        "used_amount": Decimal("850000.00"),
        "max_order_count": 10,
        "used_order_count": 7,
        "status": "active",
        "signed_date": date(2026, 4, 1),
        "expiry_date": date(2027, 3, 31),
    },
    {
        "contract_no": "2026-WZ-105",
        "contract_type": "sales",
        "dept_id": "DEPT_EAST",
        "dept_name": "华东物资经营部",
        "counterparty": "中铁四局集团有限公司",
        "project_name": "滨江枢纽配套工程",
        "delivery_address": "滨江东路施工区",
        "contact_name": "刘主任",
        "contact_phone": "13700137105",
        "total_amount": Decimal("3000000.00"),
        "used_amount": Decimal("1200000.00"),
        "max_order_count": 15,
        "used_order_count": 4,
        "status": "active",
        "signed_date": date(2026, 5, 10),
        "expiry_date": date(2027, 5, 9),
    },
    {
        "contract_no": "2026-CG-088",
        "contract_type": "purchase",
        "dept_id": "DEPT_SOUTH",
        "dept_name": "华南物资经营部",
        "counterparty": "宝武集团华南贸易公司",
        "project_name": "湾区产业园一期",
        "delivery_address": "南沙自贸区 B 区",
        "contact_name": "黄主管",
        "contact_phone": "13600136088",
        "total_amount": Decimal("4000000.00"),
        "used_amount": Decimal("500000.00"),
        "max_order_count": 12,
        "used_order_count": 2,
        "status": "active",
        "signed_date": date(2026, 6, 1),
        "expiry_date": date(2027, 5, 31),
    },
]

MATERIALS_DATA = [
    {
        "std_code": "STL-RB-400E-20",
        "std_name": "HRB400E 热轧带肋钢筋",
        "spec": "沙钢 Φ20mm",
        "unit": "吨",
        "category": "钢材",
        "aliases": ["HRB400E 螺纹钢", "20螺纹钢", "抗震螺纹钢20", "HRB400E螺纹钢"],
        "fair_price": Decimal("3800.00"),
        "price_tolerance_pct": Decimal("15.00"),
    },
    {
        "std_code": "CEM-PO-425-BULK",
        "std_name": "P.O 42.5 普通硅酸盐水泥",
        "spec": "海螺 散装",
        "unit": "吨",
        "category": "水泥",
        "aliases": ["42.5水泥", "425水泥", "42.5 水泥", "海螺散灰", "42.5标号水泥"],
        "fair_price": Decimal("440.00"),
        "price_tolerance_pct": Decimal("15.00"),
    },
    {
        "std_code": "STL-PL-Q235B-12",
        "std_name": "Q235B 碳素结构钢板",
        "spec": "宝钢 12mm",
        "unit": "吨",
        "category": "钢板",
        "aliases": ["12厚普板", "Q235钢板", "12mm铁板"],
        "fair_price": Decimal("4150.00"),
        "price_tolerance_pct": Decimal("15.00"),
    },
    {
        "std_code": "AGG-GRV-5-25",
        "std_name": "5-25mm 连续级配碎石",
        "spec": "机制石灰岩",
        "unit": "吨",
        "category": "砂石骨料",
        "aliases": ["一二石子", "5-25碎石", "粗骨料"],
        "fair_price": Decimal("115.00"),
        "price_tolerance_pct": Decimal("15.00"),
    },
]

SYSTEM_CONFIGS_DATA = [
    {
        "config_key": "risk.price_deviation_threshold_pct",
        "config_value": {"default_pct": 15.0, "hard_warning_pct": 25.0},
        "category": "risk",
        "description": "物料单价偏离公允价预警阈值（百分比）",
    },
    {
        "config_key": "risk.over_quota_policy",
        "config_value": {
            "require_reason": True,
            "route_to_status": "pending_special_approval",
            "warning_threshold_pct": 85.0,
        },
        "category": "risk",
        "description": "合同超额预警及特批流转策略",
    },
    {
        "config_key": "ai.mock_mode",
        "config_value": {"enabled": bool(settings.MOCK_AI_MODE)},
        "category": "ai",
        "description": "离线高保真仿真模式开关（MOCK_AI_MODE）",
    },
    {
        "config_key": "ai.pipeline_settings",
        "config_value": {
            "fuzzy_match_threshold": 0.85,
            "arithmetic_tolerance": 0.01,
            "mineru_timeout_seconds": 60,
            "vlm_fallback_enabled": True,
        },
        "category": "ai",
        "description": "MinerU + LLM + VLM 三级单据解析流水线参数",
    },
    {
        "config_key": "ai.endpoints",
        "config_value": {
            "mineru_api_url": settings.MINERU_API_URL,
            "mineru_api_key": settings.MINERU_API_KEY,
            "llm_base_url": settings.LLM_BASE_URL,
            "llm_model": settings.LLM_MODEL,
            "llm_api_key": settings.LLM_API_KEY,
            "vlm_base_url": settings.VLM_BASE_URL or "",
            "vlm_model": settings.VLM_MODEL or "",
            "vlm_api_key": settings.VLM_API_KEY or "",
        },
        "category": "ai",
        "description": "MinerU 与大模型（LLM / VLM）服务接入配置",
    },
]


async def reset_all_tables(db, *, preserve_users: bool = False) -> None:
    await db.execute(delete(AuditLog))
    await db.execute(delete(OutboxEvent))
    await db.execute(delete(ParseTask))
    await db.execute(delete(ChatMessage))
    await db.execute(delete(ChatSession))
    await db.execute(delete(OrderItem))
    await db.execute(delete(Order))
    await db.execute(delete(SystemConfig))
    await db.execute(delete(Material))
    await db.execute(delete(Contract))
    if preserve_users:
        preset_usernames = [u["username"] for u in USERS_DATA]
        await db.execute(delete(SysUser).where(SysUser.username.notin_(preset_usernames)))
    else:
        await db.execute(delete(SysUser))
    await db.flush()


async def seed_data(reset: bool = False, preserve_users: bool = False) -> None:
    async with AsyncSessionLocal() as db:
        if reset:
            await reset_all_tables(db, preserve_users=preserve_users)

        # 1. Users
        user_map: dict[str, SysUser] = {}
        for u in USERS_DATA:
            existing = (
                await db.execute(select(SysUser).where(SysUser.username == u["username"]))
            ).scalar_one_or_none()
            if existing is None:
                existing = SysUser(
                    username=u["username"],
                    password_hash=hash_password(u["password"]),
                    full_name=u["full_name"],
                    role=u["role"],
                    dept_id=u["dept_id"],
                    dept_name=u["dept_name"],
                    email=u["email"],
                    is_active=True,
                )
                db.add(existing)
                await db.flush()
            elif preserve_users:
                existing.full_name = u["full_name"]
                existing.role = u["role"]
                existing.dept_id = u["dept_id"]
                existing.dept_name = u["dept_name"]
                existing.email = u["email"]
                existing.is_active = True
            user_map[u["username"]] = existing

        # 2. Contracts
        contract_map: dict[str, Contract] = {}
        for c in CONTRACTS_DATA:
            existing = (
                await db.execute(
                    select(Contract).where(Contract.contract_no == c["contract_no"])
                )
            ).scalar_one_or_none()
            if existing is None:
                existing = Contract(**c)
                db.add(existing)
                await db.flush()
            contract_map[c["contract_no"]] = existing

        # 3. Materials
        material_map: dict[str, Material] = {}
        for m in MATERIALS_DATA:
            existing = (
                await db.execute(select(Material).where(Material.std_code == m["std_code"]))
            ).scalar_one_or_none()
            if existing is None:
                existing = Material(**m)
                db.add(existing)
                await db.flush()
            material_map[m["std_code"]] = existing

        # 4. System configs
        admin_user = user_map["admin"]
        for cfg in SYSTEM_CONFIGS_DATA:
            existing = (
                await db.execute(
                    select(SystemConfig).where(SystemConfig.config_key == cfg["config_key"])
                )
            ).scalar_one_or_none()
            if existing is None:
                db.add(
                    SystemConfig(
                        config_key=cfg["config_key"],
                        config_value=cfg["config_value"],
                        category=cfg["category"],
                        description=cfg["description"],
                        updated_by=admin_user.id,
                    )
                )

        # 5. Historical orders (6 orders covering all statuses + audit logs)
        now = datetime.now(timezone.utc)
        op_east = user_map["op_east"]
        op_south = user_map["op_south"]
        approver_east = user_map["approver_east"]

        orders_spec = [
            {
                "order_no": "XSDD-WZGS-20261201-001",
                "idempotency_key": "seed-order-001",
                "order_type": "sales",
                "status": "approved",
                "operator": op_east,
                "contract": contract_map["2026-WZ-089"],
                "delivery_date": date(2026, 12, 5),
                "source_type": "chat",
                "is_over_quota": False,
                "over_quota_amount": Decimal("0.00"),
                "over_quota_reason": None,
                "reviewer": approver_east,
                "review_comment": "核验合同额度及价格无误，同意发货。",
                "submitted_at": now - timedelta(days=9),
                "reviewed_at": now - timedelta(days=8),
                "raw_input_text": "科技城项目合同2026-WZ-089要100吨20螺纹钢，单价3800，12月5日送一号工地",
                "items": [
                    {
                        "material": material_map["STL-RB-400E-20"],
                        "raw_material_text": "20螺纹钢",
                        "is_corrected": True,
                        "quantity": Decimal("100.0000"),
                        "tax_price": Decimal("3800.00"),
                        "line_amount": Decimal("380000.00"),
                    }
                ],
            },
            {
                "order_no": "XSDD-WZGS-20261208-001",
                "idempotency_key": "seed-order-002",
                "order_type": "sales",
                "status": "pending_approval",
                "operator": op_east,
                "contract": contract_map["2026-WZ-105"],
                "delivery_date": date(2026, 12, 18),
                "source_type": "excel",
                "is_over_quota": False,
                "over_quota_amount": Decimal("0.00"),
                "over_quota_reason": None,
                "reviewer": None,
                "review_comment": None,
                "submitted_at": now - timedelta(days=2),
                "reviewed_at": None,
                "raw_input_text": "Excel批量导入：2026-WZ-105 12厚普板 50吨 含税单价4150元",
                "items": [
                    {
                        "material": material_map["STL-PL-Q235B-12"],
                        "raw_material_text": "12厚普板",
                        "is_corrected": True,
                        "quantity": Decimal("50.0000"),
                        "tax_price": Decimal("4150.00"),
                        "line_amount": Decimal("207500.00"),
                    }
                ],
            },
            {
                "order_no": "CGDD-WZGS-20261209-001",
                "idempotency_key": "seed-order-003",
                "order_type": "purchase",
                "status": "pending_special_approval",
                "operator": op_east,
                "contract": contract_map["2026-CG-042"],
                "delivery_date": date(2026, 12, 20),
                "source_type": "ocr",
                "is_over_quota": True,
                "over_quota_amount": Decimal("70000.00"),
                "over_quota_reason": "科技城搅拌站主体浇筑施工抢工，项目追加采购500吨散装水泥",
                "reviewer": None,
                "review_comment": None,
                "submitted_at": now - timedelta(days=1),
                "reviewed_at": None,
                "raw_input_text": "OCR签收单解析：2026-CG-042 42.5 水泥 500吨 单价440元",
                "file_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                "items": [
                    {
                        "material": material_map["CEM-PO-425-BULK"],
                        "raw_material_text": "42.5 水泥",
                        "is_corrected": True,
                        "quantity": Decimal("500.0000"),
                        "tax_price": Decimal("440.00"),
                        "line_amount": Decimal("220000.00"),
                    }
                ],
            },
            {
                "order_no": "XSDD-WZGS-20261206-002",
                "idempotency_key": "seed-order-004",
                "order_type": "sales",
                "status": "returned_for_edit",
                "operator": op_east,
                "contract": contract_map["2026-WZ-089"],
                "delivery_date": date(2026, 12, 22),
                "source_type": "chat",
                "is_over_quota": False,
                "over_quota_amount": Decimal("0.00"),
                "over_quota_reason": None,
                "reviewer": approver_east,
                "review_comment": "请补充施工现场收货联系人及具体车队调度备注后重提。",
                "submitted_at": now - timedelta(days=4),
                "reviewed_at": now - timedelta(days=3),
                "raw_input_text": "2026-WZ-089 追加一二石子 400吨 115元",
                "items": [
                    {
                        "material": material_map["AGG-GRV-5-25"],
                        "raw_material_text": "一二石子",
                        "is_corrected": True,
                        "quantity": Decimal("400.0000"),
                        "tax_price": Decimal("115.00"),
                        "line_amount": Decimal("46000.00"),
                    }
                ],
            },
            {
                "order_no": "CGDD-WZGS-20261204-001",
                "idempotency_key": "seed-order-005",
                "order_type": "purchase",
                "status": "rejected",
                "operator": op_east,
                "contract": contract_map["2026-CG-042"],
                "delivery_date": date(2026, 12, 12),
                "source_type": "chat",
                "is_over_quota": False,
                "over_quota_amount": Decimal("0.00"),
                "over_quota_reason": None,
                "reviewer": approver_east,
                "review_comment": "该批次水泥采购单价偏离公允价过高，已驳回重新议价。",
                "submitted_at": now - timedelta(days=6),
                "reviewed_at": now - timedelta(days=5),
                "raw_input_text": "2026-CG-042 采购425水泥 100吨 单价560元",
                "items": [
                    {
                        "material": material_map["CEM-PO-425-BULK"],
                        "raw_material_text": "425水泥",
                        "is_corrected": True,
                        "quantity": Decimal("100.0000"),
                        "tax_price": Decimal("560.00"),
                        "line_amount": Decimal("56000.00"),
                    }
                ],
            },
            {
                "order_no": "CGDD-WZGS-20261209-002",
                "idempotency_key": "seed-order-006",
                "order_type": "purchase",
                "status": "pending_approval",
                "operator": op_south,
                "contract": contract_map["2026-CG-088"],
                "delivery_date": date(2026, 12, 25),
                "source_type": "chat",
                "is_over_quota": False,
                "over_quota_amount": Decimal("0.00"),
                "over_quota_reason": None,
                "reviewer": None,
                "review_comment": None,
                "submitted_at": now - timedelta(hours=12),
                "reviewed_at": None,
                "raw_input_text": "南沙湾区产业园一期合同2026-CG-088采购Q235钢板80吨，单价4150",
                "items": [
                    {
                        "material": material_map["STL-PL-Q235B-12"],
                        "raw_material_text": "Q235钢板",
                        "is_corrected": True,
                        "quantity": Decimal("80.0000"),
                        "tax_price": Decimal("4150.00"),
                        "line_amount": Decimal("332000.00"),
                    }
                ],
            },
        ]

        for spec in orders_spec:
            existing = (
                await db.execute(select(Order).where(Order.order_no == spec["order_no"]))
            ).scalar_one_or_none()
            if existing is not None:
                continue

            contract: Contract = spec["contract"]
            operator: SysUser = spec["operator"]
            reviewer: SysUser | None = spec["reviewer"]
            total_amount = sum(item["line_amount"] for item in spec["items"])

            order = Order(
                order_no=spec["order_no"],
                idempotency_key=spec["idempotency_key"],
                order_type=spec["order_type"],
                status=spec["status"],
                biz_name="国内传统贸易",
                purchase_mode="直发",
                biz_tag="传统贸易",
                creator_id=operator.id,
                operator_name=operator.full_name,
                dept_id=operator.dept_id,
                dept_name=operator.dept_name,
                contract_id=contract.id,
                contract_no=contract.contract_no,
                counterparty=contract.counterparty,
                project_name=contract.project_name,
                delivery_address=contract.delivery_address,
                contact_name=contract.contact_name,
                contact_phone=contract.contact_phone,
                delivery_date=spec["delivery_date"],
                total_amount=total_amount,
                is_over_quota=spec["is_over_quota"],
                over_quota_amount=spec["over_quota_amount"],
                over_quota_reason=spec["over_quota_reason"],
                missing_fields=[],
                field_warnings=[],
                source_type=spec["source_type"],
                reviewer_id=reviewer.id if reviewer else None,
                reviewer_name=reviewer.full_name if reviewer else None,
                review_comment=spec["review_comment"],
                reviewed_at=spec["reviewed_at"],
                submitted_at=spec["submitted_at"],
            )
            db.add(order)
            await db.flush()

            for idx, item_spec in enumerate(spec["items"], start=1):
                mat: Material = item_spec["material"]
                db.add(
                    OrderItem(
                        order_id=order.id,
                        line_no=idx,
                        material_id=mat.id,
                        std_code=mat.std_code,
                        std_name=mat.std_name,
                        spec=mat.spec,
                        raw_material_text=item_spec["raw_material_text"],
                        is_corrected=item_spec["is_corrected"],
                        quantity=item_spec["quantity"],
                        unit=mat.unit,
                        tax_price=item_spec["tax_price"],
                        line_amount=item_spec["line_amount"],
                        warnings=[],
                    )
                )

            db.add(
                AuditLog(
                    operator_id=operator.id,
                    operator_name=operator.full_name,
                    dept_id=operator.dept_id,
                    action="order.submit",
                    raw_input_text=spec["raw_input_text"],
                    file_sha256=spec.get("file_sha256"),
                    target_order_id=order.id,
                    target_order_no=order.order_no,
                    over_quota_flag=spec["is_over_quota"],
                    detail={
                        "source_type": spec["source_type"],
                        "contract_no": contract.contract_no,
                        "total_amount": str(total_amount),
                    },
                    created_at=spec["submitted_at"],
                )
            )
            if reviewer is not None:
                action_suffix = (
                    "approve"
                    if spec["status"] == "approved"
                    else "return_for_edit"
                    if spec["status"] == "returned_for_edit"
                    else "reject"
                )
                db.add(
                    AuditLog(
                        operator_id=reviewer.id,
                        operator_name=reviewer.full_name,
                        dept_id=reviewer.dept_id,
                        action=f"order.review.{action_suffix}",
                        target_order_id=order.id,
                        target_order_no=order.order_no,
                        over_quota_flag=spec["is_over_quota"],
                        detail={"comment": spec["review_comment"]},
                        created_at=spec["reviewed_at"],
                    )
                )

        await db.commit()
        print("种子数据初始化完成：4 个账号、4 份合同、4 类标准物料、3 项系统配置、6 笔历史订单及审计流水。")


def main() -> None:
    parser = argparse.ArgumentParser(description="智能商贸提单助手模拟数据初始化脚本")
    parser.add_argument("--reset", action="store_true", help="清空并重置所有演示数据")
    args = parser.parse_args()
    asyncio.run(seed_data(reset=args.reset))


if __name__ == "__main__":
    main()
