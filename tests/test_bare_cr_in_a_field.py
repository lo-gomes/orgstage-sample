"""A CR without LF ends no header field: it is part of the value it stands in."""
import http.client
import json
import threading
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
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.connect()
        connection.sock.sendall(b"\r\n".join([b"POST /echo HTTP/1.1", b"Host: test", *lines, b"", b"{}"]))
        answer = http.client.HTTPResponse(connection.sock, method="POST")
        answer.begin()
        content = answer.read()
        if answer.headers["Content-Type"] == "application/json":
            content = json.loads(content)
        return answer.status, answer.headers["Content-Type"], content
    finally:
        connection.close()


def test_a_length_with_a_bare_cr_is_not_usable(port):
    """Criterion 4."""
    cases = [
        b"Content-Length: 2\r:y",
        b"Content-Length: 2\rX: y",
        b"Content-Length: 2\rFrom y",
        b"X: a\rContent-Length: 2",
        b"Content-Length: 2\r",  # sent with CR CR LF: the first CR stands behind the digit
    ]
    got = {line: post(port, line) for line in cases}
    assert got == dict.fromkeys(cases, (411, "application/json", {"error": "a length is needed"}))


def test_a_bare_cr_in_another_field_leaves_the_length_usable(port):
    """Criteria 1 and 4."""
    assert post(port, b"User-Agent: a\rb", b"Content-Length: 2") == (200, "application/json", {})
