import hashlib
import hmac
from dataclasses import dataclass

import httpx

from app.config import Settings
from app.models import DiffComment, Finding, PullRequestFile, ReviewResult


@dataclass(frozen=True)
class DiffLine:
    path: str
    new_line: int


class GitHubService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def verify_signature(self, body: bytes, signature_header: str | None) -> bool:
        if not self.settings.github_webhook_secret or not signature_header:
            return False

        expected = hmac.new(
            self.settings.github_webhook_secret.encode("utf-8"),
            body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(signature_header, f"sha256={expected}")

    async def fetch_pull_request_files(
        self,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> list[PullRequestFile]:
        files: list[PullRequestFile] = []
        page = 1
        async with self._client() as client:
            while True:
                response = await client.get(
                    f"/repos/{owner}/{repo}/pulls/{pull_number}/files",
                    params={"per_page": 100, "page": page},
                )
                response.raise_for_status()
                batch = response.json()
                files.extend(PullRequestFile.model_validate(item) for item in batch)
                if len(batch) < 100:
                    return files
                page += 1

    async def fetch_authenticated_user_login(self) -> str | None:
        if not self.settings.github_token:
            return None

        async with self._client() as client:
            response = await client.get("/user")
            response.raise_for_status()
            login = response.json().get("login")
            return login if isinstance(login, str) and login else None

    async def create_pull_request_review(
        self,
        owner: str,
        repo: str,
        pull_number: int,
        result: ReviewResult,
        files: list[PullRequestFile],
    ) -> dict:
        comments, summary_findings = self.build_review_comments(result.findings, files)
        body = self._review_body(result, summary_findings)
        payload: dict = {"event": "COMMENT", "body": body}
        if comments:
            payload["comments"] = [comment.model_dump() for comment in comments]

        async with self._client() as client:
            response = await client.post(
                f"/repos/{owner}/{repo}/pulls/{pull_number}/reviews",
                json=payload,
            )
            response.raise_for_status()
            return response.json()

    def build_review_comments(
        self,
        findings: list[Finding],
        files: list[PullRequestFile],
    ) -> tuple[list[DiffComment], list[Finding]]:
        changed_lines = self._changed_lines(files)
        comments: list[DiffComment] = []
        summary_findings: list[Finding] = []

        for finding in findings:
            if finding.file_path and finding.line:
                if (finding.file_path, finding.line) in changed_lines:
                    comments.append(
                        DiffComment(
                            path=finding.file_path,
                            line=finding.line,
                            body=self.format_inline_comment(finding),
                        )
                    )
                    continue
            summary_findings.append(finding)

        return comments, summary_findings

    def format_inline_comment(self, finding: Finding) -> str:
        code = finding.code or "Not provided"
        return (
            f"**{finding.severity}: {finding.title}**\n\n"
            f"**Current code:**\n```text\n{code}\n```\n\n"
            f"**Impact:** {finding.impact}\n\n"
            f"**Recommended fix:** {finding.recommended_fix}\n\n"
            f"**Fixed line:**\n```text\n{finding.fixed_code or 'Needs project-specific context'}\n```"
        )

    def _review_body(self, result: ReviewResult, summary_findings: list[Finding]) -> str:
        lines = [
            "## AI Code Review",
            "",
            result.summary or "Review completed. See inline comments for details.",
        ]
        if summary_findings:
            lines.extend(["", "### Findings not tied to changed lines"])
            for finding in summary_findings:
                location = ""
                if finding.file_path and finding.line:
                    location = f" ({finding.file_path}:{finding.line})"
                lines.extend(
                    [
                        "",
                        f"**{finding.severity}: {finding.title}{location}**",
                        "",
                        "**Current code:**",
                        f"```text\n{finding.code or 'Not provided'}\n```",
                        f"**Impact:** {finding.impact}",
                        f"**Recommended fix:** {finding.recommended_fix}",
                        "**Fixed line:**",
                        f"```text\n{finding.fixed_code or 'Needs project-specific context'}\n```",
                    ]
                )
        return "\n".join(lines)

    def _changed_lines(self, files: list[PullRequestFile]) -> set[tuple[str, int]]:
        changed_lines: set[tuple[str, int]] = set()
        for file in files:
            if not file.patch:
                continue

            new_line: int | None = None
            for raw_line in file.patch.splitlines():
                if raw_line.startswith("@@"):
                    new_line = self._parse_new_start(raw_line)
                    continue

                if new_line is None:
                    continue

                if raw_line.startswith("+") and not raw_line.startswith("+++"):
                    changed_lines.add((file.filename, new_line))
                    new_line += 1
                elif raw_line.startswith("-") and not raw_line.startswith("---"):
                    continue
                else:
                    new_line += 1

        return changed_lines

    def _parse_new_start(self, hunk_header: str) -> int | None:
        marker = " +"
        start = hunk_header.find(marker)
        if start == -1:
            return None
        start += len(marker)
        end = start
        while end < len(hunk_header) and hunk_header[end] not in {",", " "}:
            end += 1
        try:
            return int(hunk_header[start:end])
        except ValueError:
            return None

    def _client(self) -> httpx.AsyncClient:
        if not self.settings.github_token:
            raise RuntimeError("GITHUB_TOKEN is not configured.")
        return httpx.AsyncClient(
            base_url="https://api.github.com",
            timeout=30,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.settings.github_token}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
