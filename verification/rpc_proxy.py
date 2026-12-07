"""Restricted JSON-RPC proxy (runs inside the sidecar container, stdlib only).

The Anvil container sits alone on an internal Docker network with no route
out. This proxy is the only thing attached to both that network and the
host-published port. It forwards single JSON-RPC requests whose method is in
the allowlist (the union of the verifier's per-phase methods) and refuses
everything else, including batches. Per-phase rules stay in verification.chain;
this is the second, process-external layer.

    python rpc_proxy.py <listen_port> <upstream_url> <comma-separated methods>
"""

import json
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 4 * 1024 * 1024


def make_handler(upstream, allowed):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, code, payload):
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                return self._reply(413, {"jsonrpc": "2.0", "id": None,
                                         "error": {"code": -32600, "message": "bad request size"}})
            raw = self.rfile.read(length)
            try:
                req = json.loads(raw)
            except ValueError:
                return self._reply(400, {"jsonrpc": "2.0", "id": None,
                                         "error": {"code": -32700, "message": "parse error"}})
            if not isinstance(req, dict):
                return self._reply(400, {"jsonrpc": "2.0", "id": None,
                                         "error": {"code": -32600, "message": "batches are not allowed"}})
            method = req.get("method")
            if method not in allowed:
                return self._reply(200, {"jsonrpc": "2.0", "id": req.get("id"),
                                         "error": {"code": -32601,
                                                   "message": f"method {method!r} blocked by the sandbox proxy"}})
            fwd = urllib.request.Request(upstream, data=raw, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(fwd, timeout=60) as resp:
                    data = resp.read()
            except OSError as exc:
                return self._reply(502, {"jsonrpc": "2.0", "id": req.get("id"),
                                         "error": {"code": -32603, "message": f"upstream: {exc}"}})
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._reply(405, {"error": "POST only"})

    return Handler


def main():
    port, upstream, methods = int(sys.argv[1]), sys.argv[2], set(sys.argv[3].split(","))
    ThreadingHTTPServer(("0.0.0.0", port), make_handler(upstream, methods)).serve_forever()


if __name__ == "__main__":
    main()
