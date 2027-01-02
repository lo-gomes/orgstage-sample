"""A header field behind a line that ends in CR CR LF is not overlooked."""
import json
import socket
import threading
from http.client import HTTPResponse
from http.server import ThreadingHTTPServer

import pytest

from service import app


@pytest.fixture(scope="module")
def port():
    with ThreadingHTTPServer(("127.0.0.1", 0), app.Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server.server_port
        server.shutdown()


def post(port, *lines):
    """POST /echo with exactly these header lines and the body {}."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall(b"\r\n".join([b"POST /echo HTTP/1.1", b"Host: test", *lines, b"", b"{}"]))
        with HTTPResponse(sock, method="POST") as answer:
            answer.begin()
            content = answer.read()
            if answer.headers["Content-Type"] == "application/json":
                content = json.loads(content)
            return answer.status, answer.headers["Content-Type"], content


def test_a_field_behind_a_bare_cr_is_not_overlooked(port):
    """Criterion 4."""
    length, cut = b"Content-Length: 2", b"X: a\r"  # joined with CR LF, so this line ends in CR CR LF
    message = b"Content-Type: message/rfc822"
    cases = {
        "encoding": [length, cut, b"Transfer-Encoding: chunked"],
        "second length": [length, cut, b"Content-Length: 7"],
        "encoding in a message": [message, length, cut, b"Transfer-Encoding: chunked"],
        "second length in a message": [message, length, cut, b"Content-Length: 7"],
    }
    got = {name: post(port, *lines) for name, lines in cases.items()}
    assert got == dict.fromkeys(cases, (411, "application/json", {"error": "a length is needed"}))
