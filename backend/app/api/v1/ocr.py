import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import assert_dept_access, get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.storage import storage_client
from app.models.parse_task import ParseTask
from app.models.user import SysUser
from app.schemas.common import ApiResponse
from app.schemas.ocr import OcrTaskResponse
from app.schemas.order import OrderDetailResponse
from app.services.ocr_pipeline import apply_ocr_task_to_draft, execute_ocr_pipeline
from app.tasks.parse_tasks import run_ocr_parse_task

router = APIRouter(prefix="/ocr", tags=["单据图像与PDF解析"])

ALLOWED_OCR_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".pdf"}


def _build_ocr_task_response(task: ParseTask) -> OcrTaskResponse:
    image_url = None
    try:
        image_url = storage_client.get_presigned_url(task.storage_object_key)
    except Exception:
        image_url = None

    blocks = []
    if task.extracted_result and isinstance(task.extracted_result, dict):
        blocks = list(task.extracted_result.get("blocks") or [])
    elif task.raw_result and isinstance(task.raw_result, dict):
        blocks = list(task.raw_result.get("blocks") or [])

    return OcrTaskResponse(
        id=task.id,
        task_type=task.task_type,
        status=task.status,
        original_filename=task.original_filename,
        storage_object_key=task.storage_object_key,
        file_sha256=task.file_sha256,
        mime_type=task.mime_type,
        file_size=task.file_size,
        vlm_fallback_used=task.vlm_fallback_used,
        image_url=image_url,
        blocks=blocks,
        extracted_result=task.extracted_result,
        error_message=task.error_message,
        target_order_id=task.target_order_id,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.post(
    "/upload",
    response_model=ApiResponse[OcrTaskResponse],
    summary="上传单据图片或PDF并触发MinerU三级解析",
)
async def upload_ocr_document(
    file: UploadFile = File(...),
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[OcrTaskResponse]:
    filename = file.filename or "document.png"
    lower_name = filename.lower()
    if not any(lower_name.endswith(ext) for ext in ALLOWED_OCR_EXTENSIONS):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="仅支持上传 PNG/JPG/WEBP/BMP 图片或 PDF 单据文件",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传文件为空")

    upload_res = storage_client.upload_bytes(
        data,
        filename=filename,
        content_type=file.content_type or "application/octet-stream",
        prefix=f"ocr/{current_user.dept_id}",
    )

    task = ParseTask(
        task_type="ocr",
        status="pending",
        user_id=current_user.id,
        dept_id=current_user.dept_id,
        original_filename=filename,
        storage_object_key=upload_res.object_key,
        file_sha256=upload_res.file_sha256,
        mime_type=file.content_type or "image/png",
        file_size=upload_res.size,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    if settings.CELERY_TASK_ALWAYS_EAGER:
        task = await execute_ocr_pipeline(db, task.id, operator=current_user)
    else:
        async_res = run_ocr_parse_task.delay(str(task.id))
        task.celery_task_id = async_res.id
        await db.commit()

    return ApiResponse(message="单据已上传并完成解析" if task.status == "completed" else "单据已上传，正在异步解析", data=_build_ocr_task_response(task))


@router.get(
    "/tasks/{task_id}",
    response_model=ApiResponse[OcrTaskResponse],
    summary="查询OCR解析进度、结构化结果与bbox列表",
)
async def get_ocr_task(
    task_id: uuid.UUID,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[OcrTaskResponse]:
    task = (
        await db.execute(select(ParseTask).where(ParseTask.id == task_id))
    ).scalar_one_or_none()
    if task is None or task.task_type != "ocr":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OCR解析任务不存在")
    assert_dept_access(current_user, task.dept_id, "OCR解析任务")
    return ApiResponse(message="查询成功", data=_build_ocr_task_response(task))


@router.post(
    "/tasks/{task_id}/apply",
    response_model=ApiResponse[OrderDetailResponse],
    summary="一键将OCR识别结果应用为订单草稿",
)
async def apply_ocr_to_draft(
    task_id: uuid.UUID,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[OrderDetailResponse]:
    task = (
        await db.execute(select(ParseTask).where(ParseTask.id == task_id))
    ).scalar_one_or_none()
    if task is None or task.task_type != "ocr":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OCR解析任务不存在")
    detail = await apply_ocr_task_to_draft(db, task, current_user)
    return ApiResponse(message="已将识别结果应用为订单草稿", data=detail)


@router.get(
    "/tasks/{task_id}/image",
    summary="获取OCR单据原始文件流",
)
async def get_ocr_task_image(
    task_id: uuid.UUID,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    task = (
        await db.execute(select(ParseTask).where(ParseTask.id == task_id))
    ).scalar_one_or_none()
    if task is None or task.task_type != "ocr":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OCR解析任务不存在")
    assert_dept_access(current_user, task.dept_id, "OCR解析任务")
    raw_bytes = storage_client.download_bytes(task.storage_object_key)
    return Response(
        content=raw_bytes,
        media_type=task.mime_type or "image/png",
    )
