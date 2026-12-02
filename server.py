#!/usr/bin/env python3
"""Minimal LAN clipboard sharing HTTP server for Linux."""

from __future__ import annotations

import argparse
import errno
import json
from collections import deque
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from clipboard import ClipboardBackend, detect_backend, get_clipboard, set_clipboard
from network import get_lan_ip, render_qr_ascii

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY_BYTES = 1_048_576  # 1 MiB
HISTORY_LIMIT = 10

_STATIC_ROUTES: dict[str, tuple[str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/manifest.json": ("manifest.json", "application/manifest+json; charset=utf-8"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
}


class ClipboardState:
    """Thread-safe clipboard backend wrapper and recent history store."""

    def __init__(
        self,
        backend: ClipboardBackend,
        on_change: Callable[[str, list[str]], None] | None = None,
    ) -> None:
        self.backend = backend
        self._on_change = on_change
        self._lock = Lock()
        self._history: deque[str] = deque(maxlen=HISTORY_LIMIT)

    def _remember(self, text: str) -> None:
        if not text:
            return
        if self._history and self._history[0] == text:
            return
        if text in self._history:
            self._history.remove(text)
        self._history.appendleft(text)

    def read(self) -> tuple[str, list[str]]:
        with self._lock:
            text = get_clipboard(self.backend)
            self._remember(text)
            return text, list(self._history)

    def write(self, text: str, notify: bool = True) -> list[str]:
        with self._lock:
            set_clipboard(text, self.backend)
            self._remember(text)
            history = list(self._history)
        if notify and self._on_change is not None:
            self._on_change(text, history)
        return history


def make_handler(state: ClipboardState) -> type[BaseHTTPRequestHandler]:
    """Create a request handler bound to the shared ClipboardState."""

    class LanClipHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def _send_json(self, status: HTTPStatus, payload: dict[str, object]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            route = self.path.split("?", 1)[0]
            if route == "/api/clipboard":
                try:
                    text, history = state.read()
                    self._send_json(HTTPStatus.OK, {"text": text, "history": history})
                except Exception as exc:  # noqa: BLE001
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
                return

            static_entry = _STATIC_ROUTES.get(route)
            if not static_entry:
                self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
                return

            filename, content_type = static_entry
            file_path = STATIC_DIR / filename
            if not file_path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "Static file missing")
                return

            data = file_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:
            route = self.path.split("?", 1)[0]
            if route != "/api/clipboard":
                self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length"})
                return

            if length <= 0 or length > MAX_BODY_BYTES:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Payload size out of bounds"})
                return

            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON"})
                return

            text = payload.get("text") if isinstance(payload, dict) else None
            if not isinstance(text, str):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "'text' must be a string"})
                return

            try:
                history = state.write(text)
                self._send_json(
                    HTTPStatus.OK, {"ok": True, "text": text, "history": history}
                )
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    return LanClipHandler


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Share clipboard over LAN.")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="TCP port (default: 8765)")
    return parser.parse_args()


def create_server(
    host: str, preferred_port: int, handler: type[BaseHTTPRequestHandler]
) -> ThreadingHTTPServer:
    """Bind to preferred_port, or fall back to the next available port if busy."""
    for port in range(preferred_port, preferred_port + 20):
        try:
            return ThreadingHTTPServer((host, port), handler)
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE:
                raise
    return ThreadingHTTPServer((host, 0), handler)


def main() -> None:
    args = parse_args()
    backend = detect_backend()
    state = ClipboardState(backend)
    server = create_server(args.host, args.port, make_handler(state))
    actual_port = server.server_address[1]

    lan_ip = get_lan_ip()
    url = f"http://{lan_ip}:{actual_port}"

    if actual_port != args.port:
        print(f"Port {args.port} occupé, utilisation du port {actual_port}.")
    print(f"LAN Clip actif (backend: {backend.name})")
    print(f"Ouvrez sur votre téléphone : {url}")
    qr = render_qr_ascii(url)
    if qr:
        print()
        print(qr)
    print("Appuyez sur Ctrl+C pour arrêter.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
