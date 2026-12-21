#!/usr/bin/env python3
"""Minimal HTTP 2-of-3 supernode voter process (stdlib only, no dependencies)."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import platform


def make_handler(voter_id: str):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: dict) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/health":
                self._send(200, {"status": "ok", "voter_id": voter_id, "host": platform.node()})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path == "/vote":
                length = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                self._send(200, {
                    "vote": "APPROVE",
                    "voter_id": voter_id,
                    "host": platform.node(),
                    "proposal": req.get("proposal"),
                    "term": req.get("term"),
                })
            else:
                self._send(404, {"error": "not found"})

        def log_message(self, format, *args):  # noqa: A002
            return

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voter-id", required=True)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18765)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.bind, args.port), make_handler(args.voter_id))
    server.serve_forever()


if __name__ == "__main__":
    main()
