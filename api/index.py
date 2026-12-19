# Adapter for requests routed through Vercel.
import os
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as docs_app

docs_app.initDb()


class handler(docs_app.AppHandler):
    """Vercel Python serverless entrypoint forwarding /api/* requests to AppHandler."""

    def dispatch(self, method):
        parts = urlsplit(self.path)
        query = parse_qs(parts.query, keep_blank_values=True)
        route = query.pop("__route", None)
        if route is not None:
            target = "/api/" + route[0].lstrip("/")
            rest = urlencode(query, doseq=True)
            self.path = f"{target}?{rest}" if rest else target
        return method(self)

    def do_GET(self):
        return self.dispatch(docs_app.AppHandler.do_GET)

    def do_POST(self):
        return self.dispatch(docs_app.AppHandler.do_POST)

    def do_PUT(self):
        return self.dispatch(docs_app.AppHandler.do_PUT)

    def do_DELETE(self):
        return self.dispatch(docs_app.AppHandler.do_DELETE)
