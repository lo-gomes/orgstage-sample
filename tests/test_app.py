import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from service.app import Handler


@pytest.fixture(scope="session")
def address():
    """One server for the whole run, on a free port. Its thread ends with the test run."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


def test_root_greets(address):
    with urllib.request.urlopen(address + "/", timeout=5) as r:
        assert r.status == 200
        assert r.headers["Content-Type"] == "application/json"
        assert json.load(r) == {"message": "hello from the sample service"}


def test_an_unknown_path_is_not_found(address):
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(address + "/nothing", timeout=5)
    assert e.value.code == 404
    assert json.load(e.value) == {"error": "not found"}
