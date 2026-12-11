import asyncio
import io
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from fastapi import HTTPException, status
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.api.deps import assert_dept_access
from app.core.database import AsyncSessionLocal
from app.models.contract import Contract
from app.models.material import Material
from app.models.order import Order, OrderItem
from app.models.parse_task import ParseTask
from app.models.user import SysUser
from app.schemas.batch import BatchRowPatchRequest, BatchRowResult, BatchSummary, BatchTaskResponse
from app.services.audit_service import record_audit_log
from app.services.material_matcher import match_material
from app.services.order_engine import (
    apply_order_defaults_and_contract,
    load_materials_map,
    submit_draft,
)
from app.services.quota_engine import SHANGHAI_TZ, evaluate_order_draft

HEADER_ALIASES: dict[str, str] = {
    "合同编号": "contract_no",
    "合同号": "contract_no",
    "订单类型": "order_type",
    "类型": "order_type",
    "物料名称/俗称": "raw_material_text",
    "物料名称": "raw_material_text",
    "物资名称": "raw_material_text",
    "品名": "raw_material_text",
    "数量": "quantity",
    "单位": "unit",
    "含税单价(元)": "tax_price",
    "含税单价": "tax_price",
    "单价": "tax_price",
    "交货日期": "delivery_date",
    "交期": "delivery_date",
    "超额说明": "over_quota_reason",
    "备注": "remark",
}


