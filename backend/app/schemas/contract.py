import uuid
from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict


class ContractQuotaSnapshot(BaseModel):
    contract_id: uuid.UUID
    contract_no: str
    contract_type: str
    total_amount: Decimal
    used_amount: Decimal
    remaining_amount: Decimal
    max_order_count: int
    used_order_count: int
    remaining_order_count: int


class ContractResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    contract_no: str
    contract_type: str
    dept_id: str
    dept_name: str
    counterparty: str
    project_name: str
    delivery_address: str
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    total_amount: Decimal
    used_amount: Decimal
    remaining_amount: Decimal
    max_order_count: int
    used_order_count: int
    remaining_order_count: int
    status: str
    signed_date: Optional[date] = None
    expiry_date: Optional[date] = None
