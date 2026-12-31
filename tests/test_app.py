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

    class Server(app.ThreadingHTTPServer):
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


def test_an_unknown_path_is_not_found(port):
    assert get(port, "/nothing") == (404, "application/json", {"error": "not found"})


def test_healthz_says_ok(port):
    """Criterion 1."""
    assert get(port, "/healthz") == (200, "application/json", {"status": "ok"})


def test_repeated_slashes_before_healthz_count_as_one(port):
    """Criterion 3, with the answer of criterion 1."""
    for path in ["//healthz", "///healthz"]:
        assert get(port, path) == (200, "application/json", {"status": "ok"}), f"GET {path}"


def test_repeated_slashes_alone_are_the_root(port):
    """Criterion 3, with the answer of criterion 2."""
    for path in ["//", "///"]:
        expected = (200, "application/json", {"message": "hello from the sample service"})
        assert get(port, path) == expected, f"GET {path}"


def test_only_the_exact_paths_are_found(port):
    """Criterion 3."""
    paths = [
        "/healthz/",
        "/healthz?x=1",
        "/healthz?",
        "/?x=1",
        "/healthz/x",
        "/healthzz",
        "/HEALTHZ",
        "/%68ealthz",
        "/health",
        "/x/healthz",
        "http://127.0.0.1/healthz",
    ]
    for path in paths:
        assert get(port, path) == (404, "application/json", {"error": "not found"}), f"GET {path}"


def test_1_healthz_answers_while_another_client_hangs(port):
    with socket.create_connection(("127.0.0.1", port), timeout=5):  # connects first and sends nothing
        assert get(port, "/healthz") == (200, "application/json", {"status": "ok"})


def test_1_healthz_is_for_get_only(port):
    """HEAD and POST are refused as today."""
    for method in ["HEAD", "POST"]:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request(method, "/healthz")
        assert connection.getresponse().status == 501, f"{method} /healthz"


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
