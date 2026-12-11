import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.contract import Contract


class Order(Base, TimestampMixin):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_no: Mapped[Optional[str]] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    order_type: Mapped[str] = mapped_column(
        String(16), index=True, nullable=False
    )  # sales | purchase
    status: Mapped[str] = mapped_column(
        String(32), default="draft", index=True, nullable=False
    )  # draft | pending_confirm | pending_approval | pending_special_approval | approved | returned_for_edit | rejected

    # Fixed business attributes enforced by backend
    biz_name: Mapped[str] = mapped_column(String(64), default="国内传统贸易", nullable=False)
    purchase_mode: Mapped[str] = mapped_column(String(32), default="直发", nullable=False)
    biz_tag: Mapped[str] = mapped_column(String(32), default="传统贸易", nullable=False)

    # Creator & department ownership
    creator_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("sys_users.id"), index=True, nullable=False
    )
    operator_name: Mapped[str] = mapped_column(String(64), nullable=False)
    dept_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    dept_name: Mapped[str] = mapped_column(String(128), nullable=False)

    # Contract & auto-filled counterparty details
    contract_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("contracts.id"), index=True, nullable=True
    )
    contract_no: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    counterparty: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    project_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    delivery_address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    contact_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    delivery_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Financials & quota risk flags
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    is_over_quota: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    over_quota_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    over_quota_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    missing_fields: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    field_warnings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, nullable=False
    )

    # Source & idempotency
    source_type: Mapped[str] = mapped_column(
        String(32), default="chat", nullable=False
    )  # chat | ocr | excel | manual
    source_task_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(128), unique=True, index=True, nullable=True
    )

    # Review & submission metadata
    reviewer_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("sys_users.id"), nullable=True
    )
    reviewer_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    review_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    remark: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderItem.line_no",
    )
    contract: Mapped[Optional["Contract"]] = relationship()


class OrderItem(Base, TimestampMixin):
    __tablename__ = "order_items"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    line_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    material_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("materials.id"), nullable=True
    )
    std_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    std_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    spec: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    raw_material_text: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_corrected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), default=Decimal("0.0000"), nullable=False
    )
    unit: Mapped[str] = mapped_column(String(32), default="吨", nullable=False)
    tax_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)
    line_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    source_bbox: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    warnings: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)

    order: Mapped["Order"] = relationship(back_populates="items")
