"""Decision policy for document intelligence.

The policy is deliberately deterministic: extraction and exact checks happen
locally first, while a human remains responsible for every sensitive value.
Gemini may later consume this plan, but it cannot change the selected stages.
"""
from __future__ import annotations


def verification_plan(*, method: str, limitations: list[dict], fields: list[dict], classification: dict,
                      sources: list[dict] | None = None) -> dict:
    limitations = limitations or []
    field_count = len(fields)
    uncertain = [field["key"] for field in fields if field.get("status") == "ambiguous" or field.get("confidence", 0) < .7]
    ocr_used = method.endswith("_ocr") or method == "pdf_hybrid"
    native_used = method in {"pdf_text", "pdf_hybrid", "docx_text", "xlsx_values", "plain_text", "email_text"}
    stages = ["native_extraction" if native_used else "format_reader"]
    if ocr_used:
        stages.append("ocr")
    stages.append("business_rules")
    if limitations or uncertain or classification.get("ambiguous") or not classification.get("decisive"):
        stages.append("targeted_second_read")
    stages.append("human_validation")
    # This is a routing score, never an assertion that a value is correct.
    score = 1.0
    score -= min(.55, .15 * len(limitations))
    score -= min(.35, .12 * len(uncertain))
    if not classification.get("decisive"):
        score -= .15
    engines = sorted({item.get("ocr_engine") for item in (sources or []) if item.get("ocr_engine")})
    return {
        "stages": stages,
        "engine": engines[0] if len(engines) == 1 else engines or None,
        "field_count": field_count,
        "uncertain_fields": sorted(set(uncertain)),
        "limitations": [item.get("code") for item in limitations],
        "reliability_score": round(max(0.0, min(1.0, score)), 2),
        "requires_human_validation": True,
        "ai_allowed": bool(uncertain or limitations or not classification.get("decisive")),
    }
