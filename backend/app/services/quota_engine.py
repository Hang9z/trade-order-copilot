from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Optional
from zoneinfo import ZoneInfo

from app.models.contract import Contract
from app.models.material import Material
from app.models.order import Order
from app.schemas.contract import ContractQuotaSnapshot

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
EDITABLE_ORDER_STATUSES = {"draft", "pending_confirm", "returned_for_edit"}


def build_contract_quota_snapshot(contract: Contract) -> ContractQuotaSnapshot:
    """Compute real-time contract fulfillment quota indicators."""
    return ContractQuotaSnapshot(
        contract_id=contract.id,
        contract_no=contract.contract_no,
        contract_type=contract.contract_type,
        total_amount=contract.total_amount,
        used_amount=contract.used_amount,
        remaining_amount=contract.remaining_amount,
        max_order_count=contract.max_order_count,
        used_order_count=contract.used_order_count,
        remaining_order_count=contract.remaining_order_count,
    )


@dataclass
class QuotaEvaluationResult:
    total_amount: Decimal
    is_over_quota: bool
    over_quota_amount: Decimal
    missing_fields: list[str] = field(default_factory=list)
    field_warnings: list[dict[str, Any]] = field(default_factory=list)
    quota_snapshot: Optional[ContractQuotaSnapshot] = None


def evaluate_order_draft(
    order: Order,
    contract: Optional[Contract],
    materials_by_code: dict[str, Material],
    *,
    today: Optional[date] = None,
) -> QuotaEvaluationResult:
    """Recalculate line amounts, contract quota impact, missing fields, and risk warnings."""
    from datetime import datetime

    ref_today = today or datetime.now(SHANGHAI_TZ).date()
    missing_fields: list[str] = []
    field_warnings: list[dict[str, Any]] = []

    if not order.contract_no or contract is None:
        missing_fields.append("contract_no")

    if order.delivery_date is None:
        missing_fields.append("delivery_date")
    elif order.delivery_date < ref_today:
        field_warnings.append(
            {
                "field": "delivery_date",
                "level": "warning",
                "code": "past_delivery_date",
                "message": f"交货日期（{order.delivery_date.isoformat()}）早于今天（{ref_today.isoformat()}），请确认是否调整交期",
            }
        )

    total_amount = Decimal("0.00")
    if not order.items:
        missing_fields.append("items")
    else:
        for idx, item in enumerate(order.items, start=1):
            item.line_no = idx
            item_warnings: list[str] = []

            if not item.std_code:
                if "std_code" not in missing_fields:
                    missing_fields.append("std_code")
                item_warnings.append("物料未匹配标准编码")

            if item.quantity is None or item.quantity <= Decimal("0"):
                if "quantity" not in missing_fields:
                    missing_fields.append("quantity")
                item_warnings.append("缺少有效数量")

            if item.tax_price is None or item.tax_price <= Decimal("0"):
                if "tax_price" not in missing_fields:
                    missing_fields.append("tax_price")
                item_warnings.append("缺少含税单价")
                field_warnings.append(
                    {
                        "field": "tax_price",
                        "line_no": idx,
                        "level": "error",
                        "code": "missing_tax_price",
                        "message": f"第 {idx} 行物料（{item.std_name or item.raw_material_text or '未命名'}）缺少含税单价",
                    }
                )
                item.line_amount = Decimal("0.00")
            else:
                qty = Decimal(str(item.quantity or 0))
                price = Decimal(str(item.tax_price))
                item.line_amount = (qty * price).quantize(Decimal("0.01"))
                total_amount += item.line_amount

                mat = materials_by_code.get(item.std_code or "")
                if mat is not None:
                    if item.unit and mat.unit and item.unit != mat.unit:
                        msg = f"第 {idx} 行单位（{item.unit}）与标准单位（{mat.unit}）不一致，请核对"
                        item_warnings.append(msg)
                        field_warnings.append(
                            {
                                "field": "unit",
                                "line_no": idx,
                                "level": "warning",
                                "code": "unit_mismatch",
                                "message": msg,
                            }
                        )
                    if mat.fair_price and mat.fair_price > Decimal("0"):
                        deviation_pct = (
                            abs(price - mat.fair_price) / mat.fair_price * Decimal("100")
                        )
                        tolerance = mat.price_tolerance_pct or Decimal("15.00")
                        if deviation_pct > tolerance:
                            msg = (
                                f"第 {idx} 行含税单价 {price} 元偏离公允价 {mat.fair_price} 元达 "
                                f"{deviation_pct:.1f}%（超过阈值 {tolerance}%）"
                            )
                            item_warnings.append(msg)
                            field_warnings.append(
                                {
                                    "field": "tax_price",
                                    "line_no": idx,
                                    "level": "warning",
                                    "code": "price_deviation",
                                    "message": msg,
                                }
                            )

            item.warnings = item_warnings

    order.total_amount = total_amount.quantize(Decimal("0.01"))

    is_over_quota = False
    over_quota_amount = Decimal("0.00")
    snapshot: Optional[ContractQuotaSnapshot] = None

    if contract is not None:
        snapshot = build_contract_quota_snapshot(contract)
        rem_amount = contract.remaining_amount
        rem_count = contract.remaining_order_count
        if order.total_amount > rem_amount or rem_count <= 0:
            is_over_quota = True
            over_quota_amount = max(Decimal("0.00"), order.total_amount - rem_amount).quantize(
                Decimal("0.01")
            )
            msg = (
                f"本次订单总额 ¥{order.total_amount:,.2f} 超出合同 {contract.contract_no} "
                f"剩余可用额度 ¥{rem_amount:,.2f}（超额 ¥{over_quota_amount:,.2f}，剩余可用单数 {rem_count} 笔）"
            )
            field_warnings.append(
                {
                    "field": "total_amount",
                    "level": "error",
                    "code": "over_quota",
                    "message": msg,
                }
            )

    order.is_over_quota = is_over_quota
    order.over_quota_amount = over_quota_amount
    order.missing_fields = missing_fields
    order.field_warnings = field_warnings

    if order.status in {"draft", "pending_confirm"}:
        has_past_date = any(w.get("code") == "past_delivery_date" for w in field_warnings)
        order.status = "pending_confirm" if (missing_fields or has_past_date) else "draft"

    return QuotaEvaluationResult(
        total_amount=order.total_amount,
        is_over_quota=is_over_quota,
        over_quota_amount=over_quota_amount,
        missing_fields=missing_fields,
        field_warnings=field_warnings,
        quota_snapshot=snapshot,
    )
