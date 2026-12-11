import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import assert_dept_access, get_current_user, require_roles
from app.core.database import get_db
from app.models.order import Order
from app.models.outbox import OutboxEvent
from app.models.user import SysUser
from app.schemas.common import ApiResponse, PaginatedData
from app.schemas.order import (
    OrderDetailResponse,
    OrderReviewRequest,
    OrderSummaryResponse,
)
from app.services.audit_service import record_audit_log
from app.services.order_engine import load_order_detail

router = APIRouter(prefix="/orders", tags=["订单管理"])

REVIEWABLE_STATUSES = {"pending_approval", "pending_special_approval"}
REVIEW_ACTION_TO_STATUS = {
    "approve": "approved",
    "return_for_edit": "returned_for_edit",
    "reject": "rejected",
}
REVIEW_ACTION_LABELS = {
    "approve": "审核通过",
    "return_for_edit": "已退回修改",
    "reject": "已驳回",
}


@router.get("", response_model=ApiResponse[PaginatedData[OrderSummaryResponse]], summary="查询订单列表")
async def list_orders(
    type: Optional[str] = Query(default=None, description="订单类型：sales | purchase"),
    status_filter: Optional[str] = Query(default=None, alias="status", description="订单状态"),
    contract_no: Optional[str] = Query(default=None, description="合同编号"),
    keyword: Optional[str] = Query(default=None, description="关键词（单号/合同号/客户/项目）"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[PaginatedData[OrderSummaryResponse]]:
    filters = []
    if current_user.role != "admin":
        filters.append(Order.dept_id == current_user.dept_id)
    if type:
        filters.append(Order.order_type == type)
    if status_filter:
        filters.append(Order.status == status_filter)
    if contract_no:
        filters.append(Order.contract_no == contract_no)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        filters.append(
            or_(
                Order.order_no.ilike(pattern),
                Order.contract_no.ilike(pattern),
                Order.counterparty.ilike(pattern),
                Order.project_name.ilike(pattern),
                Order.operator_name.ilike(pattern),
            )
        )

    count_stmt = select(func.count(Order.id)).where(*filters)
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = (
        select(Order)
        .where(*filters)
        .order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).scalars().all()
    items = [OrderSummaryResponse.model_validate(row) for row in rows]
    return ApiResponse(
        message="查询成功",
        data=PaginatedData(items=items, total=total, page=page, page_size=page_size),
    )


@router.get(
    "/{order_id}",
    response_model=ApiResponse[OrderDetailResponse],
    summary="查询订单详情及履约额度与审计流水",
)
async def get_order_detail(
    order_id: uuid.UUID,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[OrderDetailResponse]:
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.contract))
        .where(Order.id == order_id)
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")

    assert_dept_access(current_user, order.dept_id, "订单")
    detail = await load_order_detail(db, order)
    return ApiResponse(message="查询成功", data=detail)


@router.post(
    "/{order_id}/review",
    response_model=ApiResponse[OrderDetailResponse],
    summary="审批人审核订单（通过/退回修改/驳回）",
)
async def review_order(
    order_id: uuid.UUID,
    payload: OrderReviewRequest,
    current_user: SysUser = Depends(require_roles("approver")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[OrderDetailResponse]:
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.contract))
        .where(Order.id == order_id)
        .with_for_update()
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")

    assert_dept_access(current_user, order.dept_id, "订单")

    if order.status not in REVIEWABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"当前订单状态（{order.status}）不可执行审核操作，仅待审批或待特批订单可审核",
        )

    if payload.action in {"return_for_edit", "reject"} and not (payload.comment and payload.comment.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="退回修改或驳回时必须填写审核意见",
        )

    previous_status = order.status
    new_status = REVIEW_ACTION_TO_STATUS[payload.action]
    order.status = new_status
    order.reviewer_id = current_user.id
    order.reviewer_name = current_user.full_name
    order.review_comment = payload.comment.strip() if payload.comment else None
    order.reviewed_at = datetime.now(timezone.utc)

    if payload.action == "approve":
        db.add(
            OutboxEvent(
                event_type="order.approved",
                aggregate_type="order",
                aggregate_id=str(order.id),
                payload={
                    "order_id": str(order.id),
                    "order_no": order.order_no,
                    "dept_id": order.dept_id,
                    "total_amount": str(order.total_amount),
                    "is_over_quota": order.is_over_quota,
                    "approved_by": current_user.username,
                },
            )
        )

    await record_audit_log(
        db,
        operator=current_user,
        action=f"order.review.{payload.action}",
        target_order=order,
        over_quota_flag=order.is_over_quota,
        detail={
            "previous_status": previous_status,
            "new_status": new_status,
            "comment": order.review_comment,
        },
    )
    await db.commit()

    refreshed = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.contract))
            .where(Order.id == order_id)
        )
    ).scalar_one()
    detail = await load_order_detail(db, refreshed)
    return ApiResponse(message=REVIEW_ACTION_LABELS[payload.action], data=detail)
