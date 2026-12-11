import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import SysUser
from app.schemas.common import ApiResponse
from app.schemas.draft import DraftSubmitRequest, DraftUpdateRequest
from app.schemas.order import OrderDetailResponse
from app.services.order_engine import get_draft_detail, submit_draft, update_draft

router = APIRouter(prefix="/drafts", tags=["草稿与提单提交"])


@router.get(
    "/{draft_id}",
    response_model=ApiResponse[OrderDetailResponse],
    summary="获取订单草稿详情",
)
async def get_draft(
    draft_id: uuid.UUID,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[OrderDetailResponse]:
    detail = await get_draft_detail(db, draft_id, current_user)
    return ApiResponse(message="查询成功", data=detail)


@router.patch(
    "/{draft_id}",
    response_model=ApiResponse[OrderDetailResponse],
    summary="双向编辑订单草稿并实时重算额度",
)
async def patch_draft(
    draft_id: uuid.UUID,
    payload: DraftUpdateRequest,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[OrderDetailResponse]:
    detail = await update_draft(db, draft_id, payload, current_user)
    return ApiResponse(message="草稿已更新并完成额度重算", data=detail)


@router.post(
    "/{draft_id}/submit",
    response_model=ApiResponse[OrderDetailResponse],
    summary="幂等提交正式订单并扣减合同额度",
)
async def submit_order_draft(
    draft_id: uuid.UUID,
    payload: Optional[DraftSubmitRequest] = None,
    idempotency_key_header: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[OrderDetailResponse]:
    req = payload or DraftSubmitRequest()
    key = idempotency_key_header or req.idempotency_key or ""
    detail = await submit_draft(
        db,
        draft_id,
        key,
        current_user,
        over_quota_reason=req.over_quota_reason,
        remark=req.remark,
    )
    msg = (
        f"订单已提交至特批流程（单号：{detail.order_no}）"
        if detail.status == "pending_special_approval"
        else f"订单提交成功（单号：{detail.order_no}）"
    )
    return ApiResponse(message=msg, data=detail)
