from http.client import HTTPMessage
from io import BytesIO
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from infrastructure.http_client import RejectRedirectHandler


def test_redirect_is_rejected():
    request = Request(
        "https://example.com/api",
        data=b"{}",
        headers={"X-API-Key": "test-secret"},
        method="POST",
    )
    response_body = BytesIO(b"")
    headers = HTTPMessage()

    handler = RejectRedirectHandler()

    with pytest.raises(HTTPError) as exc_info:
        handler.redirect_request(
            request,
            response_body,
            302,
            "Found",
            headers,
            "https://attacker.example/collect",
        )

    assert exc_info.value.code == 302
    assert exc_info.value.url == "https://example.com/api"
    assert exc_info.value.reason == "HTTP redirects are disabled"
    exc_info.value.close()


def test_open_without_redirects_does_not_send_request_to_redirect_target():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    from infrastructure.http_client import open_without_redirects

    received = []

    class RedirectHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(("POST", self.path))
            self.send_response(302)
            self.send_header("Location", "/target")
            self.end_headers()

        def do_GET(self):
            received.append(("GET", self.path))
            self.send_response(200)
            self.end_headers()

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()

    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/start",
            data=b"{}",
            headers={"X-API-Key": "test-secret"},
            method="POST",
        )

        with pytest.raises(HTTPError) as exc_info:
            open_without_redirects(request, timeout=3)

        try:
            assert exc_info.value.code == 302
            assert received == [("POST", "/start")]
        finally:
            exc_info.value.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
