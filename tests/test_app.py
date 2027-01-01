import ast
import contextlib
import http.client
import json
import pathlib
import queue
import runpy
import select
import socket
import struct
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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


# POST /echo. A test sends the bytes of its request itself, so that it alone decides what arrives, and when.

ERRORS = {400: "a JSON object is needed", 411: "a length is needed", 413: "too long"}
GREETING = {"message": "hello from the sample service"}


def connect(port):
    return socket.create_connection(("127.0.0.1", port), timeout=5)


def head(*fields, target=b"/echo", method=b"POST"):
    """The request line and the headers, up to and with the empty line."""
    return b"".join(line + b"\r\n" for line in (method + b" " + target + b" HTTP/1.1", b"Host: test", *fields, b""))


def length(value):
    return b"Content-Length: " + (value if isinstance(value, bytes) else str(value).encode())


def send(client, data):
    """A service that has answered may have closed already. The assertion on the answer then tells what is wrong."""
    with contextlib.suppress(OSError):
        client.sendall(data)


def answered(client, seconds=0):
    return bool(select.select([client], [], [], seconds)[0])


def receive(client, wait=5):
    """All that arrives, whether the connection ended, and when the last byte came.

    An answer has to begin within `wait`, and the connection to end within 5 more seconds.
    """
    if not answered(client, wait):
        return b"", False, None
    raw, last, end = b"", None, time.monotonic() + 5
    while answered(client, max(0, end - time.monotonic())):
        try:
            piece = client.recv(65536)
        except ConnectionResetError:
            return raw, True, last
        if not piece:
            return raw, True, last
        raw, last = raw + piece, time.monotonic()
    return raw, False, last


def parse(raw):
    """Status, type and content. The content has the length the answer announces, if it announces one."""
    top, _, content = raw.partition(b"\r\n\r\n")
    status_line, *lines = top.split(b"\r\n")
    fields = {name.lower(): value.strip() for name, _, value in (line.partition(b":") for line in lines)}
    status = int(status_line.split()[1]) if status_line else None
    if b"content-length" in fields:
        assert len(content) == int(fields[b"content-length"]), f"the announced length is wrong: {raw[:300]!r}"
    return status, fields.get(b"content-type", b"").decode(), content


def check_error(raw, status, case):
    got, kind, content = parse(raw)
    assert (got, kind) == (status, "application/json"), f"{case!r:.200}: {raw[:300]!r}"
    assert json.loads(content) == {"error": ERRORS[status]}, f"{case!r:.200}: {content[:300]!r}"


def check_echo(raw, case):
    """A 200 with an object as JSON in UTF-8. Returns its text."""
    status, kind, content = parse(raw)
    assert (status, kind) == (200, "application/json"), f"{case!r:.200}: {raw[:300]!r}"
    return content.decode("utf-8")


def exchange(port, data, wait=5):
    with connect(port) as client:
        send(client, data)
        return receive(client, wait)[0]


def post(port, body, *fields):
    return exchange(port, head(length(len(body)), *fields) + body)


def handled(*pieces):
    """What the handler alone answers to these pieces, and the bytes it left unread in its socket.

    The first piece lies in the socket before the handler starts. Each other one is sent once all before it is taken.
    """
    client, server_side = socket.socketpair()
    with ThreadPoolExecutor(1) as pool, client, server_side:  # the sockets close first, which ends a handler that hangs
        client.settimeout(5)
        server_side.settimeout(5)
        client.sendall(pieces[0])
        running = pool.submit(app.Handler, server_side, ("127.0.0.1", 0), None)
        for piece in pieces[1:]:
            until(lambda: not answered(server_side) or answered(client) or running.done())
            send(client, piece)
        running.result(15)
        server_side.shutdown(socket.SHUT_WR)
        raw = receive(client)[0]
        client.shutdown(socket.SHUT_WR)
        left = b""
        while piece := server_side.recv(65536):
            left += piece
        return raw, left


def until(condition, seconds=5):
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            return False
        time.sleep(0.01)
    return True


def new_threads(before):
    return set(threading.enumerate()) - before


def in_do_post(thread):
    frame = sys._current_frames().get(thread.ident)
    while frame is not None and frame.f_code.co_name != "do_POST":
        frame = frame.f_back
    return frame is not None


def reset(client):
    client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    client.close()


