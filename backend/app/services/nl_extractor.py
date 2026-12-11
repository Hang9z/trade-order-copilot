import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.adapters.llm_client import llm_client
from app.adapters.mineru_client import is_mock_ai_enabled
from app.api.deps import assert_dept_access
from app.models.chat import ChatMessage, ChatSession
from app.models.contract import Contract
from app.models.material import Material
from app.models.order import Order, OrderItem
from app.models.user import SysUser
from app.schemas.chat import ChatMessageResponse, ChatSessionResponse, ChatTurnResponse
from app.schemas.order import OrderDetailResponse
from app.services.audit_service import record_audit_log
from app.services.material_matcher import match_material
from app.services.order_engine import (
    apply_order_defaults_and_contract,
    load_materials_map,
    load_order_detail,
)
from app.services.quota_engine import SHANGHAI_TZ, evaluate_order_draft

NL_SCHEMA: dict[str, Any] = {
    "title": "nl_order_extraction",
    "type": "object",
    "properties": {
        "contract_no": {"type": ["string", "null"]},
        "delivery_date": {"type": ["string", "null"]},
        "delivery_address": {"type": ["string", "null"]},
        "tax_price_override": {"type": ["number", "null"]},
        "explicit_missing_price": {"type": "boolean"},
        "over_quota_reason": {"type": ["string", "null"]},
        "items": {"type": "array"},
    },
    "required": ["contract_no", "delivery_date", "items"],
}

FIELD_LABEL_MAP = {
    "contract_no": "合同编号",
    "items": "物资明细",
    "std_code": "标准物料编码",
    "quantity": "采购/销售数量",
    "tax_price": "含税单价",
    "delivery_date": "交货日期",
}


async def build_session_response(
    db: AsyncSession, session: ChatSession
) -> ChatSessionResponse:
    draft_detail: Optional[OrderDetailResponse] = None
    if session.draft_order_id is not None:
        draft_order = (
            await db.execute(
                select(Order)
                .options(selectinload(Order.items))
                .where(Order.id == session.draft_order_id)
            )
        ).scalar_one_or_none()
        if draft_order is not None:
            draft_detail = await load_order_detail(db, draft_order)

    return ChatSessionResponse(
        id=session.id,
        user_id=session.user_id,
        dept_id=session.dept_id,
        title=session.title,
        draft_order_id=session.draft_order_id,
        status=session.status,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=[ChatMessageResponse.model_validate(m) for m in session.messages],
        draft=draft_detail,
    )


def _format_assistant_reply(
    draft: OrderDetailResponse,
    corrected_items: list[str],
) -> str:
    lines: list[str] = []
    if draft.contract_no:
        lines.append(
            f"已关联合同 **{draft.contract_no}**（{draft.counterparty or ''}｜{draft.project_name or ''}），"
            f"并自动补全固定业务属性（{draft.biz_name} / {draft.purchase_mode} / {draft.biz_tag}）。"
        )
    else:
        lines.append("已记录您的提单需求，但暂未识别到有效合同编号。")

    if corrected_items:
        lines.append("物料自动标准化：" + "；".join(corrected_items) + "。")

    if draft.items:
        item_desc = "；".join(
            f"{it.std_name or it.raw_material_text}（{it.std_code or '待匹配'}）"
            f"{it.quantity}{it.unit}，含税单价 "
            f"{f'¥{it.tax_price}' if it.tax_price is not None else '待补充'}"
            for it in draft.items
        )
        lines.append(f"当前明细：{item_desc}；订单总金额：¥{draft.total_amount:,.2f}。")

    if draft.contract_quota is not None:
        lines.append(
            f"合同剩余可用额度：¥{draft.contract_quota.remaining_amount:,.2f}，"
            f"剩余可下单数：{draft.contract_quota.remaining_order_count} 笔。"
        )

    if draft.is_over_quota:
        lines.append(
            f"⚠️ 触发超额预警：本次金额超出剩余额度 ¥{draft.over_quota_amount:,.2f}，"
            "提交前请补充“超额特批说明”（将自动流转至待特批）。"
        )

    if draft.missing_fields:
        missing_labels = [FIELD_LABEL_MAP.get(f, f) for f in draft.missing_fields]
        lines.append(f"请继续补充以下必填信息：{ '、'.join(missing_labels) }。")
    elif draft.field_warnings:
        warn_msgs = [w.get("message", "") for w in draft.field_warnings if w.get("message")]
        if warn_msgs:
            lines.append("风险提示：" + "；".join(warn_msgs))
    else:
        lines.append("草稿要素齐全且风控核验通过，您可以直接在右侧预览区确认并一键提交。")

    return "\n".join(lines)


