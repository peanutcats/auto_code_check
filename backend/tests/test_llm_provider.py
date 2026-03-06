from app.core.config import settings
from app.services.llm_provider import _extract_json_payload, _normalize_grade_result, get_provider_status, test_provider_connection as probe_provider_connection


def test_extract_json_payload_from_markdown_block() -> None:
    payload = _extract_json_payload(
        """```json
{"suggested_score": 88, "dimension_scores": {"正确性": 40, "结构设计": 20, "代码规范": 18, "可读性": 10}, "overall_comment": "ok", "strengths": ["a"], "issues": ["b"], "suggestions": ["c"], "risk_flags": []}
```"""
    )
    assert payload["suggested_score"] == 88


def test_normalize_grade_result_clamps_score() -> None:
    result = _normalize_grade_result(
        {
            "suggested_score": 120,
            "dimension_scores": {"正确性": "30", "结构设计": 20, "代码规范": 20, "可读性": 10},
            "overall_comment": "完成度较高",
            "strengths": ["结构清晰"],
            "issues": ["边界条件不足"],
            "suggestions": ["补充异常处理"],
            "risk_flags": [],
        },
        100,
        "demo-model",
        "{}",
    )
    assert result.suggested_score == 100
    assert result.dimension_scores["正确性"] == 30


def test_provider_connection_for_mock_mode() -> None:
    original_provider = settings.llm_provider
    try:
        settings.llm_provider = "mock"
        result = probe_provider_connection()
        assert result["success"] is True
        assert result["provider"] == "mock"
    finally:
        settings.llm_provider = original_provider


def test_provider_status_contains_masked_api_key() -> None:
    original_provider = settings.llm_provider
    original_api_key = settings.llm_api_key
    original_base_url = settings.llm_base_url
    original_model = settings.llm_model
    try:
        settings.llm_provider = "openai-compatible"
        settings.llm_api_key = "sk-demo-secret"
        settings.llm_base_url = ""
        settings.llm_model = "demo-model"
        status = get_provider_status()
        assert status["api_key_configured"] is True
        assert status["api_key_masked"].startswith("sk-d")
        assert status["ready"] is False
    finally:
        settings.llm_provider = original_provider
        settings.llm_api_key = original_api_key
        settings.llm_base_url = original_base_url
        settings.llm_model = original_model