def test_echo_answers_with_the_object_it_was_sent(port):
    """Criterion 1."""
    full = b'{"k":"' + b"x" * 4088 + b'"}'
    nested = b'{"a":' + b"[" * 2045 + b"]" * 2045 + b"}"
    assert (len(full), len(nested)) == (4096, 4096)
    for body in (b"{}", b'{"name": "echo", "n": 7}', full, nested):
        assert json.loads(check_echo(post(port, body), body)) == json.loads(body)
    for content_type in (b"text/plain", b"application/json", b"multipart/form-data; boundary=zz",
                         b"multipart/form-data"):
        body = b'{"typed": "' + content_type + b'"}'
        answer = post(port, body, b"Content-Type: " + content_type)
        assert json.loads(check_echo(answer, content_type)) == {"typed": content_type.decode()}
    # a client that asks to keep the connection: it ends all the same
    for value in (b"keep-alive", b"Keep-Alive"):
        body = b'{"kept": "' + value + b'"}'
        with connect(port) as client:
            send(client, head(length(len(body)), b"Connection: " + value) + body)
            raw, ended, _ = receive(client)
        assert json.loads(check_echo(raw, value)) == {"kept": value.decode()}
        assert ended, f"the connection stayed open after the 200 for Connection: {value!r}"
    # bytes behind the announced ones are never looked at, sent with the headers or with the last piece
    for body, behind in ((b'{"a": 1}', b"}"), (b'{"b": 2}', b'{"c": 3}'), (b"{}", b"\xff" * 5000)):
        answer = exchange(port, head(length(len(body))) + body + behind)
        assert json.loads(check_echo(answer, behind[:20])) == json.loads(body)
    with connect(port) as client:
        send(client, head(length(8)) + b'{"d"')
        assert until(lambda: unread(port, client) == 0 or answered(client)), "the first piece was not read"
        send(client, b': 4}{"e": 5}')
        assert json.loads(check_echo(receive(client)[0], "bytes behind the second piece")) == {"d": 4}
    # never looked at also means never taken: they are still in the socket when the handler is done
    for pieces, sent, behind in (
            ([head(length(8)) + b'{"f": 6}' + b'{"g": 7}'], {"f": 6}, b'{"g": 7}'),
            ([head(length(2)) + b"{}" + b"s" * 5000], {}, b"s" * 5000),
            ([head(length(8)) + b'{"h"', b": 8}" + b"behind"], {"h": 8}, b"behind")):
        raw, left = handled(*pieces)
        assert json.loads(check_echo(raw, pieces)) == sent
        assert left == behind, f"{len(left)} of the {len(behind)} bytes behind the body were left unread: {left[:50]!r}"


def number(text):
    """A JSON number as exact decimal: sign, digits without outer zeros, exponent."""
    mantissa, _, exponent = text.lstrip("-").lower().partition("e")
    whole, _, fraction = mantissa.partition(".")
    digits = (whole + fraction).lstrip("0")
    kept = digits.rstrip("0")
    if not kept:
        return ("number", "+", "0", 0)
    power = int(exponent or "0") - len(fraction) + len(digits) - len(kept)
    return ("number", "-" if text.startswith("-") else "+", kept, power)


def pairs(items):
    found = {}
    for key, value in items:
        found.setdefault(key, []).append(value)
    return found


def exact(text):
    """What criterion 2 compares, and nothing else."""
    return json.loads(text, object_pairs_hook=pairs, parse_int=number, parse_float=number)


