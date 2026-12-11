from abc import ABC, abstractmethod
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decode_access_token, verify_password
from app.models.user import SysUser


class AuthAdapter(ABC):
    """Abstract authentication adapter supporting local credentials and OIDC SSO."""

    @abstractmethod
    async def authenticate(
        self, username: str, password: str, db: AsyncSession
    ) -> SysUser:
        """Authenticate credentials and return an active SysUser."""

    @abstractmethod
    async def verify_token(self, token: str, db: AsyncSession) -> SysUser:
        """Verify bearer token and return an active SysUser."""


class LocalAuthAdapter(AuthAdapter):
    """Local username/password + HS256 JWT authentication adapter."""

    async def authenticate(
        self, username: str, password: str, db: AsyncSession
    ) -> SysUser:
        result = await db.execute(select(SysUser).where(SysUser.username == username))
        user = result.scalar_one_or_none()
        if user is None or not verify_password(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="用户名或密码错误",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="该账号已被停用，请联系系统管理员",
            )
        return user

    async def verify_token(self, token: str, db: AsyncSession) -> SysUser:
        payload = decode_access_token(token)
        user_id = payload.get("user_id")
        result = await db.execute(select(SysUser).where(SysUser.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="登录用户不存在或已失效",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="该账号已被停用，请联系系统管理员",
            )
        return user


class OIDCAuthAdapter(AuthAdapter):
    """Reserved OIDC/SSO adapter for enterprise identity integration."""

    def __init__(
        self,
        issuer_url: Optional[str] = None,
        client_id: Optional[str] = None,
        audience: Optional[str] = None,
    ) -> None:
        self.issuer_url = issuer_url or settings.OIDC_ISSUER_URL
        self.client_id = client_id or settings.OIDC_CLIENT_ID
        self.audience = audience or settings.OIDC_AUDIENCE

    async def authenticate(
        self, username: str, password: str, db: AsyncSession
    ) -> SysUser:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="OIDC 模式请通过统一认证门户完成单点登录",
        )

    async def verify_token(self, token: str, db: AsyncSession) -> SysUser:
        # Placeholder for JWKS signature verification & oidc_subject lookup
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="OIDC 令牌校验尚未配置 JWKS 公钥端点",
        )


def get_auth_adapter() -> AuthAdapter:
    if settings.AUTH_PROVIDER.lower() == "oidc":
        return OIDCAuthAdapter()
    return LocalAuthAdapter()