def generate_batch_template_bytes() -> bytes:
    """Dynamically generate a standard .xlsx batch import template."""
    wb = Workbook()
    ws = wb.active
    ws.title = "批量提单模板"

    headers = [
        "合同编号",
        "订单类型",
        "物料名称/俗称",
        "数量",
        "单位",
        "含税单价(元)",
        "交货日期",
        "超额说明",
        "备注",
    ]
    sample_row = [
        "2026-WZ-089",
        "sales",
        "HRB400E 螺纹钢",
        100,
        "吨",
        3800,
        datetime.now(SHANGHAI_TZ).date().isoformat(),
        "",
        "示例行（可修改或删除后填入真实数据）",
    ]

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="Microsoft YaHei", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Microsoft YaHei", size=10)
    thin = Side(style="thin", color="D0D7DE")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    ws.row_dimensions[1].height = 28

    ws.append(sample_row)
    ws.row_dimensions[2].height = 22
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=2, column=col_idx)
        cell.font = body_font
        cell.border = border
        cell.alignment = Alignment(horizontal="center" if col_idx <= 7 else "left", vertical="center")

    for idx, width in enumerate([18, 12, 22, 12, 10, 16, 15, 24, 34], start=1):
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _parse_decimal(val: Any) -> Optional[Decimal]:
    if val is None or str(val).strip() == "":
        return None
    try:
        return Decimal(str(val).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        return None


def _parse_date_str(val: Any) -> Optional[str]:
    if val is None or str(val).strip() == "":
        return None
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    raw = str(val).strip().replace("/", "-")
    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError:
        return None


async def _validate_single_row(
    row_dict: dict[str, Any],
    contracts_by_no: dict[str, Contract],
    all_contracts_by_no: dict[str, Contract],
    materials_list: list[Material],
    materials_by_code: dict[str, Material],
    current_user: SysUser,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    contract_no = (row_dict.get("contract_no") or "").strip()
    order_type = (row_dict.get("order_type") or "sales").strip() or "sales"
    raw_material = (row_dict.get("raw_material_text") or "").strip()
    qty = _parse_decimal(row_dict.get("quantity"))
    unit = (row_dict.get("unit") or "吨").strip() or "吨"
    price = _parse_decimal(row_dict.get("tax_price"))
    delivery_date_str = _parse_date_str(row_dict.get("delivery_date"))
    over_quota_reason = (row_dict.get("over_quota_reason") or "").strip() or None
    remark = (row_dict.get("remark") or "").strip() or None

    # 1. Contract & department check
    contract = contracts_by_no.get(contract_no) if contract_no else None
    if not contract_no:
        errors.append("缺少合同编号")
    elif contract is None:
        other = all_contracts_by_no.get(contract_no)
        if other is not None and current_user.role != "admin":
            errors.append(f"无权跨部门使用合同 {contract_no}（归属部门：{other.dept_id}）")
        else:
            errors.append(f"合同编号 {contract_no} 不存在")
    else:
        order_type = contract.contract_type

    # 2. Material standardization
    std_code = None
    std_name = None
    is_corrected = False
    matched_mat: Optional[Material] = None
    if not raw_material:
        errors.append("缺少物料名称")
    else:
        mat_res = await match_material(raw_material, materials_list)
        if mat_res.matched and mat_res.std_code:
            std_code = mat_res.std_code
            std_name = mat_res.std_name
            is_corrected = mat_res.is_corrected
            matched_mat = materials_by_code.get(std_code)
            if matched_mat and unit != matched_mat.unit:
                warnings.append(f"单位（{unit}）与标准单位（{matched_mat.unit}）不一致")
        else:
            errors.append(f"未能匹配标准物料：{raw_material}")

    # 3. Quantity & price checks
    if qty is None or qty <= Decimal("0"):
        errors.append("数量缺失或必须大于 0")
    if price is None or price <= Decimal("0"):
        errors.append("缺少含税单价")

    line_amount = Decimal("0.00")
    if qty is not None and qty > Decimal("0") and price is not None and price > Decimal("0"):
        line_amount = (qty * price).quantize(Decimal("0.01"))
        if matched_mat is not None and matched_mat.fair_price > Decimal("0"):
            dev_pct = abs(price - matched_mat.fair_price) / matched_mat.fair_price * Decimal("100")
            tol = matched_mat.price_tolerance_pct or Decimal("15.00")
            if dev_pct > tol:
                warnings.append(f"含税单价偏离公允价 {dev_pct:.1f}%（阈值 {tol}%）")

    # 4. Delivery date check
    today = datetime.now(SHANGHAI_TZ).date()
    if delivery_date_str is None:
        errors.append("缺少有效交货日期")
    else:
        dt = date.fromisoformat(delivery_date_str)
        if dt < today:
            warnings.append(f"交货日期（{delivery_date_str}）早于今天")

    # 5. Quota check
    is_over_quota = False
    over_quota_amount = Decimal("0.00")
    if contract is not None and line_amount > Decimal("0"):
        rem_amt = contract.remaining_amount
        rem_cnt = contract.remaining_order_count
        if line_amount > rem_amt or rem_cnt <= 0:
            is_over_quota = True
            over_quota_amount = max(Decimal("0.00"), line_amount - rem_amt).quantize(
                Decimal("0.01")
            )
            if not over_quota_reason:
                errors.append(
                    f"订单金额 ¥{line_amount:,.2f} 超出合同剩余额度 ¥{rem_amt:,.2f}，请补充超额说明"
                )
            else:
                warnings.append(
                    f"超出合同剩余额度 ¥{over_quota_amount:,.2f}，提交后将流转至待特批"
                )

    if row_dict.get("submitted_order_no"):
        row_status = "submitted"
        can_submit = False
    elif errors:
        row_status = "error"
        can_submit = False
    elif warnings:
        row_status = "warning"
        can_submit = True
    else:
        row_status = "valid"
        can_submit = True

    return {
        "row_id": int(row_dict["row_id"]),
        "row_number": int(row_dict["row_number"]),
        "status": row_status,
        "can_submit": can_submit,
        "contract_no": contract_no or None,
        "order_type": order_type,
        "project_name": contract.project_name if contract else None,
        "counterparty": contract.counterparty if contract else None,
        "raw_material_text": raw_material or None,
        "std_code": std_code,
        "std_name": std_name,
        "is_corrected": is_corrected,
        "quantity": str(qty) if qty is not None else None,
        "unit": unit,
        "tax_price": str(price) if price is not None else None,
        "line_amount": str(line_amount),
        "delivery_date": delivery_date_str,
        "is_over_quota": is_over_quota,
        "over_quota_amount": str(over_quota_amount),
        "over_quota_reason": over_quota_reason,
        "remark": remark,
        "errors": errors,
        "warnings": warnings,
        "submitted_order_id": row_dict.get("submitted_order_id"),
        "submitted_order_no": row_dict.get("submitted_order_no"),
        "order_status": row_dict.get("order_status"),
    }


def _compute_summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "total_rows": len(rows),
        "valid_rows": sum(1 for r in rows if r["status"] == "valid"),
        "warning_rows": sum(1 for r in rows if r["status"] == "warning"),
        "error_rows": sum(1 for r in rows if r["status"] == "error"),
        "submitted_rows": sum(1 for r in rows if r["status"] == "submitted"),
    }


def build_batch_task_response(task: ParseTask) -> BatchTaskResponse:
    data = task.extracted_result or {}
    summary_raw = data.get("summary") or {}
    rows_raw = data.get("rows") or []
    return BatchTaskResponse(
        batch_id=task.id,
        status=task.status,
        original_filename=task.original_filename,
        file_sha256=task.file_sha256,
        summary=BatchSummary(**summary_raw) if summary_raw else BatchSummary(),
        rows=[BatchRowResult(**r) for r in rows_raw],
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


async def parse_and_validate_excel(
    db: AsyncSession,
    task: ParseTask,
    file_bytes: bytes,
    current_user: SysUser,
) -> BatchTaskResponse:
    wb = load_workbook(io.BytesIO(file_bytes), data_only=True)
    ws = wb.active

    raw_headers = [str(cell.value or "").strip() for cell in ws[1]]
    col_map: dict[int, str] = {}
    for idx, h in enumerate(raw_headers):
        mapped = HEADER_ALIASES.get(h)
        if mapped:
            col_map[idx] = mapped

    if "contract_no" not in col_map.values() or "raw_material_text" not in col_map.values():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Excel 表头格式不正确，至少需包含“合同编号”与“物料名称/俗称”列",
        )

    all_contracts = (await db.execute(select(Contract))).scalars().all()
    all_contracts_by_no = {c.contract_no: c for c in all_contracts}
    contracts_by_no = (
        all_contracts_by_no
        if current_user.role == "admin"
        else {c.contract_no: c for c in all_contracts if c.dept_id == current_user.dept_id}
    )
    materials_list, materials_by_code = await load_materials_map(db)

    raw_rows: list[dict[str, Any]] = []
    for excel_row_num, row_values in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if all(v is None or str(v).strip() == "" for v in row_values):
            continue
        item: dict[str, Any] = {
            "row_id": len(raw_rows) + 1,
            "row_number": excel_row_num,
        }
        for col_idx, field_name in col_map.items():
            if col_idx < len(row_values):
                item[field_name] = row_values[col_idx]
        raw_rows.append(item)

    if not raw_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Excel 文件中没有有效的数据行",
        )

    validated_rows = await asyncio.gather(
        *[
            _validate_single_row(
                r,
                contracts_by_no,
                all_contracts_by_no,
                materials_list,
                materials_by_code,
                current_user,
            )
            for r in raw_rows
        ]
    )

    summary = _compute_summary(validated_rows)
    task.extracted_result = {"summary": summary, "rows": validated_rows}
    task.status = "completed"
    flag_modified(task, "extracted_result")

    await record_audit_log(
        db,
        operator=current_user,
        action="batch.upload",
        file_sha256=task.file_sha256,
        detail={
            "batch_id": str(task.id),
            "filename": task.original_filename,
            "summary": summary,
        },
    )
    await db.commit()
    await db.refresh(task)
    return build_batch_task_response(task)