def test_echo_keeps_every_key_and_value(port):
    """Criterion 2."""
    different = [("{}", "[]"), ("true", "1"), ("1", '"1"'), ('{"a": 1}', '{"a": [1]}'),
                 ('{"a": 1, "a": 2}', '{"a": 2, "a": 1}'), ("1", "-1"), ("1e2", "1e3")]
    for one, other in different:
        assert exact(one) != exact(other), (one, other)
    same = [("1e2", "100"), ('{"a":[1]}', ' { "a" : [ 1 ] } '), ('"\\u00e9\\/"', '"é/"'),
            ('{"a":1,"b":2,"a":3}', '{"b":2,"a":1,"a":3}')]
    for one, other in same:
        assert exact(one) == exact(other), (one, other)

    bodies = [
        b'{"a": 0.12345678901234567890123}',
        b'{"a": 1e400}',
        b'{"a": 1e100000000000000000000, "b": -2.5E-100000000000000000000}',
        b'{"n":' + b"7" * 4089 + b"}",
        b'{"big": 9007199254740993, "long": 123456789012345678901234567890, "neg": -0.000000000000000000000001}',
        b'{"zeros": [0, -0, 0.0, -0.50, 10, 1E+2, 0e7, 100.001e-02]}',
        b'{"a": 1, "a": 2}',
        b'{"o": {"k": [{"x": 1.10, "y": false, "x": 2e-400}, [3, 1, 2], null]}, "o": {}, "e": [], "t": true}',
        b'{"a": "\\ud800", "\\udfff": "b\\ud800c"}',
        '{"schl\u00fcssel": "\u00e9 \u20ac \U0001f600 \u2028", "": ""}'.encode(),
        b'{"esc": "\\u0000\\n\\t\\"\\\\ \\ud83d\\ude00", "sp": "  two  "}',
        b'{"more": "\\b\\f\\r\\/\\u00E9\x7f"}',
        b' \t\r\n {"spaced": [ 1 , 2 ]} \r\n\t ',
    ]
    for body in bodies:
        assert exact(check_echo(post(port, body), body)) == exact(body.decode()), body[:200]


def test_echo_waits_for_a_body_in_pieces(port):
    """Criterion 3. The pauses are what is tested, so they are fixed times."""
    # the second case cuts the two bytes of an é apart
    cases = [(1, b'{"a"', b": 1}", {"a": 1}), (1, b'{"b": "\xc3', b'\xa9"}', {"b": "é"}),
             (8, b'{"c"', b": 3}", {"c": 3})]
    clients = []
    for _, first, second, _ in cases:
        clients.append(connect(port))
        send(clients[-1], head(length(len(first) + len(second))) + first)
    start = time.monotonic()
    for client, (pause, _, second, sent) in zip(clients, cases):
        early = answered(client, max(0, start + pause - time.monotonic()))
        assert not early, f"answered before the body was complete: {receive(client)[0]!r}"
        send(client, second)
        assert json.loads(check_echo(receive(client)[0], sent)) == sent
        client.close()

    body = b'{"many": [1, 2, 3]}'
    with connect(port) as client:
        send(client, head(length(len(body))))
        for i in range(len(body)):
            time.sleep(0.03)
            send(client, body[i:i + 1])
        assert json.loads(check_echo(receive(client)[0], body)) == {"many": [1, 2, 3]}

    # a client that hopes for a "100 Continue": none comes, neither while the body is missing nor before the 200
    for value in (b"100-continue", b"100-Continue"):
        expect, body = b"Expect: " + value, b'{"expect": "' + value + b'"}'
        answer = post(port, body, expect)
        assert json.loads(check_echo(answer, "Expect, body at once")) == {"expect": value.decode()}
        with connect(port) as client:
            send(client, head(length(len(body)), expect))
            early = answered(client, 1)
            assert not early, f"something was sent before the body came: {receive(client)[0]!r}"
            send(client, body)
            assert json.loads(check_echo(receive(client)[0], "Expect, body later")) == {"expect": value.decode()}


def test_echo_needs_a_usable_length(port):
    """Criterion 4, and criterion 6 for a length of zeros alone. No body follows unless the case holds one."""
    chunked = b"Transfer-Encoding: chunked"
    unusable = [
        [], [length(b"")], [length(b"-1")], [length(b"+2")], [length(b"1_0")], [length(b"2.0")], [length(b"abc")],
        [length(b"\xb2")], [length(b"2, 2")], [length(b"2 2")], [length(b"0x2")], [length(b"\xa02")],
        [length(b"2\xa0")], [length(2), length(2)], [length(2), length(3)],
        [chunked], [length(2), chunked], [chunked, length(2)], [length(5000), chunked],
        [length(2), b"Transfer-Encoding : chunked"], [length(2), b"junk"],
    ]
    # only spaces and tabs around the digits do not count: any other sign before or behind them does
    for sign in (bytes([code]) for code in range(0x21, 0x7f) if not chr(code).isdigit()):
        unusable += [[length(sign + b"2")], [length(b"2" + sign)]]
    for fields in unusable:
        check_error(exchange(port, head(*fields)), 411, fields)
    for empty in (b"Transfer-Encoding:", b"Transfer-Encoding: \t"):
        check_error(exchange(port, head(length(2), empty) + b"{}"), 411, empty)

    for value in (b"0002", b"0" * 5000 + b"2", b" \t 2 \t ", b"2 ", b"2\t"):
        answer = exchange(port, head(length(value)) + b"{}")
        assert json.loads(check_echo(answer, value[-20:])) == {}
    assert json.loads(check_echo(exchange(port, head(b"content-length: 2") + b"{}"), "lower case")) == {}
    check_error(exchange(port, head(length(b"0" * 5000))), 400, "5000 zeros")


