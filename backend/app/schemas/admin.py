import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class AdminContractCreate(BaseModel):
    contract_no: str = Field(..., min_length=1, max_length=64)
    contract_type: Literal["sales", "purchase"]
    dept_id: str = Field(..., min_length=1, max_length=64)
    dept_name: str = Field(..., min_length=1, max_length=128)
    counterparty: str = Field(..., min_length=1, max_length=255)
    project_name: str = Field(..., min_length=1, max_length=255)
    delivery_address: str = Field(..., min_length=1, max_length=255)
    contact_name: Optional[str] = Field(default=None, max_length=64)
    contact_phone: Optional[str] = Field(default=None, max_length=32)
    total_amount: Decimal = Field(..., gt=0)
    used_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    max_order_count: int = Field(..., gt=0)
    used_order_count: int = Field(default=0, ge=0)
    status: str = Field(default="active", max_length=32)
    signed_date: Optional[date] = None
    expiry_date: Optional[date] = None


class AdminContractUpdate(BaseModel):
    contract_type: Optional[Literal["sales", "purchase"]] = None
    dept_id: Optional[str] = Field(default=None, max_length=64)
    dept_name: Optional[str] = Field(default=None, max_length=128)
    counterparty: Optional[str] = Field(default=None, max_length=255)
    project_name: Optional[str] = Field(default=None, max_length=255)
    delivery_address: Optional[str] = Field(default=None, max_length=255)
    contact_name: Optional[str] = Field(default=None, max_length=64)
    contact_phone: Optional[str] = Field(default=None, max_length=32)
    total_amount: Optional[Decimal] = Field(default=None, gt=0)
    used_amount: Optional[Decimal] = Field(default=None, ge=0)
    max_order_count: Optional[int] = Field(default=None, gt=0)
    used_order_count: Optional[int] = Field(default=None, ge=0)
    status: Optional[str] = Field(default=None, max_length=32)
    signed_date: Optional[date] = None
    expiry_date: Optional[date] = None


class AdminMaterialCreate(BaseModel):
    std_code: str = Field(..., min_length=1, max_length=64)
    std_name: str = Field(..., min_length=1, max_length=128)
    spec: str = Field(..., min_length=1, max_length=128)
    unit: str = Field(..., min_length=1, max_length=32)
    category: Optional[str] = Field(default=None, max_length=64)
    aliases: list[str] = Field(default_factory=list)
    fair_price: Decimal = Field(..., gt=0)
    price_tolerance_pct: Decimal = Field(default=Decimal("15.00"), ge=0, le=100)
    is_active: bool = True


class AdminMaterialUpdate(BaseModel):
    std_name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    spec: Optional[str] = Field(default=None, min_length=1, max_length=128)
    unit: Optional[str] = Field(default=None, min_length=1, max_length=32)
    category: Optional[str] = Field(default=None, max_length=64)
    aliases: Optional[list[str]] = None
    fair_price: Optional[Decimal] = Field(default=None, gt=0)
    price_tolerance_pct: Optional[Decimal] = Field(default=None, ge=0, le=100)
    is_active: Optional[bool] = None


class SystemConfigItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Optional[uuid.UUID] = None
    config_key: str
    config_value: dict[str, Any]
    category: str
    description: Optional[str] = None
    updated_at: Optional[datetime] = None


class SystemConfigUpdateItem(BaseModel):
    config_key: str = Field(..., min_length=1, max_length=128)
    config_value: dict[str, Any]
    category: Optional[str] = None
    description: Optional[str] = None


class SystemConfigBatchUpdateRequest(BaseModel):
    items: list[SystemConfigUpdateItem]


class DemoResetResponse(BaseModel):
    contracts_count: int
    materials_count: int
    orders_count: int
    configs_count: int
    reset_at: datetime
