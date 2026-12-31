import http.client
import json
import queue
import runpy
import socket
import socketserver
import threading
from http.server import ThreadingHTTPServer

import pytest

from service import app


@pytest.fixture(scope="session")
def port():
    """The program itself, on a free port, for the whole run. Its thread ends with the test run."""
    ports = queue.Queue()
    serve_forever = socketserver.BaseServer.serve_forever

    def tell_the_port(server, *args, **kwargs):
        ports.put(server.server_address[1])
        serve_forever(server, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        # not the server class: the program must run the one that service/app.py names
        patch.setattr(socketserver.BaseServer, "serve_forever", tell_the_port)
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


def status(port, method, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request(method, path)
    return connection.getresponse().status


def test_healthz_says_ok(port):
    assert get(port, "/healthz") == (200, "application/json", {"status": "ok"})


def test_repeated_slashes_before_healthz_count_as_one(port):
    for path in ["//healthz", "///healthz"]:
        assert get(port, path) == (200, "application/json", {"status": "ok"}), path


def test_repeated_slashes_alone_are_the_root(port):
    for path in ["//", "///"]:
        assert get(port, path) == (200, "application/json", {"message": "hello from the sample service"}), path


def test_only_the_exact_paths_are_found(port):
    paths = [
        "/healthz/",
        "/healthz?x=1",
        "/healthz?",
        "/?x=1",
        "/healthz/x",
        "/healthzz",
        "/HEALTHZ",
        "/%68ealthz",
        "http://127.0.0.1/healthz",
        "/healthz#x",
        "/x/healthz",
        "healthz",
        "/health",
        "/h",
    ]
    for path in paths:
        assert get(port, path) == (404, "application/json", {"error": "not found"}), path


def test_1_healthz_answers_while_another_client_hangs(port):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as silent:
        assert get(port, "/healthz") == (200, "application/json", {"status": "ok"})
        silent.setblocking(False)
        with pytest.raises(BlockingIOError):  # still open: the answer did not wait for the server to drop it
            silent.recv(1)


def test_1_healthz_is_for_get_only(port):
    for method in ["HEAD", "POST"]:
        assert status(port, method, "/healthz") == 501, method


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
