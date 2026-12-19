# Submission Checklist
<!-- Submission links and project inventory. -->

## Links (Fill in after external upload/deploy/recording)
- **Google Drive Folder URL**: `<https://drive.google.com/drive/folders/1MfDVP3SQaYXG-kqyQUXdfkWXLCwqq31z?usp=drive_link>`
- **Live Deployment URL**: `<https://docs-editor-zeta.vercel.app/>`
- **Walkthrough Video URL**: `<ADD_LOOM_OR_YOUTUBE_LINK>` (also stored in `WALKTHROUGH_URL.txt`)

## Seeded Test Accounts
- `ava@ajaia.local` / `demo123` (Ava Patel)
- `leo@ajaia.local` / `demo123` (Leo Kim)
- `maya@ajaia.local` / `demo123` (Maya Chen)

## Included Files
- `app.py` — Python 3.11 HTTP server, SQLite persistence, auth/session handling, HTML sanitizer, `.txt`/`.md`/`.docx` parser, and sharing endpoints
- `api/index.py`, `vercel.json` — Vercel Python serverless entrypoint and URL rewrites for GitHub-to-Vercel deployment
- `static/index.html`, `static/style.css`, `static/app.js` — Rich-text editor UI, document list with Owned/Shared filters, file import, and sharing modal
- `tests/test_app.py` — End-to-end automated unit/integration tests
- `Dockerfile`, `.dockerignore`, `.gitignore` — Container packaging for cloud deployment
- `README.md` — Local setup, run instructions, test commands, and scope notes
- `ARCHITECTURE.md` — Prioritization and architecture tradeoff note
- `AI_WORKFLOW.md` — AI tooling, changes/rejections, and verification note
- `WALKTHROUGH_URL.txt` — Placeholder for the 3-5 minute walkthrough video link
- `SUBMISSION.md` — This inventory file
