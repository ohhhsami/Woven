"""The daemon must not hold file descriptors it no longer needs.

It runs under macOS's default soft limit of 256 open files, and a long
session ran out (screen capture could not start osascript: EMFILE). Three
things held descriptors:

- every finished run stays in RUNS with its Popen, and nothing closed the
  child's stdin/stdout/stderr pipes (`_close_child_pipes` in the drains);
- the API proxy kept every idle keep-alive connection forever (Handler.timeout);
- the soft limit itself was never raised (`_raise_fd_limit`).

Run: `python3 editor/tests/test_fd_hygiene.py` (no pytest required).
"""

import http.client
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import anthropic_evict_proxy as proxy  # noqa: E402
import serve  # noqa: E402


def test_child_pipes_close_after_exit():
    proc = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.readline()"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # Still running: stdin stays open (a live run is written through it).
    serve._close_child_pipes(proc, ("stdin", "stdout"))
    assert not proc.stdin.closed, "stdin closed while the process is alive"
    assert proc.stdout.closed, "stdout not closed after its drain stopped"
    proc.stdin.write(b"\n")
    proc.stdin.flush()
    proc.wait(timeout=10)
    serve._close_child_pipes(proc, ("stdin",))
    serve._close_child_pipes(proc, ("stderr",))
    assert proc.stdin.closed and proc.stderr.closed
    # Closing twice is harmless, and a non-Popen driver is left alone.
    serve._close_child_pipes(proc, ("stdin", "stdout", "stderr"))
    serve._close_child_pipes(object(), ("stdin",))


def test_drains_close_pipes_of_a_finished_run():
    proc = subprocess.Popen([sys.executable, "-c", "print('hi')"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    state = serve.RunState("fdtest0000000001", proc, "claude", "main", "freeform", "fd test")
    t1 = threading.Thread(target=serve._drain_stdout, args=(state,))
    t2 = threading.Thread(target=serve._drain_stderr, args=(state,))
    t1.start(); t2.start()
    t1.join(30); t2.join(30)
    assert proc.poll() is not None
    assert proc.stdin.closed and proc.stdout.closed and proc.stderr.closed, \
        "a finished run still holds its pipes"
    assert not state.is_live


def _upstream():
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n)
            body = b'{"ok":true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_proxy_drops_idle_keepalive():
    up = _upstream()
    old = proxy.Handler.timeout
    proxy.Handler.timeout = 1
    try:
        base = proxy.start_in_background("http://127.0.0.1:%d" % up.server_address[1])
        assert base, "proxy did not start"
        port = int(base.rsplit(":", 1)[1])
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("POST", "/v1/messages", body=b"{}", headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        assert resp.status == 200, resp.status
        assert resp.read() == b'{"ok":true}'
        assert (resp.getheader("Keep-Alive") or "").startswith("timeout="), resp.getheaders()
        sock = conn.sock
        time.sleep(2.5)
        # The proxy closed the idle connection: a read sees EOF at once.
        sock.settimeout(2)
        try:
            data = sock.recv(1)
        except (ConnectionResetError, socket.timeout) as e:
            data = e
        assert data == b"", "idle keep-alive connection still open: %r" % (data,)
        conn.close()
    finally:
        proxy.Handler.timeout = old
        up.shutdown()


def test_fd_limit_raised():
    code = ("import sys, resource; sys.path.insert(0, %r); "
            "resource.setrlimit(resource.RLIMIT_NOFILE, (256, resource.getrlimit(resource.RLIMIT_NOFILE)[1])); "
            "import serve; serve._raise_fd_limit(); "
            "print(resource.getrlimit(resource.RLIMIT_NOFILE)[0])") % os.path.dirname(HERE)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    soft = int(out.stdout.strip().splitlines()[-1])
    assert soft > 256, "soft limit not raised: %d" % soft


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:
                failed += 1
                print("FAIL", name, "-", type(e).__name__, e)
    sys.exit(1 if failed else 0)
