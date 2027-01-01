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


def send(port, request_line):
    """The request line exactly as given. Returns the status, the type and every byte after the headers."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(f"{request_line}\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n".encode())
        reply = b"".join(iter(lambda: connection.recv(4096), b""))
    head, _, body = reply.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    headers = dict(line.split(": ", 1) for line in lines[1:])
    return lines[0].split()[1:2], headers.get("Content-Type"), body


SPACINGS = pytest.mark.parametrize("gap", ["\t", "  "], ids=["tabs", "two-spaces"])


def test_root_greets(port):
    assert get(port, "/") == (200, "application/json", {"message": "hello from the sample service"})


def test_an_unknown_path_is_not_found(port):
    assert get(port, "/nothing") == (404, "application/json", {"error": "not found"})


@pytest.mark.parametrize("path", ["/healthz"], ids=["criteria-1-2"])
def test_health_response_and_repeat(port, path):
    expected = (200, "application/json", {"status": "ok"})
    assert get(port, path) == expected
    assert get(port, path) == expected


@SPACINGS
@pytest.mark.parametrize("version", ["HTTP/1.0", "HTTP/1.1"], ids=["criteria-1-2-http10", "criteria-1-2-http11"])
def test_health_however_the_request_line_is_spaced(port, gap, version):
    status, content_type, body = send(port, gap.join(["GET", "/healthz", version]))
    assert (status, content_type) == (["200"], "application/json")
    assert json.loads(body) == {"status": "ok"}


@pytest.mark.parametrize(
    "path",
    [
        "/nothing",
        "/healthz?x=1",
        "/healthz?",
        "/healthz/",
        "/healthz-extra",
        "/?x=1",
        "//healthz",
        "///healthz",
        "/HEALTHZ",
        "/%68ealthz",
    ],
    ids=lambda path: f"criterion-4-{path}",
)
def test_other_get_paths_remain_not_found(port, path):
    assert get(port, path) == (404, "application/json", {"error": "not found"})


@SPACINGS
@pytest.mark.parametrize(
    "path, code, expected",
    [
        ("/", "200", {"message": "hello from the sample service"}),
        ("//healthz", "404", {"error": "not found"}),
    ],
    ids=["criterion-3-root", "criterion-4-two-slashes"],
)
def test_existing_answers_however_the_request_line_is_spaced(port, gap, path, code, expected):
    status, content_type, body = send(port, gap.join(["GET", path, "HTTP/1.1"]))
    assert (status, content_type) == ([code], "application/json")
    assert json.loads(body) == expected


@pytest.mark.parametrize(
    "path, expected",
    [
        ("/healthz", {"status": "ok"}),
        ("/", {"message": "hello from the sample service"}),
        ("/nothing", {"error": "not found"}),
        ("/healthz?x=1", {"error": "not found"}),
        ("//healthz", {"error": "not found"}),
    ],
    ids=[
        "criteria-1-2-health",
        "criteria-3-5-root",
        "criteria-4-5-unknown",
        "criteria-4-5-query",
        "criteria-4-5-two-slashes",
    ],
)
def test_request_line_without_a_version(port, path, expected):
    """Two words are an HTTP/0.9 request. Its whole answer is the body: no status line, no headers."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(f"GET {path}\r\n\r\n".encode())
        reply = b"".join(iter(lambda: connection.recv(4096), b""))
    assert reply.startswith(b"{"), reply
    assert json.loads(reply) == expected


@pytest.mark.parametrize("path", ["/", "/healthz", "/healthz?x=1", "/nothing"])
@pytest.mark.parametrize(
    "method", ["HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"], ids=lambda method: f"criterion-5-{method}"
)
def test_other_methods_remain_unsupported(port, method, path):
    if method == "HEAD":  # http.client never reads a body after HEAD, so only the socket shows one
        status, content_type, body = send(port, f"HEAD {path} HTTP/1.1")
        assert (status, content_type, body) == (["501"], "text/html;charset=utf-8", b"")
    else:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request(method, path)
        answer = connection.getresponse()
        assert (answer.status, answer.headers["Content-Type"]) == (501, "text/html;charset=utf-8")
        assert answer.read() != b""


