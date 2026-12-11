import uuid
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Contract(Base, TimestampMixin):
    __tablename__ = "contracts"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    contract_no: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    contract_type: Mapped[str] = mapped_column(
        String(16), index=True, nullable=False
    )  # sales | purchase
    dept_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    dept_name: Mapped[str] = mapped_column(String(128), nullable=False)
    counterparty: Mapped[str] = mapped_column(String(255), nullable=False)
    project_name: Mapped[str] = mapped_column(String(255), nullable=False)
    delivery_address: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    # Four core quota fields
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    used_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    max_order_count: Mapped[int] = mapped_column(Integer, nullable=False)
    used_order_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    signed_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    @property
    def remaining_amount(self) -> Decimal:
        return (self.total_amount or Decimal("0.00")) - (self.used_amount or Decimal("0.00"))

    @property
    def remaining_order_count(self) -> int:
        return (self.max_order_count or 0) - (self.used_order_count or 0)
