"""LAN IP discovery and QR code helpers."""

from __future__ import annotations

import re
import shutil
import socket
import subprocess

_VIRTUAL_IFACE_PREFIXES = ("lo", "docker", "br-", "veth", "virbr", "tun", "tap", "wg", "tailscale")


def get_mdns_hostname() -> str:
    """Return the local mDNS hostname (e.g. 'mypc.local')."""
    host = socket.gethostname().strip()
    if not host:
        return "localhost.local"
    return host if host.endswith(".local") else f"{host}.local"


def get_lan_ip() -> str:
    """Return the primary local network IPv4 address, falling back to 127.0.0.1."""
    candidates = get_candidate_ips()
    if candidates:
        return candidates[0][1]

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def get_candidate_ips() -> list[tuple[str, str]]:
    """Return (interface, ipv4) pairs, prioritizing physical Wi-Fi/Ethernet interfaces."""
    if not shutil.which("ip"):
        return []

    result = subprocess.run(
        ["ip", "-4", "-o", "addr", "show", "up", "scope", "global"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        timeout=3,
        check=False,
    )
    if result.returncode != 0:
        return []

    physical: list[tuple[str, str]] = []
    other: list[tuple[str, str]] = []
    for line in result.stdout.splitlines():
        match = re.match(r"^\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)/", line.strip())
        if not match:
            continue
        iface, ip_addr = match.group(1), match.group(2)
        if iface.startswith(_VIRTUAL_IFACE_PREFIXES):
            other.append((iface, ip_addr))
        else:
            physical.append((iface, ip_addr))

    return physical + other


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


def render_qr_png(url: str) -> bytes | None:
    """Render a PNG QR code using qrencode if available on PATH."""
    if not shutil.which("qrencode"):
        return None
    result = subprocess.run(
        ["qrencode", "-t", "PNG", "-s", "6", "-m", "2", "-o", "-"],
        input=url.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=3,
        check=False,
    )
    return result.stdout if result.returncode == 0 and result.stdout else None