@pytest.mark.parametrize("path", ["/"], ids=["criterion-5"])
def test_head_preserves_legacy_error_reason_and_length(port, path):
    # An explicit do_HEAD calling send_error(501) changes the reason and length.
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(f"HEAD {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n".encode())
        reply = b"".join(iter(lambda: connection.recv(4096), b""))
    head, separator, body = reply.partition(b"\r\n\r\n")
    lines = head.split(b"\r\n")
    headers = dict(line.split(b": ", 1) for line in lines[1:])
    assert separator == b"\r\n\r\n"
    assert lines[0] == b"HTTP/1.0 501 Unsupported method ('HEAD')"
    assert headers[b"Content-Type"] == b"text/html;charset=utf-8"
    assert headers[b"Content-Length"] == b"357"
    assert body == b""


def test_head_criterion_5_closes_connection_without_close_header(port):
    # A HEAD handler that keeps HTTP/1.1 connections alive must fail this guard.
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(b"HEAD / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        reply, closed = b"", False
        try:
            while chunk := connection.recv(4096):
                reply += chunk
            closed = True
        except TimeoutError:
            pass
    head, separator, body = reply.partition(b"\r\n\r\n")
    assert head.split(b"\r\n", 1)[0] == b"HTTP/1.0 501 Unsupported method ('HEAD')"
    assert separator == b"\r\n\r\n"
    assert body == b""
    assert closed


@pytest.mark.parametrize("path", ["/"], ids=["criterion-5"])
def test_post_preserves_legacy_error_reason_and_body(port, path):
    # An explicit do_POST with a different 501 message changes the reason and body.
    expected = (
        b'<!DOCTYPE HTML>\n'
        b'<html lang="en">\n'
        b'    <head>\n'
        b'        <meta charset="utf-8">\n'
        b'        <title>Error response</title>\n'
        b'    </head>\n'
        b'    <body>\n'
        b'        <h1>Error response</h1>\n'
        b'        <p>Error code: 501</p>\n'
        b"        <p>Message: Unsupported method ('POST').</p>\n"
        b'        <p>Error code explanation: 501 - Server does not support this operation.</p>\n'
        b'    </body>\n'
        b'</html>\n'
    )
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("POST", path)
        answer = connection.getresponse()
        assert answer.status == 501
        assert answer.reason == "Unsupported method ('POST')"
        assert answer.headers["Content-Type"] == "text/html;charset=utf-8"
        assert answer.read() == expected
    finally:
        connection.close()


@pytest.mark.parametrize("path", ["/", "/nothing"], ids=["criterion-3-root", "criterion-4-not-found"])
def test_existing_answers_keep_their_content_length(port, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("GET", path)
    answer = connection.getresponse()
    length = answer.headers["Content-Length"]
    assert length == str(len(answer.read()))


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


@pytest.mark.parametrize(
    "path", ["//", "///", "////"],
    ids=["criterion-4-two-slashes", "criterion-4-three-slashes", "criterion-4-four-slashes"],
)
def test_paths_of_slashes_only_keep_the_greeting(port, path):
    assert get(port, path) == (200, "application/json", {"message": "hello from the sample service"})


@pytest.mark.parametrize(
    "method, path, code",
    [("GET", "/", b"200"), ("GET", "/nothing", b"404"), ("POST", "/", b"501")],
    ids=["criterion-3-root", "criterion-4-not-found", "criterion-5-post"],
)
def test_existing_answers_are_http_1_0_and_end_the_connection(port, method, path, code):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".encode())
        reply, closed = b"", False
        try:
            while chunk := connection.recv(4096):
                reply += chunk
            closed = True
        except TimeoutError:
            pass
    assert reply.startswith(b"HTTP/1.0 " + code + b" ")
    assert closed


@pytest.mark.parametrize(
    "path", ["/healthz#x", "/#x", "/?"], ids=lambda path: f"criterion-4-{path}"
)
def test_a_fragment_or_an_empty_query_is_not_cut_off(port, path):
    status, content_type, body = send(port, f"GET {path} HTTP/1.1")
    assert (status, content_type) == (["404"], "application/json")
    assert json.loads(body) == {"error": "not found"}
