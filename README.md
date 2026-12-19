# Ajaia Docs
<!-- Setup and deployment guide for Ajaia Docs. -->

A lightweight collaborative document editor built with Python 3.11, SQLite, and vanilla HTML/CSS/JavaScript.

## What Is Included

1. **Document Creation & Editing**
   - Create, rename, edit, save, and delete documents.
   - Rich-text formatting toolbar: Normal text, H1, H2, H3, Bold, Italic, Underline, Bulleted list, Numbered list, and Clear formatting.
   - Debounced auto-save plus manual Save (`Ctrl+S` / `Cmd+S`) and Markdown export (`.md`).
2. **File Upload & Import**
   - Upload `.txt`, `.md`, or `.docx` files (up to 2 MB) to create a new editable document.
   - Preserves headings, lists, and inline bold/italic/underline formatting from `.md` and `.docx`.
   - Rejects empty files, files over 2 MB, and unsupported file extensions with clear error messages.
3. **Sharing & Access Control**
   - Each document has an owner and can be shared with other users as **Can edit** or **Can view**.
   - Sidebar filter tabs (`All`, `Owned`, `Shared`) and badges clearly separate owned vs. shared documents.
   - View-only documents show a read-only banner and disable editing controls on both the client and backend API.
4. **Persistence**
   - SQLite (`data.db`, configurable via `DB_PATH`) stores users, sessions, documents, and share permissions across restarts and browser refreshes.

## Seeded Demo Accounts

On first startup, the app seeds three demo accounts (password for all three: `demo123`) and sample documents:

- **Ava Patel** — `ava@ajaia.local` / `demo123`
- **Leo Kim** — `leo@ajaia.local` / `demo123`
- **Maya Chen** — `maya@ajaia.local` / `demo123`

You can also click any demo account directly on the sign-in screen, or register a new account.

## Run Locally

Requires **Python 3.11+** (no external packages or `pip install` needed).

```bash
python app.py
```

Open `http://localhost:8000` in your browser.

Optional environment variables:
- `PORT` (default `8000`)
- `DB_PATH` (default `./data.db`)

## Run Automated Tests

```bash
python -m unittest discover -s tests -v
```

The test suite in `tests/test_app.py` starts the server against a temporary SQLite database and verifies document CRUD + HTML sanitization, role-based sharing enforcement, and `.md`/`.docx` file imports (including invalid extension rejection).

## Deployment

### Option A: Vercel via GitHub
The repo includes `vercel.json` and `api/index.py` so you can import the GitHub repo directly in Vercel with no build config needed (`Framework Preset: Other`).
- Static files in `public/` are served directly by Vercel. API requests are routed to `api/index.py` using `vercel.json`.
- On Vercel (`VERCEL` env var set), SQLite defaults to `/tmp/data.db` and seeds the demo accounts automatically on cold start. Because Vercel serverless storage in `/tmp` is ephemeral across cold starts and instances, a persistent external database (e.g., Postgres) would be needed for durable production persistence on Vercel.

### Option B: Docker (Render / Railway / Fly.io)
The repo also includes a `Dockerfile` that runs `python app.py` on `$PORT` (default `8000`). You can deploy it directly on Render (Web Service -> Docker), Railway, or Fly.io with no paid services.

## Scope & Status

### Working
- Account sign-in, sign-up, and demo account switching
- Document creation, renaming, rich-text editing, auto-save, manual save, deletion, and `.md` export
- `.txt`, `.md`, and `.docx` upload/import with server-side parsing and HTML sanitization
- Owner/editor/viewer sharing permissions enforced on the backend
- Automated API & integration test suite

### Incomplete / Intentionally Cut
- Live multi-cursor real-time sync (WebSockets/CRDTs)
- Inline comments, suggestions, and document version history
- File attachments stored separately from document body

### Next Steps (with another 2-4 hours)
1. Add lightweight polling or WebSocket notifications so two open tabs see edits without refreshing.
2. Add document version snapshots before each save so users can restore earlier revisions.
3. Add a lightweight comment sidebar anchored to documents.
