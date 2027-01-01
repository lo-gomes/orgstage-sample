import json
import socket
from concurrent.futures import ThreadPoolExecutor

import pytest

from service import app


def answer(request):
    """What the handler alone answers: status line, and content."""
    client, server_side = socket.socketpair()
    with ThreadPoolExecutor(1) as pool, client, server_side:
        client.settimeout(5)
        server_side.settimeout(5)
        client.sendall(request)
        pool.submit(app.Handler, server_side, ("127.0.0.1", 0), None).result(5)
        server_side.shutdown(socket.SHUT_WR)
        raw = b""
        while piece := client.recv(65536):
            raw += piece
    top, _, content = raw.partition(b"\r\n\r\n")
    return top.split(b"\r\n")[0], content


@pytest.mark.parametrize("fields", [
    b"Content-Length: 2\r:y\r\n",     # the value is 2, a CR, and :y
    b"Content-Length: 2\rX: y\r\n",   # the value is 2, a CR, and X: y
    b"Content-Length: 2\rFrom y\r\nHost: test\r\n",
    b"X: a\rContent-Length: 2\r\n",   # no Content-Length field at all: the only field is X
])
def test_a_length_with_a_bare_cr_is_not_usable(fields):
    """Criterion 4: the value has to be digits and nothing else; a CR without LF ends no field."""
    status, content = answer(b"POST /echo HTTP/1.1\r\n" + fields + b"\r\n{}")
    assert status == b"HTTP/1.0 411 Length Required", (fields, status, content)
    assert json.loads(content) == {"error": "a length is needed"}


def test_a_bare_cr_in_another_field_leaves_the_length_usable():
    """Criteria 1 and 4: there is one Content-Length field, and its value is 2."""
    status, content = answer(b"POST /echo HTTP/1.1\r\nUser-Agent: a\rb\r\nContent-Length: 2\r\n\r\n{}")
    assert (status, content) == (b"HTTP/1.0 200 OK", b"{}")
