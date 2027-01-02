import ast
import concurrent.futures
import contextlib
import http.client
import json
import os
import pathlib
import platform
import queue
import re
import runpy
import select
import socket
import struct
import subprocess
import sys
import threading
import time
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


# POST /echo. A test's docstring names its criteria; the names of the tests are the ones the plan gives.

ROOT = pathlib.Path(__file__).resolve().parents[1]
NO_LENGTH = (411, "application/json", {"error": "a length is needed"})
TOO_LONG = (413, "application/json", {"error": "too long"})
NO_OBJECT = (400, "application/json", {"error": "a JSON object is needed"})
GREETED = (200, "application/json", {"message": "hello from the sample service"})
NOTHING = (200, "application/json", {})
SECRET = b"q7Zx"
SECRET_BODY = b'{"q7Zx-key": "q7Zx-value"}'


def head(*fields, method=b"POST", target=b"/echo"):
    """Request line, header lines and the empty line."""
    return b"\r\n".join([method + b" " + target + b" HTTP/1.1", b"Host: test", *fields, b"", b""])


def length(n):
    return b"Content-Length: %d" % n


def connect(port):
    return socket.create_connection(("127.0.0.1", port), timeout=5)


def send(sock, data):
    """A service that has answered early may have closed already. The answer then tells what happened."""
    with contextlib.suppress(OSError):
        sock.sendall(data)


def content_size(top):
    """The Content-Length of an answer, -1 for one that is no number, or None without the field: nothing asks the
    service for it, and in HTTP/1.0 the end of the connection then ends the content."""
    found = re.search(rb"(?i)\r\ncontent-length:[ \t]*([^\r]*)", top)
    if not found:
        return None
    return int(found[1]) if found[1].strip().isdigit() else -1


def complete(data, ended=None):
    top, separator, content = data.partition(b"\r\n\r\n")
    size = content_size(top)
    return bool(separator) and (ended is not None if size is None else len(content) >= size)


def receive(sock, seconds, to_the_end=False):
    """What arrives within the time, up to a whole answer or up to the end of the connection, and how it ended:
    "closed", "reset", or None for a connection that is still open."""
    data = b""
    deadline = time.monotonic() + seconds
    while to_the_end or not complete(data):
        sock.settimeout(max(deadline - time.monotonic(), 0.001))
        try:
            piece = sock.recv(65536)
        except TimeoutError:
            return data, None
        except ConnectionResetError:
            return data, "reset"
        if not piece:
            return data, "closed"
        data += piece
    return data, None


def parse(data, ended):
    """Status, type and content of what receive() returned: as bytes, but the content of an error or a greeting as
    its object. Three times None for no whole answer, and for one whose Content-Length is not the number of bytes of
    its content: a client would read the content cut off there. An answer without that field is whole once the
    connection has ended; a reset counts too, because a JSON object that was cut off does not parse."""
    top, _, content = data.partition(b"\r\n\r\n")
    if not complete(data, ended) or content_size(top) not in (None, len(content)):
        return None, None, None
    status = int(top.split()[1])
    found = re.search(rb"(?i)\r\ncontent-type: *([^\r]*)", top)
    kind = found[1].decode() if found else None
    if kind == "application/json" and (status != 200 or content.startswith(b'{"message"')):
        with contextlib.suppress(ValueError):  # what is not JSON stays bytes, which equal no expected object
            content = json.loads(content)
    return status, kind, content


def ask(port, fields, body=b"", seconds=5):
    with connect(port) as sock:
        send(sock, head(*fields) + body)
        return parse(*receive(sock, seconds))


def echo(port, body, *fields):
    return ask(port, [length(len(body)), *fields], body)


def as_read(answer):
    """The answer with the content of a 200 as reading() sees it."""
    status, kind, content = answer
    return status, kind, reading(content) if status == 200 else content


def as_number(text):
    """A JSON number as an exact decimal: sign, digits without outer zeros, exponent."""
    sign, whole, part, power = re.fullmatch(r"(-?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?", text).groups()
    part = part or ""
    digits = (whole + part).lstrip("0")
    exponent = int(power or 0) - len(part)
    kept = digits.rstrip("0")
    if not kept:
        return "number", "", "0", 0
    return "number", sign, kept, exponent + len(digits) - len(kept)


