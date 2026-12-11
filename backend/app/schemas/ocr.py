import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class OcrTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_type: str
    status: str
    original_filename: str
    storage_object_key: str
    file_sha256: str
    mime_type: Optional[str] = None
    file_size: int
    vlm_fallback_used: bool
    image_url: Optional[str] = None
    blocks: list[dict[str, Any]] = Field(default_factory=list)
    extracted_result: Optional[dict[str, Any]] = None
    error_message: Optional[str] = None
    target_order_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime
