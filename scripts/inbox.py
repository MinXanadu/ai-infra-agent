"""Loopback-only report inbox. Exposes HTML views and report IDs only."""
import json
from pathlib import Path
import desk
from example import sample
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
def server(base, port=8765):
    class Inbox(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}",
                                                f"localhost:{self.server.server_port}"):
                return self.send_error(403)
            mime = "text/html"
            if self.path == "/":
                data = PAGE
            elif self.path in ("/api/dashboard", "/api/demo"):
                mime = "application/json"
                try:
                    data = json.dumps(sample() if self.path == "/api/demo" else desk.dashboard(base), allow_nan=False)
                except Exception:
                    return self.send_error(503, "Cannot verify research ledger")
            elif self.path == "/index":
                data = json.dumps([(p.parent.name, json.loads(p.read_text())["notify"])
                                   for p in sorted(base.glob("????-??-??-*/brief.json"), reverse=True)])
                mime = "application/json"
            elif re.fullmatch(r"/\d{4}-\d\d-\d\d-(daily|weekly|quarterly)", self.path):
                path = base / self.path[1:] / "brief.html"
                if not path.is_file():
                    return self.send_error(404)
                data = path.read_text()
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data.encode())

    return ThreadingHTTPServer(("127.0.0.1", port), Inbox)


def serve(base):
    with server(base) as http:
        print("http://127.0.0.1:8765", flush=True)
        http.serve_forever()