def as_mapping(pairs):
    mapping = {}
    for key, value in pairs:
        mapping.setdefault(key, []).append(value)
    return mapping


def refuse(word):
    raise ValueError(f"{word} is not JSON")


def reading(data):
    """What criterion 2 compares, and nothing else."""
    return json.loads(data.decode("utf-8"), object_pairs_hook=as_mapping, parse_int=as_number,
                      parse_float=as_number, parse_constant=refuse)


def nested_arrays():
    body = b'{"a":' + b"[" * 2045 + b"]" * 2045 + b"}"
    assert len(body) == 4096
    return body


def object_of_4096_bytes():
    body = b'{"a":"' + b"x" * 4088 + b'"}'
    assert len(body) == 4096
    return body


def test_echo_answers_with_the_object_it_was_sent(port):
    """Criterion 1."""
    cases = {
        "empty": (b"{}", []),
        "4096 bytes": (object_of_4096_bytes(), []),
        "2045 arrays": (nested_arrays(), []),
        "text/plain": (b'{"plain": 1}', [b"Content-Type: text/plain"]),
        "form-data": (b'{"form": 2}', [b"Content-Type: multipart/form-data"]),
        "form-data with boundary": (b'{"form": 3}', [b"Content-Type: multipart/form-data; boundary=x"]),
        "white space around": (b' \r\n\t{"spaced": 4} \n', []),
    }
    got, expected = {}, {}
    for name, (body, fields) in cases.items():
        got[name] = as_read(echo(port, body, *fields))
        expected[name] = 200, "application/json", reading(body)
    assert got == expected
    with connect(port) as sock:  # http.server takes lines that end in LF alone too
        send(sock, head(length(10)).replace(b"\r\n", b"\n") + b'{"line":5}')
        assert as_read(parse(*receive(sock, 5))) == (200, "application/json", reading(b'{"line":5}'))


def test_echo_keeps_every_key_and_value(port):
    """Criterion 2."""
    different = [(b'{"a": {}}', b'{"a": []}'), (b'{"a": true}', b'{"a": 1}'), (b'{"a": 1}', b'{"a": "1"}'),
                 (b'{"a": 1}', b'{"a": [1]}'), (b'{"a": 1, "a": 2}', b'{"a": 2, "a": 1}')]
    for one, other in different:
        assert reading(one) != reading(other), (one, other)
    equal = [(b'{"a": 1e2}', b'{"a": 100}'), (b'{"a":[1,2]}', b' { "a" : [ 1 , 2 ] } '),
             ('{"a": "é/"}'.encode(), b'{"\\u0061": "\\u00e9\\/"}'),
             (b'{"a":1,"b":2,"a":3}', b'{"b":2,"a":1,"a":3}')]
    for one, other in equal:
        assert reading(one) == reading(other), (one, other)
    bodies = [
        b'{"a": 0.12345678901234567890123}',
        b'{"a": 1e400}',
        b'{"a": 1e100000000000000000000, "b": -2.5E-7}',
        b'{"a": ' + b"7" * 4089 + b"}",
        b'{"a": 1, "a": 2}',
        b'{"o": [{"k": 3, "j": 4, "k": 5}, [6, 7, [8.10000000000000000001, false, null]]]}',
        b'{"a": "\\ud800", "\\udc00": "b"}',
        '{"clé": "é€😀", "": "\\u0000 \\" \\\\"}'.encode(),
    ]
    got = [as_read(echo(port, body)) for body in bodies]
    assert got == [(200, "application/json", reading(body)) for body in bodies]


def together(*jobs):
    """Runs the jobs at the same time and returns their results in order."""
    with concurrent.futures.ThreadPoolExecutor(len(jobs)) as pool:
        return [future.result() for future in [pool.submit(job) for job in jobs]]


