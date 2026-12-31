"""Downloads that take only the files they need, and check what they receive."""

import hashlib
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

_HEADERS = {"User-Agent": "Mozilla/5.0 (dataset download)"}


def _open(url: str, headers: dict | None = None):
    for attempt in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=_HEADERS | (headers or {})), timeout=60)
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 3 or (isinstance(exc, urllib.error.HTTPError) and exc.code in {401, 403, 404}):
                raise
            time.sleep(2**attempt)
    raise RuntimeError("unreachable")


def fetch(url: str) -> bytes:
    with _open(url) as reply:
        return reply.read()


def fetch_json(url: str):
    return json.loads(fetch(url))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def quote(path: str) -> str:
    return urllib.parse.quote(path)


class _RangeFile(io.RawIOBase):
    """A remote file that is read in pieces with HTTP range requests."""

    def __init__(self, url: str) -> None:
        with _open(url, {"Range": "bytes=0-0"}) as reply:
            if "Content-Range" not in reply.headers:
                raise OSError("The server does not support partial downloads.")
            self._url = reply.geturl()
            self._size = int(reply.headers["Content-Range"].split("/")[1])
        self._position = 0
        self._block = (0, b"")

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._position

    def seek(self, offset: int, whence: int = 0) -> int:
        self._position = offset + (0, self._position, self._size)[whence]
        return self._position

    def read(self, count: int = -1) -> bytes:
        count = self._size - self._position if count < 0 else count
        start, data = self._block
        if not (start <= self._position and self._position + count <= start + len(data)):
            end = min(self._size, self._position + max(count, 1 << 17))
            with _open(self._url, {"Range": f"bytes={self._position}-{end - 1}"}) as reply:
                data = reply.read()
            start = self._position
            self._block = (start, data)
        offset = self._position - start
        piece = data[offset : offset + count]
        self._position += len(piece)
        return piece


def remote_zip(url: str) -> zipfile.ZipFile:
    """Open an archive without downloading it. Only the members that are read are transferred."""
    return zipfile.ZipFile(_RangeFile(url))
