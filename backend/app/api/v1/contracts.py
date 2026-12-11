import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import assert_dept_access, get_current_user
from app.core.database import get_db
from app.models.contract import Contract
from app.models.user import SysUser
from app.schemas.common import ApiResponse
from app.schemas.contract import ContractResponse

router = APIRouter(prefix="/contracts", tags=["合同主数据"])


@router.get("", response_model=ApiResponse[list[ContractResponse]], summary="查询可用合同台账")
async def list_contracts(
    contract_type: Optional[str] = Query(default=None, description="合同类型：sales | purchase"),
    status_filter: Optional[str] = Query(default=None, alias="status", description="合同状态"),
    keyword: Optional[str] = Query(default=None, description="关键词（合同号/签约单位/项目）"),
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[list[ContractResponse]]:
    filters = []
    if current_user.role != "admin":
        filters.append(Contract.dept_id == current_user.dept_id)
    if contract_type:
        filters.append(Contract.contract_type == contract_type)
    if status_filter:
        filters.append(Contract.status == status_filter)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        filters.append(
            or_(
                Contract.contract_no.ilike(pattern),
                Contract.counterparty.ilike(pattern),
                Contract.project_name.ilike(pattern),
            )
        )

    stmt = select(Contract).where(*filters).order_by(Contract.contract_no.asc())
    rows = (await db.execute(stmt)).scalars().all()
    return ApiResponse(
        message="查询成功",
        data=[ContractResponse.model_validate(row) for row in rows],
    )


@router.get(
    "/{contract_ref}",
    response_model=ApiResponse[ContractResponse],
    summary="按合同ID或合同编号查询合同详情",
)
async def get_contract(
    contract_ref: str,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ContractResponse]:
    contract = None
    try:
        contract_uuid = uuid.UUID(contract_ref)
        contract = (
            await db.execute(select(Contract).where(Contract.id == contract_uuid))
        ).scalar_one_or_none()
    except ValueError:
        contract = (
            await db.execute(select(Contract).where(Contract.contract_no == contract_ref))
        ).scalar_one_or_none()

    if contract is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="合同不存在")

    assert_dept_access(current_user, contract.dept_id, "合同")
    return ApiResponse(message="查询成功", data=ContractResponse.model_validate(contract))
