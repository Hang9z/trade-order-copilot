import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.audit import AuditLogResponse
from app.schemas.contract import ContractQuotaSnapshot


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    line_no: int
    material_id: Optional[uuid.UUID] = None
    std_code: Optional[str] = None
    std_name: Optional[str] = None
    spec: Optional[str] = None
    raw_material_text: Optional[str] = None
    is_corrected: bool
    quantity: Decimal
    unit: str
    tax_price: Optional[Decimal] = None
    line_amount: Decimal
    source_bbox: Optional[dict[str, Any]] = None
    warnings: list[str]


class OrderSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: Optional[str] = None
    order_type: str
    status: str
    biz_name: str
    purchase_mode: str
    biz_tag: str
    creator_id: uuid.UUID
    operator_name: str
    dept_id: str
    dept_name: str
    contract_id: Optional[uuid.UUID] = None
    contract_no: Optional[str] = None
    counterparty: Optional[str] = None
    project_name: Optional[str] = None
    delivery_address: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    delivery_date: Optional[date] = None
    total_amount: Decimal
    is_over_quota: bool
    over_quota_amount: Decimal
    over_quota_reason: Optional[str] = None
    missing_fields: list[str]
    field_warnings: list[dict[str, Any]]
    source_type: str
    reviewer_name: Optional[str] = None
    review_comment: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    submitted_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class OrderDetailResponse(OrderSummaryResponse):
    remark: Optional[str] = None
    items: list[OrderItemResponse] = Field(default_factory=list)
    contract_quota: Optional[ContractQuotaSnapshot] = None
    audit_logs: list[AuditLogResponse] = Field(default_factory=list)


class OrderReviewRequest(BaseModel):
    action: Literal["approve", "return_for_edit", "reject"] = Field(
        ..., description="审核动作：approve(通过) / return_for_edit(退回修改) / reject(驳回)"
    )
    comment: Optional[str] = Field(default=None, max_length=1000, description="审核意见")