def test_echo_waits_for_a_body_in_pieces(port):
    """Criterion 3. What a client sends behind the announced bytes is no part of the body."""
    def in_two_pieces(pause, behind=b""):
        with connect(port) as sock:
            send(sock, head(length(8)) + b'{"a"')
            time.sleep(pause)  # the pause is what is tested
            send(sock, b": 1}" + behind)
            return as_read(parse(*receive(sock, 5)))

    whole = (200, "application/json", reading(b'{"a": 1}'))
    got = together(lambda: in_two_pieces(1), lambda: in_two_pieces(8), lambda: in_two_pieces(1, b"[2]"))
    assert got == [whole, whole, whole]


def test_echo_needs_a_usable_length(port):
    """Criteria 4 and 6."""
    values = [b"", b"-1", b"+2", b"1_0", b"2.0", b"abc", b"0x2", b"\xb2", b"2, 2", b"\xa02", b"X2", b"2X"]
    unusable = {repr(value): ([b"Content-Length: " + value], b"") for value in values}
    unusable |= {
        "no field": ([], b""),
        "twice": ([length(2), length(2)], b""),
        "two values": ([length(2), b"content-length: 3"], b""),
        "chunked": ([b"Transfer-Encoding: chunked"], b""),
        "chunked and length": ([length(2), b"Transfer-Encoding: chunked"], b""),
        "space before the colon": ([length(2), b"Transfer-Encoding : chunked"], b""),
        "chunked and 5000": ([length(5000), b"Transfer-Encoding: chunked"], b""),
        "another encoding": ([length(2), b"transfer-encoding: identity"], b"{}"),
        "empty encoding": ([length(2), b"Transfer-Encoding:"], b"{}"),
        "blank encoding": ([length(2), b"Transfer-Encoding: \t"], b"{}"),
    }
    got = {name: ask(port, fields, body) for name, (fields, body) in unusable.items()}
    assert got == dict.fromkeys(unusable, NO_LENGTH)

    usable = {"0002": b"0002", "5000 zeros and 2": b"0" * 5000 + b"2", "spaces and tabs": b" \t 2 \t "}
    got = {name: as_read(ask(port, [b"Content-Length: " + value], b"{}")) for name, value in usable.items()}
    assert got == dict.fromkeys(usable, NOTHING)
    assert ask(port, [b"Content-Length: " + b"0" * 5000]) == NO_OBJECT


def test_echo_refuses_a_long_body_without_reading_it(port):
    """Criterion 5."""
    values = {"4097": b"4097", "5000 nines": b"9" * 5000, "20 zeros": b"0" * 20 + b"4097",
              "5000 zeros": b"0" * 5000 + b"4097"}
    got = {name: ask(port, [b"Content-Length: " + value]) for name, value in values.items()}
    assert got == dict.fromkeys(values, TOO_LONG)
    assert echo(port, object_of_4096_bytes())[0] == 200

    body = bytes(range(256)) * 16 + b"!"
    assert len(body) == 4097
    client, server = socket.socketpair()
    with client, server:
        client.settimeout(5)
        server.settimeout(20)  # a handler that reads more than there is must not hang the run
        client.sendall(head(length(4097)) + body)
        app.Handler(server, ("127.0.0.1", 0), None)
        server.shutdown(socket.SHUT_WR)  # as the server does once its handler is done
        answer = parse(*receive(client, 5))
        server.setblocking(False)
        left = b""
        with contextlib.suppress(BlockingIOError):
            while len(left) < len(body) and (piece := server.recv(65536)):
                left += piece
    assert answer == TOO_LONG
    assert left == body


def test_echo_refuses_what_is_not_a_json_object(port):
    """Criterion 6."""
    bodies = {
        "nothing": b"",
        "array": b"[1]",
        "string": b'"a"',
        "null": b"null",
        "number": b"7",
        "not closed": b'{"a": 1',
        "two objects": b"{}{}",
        "text behind": b"{} x",
        "NaN": b'{"a": NaN}',
        "Infinity": b'{"a": Infinity}',
        "-Infinity": b'{"a": [-Infinity]}',
        "byte FF": b'{"a": "\xff"}',
        "surrogate bytes": b'{"a": "\xed\xa0\x80"}',
        "UTF-16": '{"a": 1}'.encode("utf-16"),
        "UTF-16 without mark": '{"a": 1}'.encode("utf-16-le"),
        "byte order mark": b'\xef\xbb\xbf{"a": 1}',
        "raw control character": b'{"a": "\x01"}',
        "4091 open arrays": b'{"a":' + b"[" * 4091,
    }
    got = {name: echo(port, body) for name, body in bodies.items()}
    assert got == dict.fromkeys(bodies, NO_OBJECT)


