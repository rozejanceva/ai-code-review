from app.config import Settings
from app.services.review_service import ReviewService


def test_parse_openai_json_from_output_text() -> None:
    service = ReviewService(Settings(openai_api_key="key"))
    payload = {
        "output": [
            {
                "content": [
                    {
                        "type": "output_text",
                        "text": '{"summary":"Looks good","findings":[]}',
                    }
                ]
            }
        ]
    }

    parsed = service._parse_openai_json(payload)

    assert parsed == {"summary": "Looks good", "findings": []}


def test_render_review_includes_finding_details() -> None:
    service = ReviewService(Settings(openai_api_key="key"))
    result = service._to_review_result(
        {
            "summary": "One issue found.",
            "findings": [
                {
                    "severity": "HIGH",
                    "title": "Unsafe eval",
                    "file_path": "app.py",
                    "line": 12,
                    "code": "eval(value)",
                    "impact": "Code execution.",
                    "recommended_fix": "Avoid eval.",
                    "fixed_code": "safe_parse(value)",
                }
            ],
        },
        source_type="paste",
    )

    assert "**HIGH: Unsafe eval (app.py:12)**" in result.review
    assert "eval(value)" in result.review
    assert "**Right code:**" in result.review
    assert "safe_parse(value)" in result.review
