"""Serve the public site locally with the same security headers as CloudFront."""

from __future__ import annotations

import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from atlantis.bookings import (
    SAVE_FAILED_MESSAGE,
    SUCCESS_MESSAGE,
    TOO_LARGE_MESSAGE,
    BookingRejected,
    MAX_BODY_BYTES,
    accept_booking,
    accept_update,
    browser_page,
    describe_booking,
    next_booking_state,
    parse_body,
)
from atlantis.security_headers import SECURITY_HEADERS

CANDIDATE_PORTS = (8000, 8002, 8088, 8765, 18080)


def site_root() -> Path:
    return Path(__file__).resolve().parents[3] / "frontend" / "src"


class SiteHandler(SimpleHTTPRequestHandler):
    """Static files plus the local booking list. Directory listings are not exposed."""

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

    def do_GET(self) -> None:  # noqa: N802 - stdlib name
        if self.path.split("?", 1)[0] == "/api/bookings":
            self._list_local_bookings()
            return
        super().do_GET()

    def _list_local_bookings(self) -> None:
        bookings, more = _read_local_bookings()
        body = json.dumps({"bookings": bookings, "more": more}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802 - stdlib name
        path = self.path.split("?", 1)[0]
        if path not in ("/api/bookings", "/api/bookings/update"):
            self.send_error(405, "Method not allowed")
            return
        content_type = self.headers.get("Content-Type", "")
        html = "application/json" not in content_type.lower()
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._booking_response(400, "That booking could not be read.", html)
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self._booking_response(413, TOO_LARGE_MESSAGE, html)
            return
        raw = self.rfile.read(length)
        if path == "/api/bookings/update":
            self._update_local_booking(raw)
            return
        try:
            booking = accept_booking(parse_body(raw.decode("utf-8"), content_type))
        except (BookingRejected, UnicodeDecodeError) as error:
            message = error.message if isinstance(error, BookingRejected) else "That booking could not be read."
            self._booking_response(400, message, html)
            return
        if booking is None:
            self._booking_response(200, SUCCESS_MESSAGE, html)
            return
        try:
            _save_local_booking(booking)
        except OSError:
            self._booking_response(500, SAVE_FAILED_MESSAGE, html)
            return
        self._booking_response(201, SUCCESS_MESSAGE, html)

    def _booking_response(self, status: int, message: str, html: bool) -> None:
        if html:
            body = browser_page(message).encode("utf-8")
            content_type = "text/html; charset=utf-8"
        else:
            body = json.dumps({"ok": status < 400, "message": message}).encode("utf-8")
            content_type = "application/json; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _update_local_booking(self, raw: bytes) -> None:
        try:
            change = accept_update(raw.decode("utf-8"))
            _rewrite_local_booking(change)
        except (BookingRejected, UnicodeDecodeError) as error:
            message = error.message if isinstance(error, BookingRejected) else "That booking could not be read."
            self._booking_response(400, message, False)
            return
        except OSError:
            self._booking_response(500, SAVE_FAILED_MESSAGE, False)
            return
        body = json.dumps({"ok": True}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self) -> None:  # noqa: N802 - stdlib name
        self.send_error(405, "Method not allowed")


def _booking_path() -> Path:
    configured = os.environ.get("ATLANTIS_BOOKING_FILE", "")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / ".local" / "bookings.jsonl"


def _save_local_booking(booking: dict[str, str]) -> None:
    path = _booking_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(booking, ensure_ascii=True) + "\n")


def _rewrite_local_booking(change: dict[str, str]) -> None:
    path = _booking_path()
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    found = False
    updated: list[str] = []
    for line in lines:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            updated.append(line)
            continue
        if isinstance(item, dict) and item.get("sk") == change["id"]:
            state = next_booking_state(item, change)
            item["status"] = state["status"]
            item["comments"] = state["comments"]
            updated.append(json.dumps(item, ensure_ascii=True))
            found = True
        else:
            updated.append(line)
    if not found:
        raise BookingRejected("That booking was not found.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(updated) + ("\n" if updated else ""), encoding="utf-8")


def _read_local_bookings() -> tuple[list[dict[str, object]], bool]:
    path = _booking_path()
    if not path.exists():
        return [], False
    parsed: list[dict[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(item, dict):
            continue
        if not all(isinstance(item.get(key), str) and item.get(key) for key in ("created_at", "phone", "email")):
            continue
        parsed.append(item)
    parsed.sort(key=lambda item: item["created_at"], reverse=True)
    shown = [describe_booking(item) for item in parsed[:100]]
    return shown, len(parsed) > 100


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
