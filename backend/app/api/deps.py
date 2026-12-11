from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.auth_adapter import get_auth_adapter
from app.core.database import get_db
from app.models.user import SysUser

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> SysUser:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未提供有效的登录凭证，请先登录",
        )
    adapter = get_auth_adapter()
    return await adapter.verify_token(credentials.credentials, db)


def require_roles(*allowed_roles: str) -> Callable[[SysUser], SysUser]:
    async def _role_checker(current_user: SysUser = Depends(get_current_user)) -> SysUser:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"当前角色（{current_user.role}）无权执行此操作",
            )
        return current_user

    return _role_checker


def assert_dept_access(
    current_user: SysUser, target_dept_id: str, resource_name: str = "业务数据"
) -> None:
    """Enforce department-level isolation unless the caller is an admin."""
    if current_user.role == "admin":
        return
    if current_user.dept_id != target_dept_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"无权跨部门访问该{resource_name}（目标部门：{target_dept_id}，当前部门：{current_user.dept_id}）",
        )
