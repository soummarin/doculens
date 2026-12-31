"""Queue operations on the ``processing_jobs`` table."""

import os
import socket
from datetime import timedelta
from itertools import takewhile

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.core.errors import ConflictError
from app.models import Document, ProcessingJob
from app.models.enums import ACTIVE_JOB_STATUSES, DocumentStatus, JobStage, JobStatus, JobTrigger
from app.services.audit.log import SYSTEM_ACTOR, set_status


def enqueue(session: Session, document: Document, trigger: JobTrigger, *, actor: str = SYSTEM_ACTOR) -> ProcessingJob:
    """Add the next attempt. A document that is already waiting or running cannot be queued again."""
    active = session.scalar(
        select(ProcessingJob.id).where(
            ProcessingJob.document_id == document.id, ProcessingJob.status.in_(ACTIVE_JOB_STATUSES)
        )
    )
    if active is not None:
        raise ConflictError("This document is already being processed.", code="already_processing")
    last = (
        session.scalar(select(func.max(ProcessingJob.attempt_number)).where(ProcessingJob.document_id == document.id))
        or 0
    )
    job = ProcessingJob(document_id=document.id, attempt_number=last + 1, trigger=trigger, status=JobStatus.QUEUED)
    session.add(job)
    document.error_code = document.error_message = None
    set_status(session, document, DocumentStatus.QUEUED, actor=actor)
    try:
        session.flush()
    except IntegrityError as exc:
        # Two requests raced past the check above; the unique index stopped the second.
        raise ConflictError("This document is already being processed.", code="already_processing") from exc
    return job


def claim_next(session: Session, worker_id: str) -> int | None:
    """Take the oldest waiting job. The guarded update means only one worker can win it."""
    while True:
        job_id = session.scalar(
            select(ProcessingJob.id)
            .where(ProcessingJob.status == JobStatus.QUEUED)
            .order_by(ProcessingJob.created_at, ProcessingJob.id)
            .limit(1)
        )
        if job_id is None:
            return None
        now = utcnow()
        claimed = session.execute(
            update(ProcessingJob)
            .where(ProcessingJob.id == job_id, ProcessingJob.status == JobStatus.QUEUED)
            .values(
                status=JobStatus.PROCESSING,
                stage=JobStage.READING,
                worker_id=worker_id,
                started_at=now,
                heartbeat_at=now,
            )
        )
        if claimed.rowcount == 1:
            job = session.get(ProcessingJob, job_id, populate_existing=True)
            set_status(session, job.document, DocumentStatus.PROCESSING)
            session.commit()
            return job_id
        session.rollback()


def make_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{os.urandom(3).hex()}"


def _process_is_gone(worker_id: str | None) -> bool:
    """On this computer we can check directly instead of waiting for the heartbeat to go stale."""
    try:
        host, pid, _ = (worker_id or "").rsplit(":", 2)
        if host != socket.gethostname():
            return False
        os.kill(int(pid), 0)
        return False
    except ProcessLookupError:
        return True
    except (ValueError, PermissionError):
        return False


def recover_interrupted(session: Session, *, stale_seconds: int, max_recoveries: int, own_id: str) -> list[int]:
    """Replace attempts whose worker died with a fresh, traceable attempt.

    A document that keeps killing the worker is failed after ``max_recoveries``.
    """
    cutoff = utcnow() - timedelta(seconds=stale_seconds)
    recovered = []
    for job in session.scalars(select(ProcessingJob).where(ProcessingJob.status == JobStatus.PROCESSING)).all():
        if job.worker_id == own_id:
            continue
        silent = job.heartbeat_at is None or job.heartbeat_at < cutoff
        if not (silent or _process_is_gone(job.worker_id)):
            continue
        job.status = JobStatus.INTERRUPTED
        job.completed_at = utcnow()
        job.error_code = "interrupted"
        job.error_details = "The worker stopped before this attempt finished."
        session.flush()

        document = job.document
        history = session.scalars(
            select(ProcessingJob.status)
            .where(ProcessingJob.document_id == document.id)
            .order_by(ProcessingJob.attempt_number.desc())
        )
        in_a_row = len(list(takewhile(lambda status: status == JobStatus.INTERRUPTED, history)))
        if in_a_row > max_recoveries:
            document.error_code = "interrupted"
            document.error_message = (
                f"Processing stopped unexpectedly {in_a_row} times. The file may need more memory than is available. "
                "You can try again or upload a smaller version."
            )
            set_status(session, document, DocumentStatus.FAILED)
        else:
            enqueue(session, document, JobTrigger.RECOVERY)
        recovered.append(job.id)
    session.commit()
    return recovered
