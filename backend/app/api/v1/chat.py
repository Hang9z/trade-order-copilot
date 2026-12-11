import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import assert_dept_access, get_current_user
from app.core.database import get_db
from app.models.chat import ChatSession
from app.models.user import SysUser
from app.schemas.chat import (
    ChatMessageRequest,
    ChatSessionCreateRequest,
    ChatSessionResponse,
    ChatTurnResponse,
)
from app.schemas.common import ApiResponse
from app.services.nl_extractor import build_session_response, process_chat_turn

router = APIRouter(prefix="/chat", tags=["自然语言对话提单"])


@router.post(
    "/sessions",
    response_model=ApiResponse[ChatSessionResponse],
    summary="创建新的对话提单会话",
)
async def create_chat_session(
    payload: ChatSessionCreateRequest = ChatSessionCreateRequest(),
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ChatSessionResponse]:
    session = ChatSession(
        user_id=current_user.id,
        dept_id=current_user.dept_id,
        title=payload.title or "新提单会话",
        status="active",
    )
    db.add(session)
    await db.commit()
    refreshed = (
        await db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.id == session.id)
        )
    ).scalar_one()
    data = await build_session_response(db, refreshed)
    return ApiResponse(message="会话创建成功", data=data)


@router.get(
    "/sessions/latest",
    response_model=ApiResponse[ChatSessionResponse],
    summary="获取当前用户最近一次对话会话（支撑继续上次）",
)
async def get_latest_chat_session(
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ChatSessionResponse]:
    session = (
        await db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.user_id == current_user.id)
            .order_by(ChatSession.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if session is None:
        session = ChatSession(
            user_id=current_user.id,
            dept_id=current_user.dept_id,
            title="新提单会话",
            status="active",
        )
        db.add(session)
        await db.commit()
        session = (
            await db.execute(
                select(ChatSession)
                .options(selectinload(ChatSession.messages))
                .where(ChatSession.id == session.id)
            )
        ).scalar_one()
    data = await build_session_response(db, session)
    return ApiResponse(message="获取成功", data=data)


@router.get(
    "/sessions/{session_id}",
    response_model=ApiResponse[ChatSessionResponse],
    summary="获取指定会话详情及关联草稿",
)
async def get_chat_session(
    session_id: uuid.UUID,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ChatSessionResponse]:
    session = (
        await db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.id == session_id)
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")
    assert_dept_access(current_user, session.dept_id, "对话会话")
    data = await build_session_response(db, session)
    return ApiResponse(message="获取成功", data=data)


@router.post(
    "/sessions/{session_id}/messages",
    response_model=ApiResponse[ChatTurnResponse],
    summary="发送自然语言消息并实时抽取/更新订单草稿",
)
async def post_chat_message(
    session_id: uuid.UUID,
    payload: ChatMessageRequest,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ChatTurnResponse]:
    session = (
        await db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.id == session_id)
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")
    turn = await process_chat_turn(db, session, payload.content, current_user)
    return ApiResponse(message="解析完成", data=turn)
