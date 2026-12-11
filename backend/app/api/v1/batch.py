import urllib.parse
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import assert_dept_access, get_current_user
from app.core.database import get_db
from app.core.storage import storage_client
from app.models.parse_task import ParseTask
from app.models.user import SysUser
from app.schemas.batch import BatchRowPatchRequest, BatchSubmitRequest, BatchTaskResponse
from app.schemas.common import ApiResponse
from app.services.excel_engine import (
    build_batch_task_response,
    generate_batch_template_bytes,
    parse_and_validate_excel,
    submit_batch_rows,
    update_batch_row,
)

router = APIRouter(prefix="/batch", tags=["Excel批量提单"])


@router.get("/template", summary="下载标准Excel批量提单模板")
async def download_batch_template(
    current_user: SysUser = Depends(get_current_user),
) -> Response:
    content = generate_batch_template_bytes()
    encoded_name = urllib.parse.quote("智能商贸批量提单模板.xlsx")
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"},
    )


@router.post(
    "/upload",
    response_model=ApiResponse[BatchTaskResponse],
    summary="上传Excel并逐行解析与风控校验",
)
async def upload_batch_excel(
    file: UploadFile = File(...),
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[BatchTaskResponse]:
    filename = file.filename or "batch_orders.xlsx"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="仅支持上传 .xlsx 格式的 Excel 文件",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传文件为空")

    upload_res = storage_client.upload_bytes(
        data,
        filename=filename,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        prefix=f"batch/{current_user.dept_id}",
    )

    task = ParseTask(
        task_type="excel",
        status="processing",
        user_id=current_user.id,
        dept_id=current_user.dept_id,
        original_filename=filename,
        storage_object_key=upload_res.object_key,
        file_sha256=upload_res.file_sha256,
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        file_size=upload_res.size,
    )
    db.add(task)
    await db.flush()

    res = await parse_and_validate_excel(db, task, data, current_user)
    return ApiResponse(message="Excel 批量解析与核验完成", data=res)


@router.get(
    "/{batch_id}",
    response_model=ApiResponse[BatchTaskResponse],
    summary="查询批量导入任务详情",
)
async def get_batch_task(
    batch_id: uuid.UUID,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[BatchTaskResponse]:
    task = (
        await db.execute(select(ParseTask).where(ParseTask.id == batch_id))
    ).scalar_one_or_none()
    if task is None or task.task_type != "excel":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="批量导入任务不存在")
    assert_dept_access(current_user, task.dept_id, "批量导入任务")
    return ApiResponse(message="查询成功", data=build_batch_task_response(task))


@router.patch(
    "/{batch_id}/rows/{row_id}",
    response_model=ApiResponse[BatchTaskResponse],
    summary="行内修改批量导入行并即时重验",
)
async def patch_batch_row(
    batch_id: uuid.UUID,
    row_id: int,
    payload: BatchRowPatchRequest,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[BatchTaskResponse]:
    task = (
        await db.execute(select(ParseTask).where(ParseTask.id == batch_id))
    ).scalar_one_or_none()
    if task is None or task.task_type != "excel":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="批量导入任务不存在")
    res = await update_batch_row(db, task, row_id, payload, current_user)
    return ApiResponse(message="行数据已更新并完成重验", data=res)


@router.post(
    "/{batch_id}/submit",
    response_model=ApiResponse[BatchTaskResponse],
    summary="并发批量提交勾选的有效订单行",
)
async def submit_batch(
    batch_id: uuid.UUID,
    payload: Optional[BatchSubmitRequest] = None,
    current_user: SysUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[BatchTaskResponse]:
    task = (
        await db.execute(select(ParseTask).where(ParseTask.id == batch_id))
    ).scalar_one_or_none()
    if task is None or task.task_type != "excel":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="批量导入任务不存在")
    req = payload or BatchSubmitRequest()
    res = await submit_batch_rows(db, task, req.row_ids, current_user)
    return ApiResponse(message="批量提交完成", data=res)
