"""An in-repo mock of the OBO Travel MCP server, for tests and examples.

It listens on 127.0.0.1 on a free port and answers from tests/fixtures/*.json.
Every request is recorded so tests can count calls and read headers.

Modes (set ``server.mode``):
  "ok"            normal answers
  "rate_limited"  tools/call answers a RATE_LIMITED tool error with Retry-After;
                  other methods answer JSON-RPC error -32000
  "tool_error"    tools/call answers a tool error with ``server.error_code``
  "http503"       HTTP 503 with Retry-After
  "malformed"     HTTP 200 with a body that is not JSON
  "http400"       HTTP 400 with JSON-RPC error -32700, as for a parse error
  "http503json"   HTTP 503 with a plain JSON body (not JSON-RPC) and Retry-After
  "http401"       HTTP 401, as for a key the server does not accept
  "redirect"      HTTP 302 from /mcp to /elsewhere on the same server

Run it by hand with ``python tests/mock_server.py``; it prints its URL.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_BODY = 64 * 1024

RETRYABLE = {
    "NO_AVAILABILITY",
    "UPSTREAM_TIMEOUT",
    "UPSTREAM_ERROR",
    "RATE_LIMITED",
    "OFFER_EXPIRED",
    "PRICE_CHANGED",
    "TOOL_BUDGET_EXCEEDED",
    "INTERNAL",
}


def load_fixture(name: str) -> Any:
    with open(os.path.join(FIXTURES, name + ".json"), encoding="utf-8") as fh:
        return json.load(fh)


class _Handler(BaseHTTPRequestHandler):
    server_version = "obo-travel-mock"

    def log_message(self, format: str, *args: Any) -> None:  # keep test output quiet
        return

    def _send(self, status: int, body: Optional[bytes], headers: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        if body is not None:
            self.send_header("Content-Length", str(len(body)))
        else:
            self.send_header("Content-Length", "0")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, status: int, payload: Any, headers: Optional[Dict[str, str]] = None) -> None:
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        self._send(status, json.dumps(payload).encode("utf-8"), h)

    def do_GET(self) -> None:
        self._send(405, b"")

    def do_POST(self) -> None:
        mock: "MockMcpServer" = self.server.mock  # type: ignore[attr-defined]
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        record = {"path": self.path, "headers": dict(self.headers.items()), "body": None}
        mock.requests.append(record)

        if self.path.split("?")[0] != "/mcp":
            return self._send(404, b"")
        if mock.mode == "http503json":
            return self._json(503, {"error": {"code": "UNAVAILABLE", "message": "Down for maintenance."}}, {"Retry-After": "60"})
        if mock.mode == "http401":
            return self._json(401, {"error": {"code": "INVALID_API_KEY", "message": "Key not accepted."}})
        if mock.mode == "redirect":
            host, port = self.server.server_address[:2]
            return self._send(302, b"", {"Location": "http://{}:{}/elsewhere".format(host, port)})
        if mock.mode == "http503":
            return self._send(503, b"Service unavailable", {"Retry-After": "120", "Content-Type": "text/plain"})
        if mock.mode == "http400":
            return self._json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
        if length > MAX_BODY:
            return self._json(413, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Body too large"}})
        try:
            message = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
        record["body"] = message
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            return self._json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}})
        if "id" not in message:
            return self._send(202, None)
        if mock.mode == "malformed":
            return self._send(200, b"{this is not json", {"Content-Type": "application/json"})

        msg_id = message["id"]
        method = message["method"]
        params = message.get("params") if isinstance(message.get("params"), dict) else {}

        if mock.mode == "rate_limited" and method not in ("tools/call", "ping"):
            return self._json(200, {"jsonrpc": "2.0", "id": msg_id, "error": {
                "code": -32000, "message": "Rate limit reached.",
                "data": {"code": "RATE_LIMITED", "retry_after_seconds": 42}}})

        if method == "initialize":
            asked = params.get("protocolVersion")
            version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
            result: Dict[str, Any] = {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "obo-travel-mock", "version": "0.0.0"},
                "instructions": "Mock server for tests. Read only.",
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = load_fixture("tools_list")
        elif method == "tools/call":
            return self._tools_call(mock, msg_id, params)
        else:
            return self._json(200, {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": "Method not found"}})
        return self._json(200, {"jsonrpc": "2.0", "id": msg_id, "result": result})

    def _tool_error(self, msg_id: Any, code: str, details: Dict[str, Any], headers: Optional[Dict[str, str]] = None) -> None:
        error = {
            "code": code,
            "message": "Mock tool error {}.".format(code),
            "retryable": code in RETRYABLE,
            "suggested_action": "Mock suggested action.",
            "details": details,
        }
        result = {
            "content": [{"type": "text", "text": json.dumps({"error": error})}],
            "structuredContent": {"error": error},
            "isError": True,
            "_meta": {"correlation_id": "corr_mock_error"},
        }
        self._json(200, {"jsonrpc": "2.0", "id": msg_id, "result": result}, headers)

    def _tools_call(self, mock: "MockMcpServer", msg_id: Any, params: Dict[str, Any]) -> None:
        name = params.get("name")
        if mock.mode == "rate_limited":
            return self._tool_error(msg_id, "RATE_LIMITED", {"retry_after_seconds": 30}, {"Retry-After": "30"})
        if mock.mode == "tool_error":
            return self._tool_error(msg_id, mock.error_code, dict(mock.error_details))
        if not isinstance(name, str) or not os.path.exists(os.path.join(FIXTURES, name + ".json")) or name == "tools_list":
            return self._tool_error(msg_id, "INVALID_INPUT", {"tool": name})
        structured = load_fixture(name)
        result = {
            "content": [{"type": "text", "text": json.dumps(structured)}],
            "structuredContent": structured,
            "isError": False,
            "_meta": {"correlation_id": "corr_mock_0001"},
        }
        self._json(200, {"jsonrpc": "2.0", "id": msg_id, "result": result})


class MockMcpServer:
    """Start with ``start()``, stop with ``stop()``; ``url`` is the MCP endpoint."""

    def __init__(self) -> None:
        self.mode = "ok"
        self.error_code = "INVALID_INPUT"
        self.error_details: Dict[str, Any] = {}
        self.requests: List[Dict[str, Any]] = []
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._httpd.mock = self  # type: ignore[attr-defined]
        self._httpd.daemon_threads = True
        self._thread: Optional[threading.Thread] = None

    @property
    def url(self) -> str:
        host, port = self._httpd.server_address[:2]
        return "http://{}:{}/mcp".format(host, port)

    def reset(self) -> None:
        self.mode = "ok"
        self.error_code = "INVALID_INPUT"
        self.error_details = {}
        self.requests.clear()

    def start(self) -> "MockMcpServer":
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()

    def calls(self) -> List[Dict[str, Any]]:
        """Recorded JSON-RPC bodies, in order."""
        return [r["body"] for r in self.requests]


if __name__ == "__main__":
    server = MockMcpServer()
    print(server.url, flush=True)
    try:
        server._httpd.serve_forever()
    except KeyboardInterrupt:
        pass
