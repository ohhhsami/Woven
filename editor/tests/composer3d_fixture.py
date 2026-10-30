"""Local browser fixture using the real write and render handlers, isolated files."""
import ast
import contextlib
import http.server
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import urllib.parse
import base64

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
ROOT = EDITOR / "tests/.composer3d-output/project"
ROOT.mkdir(parents=True, exist_ok=True)
tree = ast.parse((EDITOR / "serve.py").read_text())
handler = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "H")
names = {"_render_3d", "_write_text", "_write_binary"}
methods = [n for n in handler.body if isinstance(n, ast.FunctionDef) and n.name in names]
safe = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_safe_join")


def resolve(qs, require_explicit=False):
    if qs.get("project") != ["fixture"]:
        raise ValueError("Explicit fixture project is required")
    return str(ROOT)


namespace = dict(os=os, re=re, json=json, tempfile=tempfile, base64=base64,
                 resolve_project_root=resolve, _history_bracket=lambda *a, **k: contextlib.nullcontext(),
                 _qs_get=lambda qs, key: (qs.get(key) or [""])[0])
exec(compile(ast.Module(body=[safe, *methods], type_ignores=[]), "render-handler", "exec"), namespace)


class Fixture(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _reply(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self, max_bytes):
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= max_bytes:
            raise ValueError("Invalid payload size")
        return json.loads(self.rfile.read(size))

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        handler = {"/__write_text": "_write_text", "/__write_binary": "_write_binary", "/__render_3d": "_render_3d"}.get(url.path)
        if handler:
            return getattr(self, handler)(urllib.parse.parse_qs(url.query))
        return self._reply(404, {"error": "Unknown fixture endpoint"})

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/fixture":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b'<!doctype html><meta charset="utf-8"><div id="root"></div>')
            return
        if path == "/__kinds/registry":
            from kinds.registry import to_jsonable
            return self._reply(200, to_jsonable())
        if path.startswith("/__"):
            return self._reply(200, {})
        return super().do_GET()

    def translate_path(self, path):
        parsed = urllib.parse.urlparse(path)
        rel = urllib.parse.unquote(parsed.path).lstrip("/")
        if rel.startswith("source/"):
            resolve(urllib.parse.parse_qs(parsed.query))
            return namespace["_safe_join"](str(ROOT), rel)
        return str(EDITOR.parent / rel)


for name in names:
    setattr(Fixture, name, namespace[name])

if __name__ == "__main__":
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    print(server.server_port, flush=True)
    server.serve_forever()
