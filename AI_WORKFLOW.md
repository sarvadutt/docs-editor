# AI-Native Workflow Note
<!-- Records how AI tools were used during development. -->

## AI Tools Used
- **Antigravity coding assistant**: Used to scaffold the initial server routes, frontend layout, `.docx`/`.md` parsers, unit test skeleton, and documentation drafts.

## Where AI Materially Sped Up Work
- **Boilerplate & scaffolding**: Drafting the SQLite schema, REST endpoints, and CSS layout in one pass saved significant setup time.
- **`.docx` XML parsing**: Quickly mapping OpenXML tags (`w:pStyle`, `w:numPr`, `w:b`, `w:i`, `w:u`) to clean HTML tags without pulling in `python-docx`.
- **Test coverage**: Generating multipart form-data upload helpers and synthetic `.docx` zip payloads inside `tests/test_app.py`.

## What Was Changed or Rejected
- **Avoided heavy framework bloat**: Kept the stack to pure Python 3.11 + vanilla JS instead of multi-package setups (React + bundler + external database) that add setup friction and deployment complexity for a short timebox.
- **Fixed Python 3.11 syntax and regex issues**: Caught and fixed an invalid backslash escape in `mdToHtml` and an f-string backslash expression that fails under Python 3.11.
- **Kept code simple and readable**: Rejected overly abstracted repository/service layers and long variable naming in favor of direct SQLite queries, plain helper functions, and straightforward state management.
- **Refreshed collaborator list on modal open**: Updated `openShareModal` in `static/app.js` to fetch `/api/me` so newly registered users show up immediately in the share dropdown without a page reload.

## Verification
- **Automated tests**: Ran `python -m unittest discover -s tests -v` after final code edits; all 3 integration test suites (document CRUD + XSS sanitization, owner/edit/view access enforcement, and `.md`/`.docx`/invalid-file upload handling) passed.
- **Live server check**: Booted `app.py` and verified HTTP `200` responses for `/api/health`, `/`, `/style.css`, and `/app.js`.