def test_echo_refuses_a_body_cut_short(port):
    """Criteria 7 and 8."""
    with connect(port) as sock:
        send(sock, head(length(100)) + b'{"a": 1}')
        sock.shutdown(socket.SHUT_WR)
        data, ended = receive(sock, 5, to_the_end=True)
    assert parse(data, ended) == NO_OBJECT
    assert ended == "closed"


def test_echo_closes_the_connection_after_an_error(port):
    """Criterion 8."""
    errors = {
        "400": ([length(3)], b"[1]", NO_OBJECT, {"closed"}),
        "411": ([], b"", NO_LENGTH, {"closed"}),
        "411 with a body": ([], b"[1, 2, 3]", NO_LENGTH, {"closed", "reset"}),
        "413": ([length(4097)], b"", TOO_LONG, {"closed"}),
        "413 with a body": ([length(4097)], b" " * 4097, TOO_LONG, {"closed", "reset"}),
    }
    got, expected = {}, {}
    for name, (fields, body, answer, ends) in errors.items():
        for extra in ([], [b"Connection: keep-alive"]):
            with connect(port) as sock:
                send(sock, head(*fields, *extra) + body)
                data, ended = receive(sock, 5, to_the_end=True)
            got[name, bool(extra)] = parse(data, ended), ended in ends
            expected[name, bool(extra)] = answer, True
    assert got == expected


def half_and_wait(port, announced, sent):
    """The raw answer to a body that stays incomplete, and how the connection ended."""
    with connect(port) as sock:
        send(sock, head(length(announced)) + sent)
        return receive(sock, 20, to_the_end=True)


def test_echo_errors_hold_nothing_from_the_body(port):
    """Criterion 9."""
    def raw(fields, body):
        with connect(port) as sock:
            send(sock, head(*fields) + body)
            return receive(sock, 5, to_the_end=True)

    unclosed = SECRET_BODY[:-1]
    answers = {
        400: raw([length(len(unclosed))], unclosed),
        411: raw([], SECRET_BODY),
        413: raw([length(5000)], SECRET_BODY.ljust(5000)),
    }
    late = half_and_wait(port, 100, SECRET_BODY)
    assert {status: parse(*answer)[0] for status, answer in answers.items()} == {400: 400, 411: 411, 413: 413}
    assert parse(*late) == NO_OBJECT
    assert [data for data, _ in [*answers.values(), late] if SECRET in data] == []


def test_others_are_served_after_each_error(port):
    """Criterion 10."""
    errors = [
        (NO_OBJECT, lambda: echo(port, b"[1]")),
        (NO_LENGTH, lambda: ask(port, [])),
        (TOO_LONG, lambda: ask(port, [length(4097)])),
        (NO_OBJECT, lambda: parse(*half_and_wait(port, 8, b'{"a"'))),
    ]
    for number, (expected, error) in enumerate(errors):
        assert error() == expected
        with connect(port) as sock:
            send(sock, head(method=b"GET", target=b"/"))
            assert parse(*receive(sock, 5)) == GREETED
        body = b'{"after": %d}' % number
        assert as_read(echo(port, body)) == (200, "application/json", reading(body))


class Service:
    """The service in a process of its own: its threads can be counted, and all it writes goes to one file."""

    def __init__(self, process, log):
        self.process, self.log = process, log
        assert wait_until(lambda: re.search(rb"listening on [^:]+:\d+\n", log.read_bytes()), 10), log.read_bytes()
        self.port = int(re.search(rb"listening on [^:]+:(\d+)\n", log.read_bytes())[1])
        self.idle = self.threads()

    def threads(self):
        return len(os.listdir(f"/proc/{self.process.pid}/task"))

    def waiting(self):
        """The threads beyond those of the idle service."""
        return self.threads() - self.idle

    def nobody_waits(self, seconds):
        return wait_until(lambda: self.waiting() == 0, seconds)

    def has_taken_all(self, sock):
        """Whether the service's side of this connection has no byte left to read (Linux)."""
        ends = (f":{self.port:04X}", f":{sock.getsockname()[1]:04X}")
        for line in pathlib.Path("/proc/net/tcp").read_text().splitlines()[1:]:
            fields = line.split()
            if (fields[1][-5:], fields[2][-5:]) == ends:
                return int(fields[4].split(":")[1], 16) == 0
        return False


