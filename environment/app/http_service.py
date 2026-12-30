"""Real TCP HTTP service for the checkout hub.

The server is a ThreadingHTTPServer bound to a real port. Domain
operations arrive as injected callbacks built by the application
entry point, so this module never captures a stale copy of the
checkout, webhook, saga or relay behaviour.
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .store import CheckoutError


def _json_bytes(payload):
    return json.dumps(payload, sort_keys=True).encode("utf-8")


def make_handler(callbacks):
    class CheckoutHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            return None

        def _send(self, status, payload):
            body = _json_bytes(payload)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8"))

        def do_GET(self):
            path = urlparse(self.path).path
            try:
                if path == "/health":
                    result = callbacks["health"]()
                    self._send(200 if result.get("ok") else 503, result)
                elif path == "/ready":
                    result = callbacks["ready"]()
                    self._send(200 if result.get("ok") else 503, result)
                elif path == "/report":
                    self._send(200, callbacks["report"]())
                elif path == "/state":
                    self._send(200, callbacks["state"]())
                else:
                    self._send(404, {"error": "not_found"})
            except CheckoutError as exc:
                self._send(400, {"error": exc.code})
            except Exception as exc:
                self._send(500, {"error": type(exc).__name__,
                                 "detail": str(exc)[:200]})

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._read_json()
                if path == "/seed":
                    self._send(200, callbacks["seed"](body))
                elif path == "/checkout":
                    self._send(200, callbacks["checkout"](body))
                elif path == "/webhook":
                    self._send(200, callbacks["webhook"](body))
                elif path == "/recover":
                    self._send(200, callbacks["recover"](body))
                elif path == "/relay":
                    self._send(200, callbacks["relay"](body))
                elif path == "/admin/saga-pending":
                    self._send(200, callbacks["saga_pending"](body))
                elif path == "/admin/outbox-stall":
                    self._send(200, callbacks["outbox_stall"](body))
                else:
                    self._send(404, {"error": "not_found"})
            except CheckoutError as exc:
                self._send(400, {"error": exc.code})
            except (ValueError, KeyError, TypeError) as exc:
                self._send(400, {"error": "bad_request",
                                 "detail": str(exc)[:200]})
            except Exception as exc:
                self._send(500, {"error": type(exc).__name__,
                                 "detail": str(exc)[:200]})

    return CheckoutHandler


def make_server(store, callbacks, host="127.0.0.1", port=0):
    """Build a ThreadingHTTPServer; the caller owns serve and close."""
    server = ThreadingHTTPServer((host, port), make_handler(callbacks))
    server.daemon_threads = True
    server.checkout_store = store
    return server


def serve(store, callbacks, host="0.0.0.0", port=8080):
    server = make_server(store, callbacks, host=host, port=port)
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return server


def routes():
    return [
        "GET /health",
        "GET /ready",
        "GET /report",
        "GET /state",
        "POST /seed",
        "POST /checkout",
        "POST /webhook",
        "POST /recover",
        "POST /relay",
        "POST /admin/saga-pending",
        "POST /admin/outbox-stall",
    ]
