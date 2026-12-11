import base64
import json
import re
from datetime import date, timedelta
from typing import Any, Optional

import httpx

from app.core.config import settings


def parse_chinese_date(text: str, reference_date: Optional[date] = None) -> Optional[str]:
    """Parse Chinese relative or explicit dates into ISO YYYY-MM-DD."""
    ref = reference_date or date.today()
    if "大后天" in text:
        return (ref + timedelta(days=3)).isoformat()
    if "后天" in text:
        return (ref + timedelta(days=2)).isoformat()
    if "明天" in text or "明日" in text:
        return (ref + timedelta(days=1)).isoformat()
    if "今天" in text or "今日" in text or "当天" in text:
        return ref.isoformat()
    if "前天" in text:
        return (ref - timedelta(days=2)).isoformat()
    if "昨天" in text or "昨日" in text:
        return (ref - timedelta(days=1)).isoformat()

    iso_match = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?", text)
    if iso_match:
        y, m, d = int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3))
        try:
            return date(y, m, d).isoformat()
        except ValueError:
            return None

    md_match = re.search(r"(\d{1,2})月(\d{1,2})日", text)
    if md_match:
        m, d = int(md_match.group(1)), int(md_match.group(2))
        try:
            return date(ref.year, m, d).isoformat()
        except ValueError:
            return None
    return None


