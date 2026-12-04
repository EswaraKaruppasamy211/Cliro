from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from datetime import datetime
from urllib.parse import parse_qs, urlsplit
from http.client import HTTPConnection
from uuid import uuid4

from cliro_datetime import answer_local_datetime


HOST = "127.0.0.1"
PORT = int(os.environ.get("CLIRO_PYTHON_API_PORT", "3002"))
LEGACY_BACKEND_PORT = int(os.environ.get("CLIRO_LEGACY_BACKEND_PORT", "3001"))
_ALLOWED_ORIGIN = re.compile(r"^https?://(?:localhost|127\.0\.0\.1|\[::1\]):\d+$")
_HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}


class CliroHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CLIRO-Python"

    def do_OPTIONS(self) -> None:
        if not self._check_origin():
            return
        origin = self.headers.get("Origin")
        self.send_response(204)
        self._add_cors_headers(origin)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        if not self._check_origin():
            return
        if urlsplit(self.path).path == "/api/python/health":
            self._send_json(200, {"status": "online", "runtime": "python"})
            return
        self._proxy_request()

    def do_POST(self) -> None:
        if not self._check_origin():
            return
        if urlsplit(self.path).path == "/api/ai/chat":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            result = self._local_datetime_result(body or b"")
            if result is not None:
                query = parse_qs(urlsplit(self.path).query)
                if query.get("stream") == ["true"]:
                    self._send_event_stream(result)
                else:
                    self._send_json(200, result)
                return
            self._proxy_request(body, body_already_read=True)
            return
        self._proxy_request()

    def do_PUT(self) -> None:
        self._proxy_request()

    def do_PATCH(self) -> None:
        self._proxy_request()

    def do_DELETE(self) -> None:
        self._proxy_request()

    def _local_datetime_result(self, body_bytes: bytes) -> dict[str, str] | None:
        try:
            if not body_bytes or len(body_bytes) > 1024 * 1024:
                return None
            body = json.loads(body_bytes)
        except (ValueError, json.JSONDecodeError):
            return None

        if not isinstance(body, dict) or not isinstance(body.get("prompt"), str):
            return None
        answer = answer_local_datetime(body["prompt"])
        if answer is None:
            return None
        return {
            "type": "AI_RESPONSE",
            "answer": answer,
            "response": answer,
            "provider": "PYTHON_LOCAL_TIME",
        }

    def _send_event_stream(self, result: dict[str, str]) -> None:
        origin = self.headers.get("Origin")
        request_id = str(uuid4())
        timestamp = datetime.now().astimezone().isoformat()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self._add_cors_headers(origin)
        self.end_headers()

        for stage, message in (
            ("REQUEST_RECEIVED", "Request received by CLIRO."),
            ("QUERY_CLASSIFICATION", "Local date/time request."),
            ("RESPONSE_READY", "Response ready from the computer's local clock."),
        ):
            self._write_event({
                "activity": {
                    "stage": stage,
                    "status": "COMPLETED",
                    "message": message,
                    "at": timestamp,
                    "timestamp": timestamp,
                    "requestId": request_id,
                    "actionId": request_id,
                }
            })
        self._write_event({"provider": "PYTHON_LOCAL_TIME"})
        self._write_event({"result": result})
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()
        self.close_connection = True

    def _write_event(self, event: dict[str, object]) -> None:
        encoded = json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.wfile.write(b"data: " + encoded + b"\n\n")
        self.wfile.flush()

    def _send_json(self, status: int, payload: dict[str, str]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        origin = self.headers.get("Origin")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._add_cors_headers(origin)
        self.end_headers()
        self.wfile.write(body)

    def _add_cors_headers(self, origin: str | None) -> None:
        if origin and _ALLOWED_ORIGIN.fullmatch(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _check_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin or _ALLOWED_ORIGIN.fullmatch(origin):
            return True
        self.close_connection = True
        self._send_json(403, {"error": "CORS origin is not allowed."})
        return False

    def _read_request_body(self) -> bytes | None:
        length_header = self.headers.get("Content-Length")
        if not length_header:
            return None
        try:
            length = int(length_header)
        except ValueError:
            self._request_rejected = True
            self._send_json(400, {"error": "Invalid Content-Length header."})
            return None
        if length < 0 or length > 16 * 1024 * 1024:
            self._request_rejected = True
            self._send_json(413, {"error": "Request body exceeds the 16 MB limit."})
            return None
        return self.rfile.read(length)

    def _proxy_request(
        self,
        body: bytes | None = None,
        body_already_read: bool = False,
    ) -> None:
        origin = self.headers.get("Origin")
        if not self._check_origin():
            return

        if not body_already_read:
            body = self._read_request_body()
        if getattr(self, "_request_rejected", False):
            return

        headers = {
            key: value
            for key, value in self.headers.items()
            if key.lower() not in _HOP_BY_HOP_HEADERS | {"host", "content-length"}
        }
        if body is not None:
            headers["Content-Length"] = str(len(body))

        upstream = HTTPConnection(HOST, LEGACY_BACKEND_PORT, timeout=300)
        response_started = False
        try:
            upstream.request(self.command, self.path, body=body, headers=headers)
            response = upstream.getresponse()
            self.send_response(response.status, response.reason)
            response_started = True
            has_content_length = False
            for key, value in response.getheaders():
                if key.lower() in _HOP_BY_HOP_HEADERS:
                    continue
                if key.lower() == "content-length":
                    has_content_length = True
                self.send_header(key, value)
            if not has_content_length:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            while True:
                chunk = response.read1(64 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except OSError as error:
            if not response_started:
                self._send_json(502, {"error": f"Legacy backend proxy failed: {error}"})
            else:
                self.close_connection = True
        finally:
            upstream.close()

    def log_message(self, format_string: str, *args: object) -> None:
        print(f"[CLIRO Python API] {self.address_string()} - {format_string % args}")


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), CliroHandler)
    print(f"CLIRO Python API running at http://{HOST}:{PORT}")
    print(f"Legacy API compatibility proxy targets http://{HOST}:{LEGACY_BACKEND_PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
