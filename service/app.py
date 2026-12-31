"""A tiny HTTP service on the standard library."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GREETING = {"message": "hello from the sample service"}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.answer(200, GREETING)
        elif self.path == "/healthz":
            self.answer(200, {"status": "ok"})
        else:
            self.answer(404, {"error": "not found"})

    def answer(self, status, body):
        data = json.dumps(body).encode()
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

# "/healthz/" stays unknown
