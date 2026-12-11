import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.order import OrderDetailResponse


class ChatSessionCreateRequest(BaseModel):
    title: Optional[str] = Field(default="新提单会话", max_length=255)


class ChatMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000, description="用户输入自然语言")


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    role: str
    content: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ChatSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    dept_id: str
    title: str
    draft_order_id: Optional[uuid.UUID] = None
    status: str
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessageResponse] = Field(default_factory=list)
    draft: Optional[OrderDetailResponse] = None


class ChatTurnResponse(BaseModel):
    session: ChatSessionResponse
    assistant_message: ChatMessageResponse
    draft: OrderDetailResponse
