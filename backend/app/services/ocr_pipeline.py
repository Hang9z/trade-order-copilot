import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.adapters.llm_client import llm_client
from app.adapters.mineru_client import is_mock_ai_enabled, mineru_client
from app.api.deps import assert_dept_access
from app.core.storage import storage_client
from app.models.contract import Contract
from app.models.material import Material
from app.models.order import Order, OrderItem
from app.models.parse_task import ParseTask
from app.models.user import SysUser
from app.schemas.order import OrderDetailResponse
from app.services.audit_service import record_audit_log
from app.services.material_matcher import match_material
from app.services.order_engine import (
    apply_order_defaults_and_contract,
    load_materials_map,
    load_order_detail,
)
from app.services.quota_engine import SHANGHAI_TZ, evaluate_order_draft

OCR_SCHEMA: dict[str, Any] = {
    "title": "ocr_document_extraction",
    "type": "object",
    "properties": {
        "contract_no": {"type": ["string", "null"]},
        "project_name": {"type": ["string", "null"]},
        "delivery_address": {"type": ["string", "null"]},
        "delivery_date": {"type": ["string", "null"]},
        "items": {"type": "array"},
    },
    "required": ["contract_no", "items"],
}


async def execute_ocr_pipeline(
    db: AsyncSession,
    task_id: uuid.UUID,
    *,
    operator: Optional[SysUser] = None,
) -> ParseTask:
    task = (
        await db.execute(select(ParseTask).where(ParseTask.id == task_id))
    ).scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OCR解析任务不存在")

    if operator is None:
        operator = (
            await db.execute(select(SysUser).where(SysUser.id == task.user_id))
        ).scalar_one()

    task.status = "processing"
    task.error_message = None
    await db.flush()

    try:
        file_bytes = storage_client.download_bytes(task.storage_object_key)
        use_mock = await is_mock_ai_enabled(db)

        # Stage 1: MinerU layout + markdown + bbox extraction
        mineru_res = await mineru_client.parse_document(
            file_bytes,
            task.original_filename,
            mime_type=task.mime_type or "image/png",
            force_mock=use_mock,
        )
        blocks_dicts = [b.model_dump() for b in mineru_res.blocks]
        task.raw_result = {
            "markdown": mineru_res.markdown,
            "html_tables": mineru_res.html_tables,
            "blocks": blocks_dicts,
            "page_count": mineru_res.page_count,
            "used_mock": mineru_res.used_mock,
        }

        # Stage 2: LLM semantic extraction + two-stage material standardization
        contracts = (
            await db.execute(select(Contract).where(Contract.dept_id == task.dept_id))
        ).scalars().all()
        contracts_by_no = {c.contract_no: c for c in contracts}
        materials_list, materials_by_code = await load_materials_map(db)

        extracted = await llm_client.structured_extract(
            system_prompt="你是大宗商贸单据解析专家，请从 MinerU Markdown 与文本块中抽取订单字段及明细。",
            user_prompt=mineru_res.markdown,
            response_schema=OCR_SCHEMA,
            context={
                "task": "ocr_extract",
                "markdown": mineru_res.markdown,
                "blocks": blocks_dicts,
                "contracts": [
                    {
                        "contract_no": c.contract_no,
                        "counterparty": c.counterparty,
                        "project_name": c.project_name,
                    }
                    for c in contracts
                ],
            },
            force_mock=use_mock,
        )

        # Stage 3: Arithmetic cross-check, unit/fair-price check, and VLM fallback if anomalies detected
        anomalies: list[str] = []
        raw_items = extracted.get("items") or []
        if not extracted.get("contract_no"):
            anomalies.append("未识别到合同编号")
        if not raw_items:
            anomalies.append("未识别到任何物资明细行")

        for idx, item in enumerate(raw_items, start=1):
            qty = item.get("quantity")
            price = item.get("tax_price")
            amt = item.get("line_amount")
            if qty is None or price is None:
                anomalies.append(f"第 {idx} 行缺少数量或含税单价")
            elif amt is not None:
                diff = abs(Decimal(str(qty)) * Decimal(str(price)) - Decimal(str(amt)))
                if diff > Decimal("0.01"):
                    anomalies.append(
                        f"第 {idx} 行算术不平：{qty} × {price} ≠ {amt}"
                    )

        vlm_notes: list[str] = []
        if anomalies:
            vlm_res = await llm_client.vlm_verify_document(
                file_bytes,
                task.mime_type or "image/png",
                extracted,
                anomalies,
                force_mock=use_mock,
            )
            task.vlm_fallback_used = True
            if isinstance(vlm_res.get("repaired_extraction"), dict):
                extracted = vlm_res["repaired_extraction"]
            vlm_notes = list(vlm_res.get("vlm_notes") or [])

        # Normalize items with material matcher + fair price checks
        standardized_items: list[dict[str, Any]] = []
        total_amount = Decimal("0.00")
        for idx, item in enumerate(extracted.get("items") or [], start=1):
            raw_mat = str(item.get("raw_material_text") or "").strip()
            mat_match = await match_material(raw_mat, materials_list)
            mat: Optional[Material] = (
                materials_by_code.get(mat_match.std_code)
                if mat_match.matched and mat_match.std_code
                else None
            )
            qty = Decimal(str(item.get("quantity") or 0))
            price = (
                Decimal(str(item["tax_price"]))
                if item.get("tax_price") is not None
                else None
            )
            line_amt = (
                (qty * price).quantize(Decimal("0.01"))
                if price is not None and price > Decimal("0")
                else Decimal(str(item.get("line_amount") or 0)).quantize(Decimal("0.01"))
            )
            total_amount += line_amt

            item_warnings: list[str] = []
            unit_str = str(item.get("unit") or (mat.unit if mat else "吨"))
            if mat is not None and unit_str != mat.unit:
                item_warnings.append(f"单位（{unit_str}）与标准单位（{mat.unit}）不一致")
            if mat is not None and price is not None and mat.fair_price > Decimal("0"):
                dev_pct = abs(price - mat.fair_price) / mat.fair_price * Decimal("100")
                if dev_pct > (mat.price_tolerance_pct or Decimal("15.00")):
                    item_warnings.append(f"单价偏离公允价 {dev_pct:.1f}%")

            standardized_items.append(
                {
                    "line_no": idx,
                    "material_id": str(mat.id) if mat else None,
                    "std_code": mat_match.std_code,
                    "std_name": mat_match.std_name or raw_mat,
                    "spec": mat_match.brand_spec or item.get("spec"),
                    "raw_material_text": raw_mat,
                    "is_corrected": mat_match.is_corrected,
                    "match_score": mat_match.match_score,
                    "quantity": str(qty),
                    "unit": unit_str,
                    "tax_price": str(price) if price is not None else None,
                    "line_amount": str(line_amt),
                    "source_bbox": item.get("source_bbox"),
                    "warnings": item_warnings,
                }
            )

        # Resolve contract & quota preview
        contract_no = extracted.get("contract_no")
        contract = contracts_by_no.get(contract_no) if contract_no else None
        is_over_quota = False
        over_quota_amount = Decimal("0.00")
        quota_preview = None
        if contract is not None:
            rem_amount = contract.remaining_amount
            rem_count = contract.remaining_order_count
            if total_amount > rem_amount or rem_count <= 0:
                is_over_quota = True
                over_quota_amount = max(
                    Decimal("0.00"), total_amount - rem_amount
                ).quantize(Decimal("0.01"))
            quota_preview = {
                "contract_no": contract.contract_no,
                "total_amount": str(contract.total_amount),
                "used_amount": str(contract.used_amount),
                "remaining_amount": str(rem_amount),
                "max_order_count": contract.max_order_count,
                "used_order_count": contract.used_order_count,
                "remaining_order_count": rem_count,
            }

        task.extracted_result = {
            "contract_no": contract_no,
            "order_type": contract.contract_type if contract else "purchase",
            "counterparty": contract.counterparty if contract else None,
            "project_name": contract.project_name if contract else extracted.get("project_name"),
            "delivery_address": extracted.get("delivery_address")
            or (contract.delivery_address if contract else None),
            "delivery_date": extracted.get("delivery_date"),
            "total_amount": str(total_amount.quantize(Decimal("0.01"))),
            "is_over_quota": is_over_quota,
            "over_quota_amount": str(over_quota_amount),
            "quota_preview": quota_preview,
            "items": standardized_items,
            "blocks": blocks_dicts,
            "anomalies": anomalies,
            "vlm_notes": vlm_notes,
        }
        task.status = "completed"

        await record_audit_log(
            db,
            operator=operator,
            action="ocr.parse",
            file_sha256=task.file_sha256,
            over_quota_flag=is_over_quota,
            detail={
                "task_id": str(task.id),
                "filename": task.original_filename,
                "contract_no": contract_no,
                "total_amount": str(total_amount),
                "vlm_fallback_used": task.vlm_fallback_used,
                "anomalies": anomalies,
                "vlm_notes": vlm_notes,
            },
        )
        await db.commit()
        return task
    except Exception as exc:
        task.status = "failed"
        task.error_message = str(exc)
        await db.commit()
        raise


async def apply_ocr_task_to_draft(
    db: AsyncSession,
    task: ParseTask,
    current_user: SysUser,
) -> OrderDetailResponse:
    assert_dept_access(current_user, task.dept_id, "OCR解析任务")
    if task.status != "completed" or not task.extracted_result:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"当前解析任务状态（{task.status}）尚未完成，无法生成草稿",
        )

    if task.target_order_id is not None:
        existing_draft = (
            await db.execute(
                select(Order)
                .options(selectinload(Order.items))
                .where(Order.id == task.target_order_id)
            )
        ).scalar_one_or_none()
        if existing_draft is not None:
            return await load_order_detail(db, existing_draft)

    ext = task.extracted_result
    contract_no = ext.get("contract_no")
    contract: Optional[Contract] = None
    if contract_no:
        contract = (
            await db.execute(select(Contract).where(Contract.contract_no == contract_no))
        ).scalar_one_or_none()
        if contract is not None:
            assert_dept_access(current_user, contract.dept_id, "合同")

    _, materials_by_code = await load_materials_map(db)

    delivery_dt: Optional[date] = None
    if ext.get("delivery_date"):
        try:
            delivery_dt = date.fromisoformat(ext["delivery_date"])
        except ValueError:
            delivery_dt = None
    if delivery_dt is None:
        delivery_dt = datetime.now(SHANGHAI_TZ).date()

    order = Order(
        order_type=contract.contract_type if contract else str(ext.get("order_type") or "purchase"),
        status="draft",
        source_type="ocr",
        source_task_id=task.id,
        creator_id=current_user.id,
        operator_name=current_user.full_name,
        dept_id=current_user.dept_id,
        dept_name=current_user.dept_name,
        delivery_address=ext.get("delivery_address"),
        delivery_date=delivery_dt,
    )
    apply_order_defaults_and_contract(order, current_user, contract)
    db.add(order)
    await db.flush()
    await db.refresh(order, attribute_names=["items"])

    for idx, item_data in enumerate(ext.get("items") or [], start=1):
        std_code = item_data.get("std_code")
        mat = materials_by_code.get(std_code) if std_code else None
        qty = Decimal(str(item_data.get("quantity") or 0))
        price = (
            Decimal(str(item_data["tax_price"]))
            if item_data.get("tax_price") is not None
            else None
        )
        line_amt = (
            (qty * price).quantize(Decimal("0.01"))
            if price is not None and price > Decimal("0")
            else Decimal("0.00")
        )
        order.items.append(
            OrderItem(
                line_no=idx,
                material_id=mat.id if mat else None,
                std_code=std_code,
                std_name=item_data.get("std_name"),
                spec=item_data.get("spec") or (mat.spec if mat else None),
                raw_material_text=item_data.get("raw_material_text"),
                is_corrected=bool(item_data.get("is_corrected", False)),
                quantity=qty,
                unit=str(item_data.get("unit") or (mat.unit if mat else "吨")),
                tax_price=price,
                line_amount=line_amt,
                source_bbox=item_data.get("source_bbox"),
            )
        )

    evaluate_order_draft(order, contract, materials_by_code)
    task.target_order_id = order.id

    await record_audit_log(
        db,
        operator=current_user,
        action="ocr.apply_to_draft",
        target_order=order,
        file_sha256=task.file_sha256,
        over_quota_flag=order.is_over_quota,
        detail={"task_id": str(task.id), "contract_no": order.contract_no},
    )
    await db.commit()

    refreshed = (
        await db.execute(
            select(Order).options(selectinload(Order.items)).where(Order.id == order.id)
        )
    ).scalar_one()
    return await load_order_detail(db, refreshed)
