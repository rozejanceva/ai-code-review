import hashlib
import hmac

from fastapi.testclient import TestClient

from app.main import app, get_github_service, get_review_service
from app.models import ReviewResult


class FakeReviewService:
    async def review_code(self, code: str, **kwargs):
        return ReviewResult(
            review=f"Reviewed {len(code)} chars.",
            findings=[],
            source_type=kwargs["source_type"],
            model="fake",
        )


class FakeGitHubService:
    def verify_signature(self, body: bytes, signature_header: str | None) -> bool:
        digest = hmac.new(b"secret", body, hashlib.sha256).hexdigest()
        return signature_header == f"sha256={digest}"


def test_health() -> None:
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_paste_review_route() -> None:
    app.dependency_overrides[get_review_service] = lambda: FakeReviewService()
    client = TestClient(app)

    response = client.post("/api/reviews/paste", json={"code": "print('hello')"})

    app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["review"] == "Reviewed 14 chars."


def test_github_webhook_ignores_unsupported_event_with_valid_signature() -> None:
    app.dependency_overrides[get_github_service] = lambda: FakeGitHubService()
    client = TestClient(app)
    body = b'{"action":"opened"}'
    digest = hmac.new(b"secret", body, hashlib.sha256).hexdigest()

    response = client.post(
        "/api/github/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": f"sha256={digest}",
            "X-GitHub-Event": "push",
            "Content-Type": "application/json",
        },
    )

    app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["status"] == "ignored"


def test_github_status_does_not_expose_token() -> None:
    client = TestClient(app)

    response = client.get("/api/github/status")

    assert response.status_code == 200
    data = response.json()
    assert "github_token" not in data
    assert "github_webhook_secret" not in data
    assert data["github_url"].startswith("https://github.com")
