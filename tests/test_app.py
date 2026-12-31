import http.client
import json
import queue
import runpy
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


HEALTH_LOOKALIKES = (
    "/healthz/", "/healthz?verbose=true", "/healthz/extra", "//healthz", "///healthz", "/health%7A",
    "/%68ealthz", "/HEALTHZ", "/Healthz",
)


def test_root_greets(port):
    assert get(port, "/") == (200, "application/json", {"message": "hello from the sample service"})


test_root_greets_criteria_4_5_6 = test_root_greets


def test_health_returns_ok(port):
    assert get(port, "/healthz") == (200, "application/json", {"status": "ok"})


test_health_returns_ok_criteria_1_2_3 = test_health_returns_ok


def test_repeated_leading_slash_root_is_not_found(port):
    for target in ("//", "///", "////"):
        assert get(port, target) == (404, "application/json", {"error": "not found"})


@pytest.mark.parametrize("target", ["//", "///", "////"], ids=lambda target: f"criteria-7-8-9-target-{target}")
def test_repeated_leading_slash_root_is_not_found_criteria_7_8_9(port, target):
    assert get(port, target) == (404, "application/json", {"error": "not found"})


def test_health_lookalikes_are_not_found(port):
    for target in HEALTH_LOOKALIKES:
        assert get(port, target) == (404, "application/json", {"error": "not found"})


@pytest.mark.parametrize("target", HEALTH_LOOKALIKES, ids=lambda target: f"criteria-7-8-9-target-{target}")
def test_health_lookalikes_are_not_found_criteria_7_8_9(port, target):
    assert get(port, target) == (404, "application/json", {"error": "not found"})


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
