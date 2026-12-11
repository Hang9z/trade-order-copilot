import uuid
from decimal import Decimal
from typing import Optional, Sequence

from pydantic import BaseModel
from rapidfuzz import fuzz

from app.adapters.llm_client import LLMClient, llm_client as default_llm_client
from app.models.material import Material


class MaterialMatchResult(BaseModel):
    matched: bool
    material_id: Optional[uuid.UUID] = None
    std_code: Optional[str] = None
    std_name: Optional[str] = None
    brand_spec: Optional[str] = None
    unit: Optional[str] = None
    fair_price: Optional[Decimal] = None
    price_tolerance_pct: Optional[Decimal] = None
    raw_material_text: str
    is_corrected: bool = False
    match_score: float = 0.0
    match_stage: str = "unmatched"  # rapidfuzz | llm | unmatched


def _normalize_text(text: str) -> str:
    return "".join(text.strip().lower().split())


def _score_material_candidate(raw_norm: str, material: Material) -> float:
    if not raw_norm:
        return 0.0
    targets = [material.std_code, material.std_name] + list(material.aliases or [])
    best = 0.0
    for target in targets:
        t_norm = _normalize_text(target)
        if not t_norm:
            continue
        if raw_norm == t_norm:
            return 1.0
        # Weighted combination handles minor phrasing differences cleanly
        r_ratio = fuzz.ratio(raw_norm, t_norm) / 100.0
        r_wratio = fuzz.WRatio(raw_norm, t_norm) / 100.0
        candidate_score = max(r_ratio, r_wratio * 0.96)
        if candidate_score > best:
            best = candidate_score
    return round(best, 4)


def _to_match_result(
    material: Material, raw_text: str, score: float, stage: str
) -> MaterialMatchResult:
    return MaterialMatchResult(
        matched=True,
        material_id=material.id,
        std_code=material.std_code,
        std_name=material.std_name,
        brand_spec=material.spec,
        unit=material.unit,
        fair_price=material.fair_price,
        price_tolerance_pct=material.price_tolerance_pct,
        raw_material_text=raw_text,
        is_corrected=(raw_text.strip() != material.std_name.strip()),
        match_score=round(score, 4),
        match_stage=stage,
    )


async def match_material(
    raw_text: str,
    materials: Sequence[Material],
    *,
    llm_client: Optional[LLMClient] = None,
    threshold: float = 0.85,
) -> MaterialMatchResult:
    """Two-stage material standardization: RapidFuzz first, then Top-10 LLM disambiguation."""
    cleaned = (raw_text or "").strip()
    if not cleaned or not materials:
        return MaterialMatchResult(
            matched=False,
            raw_material_text=cleaned,
            is_corrected=False,
            match_score=0.0,
            match_stage="unmatched",
        )

    raw_norm = _normalize_text(cleaned)
    scored: list[tuple[float, Material]] = [
        (_score_material_candidate(raw_norm, mat), mat) for mat in materials
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)

    best_score, best_mat = scored[0]
    if best_score >= threshold:
        return _to_match_result(best_mat, cleaned, best_score, "rapidfuzz")

    # Stage 2: Top-10 candidates passed to LLM semantic disambiguation
    top_candidates = scored[:10]
    candidate_dicts = [
        {
            "std_code": m.std_code,
            "std_name": m.std_name,
            "spec": m.spec,
            "unit": m.unit,
            "aliases": list(m.aliases or []),
        }
        for _, m in top_candidates
    ]
    client = llm_client or default_llm_client
    schema = {
        "title": "material_disambiguation",
        "type": "object",
        "properties": {
            "matched_std_code": {"type": ["string", "null"]},
            "confidence": {"type": "number"},
            "reason": {"type": "string"},
        },
        "required": ["matched_std_code", "confidence"],
    }
    llm_res = await client.structured_extract(
        system_prompt="你是大宗商贸物料标准化专家，请从候选中选择最匹配的 std_code。",
        user_prompt=f"原始物料描述：{cleaned}\n候选列表：{candidate_dicts}",
        response_schema=schema,
        context={
            "task": "material_disambiguate",
            "raw_text": cleaned,
            "candidates": candidate_dicts,
        },
    )
    matched_code = llm_res.get("matched_std_code")
    if matched_code:
        for _, m in top_candidates:
            if m.std_code == matched_code:
                conf = max(float(llm_res.get("confidence", best_score)), best_score)
                return _to_match_result(m, cleaned, conf, "llm")

    return MaterialMatchResult(
        matched=False,
        raw_material_text=cleaned,
        is_corrected=False,
        match_score=best_score,
        match_stage="unmatched",
    )
