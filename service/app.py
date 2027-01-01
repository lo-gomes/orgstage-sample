"""A tiny HTTP service on the standard library."""
import json
import re
import time
from http.client import HTTPMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

GREETING = {"message": "hello from the sample service"}
MAX_BODY = 4096
SECONDS_FOR_BODY = 10


class Headers(HTTPMessage):
    def get_content_type(self):
        return "text/plain"  # so that lines the parser could not read stay behind as one text, whatever was sent


class Handler(BaseHTTPRequestHandler):
    MessageClass = Headers
    rbufsize = 0  # no byte of a body leaves the socket before its length is judged

    def parse_request(self):
        stream = self.rfile

        def readline(limit=-1):
            # the header parser would end a field at a CR without LF; as NUL it stays part of the field
            return re.sub(rb"\r(?!\n)", b"\0", stream.readline(limit))

        self.rfile = SimpleNamespace(readline=readline)  # parse_request reads the header lines and nothing else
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
        deadline = time.monotonic() + SECONDS_FOR_BODY
        if self.requestline.split()[1] != "/echo":  # self.path makes /echo of //echo
            self.send_error(501, "Unsupported method (%r)" % self.command)
            return
        length = self.body_length()
        if length is None:
            self.answer(411, {"error": "a length is needed"})
        elif length > MAX_BODY:
            self.answer(413, {"error": "too long"})
        else:
            try:
                body = self.read_body(length, deadline)
            except OSError:  # the client is gone: nobody to answer
                return
            if len(body) == length and is_json_object(body):
                self.send_json(200, body)
            else:
                self.answer(400, {"error": "a JSON object is needed"})

    def body_length(self):
        """The announced length, MAX_BODY + 1 for any that is longer, or None if there is no usable one."""
        values = self.headers.get_all("Content-Length", [])
        if len(values) != 1 or "Transfer-Encoding" in self.headers or self.headers.get_payload():
            return None
        digits = values[0].strip(" \t")
        if not (digits.isascii() and digits.isdigit()):
            return None
        digits = digits.lstrip("0") or "0"
        return int(digits) if len(digits) <= len(str(MAX_BODY)) else MAX_BODY + 1

    def read_body(self, length, deadline):
        """The bytes that came before the client ended its sending or the deadline passed, at most `length`."""
        body = b""
        before = self.connection.gettimeout()
        try:
            while len(body) < length and (left := deadline - time.monotonic()) > 0:
                self.connection.settimeout(left)
                piece = self.rfile.read(length - len(body))  # unbuffered: a single recv
                if not piece:
                    break
                body += piece
        except TimeoutError:
            pass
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


def is_json_object(data):
    def refuse(constant):
        raise ValueError(constant)

    try:
        # numbers stay text: only whether it parses counts
        value = json.loads(data.decode("utf-8"), parse_int=str, parse_float=str, parse_constant=refuse)
    except (ValueError, RecursionError):
        return False
    return isinstance(value, dict)


def serve(host="127.0.0.1", port=8080):
    with ThreadingHTTPServer((host, port), Handler) as server:
        print(f"listening on {host}:{server.server_port}", flush=True)
        server.serve_forever()
