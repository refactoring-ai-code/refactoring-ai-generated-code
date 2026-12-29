"""Loopback test server for the repository fixture, never user uploads."""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from score import normalize


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/api/score":
            self.send_error(404)
            return
        value = normalize(-3) if self.server.valid else "wrong"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())


with HTTPServer(("127.0.0.1", 0), Handler) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for valid in (True, False):
        server.valid = valid
        for revision in ("original", "candidate"):
            subprocess.run(
                ["node", "client.cjs", str(server.server_port), str(valid), revision],
                check=True, timeout=20,
            )
    server.shutdown()