def wait_until(condition, seconds):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


@pytest.fixture
def service(tmp_path):
    log = tmp_path / "service.log"
    program = "from service.app import serve; serve(port=0)"
    with log.open("wb") as out:
        process = subprocess.Popen([sys.executable, "-u", "-c", program], cwd=ROOT, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=out)
    try:
        yield Service(process, log)
    finally:
        process.kill()
        process.wait()


def fifty(port, data):
    """50 clients, connected one after another, each with the same bytes sent."""
    clients = []
    for _ in range(50):
        clients.append(connect(port))
        send(clients[-1], data)
        time.sleep(0.02)  # pacing: http.server queues only 5 connections
    return clients


def test_waiting_clients_do_not_hold_up_others(service):
    """Criterion 11."""
    clients = fifty(service.port, head(length(8)) + b'{"a"')
    try:
        all_wait = wait_until(lambda: service.waiting() == 50, 5)
        assert all_wait, f"{service.waiting()} threads wait"
        assert select.select(clients, [], [], 0)[0] == []
        with connect(service.port) as sock:
            send(sock, head(method=b"GET", target=b"/"))
            assert parse(*receive(sock, 5)) == GREETED
        assert select.select(clients, [], [], 0)[0] == []
        assert service.waiting() >= 50
    finally:
        for client in clients:
            client.close()


def late_answer(sock, start):
    """The answer, the seconds it took since start, and how the connection ended after it."""
    data, ended = receive(sock, start + 20 - time.monotonic())
    seconds = time.monotonic() - start
    if ended is None and complete(data):
        rest, ended = receive(sock, 5, to_the_end=True)
        data += rest
    return parse(data, ended), seconds, ended


def answered(sock, seconds):
    """Waits that long for the service to say something, and tells whether it did."""
    return bool(select.select([sock], [], [], seconds)[0])


def test_echo_stops_waiting_after_ten_seconds(port):
    """Criteria 12 and 8."""
    def at_once(announced, sent):
        with connect(port) as sock:
            start = time.monotonic()
            send(sock, head(length(announced)))
            send(sock, sent)
            return late_answer(sock, start)

    def drips():
        with connect(port) as sock:
            start = time.monotonic()
            send(sock, head(length(8)))
            for byte in b'{"a": 1}':
                send(sock, bytes([byte]))
                if answered(sock, 2):
                    break
            return late_answer(sock, start)

    def begins_late():
        with connect(port) as sock:
            start = time.monotonic()
            send(sock, head(length(8)))
            if not answered(sock, 8):
                send(sock, b'{"a"')
            return late_answer(sock, start)

    def ends_late():
        with connect(port) as sock:
            start = time.monotonic()
            send(sock, head(length(8)) + b'{"a"')
            if not answered(sock, 9.5):
                send(sock, b": ")  # two bytes are still missing, so nothing but the limit ends the wait
            return late_answer(sock, start)

    def slow_headers():
        request = head(length(8))
        line = request.index(b"\n") + 1
        with connect(port) as sock:
            send(sock, request[:line])
            answered(sock, 6)
            start = time.monotonic()
            send(sock, request[line:] + b'{"a"')
            return late_answer(sock, start)

    jobs = {
        "half a body": lambda: at_once(8, b'{"a"'),
        "one byte every 2 seconds": drips,
        "an object, but 100 announced": lambda: at_once(100, b'{"a": 1}'),
        "first piece after 8 seconds": begins_late,
        "another piece after 9.5 seconds": ends_late,
        "not one byte": lambda: at_once(8, b""),
        "headers that took 6 seconds": slow_headers,
    }
    got = dict(zip(jobs, together(*jobs.values())))
    assert {name: answer for name, (answer, _, _) in got.items()} == dict.fromkeys(jobs, NO_OBJECT)
    assert {name: seconds for name, (_, seconds, _) in got.items() if not 10 <= seconds <= 15} == {}
    assert {name: ended for name, (_, _, ended) in got.items()} == dict.fromkeys(jobs, "closed")


