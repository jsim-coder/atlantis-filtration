"""Serve the public site locally with the same security headers as CloudFront."""

from __future__ import annotations

import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from atlantis.security_headers import SECURITY_HEADERS

CANDIDATE_PORTS = (8000, 8002, 8088, 8765, 18080)


def site_root() -> Path:
    return Path(__file__).resolve().parents[3] / "frontend" / "src"


class SiteHandler(SimpleHTTPRequestHandler):
    """Static files only. Directory listings are not exposed."""

    def end_headers(self) -> None:
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path: str):  # noqa: ANN001 - stdlib signature
        self.send_error(404, "Not found")
        return None

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        if code != 404:
            super().send_error(code, message, explain)
            return
        body = (Path(self.directory) / "404.html").read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802 - stdlib name
        self.send_error(405, "Method not allowed")

    def do_PUT(self) -> None:  # noqa: N802 - stdlib name
        self.send_error(405, "Method not allowed")


def make_server(host: str, port: int) -> ThreadingHTTPServer:
    handler = partial(SiteHandler, directory=str(site_root()))
    return ThreadingHTTPServer((host, port), handler)


def choose_port(preferred: int) -> int:
    import socket

    candidates = [preferred, *[port for port in CANDIDATE_PORTS if port != preferred]]
    for port in candidates:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise OSError(
        "Windows refused every candidate port "
        f"({', '.join(str(port) for port in candidates)}). "
        "That is WinError 10013 or the port is already in use. Set ATLANTIS_PORT."
    )


def main() -> None:
    host = "127.0.0.1"
    preferred = int(os.environ.get("ATLANTIS_PORT", "8000"))
    port = choose_port(preferred)
    server = make_server(host, port)
    print(f"Atlantis Filtration local site: http://{host}:{port}", flush=True)
    print("HTML and CSS refresh when the browser reloads. No AWS resources are created.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
