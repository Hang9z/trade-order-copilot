import uuid
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict


class MaterialResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    std_code: str
    std_name: str
    spec: str
    unit: str
    category: Optional[str] = None
    aliases: list[str]
    fair_price: Decimal
    price_tolerance_pct: Decimal
    is_active: bool