def test_echo_refuses_a_long_body_without_reading_it(port):
    """Criterion 5."""
    for value in (b"4097", b"5000", b"10000", b"9" * 5000, b"0" * 20 + b"4097", b"0" * 5000 + b"4097"):
        _, whole, raw = timed(port, [(0, head(length(value)))])
        check_error(raw, 413, value[-20:])
        assert whole <= 5, f"{value[-20:]!r}: the whole answer took {whole:.1f} seconds"
    body = b'{"k":"' + b"y" * 4088 + b'"}'
    for value in (b"4096", b"0" * 20 + b"4096"):
        answer = exchange(port, head(length(value)) + body)
        assert json.loads(check_echo(answer, value)) == json.loads(body)

    long = bytes(range(256)) * 16 + b"!"
    assert len(long) == 4097
    raw, left = handled(head(length(4097)) + long)
    check_error(raw, 413, "sent with the headers")
    assert left == long, f"only {len(left)} of the 4097 bytes of the body were left unread"


def test_echo_refuses_what_is_not_a_json_object(port):
    """Criterion 6."""
    bodies = [
        b"", b"[1]", b'"a"', b"null", b"true", b"17", b'{"a": 1', b"{}{}", b'{"a": 1} x', b'{"a": 1,}', b"{'a': 1}",
        b'{"a": NaN}', b'{"a": Infinity}', b'{"a": -Infinity}', b'{"a": [{"b": NaN}]}',
        b'{"a": "\xff"}', b'{"a": "\xed\xa0\x80"}', '{"a": 1}'.encode("utf-16"), '{"a": 1}'.encode("utf-16-le"),
        '{"a": 1}'.encode("utf-32"), b'\xef\xbb\xbf{"a": 1}', b'{"a": "\x01"}', b"\x0c{}", b"{}\x00",
        b"[" * 4096, b'{"a":' * 819,
        # almost an object: each breaks one rule of JSON inside the braces
        b'{"a": 1 "b": 2}', b'{"a" 1}', b'{"a"}', b'{"a":}', b"{,}", b'{"a": 1,, "b": 2}', b'{"a": [1,]}',
        b'{"a": [1 2]}', b'{"a": [,1]}', b'{"a": [1}', b'{"a": 1]', b"{a: 1}", b"{1: 2}", b'{"a": b}', b'{"a": True}',
        b'{"a": nul}', b'{"a": "b}', b'{"a": "\\x41"}', b'{"a": "\\u00g1"}', b'{"a": "\\u12"}', b'{"a": "\n"}',
        b'{"\t": 1}', b'{"a": 1 # b\n}', b'{"a":\x0b1}', b'{"a":\xc2\xa01}',
    ]
    # none of these is a number of JSON: as a value of the object, and deeper
    for wrong in ("01", "-01", "00", "-00", "007", "01.5", "00e1", "+1", "-", "--1", "1.", "-1.", ".5", "-.5", "1.e2",
                  "1e", "1e+", "1e1.5", "1.2.3", "0x1", "1_0", "- 1", "1 0", "\uff11", "\u0661", "-NaN", "nan", "inf"):
        bodies += [f'{{"a": {wrong}}}'.encode(), f'{{"a": [2, {{"b": {wrong}}}]}}'.encode()]
    for body in bodies:
        check_error(post(port, body), 400, body)
    # only the announced bytes are judged, and these are no object, although all that was sent is one
    for announced, sent in ((7, b'{"a": 1}'), (1, b"{}"), (0, b'{"b": 2}')):
        check_error(exchange(port, head(length(announced)) + sent), 400, (announced, sent))


def test_echo_refuses_a_body_cut_short(port):
    """Criterion 7. An answer within 5 seconds is not one that waited for the 10."""
    for announced, sent in ((100, b'{"a": 1}'), (100, b""), (4096, b'{"b": 2}' + b" " * 4087), (9, b'{"c": 3}')):
        with connect(port) as client:
            send(client, head(length(announced)) + sent)
            client.shutdown(socket.SHUT_WR)
            check_error(receive(client)[0], 400, (announced, sent[:20]))