async def process_chat_turn(
    db: AsyncSession,
    session: ChatSession,
    user_content: str,
    current_user: SysUser,
) -> ChatTurnResponse:
    assert_dept_access(current_user, session.dept_id, "对话会话")
    cleaned_text = user_content.strip()

    # 1. Persist incoming user message
    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=cleaned_text,
        metadata_json={},
    )
    db.add(user_msg)
    await db.flush()

    # 2. Load department contracts & standard materials
    contracts_stmt = select(Contract)
    if current_user.role != "admin":
        contracts_stmt = contracts_stmt.where(Contract.dept_id == current_user.dept_id)
    dept_contracts = (await db.execute(contracts_stmt)).scalars().all()
    contracts_by_no = {c.contract_no: c for c in dept_contracts}

    materials_list, materials_by_code = await load_materials_map(db)

    # 3. Call LLM extractor (or deterministic mock)
    ref_today = datetime.now(SHANGHAI_TZ).date()
    use_mock = await is_mock_ai_enabled(db)

    history_lines = [f"{m.role}: {m.content}" for m in session.messages[-8:]]
    history_lines.append(f"user: {cleaned_text}")
    combined_prompt = "\n".join(history_lines)

    extracted = await llm_client.structured_extract(
        system_prompt="你是商贸提单助手，请根据多轮对话上下文抽取订单 JSON 要素。",
        user_prompt=combined_prompt,
        response_schema=NL_SCHEMA,
        context={
            "task": "nl_extract",
            "latest_message": cleaned_text,
            "reference_date": ref_today.isoformat(),
            "contracts": [
                {
                    "contract_no": c.contract_no,
                    "counterparty": c.counterparty,
                    "project_name": c.project_name,
                }
                for c in dept_contracts
            ],
            "materials": [
                {
                    "std_code": m.std_code,
                    "std_name": m.std_name,
                    "aliases": list(m.aliases or []),
                }
                for m in materials_list
            ],
        },
        force_mock=use_mock,
    )

    # 4. Load or create draft Order linked to this session
    draft_order: Optional[Order] = None
    if session.draft_order_id is not None:
        draft_order = (
            await db.execute(
                select(Order)
                .options(selectinload(Order.items))
                .where(Order.id == session.draft_order_id)
            )
        ).scalar_one_or_none()
        if draft_order is not None and draft_order.order_no is not None:
            # Previous draft already submitted -> start a fresh draft for the new request
            draft_order = None

    if draft_order is None:
        draft_order = Order(
            order_type="sales",
            status="draft",
            source_type="chat",
            creator_id=current_user.id,
            operator_name=current_user.full_name,
            dept_id=current_user.dept_id,
            dept_name=current_user.dept_name,
        )
        db.add(draft_order)
        await db.flush()
        session.draft_order_id = draft_order.id
        # Ensure items collection is loaded
        await db.refresh(draft_order, attribute_names=["items"])

    # 5. Resolve contract (and enforce cross-dept 403 if another dept's contract is named)
    contract: Optional[Contract] = None
    extracted_contract_no = extracted.get("contract_no")
    if extracted_contract_no:
        contract = contracts_by_no.get(extracted_contract_no)
        if contract is None:
            other_contract = (
                await db.execute(
                    select(Contract).where(Contract.contract_no == extracted_contract_no)
                )
            ).scalar_one_or_none()
            if other_contract is not None:
                assert_dept_access(current_user, other_contract.dept_id, "合同")
                contract = other_contract
    elif draft_order.contract_id is not None:
        contract = (
            await db.execute(select(Contract).where(Contract.id == draft_order.contract_id))
        ).scalar_one_or_none()

    if extracted.get("delivery_address"):
        draft_order.delivery_address = extracted["delivery_address"]

    if extracted.get("delivery_date"):
        try:
            draft_order.delivery_date = date.fromisoformat(extracted["delivery_date"])
        except ValueError:
            pass

    if extracted.get("over_quota_reason"):
        draft_order.over_quota_reason = extracted["over_quota_reason"]

    apply_order_defaults_and_contract(draft_order, current_user, contract)

    # 6. Merge/update items & standardize materials
    corrected_notes: list[str] = []
    extracted_items = extracted.get("items") or []
    explicit_missing_price = bool(extracted.get("explicit_missing_price"))
    tax_price_override = extracted.get("tax_price_override")

    if extracted_items:
        has_full_item = any(it.get("quantity") is not None for it in extracted_items)
        if has_full_item:
            draft_order.items.clear()
            await db.flush()
            for idx, it in enumerate(extracted_items, start=1):
                raw_mat = str(it.get("raw_material_text") or "").strip()
                match_res = await match_material(raw_mat, materials_list)
                mat: Optional[Material] = (
                    materials_by_code.get(match_res.std_code)
                    if match_res.matched and match_res.std_code
                    else None
                )
                qty = Decimal(str(it.get("quantity") or 0))
                raw_price = it.get("tax_price")
                if raw_price is not None:
                    price: Optional[Decimal] = Decimal(str(raw_price))
                elif explicit_missing_price or it.get("explicit_missing_price"):
                    price = None
                elif mat is not None:
                    # Auto-apply contract/standard fair price when user didn't mark price TBD
                    price = mat.fair_price
                else:
                    price = None

                line_amt = (
                    (qty * price).quantize(Decimal("0.01"))
                    if price is not None and price > Decimal("0")
                    else Decimal("0.00")
                )
                draft_order.items.append(
                    OrderItem(
                        line_no=idx,
                        material_id=mat.id if mat else None,
                        std_code=match_res.std_code,
                        std_name=match_res.std_name or raw_mat,
                        spec=match_res.brand_spec,
                        raw_material_text=raw_mat,
                        is_corrected=match_res.is_corrected,
                        quantity=qty,
                        unit=str(it.get("unit") or (mat.unit if mat else "吨")),
                        tax_price=price,
                        line_amount=line_amt,
                    )
                )
                if match_res.matched and match_res.is_corrected:
                    corrected_notes.append(
                        f"「{raw_mat}」已映射为标准物料「{match_res.std_name}」（{match_res.std_code}）"
                    )
    elif tax_price_override is not None and draft_order.items:
        for item in draft_order.items:
            item.tax_price = Decimal(str(tax_price_override))

    if explicit_missing_price and tax_price_override is None and draft_order.items:
        for item in draft_order.items:
            item.tax_price = None

    # 7. Evaluate quota, missing fields, and warnings
    evaluate_order_draft(draft_order, contract, materials_by_code, today=ref_today)

    if session.title == "新提单会话" and len(cleaned_text) > 0:
        session.title = cleaned_text[:40] + ("..." if len(cleaned_text) > 40 else "")

    await db.flush()
    draft_detail = await load_order_detail(db, draft_order)

    # 8. Persist assistant reply & audit log
    reply_text = _format_assistant_reply(draft_detail, corrected_notes)
    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=reply_text,
        metadata_json={
            "draft_order_id": str(draft_order.id),
            "missing_fields": draft_detail.missing_fields,
            "is_over_quota": draft_detail.is_over_quota,
        },
    )
    db.add(assistant_msg)

    await record_audit_log(
        db,
        operator=current_user,
        action="chat.extract",
        target_order=draft_order,
        raw_input_text=cleaned_text,
        over_quota_flag=draft_order.is_over_quota,
        detail={
            "session_id": str(session.id),
            "contract_no": draft_order.contract_no,
            "missing_fields": draft_detail.missing_fields,
        },
    )
    await db.commit()

    refreshed_session = (
        await db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.id == session.id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    session_resp = await build_session_response(db, refreshed_session)
    return ChatTurnResponse(
        session=session_resp,
        assistant_message=ChatMessageResponse.model_validate(assistant_msg),
        draft=draft_detail,
    )
