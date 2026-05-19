from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.models import PasteReviewRequest
from app.services.github_service import GitHubService
from app.services.review_service import ReviewService
from app.services.upload_service import read_source_upload


app = FastAPI(title=settings.app_name)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


def get_review_service() -> ReviewService:
    return ReviewService(settings)


def get_github_service() -> GitHubService:
    return GitHubService(settings)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "app_name": settings.app_name},
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}


@app.get("/api/github/status")
async def github_status() -> dict[str, bool | str]:
    return {
        "configured": bool(settings.github_token and settings.github_webhook_secret),
        "has_token": bool(settings.github_token),
        "has_webhook_secret": bool(settings.github_webhook_secret),
        "github_url": settings.github_url,
    }


@app.post("/api/reviews/paste")
async def review_paste(
    payload: PasteReviewRequest,
    review_service: ReviewService = Depends(get_review_service),
):
    try:
        return await review_service.review_code(
            payload.code,
            source_type="paste",
            language=payload.language,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/reviews/upload")
async def review_upload(
    file: UploadFile,
    review_service: ReviewService = Depends(get_review_service),
):
    filename, code = await read_source_upload(file, settings.max_upload_bytes)
    try:
        return await review_service.review_code(
            code,
            source_type="upload",
            source_path=filename,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/github/webhook")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str | None = Header(default=None),
    github_service: GitHubService = Depends(get_github_service),
    review_service: ReviewService = Depends(get_review_service),
):
    body = await request.body()
    if not github_service.verify_signature(body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Invalid GitHub webhook signature.")

    if x_github_event != "pull_request":
        return {"status": "ignored", "reason": "unsupported_event"}

    payload = await request.json()
    if payload.get("action") not in {"opened", "synchronize", "reopened"}:
        return {"status": "ignored", "reason": "unsupported_action"}

    background_tasks.add_task(process_pull_request, payload, github_service, review_service)
    return {"status": "accepted"}


async def process_pull_request(
    payload: dict,
    github_service: GitHubService,
    review_service: ReviewService,
) -> None:
    repo_info = payload["repository"]
    owner = repo_info["owner"]["login"]
    repo = repo_info["name"]
    pull_number = payload["pull_request"]["number"]

    files = await github_service.fetch_pull_request_files(owner, repo, pull_number)
    result = await review_service.review_pr_diff(files)
    await github_service.create_pull_request_review(owner, repo, pull_number, result, files)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": str(exc)})
