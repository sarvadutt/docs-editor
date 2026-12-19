import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Use a temporary database so test runs leave local documents untouched.
tmpDir = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(tmpDir.name, "test.db")

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app
from api import index as vercel_index

class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.dbPath = os.environ["DB_PATH"]
        app.initDb()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.AppHandler)
        cls.port = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()
    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        tmpDir.cleanup()
    def req(self, path, method="GET", data=None, cookie=None, headers=None):
        h = dict(headers or {})
        if cookie:
            h["Cookie"] = cookie
        body = None
        if isinstance(data, (dict, list)):
            body = json.dumps(data).encode("utf-8")
            h["Content-Type"] = "application/json"
        elif isinstance(data, bytes):
            body = data
        r = urllib.request.Request(self.base + path, data=body, headers=h, method=method)
        try:
            with urllib.request.urlopen(r) as res:
                raw = res.read().decode("utf-8")
                setCookie = res.headers.get("Set-Cookie", "")
                return res.status, json.loads(raw), setCookie
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8")
            return e.code, json.loads(raw), ""
    def login(self, email):
        code, res, sc = self.req("/api/login", "POST", {"email": email, "password": "demo123"})
        self.assertEqual(code, 200)
        cookie = sc.split(";")[0]
        return cookie, res["user"]
    def testCreateRenameSaveAndSanitize(self):
        cookie, _ = self.login("ava@ajaia.local")
        code, res, _ = self.req("/api/docs", "POST", {"title": "Draft Plan", "body": "<p>Hello</p>"}, cookie=cookie)
        self.assertEqual(code, 201)
        did = res["doc"]["id"]
        dirtyHtml = '<h1>Title</h1><p><b>Bold</b> <i>Ital</i> <u>Line</u></p><ul><li>One</li></ul><script>alert(1)</script>'
        code, res, _ = self.req(f"/api/docs/{did}", "PUT", {"title": "Renamed Plan", "body": dirtyHtml}, cookie=cookie)
        self.assertEqual(code, 200)
        self.assertEqual(res["doc"]["title"], "Renamed Plan")
        self.assertNotIn("<script>", res["doc"]["body"])
        self.assertIn("<b>Bold</b>", res["doc"]["body"])
        code, res, _ = self.req(f"/api/docs/{did}", "GET", cookie=cookie)
        self.assertEqual(code, 200)
        self.assertEqual(res["doc"]["title"], "Renamed Plan")
        self.assertIn("<li>One</li>", res["doc"]["body"])
    def testSharingPermissions(self):
        avaCookie, _ = self.login("ava@ajaia.local")
        leoCookie, leo = self.login("leo@ajaia.local")
        mayaCookie, _ = self.login("maya@ajaia.local")
        code, res, _ = self.req("/api/docs", "POST", {"title": "Shared Spec", "body": "<p>Start</p>"}, cookie=avaCookie)
        did = res["doc"]["id"]
        code, _, _ = self.req(f"/api/docs/{did}", "GET", cookie=mayaCookie)
        self.assertEqual(code, 403)
        code, res, _ = self.req(f"/api/docs/{did}/share", "POST", {"email": "leo@ajaia.local", "role": "view"}, cookie=avaCookie)
        self.assertEqual(code, 200)
        self.assertEqual(len(res["shares"]), 1)
        code, res, _ = self.req(f"/api/docs/{did}", "GET", cookie=leoCookie)
        self.assertEqual(code, 200)
        self.assertEqual(res["doc"]["access"], "view")
        code, _, _ = self.req(f"/api/docs/{did}", "PUT", {"body": "<p>Hack</p>"}, cookie=leoCookie)
        self.assertEqual(code, 403)
        code, _, _ = self.req(f"/api/docs/{did}/share", "POST", {"email": "leo@ajaia.local", "role": "edit"}, cookie=avaCookie)
        self.assertEqual(code, 200)
        code, res, _ = self.req(f"/api/docs/{did}", "PUT", {"body": "<p>Edited by Leo</p>"}, cookie=leoCookie)
        self.assertEqual(code, 200)
        self.assertIn("Edited by Leo", res["doc"]["body"])
        code, _, _ = self.req(f"/api/docs/{did}", "DELETE", cookie=leoCookie)
        self.assertEqual(code, 403)
        code, _, _ = self.req(f"/api/docs/{did}/share/{leo['id']}", "DELETE", cookie=avaCookie)
        self.assertEqual(code, 200)
        code, _, _ = self.req(f"/api/docs/{did}", "GET", cookie=leoCookie)
        self.assertEqual(code, 403)
    def uploadMultipart(self, cookie, fname, contentBytes):
        boundary = "----testboundary123"
        head = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{fname}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8")
        tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
        body = head + contentBytes + tail
        return self.req(
            "/api/docs/import",
            "POST",
            data=body,
            cookie=cookie,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Content-Length": str(len(body))}
        )
    def testFileImports(self):
        cookie, _ = self.login("ava@ajaia.local")
        code, res, _ = self.uploadMultipart(cookie, "notes.md", b"# Heading\n\n- **Bold** item\n- *Italic* item\n")
        self.assertEqual(code, 201)
        self.assertEqual(res["doc"]["title"], "notes")
        self.assertIn("<h1>Heading</h1>", res["doc"]["body"])
        self.assertIn("<li><b>Bold</b> item</li>", res["doc"]["body"])
        buf = io.BytesIO()
        xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body>'
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Docx Title</w:t></w:r></w:p>'
            '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Strong</w:t></w:r><w:r><w:t> text</w:t></w:r></w:p>'
            '</w:body></w:document>'
        )
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", xml)
        code, res, _ = self.uploadMultipart(cookie, "brief.docx", buf.getvalue())
        self.assertEqual(code, 201)
        self.assertEqual(res["doc"]["title"], "brief")
        self.assertIn("<h1>Docx Title</h1>", res["doc"]["body"])
        self.assertIn("<b>Strong</b> text", res["doc"]["body"])
        code, res, _ = self.uploadMultipart(cookie, "bad.exe", b"nope")
        self.assertEqual(code, 400)
        self.assertIn("supported", res["error"])
    def testStaticRootAndSignedSessionFallback(self):
        with urllib.request.urlopen(self.base + "/") as res:
            self.assertEqual(res.status, 200)
            self.assertIn("Ajaia Docs", res.read().decode("utf-8"))
        cookie, ava = self.login("ava@ajaia.local")
        con = app.getDb()
        try:
            con.execute("DELETE FROM sessions")
            con.commit()
        finally:
            con.close()
        code, res, _ = self.req("/api/me", cookie=cookie)
        self.assertEqual(code, 200)
        self.assertEqual(res["user"]["id"], ava["id"])
        code, _, _ = self.req("/api/logout", "POST", cookie=cookie)
        self.assertEqual(code, 200)
        code, _, _ = self.req("/api/me", cookie=cookie)
        self.assertEqual(code, 200)
        self.assertIsNone(self.req("/api/me", cookie=cookie)[1]["user"])
    def testVercelHandlerRewrite(self):
        self.assertTrue(issubclass(vercel_index.handler, BaseHTTPRequestHandler))
        vsrv = ThreadingHTTPServer(("127.0.0.1", 0), vercel_index.handler)
        vport = vsrv.server_address[1]
        vth = threading.Thread(target=vsrv.serve_forever, daemon=True)
        vth.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{vport}/api/index?__route=health") as res:
                self.assertEqual(res.status, 200)
                self.assertEqual(json.loads(res.read().decode("utf-8")), {"ok": True})
            req = urllib.request.Request(
                f"http://127.0.0.1:{vport}/api/index?__route=login",
                data=json.dumps({"email": "ava@ajaia.local", "password": "demo123"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as res:
                self.assertEqual(res.status, 200)
                cookie = res.headers.get("Set-Cookie", "").split(";")[0]
            docsReq = urllib.request.Request(
                f"http://127.0.0.1:{vport}/api/index?__route=docs",
                headers={"Cookie": cookie},
                method="GET",
            )
            with urllib.request.urlopen(docsReq) as res:
                self.assertEqual(res.status, 200)
                data = json.loads(res.read().decode("utf-8"))
                self.assertGreaterEqual(len(data["docs"]), 1)
        finally:
            vsrv.shutdown()
            vsrv.server_close()

if __name__ == "__main__":
    unittest.main()
