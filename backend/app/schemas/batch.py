import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class BatchRowResult(BaseModel):
    row_id: int
    row_number: int
    status: str  # valid | warning | error | submitted
    can_submit: bool
    contract_no: Optional[str] = None
    order_type: Optional[str] = None
    project_name: Optional[str] = None
    counterparty: Optional[str] = None
    raw_material_text: Optional[str] = None
    std_code: Optional[str] = None
    std_name: Optional[str] = None
    is_corrected: bool = False
    quantity: Optional[str] = None
    unit: Optional[str] = None
    tax_price: Optional[str] = None
    line_amount: str = "0.00"
    delivery_date: Optional[str] = None
    is_over_quota: bool = False
    over_quota_amount: str = "0.00"
    over_quota_reason: Optional[str] = None
    remark: Optional[str] = None
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    submitted_order_id: Optional[str] = None
    submitted_order_no: Optional[str] = None
    order_status: Optional[str] = None


class BatchSummary(BaseModel):
    total_rows: int = 0
    valid_rows: int = 0
    warning_rows: int = 0
    error_rows: int = 0
    submitted_rows: int = 0


class BatchTaskResponse(BaseModel):
    batch_id: uuid.UUID
    status: str
    original_filename: str
    file_sha256: str
    summary: BatchSummary
    rows: list[BatchRowResult] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class BatchRowPatchRequest(BaseModel):
    contract_no: Optional[str] = None
    order_type: Optional[str] = None
    project_name: Optional[str] = None
    counterparty: Optional[str] = None
    raw_material_text: Optional[str] = None
    quantity: Optional[Decimal] = None
    unit: Optional[str] = None
    tax_price: Optional[Decimal] = None
    delivery_date: Optional[date] = None
    over_quota_reason: Optional[str] = None
    remark: Optional[str] = None


class BatchSubmitRequest(BaseModel):
    row_ids: Optional[list[int]] = Field(
        default=None, description="勾选提交的行ID列表，为空则提交全部可提交行"
    )
