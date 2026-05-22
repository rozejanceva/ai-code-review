import hashlib
import hmac

from app.config import Settings
from app.models import Finding, PullRequestFile, ReviewResult
from app.services.github_service import GitHubService


def test_verify_signature_accepts_valid_signature() -> None:
    service = GitHubService(
        Settings(github_webhook_secret="secret", github_token="token")
    )
    body = b'{"action":"opened"}'
    digest = hmac.new(b"secret", body, hashlib.sha256).hexdigest()

    assert service.verify_signature(body, f"sha256={digest}") is True


def test_verify_signature_rejects_invalid_signature() -> None:
    service = GitHubService(
        Settings(github_webhook_secret="secret", github_token="token")
    )

    assert service.verify_signature(b"{}", "sha256=bad") is False


def test_build_review_comments_maps_only_added_lines() -> None:
    service = GitHubService(Settings(github_token="token"))
    files = [
        PullRequestFile(
            filename="bad_code_python.py",
            patch=(
                "@@ -57,3 +57,4 @@\n"
                " safe = True\n"
                "+calculation = eval(user_data.get(\"formula\", \"0\"))\n"
                "-old_call()\n"
                "+return calculation\n"
            ),
        )
    ]
    findings = [
        Finding(
            severity="HIGH",
            title="Code injection vulnerability detected",
            file_path="bad_code_python.py",
            line=58,
            code='calculation = eval(user_data.get("formula", "0"))',
            impact="This could cause issues in production.",
            recommended_fix="Use a safe expression parser.",
            fixed_code='calculation = safe_parse(user_data.get("formula", "0"))',
        ),
        Finding(
            severity="LOW",
            title="Context-only issue",
            file_path="bad_code_python.py",
            line=57,
            code="safe = True",
            impact="This is not on a changed line.",
            recommended_fix="Move to summary.",
            fixed_code=None,
        ),
    ]

    comments, summary = service.build_review_comments(findings, files)

    assert len(comments) == 1
    assert comments[0].path == "bad_code_python.py"
    assert comments[0].line == 58
    assert comments[0].side == "RIGHT"
    assert "**HIGH: Code injection vulnerability detected**" in comments[0].body
    assert "**Fixed line:**" in comments[0].body
    assert "safe_parse" in comments[0].body
    assert len(summary) == 1


def test_review_body_includes_unmapped_findings() -> None:
    service = GitHubService(Settings(github_token="token"))
    result = ReviewResult(
        review="Review completed.",
        source_type="github_pr",
        model="test-model",
        findings=[],
    )
    unmapped = [
        Finding(
            severity="MEDIUM",
            title="Unmapped problem",
            file_path="app.py",
            line=10,
            code="x = risky()",
            impact="Risky behavior.",
            recommended_fix="Make it safer.",
            fixed_code="x = safe()",
        )
    ]

    body = service._review_body(result, unmapped)

    assert "Findings not tied to changed lines" in body
    assert "Unmapped problem" in body
    assert "x = safe()" in body