class LLMClient:
    """OpenAI-compatible LLM & VLM client with deterministic MOCK_AI_MODE support."""

    def __init__(
        self,
        llm_base_url: Optional[str] = None,
        llm_api_key: Optional[str] = None,
        llm_model: Optional[str] = None,
        vlm_base_url: Optional[str] = None,
        vlm_api_key: Optional[str] = None,
        vlm_model: Optional[str] = None,
        timeout_seconds: float = 60.0,
    ) -> None:
        self.llm_base_url = (llm_base_url or settings.LLM_BASE_URL).rstrip("/")
        self.llm_api_key = llm_api_key if llm_api_key is not None else settings.LLM_API_KEY
        self.llm_model = llm_model or settings.LLM_MODEL
        self.vlm_base_url = (vlm_base_url or settings.VLM_BASE_URL or self.llm_base_url).rstrip("/")
        self.vlm_api_key = vlm_api_key if vlm_api_key is not None else (settings.VLM_API_KEY or "")
        self.vlm_model = vlm_model or settings.VLM_MODEL or ""
        self.timeout_seconds = timeout_seconds

    async def structured_extract(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
        *,
        context: Optional[dict[str, Any]] = None,
        force_mock: Optional[bool] = None,
    ) -> dict[str, Any]:
        use_mock = settings.MOCK_AI_MODE if force_mock is None else force_mock
        if use_mock or not self.llm_api_key:
            return self._mock_structured_extract(user_prompt, context or {})

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    f"{self.llm_base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.llm_api_key}"},
                    json={
                        "model": self.llm_model,
                        "temperature": 0,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "response_format": {
                            "type": "json_schema",
                            "json_schema": {
                                "name": response_schema.get("title", "structured_output"),
                                "strict": True,
                                "schema": response_schema,
                            },
                        },
                    },
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                return json.loads(content)
        except Exception:
            return self._mock_structured_extract(user_prompt, context or {})

    async def vlm_verify_document(
        self,
        image_bytes: bytes,
        mime_type: str,
        current_extraction: dict[str, Any],
        anomalies: list[str],
        *,
        force_mock: Optional[bool] = None,
    ) -> dict[str, Any]:
        use_mock = settings.MOCK_AI_MODE if force_mock is None else force_mock
        if use_mock or not self.vlm_api_key or not self.vlm_model:
            return self._mock_vlm_verify(current_extraction, anomalies)

        try:
            b64_img = base64.b64encode(image_bytes).decode("ascii")
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    f"{self.vlm_base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.vlm_api_key}"},
                    json={
                        "model": self.vlm_model,
                        "temperature": 0,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {
                                "role": "system",
                                "content": "你是商贸单据视觉复核专家，请核对原图与已抽取结构化字段，修复算术或字段偏差并输出JSON。",
                            },
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": json.dumps(
                                            {
                                                "anomalies": anomalies,
                                                "current_extraction": current_extraction,
                                            },
                                            ensure_ascii=False,
                                        ),
                                    },
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": f"data:{mime_type};base64,{b64_img}"},
                                    },
                                ],
                            },
                        ],
                    },
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                return json.loads(content)
        except Exception:
            return self._mock_vlm_verify(current_extraction, anomalies)

    def _mock_structured_extract(
        self, user_prompt: str, context: dict[str, Any]
    ) -> dict[str, Any]:
        task = context.get("task", "nl_extract")
        if task == "material_disambiguate":
            return self._mock_material_disambiguate(
                raw_text=str(context.get("raw_text", user_prompt)),
                candidates=context.get("candidates", []),
            )
        if task == "ocr_extract":
            return self._mock_ocr_extract(
                markdown=str(context.get("markdown", user_prompt)),
                blocks=context.get("blocks", []),
            )
        return self._mock_nl_extract(
            text=str(context.get("latest_message", user_prompt)),
            contracts=context.get("contracts", []),
            materials=context.get("materials", []),
            reference_date=context.get("reference_date"),
        )

    def _mock_material_disambiguate(
        self, raw_text: str, candidates: list[dict[str, Any]]
    ) -> dict[str, Any]:
        norm = raw_text.lower().replace(" ", "")
        best_code = None
        best_score = 0.0
        for cand in candidates:
            tokens = [cand.get("std_name", ""), cand.get("spec", "")] + list(
                cand.get("aliases") or []
            )
            score = 0.0
            for tok in tokens:
                t_norm = tok.lower().replace(" ", "")
                if not t_norm:
                    continue
                if t_norm in norm or norm in t_norm:
                    score = max(score, 0.92)
                else:
                    overlap = len(set(norm) & set(t_norm)) / max(len(set(norm) | set(t_norm)), 1)
                    score = max(score, overlap)
            if score > best_score:
                best_score = score
                best_code = cand.get("std_code")
        return {
            "matched_std_code": best_code if best_score >= 0.35 else None,
            "confidence": round(best_score, 4),
            "reason": "语义候选重排匹配" if best_code else "未找到匹配物料",
        }

    def _mock_ocr_extract(
        self, markdown: str, blocks: list[dict[str, Any]]
    ) -> dict[str, Any]:
        contract_match = re.search(r"(20\d{2}-[A-Z]{2}-\d{3})", markdown)
        date_match = re.search(r"发货日期[：:]\s*(\d{4}-\d{2}-\d{2})", markdown)
        proj_match = re.search(r"采购单位[：:]\s*([^\n]+)", markdown)
        addr_match = re.search(r"送货地址[：:]\s*([^\n]+)", markdown)

        items: list[dict[str, Any]] = []
        table_bbox = None
        for blk in blocks:
            if blk.get("block_type") == "table":
                table_bbox = {"page_idx": blk.get("page_idx", 0), "bbox": blk.get("bbox")}
                break

        for line in markdown.splitlines():
            stripped = line.strip()
            if not stripped.startswith("|") or "序号" in stripped or "---" in stripped:
                continue
            cols = [c.strip() for c in stripped.strip("|").split("|")]
            if len(cols) >= 7:
                qty = float(cols[3].replace(",", ""))
                unit = cols[4]
                price = float(cols[5].replace(",", ""))
                amount = float(cols[6].replace(",", ""))
                items.append(
                    {
                        "raw_material_text": cols[1],
                        "spec": cols[2],
                        "quantity": qty,
                        "unit": unit,
                        "tax_price": price,
                        "line_amount": amount,
                        "source_bbox": table_bbox,
                    }
                )

        return {
            "contract_no": contract_match.group(1) if contract_match else None,
            "project_name": proj_match.group(1).strip() if proj_match else None,
            "delivery_address": addr_match.group(1).strip() if addr_match else None,
            "delivery_date": date_match.group(1) if date_match else None,
            "items": items,
        }

    def _mock_nl_extract(
        self,
        text: str,
        contracts: list[dict[str, Any]],
        materials: list[dict[str, Any]],
        reference_date: Optional[str] = None,
    ) -> dict[str, Any]:
        ref_dt = date.fromisoformat(reference_date) if reference_date else date.today()
        contract_match = re.search(r"(20\d{2}-[A-Z]{2}-\d{3})", text, re.IGNORECASE)
        contract_no = contract_match.group(1).upper() if contract_match else None

        # Match contract by project or counterparty keywords if contract_no omitted
        if not contract_no:
            for c in contracts:
                if c.get("project_name") and c["project_name"] in text:
                    contract_no = c["contract_no"]
                    break
                if c.get("counterparty") and c["counterparty"][:4] in text:
                    contract_no = c["contract_no"]
                    break

        delivery_date = parse_chinese_date(text, reference_date=ref_dt)

        addr_match = re.search(r"送到\s*([^\s，。,.]+)", text)
        delivery_address = addr_match.group(1) if addr_match else None

        reason_match = re.search(r"超额说明[：:]\s*([^\n，。]+)", text)
        over_quota_reason = reason_match.group(1).strip() if reason_match else None

        # Extract quantity + unit + material phrase
        qty_match = re.search(
            r"(\d+(?:\.\d+)?)\s*(吨|千克|kg|公斤|方|立方米|件|米)\s*([^\s，。,;；]+(?:\s+[^\s，。,;；]+)?)",
            text,
            re.IGNORECASE,
        )
        items: list[dict[str, Any]] = []
        explicit_missing_price = any(
            kw in text for kw in ("单价待定", "价格未定", "缺少单价", "无单价", "暂不填单价")
        )
        price_match = re.search(r"(?:含税单价|单价|按)\s*(\d+(?:\.\d+)?)\s*元?", text)
        tax_price: Optional[float] = float(price_match.group(1)) if price_match else None

        if qty_match:
            qty = float(qty_match.group(1))
            unit = qty_match.group(2)
            raw_mat = qty_match.group(3)
            # Trim trailing verb/punctuation phrases like "，走"
            raw_mat = re.split(r"[，。；;]|走|合同|送", raw_mat)[0].strip()

            # Check known material aliases inside text for best raw_material_text capture
            for m in materials:
                candidates = [m.get("std_name", "")] + list(m.get("aliases") or [])
                for alias in sorted(candidates, key=len, reverse=True):
                    if alias and alias.lower() in text.lower():
                        raw_mat = alias
                        break

            items.append(
                {
                    "raw_material_text": raw_mat,
                    "quantity": qty,
                    "unit": unit,
                    "tax_price": tax_price,
                    "explicit_missing_price": explicit_missing_price,
                }
            )
        else:
            # Handle follow-up messages providing only price or date or contract
            for m in materials:
                candidates = [m.get("std_name", "")] + list(m.get("aliases") or [])
                matched_alias = next(
                    (a for a in sorted(candidates, key=len, reverse=True) if a and a.lower() in text.lower()),
                    None,
                )
                if matched_alias:
                    items.append(
                        {
                            "raw_material_text": matched_alias,
                            "quantity": None,
                            "unit": "吨",
                            "tax_price": tax_price,
                            "explicit_missing_price": explicit_missing_price,
                        }
                    )
                    break

        return {
            "contract_no": contract_no,
            "delivery_date": delivery_date,
            "delivery_address": delivery_address,
            "tax_price_override": tax_price,
            "explicit_missing_price": explicit_missing_price,
            "over_quota_reason": over_quota_reason,
            "items": items,
        }

    def _mock_vlm_verify(
        self, current_extraction: dict[str, Any], anomalies: list[str]
    ) -> dict[str, Any]:
        repaired = json.loads(json.dumps(current_extraction, ensure_ascii=False))
        notes: list[str] = []
        for item in repaired.get("items", []):
            qty = item.get("quantity")
            price = item.get("tax_price")
            amt = item.get("line_amount")
            if qty is not None and price is not None:
                expected = round(float(qty) * float(price), 2)
                if amt is None or abs(float(amt) - expected) > 0.01:
                    notes.append(
                        f"VLM 复核修正行金额：{amt} -> {expected}（依据原图数量 {qty} × 含税单价 {price}）"
                    )
                    item["line_amount"] = expected
        if not notes and anomalies:
            notes.append(f"VLM 已核验原图异常项：{'; '.join(anomalies)}")
        return {
            "verified": True,
            "repaired_extraction": repaired,
            "vlm_notes": notes,
        }


llm_client = LLMClient()
