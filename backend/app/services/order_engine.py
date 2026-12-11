import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import assert_dept_access
from app.models.audit import AuditLog
from app.models.contract import Contract
from app.models.material import Material
from app.models.order import Order, OrderItem
from app.models.outbox import OutboxEvent
from app.models.parse_task import ParseTask
from app.models.user import SysUser
from app.schemas.audit import AuditLogResponse
from app.schemas.draft import DraftUpdateRequest
from app.schemas.order import OrderDetailResponse, OrderItemResponse, OrderSummaryResponse
from app.services.audit_service import record_audit_log
from app.services.material_matcher import match_material
from app.services.quota_engine import (
    EDITABLE_ORDER_STATUSES,
    SHANGHAI_TZ,
    build_contract_quota_snapshot,
    evaluate_order_draft,
)

FIXED_BIZ_NAME = "国内传统贸易"
FIXED_PURCHASE_MODE = "直发"
FIXED_BIZ_TAG = "传统贸易"


async def load_materials_map(db: AsyncSession) -> tuple[list[Material], dict[str, Material]]:
    mats = (
        await db.execute(select(Material).where(Material.is_active.is_(True)))
    ).scalars().all()
    return list(mats), {m.std_code: m for m in mats}


async def load_order_detail(db: AsyncSession, order: Order) -> OrderDetailResponse:
    """Assemble full OrderDetailResponse including items, real-time contract quota, and audit logs."""
    audit_stmt = (
        select(AuditLog)
        .where(
            or_(
                AuditLog.target_order_id == order.id,
                AuditLog.target_order_no == order.order_no,
            )
            if order.order_no
            else AuditLog.target_order_id == order.id
        )
        .order_by(AuditLog.created_at.desc())
    )
    audit_rows = (await db.execute(audit_stmt)).scalars().all()

    contract_quota = None
    if order.contract_id is not None:
        contract = (
            await db.execute(select(Contract).where(Contract.id == order.contract_id))
        ).scalar_one_or_none()
        if contract is not None:
            contract_quota = build_contract_quota_snapshot(contract)

    base = OrderSummaryResponse.model_validate(order)
    return OrderDetailResponse(
        **base.model_dump(),
        remark=order.remark,
        items=[OrderItemResponse.model_validate(item) for item in order.items],
        contract_quota=contract_quota,
        audit_logs=[AuditLogResponse.model_validate(log) for log in audit_rows],
    )


def apply_order_defaults_and_contract(
    order: Order,
    operator: SysUser,
    contract: Optional[Contract],
) -> None:
    """Enforce fixed trade attributes, operator identity, and auto-fill contract master fields."""
    order.biz_name = FIXED_BIZ_NAME
    order.purchase_mode = FIXED_PURCHASE_MODE
    order.biz_tag = FIXED_BIZ_TAG

    order.creator_id = operator.id
    order.operator_name = operator.full_name
    order.dept_id = operator.dept_id
    order.dept_name = operator.dept_name

    if contract is not None:
        assert_dept_access(operator, contract.dept_id, "合同")
        order.contract_id = contract.id
        order.contract_no = contract.contract_no
        order.order_type = contract.contract_type
        order.counterparty = contract.counterparty
        order.project_name = contract.project_name
        if not order.delivery_address:
            order.delivery_address = contract.delivery_address
        if not order.contact_name:
            order.contact_name = contract.contact_name
        if not order.contact_phone:
            order.contact_phone = contract.contact_phone


async def generate_next_order_no(db: AsyncSession, order_type: str) -> str:
    """Atomically allocate daily sequential order_no inside the active transaction."""
    prefix_code = "XSDD-WZGS" if order_type == "sales" else "CGDD-WZGS"
    date_str = datetime.now(SHANGHAI_TZ).strftime("%Y%m%d")
    prefix = f"{prefix_code}-{date_str}-"

    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": prefix},
    )
    max_no = (
        await db.execute(
            select(func.max(Order.order_no)).where(Order.order_no.like(f"{prefix}%"))
        )
    ).scalar_one_or_none()

    next_seq = 1
    if max_no and max_no.startswith(prefix):
        tail = max_no[len(prefix) :]
        if tail.isdigit():
            next_seq = int(tail) + 1
    return f"{prefix}{next_seq:03d}"


async def get_draft_detail(
    db: AsyncSession, draft_id: uuid.UUID, current_user: SysUser
) -> OrderDetailResponse:
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.contract))
        .where(Order.id == draft_id)
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="草稿不存在")
    assert_dept_access(current_user, order.dept_id, "订单草稿")
    return await load_order_detail(db, order)


