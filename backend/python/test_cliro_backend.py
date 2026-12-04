from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import json
import threading
import unittest

import cliro_backend


class _LegacyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path.endswith("?stream=true"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for chunk in (b"data: {\"activity\":{}}\n\n", b"data: [DONE]\n\n"):
                self.wfile.write(f"{len(chunk):X}\r\n".encode("ascii") + chunk + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            return
        response = json.dumps({
            "path": self.path,
            "body": body.decode("utf-8"),
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, format_string: str, *args: object) -> None:
        pass


class PythonGatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.legacy_server = ThreadingHTTPServer(("127.0.0.1", 0), _LegacyHandler)
        cls.legacy_thread = threading.Thread(target=cls.legacy_server.serve_forever, daemon=True)
        cls.legacy_thread.start()
        cls.previous_legacy_port = cliro_backend.LEGACY_BACKEND_PORT
        cliro_backend.LEGACY_BACKEND_PORT = cls.legacy_server.server_port

        cls.gateway_server = ThreadingHTTPServer(("127.0.0.1", 0), cliro_backend.CliroHandler)
        cls.gateway_thread = threading.Thread(target=cls.gateway_server.serve_forever, daemon=True)
        cls.gateway_thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.gateway_server.shutdown()
        cls.gateway_server.server_close()
        cls.gateway_thread.join()
        cls.legacy_server.shutdown()
        cls.legacy_server.server_close()
        cls.legacy_thread.join()
        cliro_backend.LEGACY_BACKEND_PORT = cls.previous_legacy_port

    def request(self, method: str, path: str, body: dict[str, object] | None = None) -> tuple[int, str, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", self.gateway_server.server_port, timeout=5)
        encoded_body = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if encoded_body is not None else {}
        connection.request(method, path, body=encoded_body, headers=headers)
        response = connection.getresponse()
        result = response.status, response.getheader("Content-Type", ""), response.read()
        connection.close()
        return result

    def test_gateway_health_identifies_python_runtime(self) -> None:
        status, content_type, body = self.request("GET", "/api/python/health")
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertEqual(json.loads(body), {"status": "online", "runtime": "python"})

    def test_local_datetime_chat_returns_existing_frontend_response_shape(self) -> None:
        status, _, body = self.request("POST", "/api/ai/chat", {"prompt": "What time is it?"})
        result = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(result["type"], "AI_RESPONSE")
        self.assertEqual(result["provider"], "PYTHON_LOCAL_TIME")
        self.assertEqual(result["answer"], result["response"])

    def test_local_datetime_chat_streams_sse_events(self) -> None:
        status, content_type, body = self.request(
            "POST",
            "/api/ai/chat?stream=true",
            {"prompt": "What is today's date?"},
        )
        self.assertEqual(status, 200)
        self.assertIn("text/event-stream", content_type)
        self.assertIn(b'"result":{"type":"AI_RESPONSE"', body)
        self.assertIn(b"data: [DONE]", body)

    def test_other_chat_requests_are_forwarded_with_original_body_and_query(self) -> None:
        payload = {"prompt": "Explain how RAM works."}
        status, _, body = self.request("POST", "/api/ai/chat?stream=false", payload)
        forwarded = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(forwarded["path"], "/api/ai/chat?stream=false")
        self.assertEqual(json.loads(forwarded["body"]), payload)

    def test_existing_sse_routes_are_forwarded_as_event_streams(self) -> None:
        status, content_type, body = self.request("POST", "/api/ai/chat?stream=true")
        self.assertEqual(status, 200)
        self.assertIn("text/event-stream", content_type)
        self.assertIn(b'data: {"activity":{}}', body)
        self.assertIn(b"data: [DONE]", body)


if __name__ == "__main__":
    unittest.main()
