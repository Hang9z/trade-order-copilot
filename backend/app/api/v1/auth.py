from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.auth_adapter import get_auth_adapter
from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token
from app.models.user import SysUser
from app.schemas.auth import LoginRequest, LoginResponseData, UserInfo
from app.schemas.common import ApiResponse
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/auth", tags=["认证鉴权"])


@router.post("/login", response_model=ApiResponse[LoginResponseData], summary="账号密码登录")
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[LoginResponseData]:
    adapter = get_auth_adapter()
    user = await adapter.authenticate(payload.username, payload.password, db)
    token = create_access_token(
        user_id=str(user.id),
        username=user.username,
        role=user.role,
        dept_id=user.dept_id,
        dept_name=user.dept_name,
    )
    await record_audit_log(
        db,
        operator=user,
        action="auth.login",
        detail={"username": user.username, "role": user.role, "dept_id": user.dept_id},
    )
    await db.commit()
    return ApiResponse(
        message="登录成功",
        data=LoginResponseData(
            access_token=token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=UserInfo.model_validate(user),
        ),
    )


@router.get("/me", response_model=ApiResponse[UserInfo], summary="获取当前登录用户信息")
async def get_me(
    current_user: SysUser = Depends(get_current_user),
) -> ApiResponse[UserInfo]:
    return ApiResponse(
        message="获取成功",
        data=UserInfo.model_validate(current_user),
    )