async def update_batch_row(
    db: AsyncSession,
    task: ParseTask,
    row_id: int,
    patch: BatchRowPatchRequest,
    current_user: SysUser,
) -> BatchTaskResponse:
    assert_dept_access(current_user, task.dept_id, "批量导入任务")
    data = dict(task.extracted_result or {})
    rows = [dict(r) for r in data.get("rows") or []]
    target_idx = next((i for i, r in enumerate(rows) if int(r["row_id"]) == row_id), None)
    if target_idx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"行号 {row_id} 不存在")

    target_row = rows[target_idx]
    if target_row.get("status") == "submitted":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="该行已提交生成正式订单，不可修改"
        )

    fields_set = patch.model_fields_set
    for field_name in (
        "contract_no",
        "order_type",
        "raw_material_text",
        "quantity",
        "unit",
        "tax_price",
        "delivery_date",
        "over_quota_reason",
        "remark",
    ):
        if field_name in fields_set:
            val = getattr(patch, field_name)
            if isinstance(val, date):
                target_row[field_name] = val.isoformat()
            elif isinstance(val, Decimal):
                target_row[field_name] = str(val)
            else:
                target_row[field_name] = val

    all_contracts = (await db.execute(select(Contract))).scalars().all()
    all_contracts_by_no = {c.contract_no: c for c in all_contracts}
    contracts_by_no = (
        all_contracts_by_no
        if current_user.role == "admin"
        else {c.contract_no: c for c in all_contracts if c.dept_id == current_user.dept_id}
    )
    materials_list, materials_by_code = await load_materials_map(db)

    revalidated = await _validate_single_row(
        target_row,
        contracts_by_no,
        all_contracts_by_no,
        materials_list,
        materials_by_code,
        current_user,
    )
    rows[target_idx] = revalidated
    summary = _compute_summary(rows)
    task.extracted_result = {"summary": summary, "rows": rows}
    flag_modified(task, "extracted_result")
    await db.commit()
    await db.refresh(task)
    return build_batch_task_response(task)


