import asyncio
from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.system_config import SystemConfig


class BboxBlock(BaseModel):
    page_idx: int = 0
    bbox: list[float] = Field(..., description="归一化坐标 [x1, y1, x2, y2], 范围 0~1")
    text: str
    block_type: str = "text"  # title | text | table | total | stamp
    field_hint: Optional[str] = None


class MinerUParseResult(BaseModel):
    markdown: str
    html_tables: list[str] = Field(default_factory=list)
    blocks: list[BboxBlock] = Field(default_factory=list)
    page_count: int = 1
    used_mock: bool = False
    raw_response: dict[str, Any] = Field(default_factory=dict)


async def is_mock_ai_enabled(db: Optional[AsyncSession] = None) -> bool:
    """Resolve MOCK_AI_MODE from system_configs override or environment settings."""
    if db is not None:
        cfg = (
            await db.execute(
                select(SystemConfig).where(SystemConfig.config_key == "ai.mock_mode")
            )
        ).scalar_one_or_none()
        if cfg is not None and isinstance(cfg.config_value, dict) and "enabled" in cfg.config_value:
            return bool(cfg.config_value["enabled"])
    return bool(settings.MOCK_AI_MODE)


class MinerUClient:
    """Client for MinerU document layout & OCR parsing API with deterministic mock fallback."""

    def __init__(
        self,
        api_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout_seconds: float = 60.0,
    ) -> None:
        self.api_url = (api_url or settings.MINERU_API_URL).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.MINERU_API_KEY
        self.timeout_seconds = timeout_seconds

    async def parse_document(
        self,
        file_bytes: bytes,
        filename: str,
        mime_type: str = "image/png",
        *,
        force_mock: Optional[bool] = None,
    ) -> MinerUParseResult:
        use_mock = settings.MOCK_AI_MODE if force_mock is None else force_mock
        if use_mock or not self.api_key:
            return self._mock_parse(file_bytes, filename)

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    f"{self.api_url}/parse/file",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    files={"file": (filename, file_bytes, mime_type)},
                    data={"return_middle_json": "true", "formula_enable": "false"},
                )
                resp.raise_for_status()
                payload = resp.json()
                return self._normalize_api_response(payload)
        except Exception:
            # Graceful fallback to deterministic offline simulation
            return self._mock_parse(file_bytes, filename)

    def parse_document_sync(
        self,
        file_bytes: bytes,
        filename: str,
        mime_type: str = "image/png",
        *,
        force_mock: Optional[bool] = None,
    ) -> MinerUParseResult:
        return asyncio.run(
            self.parse_document(
                file_bytes, filename, mime_type=mime_type, force_mock=force_mock
            )
        )

    def _normalize_api_response(self, payload: dict[str, Any]) -> MinerUParseResult:
        data = payload.get("data") or payload
        markdown = data.get("md_content") or data.get("markdown") or ""
        html_tables = data.get("html_tables") or []
        raw_blocks = data.get("blocks") or []
        blocks: list[BboxBlock] = []
        for b in raw_blocks:
            bbox = b.get("bbox") or [0.0, 0.0, 0.0, 0.0]
            blocks.append(
                BboxBlock(
                    page_idx=int(b.get("page_idx", 0)),
                    bbox=[float(v) for v in bbox[:4]],
                    text=str(b.get("text", "")),
                    block_type=str(b.get("block_type", "text")),
                    field_hint=b.get("field_hint"),
                )
            )
        return MinerUParseResult(
            markdown=markdown,
            html_tables=html_tables,
            blocks=blocks,
            page_count=int(data.get("page_count", 1)),
            used_mock=False,
            raw_response=payload,
        )

    def _mock_parse(self, file_bytes: bytes, filename: str) -> MinerUParseResult:
        lower_name = filename.lower()
        is_mismatch_case = "mismatch" in lower_name or "vlm_test" in lower_name

        # Normalized coordinates aligned with 1400x960 demo_delivery_note_cement.png
        if is_mismatch_case or any(
            kw in lower_name for kw in ("cement", "delivery_note", "水泥", "042", ".png", ".jpg", ".jpeg", ".pdf")
        ):
            line_amount_str = "210,000.00" if is_mismatch_case else "220,000.00"
            html_table = (
                "<table><thead><tr>"
                "<th>序号</th><th>物资名称</th><th>规格/品牌</th><th>数量</th><th>单位</th><th>含税单价(元)</th><th>总金额(元)</th>"
                "</tr></thead><tbody><tr>"
                f"<td>1</td><td>42.5 水泥</td><td>海螺 散装</td><td>500</td><td>吨</td><td>440.00</td><td>{line_amount_str}</td>"
                "</tr></tbody></table>"
            )
            markdown = "\n".join(
                [
                    "# 安徽海螺水泥销售有限公司 发货签收单",
                    "- 单据流水号：DN-20261210-042",
                    "- 发货日期：2026-12-10",
                    "- 合同编号：2026-CG-042",
                    "- 采购单位：科技城项目",
                    "- 送货地址：科技城混凝土搅拌站",
                    "- 业务模式：直发 / 国内传统贸易",
                    "",
                    "| 序号 | 物资名称 | 规格/品牌 | 数量 | 单位 | 含税单价(元) | 总金额(元) |",
                    "| --- | --- | --- | --- | --- | --- | --- |",
                    f"| 1 | 42.5 水泥 | 海螺 散装 | 500 | 吨 | 440.00 | {line_amount_str} |",
                    "",
                    f"合计金额（人民币）：¥ {line_amount_str}",
                ]
            )
            blocks = [
                BboxBlock(
                    page_idx=0,
                    bbox=[0.18, 0.06, 0.82, 0.13],
                    text="安徽海螺水泥销售有限公司 发货签收单",
                    block_type="title",
                    field_hint="counterparty",
                ),
                BboxBlock(
                    page_idx=0,
                    bbox=[0.06, 0.25, 0.34, 0.29],
                    text="合同编号：2026-CG-042",
                    block_type="text",
                    field_hint="contract_no",
                ),
                BboxBlock(
                    page_idx=0,
                    bbox=[0.61, 0.20, 0.85, 0.24],
                    text="发货日期：2026-12-10",
                    block_type="text",
                    field_hint="delivery_date",
                ),
                BboxBlock(
                    page_idx=0,
                    bbox=[0.61, 0.25, 0.85, 0.29],
                    text="采购单位：科技城项目",
                    block_type="text",
                    field_hint="project_name",
                ),
                BboxBlock(
                    page_idx=0,
                    bbox=[0.06, 0.30, 0.42, 0.34],
                    text="送货地址：科技城混凝土搅拌站",
                    block_type="text",
                    field_hint="delivery_address",
                ),
                BboxBlock(
                    page_idx=0,
                    bbox=[0.06, 0.37, 0.94, 0.59],
                    text=f"1 | 42.5 水泥 | 海螺 散装 | 500 | 吨 | 440.00 | {line_amount_str}",
                    block_type="table",
                    field_hint="items",
                ),
                BboxBlock(
                    page_idx=0,
                    bbox=[0.78, 0.52, 0.94, 0.59],
                    text=f"¥ {line_amount_str}",
                    block_type="total",
                    field_hint="total_amount",
                ),
            ]
            return MinerUParseResult(
                markdown=markdown,
                html_tables=[html_table],
                blocks=blocks,
                page_count=1,
                used_mock=True,
                raw_response={"mode": "mock", "filename": filename, "byte_size": len(file_bytes)},
            )

        return MinerUParseResult(
            markdown=f"已解析单据：{filename}",
            html_tables=[],
            blocks=[
                BboxBlock(
                    page_idx=0,
                    bbox=[0.05, 0.05, 0.95, 0.20],
                    text=f"已解析单据：{filename}",
                    block_type="text",
                )
            ],
            page_count=1,
            used_mock=True,
            raw_response={"mode": "mock", "filename": filename, "byte_size": len(file_bytes)},
        )


mineru_client = MinerUClient()
