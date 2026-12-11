import asyncio
import uuid

from sqlalchemy import select

from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.core.storage import storage_client
from app.models.parse_task import ParseTask
from app.models.user import SysUser


async def _run_ocr_async(task_id: str) -> dict:
    from app.services.ocr_pipeline import execute_ocr_pipeline

    async with AsyncSessionLocal() as db:
        task = await execute_ocr_pipeline(db, uuid.UUID(task_id))
        return {"task_id": str(task.id), "status": task.status}


async def _run_excel_async(task_id: str) -> dict:
    from app.services.excel_engine import parse_and_validate_excel

    async with AsyncSessionLocal() as db:
        task_uuid = uuid.UUID(task_id)
        task = (
            await db.execute(select(ParseTask).where(ParseTask.id == task_uuid))
        ).scalar_one()
        user = (
            await db.execute(select(SysUser).where(SysUser.id == task.user_id))
        ).scalar_one()
        file_bytes = storage_client.download_bytes(task.storage_object_key)
        await parse_and_validate_excel(db, task, file_bytes, user)
        return {"task_id": str(task.id), "status": task.status}


@celery_app.task(name="tasks.run_ocr_parse")
def run_ocr_parse_task(task_id: str) -> dict:
    """Celery task executing MinerU + LLM + VLM three-stage OCR pipeline."""
    return asyncio.run(_run_ocr_async(task_id))


@celery_app.task(name="tasks.run_excel_parse")
def run_excel_parse_task(task_id: str) -> dict:
    """Celery task parsing and validating batch Excel orders."""
    return asyncio.run(_run_excel_async(task_id))
