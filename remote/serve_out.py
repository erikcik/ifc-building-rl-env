"""Serve one folder read-only under a secret URL prefix, for the dashboard to pull from (through a Cloudflare tunnel).

usage: python serve_out.py <folder> <token> [port]
  GET /<token>/index.json   -> {"files": [{"path", "size", "mtime"}]} for every file under <folder>
  GET /<token>/<path>       -> that file (supports Range: bytes=N- for appending logs)
Anything else is a 404: no directory listings, no paths outside <folder>.
"""
import json, os, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

ROOT, TOKEN = os.path.realpath(sys.argv[1]), sys.argv[2]
PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 8800


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _send(self, code, body=b"", ctype="application/octet-stream", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        prefix = f"/{TOKEN}/"
        if not self.path.startswith(prefix):
            return self._send(404)
        rel = unquote(self.path[len(prefix):].split("?")[0])
        if rel == "index.json":
            files = []
            for dp, _, fs in os.walk(ROOT):
                for f in fs:
                    full = os.path.join(dp, f)
                    st = os.stat(full)
                    files.append({"path": os.path.relpath(full, ROOT), "size": st.st_size, "mtime": st.st_mtime})
            return self._send(200, json.dumps({"files": files}).encode(), "application/json")
        full = os.path.realpath(os.path.join(ROOT, rel))
        if not full.startswith(ROOT + os.sep) or not os.path.isfile(full):
            return self._send(404)
        start = 0
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes=") and rng.endswith("-"):
            start = int(rng[6:-1] or 0)
        with open(full, "rb") as fh:
            fh.seek(start)
            body = fh.read()
        return self._send(206 if start else 200, body, extra={"X-Start": str(start)})


ThreadingHTTPServer((os.environ.get("BIND", "0.0.0.0"), PORT), Handler).serve_forever()   # RunPod's proxy reaches the container interface
