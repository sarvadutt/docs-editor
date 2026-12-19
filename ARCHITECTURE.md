# Architecture Note
<!-- Summarizes the project's architectural decisions. -->

## Prioritization & Scope Decisions

Within a 4-6 hour timebox, I prioritized a reliable end-to-end product slice over breadth:

1. **Zero-dependency backend (`http.server` + `sqlite3`)**: Instead of spending setup time on build pipelines, ORMs, or third-party auth providers, the backend uses Python 3.11's standard library (`ThreadingHTTPServer`, `sqlite3`, `zipfile`, `xml.etree.ElementTree`, `html.parser`). Any reviewer can run `python app.py` immediately without installing packages or configuring external services.
2. **HTML rich-text with server-side sanitization**: The browser editor uses `contenteditable` with formatting controls for headings (`h1`-`h3`), inline styles (`b`, `i`, `u`), and lists (`ul`, `ol`). Rather than trusting raw HTML from the client, `CleanHtml` in `app.py` parses and whitelists safe tags on every write to prevent XSS while preserving document structure.
3. **Product-relevant file import (`.txt`, `.md`, `.docx`)**: Instead of storing opaque binary blobs, uploaded files are converted directly into editable rich-text documents. `.docx` files are parsed directly from `word/document.xml` inside the zip archive so headings, lists, and bold/italic/underline runs carry over cleanly.
4. **Explicit ownership and role-based sharing**: Documents store an `owner` ID, and the `shares` table maps `(did, uid)` to `edit` or `view`. Every read, update, delete, and share endpoint checks permissions server-side (`getDocAccess`) rather than relying on UI hiding alone.

## Tradeoffs

- **SQLite vs. Postgres**: SQLite makes local setup and single-container deployment effortless. For multi-instance horizontal scaling, swapping `getDb()` to Postgres would be the next step.
- **`contenteditable` vs. ProseMirror/TipTap**: Keeping the frontend dependency-free avoids Node/bundler overhead and keeps the editor fast and easy to follow, at the cost of relying on browser `execCommand` behavior for inline formatting.
- **Save-based persistence vs. real-time CRDT**: Debounced auto-save plus explicit Save keeps state simple and predictable. Concurrent editing by two users at the exact same second is last-write-wins rather than live merged.
