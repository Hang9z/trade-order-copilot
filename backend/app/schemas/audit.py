import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    operator_id: uuid.UUID
    operator_name: str
    dept_id: str
    action: str
    raw_input_text: Optional[str] = None
    file_sha256: Optional[str] = None
    target_order_id: Optional[uuid.UUID] = None
    target_order_no: Optional[str] = None
    over_quota_flag: bool
    detail: dict[str, Any]
    created_at: datetime