def test_echo_closes_the_connection_after_an_error(port):
    """Criterion 8. The client keeps its side open."""
    keep = b"Connection: keep-alive"
    cases = []
    for fields in ([], [keep]):
        cases += [
            (400, head(length(3), *fields) + b"[1]"),
            (411, head(*fields)),
            (413, head(length(4097), *fields)),
            (411, head(length(b"x"), *fields) + b'{"unread": 1}'),
            (413, head(length(5000), *fields) + b"u" * 5000),
        ]
    cases.append((400, head(length(20), keep) + b"{"))  # this one comes after the 10 seconds
    for status, request in cases:
        with connect(port) as client:
            send(client, request)
            raw, ended, _ = receive(client, wait=20)
            check_error(raw, status, request[:200])
            assert ended, f"the connection stayed open after {request[:200]!r}"


def test_echo_errors_hold_nothing_from_the_body(port):
    """Criterion 9."""
    text = b'{"q7Zx-key": "q7Zx-value"'
    nan = text + b', "n": NaN}'
    not_utf8 = text + b', "b": "\xff"}'
    complete = [
        (400, head(length(len(text))) + text),
        (400, head(length(len(nan))) + nan),
        (400, head(length(len(not_utf8))) + not_utf8),
        (400, head(length(13)) + b'["q7Zx-item"]'),
        (411, head() + text),
        (411, head(length(b"abc")) + text),
        (413, head(length(5000)) + text),
    ]
    half = (400, head(length(2 * len(text))) + text)  # answered after the 10 seconds
    # a complete body is answered within 5 seconds, so that none of these waits for bytes that never come
    for status, request, wait in [(*case, 5) for case in complete] + [(*half, 20)]:
        raw = exchange(port, request, wait)
        assert b"q7Zx" not in raw, raw[:500]
        check_error(raw, status, request)


def test_others_are_served_after_each_error(port):
    """Criterion 10."""
    cases = [(400, head(length(3)) + b"[1]"), (411, head()), (413, head(length(4097))),
             (400, head(length(8)) + b'{"a"')]
    for status, request in cases:
        with connect(port) as client:
            send(client, request)
            check_error(receive(client, wait=20)[0], status, request)
            assert get(port, "/") == (200, "application/json", GREETING)
            body = b'{"after": %d}' % status
            assert json.loads(check_echo(post(port, body), status)) == {"after": status}


def half_sent(port, count):
    """Clients that announce 8 bytes and send 4, connected one after another, each with a thread of its own."""
    clients, before = [], set(threading.enumerate())
    for n in range(1, count + 1):
        clients.append(connect(port))
        send(clients[-1], head(length(8)) + b'{"a"')
        until(lambda: len(new_threads(before)) >= n or answered(clients[-1]))
        assert not answered(clients[-1]), f"client {n} was answered at once: {receive(clients[-1])[0][:200]!r}"
    waiting = new_threads(before)
    assert len(waiting) == count, f"{len(waiting)} threads wait for {count} clients"
    return clients, waiting


def test_waiting_clients_do_not_hold_up_others(port):
    """Criterion 11."""
    clients, waiting = half_sent(port, 50)
    try:
        start = time.monotonic()
        assert get(port, "/") == (200, "application/json", GREETING)
        assert time.monotonic() - start < 5
        assert all(thread.is_alive() for thread in waiting)
        assert not select.select(clients, [], [], 0)[0], "a waiting client was answered"
    finally:
        for client in clients:
            client.close()
        for thread in waiting:
            thread.join(15)


def timed(port, first, later=()):
    """The seconds from the last bytes of the headers to the first and to the last byte of the answer, and the answer.

    `first` and `later` are pairs of a time, counted from the connection, and bytes to send then. `first` ends the
    headers; `later` is only sent while no answer has come.
    """
    with connect(port) as client:
        start = time.monotonic()
        *before, last = first
        for at, data in before:
            time.sleep(max(0, start + at - time.monotonic()))
            send(client, data)
        time.sleep(max(0, start + last[0] - time.monotonic()))
        sent = time.monotonic()
        send(client, last[1])
        for at, data in later:
            if answered(client, max(0, sent + at - time.monotonic())):
                break
            send(client, data)
        came = answered(client, max(0, sent + 20 - time.monotonic()))
        began = time.monotonic() - sent
        raw, _, last = receive(client) if came else (b"", False, None)
        return began, (last or time.monotonic()) - sent, raw


