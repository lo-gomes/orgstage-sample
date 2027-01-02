"""A tiny HTTP service on the standard library."""
import json
import re
import time
from email.errors import MissingHeaderBodySeparatorDefect
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GREETING = {"message": "hello from the sample service"}
BODY_LIMIT = 4096
BODY_SECONDS = 10


class HeaderLines:
    """Hands the header parser the lines as http.server ends them: only at an LF."""

    def __init__(self, stream):
        self.stream = stream

    def readline(self, limit):
        line = self.stream.readline(limit)
        end = b"\r\n" if line.endswith(b"\r\n") else b"\n" if line.endswith(b"\n") else b""
        return line.removesuffix(end).replace(b"\r", b"\0") + end


def refuse(word):
    raise ValueError("not a JSON value")


def is_json_object(data):
    try:
        # numbers stay text: only the yes or no is used
        value = json.loads(data.decode("utf-8"), parse_int=str, parse_float=str, parse_constant=refuse)
    except (ValueError, RecursionError):
        return False
    return isinstance(value, dict)


class Handler(BaseHTTPRequestHandler):
    rbufsize = 0  # a buffer would take the body off the socket together with the headers

    def parse_request(self):
        stream = self.rfile
        self.rfile = HeaderLines(stream)
        try:
            return super().parse_request()
        finally:
            self.rfile = stream

    def do_GET(self):
        if self.path == "/":
            self.answer(200, GREETING)
        else:
            self.answer(404, {"error": "not found"})

    def do_POST(self):
        deadline = time.monotonic() + BODY_SECONDS
        # self.path has //echo already made into /echo
        if self.requestline.split()[1] != "/echo":
            self.send_error(501, "Unsupported method (%r)" % self.command)
            return
        length = self.body_length()
        if length is None:
            self.answer(411, {"error": "a length is needed"})
        elif length > BODY_LIMIT:
            self.answer(413, {"error": "too long"})
        else:
            try:
                body = self.read_body(length, deadline)
            except ConnectionError:
                return  # the client reset: nobody to answer, and no traceback
            if body is not None and is_json_object(body):
                self.send_json(200, body)
            else:
                self.answer(400, {"error": "a JSON object is needed"})

    def body_length(self):
        """The usable Content-Length, or None. One of more than four digits counts as just above the limit."""
        values = self.headers.get_all("Content-Length", [])
        # after this defect the parser has hidden the rest of the headers
        cut = any(isinstance(defect, MissingHeaderBodySeparatorDefect) for defect in self.headers.defects)
        if cut or "Transfer-Encoding" in self.headers or len(values) != 1:
            return None
        value = values[0].strip(" \t")
        if not re.fullmatch("[0-9]+", value):
            return None
        digits = value.lstrip("0")
        return int(digits or "0") if len(digits) <= 4 else BODY_LIMIT + 1

    def read_body(self, length, deadline):
        """The announced bytes, or None if the client ends its sending or the deadline passes first."""
        body = b""
        before = self.connection.gettimeout()
        try:
            while len(body) < length:
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                self.connection.settimeout(left)
                piece = self.rfile.read(length - len(body))
                if not piece:
                    return None
                body += piece
        except TimeoutError:
            return None
        finally:
            self.connection.settimeout(before)
        return body

    def answer(self, status, body):
        self.send_json(status, json.dumps(body).encode())

    def send_json(self, status, data):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        print(self.address_string(), format % args, flush=True)


def serve(host="127.0.0.1", port=8080):
    with ThreadingHTTPServer((host, port), Handler) as server:
        print(f"listening on {host}:{server.server_port}", flush=True)
        server.serve_forever()
