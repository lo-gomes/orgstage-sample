import contextlib
import http.client
import io
import json
import queue
import re
import runpy
import socket
import threading
from http import HTTPStatus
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


def everything(connection):
    """All the service sends on a connection, up to its end."""
    with connection.makefile("rb") as stream:
        return stream.read()


def parts(sent):
    """Status line, headers, and the rest as it was sent."""
    head, body = sent.split(b"\r\n\r\n", 1)
    status_line, _, headers = head.partition(b"\r\n")
    return status_line, http.client.parse_headers(io.BytesIO(headers + b"\r\n\r\n")), body


def field(headers, name):
    """The value of a header that an answer has at most once. A second one shows, even with the same value."""
    return ", ".join(headers.get_all(name, [])) or None


def received(connection):
    return parts(everything(connection))


def answer_to(port, request):
    """All the service sends for these bytes."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(request)
        return everything(connection)


def exchange(port, method, path):
    request = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"
    return parts(answer_to(port, request.encode()))


class Sent(io.BytesIO):
    """An answer that http.client reads as from a socket. It stays open, so that what follows the answer shows."""

    def makefile(self, mode):
        return self

    def close(self):
        pass


def get(port, path, version="HTTP/1.1", line="GET {path} {version}"):
    """The direct answer: status, type and content. It is valid HTTP, the content is complete, nothing follows it."""
    headers_sent = "Host: localhost\r\nConnection: close\r\n" if version == "HTTP/1.1" else ""
    request_line = line.format(path=path, version=version)
    sent = answer_to(port, f"{request_line}\r\n{headers_sent}\r\n".encode("latin-1"))
    status_line, headers, _ = parts(sent)
    assert re.fullmatch(rb"HTTP/1\.[01] [1-9]\d\d [^\r\n]*", status_line), status_line
    stream = Sent(sent)
    response = http.client.HTTPResponse(stream, method="GET")
    response.begin()
    content = response.read()
    assert stream.read() == b""
    # No criterion says how the content of /healthz is framed: a length, chunks or the end of the connection may end it.
    # Chunks are for HTTP/1.1 on both sides, and exclude a length (RFC 9112, 6.1 and 6.2).
    # The existing answers have a length, and keep it.
    if path == "/healthz" and "Transfer-Encoding" in headers:
        assert (version, status_line[:8], field(headers, "Content-Length")) == ("HTTP/1.1", b"HTTP/1.1", None)
    elif path != "/healthz" or "Content-Length" in headers:
        assert field(headers, "Content-Length") == str(len(content))
    return int(status_line.split()[1]), field(headers, "Content-Type"), json.loads(content)


def test_root_greets(port):
    assert get(port, "/") == (200, "application/json", {"message": "hello from the sample service"})


# Criteria 1 and 2: the existing fallback in place of the health branch fails.
def test_health_response_and_repeat(port):
    for _ in range(2):
        assert get(port, "/healthz") == (200, "application/json", {"status": "ok"})


# Criteria 1 and 2: a health branch that asks for HTTP/1.1, or for a header, leaves this caller with the 404.
def test_criteria_1_2_health_answers_an_http_1_0_caller(port):
    assert get(port, "/healthz", "HTTP/1.0") == (200, "application/json", {"status": "ok"})


# Criterion 2: the same for a caller that names no version. HTTP/0.9 has no status and no headers, only the content.
def test_criterion_2_health_content_for_a_caller_that_names_no_version(port):
    assert json.loads(answer_to(port, b"GET /healthz\r\n\r\n")) == {"status": "ok"}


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


# Must never, criteria 3 and 4: an answer that depends on the version of the request changes one of these.
@pytest.mark.parametrize(
    "path, status, content",
    [("/", b"HTTP/1.0 200 OK", b'{"message": "hello from the sample service"}'),
     ("/nothing", b"HTTP/1.0 404 Not Found", b'{"error": "not found"}'),
     ("//healthz", b"HTTP/1.0 404 Not Found", b'{"error": "not found"}')],
)
def test_criteria_3_4_existing_answers_to_older_callers(port, path, status, content):
    status_line, headers, body = parts(answer_to(port, f"GET {path} HTTP/1.0\r\n\r\n".encode()))
    assert (status_line, field(headers, "Content-Type"), body) == (status, "application/json", content)
    assert answer_to(port, f"GET {path}\r\n\r\n".encode()) == content


# The server takes any run of whitespace between the words of a request line, and any around them. RFC 9112, section 3,
# names these characters for a lenient reader.
SPACED = {
    "two spaces": "GET  {path}  {version}",
    "tab": "GET\t{path}\t{version}",
    "vertical tab": "GET\v{path}\v{version}",
    "form feed": "GET\f{path}\f{version}",
    "bare CR": "GET\r{path}\r{version}",
    "space before": " GET {path} {version}",
    "space after": "GET {path} {version} ",
}
# The server's own reader also takes this one, so the existing answers to it stay.
SPACED_FOR_EXISTING = {**SPACED, "no-break space": "GET\xa0{path}\xa0{version}"}


# Criteria 1 and 2: a health branch that cuts the raw request line at single spaces does not find the path here.
@pytest.mark.parametrize("line", SPACED.values(), ids=SPACED.keys())
def test_criteria_1_2_health_answers_however_the_request_line_is_spaced(port, line):
    assert get(port, "/healthz", line=line) == (200, "application/json", {"status": "ok"})
    no_version = line.format(path="/healthz", version="")
    assert json.loads(answer_to(port, f"{no_version}\r\n\r\n".encode())) == {"status": "ok"}


# Must never, criteria 3 to 5: the same branch fails before it answers at all, or takes //healthz for /healthz.
@pytest.mark.parametrize("line", SPACED_FOR_EXISTING.values(), ids=SPACED_FOR_EXISTING.keys())
@pytest.mark.parametrize(
    "path, status, content",
    [("/", 200, b'{"message": "hello from the sample service"}'),
     ("/nothing", 404, b'{"error": "not found"}'),
     ("//healthz", 404, b'{"error": "not found"}')],
)
def test_criteria_3_4_5_existing_answers_however_the_request_line_is_spaced(port, line, path, status, content):
    assert get(port, path, line=line) == (status, "application/json", json.loads(content))
    no_version = line.format(path=path, version="")
    assert answer_to(port, f"{no_version}\r\n\r\n".encode("latin-1")) == content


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
# So does self.path == "/healthz" alone for //healthz: the standard library has shortened the leading slashes by then.
@pytest.mark.parametrize(
    "path",
    ["/nothing", "/healthz?x=1", "/healthz/", "/healthz-extra",
     "/x/healthz", "/HEALTHZ", "/?x=1", "/healthz?", "/?", "/%68ealthz", "//healthz", "///healthz"],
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


# Edges "malformed input" and "limits", criterion 5: a parser that lets such a request through to a route, or answers
# twice, changes what is sent. Before the server knows a valid version it answers as for HTTP/0.9: only the page.
@pytest.mark.parametrize(
    "request_sent, only_page, code, message, explain",
    [(b"GET /healthz extra HTTP/1.1\r\n\r\n", False, 400, "Bad request syntax ('GET /healthz extra HTTP/1.1')", None),
     (b"GET /healthz HTTP/x\r\n\r\n", True, 400, "Bad request version ('HTTP/x')", None),
     (b"GET /healthz HTTP/2.0\r\n\r\n", True, 505, "Invalid HTTP version (2.0)", None),
     (b"HEAD /healthz\r\n\r\n", True, 400, "Bad HTTP/0.9 request type ('HEAD')", None),
     (b"GET\r\n\r\n", True, 400, "Bad request syntax ('GET')", None),
     (b"GET /healthz HTTP/1.1\r\n" + b"X-Made-Up: 1\r\n" * 101, False, 431, "Too many headers",
      "got more than 100 headers"),
     (b"GET /healthz?".ljust(65537, b"x"), False, 414, HTTPStatus.REQUEST_URI_TOO_LONG.phrase, None)],
    ids=["four words", "no version number", "version 2.0", "no version and not GET", "one word", "101 headers",
         "65537 bytes"],
)
def test_criterion_5_malformed_requests_remain_refused(port, request_sent, only_page, code, message, explain):
    sent = answer_to(port, request_sent)
    page = DEFAULT_ERROR_MESSAGE % {
        "code": code, "message": message, "explain": explain or HTTPStatus(code).description
    }
    if only_page:
        assert sent == page.encode()
    else:
        status_line, headers, body = parts(sent)
        assert (status_line, body) == (f"HTTP/1.0 {code} {message}".encode(), page.encode())
        assert headers["Content-Type"] == "text/html;charset=utf-8"
        assert headers["Content-Length"] == str(len(page))
        assert sorted(headers.keys()) == ["Connection", "Content-Length", "Content-Type", "Date", "Server"]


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