def test_no_thread_is_left_after_ten_seconds(service):
    """Criterion 12."""
    clients = fifty(service.port, head(length(8)) + b'{"a"')
    last = time.monotonic()
    try:
        answers = [parse(*receive(client, max(last + 20 - time.monotonic(), 0.1))) for client in clients]
        assert answers == [NO_OBJECT] * 50
        # the clients are still connected, so it is not their leaving that ends the threads
        gone = service.nobody_waits(max(last + 15 - time.monotonic(), 0))
        assert gone, f"{service.waiting()} threads are left"
    finally:
        for client in clients:
            client.close()


def reset(sock):
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    sock.close()


def leave_after_half(service, leave):
    """Sends half a body, sees the service wait for the rest, and leaves."""
    with connect(service.port) as sock:
        send(sock, head(length(8)) + b'{"q7')
        waits = wait_until(lambda: service.waiting() == 1 and service.has_taken_all(sock), 5)
        assert waits and not answered(sock, 0.2), "no thread waits for the rest of the body"
        leave(sock)


def test_echo_stops_waiting_for_a_client_that_left(service):
    """Criterion 13."""
    for leave in (reset, socket.socket.close):  # the reset first: after a close the log may hold a traceback
        leave_after_half(service, leave)
        assert service.nobody_waits(5), f"the thread is still there after {leave.__name__}"
        with connect(service.port) as sock:
            send(sock, head(method=b"GET", target=b"/"))
            assert parse(*receive(sock, 5)) == GREETED
        if leave is reset:
            assert service.nobody_waits(5)
            assert b"Traceback" not in service.log.read_bytes()


# The byte FF as a log can show it: as it is or decoded as Latin-1, escaped as in the repr of bytes or of a str
# that stands for it, percent-encoded, or as its two hex digits alone.
BYTE_FF = re.compile(rb"(?i)\xff|\xc3\xbf|\\xff|\\udcff|\\u00ff|%ff|(?<![0-9a-z])ff(?![0-9a-z])")


def test_the_log_holds_nothing_from_a_body(service):
    """Criterion 17."""
    port = service.port

    def cut_short():
        with connect(port) as sock:
            send(sock, head(length(100)) + SECRET_BODY)
            sock.shutdown(socket.SHUT_WR)
            return parse(*receive(sock, 5))[0]

    listed = b"[" + SECRET_BODY + b"]"
    got = {
        "200": echo(port, SECRET_BODY)[0],
        "no object": echo(port, listed)[0],
        "cut short": cut_short(),
        "10 seconds": parse(*half_and_wait(port, 100, SECRET_BODY))[0],
        "411": ask(port, [], SECRET_BODY)[0],
        "413": ask(port, [length(5000)], SECRET_BODY.ljust(5000))[0],
        "byte FF": echo(port, b'{"q7Zx": "\xff"}')[0],
    }
    assert got == {"200": 200, "no object": 400, "cut short": 400, "10 seconds": 400, "411": 411, "413": 413,
                   "byte FF": 400}
    assert service.nobody_waits(5)
    with connect(port) as sock:
        send(sock, head(length(2 * len(SECRET_BODY))) + SECRET_BODY)
        assert wait_until(lambda: service.waiting() == 1 and service.has_taken_all(sock), 5)
        reset(sock)
    assert service.nobody_waits(5)
    log = service.log.read_bytes()
    assert re.search(rb'"POST /echo HTTP/1\.1" 200', log), log
    assert SECRET not in log
    assert b"0xff" not in log
    assert BYTE_FF.findall(log) == [], log


