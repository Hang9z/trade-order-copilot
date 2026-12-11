from datetime import date
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, Field


class DraftItemPatch(BaseModel):
    std_code: Optional[str] = None
    raw_material_text: Optional[str] = None
    quantity: Optional[Decimal] = None
    unit: str = "吨"
    tax_price: Optional[Decimal] = None
    source_bbox: Optional[dict[str, Any]] = None


class DraftUpdateRequest(BaseModel):
    contract_no: Optional[str] = None
    delivery_date: Optional[date] = None
    delivery_address: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    over_quota_reason: Optional[str] = None
    remark: Optional[str] = None
    items: Optional[list[DraftItemPatch]] = None


class DraftSubmitRequest(BaseModel):
    idempotency_key: Optional[str] = Field(
        default=None, description="防重幂等键（也可通过请求头 Idempotency-Key 传入）"
    )
    over_quota_reason: Optional[str] = Field(
        default=None, max_length=1000, description="超额特批说明"
    )
    remark: Optional[str] = None
