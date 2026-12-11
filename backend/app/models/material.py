import uuid
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Material(Base, TimestampMixin):
    __tablename__ = "materials"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    std_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    std_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    spec: Mapped[str] = mapped_column(String(128), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    aliases: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    fair_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    price_tolerance_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("15.00"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
