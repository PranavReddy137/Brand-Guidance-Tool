"""Optional container-loopback bridge to native Ollama on Docker Desktop."""

import argparse
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.forward({"/api/tags", "/api/version"})

    def do_POST(self):
        self.forward({"/api/chat"})

    def forward(self, allowed):
        if self.path not in allowed:
            return self.reply(404, b'{"error":"Unsupported Ollama route."}')
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 64 * 1024:
                return self.reply(413, b'{"error":"Request is too large."}')
            content = self.rfile.read(length) if length else None
        except (OSError, ValueError):
            return self.reply(400, b'{"error":"Invalid input."}')
        upstream = HTTPConnection("host.docker.internal", self.server.server_port, timeout=28)
        try:
            upstream.request(self.command, self.path, body=content, headers={"Content-Type": "application/json"})
            response = upstream.getresponse()
            result = response.read(256 * 1024 + 1)
            status = response.status
            if len(result) > 256 * 1024:
                status, result = 502, b'{"error":"Native Ollama response was too large."}'
        except (OSError, HTTPException):
            status, result = 503, b'{"error":"Native Ollama is unavailable."}'
        finally:
            upstream.close()
        self.reply(status, result)

    def reply(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=11434)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535.")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
