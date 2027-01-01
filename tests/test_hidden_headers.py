import socket
from concurrent.futures import ThreadPoolExecutor

import pytest

from service import app


@pytest.mark.parametrize("content_type", [b"", b"Content-Type: message/rfc822\r\n"])
@pytest.mark.parametrize("hidden", [b"Transfer-Encoding: chunked", b"Content-Length: 3"])
def test_a_field_behind_a_bare_cr_is_not_overlooked(content_type, hidden):
    """Criterion 4. The header parser ends at the two CRs and notes no defect."""
    client, server_side = socket.socketpair()
    with ThreadPoolExecutor(1) as pool, client, server_side:
        client.settimeout(5)
        server_side.settimeout(5)
        top = b"POST /echo HTTP/1.1\r\nContent-Length: 2\r\n" + content_type
        client.sendall(top + b"X: a\r\r\n" + hidden + b"\r\n\r\n{}")
        pool.submit(app.Handler, server_side, ("127.0.0.1", 0), None).result(5)
        assert client.recv(65536).startswith(b"HTTP/1.0 411 ")
