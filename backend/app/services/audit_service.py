import uuid
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.order import Order
from app.models.user import SysUser


async def record_audit_log(
    db: AsyncSession,
    *,
    operator: SysUser,
    action: str,
    target_order: Optional[Order] = None,
    target_order_id: Optional[uuid.UUID] = None,
    target_order_no: Optional[str] = None,
    raw_input_text: Optional[str] = None,
    file_sha256: Optional[str] = None,
    over_quota_flag: bool = False,
    detail: Optional[dict[str, Any]] = None,
) -> AuditLog:
    """Append an immutable audit log record in the active transaction."""
    log = AuditLog(
        operator_id=operator.id,
        operator_name=operator.full_name,
        dept_id=operator.dept_id,
        action=action,
        raw_input_text=raw_input_text,
        file_sha256=file_sha256,
        target_order_id=target_order.id if target_order is not None else target_order_id,
        target_order_no=target_order.order_no if target_order is not None else target_order_no,
        over_quota_flag=over_quota_flag,
        detail=detail or {},
    )
    db.add(log)
    return log