def test_echo_stops_waiting_after_ten_seconds(port):
    """Criterion 12."""
    body = b'{"a": 1}'
    line, _, rest = head(length(8)).partition(b"\r\n")
    cases = {
        "half a body, then nothing": ([(0, head(length(8)) + b'{"a"')],),
        # from 1.5 seconds on: the fifth byte comes half a second before the answer is due and must not hasten it
        "one byte every 2 seconds": ([(0, head(length(8)))], [(1.5 + 2 * i, body[i:i + 1]) for i in range(8)]),
        "an object, but less than announced": ([(0, head(length(100)) + body)],),
        "the first piece after 8 seconds": ([(0, head(length(8)))], [(8, b'{"a"')]),
        "not one byte of the body": ([(0, head(length(8)))],),
        "headers that end 6 seconds later": ([(0, line + b"\r\n"), (6, rest + b'{"a"')],),
    }
    with ThreadPoolExecutor(len(cases)) as pool:
        running = {name: pool.submit(timed, port, *how) for name, how in cases.items()}
    for name, result in running.items():
        began, whole, raw = result.result()
        check_error(raw, 400, name)
        assert 10 <= began <= whole <= 15, f"{name}: answered from {began:.1f} to {whole:.1f} seconds"


def test_no_thread_is_left_after_ten_seconds(port):
    """Criterion 12."""
    clients, waiting = half_sent(port, 50)
    last = time.monotonic()
    try:
        for client in clients:
            check_error(receive(client, wait=max(0, last + 16 - time.monotonic()))[0], 400, "one of 50")
        until(lambda: not any(thread.is_alive() for thread in waiting), max(0, last + 15 - time.monotonic()))
        left = sum(thread.is_alive() for thread in waiting)
        assert left == 0, f"{left} threads are left 15 seconds after the last client sent its headers"
    finally:
        for client in clients:
            client.close()


def test_echo_stops_waiting_for_a_client_that_left(port, capfd):
    """Criterion 13, and criterion 17 for a reset: no traceback."""
    for leave in (reset, socket.socket.close):
        before = set(threading.enumerate())
        with connect(port) as client:
            send(client, head(length(8)) + b'{"a"')
            until(lambda: any(in_do_post(thread) for thread in new_threads(before)) or answered(client))
            assert not answered(client), f"answered before the client left: {receive(client)[0][:200]!r}"
            waiting = [thread for thread in new_threads(before) if in_do_post(thread)]
            assert len(waiting) == 1, "no thread waits for the client"
            capfd.readouterr()
            leave(client)
        waiting[0].join(5)
        assert not waiting[0].is_alive(), f"the thread still waits 5 seconds after {leave.__name__}"
        log = "".join(capfd.readouterr())
        if leave is reset:
            assert "Traceback" not in log and "Exception" not in log, log
        assert get(port, "/") == (200, "application/json", GREETING)


def page(method):
    """Today's whole answer to a method the service does not know, without its Date."""
    message = f"Unsupported method ('{method}')"
    content = (BaseHTTPRequestHandler.error_message_format % {
        "code": 501, "message": message, "explain": "Server does not support this operation"}).encode()
    top = [f"HTTP/1.0 501 {message}", SERVER, "Connection: close", "Content-Type: text/html;charset=utf-8",
           f"Content-Length: {len(content)}", "", ""]
    return "\r\n".join(top).encode() + (b"" if method == "HEAD" else content)


SERVER = f"Server: {BaseHTTPRequestHandler.server_version} {BaseHTTPRequestHandler.sys_version}"


def without_date(raw):
    top, gap, content = raw.partition(b"\r\n\r\n")
    return b"\r\n".join(line for line in top.split(b"\r\n") if not line.startswith(b"Date: ")) + gap + content


def test_other_posts_are_answered_as_before(port):
    """Criterion 14."""
    requests = []
    for target in (b"/", b"/nothing", b"/echo/", b"/echo?a=1", b"/echo#a", b"/ECHO", b"//echo", b"http://x/echo"):
        requests += [head(target=target), head(length(2), target=target) + b"{}"]
    requests.append(head(length(5000), target=b"/nothing") + b"z" * 5000)
    for request in requests:
        assert without_date(exchange(port, request)) == page("POST"), request[:100]


