"""Local file storage. Paths are built only from generated names."""

import errno
import hashlib
import os
import re
import shutil
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import BinaryIO

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError

_STORED = re.compile(r"^[0-9a-f]{32}\.(?:pdf|png|jpg|tiff)$")
_ID = re.compile(r"^[0-9a-f]{32}$")
CHUNK = 1024 * 1024


class TooLargeError(AppError):
    status_code = 413
    code = "too_large"


class NoSpaceError(AppError):
    status_code = 507
    code = "disk_full"


def total_size(paths: Iterable[Path]) -> int:
    """Add up file sizes. The worker and other requests keep working, so a file may be gone by the time it is measured."""
    total = 0
    for path in paths:
        try:
            total += path.stat().st_size
        except FileNotFoundError:
            continue
    return total


class FileStorage:
    def __init__(self, files_dir: Path | None = None, derived_dir: Path | None = None) -> None:
        settings = get_settings()
        self.files_dir = files_dir or settings.files_dir
        self.derived_dir = derived_dir or settings.derived_dir
        for directory in (self.files_dir, self.derived_dir):
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)

    # Originals ------------------------------------------------------------

    def receive(self, source: BinaryIO, *, max_bytes: int) -> tuple[Path, int, str]:
        """Stream an upload to a temporary file, counting and hashing as it arrives."""
        temporary = self.files_dir / f".incoming-{uuid.uuid4().hex}"
        digest = hashlib.sha256()
        size = 0
        try:
            with temporary.open("xb") as target:
                os.chmod(temporary, 0o600)
                while chunk := source.read(CHUNK):
                    size += len(chunk)
                    if size > max_bytes:
                        raise TooLargeError(
                            f"This file is larger than {max_bytes // (1024 * 1024)} MB. You can change the limit in Settings."
                        )
                    digest.update(chunk)
                    target.write(chunk)
        except OSError as exc:
            temporary.unlink(missing_ok=True)
            if exc.errno in {errno.ENOSPC, errno.EDQUOT}:
                raise NoSpaceError("There is not enough free space on this computer to keep the file.") from exc
            raise
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return temporary, size, digest.hexdigest()

    def keep(self, temporary: Path, extension: str) -> str:
        name = f"{uuid.uuid4().hex}.{extension}"
        temporary.replace(self.path(name))
        return name

    def path(self, stored_filename: str) -> Path:
        if not _STORED.fullmatch(stored_filename):
            raise NotFoundError("The file is not available.")
        return self.files_dir / stored_filename

    def existing_path(self, stored_filename: str) -> Path:
        path = self.path(stored_filename)
        if not path.is_file():
            raise NotFoundError("The original file is no longer stored on this computer.", code="file_missing")
        return path

    def delete_original(self, stored_filename: str) -> None:
        self.path(stored_filename).unlink(missing_ok=True)

    # Page images produced while reading ------------------------------------

    def derived(self, document_id: str) -> Path:
        if not _ID.fullmatch(document_id):
            raise NotFoundError("Document not found.")
        return self.derived_dir / document_id

    def page_image(self, document_id: str, page_number: int) -> Path:
        return self.derived(document_id) / f"page-{int(page_number)}.jpg"

    def clear_derived(self, document_id: str) -> None:
        shutil.rmtree(self.derived(document_id), ignore_errors=True)

    # Housekeeping -----------------------------------------------------------

    def usage(self) -> dict[str, int]:
        def total(directory: Path) -> int:
            # os.walk passes over folders that disappear while it runs.
            return total_size(Path(folder, name) for folder, _, names in os.walk(directory) for name in names)

        return {"originals_bytes": total(self.files_dir), "derived_bytes": total(self.derived_dir)}

    def remove_abandoned_uploads(self, older_than_seconds: float, now: float) -> int:
        removed = 0
        for path in self.files_dir.glob(".incoming-*"):
            try:
                abandoned = now - path.stat().st_mtime > older_than_seconds
            except FileNotFoundError:  # The upload finished in the meantime.
                continue
            if abandoned:
                path.unlink(missing_ok=True)
                removed += 1
        return removed
