"""Serve a bounded set of synthetic Responses replies on IPv4 loopback."""

import errno
from http.server import BaseHTTPRequestHandler
import json
from socketserver import TCPServer
import sys


ERROR_BYTES = 64 * 1024
RESPONSE_BYTES = 16 * 1024 * 1024
CUT_ERRORS = {
    "structured-quota": {"type": "usage_not_included"},
    "late-quota": {"code": "rate_limit_exceeded", "detail": "x" * 320,
                   "type": "credit_balance_exhausted"},
    "structured-rate": {"code": "rate_limit_exceeded", "detail": "quota"},
    "escaped-code": {"echo": '"usage_not_included"', "detail": '"usage_not_included'},
}


class Peer(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        if self.path != "/reply" or not 0 < int(self.headers["Content-Length"]) <= 4096:
            raise ValueError("unexpected fixture request")
        self.rfile.read(int(self.headers["Content-Length"]))
        case = self.server.case
        status = {"stream": 200, "refusal": 503, "declared": 503,
                  "quota": 429, "rate": 429, "unicode": 422}
        self.send_response_only(429 if case in CUT_ERRORS else status[case])
        self.send_header("Connection", "close")
        if case == "stream":
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            chunk = (b":" + b"x" * 1021 + b"\n\n") * 16
            frame = b"4000\r\n" + chunk + b"\r\n"
            for _ in range(RESPONSE_BYTES // len(chunk) + 1):
                self.wfile.write(frame)
            self.wfile.write(b"0\r\n\r\n")
        elif case in ("declared", "rate"):
            # The client rejects this length at the response head, before reading a body.
            self.send_header("Content-Length", str(RESPONSE_BYTES + 1))
            self.end_headers()
        else:
            body = b"x" * (ERROR_BYTES + 1)
            if case == "quota":
                body = b"Quota exhausted: " + body
            if case in CUT_ERRORS:
                body = json.dumps({"error": {**CUT_ERRORS[case], "message": body.decode()}}).encode()
            if case == "unicode":
                body = b"x" * (ERROR_BYTES - 1) + "€".encode()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)


class Server(TCPServer):
    timeout = 8

    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(5)
        return conn, addr

    def handle_error(self, request, address):
        # The client can close as soon as it has hit its bound.
        error = sys.exc_info()[1]
        if isinstance(error, (BrokenPipeError, ConnectionResetError)):
            return
        if isinstance(error, OSError) and error.errno == errno.EPROTOTYPE:
            return
        raise

    def handle_timeout(self):
        raise SystemExit("Timed out waiting for the next fixture request")


if __name__ == "__main__":
    with Server(("127.0.0.1", 0), Peer, bind_and_activate=False) as server:
        server.case = sys.argv[1]
        server.server_bind()
        port = server.server_address[1]
        if port == 1455:
            raise SystemExit("Reply fixture received the reserved port")
        server.server_activate()
        print(port, flush=True)
        for _ in range(int(sys.argv[2])):
            server.handle_request()
