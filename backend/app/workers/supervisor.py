"""Keeps a worker running.

PDF and image libraries are written in C. A damaged file can make them crash or never return, and
no ``except`` in Python catches that. So documents are read in a child process, which is replaced
when it dies or stops making progress. The interrupted document is then tried again and, after a
few attempts, marked as failed.
"""

import logging
import multiprocessing
import signal
import threading
import time
from collections.abc import Callable

from app.core.config import get_settings
from app.core.database import get_engine
from app.core.logging import configure_logging
from app.workers.runner import Worker

logger = logging.getLogger("doculens.worker")
START_ATTEMPTS = 3
PARENT_CHECK_SECONDS = 2


def work(pulse) -> None:
    """The child: one worker, which also stops when the process that watches it is gone."""
    configure_logging(get_settings().log_level)
    worker = Worker()

    def beat() -> None:
        # Unlike the clock on the wall, this one stands still while the computer sleeps.
        pulse.value = time.monotonic()

    worker.on_progress(beat)

    def follow_parent() -> None:
        parent = multiprocessing.parent_process()
        while parent is not None and parent.is_alive():
            time.sleep(PARENT_CHECK_SECONDS)
        worker.stop()

    threading.Thread(target=follow_parent, name="parent", daemon=True).start()
    worker.run_forever()
    get_engine().dispose()


class Supervisor:
    def __init__(self, target: Callable = work, stuck_seconds: float | None = None) -> None:
        self.target = target
        settings = get_settings()
        # One step may take several OCR runs or one answer of the local model. Their own limits come first.
        slowest_step = max(4 * settings.ocr_timeout_seconds, settings.ollama_timeout_seconds) + 60
        self.stuck_seconds = stuck_seconds or max(settings.worker_stuck_seconds, slowest_step)
        self.restarts = 0
        self._stopping = threading.Event()
        self._context = multiprocessing.get_context("spawn")
        self._child = None

    def stop(self, *_: object) -> None:
        self._stopping.set()  # The child is told next. It finishes its document first, then ends.

    def run(self) -> int:
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        failed_starts = 0
        while not self._stopping.is_set():
            pulse = self._context.Value("d", 0.0)
            self._child = self._context.Process(target=self.target, args=(pulse,), name="doculens-worker")
            self._child.start()
            self._watch(pulse)
            if self._stopping.is_set() or self._child.exitcode == 0:
                break
            started = pulse.value > 0
            failed_starts = 0 if started else failed_starts + 1
            logger.error("worker_replaced", extra={"exit_code": self._child.exitcode, "started": started})
            if failed_starts >= START_ATTEMPTS:
                return 1  # The cause is not a document: a missing database, for example.
            self.restarts += 1
            self._stopping.wait(1)
        self._child.join()
        return 0

    def _watch(self, pulse) -> None:
        asked = False
        while self._child.is_alive():
            self._child.join(0.5)
            if self._stopping.is_set() and not asked:
                # Also covers a stop that arrived while this child was being started.
                asked = True
                self._child.terminate()
            silent = time.monotonic() - pulse.value
            if pulse.value and silent > self.stuck_seconds and not self._stopping.is_set():
                logger.error("worker_stuck", extra={"seconds": round(silent)})
                self._child.kill()
                self._child.join()
