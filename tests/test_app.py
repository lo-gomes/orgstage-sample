import http.client
import io
import json
import queue
import runpy
import socket
import threading
from http.server import ThreadingHTTPServer

import pytest

from service import app


@pytest.fixture(scope="session")
def port():
    """The program itself, on a free port, for the whole run. Its thread ends with the test run."""
    ports = queue.Queue()

    class Server(ThreadingHTTPServer):
        def __init__(self, *args):
            super().__init__(*args)
            ports.put(self.server_port)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(app, "ThreadingHTTPServer", Server)
        threading.Thread(target=app.serve, kwargs={"port": 0}, daemon=True).start()
        return ports.get(timeout=5)


def exchange(port, method, path):
    """All the service sends for one request, up to the end of the connection: status line, headers, the rest."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode())
        with connection.makefile("rb") as stream:
            sent = stream.read()
    head, body = sent.split(b"\r\n\r\n", 1)
    status_line, _, headers = head.partition(b"\r\n")
    return status_line, http.client.parse_headers(io.BytesIO(headers + b"\r\n\r\n")), body


def get(port, path):
    """The direct answer: status, type and content. Nothing, such as a second answer, may follow the content."""
    status_line, headers, body = exchange(port, "GET", path)
    length = int(headers["Content-Length"])
    assert body[length:] == b""
    return int(status_line.split()[1]), headers["Content-Type"], json.loads(body)


def test_root_greets(port):
    assert get(port, "/") == (200, "application/json", {"message": "hello from the sample service"})


# Criteria 1 and 2: the existing fallback in place of the health branch fails.
def test_health_response_and_repeat(port):
    for _ in range(2):
        assert get(port, "/healthz") == (200, "application/json", {"status": "ok"})


# Criterion 4: prefix matching, or normalizing a query (even an empty one) or an escape, makes these paths succeed.
@pytest.mark.parametrize(
    "path",
    ["/nothing", "/healthz?x=1", "/healthz/", "/healthz-extra",
     "/x/healthz", "/HEALTHZ", "/?x=1", "/healthz?", "/?", "/%68ealthz"],
)
def test_other_get_paths_remain_not_found(port, path):
    assert get(port, path) == (404, "application/json", {"error": "not found"})


# Criterion 5: implementing a method handler changes the existing 501 response.
@pytest.mark.parametrize("method", ["HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
@pytest.mark.parametrize("path", ["/", "/healthz", "/healthz?x=1", "/nothing"])
def test_other_methods_remain_unsupported(port, method, path):
    status_line, headers, body = exchange(port, method, path)
    assert int(status_line.split()[1]) == 501
    assert headers["Content-Type"] == "text/html;charset=utf-8"
    if method == "HEAD":
        assert body == b""
    else:
        assert f"Unsupported method ('{method}')".encode() in body
        assert body[int(headers["Content-Length"]):] == b""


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
