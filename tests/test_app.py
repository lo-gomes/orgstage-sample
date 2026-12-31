import http.client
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


def get(port, path):
    """The direct answer: status, type and content. http.client follows no redirect and uses no proxy."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("GET", path)
    answer = connection.getresponse()
    return answer.status, answer.headers["Content-Type"], json.load(answer)


def test_root_greets(port):
    assert get(port, "/") == (200, "application/json", {"message": "hello from the sample service"})


# Criteria 1 and 2: the existing fallback in place of the health branch fails.
def test_health_response_and_repeat(port):
    for _ in range(2):
        assert get(port, "/healthz") == (200, "application/json", {"status": "ok"})


# Criterion 4: prefix matching or query normalization makes these paths succeed.
@pytest.mark.parametrize(
    "path",
    ["/nothing", "/healthz?x=1", "/healthz/", "/healthz-extra",
     "/x/healthz", "/HEALTHZ", "/?x=1"],
)
def test_other_get_paths_remain_not_found(port, path):
    assert get(port, path) == (404, "application/json", {"error": "not found"})


# Criterion 5: implementing a method handler changes the existing 501 response.
@pytest.mark.parametrize("method", ["HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
@pytest.mark.parametrize("path", ["/", "/healthz", "/healthz?x=1", "/nothing"])
def test_other_methods_remain_unsupported(port, method, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path)
        response = connection.getresponse()
        body = response.read()
        assert response.status == 501
        assert response.headers["Content-Type"] == "text/html;charset=utf-8"
        if method == "HEAD":
            assert body == b""
        else:
            assert f"Unsupported method ('{method}')".encode() in body
    finally:
        connection.close()


# Criterion 5: a HEAD handler that writes a body must not go unnoticed.
@pytest.mark.parametrize("path", ["/", "/healthz", "/healthz?x=1", "/nothing"])
def test_criterion_5_head_wire_body_empty(port, path):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(f"HEAD {path} HTTP/1.0\r\nHost: localhost\r\n\r\n".encode())
        chunks = []
        while True:
            chunk = connection.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
    headers, body = b"".join(chunks).split(b"\r\n\r\n", 1)
    assert headers.startswith(b"HTTP/1.0 501 ")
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