def today(method, status, phrase, kind, content, close=False):
    """An answer as the service gives it today, without its Date."""
    lines = [f"HTTP/1.0 {status} {phrase}", f"Server: BaseHTTP/0.6 Python/{platform.python_version()}"]
    lines += ["Connection: close"] if close else []
    lines += [f"Content-Type: {kind}", f"Content-Length: {len(content)}", "", ""]
    return "\r\n".join(lines).encode() + (b"" if method == "HEAD" else content)


def refused(method, status, message, explanation):
    page = f"""<!DOCTYPE HTML>
<html lang="en">
    <head>
        <meta charset="utf-8">
        <title>Error response</title>
    </head>
    <body>
        <h1>Error response</h1>
        <p>Error code: {status}</p>
        <p>Message: {message}.</p>
        <p>Error code explanation: {status} - {explanation}.</p>
    </body>
</html>
""".encode()
    return today(method, status, message, "text/html;charset=utf-8", page, close=True)


def unsupported(method):
    return refused(method, 501, f"Unsupported method ('{method}')", "Server does not support this operation")


def without_date(port, request, ends_sending=False):
    with connect(port) as sock:
        send(sock, request)
        if ends_sending:
            sock.shutdown(socket.SHUT_WR)
        data = receive(sock, 5, to_the_end=True)[0]
    return re.sub(rb"\r\nDate: [^\r]*", b"", data, count=1)


def test_other_posts_are_answered_as_before(port):
    """Criterion 14."""
    targets = [b"/", b"/nothing", b"/echo/", b"/echo?a=1", b"//echo", b"http://x/echo", b"/Echo", b"/echoes"]
    requests = {}
    for target in targets:
        requests[target, "bare"] = head(target=target)
        requests[target, "body"] = head(length(2), target=target) + b"{}"
    requests[b"/nothing", "long"] = head(length(5000), target=b"/nothing") + b"x" * 5000
    got = {name: without_date(port, request) for name, request in requests.items()}
    assert got == dict.fromkeys(requests, unsupported("POST"))


def test_other_methods_are_answered_as_before(port):
    """Criterion 15."""
    greeting = b'{"message": "hello from the sample service"}'
    missing = today("GET", 404, "Not Found", "application/json", b'{"error": "not found"}')
    expected = {
        ("GET", "/"): today("GET", 200, "OK", "application/json", greeting),
        ("GET", "/nothing"): missing,
        ("GET", "/echo"): missing,
        ("PUT", "/echo"): unsupported("PUT"),
        ("HEAD", "/echo"): unsupported("HEAD"),
    }
    got = {(m, t): without_date(port, head(method=m.encode(), target=t.encode())) for m, t in expected}
    assert got == expected


def test_header_lines_are_taken_as_before(port):
    """Criterion 15: how a header line ends, and the 65536 bytes it may have, decide as they do today."""
    start = b"GET / HTTP/1.1\r\n"
    unfinished = start + b"X: ".ljust(65536, b"a")
    with_bare_cr = start + b"X: a\r".ljust(65534, b"a") + b"\r\n\r\n"
    greeting = today("GET", 200, "OK", "application/json", b'{"message": "hello from the sample service"}')
    too_long = refused("GET", 431, "Line too long", "got more than 65536 bytes when reading header line")
    got = {
        "LF alone": without_date(port, b"GET / HTTP/1.1\nHost: test\nX: a\n\n"),
        "65536 bytes, then the end of the sending": without_date(port, unfinished, ends_sending=True),
        "65536 bytes with a bare CR": without_date(port, with_bare_cr),
        # the client keeps its side open and sends no line end: the answer must not wait for one
        "65537 bytes without an end": without_date(port, unfinished + b"a"),
    }
    assert got == {**dict.fromkeys(got, greeting), "65537 bytes without an end": too_long}


def test_the_service_imports_only_the_standard_library():
    """Criterion 16."""
    files = sorted((ROOT / "service").rglob("*.py"))
    assert ROOT / "service" / "app.py" in files
    foreign = []
    for file in files:
        for node in ast.walk(ast.parse(file.read_bytes())):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names = [node.module]
            else:
                continue
            foreign += [(file.name, name) for name in names
                        if name.split(".")[0] not in {"service", *sys.stdlib_module_names}]
    assert foreign == []
