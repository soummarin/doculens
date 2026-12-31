"""Small security primitives shared by the API and the services."""

import ipaddress
import re
import unicodedata
from urllib.parse import urlsplit

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def require_loopback_url(url: str) -> str:
    """Reject any address that would send document text off this computer."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not is_loopback_host(parts.hostname):
        raise ValueError("The local model address must point to this computer (localhost or 127.0.0.1).")
    return url.rstrip("/")


def clean_display_name(filename: str | None, fallback: str = "document") -> str:
    """Make a client-supplied filename safe to show and to send back in a header.

    The result is a label only. Files are stored under generated names, so nothing
    here is ever used to build a path.
    """
    name = unicodedata.normalize("NFC", filename or "")
    name = _CONTROL.sub("", name)
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip().lstrip(".")
    if not name:
        name = fallback
    if len(name) > 200:
        stem, dot, ext = name.rpartition(".")
        name = f"{stem[: 195 - len(ext)]}{dot}{ext}" if dot and len(ext) <= 8 else name[:200]
    return name
