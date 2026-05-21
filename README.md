# AI Code Review System

FastAPI app for reviewing code in three ways:

- Paste code into the web UI and get an AI review.
- Upload a source file and get an AI review.
- Receive GitHub pull request webhooks and post inline AI review comments on changed lines.
- The paste-code flow supports all programming languages; no language selector is required.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill in `.env` with:

- `OPENAI_API_KEY`
- `GITHUB_TOKEN`
- `GITHUB_WEBHOOK_SECRET`
- `GITHUB_URL` optionally points the Review PR button to your GitHub account or repository

Then run:

```powershell
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`.

## GitHub Webhook

In the repository settings, add a webhook:

- Payload URL: `https://your-public-url/api/github/webhook`
- Content type: `application/json`
- Secret: same value as `GITHUB_WEBHOOK_SECRET`
- Events: pull request events

For local testing, expose the FastAPI server with a tunnel such as ngrok, then use the public tunnel URL as the webhook payload URL.

The GitHub token needs permission to read pull requests and write pull request reviews.

For a fine-grained GitHub token, grant access to the repository you want to review and include pull request read/write permissions. Keep tokens in `.env`; do not paste GitHub tokens into issues, commits, or public chats.

Once the webhook is installed, the PR review flow is automatic: upload or edit files on a branch, open a pull request, and GitHub sends this app a `pull_request` webhook. The app reviews the changed lines and posts inline comments with severity, current code, impact, and recommended fix.

## Deploy on Render

This repo includes `render.yaml`, so Render can create the service from the repository.

1. Push this project to GitHub.
2. In Render, choose **New +** > **Blueprint**.
3. Connect `rozejanceva/ai-code-review`.
4. Render will read `render.yaml`.
5. Add the secret environment variables when Render asks:
   - `OPENAI_API_KEY`
   - `GITHUB_TOKEN`
   - `GITHUB_WEBHOOK_SECRET`
6. Deploy the service.

After deploy, copy the Render URL and use this GitHub webhook payload URL:

```text
https://your-render-service.onrender.com/api/github/webhook
```