async def update_draft(
    db: AsyncSession,
    draft_id: uuid.UUID,
    payload: DraftUpdateRequest,
    current_user: SysUser,
) -> OrderDetailResponse:
    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == draft_id)
        .with_for_update()
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="草稿不存在")

    assert_dept_access(current_user, order.dept_id, "订单草稿")
    if order.status not in EDITABLE_ORDER_STATUSES or order.order_no is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"当前状态（{order.status}）不可编辑草稿",
        )

    fields_set = payload.model_fields_set
    materials_list, materials_by_code = await load_materials_map(db)

    contract: Optional[Contract] = None
    if "contract_no" in fields_set:
        if payload.contract_no:
            contract = (
                await db.execute(
                    select(Contract).where(Contract.contract_no == payload.contract_no.strip())
                )
            ).scalar_one_or_none()
            if contract is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"合同编号 {payload.contract_no} 不存在",
                )
            assert_dept_access(current_user, contract.dept_id, "合同")
            order.contract_id = contract.id
            order.contract_no = contract.contract_no
            order.order_type = contract.contract_type
            order.counterparty = contract.counterparty
            order.project_name = contract.project_name
            if not order.delivery_address or "delivery_address" not in fields_set:
                order.delivery_address = contract.delivery_address
            if not order.contact_name:
                order.contact_name = contract.contact_name
            if not order.contact_phone:
                order.contact_phone = contract.contact_phone
        else:
            order.contract_id = None
            order.contract_no = None
    elif order.contract_id is not None:
        contract = (
            await db.execute(select(Contract).where(Contract.id == order.contract_id))
        ).scalar_one_or_none()

    if "delivery_date" in fields_set:
        order.delivery_date = payload.delivery_date
    if "delivery_address" in fields_set:
        order.delivery_address = payload.delivery_address
    if "contact_name" in fields_set:
        order.contact_name = payload.contact_name
    if "contact_phone" in fields_set:
        order.contact_phone = payload.contact_phone
    if "over_quota_reason" in fields_set:
        order.over_quota_reason = (
            payload.over_quota_reason.strip() if payload.over_quota_reason else None
        )
    if "remark" in fields_set:
        order.remark = payload.remark

    if "items" in fields_set and payload.items is not None:
        order.items.clear()
        await db.flush()
        for idx, item_patch in enumerate(payload.items, start=1):
            mat: Optional[Material] = None
            raw_text = (item_patch.raw_material_text or "").strip()
            is_corrected = False

            if item_patch.std_code:
                mat = materials_by_code.get(item_patch.std_code)
            if mat is None and raw_text:
                matched = await match_material(raw_text, materials_list)
                if matched.matched and matched.std_code:
                    mat = materials_by_code.get(matched.std_code)
                    is_corrected = matched.is_corrected

            qty = item_patch.quantity if item_patch.quantity is not None else Decimal("0.0000")
            price = item_patch.tax_price
            line_amt = (
                (qty * price).quantize(Decimal("0.01"))
                if price is not None and price > Decimal("0")
                else Decimal("0.00")
            )
            order.items.append(
                OrderItem(
                    line_no=idx,
                    material_id=mat.id if mat else None,
                    std_code=mat.std_code if mat else item_patch.std_code,
                    std_name=mat.std_name if mat else raw_text or None,
                    spec=mat.spec if mat else None,
                    raw_material_text=raw_text or (mat.std_name if mat else None),
                    is_corrected=is_corrected
                    or bool(mat and raw_text and raw_text != mat.std_name),
                    quantity=qty,
                    unit=item_patch.unit or (mat.unit if mat else "吨"),
                    tax_price=price,
                    line_amount=line_amt,
                    source_bbox=item_patch.source_bbox,
                )
            )

    order.biz_name = FIXED_BIZ_NAME
    order.purchase_mode = FIXED_PURCHASE_MODE
    order.biz_tag = FIXED_BIZ_TAG

    evaluate_order_draft(order, contract, materials_by_code)
    await db.commit()

    refreshed = (
        await db.execute(
            select(Order).options(selectinload(Order.items)).where(Order.id == order.id)
        )
    ).scalar_one()
    return await load_order_detail(db, refreshed)


