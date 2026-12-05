#!/usr/bin/env python3
"""Local preview: serves the site with the right MIME types and the 404 fallback.
    python3 -I tools/serve.py [port]      -> http://127.0.0.1:8000
"""
import http.server
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".wasm": "application/wasm", ".js": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml"}

    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(ROOT), **k)

    def end_headers(self):
        # Same caching policy as .htaccess. Unchanged files answer 304 (Last-Modified, handled by
        # SimpleHTTPRequestHandler). After editing anything in assets/, run tools/build_pages.py so
        # pages link the new ?v=<hash> URL; otherwise the browser keeps the year-long cached copy.
        path = self.path.split("?", 1)[0].lower()
        if path.startswith("/assets/"):
            policy = "public, max-age=31536000, immutable"
        elif path.endswith((".png", ".jpg", ".jpeg", ".gif", ".zip")):
            policy = "public, max-age=2592000"
        else:
            policy = "no-cache"
        self.send_header("Cache-Control", policy)
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        if code == 404 and self.command == "GET":
            body = (ROOT / "404.html").read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().send_error(code, message, explain)


    def do_POST(self):
        """Dev-only sink for tools/capture.js: POST /__snap?id=<app>&n=<k> with a PNG body."""
        from urllib.parse import urlparse, parse_qs
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path != "/__snap" or self.client_address[0] != "127.0.0.1":
            return self.send_error(404)
        out = ROOT / "tools/_snaps"
        if "done" in q:
            (out / "DONE").parent.mkdir(parents=True, exist_ok=True)
            (out / "DONE").write_text("done\n")
        else:
            app = q["id"][0]
            n = int(q["n"][0])
            if not app.replace("-", "").isalnum():
                return self.send_error(400)
            d = out / app
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{n:02d}.png").write_bytes(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f"http://127.0.0.1:{port}")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
