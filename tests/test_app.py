import contextlib
import http.client
import io
import json
import queue
import re
import runpy
import socket
import threading
from http.server import DEFAULT_ERROR_MESSAGE, ThreadingHTTPServer

import pytest

from service import app


@pytest.fixture(scope="session")
def port():
    """The program itself, listener included, on a free port, for the whole run. Its thread ends with the test run."""
    printed = queue.Queue()

    class Output(io.StringIO):
        def flush(self):
            printed.put(self.getvalue())

    with contextlib.redirect_stdout(Output()):
        threading.Thread(target=app.serve, kwargs={"port": 0}, daemon=True).start()
        line = printed.get(timeout=5)
    return int(re.fullmatch(r"listening on 127\.0\.0\.1:(\d+)\n", line)[1])


def received(connection):
    """All the service sends on a connection, up to its end: status line, headers, the rest."""
    with connection.makefile("rb") as stream:
        sent = stream.read()
    head, body = sent.split(b"\r\n\r\n", 1)
    status_line, _, headers = head.partition(b"\r\n")
    return status_line, http.client.parse_headers(io.BytesIO(headers + b"\r\n\r\n")), body


def exchange(port, method, path):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode())
        return received(connection)


def get(port, path):
    """The direct answer: status, type and content. The content is complete, and nothing follows it."""
    status_line, headers, body = exchange(port, "GET", path)
    # The end of the connection may end the content of /healthz: no criterion asks for a length there.
    # The existing answers have a length, and keep it.
    if path != "/healthz" or "Content-Length" in headers:
        assert headers["Content-Length"] == str(len(body))
    return int(status_line.split()[1]), headers["Content-Type"], json.loads(body)


def test_root_greets(port):
    assert get(port, "/") == (200, "application/json", {"message": "hello from the sample service"})


# Criteria 1 and 2: the existing fallback in place of the health branch fails.
def test_health_response_and_repeat(port):
    for _ in range(2):
        assert get(port, "/healthz") == (200, "application/json", {"status": "ok"})


# Must never, criteria 3 and 4: another status line, header or spelling of the JSON changes an existing answer.
@pytest.mark.parametrize(
    "path, status, content",
    [("/", b"HTTP/1.0 200 OK", b'{"message": "hello from the sample service"}'),
     ("/nothing", b"HTTP/1.0 404 Not Found", b'{"error": "not found"}')],
)
def test_criteria_3_4_existing_answers_are_the_same_on_the_wire(port, path, status, content):
    status_line, headers, body = exchange(port, "GET", path)
    assert (status_line, body) == (status, content)
    assert sorted(headers.keys()) == ["Content-Length", "Content-Type", "Date", "Server"]


@pytest.fixture
def unfinished(port):
    """A connection whose GET /nothing lacks only its last, empty line, so the service still waits for it."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(b"GET /nothing HTTP/1.1\r\nHost: localhost\r\n")
        yield connection


# Edge "overlap and races", criteria 1 and 2: a listener that serves one connection after the other never answers here.
def test_criteria_1_2_health_answers_while_another_request_is_unfinished(port, unfinished):
    answer = get(port, "/healthz")
    unfinished.sendall(b"\r\n")
    assert received(unfinished)[0] == b"HTTP/1.0 404 Not Found"
    assert answer == (200, "application/json", {"status": "ok"})


# Edge "overlap and races", criteria 3 to 5: the same listener, or an answer kept where requests share it.
def test_criteria_3_4_5_existing_answers_while_another_request_is_unfinished(port, unfinished):
    assert get(port, "/?x=1") == (404, "application/json", {"error": "not found"})
    assert exchange(port, "POST", "/healthz")[0] == b"HTTP/1.0 501 Unsupported method ('POST')"
    assert get(port, "/") == (200, "application/json", {"message": "hello from the sample service"})
    unfinished.sendall(b"\r\n")
    status_line, _, body = received(unfinished)
    assert (status_line, body) == (b"HTTP/1.0 404 Not Found", b'{"error": "not found"}')


# Criterion 4: prefix matching, or normalizing a query (even an empty one) or an escape, makes these paths succeed.
@pytest.mark.parametrize(
    "path",
    ["/nothing", "/healthz?x=1", "/healthz/", "/healthz-extra",
     "/x/healthz", "/HEALTHZ", "/?x=1", "/healthz?", "/?", "/%68ealthz"],
)
def test_other_get_paths_remain_not_found(port, path):
    assert get(port, path) == (404, "application/json", {"error": "not found"})


# Criterion 5: a handler for a method, a method name read without its case, or another error page changes the 501.
# The page is the standard library's own: that is the existing behavior, whatever version of Python runs the service.
@pytest.mark.parametrize(
    "method", ["HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "CONNECT", "PROPFIND", "get"]
)
@pytest.mark.parametrize("path", ["/", "/healthz", "/healthz?x=1", "/nothing"])
def test_other_methods_remain_unsupported(port, method, path):
    status_line, headers, body = exchange(port, method, path)
    message = f"Unsupported method ('{method}')"
    page = DEFAULT_ERROR_MESSAGE % {
        "code": 501, "message": message, "explain": "Server does not support this operation"
    }
    assert status_line == f"HTTP/1.0 501 {message}".encode()
    assert headers["Content-Type"] == "text/html;charset=utf-8"
    assert headers["Content-Length"] == str(len(page))
    assert sorted(headers.keys()) == ["Connection", "Content-Length", "Content-Type", "Date", "Server"]
    assert body == (b"" if method == "HEAD" else page.encode())


# Criterion 5: a HEAD handler that writes a body must not go unnoticed.
@pytest.mark.parametrize("path", ["/", "/healthz", "/healthz?x=1", "/nothing"])
def test_criterion_5_head_wire_body_empty(port, path):
    status_line, _, body = exchange(port, "HEAD", path)
    assert status_line.startswith(b"HTTP/1.0 501 ")
    assert body == b""


def test_an_unknown_path_is_not_found(port):
    assert get(port, "/nothing") == (404, "application/json", {"error": "not found"})


def test_the_program_listens_on_port_8080_of_this_machine(monkeypatch):
    started = []

    class Server(ThreadingHTTPServer):
        def __init__(self, address, handler):
            started.append((address, handler))
            super().__init__(("127.0.0.1", 0), handler)

        def serve_forever(self):
            started.append("serving")

    monkeypatch.setattr(app, "ThreadingHTTPServer", Server)
    runpy.run_module("service", run_name="__main__")
    assert started == [(("127.0.0.1", 8080), app.Handler), "serving"]
