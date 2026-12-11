import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.audit import AuditLog
from app.models.contract import Contract
from app.models.material import Material
from app.models.order import Order, OrderItem
from app.models.system_config import SystemConfig
from app.models.user import SysUser
from app.schemas.admin import (
    AdminContractCreate,
    AdminContractUpdate,
    AdminMaterialCreate,
    AdminMaterialUpdate,
    DemoResetResponse,
    SystemConfigBatchUpdateRequest,
    SystemConfigItemResponse,
)
from app.schemas.audit import AuditLogResponse
from app.schemas.common import ApiResponse, PaginatedData
from app.schemas.contract import ContractResponse
from app.schemas.material import MaterialResponse
from app.services.audit_service import record_audit_log
from scripts.generate_demo_assets import DEMO_ASSETS_DIR, main as generate_assets_main
from scripts.seed_demo_data import SYSTEM_CONFIGS_DATA, seed_data

router = APIRouter(
    prefix="/admin",
    tags=["系统管理与治理"],
    dependencies=[Depends(require_roles("admin"))],
)

SENSITIVE_KEY_TOKENS = ("api_key", "secret", "token", "password")
DEMO_ASSET_MIME = {
    "demo_delivery_note_cement.png": "image/png",
    "demo_batch_orders.xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _is_sensitive_key(key_name: str) -> bool:
    lower = key_name.lower()
    return any(tok in lower for tok in SENSITIVE_KEY_TOKENS)


def _mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "****"
    return f"{value[:4]}****{value[-4:]}"


def _mask_config_dict(raw: dict[str, Any]) -> dict[str, Any]:
    masked: dict[str, Any] = {}
    for k, v in raw.items():
        if isinstance(v, dict):
            masked[k] = _mask_config_dict(v)
        elif isinstance(v, str) and _is_sensitive_key(k):
            masked[k] = _mask_secret(v)
        else:
            masked[k] = v
    return masked


def _merge_config_preserving_secrets(
    incoming: dict[str, Any], existing: dict[str, Any]
) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for k, v in incoming.items():
        prev_v = existing.get(k)
        if isinstance(v, dict) and isinstance(prev_v, dict):
            merged[k] = _merge_config_preserving_secrets(v, prev_v)
        elif (
            isinstance(v, str)
            and _is_sensitive_key(k)
            and "****" in v
            and isinstance(prev_v, str)
        ):
            merged[k] = prev_v
        else:
            merged[k] = v
    return merged


# ---------------------------------------------------------------------------
# Contracts CRUD
# ---------------------------------------------------------------------------
@router.get(
    "/contracts",
    response_model=ApiResponse[list[ContractResponse]],
    summary="管理员查询全量合同台账",
)
async def admin_list_contracts(
    dept_id: Optional[str] = Query(default=None),
    contract_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    keyword: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[list[ContractResponse]]:
    filters = []
    if dept_id:
        filters.append(Contract.dept_id == dept_id)
    if contract_type:
        filters.append(Contract.contract_type == contract_type)
    if status_filter:
        filters.append(Contract.status == status_filter)
    if keyword:
        pat = f"%{keyword.strip()}%"
        filters.append(
            or_(
                Contract.contract_no.ilike(pat),
                Contract.counterparty.ilike(pat),
                Contract.project_name.ilike(pat),
            )
        )
    rows = (
        await db.execute(select(Contract).where(*filters).order_by(Contract.contract_no.asc()))
    ).scalars().all()
    return ApiResponse(
        message="查询成功",
        data=[ContractResponse.model_validate(r) for r in rows],
    )


@router.post(
    "/contracts",
    response_model=ApiResponse[ContractResponse],
    summary="管理员新增商贸合同",
)
async def admin_create_contract(
    payload: AdminContractCreate,
    current_user: SysUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ContractResponse]:
    existing = (
        await db.execute(
            select(Contract).where(Contract.contract_no == payload.contract_no.strip())
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"合同编号 {payload.contract_no} 已存在",
        )

    contract = Contract(**payload.model_dump())
    contract.contract_no = contract.contract_no.strip()
    db.add(contract)
    await db.flush()

    await record_audit_log(
        db,
        operator=current_user,
        action="admin.contract.create",
        detail={"contract_no": contract.contract_no, "dept_id": contract.dept_id},
    )
    await db.commit()
    await db.refresh(contract)
    return ApiResponse(message="合同创建成功", data=ContractResponse.model_validate(contract))


@router.put(
    "/contracts/{contract_id}",
    response_model=ApiResponse[ContractResponse],
    summary="管理员更新合同信息或调整履约额度",
)
async def admin_update_contract(
    contract_id: uuid.UUID,
    payload: AdminContractUpdate,
    current_user: SysUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ContractResponse]:
    contract = (
        await db.execute(select(Contract).where(Contract.id == contract_id))
    ).scalar_one_or_none()
    if contract is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="合同不存在")

    updates = payload.model_dump(exclude_unset=True)
    for field_name, val in updates.items():
        setattr(contract, field_name, val)

    await record_audit_log(
        db,
        operator=current_user,
        action="admin.contract.update",
        detail={
            "contract_no": contract.contract_no,
            "updated_fields": list(updates.keys()),
        },
    )
    await db.commit()
    await db.refresh(contract)
    return ApiResponse(message="合同更新成功", data=ContractResponse.model_validate(contract))


@router.delete(
    "/contracts/{contract_id}",
    response_model=ApiResponse[dict[str, str]],
    summary="管理员删除合同",
)
async def admin_delete_contract(
    contract_id: uuid.UUID,
    current_user: SysUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[dict[str, str]]:
    contract = (
        await db.execute(select(Contract).where(Contract.id == contract_id))
    ).scalar_one_or_none()
    if contract is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="合同不存在")

    linked_order = (
        await db.execute(select(Order.id).where(Order.contract_id == contract_id).limit(1))
    ).scalar_one_or_none()
    if linked_order is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该合同已关联订单，禁止删除（可改为停用状态）",
        )

    contract_no = contract.contract_no
    await db.delete(contract)
    await record_audit_log(
        db,
        operator=current_user,
        action="admin.contract.delete",
        detail={"contract_no": contract_no},
    )
    await db.commit()
    return ApiResponse(message="合同已删除", data={"contract_no": contract_no})


# ---------------------------------------------------------------------------
# Materials CRUD
# ---------------------------------------------------------------------------
@router.get(
    "/materials",
    response_model=ApiResponse[list[MaterialResponse]],
    summary="管理员查询标准物料编码字典",
)
async def admin_list_materials(
    keyword: Optional[str] = Query(default=None),
    include_inactive: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[list[MaterialResponse]]:
    stmt = select(Material)
    if not include_inactive:
        stmt = stmt.where(Material.is_active.is_(True))
    rows = (await db.execute(stmt.order_by(Material.std_code.asc()))).scalars().all()
    if keyword:
        kw = keyword.strip().lower()
        rows = [
            m
            for m in rows
            if kw in m.std_code.lower()
            or kw in m.std_name.lower()
            or kw in m.spec.lower()
            or any(kw in a.lower() for a in (m.aliases or []))
        ]
    return ApiResponse(
        message="查询成功",
        data=[MaterialResponse.model_validate(r) for r in rows],
    )


@router.post(
    "/materials",
    response_model=ApiResponse[MaterialResponse],
    summary="管理员新增标准物料及俗称别名",
)
async def admin_create_material(
    payload: AdminMaterialCreate,
    current_user: SysUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[MaterialResponse]:
    existing = (
        await db.execute(select(Material).where(Material.std_code == payload.std_code.strip()))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"标准物料编码 {payload.std_code} 已存在",
        )

    data = payload.model_dump()
    data["std_code"] = data["std_code"].strip()
    data["aliases"] = [a.strip() for a in data.get("aliases", []) if a and a.strip()]
    material = Material(**data)
    db.add(material)
    await db.flush()

    await record_audit_log(
        db,
        operator=current_user,
        action="admin.material.create",
        detail={"std_code": material.std_code, "aliases": material.aliases},
    )
    await db.commit()
    await db.refresh(material)
    return ApiResponse(message="物料创建成功", data=MaterialResponse.model_validate(material))


@router.put(
    "/materials/{material_id}",
    response_model=ApiResponse[MaterialResponse],
    summary="管理员更新标准物料与俗称映射（即时生效）",
)
async def admin_update_material(
    material_id: uuid.UUID,
    payload: AdminMaterialUpdate,
    current_user: SysUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[MaterialResponse]:
    material = (
        await db.execute(select(Material).where(Material.id == material_id))
    ).scalar_one_or_none()
    if material is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="物料不存在")

    updates = payload.model_dump(exclude_unset=True)
    if "aliases" in updates and updates["aliases"] is not None:
        seen: set[str] = set()
        cleaned_aliases: list[str] = []
        for alias in updates["aliases"]:
            a = alias.strip()
            if a and a not in seen:
                seen.add(a)
                cleaned_aliases.append(a)
        updates["aliases"] = cleaned_aliases

    for field_name, val in updates.items():
        setattr(material, field_name, val)

    await record_audit_log(
        db,
        operator=current_user,
        action="admin.material.update",
        detail={
            "std_code": material.std_code,
            "updated_fields": list(updates.keys()),
            "aliases": material.aliases,
        },
    )
    await db.commit()
    await db.refresh(material)
    return ApiResponse(message="物料更新成功", data=MaterialResponse.model_validate(material))


@router.delete(
    "/materials/{material_id}",
    response_model=ApiResponse[dict[str, str]],
    summary="管理员删除标准物料",
)
async def admin_delete_material(
    material_id: uuid.UUID,
    current_user: SysUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[dict[str, str]]:
    material = (
        await db.execute(select(Material).where(Material.id == material_id))
    ).scalar_one_or_none()
    if material is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="物料不存在")

    linked_item = (
        await db.execute(
            select(OrderItem.id).where(OrderItem.material_id == material_id).limit(1)
        )
    ).scalar_one_or_none()
    if linked_item is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该物料已被历史订单引用，请改用停用操作",
        )

    std_code = material.std_code
    await db.delete(material)
    await record_audit_log(
        db,
        operator=current_user,
        action="admin.material.delete",
        detail={"std_code": std_code},
    )
    await db.commit()
    return ApiResponse(message="物料已删除", data={"std_code": std_code})


# ---------------------------------------------------------------------------
# System Configs (with secret masking)
# ---------------------------------------------------------------------------
async def _ensure_default_configs(db: AsyncSession, admin_user: SysUser) -> list[SystemConfig]:
    existing_rows = (
        await db.execute(select(SystemConfig).order_by(SystemConfig.config_key.asc()))
    ).scalars().all()
    existing_map = {r.config_key: r for r in existing_rows}
    added = False
    for cfg in SYSTEM_CONFIGS_DATA:
        if cfg["config_key"] not in existing_map:
            row = SystemConfig(
                config_key=cfg["config_key"],
                config_value=cfg["config_value"],
                category=cfg["category"],
                description=cfg["description"],
                updated_by=admin_user.id,
            )
            db.add(row)
            existing_map[cfg["config_key"]] = row
            added = True
    if added:
        await db.commit()
    rows = (
        await db.execute(select(SystemConfig).order_by(SystemConfig.config_key.asc()))
    ).scalars().all()
    return list(rows)


def _to_masked_config_response(cfg: SystemConfig) -> SystemConfigItemResponse:
    return SystemConfigItemResponse(
        id=cfg.id,
        config_key=cfg.config_key,
        config_value=_mask_config_dict(cfg.config_value or {}),
        category=cfg.category,
        description=cfg.description,
        updated_at=cfg.updated_at,
    )


@router.get(
    "/configs",
    response_model=ApiResponse[list[SystemConfigItemResponse]],
    summary="查询风控、MinerU 与大模型系统配置（敏感密钥脱敏）",
)
async def admin_get_configs(
    current_user: SysUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[list[SystemConfigItemResponse]]:
    rows = await _ensure_default_configs(db, current_user)
    return ApiResponse(
        message="查询成功",
        data=[_to_masked_config_response(r) for r in rows],
    )


@router.put(
    "/configs",
    response_model=ApiResponse[list[SystemConfigItemResponse]],
    summary="批量更新系统风控与 AI 模型参数配置",
)
async def admin_update_configs(
    payload: SystemConfigBatchUpdateRequest,
    current_user: SysUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[list[SystemConfigItemResponse]]:
    rows = await _ensure_default_configs(db, current_user)
    existing_map = {r.config_key: r for r in rows}

    updated_keys: list[str] = []
    for item in payload.items:
        existing = existing_map.get(item.config_key)
        if existing is not None:
            merged_val = _merge_config_preserving_secrets(
                item.config_value, existing.config_value or {}
            )
            existing.config_value = merged_val
            if item.category:
                existing.category = item.category
            if item.description is not None:
                existing.description = item.description
            existing.updated_by = current_user.id
        else:
            new_row = SystemConfig(
                config_key=item.config_key,
                config_value=item.config_value,
                category=item.category or item.config_key.split(".")[0],
                description=item.description,
                updated_by=current_user.id,
            )
            db.add(new_row)
            existing_map[item.config_key] = new_row
        updated_keys.append(item.config_key)

    await record_audit_log(
        db,
        operator=current_user,
        action="admin.config.update",
        detail={
            "updated_keys": updated_keys,
            "configs": {
                item.config_key: _mask_config_dict(item.config_value) for item in payload.items
            },
        },
    )
    await db.commit()

    refreshed = (
        await db.execute(select(SystemConfig).order_by(SystemConfig.config_key.asc()))
    ).scalars().all()
    return ApiResponse(
        message="系统配置已保存并生效",
        data=[_to_masked_config_response(r) for r in refreshed],
    )


# ---------------------------------------------------------------------------
# Full Audit Logs Query
# ---------------------------------------------------------------------------
@router.get(
    "/audit-logs",
    response_model=ApiResponse[PaginatedData[AuditLogResponse]],
    summary="查询全量操作审计追溯日志",
)
async def admin_list_audit_logs(
    operator: Optional[str] = Query(default=None, description="操作人姓名模糊搜索"),
    action: Optional[str] = Query(default=None, description="动作类型"),
    over_quota_flag: Optional[bool] = Query(default=None, description="是否超额"),
    order_no: Optional[str] = Query(default=None, description="目标单据号"),
    start_time: Optional[datetime] = Query(default=None, description="开始时间(ISO8601)"),
    end_time: Optional[datetime] = Query(default=None, description="结束时间(ISO8601)"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[PaginatedData[AuditLogResponse]]:
    filters = []
    if operator and operator.strip():
        filters.append(AuditLog.operator_name.ilike(f"%{operator.strip()}%"))
    if action and action.strip():
        filters.append(AuditLog.action == action.strip())
    if over_quota_flag is not None:
        filters.append(AuditLog.over_quota_flag.is_(over_quota_flag))
    if order_no and order_no.strip():
        filters.append(AuditLog.target_order_no.ilike(f"%{order_no.strip()}%"))
    if start_time is not None:
        filters.append(AuditLog.created_at >= start_time)
    if end_time is not None:
        filters.append(AuditLog.created_at <= end_time)

    total = (await db.execute(select(func.count(AuditLog.id)).where(*filters))).scalar_one()
    stmt = (
        select(AuditLog)
        .where(*filters)
        .order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return ApiResponse(
        message="查询成功",
        data=PaginatedData(
            items=[AuditLogResponse.model_validate(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        ),
    )


# ---------------------------------------------------------------------------
# Demo Environment Reset & Asset Downloads
# ---------------------------------------------------------------------------
@router.post(
    "/demo/reset",
    response_model=ApiResponse[DemoResetResponse],
    summary="一键重置模拟演示数据（恢复初始合同额度与样本）",
)
async def admin_demo_reset(
    current_user: SysUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[DemoResetResponse]:
    await seed_data(reset=True, preserve_users=True)

    contracts_count = (await db.execute(select(func.count(Contract.id)))).scalar_one()
    materials_count = (await db.execute(select(func.count(Material.id)))).scalar_one()
    orders_count = (await db.execute(select(func.count(Order.id)))).scalar_one()
    configs_count = (await db.execute(select(func.count(SystemConfig.id)))).scalar_one()

    await record_audit_log(
        db,
        operator=current_user,
        action="admin.demo.reset",
        detail={
            "contracts_count": contracts_count,
            "materials_count": materials_count,
            "orders_count": orders_count,
        },
    )
    await db.commit()

    return ApiResponse(
        message="演示数据已恢复至初始状态",
        data=DemoResetResponse(
            contracts_count=contracts_count,
            materials_count=materials_count,
            orders_count=orders_count,
            configs_count=configs_count,
            reset_at=datetime.now(timezone.utc),
        ),
    )


@router.get(
    "/demo/assets/{asset_name}",
    summary="下载标准演示素材文件",
)
async def admin_download_demo_asset(asset_name: str) -> Response:
    if asset_name not in DEMO_ASSET_MIME:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="演示素材不存在")

    file_path: Path = DEMO_ASSETS_DIR / asset_name
    if not file_path.exists():
        generate_assets_main()
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="演示素材生成失败")

    encoded = urllib.parse.quote(asset_name)
    return Response(
        content=file_path.read_bytes(),
        media_type=DEMO_ASSET_MIME[asset_name],
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"},
    )
