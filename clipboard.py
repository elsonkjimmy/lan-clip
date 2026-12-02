"""System clipboard helpers supporting Wayland (wl-clipboard) and X11 (xclip/xsel)."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class ClipboardBackend:
    """Commands used to read from and write to the system clipboard."""

    name: str
    read_cmd: tuple[str, ...]
    write_cmd: tuple[str, ...]


_BACKENDS: tuple[ClipboardBackend, ...] = (
    ClipboardBackend(
        name="wl-clipboard",
        read_cmd=("wl-paste", "--no-newline"),
        write_cmd=("wl-copy",),
    ),
    ClipboardBackend(
        name="xclip",
        read_cmd=("xclip", "-o", "-selection", "clipboard"),
        write_cmd=("xclip", "-i", "-selection", "clipboard"),
    ),
    ClipboardBackend(
        name="xsel",
        read_cmd=("xsel", "--clipboard", "--output"),
        write_cmd=("xsel", "--clipboard", "--input"),
    ),
)


def detect_backend() -> ClipboardBackend:
    """Return the first available clipboard backend for the current session."""
    is_wayland = os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" or bool(
        os.environ.get("WAYLAND_DISPLAY")
    )
    ordered = _BACKENDS if is_wayland else (_BACKENDS[1], _BACKENDS[2], _BACKENDS[0])

    for backend in ordered:
        if shutil.which(backend.read_cmd[0]) and shutil.which(backend.write_cmd[0]):
            return backend

    raise RuntimeError(
        "No clipboard tool found. Install 'wl-clipboard' (Wayland) or 'xclip'/'xsel' (X11)."
    )


def get_clipboard(backend: ClipboardBackend | None = None) -> str:
    """Read current text from the system clipboard, returning '' when empty."""
    active = backend or detect_backend()
    result = subprocess.run(
        active.read_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        timeout=3,
        check=False,
    )
    if result.returncode != 0:
        return ""
    return result.stdout


def set_clipboard(text: str, backend: ClipboardBackend | None = None) -> None:
    """Write text to the system clipboard."""
    active = backend or detect_backend()
    # Redirect stdout/stderr to DEVNULL so forked clipboard daemons (wl-copy, xclip) do not hang.
    subprocess.run(
        active.write_cmd,
        input=text,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
        timeout=3,
        check=True,
    )