async def submit_draft(
    db: AsyncSession,
    draft_id: uuid.UUID,
    idempotency_key: str,
    current_user: SysUser,
    *,
    over_quota_reason: Optional[str] = None,
    remark: Optional[str] = None,
    raw_input_text: Optional[str] = None,
    file_sha256: Optional[str] = None,
) -> OrderDetailResponse:
    cleaned_key = (idempotency_key or "").strip()
    if not cleaned_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="缺少防重幂等键（Idempotency-Key），禁止提交订单",
        )

    # Fast-path idempotency check before locking
    existing_by_key = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.idempotency_key == cleaned_key)
        )
    ).scalar_one_or_none()
    if existing_by_key is not None:
        assert_dept_access(current_user, existing_by_key.dept_id, "订单")
        if existing_by_key.id != draft_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="幂等键已被其他订单占用，请勿重复使用",
            )
        return await load_order_detail(db, existing_by_key)

    # Row-level lock on draft order
    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == draft_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单草稿不存在")

    assert_dept_access(current_user, order.dept_id, "订单草稿")

    # Concurrent idempotent replay after acquiring row lock
    if order.idempotency_key == cleaned_key and order.order_no is not None:
        return await load_order_detail(db, order)

    if order.order_no is not None or order.status not in EDITABLE_ORDER_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"该草稿已提交或处于不可提交状态（{order.status}）",
        )

    if over_quota_reason is not None and over_quota_reason.strip():
        order.over_quota_reason = over_quota_reason.strip()
    if remark is not None:
        order.remark = remark

    if order.contract_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="订单尚未关联有效合同，无法提交",
        )

    contract = (
        await db.execute(
            select(Contract).where(Contract.id == order.contract_id).with_for_update()
        )
    ).scalar_one_or_none()
    if contract is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="关联合同不存在")
    assert_dept_access(current_user, contract.dept_id, "合同")

    _, materials_by_code = await load_materials_map(db)
    eval_res = evaluate_order_draft(order, contract, materials_by_code)

    if eval_res.missing_fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"订单缺少必填字段（{', '.join(eval_res.missing_fields)}），请补充后再提交",
        )

    if eval_res.is_over_quota and not (order.over_quota_reason and order.over_quota_reason.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="本次订单金额已超出合同剩余可用额度，必须填写超额特批说明（over_quota_reason）后方可提交",
        )

    order.biz_name = FIXED_BIZ_NAME
    order.purchase_mode = FIXED_PURCHASE_MODE
    order.biz_tag = FIXED_BIZ_TAG

    order.order_no = await generate_next_order_no(db, order.order_type)
    order.idempotency_key = cleaned_key
    order.submitted_at = datetime.now(timezone.utc)
    order.status = (
        "pending_special_approval" if eval_res.is_over_quota else "pending_approval"
    )

    # Deduct contract fulfillment quota atomically
    contract.used_amount = (contract.used_amount + order.total_amount).quantize(Decimal("0.01"))
    contract.used_order_count += 1

    # Resolve file_sha256 from linked ParseTask if not provided directly
    resolved_sha256 = file_sha256
    if resolved_sha256 is None and order.source_task_id is not None:
        task_row = (
            await db.execute(select(ParseTask).where(ParseTask.id == order.source_task_id))
        ).scalar_one_or_none()
        if task_row is not None:
            resolved_sha256 = task_row.file_sha256

    db.add(
        OutboxEvent(
            event_type="order.submitted",
            aggregate_type="order",
            aggregate_id=str(order.id),
            payload={
                "order_id": str(order.id),
                "order_no": order.order_no,
                "order_type": order.order_type,
                "status": order.status,
                "dept_id": order.dept_id,
                "contract_no": contract.contract_no,
                "total_amount": str(order.total_amount),
                "is_over_quota": order.is_over_quota,
                "over_quota_amount": str(order.over_quota_amount),
            },
        )
    )

    await record_audit_log(
        db,
        operator=current_user,
        action="order.submit",
        target_order=order,
        raw_input_text=raw_input_text,
        file_sha256=resolved_sha256,
        over_quota_flag=order.is_over_quota,
        detail={
            "idempotency_key": cleaned_key,
            "contract_no": contract.contract_no,
            "total_amount": str(order.total_amount),
            "over_quota_amount": str(order.over_quota_amount),
            "over_quota_reason": order.over_quota_reason,
            "status": order.status,
        },
    )

    await db.commit()

    refreshed = (
        await db.execute(
            select(Order).options(selectinload(Order.items)).where(Order.id == order.id)
        )
    ).scalar_one()
    return await load_order_detail(db, refreshed)
