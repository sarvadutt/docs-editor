# Local HTTP server and document API implementation.
import email
import hashlib
import html
from html.parser import HTMLParser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import io
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import time
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import zipfile

baseDir = os.path.dirname(os.path.abspath(__file__))
staticDir = os.path.join(baseDir, "public")
isServerless = bool(
    os.environ.get("VERCEL")
    or os.environ.get("VERCEL_ENV")
    or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
)
defaultDb = "/tmp/data.db" if isServerless else os.path.join(baseDir, "data.db")
dbPath = os.environ.get("DB_PATH", defaultDb)
sessionSecret = os.environ.get("SESSION_SECRET", "ajaia-docs-dev-session-secret").encode("utf-8")
sessionTtl = 7 * 24 * 3600
_initializedDbs = set()
maxFileSize = 2 * 1024 * 1024
allowedTags = {"p", "br", "b", "strong", "i", "em", "u", "h1", "h2", "h3", "ul", "ol", "li", "div", "span"}
voidTags = {"br"}
skipTags = {"script", "style", "iframe", "object", "embed"}

class CleanHtml(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out = []
        self.skipDepth = 0
    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t in skipTags:
            self.skipDepth += 1
            return
        if self.skipDepth > 0:
            return
        if t in allowedTags:
            self.out.append(f"<{t}>")
    def handle_endtag(self, tag):
        t = tag.lower()
        if t in skipTags:
            if self.skipDepth > 0:
                self.skipDepth -= 1
            return
        if self.skipDepth > 0:
            return
        if t in allowedTags and t not in voidTags:
            self.out.append(f"</{t}>")
    def handle_data(self, data):
        if self.skipDepth == 0:
            self.out.append(html.escape(data, quote=False))
    def handle_entityref(self, name):
        if self.skipDepth == 0:
            self.out.append(f"&{name};")
    def handle_charref(self, name):
        if self.skipDepth == 0:
            self.out.append(f"&#{name};")

def cleanHtml(raw):
    if not raw:
        return "<p></p>"
    p = CleanHtml()
    p.feed(raw)
    p.close()
    res = "".join(p.out).strip()
    return res if res else "<p></p>"

def hashPw(pw, salt=None):
    if not salt:
        salt = secrets.token_hex(8)
    h = hashlib.sha256((salt + ":" + pw).encode("utf-8")).hexdigest()
    return salt + "$" + h

def checkPw(pw, stored):
    parts = stored.split("$", 1)
    if len(parts) != 2:
        return False
    return secrets.compare_digest(hashPw(pw, parts[0]), stored)

def makeToken(uid):
    """Create an HMAC-signed session token so demo sessions survive cold starts."""
    ts = str(int(time.time()))
    nonce = secrets.token_hex(8)
    payload = f"{uid}.{ts}.{nonce}"
    sig = hmac.new(sessionSecret, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{payload}.{sig}"

def verifyToken(token):
    """Verify an HMAC-signed session token and return the user ID if valid."""
    parts = token.split(".")
    if len(parts) != 4:
        return None
    uid, ts, nonce, sig = parts
    if not uid or not ts.isdigit() or not nonce:
        return None
    if int(time.time()) - int(ts) > sessionTtl:
        return None
    payload = f"{uid}.{ts}.{nonce}"
    expected = hmac.new(sessionSecret, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(sig, expected):
        return None
    return uid

def getDb():
    con = sqlite3.connect(dbPath, timeout=15.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def ensureDb():
    """Ensure the SQLite database exists and is initialized for the active dbPath."""
    if dbPath not in _initializedDbs or not os.path.exists(dbPath):
        initDb()

def initDb():
    con = getDb()
    try:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            pw TEXT NOT NULL,
            color TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            uid TEXT NOT NULL,
            created INTEGER NOT NULL,
            FOREIGN KEY (uid) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS revoked_tokens (
            token TEXT PRIMARY KEY,
            revoked INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS docs (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            owner TEXT NOT NULL,
            created INTEGER NOT NULL,
            updated INTEGER NOT NULL,
            FOREIGN KEY (owner) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS shares (
            id TEXT PRIMARY KEY,
            did TEXT NOT NULL,
            uid TEXT NOT NULL,
            role TEXT NOT NULL,
            created INTEGER NOT NULL,
            UNIQUE(did, uid),
            FOREIGN KEY (did) REFERENCES docs(id) ON DELETE CASCADE,
            FOREIGN KEY (uid) REFERENCES users(id) ON DELETE CASCADE
        );
        """)
        cnt = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if cnt == 0:
            now = int(time.time())
            seedUsers = [
                ("u1", "Ava Patel", "ava@ajaia.local", hashPw("demo123"), "#2563eb"),
                ("u2", "Leo Kim", "leo@ajaia.local", hashPw("demo123"), "#059669"),
                ("u3", "Maya Chen", "maya@ajaia.local", hashPw("demo123"), "#d97706"),
            ]
            con.executemany("INSERT INTO users (id, name, email, pw, color) VALUES (?, ?, ?, ?, ?)", seedUsers)
            seedDocs = [
                ("d1", "Q3 Product Roadmap", "<h1>Q3 Product Roadmap</h1><p>Key priorities for our internal workspace tools:</p><ul><li><b>Document editor</b> with clean formatting</li><li><b>File import</b> for txt, md, and docx</li><li><b>Simple sharing</b> across teammates</li></ul>", "u1", now - 3600, now - 1200),
                ("d2", "Team Weekly Notes", "<h2>Weekly Sync</h2><p>Action items from Tuesday:</p><ol><li>Review upload limits</li><li>Test shared editing flow</li></ol>", "u1", now - 7200, now - 3600),
                ("d3", "API Integration Spec", "<h1>API Spec</h1><p>Endpoints cover <i>auth</i>, <i>docs</i>, and <i>sharing</i>. Keep payloads small and predictable.</p>", "u2", now - 5400, now - 1800),
            ]
            con.executemany("INSERT INTO docs (id, title, body, owner, created, updated) VALUES (?, ?, ?, ?, ?, ?)", seedDocs)
            con.execute("INSERT INTO shares (id, did, uid, role, created) VALUES (?, ?, ?, ?, ?)", ("s1", "d1", "u2", "edit", now - 1000))
            con.execute("INSERT INTO shares (id, did, uid, role, created) VALUES (?, ?, ?, ?, ?)", ("s2", "d3", "u1", "view", now - 900))
        con.commit()
        _initializedDbs.add(dbPath)
    finally:
        con.close()

def inlineMd(line):
    s = html.escape(line)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"__(.+?)__", r"<u>\1</u>", s)
    s = re.sub(r"\*(.+?)\*", r"<i>\1</i>", s)
    return s

def mdToHtml(text):
    lines = text.replace("\r\n", "\n").split("\n")
    out = []
    listType = None
    def closeList():
        nonlocal listType
        if listType:
            out.append(f"</{listType}>")
            listType = None
    for raw in lines:
        line = raw.strip()
        if not line:
            closeList()
            continue
        if line.startswith("### "):
            closeList()
            out.append(f"<h3>{inlineMd(line[4:])}</h3>")
        elif line.startswith("## "):
            closeList()
            out.append(f"<h2>{inlineMd(line[3:])}</h2>")
        elif line.startswith("# "):
            closeList()
            out.append(f"<h1>{inlineMd(line[2:])}</h1>")
        elif re.match(r"^[-*]\s+", line):
            if listType != "ul":
                closeList()
                listType = "ul"
                out.append("<ul>")
            item = inlineMd(re.sub(r"^[-*]\s+", "", line))
            out.append(f"<li>{item}</li>")
        elif re.match(r"^\d+\.\s+", line):
            if listType != "ol":
                closeList()
                listType = "ol"
                out.append("<ol>")
            item = inlineMd(re.sub(r"^\d+\.\s+", "", line))
            out.append(f"<li>{item}</li>")
        else:
            closeList()
            out.append(f"<p>{inlineMd(line)}</p>")
    closeList()
    return "".join(out) if out else "<p></p>"

def txtToHtml(text):
    lines = text.replace("\r\n", "\n").split("\n")
    out = [f"<p>{html.escape(l)}</p>" if l.strip() else "<p><br></p>" for l in lines]
    return "".join(out) if out else "<p></p>"

def docxToHtml(rawBytes):
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    try:
        with zipfile.ZipFile(io.BytesIO(rawBytes)) as zf:
            if "word/document.xml" not in zf.namelist():
                raise ValueError("Missing document content in docx")
            xmlData = zf.read("word/document.xml")
    except zipfile.BadZipFile:
        raise ValueError("Invalid docx file")
    root = ET.fromstring(xmlData)
    body = root.find("w:body", ns)
    if body is None:
        return "<p></p>"
    out = []
    inList = False
    for p in body.findall("w:p", ns):
        pPr = p.find("w:pPr", ns)
        style = ""
        isList = False
        if pPr is not None:
            pStyle = pPr.find("w:pStyle", ns)
            if pStyle is not None:
                style = pStyle.attrib.get(f"{{{ns['w']}}}val", "")
            if pPr.find("w:numPr", ns) is not None:
                isList = True
        runs = []
        for r in p.findall("w:r", ns):
            tNodes = r.findall("w:t", ns)
            chunk = "".join(t.text or "" for t in tNodes)
            if not chunk:
                continue
            chunk = html.escape(chunk)
            rPr = r.find("w:rPr", ns)
            if rPr is not None:
                if rPr.find("w:b", ns) is not None:
                    chunk = f"<b>{chunk}</b>"
                if rPr.find("w:i", ns) is not None:
                    chunk = f"<i>{chunk}</i>"
                if rPr.find("w:u", ns) is not None:
                    chunk = f"<u>{chunk}</u>"
            runs.append(chunk)
        textHtml = "".join(runs)
        if not textHtml.strip():
            if inList:
                out.append("</ul>")
                inList = False
            continue
        if isList:
            if not inList:
                out.append("<ul>")
                inList = True
            out.append(f"<li>{textHtml}</li>")
        else:
            if inList:
                out.append("</ul>")
                inList = False
            low = style.lower()
            if "heading1" in low or low == "title":
                out.append(f"<h1>{textHtml}</h1>")
            elif "heading2" in low:
                out.append(f"<h2>{textHtml}</h2>")
            elif "heading3" in low:
                out.append(f"<h3>{textHtml}</h3>")
            else:
                out.append(f"<p>{textHtml}</p>")
    if inList:
        out.append("</ul>")
    return "".join(out) if out else "<p></p>"

def parseFileToDoc(filename, rawBytes):
    if len(rawBytes) > maxFileSize:
        raise ValueError("File is too large (max 2MB)")
    if len(rawBytes) == 0:
        raise ValueError("File is empty")
    base = os.path.basename(filename or "Imported Document")
    stem, ext = os.path.splitext(base)
    ext = ext.lower()
    title = stem.strip() or "Imported Document"
    if ext == ".txt":
        text = rawBytes.decode("utf-8", errors="replace")
        return title, txtToHtml(text)
    if ext == ".md":
        text = rawBytes.decode("utf-8", errors="replace")
        return title, mdToHtml(text)
    if ext == ".docx":
        return title, docxToHtml(rawBytes)
    raise ValueError("Only .txt, .md, and .docx files are supported")

def parseMultipart(contentType, body):
    raw = b"Content-Type: " + contentType.encode("utf-8") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
    msg = email.message_from_bytes(raw)
    if not msg.is_multipart():
        return None, None
    for part in msg.get_payload():
        disp = part.get("Content-Disposition", "")
        fname = part.get_filename()
        if fname or "filename=" in disp:
            data = part.get_payload(decode=True)
            return fname or "upload.txt", data
    return None, None

def getDocAccess(con, did, uid):
    doc = con.execute("""
        SELECT d.*, u.name AS ownerName, u.email AS ownerEmail
        FROM docs d
        JOIN users u ON u.id = d.owner
        WHERE d.id = ?
    """, (did,)).fetchone()
    if not doc:
        return None, None
    if doc["owner"] == uid:
        return doc, "owner"
    sh = con.execute("SELECT role FROM shares WHERE did = ? AND uid = ?", (did, uid)).fetchone()
    if sh:
        return doc, sh["role"]
    return doc, None

def docDict(doc, access, shares=None):
    out = {
        "id": doc["id"],
        "title": doc["title"],
        "body": doc["body"],
        "owner": doc["owner"],
        "ownerName": doc["ownerName"],
        "ownerEmail": doc["ownerEmail"],
        "access": access,
        "created": doc["created"],
        "updated": doc["updated"],
    }
    if shares is not None:
        out["shares"] = shares
    return out

class AppHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return
    def sendJson(self, code, data, cookie=None):
        raw = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(raw)
    def readBody(self, maxSize):
        """Read request body from Content-Length or chunked Transfer-Encoding."""
        te = self.headers.get("Transfer-Encoding", "").lower()
        if "chunked" in te:
            buf = bytearray()
            while True:
                line = self.rfile.readline(64)
                if not line:
                    break
                sizeHex = line.split(b";", 1)[0].strip()
                try:
                    chunkLen = int(sizeHex, 16)
                except ValueError:
                    raise ValueError("Invalid chunked body")
                if chunkLen == 0:
                    self.rfile.readline(64)
                    break
                if len(buf) + chunkLen > maxSize:
                    raise ValueError("Request too large")
                buf.extend(self.rfile.read(chunkLen))
                self.rfile.read(2)
            return bytes(buf)
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("Invalid Content-Length")
        if size <= 0:
            return b""
        if size > maxSize:
            raise ValueError("Request too large")
        return self.rfile.read(size)
    def readJson(self):
        raw = self.readBody(maxFileSize)
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("Invalid JSON")
    def getUser(self, con):
        rawCookie = self.headers.get("Cookie", "")
        if not rawCookie:
            return None
        c = SimpleCookie()
        try:
            c.load(rawCookie)
        except Exception:
            return None
        if "sid" not in c:
            return None
        token = c["sid"].value
        row = con.execute("""
            SELECT u.id, u.name, u.email, u.color
            FROM sessions s
            JOIN users u ON u.id = s.uid
            WHERE s.token = ?
        """, (token,)).fetchone()
        if row:
            return dict(row)
        uid = verifyToken(token)
        if not uid:
            return None
        revoked = con.execute("SELECT 1 FROM revoked_tokens WHERE token = ?", (token,)).fetchone()
        if revoked:
            return None
        userRow = con.execute("SELECT id, name, email, color FROM users WHERE id = ?", (uid,)).fetchone()
        return dict(userRow) if userRow else None
    def serveStatic(self, path):
        rel = "index.html" if path == "/" else path.lstrip("/")
        if ".." in rel:
            self.send_error(403)
            return
        full = os.path.join(staticDir, rel)
        if not os.path.isfile(full):
            self.send_error(404)
            return
        ctype, _ = mimetypes.guess_type(full)
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            self.serveStatic(path)
            return
        ensureDb()
        con = getDb()
        try:
            if path == "/api/health":
                self.sendJson(200, {"ok": True})
                return
            if path == "/api/me":
                user = self.getUser(con)
                users = [dict(r) for r in con.execute("SELECT id, name, email, color FROM users ORDER BY name").fetchall()]
                self.sendJson(200, {"user": user, "users": users})
                return
            user = self.getUser(con)
            if not user:
                self.sendJson(401, {"error": "Please sign in first"})
                return
            if path == "/api/docs":
                ownedRows = con.execute("""
                    SELECT d.*, u.name AS ownerName, u.email AS ownerEmail,
                    (SELECT COUNT(*) FROM shares s WHERE s.did = d.id) AS shareCount
                    FROM docs d
                    JOIN users u ON u.id = d.owner
                    WHERE d.owner = ?
                    ORDER BY d.updated DESC
                """, (user["id"],)).fetchall()
                sharedRows = con.execute("""
                    SELECT d.*, u.name AS ownerName, u.email AS ownerEmail, s.role AS access
                    FROM shares s
                    JOIN docs d ON d.id = s.did
                    JOIN users u ON u.id = d.owner
                    WHERE s.uid = ?
                    ORDER BY d.updated DESC
                """, (user["id"],)).fetchall()
                docs = []
                for r in ownedRows:
                    d = docDict(r, "owner")
                    d["shareCount"] = r["shareCount"]
                    docs.append(d)
                for r in sharedRows:
                    d = docDict(r, r["access"])
                    docs.append(d)
                docs.sort(key=lambda x: x["updated"], reverse=True)
                self.sendJson(200, {"docs": docs})
                return
            m = re.match(r"^/api/docs/([a-zA-Z0-9_-]+)$", path)
            if m:
                did = m.group(1)
                doc, access = getDocAccess(con, did, user["id"])
                if not doc:
                    self.sendJson(404, {"error": "Document not found"})
                    return
                if not access:
                    self.sendJson(403, {"error": "You do not have access to this document"})
                    return
                shRows = con.execute("""
                    SELECT s.uid, s.role, u.name, u.email, u.color
                    FROM shares s
                    JOIN users u ON u.id = s.uid
                    WHERE s.did = ?
                    ORDER BY u.name
                """, (did,)).fetchall()
                shares = [dict(r) for r in shRows]
                self.sendJson(200, {"doc": docDict(doc, access, shares)})
                return
            self.sendJson(404, {"error": "Not found"})
        finally:
            con.close()
    def do_POST(self):
        path = urlparse(self.path).path
        ensureDb()
        con = getDb()
        try:
            if path == "/api/login":
                try:
                    data = self.readJson()
                except ValueError as e:
                    self.sendJson(400, {"error": str(e)})
                    return
                emailVal = (data.get("email") or "").strip().lower()
                pw = data.get("password") or ""
                row = con.execute("SELECT * FROM users WHERE email = ?", (emailVal,)).fetchone()
                if not row or not checkPw(pw, row["pw"]):
                    self.sendJson(401, {"error": "Invalid email or password"})
                    return
                token = makeToken(row["id"])
                con.execute("INSERT INTO sessions (token, uid, created) VALUES (?, ?, ?)", (token, row["id"], int(time.time())))
                con.commit()
                user = {"id": row["id"], "name": row["name"], "email": row["email"], "color": row["color"]}
                self.sendJson(200, {"user": user}, cookie=f"sid={token}; Path=/; HttpOnly; SameSite=Lax")
                return
            if path == "/api/register":
                try:
                    data = self.readJson()
                except ValueError as e:
                    self.sendJson(400, {"error": str(e)})
                    return
                name = (data.get("name") or "").strip()
                emailVal = (data.get("email") or "").strip().lower()
                pw = data.get("password") or ""
                if not name or not emailVal or len(pw) < 4:
                    self.sendJson(400, {"error": "Name, email, and password (min 4 chars) are required"})
                    return
                exists = con.execute("SELECT id FROM users WHERE email = ?", (emailVal,)).fetchone()
                if exists:
                    self.sendJson(400, {"error": "An account with this email already exists"})
                    return
                uid = "u_" + secrets.token_hex(6)
                colors = ["#2563eb", "#059669", "#d97706", "#7c3aed", "#db2777"]
                color = colors[sum(ord(c) for c in uid) % len(colors)]
                con.execute("INSERT INTO users (id, name, email, pw, color) VALUES (?, ?, ?, ?, ?)", (uid, name, emailVal, hashPw(pw), color))
                token = makeToken(uid)
                con.execute("INSERT INTO sessions (token, uid, created) VALUES (?, ?, ?)", (token, uid, int(time.time())))
                con.commit()
                user = {"id": uid, "name": name, "email": emailVal, "color": color}
                self.sendJson(201, {"user": user}, cookie=f"sid={token}; Path=/; HttpOnly; SameSite=Lax")
                return
            if path == "/api/logout":
                rawCookie = self.headers.get("Cookie", "")
                if rawCookie:
                    c = SimpleCookie()
                    try:
                        c.load(rawCookie)
                    except Exception:
                        c = None
                    if c and "sid" in c:
                        tok = c["sid"].value
                        con.execute("DELETE FROM sessions WHERE token = ?", (tok,))
                        con.execute("INSERT OR IGNORE INTO revoked_tokens (token, revoked) VALUES (?, ?)", (tok, int(time.time())))
                        con.commit()
                self.sendJson(200, {"ok": True}, cookie="sid=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")
                return
            user = self.getUser(con)
            if not user:
                self.sendJson(401, {"error": "Please sign in first"})
                return
            if path == "/api/docs":
                try:
                    data = self.readJson()
                except ValueError as e:
                    self.sendJson(400, {"error": str(e)})
                    return
                title = (data.get("title") or "Untitled Document").strip() or "Untitled Document"
                body = cleanHtml(data.get("body") or "<p></p>")
                did = "d_" + secrets.token_hex(6)
                now = int(time.time())
                con.execute("INSERT INTO docs (id, title, body, owner, created, updated) VALUES (?, ?, ?, ?, ?, ?)", (did, title[:140], body, user["id"], now, now))
                con.commit()
                doc, access = getDocAccess(con, did, user["id"])
                self.sendJson(201, {"doc": docDict(doc, access, [])})
                return
            if path == "/api/docs/import":
                ctype = self.headers.get("Content-Type", "")
                try:
                    rawBody = self.readBody(maxFileSize + 8192)
                except ValueError as e:
                    msg = str(e)
                    code = 413 if "large" in msg.lower() else 400
                    self.sendJson(code, {"error": "File is too large (max 2MB)" if code == 413 else msg})
                    return
                if not rawBody:
                    self.sendJson(400, {"error": "No file uploaded"})
                    return
                fname, fileData = parseMultipart(ctype, rawBody)
                if not fname or fileData is None:
                    self.sendJson(400, {"error": "Missing file field"})
                    return
                try:
                    title, body = parseFileToDoc(fname, fileData)
                except ValueError as e:
                    self.sendJson(400, {"error": str(e)})
                    return
                did = "d_" + secrets.token_hex(6)
                now = int(time.time())
                con.execute("INSERT INTO docs (id, title, body, owner, created, updated) VALUES (?, ?, ?, ?, ?, ?)", (did, title[:140], cleanHtml(body), user["id"], now, now))
                con.commit()
                doc, access = getDocAccess(con, did, user["id"])
                self.sendJson(201, {"doc": docDict(doc, access, [])})
                return
            m = re.match(r"^/api/docs/([a-zA-Z0-9_-]+)/share$", path)
            if m:
                did = m.group(1)
                doc, access = getDocAccess(con, did, user["id"])
                if not doc:
                    self.sendJson(404, {"error": "Document not found"})
                    return
                if access != "owner":
                    self.sendJson(403, {"error": "Only the owner can share this document"})
                    return
                try:
                    data = self.readJson()
                except ValueError as e:
                    self.sendJson(400, {"error": str(e)})
                    return
                emailVal = (data.get("email") or "").strip().lower()
                role = data.get("role") or "edit"
                if role not in ("edit", "view"):
                    self.sendJson(400, {"error": "Role must be edit or view"})
                    return
                target = con.execute("SELECT id, name, email, color FROM users WHERE email = ?", (emailVal,)).fetchone()
                if not target:
                    self.sendJson(404, {"error": "User not found"})
                    return
                if target["id"] == user["id"]:
                    self.sendJson(400, {"error": "You already own this document"})
                    return
                now = int(time.time())
                existing = con.execute("SELECT id FROM shares WHERE did = ? AND uid = ?", (did, target["id"])).fetchone()
                if existing:
                    con.execute("UPDATE shares SET role = ? WHERE id = ?", (role, existing["id"]))
                else:
                    con.execute("INSERT INTO shares (id, did, uid, role, created) VALUES (?, ?, ?, ?, ?)", ("s_" + secrets.token_hex(6), did, target["id"], role, now))
                con.commit()
                shRows = con.execute("""
                    SELECT s.uid, s.role, u.name, u.email, u.color
                    FROM shares s
                    JOIN users u ON u.id = s.uid
                    WHERE s.did = ?
                    ORDER BY u.name
                """, (did,)).fetchall()
                self.sendJson(200, {"shares": [dict(r) for r in shRows]})
                return
            self.sendJson(404, {"error": "Not found"})
        finally:
            con.close()
    def do_PUT(self):
        path = urlparse(self.path).path
        ensureDb()
        con = getDb()
        try:
            user = self.getUser(con)
            if not user:
                self.sendJson(401, {"error": "Please sign in first"})
                return
            m = re.match(r"^/api/docs/([a-zA-Z0-9_-]+)$", path)
            if m:
                did = m.group(1)
                doc, access = getDocAccess(con, did, user["id"])
                if not doc:
                    self.sendJson(404, {"error": "Document not found"})
                    return
                if access not in ("owner", "edit"):
                    self.sendJson(403, {"error": "You have view-only access to this document"})
                    return
                try:
                    data = self.readJson()
                except ValueError as e:
                    self.sendJson(400, {"error": str(e)})
                    return
                title = doc["title"]
                if "title" in data:
                    t = (data.get("title") or "").strip()
                    if not t:
                        self.sendJson(400, {"error": "Title cannot be empty"})
                        return
                    title = t[:140]
                body = doc["body"]
                if "body" in data:
                    body = cleanHtml(data.get("body") or "")
                now = int(time.time())
                con.execute("UPDATE docs SET title = ?, body = ?, updated = ? WHERE id = ?", (title, body, now, did))
                con.commit()
                doc, access = getDocAccess(con, did, user["id"])
                shRows = con.execute("""
                    SELECT s.uid, s.role, u.name, u.email, u.color
                    FROM shares s
                    JOIN users u ON u.id = s.uid
                    WHERE s.did = ?
                    ORDER BY u.name
                """, (did,)).fetchall()
                self.sendJson(200, {"doc": docDict(doc, access, [dict(r) for r in shRows])})
                return
            self.sendJson(404, {"error": "Not found"})
        finally:
            con.close()
    def do_DELETE(self):
        path = urlparse(self.path).path
        ensureDb()
        con = getDb()
        try:
            user = self.getUser(con)
            if not user:
                self.sendJson(401, {"error": "Please sign in first"})
                return
            m = re.match(r"^/api/docs/([a-zA-Z0-9_-]+)$", path)
            if m:
                did = m.group(1)
                doc, access = getDocAccess(con, did, user["id"])
                if not doc:
                    self.sendJson(404, {"error": "Document not found"})
                    return
                if access != "owner":
                    self.sendJson(403, {"error": "Only the owner can delete this document"})
                    return
                con.execute("DELETE FROM docs WHERE id = ?", (did,))
                con.commit()
                self.sendJson(200, {"ok": True})
                return
            m = re.match(r"^/api/docs/([a-zA-Z0-9_-]+)/share/([a-zA-Z0-9_-]+)$", path)
            if m:
                did, uid = m.group(1), m.group(2)
                doc, access = getDocAccess(con, did, user["id"])
                if not doc:
                    self.sendJson(404, {"error": "Document not found"})
                    return
                if access != "owner":
                    self.sendJson(403, {"error": "Only the owner can manage sharing"})
                    return
                con.execute("DELETE FROM shares WHERE did = ? AND uid = ?", (did, uid))
                con.commit()
                shRows = con.execute("""
                    SELECT s.uid, s.role, u.name, u.email, u.color
                    FROM shares s
                    JOIN users u ON u.id = s.uid
                    WHERE s.did = ?
                    ORDER BY u.name
                """, (did,)).fetchall()
                self.sendJson(200, {"shares": [dict(r) for r in shRows]})
                return
            self.sendJson(404, {"error": "Not found"})
        finally:
            con.close()

def runServer(port=None):
    initDb()
    p = port or int(os.environ.get("PORT", "8000"))
    srv = ThreadingHTTPServer(("0.0.0.0", p), AppHandler)
    print(f"Ajaia Docs running on http://localhost:{p}")
    srv.serve_forever()

if __name__ == "__main__":
    runServer()
