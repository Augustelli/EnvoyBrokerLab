import os
import json
import socket
from http.server import BaseHTTPRequestHandler, HTTPServer

SERVICE_NAME = os.getenv("SERVICE_NAME", "unknown-service")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(
            {
                "service": SERVICE_NAME,
                "path": self.path,
                "host_header": self.headers.get("Host"),
                "container_hostname": socket.gethostname(),
            },
            indent=2,
        ).encode("utf-8")

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", 5000), Handler)
    print(f"Starting {SERVICE_NAME} on port 5000")
    server.serve_forever()