def test_other_methods_are_answered_as_before(port):
    """Criterion 15."""
    def json_answer(status_line, content):
        top = [status_line, SERVER, "Content-Type: application/json", f"Content-Length: {len(content)}", "", ""]
        return "\r\n".join(top).encode() + content

    greeting = json_answer("HTTP/1.0 200 OK", b'{"message": "hello from the sample service"}')
    missing = json_answer("HTTP/1.0 404 Not Found", b'{"error": "not found"}')
    cases = [(b"GET", b"/", greeting), (b"GET", b"/nothing", missing), (b"GET", b"/echo", missing),
             (b"PUT", b"/echo", page("PUT")), (b"HEAD", b"/echo", page("HEAD"))]
    for method, target, expected in cases:
        answer = exchange(port, head(target=target, method=method))
        assert without_date(answer) == expected, (method, target)


def test_the_service_imports_only_the_standard_library():
    """Criterion 16."""
    modules = sorted(pathlib.Path(app.__file__).parent.rglob("*.py"))
    assert modules
    for module in modules:
        for node in ast.walk(ast.parse(module.read_bytes())):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                assert top == "service" or top in sys.stdlib_module_names, f"{module.name} imports {name}"


def unread(port, client):
    """The bytes the client has sent that the service has not yet taken from its socket, as Linux tells it."""
    ends = (f":{port:04X}", f":{client.getsockname()[1]:04X}")
    for line in pathlib.Path("/proc/net/tcp").read_text().splitlines()[1:]:
        local, remote, _, queues = line.split()[1:5]
        if local.endswith(ends[0]) and remote.endswith(ends[1]):
            return int(queues.split(":")[1], 16)
    return None


def test_the_log_holds_nothing_from_a_body(tmp_path):
    """Criterion 17. A process of its own, so that all it writes is read, as `make run-background` keeps it."""
    log = tmp_path / "service.log"
    with log.open("wb") as out:
        service = subprocess.Popen([sys.executable, "-c", "from service import app; app.serve(port=0)"],
                                   cwd=pathlib.Path(app.__file__).parent.parent, stdout=out, stderr=out)
    try:
        assert until(lambda: b"\n" in log.read_bytes(), 10), "the service did not start"
        port = int(log.read_bytes().split(b"\n")[0].rsplit(b":", 1)[1])
        tasks = pathlib.Path(f"/proc/{service.pid}/task")
        idle = len(list(tasks.iterdir()))
        body = b'{"q7Zx": "q7Zx"}'
        with connect(port) as slow, connect(port) as cut:
            send(slow, head(length(100)) + body)
            check_echo(post(port, body), "200")
            check_error(post(port, b"[" + body + b"]"), 400, "no object")
            check_error(post(port, b'{"q7Zx": "q7Zx", "n": NaN}'), 400, "NaN")
            check_error(post(port, b'{"q7Zx": "\xff"}'), 400, "the byte FF")
            send(cut, head(length(100)) + body)
            cut.shutdown(socket.SHUT_WR)
            check_error(receive(cut)[0], 400, "cut short")
            check_error(exchange(port, head() + body), 411, "411")
            check_error(exchange(port, head(length(5000)) + body), 413, "413")
            with connect(port) as gone:
                send(gone, head(length(100)) + body[:8])
                assert until(lambda: unread(port, gone) == 0 or answered(gone)), "the half body was not read"
                reset(gone)
            check_error(receive(slow, wait=20)[0], 400, "after the 10 seconds")
        assert until(lambda: len(list(tasks.iterdir())) <= idle, 15), "a thread of the service did not end"
    finally:
        service.kill()
        service.wait()
    written = log.read_bytes()
    assert any(b"POST /echo" in line and b" 200" in line for line in written.split(b"\n")), written
    assert b"q7Zx" not in written, written[-2000:]
    # the byte FF as a number, as an escape, as itself, and as what it becomes when it is decoded all the same
    for form in (b"0xff", b"\\xff", b"%ff", b"\xff", b"\\u00ff", "\u00ff".encode(), b"\\udcff", b"\\ufffd",
                 "\ufffd".encode()):
        assert form not in written.lower(), (form, written[-2000:])
