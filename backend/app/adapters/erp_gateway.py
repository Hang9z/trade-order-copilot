from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outbox import OutboxEvent


@dataclass
class ErpSyncResult:
    success: bool
    erp_doc_id: str
    message: str
    synced_at: datetime


class ErpGatewayInterface(ABC):
    """Abstract ERP integration gateway for pushing submitted/approved trade orders."""

    @abstractmethod
    async def sync_order_to_erp(self, order_payload: dict[str, Any]) -> ErpSyncResult:
        """Push a trade order payload to the downstream ERP system."""

    @abstractmethod
    async def consume_outbox_events(self, db: AsyncSession, limit: int = 20) -> int:
        """Poll pending OutboxEvent records and dispatch them to ERP."""


class MockErpGateway(ErpGatewayInterface):
    """Built-in simulation ERP gateway for local demo and integration testing."""

    async def sync_order_to_erp(self, order_payload: dict[str, Any]) -> ErpSyncResult:
        order_no = order_payload.get("order_no") or order_payload.get("order_id") or "UNKNOWN"
        return ErpSyncResult(
            success=True,
            erp_doc_id=f"ERP-{order_no}",
            message=f"仿真 ERP 同步成功，生成凭证号 ERP-{order_no}",
            synced_at=datetime.now(timezone.utc),
        )

    async def consume_outbox_events(self, db: AsyncSession, limit: int = 20) -> int:
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.status == "pending")
            .order_by(OutboxEvent.created_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        events = (await db.execute(stmt)).scalars().all()
        processed = 0
        for event in events:
            try:
                res = await self.sync_order_to_erp(event.payload)
                if res.success:
                    event.status = "sent"
                    event.last_error = None
                else:
                    event.status = "failed"
                    event.retry_count += 1
                    event.last_error = res.message
            except Exception as exc:
                event.status = "failed"
                event.retry_count += 1
                event.last_error = str(exc)
            processed += 1
        await db.flush()
        return processed


def get_erp_gateway() -> ErpGatewayInterface:
    return MockErpGateway()