async def _submit_one_batch_row(
    task_id: uuid.UUID,
    file_sha256: str,
    row: dict[str, Any],
    user_id: uuid.UUID,
) -> dict[str, Any]:
    row_copy = dict(row)
    async with AsyncSessionLocal() as row_db:
        user = (
            await row_db.execute(select(SysUser).where(SysUser.id == user_id))
        ).scalar_one()
        contract = (
            await row_db.execute(
                select(Contract).where(Contract.contract_no == row_copy["contract_no"])
            )
        ).scalar_one_or_none()
        if contract is None:
            row_copy["errors"] = [f"合同 {row_copy['contract_no']} 不存在"]
            row_copy["status"] = "error"
            row_copy["can_submit"] = False
            return row_copy

        _, materials_by_code = await load_materials_map(row_db)
        mat = materials_by_code.get(row_copy.get("std_code") or "")

        qty = Decimal(str(row_copy["quantity"]))
        price = Decimal(str(row_copy["tax_price"]))
        line_amt = (qty * price).quantize(Decimal("0.01"))
        delivery_dt = (
            date.fromisoformat(row_copy["delivery_date"])
            if row_copy.get("delivery_date")
            else datetime.now(SHANGHAI_TZ).date()
        )

        draft = Order(
            order_type=contract.contract_type,
            status="draft",
            source_type="excel",
            source_task_id=task_id,
            creator_id=user.id,
            operator_name=user.full_name,
            dept_id=user.dept_id,
            dept_name=user.dept_name,
            delivery_date=delivery_dt,
            over_quota_reason=row_copy.get("over_quota_reason"),
            remark=row_copy.get("remark"),
        )
        apply_order_defaults_and_contract(draft, user, contract)
        row_db.add(draft)
        await row_db.flush()
        await row_db.refresh(draft, attribute_names=["items"])

        draft.items.append(
            OrderItem(
                line_no=1,
                material_id=mat.id if mat else None,
                std_code=row_copy.get("std_code"),
                std_name=row_copy.get("std_name") or row_copy.get("raw_material_text"),
                spec=mat.spec if mat else None,
                raw_material_text=row_copy.get("raw_material_text"),
                is_corrected=bool(row_copy.get("is_corrected", False)),
                quantity=qty,
                unit=row_copy.get("unit") or "吨",
                tax_price=price,
                line_amount=line_amt,
            )
        )
        evaluate_order_draft(draft, contract, materials_by_code)
        # Commit draft before submit_draft so INSERT's FK ShareLock on contracts is released,
        # avoiding lock-upgrade deadlocks across concurrent rows sharing the same contract.
        await row_db.commit()

        try:
            detail = await submit_draft(
                row_db,
                draft.id,
                f"batch:{task_id}:row:{row_copy['row_id']}",
                user,
                over_quota_reason=row_copy.get("over_quota_reason"),
                remark=row_copy.get("remark"),
                raw_input_text=f"Excel批量导入行{row_copy['row_number']}: {row_copy.get('contract_no')} {row_copy.get('raw_material_text')}",
                file_sha256=file_sha256,
            )
            row_copy["status"] = "submitted"
            row_copy["can_submit"] = False
            row_copy["submitted_order_id"] = str(detail.id)
            row_copy["submitted_order_no"] = detail.order_no
            row_copy["order_status"] = detail.status
            row_copy["errors"] = []
        except HTTPException as exc:
            await row_db.rollback()
            row_copy["status"] = "error"
            row_copy["can_submit"] = False
            row_copy["errors"] = [str(exc.detail)]
        return row_copy


async def submit_batch_rows(
    db: AsyncSession,
    task: ParseTask,
    row_ids: Optional[list[int]],
    current_user: SysUser,
) -> BatchTaskResponse:
    assert_dept_access(current_user, task.dept_id, "批量导入任务")
    data = dict(task.extracted_result or {})
    rows = [dict(r) for r in data.get("rows") or []]
    if not rows:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="没有可提交的行数据")

    target_id_set = set(row_ids) if row_ids is not None else {int(r["row_id"]) for r in rows}
    to_submit = [
        r
        for r in rows
        if int(r["row_id"]) in target_id_set and r.get("can_submit") and r.get("status") != "submitted"
    ]
    if not to_submit:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="所选行中没有校验通过且未提交的有效数据，请先修复异常行",
        )

    results = await asyncio.gather(
        *[
            _submit_one_batch_row(task.id, task.file_sha256, r, current_user.id)
            for r in to_submit
        ]
    )
    res_by_id = {int(r["row_id"]): r for r in results}

    updated_rows = [res_by_id.get(int(r["row_id"]), r) for r in rows]
    summary = _compute_summary(updated_rows)
    task.extracted_result = {"summary": summary, "rows": updated_rows}
    flag_modified(task, "extracted_result")
    await db.commit()
    await db.refresh(task)
    return build_batch_task_response(task)
