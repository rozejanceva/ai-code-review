from typing import Literal

from pydantic import BaseModel, Field


Severity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
SourceType = Literal["paste", "upload", "github_pr"]


class Finding(BaseModel):
    severity: Severity = "LOW"
    title: str
    file_path: str | None = None
    line: int | None = None
    code: str | None = None
    impact: str
    recommended_fix: str
    fixed_code: str | None = None


class ReviewResult(BaseModel):
    summary: str = ""
    review: str
    findings: list[Finding] = Field(default_factory=list)
    source_type: SourceType
    model: str


class PasteReviewRequest(BaseModel):
    code: str = Field(min_length=1, max_length=200_000)
    language: str | None = Field(default=None, max_length=40)


class PullRequestFile(BaseModel):
    filename: str
    patch: str | None = None
    status: str | None = None


class DiffComment(BaseModel):
    path: str
    line: int
    side: Literal["RIGHT"] = "RIGHT"
    body: str
