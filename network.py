"""LAN IP discovery and terminal QR code helpers."""

from __future__ import annotations

import shutil
import socket
import subprocess


def get_lan_ip() -> str:
    """Return the primary local network IPv4 address, falling back to 127.0.0.1."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def render_qr_ascii(url: str) -> str | None:
    """Render a UTF-8 QR code using qrencode if available on PATH."""
    if not shutil.which("qrencode"):
        return None
    result = subprocess.run(
        ["qrencode", "-t", "UTF8", url],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        timeout=3,
        check=False,
    )
    return result.stdout if result.returncode == 0 else None
