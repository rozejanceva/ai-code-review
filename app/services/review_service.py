import json
from typing import Any

import httpx

from app.config import Settings
from app.models import Finding, PullRequestFile, ReviewResult, SourceType


REVIEW_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "severity": {
                        "type": "string",
                        "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"],
                    },
                    "title": {"type": "string"},
                    "file_path": {"type": ["string", "null"]},
                    "line": {"type": ["integer", "null"]},
                    "code": {"type": ["string", "null"]},
                    "impact": {"type": "string"},
                    "recommended_fix": {"type": "string"},
                    "fixed_code": {"type": ["string", "null"]},
                },
                "required": [
                    "severity",
                    "title",
                    "file_path",
                    "line",
                    "code",
                    "impact",
                    "recommended_fix",
                    "fixed_code",
                ],
            },
        },
    },
    "required": ["summary", "findings"],
}


class ReviewService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def review_code(
        self,
        code: str,
        *,
        source_type: SourceType,
        language: str | None = None,
        source_path: str | None = None,
    ) -> ReviewResult:
        context = f"Language: {language or 'unknown'}\nFile: {source_path or 'pasted code'}"
        payload = await self._request_review(
            user_content=f"{context}\n\n```text\n{code}\n```",
            inline_only=False,
        )
        return self._to_review_result(payload, source_type=source_type)

    async def review_pr_diff(self, files: list[PullRequestFile]) -> ReviewResult:
        diff_text = "\n\n".join(
            f"File: {file.filename}\nStatus: {file.status or 'modified'}\nPatch:\n{file.patch or ''}"
            for file in files
            if file.patch
        )
        if not diff_text.strip():
            return ReviewResult(
                summary="No reviewable source diff was found in this pull request.",
                review="No reviewable source diff was found in this pull request.",
                findings=[],
                source_type="github_pr",
                model=self.settings.openai_model,
            )

        payload = await self._request_review(user_content=diff_text, inline_only=True)
        return self._to_review_result(payload, source_type="github_pr")

    async def _request_review(self, *, user_content: str, inline_only: bool) -> dict[str, Any]:
        if not self.settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured.")

        system_prompt = (
            "You are a senior code reviewer. Find concrete bugs, security issues, "
            "performance risks, and maintainability problems. Be precise and avoid style-only "
            "nitpicks. Return strict JSON that matches the schema. Each finding must be written "
            "for a GitHub review comment in this exact style: severity plus a short title, "
            "current code, impact, recommended fix, and right code. Titles should look like "
            "'Code injection vulnerability detected', not full sentences. Impact and "
            "recommended_fix must each be one clear sentence. fixed_code must contain only "
            "the corrected replacement line or the smallest corrected snippet for the specific "
            "issue. Do not return the whole file, whole class, or whole function. Use null only "
            "when the right code depends on missing project context."
        )
        if inline_only:
            system_prompt += (
                " For pull requests, only report findings that are visible in the changed "
                "diff lines. Include file_path and the new-file line number for every finding "
                "when possible. The line number must be an added line from the PR diff, because "
                "GitHub inline review comments can only be attached to changed lines."
            )

        body = {
            "model": self.settings.openai_model,
            "input": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "code_review",
                    "schema": REVIEW_JSON_SCHEMA,
                    "strict": True,
                }
            },
        }

        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.openai.com/v1/responses",
                headers={
                    "Authorization": f"Bearer {self.settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
            response.raise_for_status()
            return self._parse_openai_json(response.json())

    def _parse_openai_json(self, raw_response: dict[str, Any]) -> dict[str, Any]:
        text = raw_response.get("output_text")
        if not text:
            for item in raw_response.get("output", []):
                for content in item.get("content", []):
                    if content.get("type") in {"output_text", "text"} and content.get("text"):
                        text = content["text"]
                        break
                if text:
                    break

        if not text:
            raise ValueError("OpenAI response did not include review text.")

        return json.loads(text)

    def _to_review_result(self, payload: dict[str, Any], *, source_type: SourceType) -> ReviewResult:
        findings = [Finding.model_validate(item) for item in payload.get("findings", [])]
        summary = payload.get("summary", "").strip()
        return ReviewResult(
            summary=summary,
            review=self._render_review(summary, findings),
            findings=findings,
            source_type=source_type,
            model=self.settings.openai_model,
        )

    def _render_review(self, summary: str, findings: list[Finding]) -> str:
        if not findings:
            return summary or "No blocking issues found."

        sections = [summary.strip() or "AI code review findings:"]
        for finding in findings:
            location = ""
            if finding.file_path and finding.line:
                location = f" ({finding.file_path}:{finding.line})"
            sections.append(
                "\n".join(
                    [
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
            )
        return "\n\n".join(sections)
