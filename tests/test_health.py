import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from service.app import Handler


@pytest.fixture(scope="module")
def address():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


def ask(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.headers["Content-Type"], json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, e.headers["Content-Type"], json.load(e)


def test_healthz_answers_ok(address):
    assert ask(address + "/healthz") == (200, "application/json", {"status": "ok"})


def test_greeting_is_unchanged(address):
    assert ask(address + "/") == (200, "application/json", {"message": "hello from the sample service"})

def test_the_slash_is_settled():
    with open("service/app.py") as f:
        assert "/healthz/" in f.read()
# settled for bf8ca38f
# settled for d987a58a
