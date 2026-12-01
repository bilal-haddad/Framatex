from app.hybrid_intelligence import verification_plan


def test_hybrid_plan_keeps_human_validation_and_routes_uncertainty():
    plan = verification_plan(
        method="image_ocr",
        limitations=[],
        sources=[{"method": "image_ocr", "ocr_engine": "paddle", "text": "Client Atlas"}],
        fields=[{"key": "client", "status": "proposed", "confidence": .78}],
        classification={"decisive": True, "ambiguous": False},
    )
    assert plan["engine"] == "paddle"
    assert plan["stages"] == ["format_reader", "ocr", "business_rules", "human_validation"]
    assert plan["requires_human_validation"] is True
    assert plan["ai_allowed"] is False


def test_hybrid_plan_escalates_ambiguous_values_without_auto_correction():
    plan = verification_plan(
        method="pdf_text",
        limitations=[{"code": "page_unreadable"}],
        sources=[],
        fields=[{"key": "quantite", "status": "ambiguous", "confidence": .58}],
        classification={"decisive": False, "ambiguous": True},
    )
    assert "targeted_second_read" in plan["stages"]
    assert plan["uncertain_fields"] == ["quantite"]
    assert plan["ai_allowed"] is True
    assert plan["requires_human_validation"] is True
