from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.material import Material
from app.models.user import SysUser
from app.schemas.common import ApiResponse
from app.schemas.material import MaterialResponse

router = APIRouter(prefix="/materials", tags=["标准物料库"])


@router.get("", response_model=ApiResponse[list[MaterialResponse]], summary="查询标准物料词典")
async def list_materials(
    keyword: Optional[str] = Query(default=None, description="编码/标准品名/规格/俗称关键词"),
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[list[MaterialResponse]]:
    stmt = (
        select(Material)
        .where(Material.is_active.is_(True))
        .order_by(Material.std_code.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    if keyword:
        kw = keyword.strip().lower()
        rows = [
            m
            for m in rows
            if kw in m.std_code.lower()
            or kw in m.std_name.lower()
            or kw in m.spec.lower()
            or any(kw in alias.lower() for alias in (m.aliases or []))
        ]
    return ApiResponse(
        message="查询成功",
        data=[MaterialResponse.model_validate(row) for row in rows],
    )
