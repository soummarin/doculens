"""The background worker: takes jobs from the database and runs them one at a time."""

import logging
import signal
import threading
import time
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import delete, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import forget_deleted, get_engine, get_session_factory, utcnow
from app.models import ProcessingJob, WorkerHeartbeat
from app.models.enums import JobStatus
from app.repositories.jobs import claim_next, make_worker_id, recover_interrupted
from app.services.ingestion.storage import FileStorage
from app.services.lifecycle import apply_retention
from app.services.pipeline import Pipeline
from app.services.preferences import load_preferences

logger = logging.getLogger("doculens.worker")
HOUSEKEEPING_SECONDS = 3600


class Worker:
    def __init__(self, sessions: sessionmaker[Session] | None = None, pipeline: Pipeline | None = None) -> None:
        self.settings = get_settings()
        self.sessions = sessions or get_session_factory()
        self.storage = FileStorage()
        self.pipeline = pipeline or Pipeline(self.sessions, self.storage)
        self.id = make_worker_id()
        self._stop = threading.Event()
        self._made_progress: Callable[[], None] = lambda: None

    def on_progress(self, call: Callable[[], None]) -> None:
        """``call`` runs whenever the worker looks for work or gets further with a document."""
        self._made_progress = call
        self.pipeline.on_progress = call

    def stop(self, *_: object) -> None:
        logger.info("worker_stopping")
        self._stop.set()

    def run_forever(self) -> None:
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        self._beat()
        threading.Thread(target=self._heartbeat_loop, name="heartbeat", daemon=True).start()
        logger.info("worker_started", extra={"worker_id": self.id})
        housekeeping_due = recovery_due = 0.0
        try:
            while not self._stop.is_set():
                self._made_progress()
                try:
                    now = time.monotonic()
                    if now >= recovery_due:
                        self.recover()
                        recovery_due = now + self.settings.worker_stale_seconds / 2
                    if now >= housekeeping_due:
                        self.housekeeping()
                        housekeeping_due = now + HOUSEKEEPING_SECONDS
                    if self.run_once():
                        continue
                except Exception as exc:
                    # A locked or briefly unavailable database must not end the worker.
                    logger.exception("worker_loop_error", extra={"error_type": type(exc).__name__})
                    self._stop.wait(2)
                self._stop.wait(self.settings.worker_poll_seconds)
        finally:
            self._sign_off()
            logger.info("worker_stopped")

    def drain(self) -> None:
        """Process everything that is waiting, then finish. Used by one-off commands."""
        self._beat()
        threading.Thread(target=self._heartbeat_loop, name="heartbeat", daemon=True).start()
        try:
            while self.run_once():
                pass
        finally:
            self._stop.set()
            self._sign_off()

    def run_once(self) -> bool:
        """Process one waiting job. Returns False when the queue is empty."""
        with self.sessions() as session:
            job_id = claim_next(session, self.id)
        if job_id is None:
            return False
        self.pipeline.run(job_id, self.id)
        return True

    def recover(self) -> None:
        with self.sessions() as session:
            recovered = recover_interrupted(
                session,
                stale_seconds=self.settings.worker_stale_seconds,
                max_recoveries=self.settings.max_recoveries,
                own_id=self.id,
            )
        if recovered:
            logger.warning("jobs_recovered", extra={"count": len(recovered)})

    def housekeeping(self) -> None:
        self.storage.remove_abandoned_uploads(3600, time.time())
        with self.sessions() as session:
            affected = apply_retention(session, self.storage, load_preferences(session))
        if affected:
            forget_deleted(get_engine())
            logger.info("retention_applied", extra={"count": affected})

    def _sign_off(self) -> None:
        with self.sessions() as session, session.begin():
            session.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.worker_id == self.id))

    def _heartbeat_loop(self) -> None:
        while not self._stop.wait(self.settings.worker_heartbeat_seconds):
            try:
                self._beat()
            except Exception as exc:
                logger.warning("heartbeat_failed", extra={"error_type": type(exc).__name__})

    def _beat(self) -> None:
        now = utcnow()
        with self.sessions() as session, session.begin():
            row = session.get(WorkerHeartbeat, self.id)
            if row is None:
                session.add(WorkerHeartbeat(worker_id=self.id, started_at=now, last_seen_at=now))
            else:
                row.last_seen_at = now
            session.execute(
                update(ProcessingJob)
                .where(ProcessingJob.worker_id == self.id, ProcessingJob.status == JobStatus.PROCESSING)
                .values(heartbeat_at=now)
            )
            session.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.last_seen_at < now - timedelta(days=1)))
