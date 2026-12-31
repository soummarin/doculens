"""Crashes, hangs, full disks and simultaneous requests."""

import errno
import io
import os
import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from PIL import Image

from app.core.database import get_session_factory
from app.models import Document, ProcessingJob
from app.services.ocr.engine import image_frame_count, read_image_frame
from app.workers import supervisor
from app.workers.supervisor import Supervisor

# The functions below run in a child process, as the worker does.


def _work_on_fragile_library(pulse) -> None:
    """The real worker, with a PDF library that dies on one file and never returns from another."""
    from app.services.pdf_extraction import reader

    read = reader.read_native_page

    def fragile(path: Path, index: int):
        content = path.read_bytes()
        if b"%crash" in content:
            os.kill(os.getpid(), signal.SIGSEGV)
        if b"%hang" in content:
            signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT})
            time.sleep(3600)
        return read(path, index)

    reader.read_native_page = fragile
    supervisor.work(pulse)


def _never_starts(_pulse) -> None:
    raise SystemExit(3)


def _statuses() -> dict[str, str]:
    with get_session_factory()() as session:
        return {item.original_filename: str(item.processing_status) for item in session.query(Document)}


def _all_read() -> bool:
    return not {"queued", "processing"} & set(_statuses().values())


def _run_until(watcher: Supervisor, done, seconds: float = 60) -> int:
    def look() -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and not done():
            time.sleep(0.1)
        watcher.stop()

    before = {name: signal.getsignal(name) for name in (signal.SIGTERM, signal.SIGINT)}
    helper = threading.Thread(target=look)
    helper.start()
    try:
        return watcher.run()
    finally:
        helper.join()
        for name, handler in before.items():
            signal.signal(name, handler)


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCULENS_WORKER_POLL_SECONDS", "0.1")
    monkeypatch.setenv("DOCULENS_MAX_RECOVERIES", "1")


def test_a_file_that_kills_the_worker_does_not_hold_up_the_others(workspace, quick, upload, invoice_bytes) -> None:
    upload(invoice_bytes + b"\n%crash", "crash.pdf")
    upload(invoice_bytes, "fine.pdf")
    watcher = Supervisor(_work_on_fragile_library)
    assert _run_until(watcher, _all_read) == 0
    assert _statuses() == {"crash.pdf": "failed", "fine.pdf": "needs_review"}
    assert watcher.restarts == 2
    with get_session_factory()() as session:
        document = session.query(Document).filter_by(original_filename="crash.pdf").one()
        assert "stopped unexpectedly 2 times" in document.error_message
        attempts = session.query(ProcessingJob).filter_by(document_id=document.id).all()
        assert [job.status for job in attempts] == ["interrupted", "interrupted"]


def test_a_file_that_never_ends_is_given_up(workspace, quick, upload, invoice_bytes) -> None:
    upload(invoice_bytes + b"\n%hang", "hang.pdf")
    upload(invoice_bytes, "fine.pdf")
    watcher = Supervisor(_work_on_fragile_library, stuck_seconds=2)
    assert _run_until(watcher, _all_read) == 0
    assert _statuses() == {"hang.pdf": "failed", "fine.pdf": "needs_review"}


def test_a_worker_that_cannot_start_is_reported(workspace, monkeypatch) -> None:
    monkeypatch.setattr(supervisor, "START_ATTEMPTS", 2)
    before = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
    try:
        assert Supervisor(_never_starts).run() == 1
    finally:
        signal.signal(signal.SIGTERM, before[0])
        signal.signal(signal.SIGINT, before[1])


def test_the_same_file_sent_twice_at_once_is_kept_once(api, invoice_bytes, workspace) -> None:
    def send(_: int) -> int:
        files = {"files": ("invoice.pdf", io.BytesIO(invoice_bytes), "application/pdf")}
        return len(api.post("/api/v1/documents", files=files).json()["accepted"])

    with ThreadPoolExecutor(6) as pool:
        assert sum(pool.map(send, range(6))) == 1
    assert api.get("/api/v1/documents").json()["total"] == 1
    assert len(list((workspace / "files").iterdir())) == 1


def test_a_full_disk_is_explained_and_leaves_nothing_behind(api, invoice_bytes, workspace, monkeypatch) -> None:
    from app.services.ingestion import storage

    def full(*_: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(storage.os, "chmod", full)
    files = {"files": ("invoice.pdf", io.BytesIO(invoice_bytes), "application/pdf")}
    rejected = api.post("/api/v1/documents", files=files).json()["rejected"]
    assert rejected[0]["code"] == "disk_full" and "free space" in rejected[0]["message"]
    assert list((workspace / "files").iterdir()) == []


def _tiff(sizes: list[tuple[int, int]]) -> bytes:
    pages = [Image.new("1", size, 1) for size in sizes]
    buffer = io.BytesIO()
    pages[0].save(buffer, "TIFF", save_all=True, append_images=pages[1:], compression="group4")
    return buffer.getvalue()


def test_every_page_of_a_tiff_is_measured(api, monkeypatch) -> None:
    """Only the first three used to be, so a huge fourth page got in."""
    content = _tiff([(200, 200)] * 4 + [(12_000, 12_000)])
    files = {"files": ("fax.tiff", io.BytesIO(content), "image/tiff")}
    assert api.post("/api/v1/documents", files=files).json()["rejected"][0]["code"] == "image_too_large"


def test_pages_of_a_tiff_are_loaded_one_at_a_time(tmp_path: Path) -> None:
    path = tmp_path / "fax.tiff"
    path.write_bytes(_tiff([(100 + n, 200) for n in range(12)]))
    assert image_frame_count(path) == 12
    assert [read_image_frame(path, n).width for n in (0, 5, 11)] == [100, 105, 111]
