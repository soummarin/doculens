"""The processing lifecycle: attempts, failures, recovery and exclusivity."""

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.database import get_session_factory, utcnow
from app.models import AuditLog, Document, ProcessingJob
from app.models.enums import DocumentStatus, JobStatus
from app.repositories.jobs import claim_next, recover_interrupted
from app.services.pipeline import Pipeline
from app.workers.runner import Worker


def statuses(session, document_id: str) -> list[str]:
    entries = session.scalars(
        select(AuditLog)
        .where(AuditLog.document_id == document_id, AuditLog.action == "status_changed")
        .order_by(AuditLog.id)
    )
    return [entry.new_value for entry in entries]


def test_every_status_change_is_recorded(session, processed) -> None:
    result = processed()
    assert result["document"]["status"] == "needs_review"
    assert statuses(session, result["document"]["id"]) == ["queued", "processing", "needs_review"]
    attempt = result["attempts"][0]
    assert (attempt["status"], attempt["trigger"], attempt["attempt_number"], attempt["engine"]) == (
        "completed",
        "upload",
        1,
        "rules",
    )
    assert attempt["duration_ms"] >= 0 and attempt["started_at"] and attempt["completed_at"]


def test_upload_does_not_process_inside_the_request(api, upload, invoice_bytes) -> None:
    document = upload(invoice_bytes)
    shown = api.get(f"/api/v1/documents/{document['id']}").json()
    assert shown["status"] == "queued"
    assert shown["job"] == {
        "attempt_number": 1,
        "status": "queued",
        "stage": "waiting",
        "pages_done": 0,
        "pages_total": None,
    }


def test_reprocessing_adds_an_attempt_and_keeps_the_first(api, work, processed) -> None:
    document_id = processed()["document"]["id"]
    response = api.post(f"/api/v1/documents/{document_id}/reprocess", json={"document_type": "receipt"})
    assert response.status_code == 202 and response.json()["status"] == "queued"
    assert api.post(f"/api/v1/documents/{document_id}/reprocess").json()["error"]["code"] == "already_processing"
    assert work() == 1
    result = api.get(f"/api/v1/review/{document_id}").json()
    assert result["document"]["document_type"] == "receipt"
    assert result["classification"]["method"] == "manual"
    assert [(a["attempt_number"], a["trigger"]) for a in result["attempts"]] == [(2, "reprocess"), (1, "upload")]
    api.post(f"/api/v1/documents/{document_id}/reprocess", json={"document_type": "auto"})
    work()
    assert api.get(f"/api/v1/documents/{document_id}").json()["document_type"] == "invoice"


def test_unexpected_error_is_contained_and_not_leaked(api, upload, work, invoice_bytes, monkeypatch) -> None:
    def explode(*_args, **_kwargs):
        raise RuntimeError("secret path /Users/someone/file")

    monkeypatch.setattr("app.services.pipeline.extract_fields", explode)
    document = upload(invoice_bytes)
    assert work() == 1
    result = api.get(f"/api/v1/review/{document['id']}").json()
    assert result["document"]["status"] == "failed"
    assert result["attempts"][0]["error_code"] == "internal_error"
    assert "secret" not in str(result) and "/Users" not in str(result)

    monkeypatch.undo()


def test_failed_document_can_be_tried_again(api, upload, work, invoice_bytes) -> None:
    document = upload(invoice_bytes)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("app.services.pipeline.extract_fields", lambda *_: 1 / 0)
        work()
    api.post(f"/api/v1/documents/{document['id']}/reprocess")
    work()
    result = api.get(f"/api/v1/review/{document['id']}").json()
    assert result["document"]["status"] == "needs_review"
    assert result["document"]["error_message"] is None
    assert [a["status"] for a in result["attempts"]] == ["completed", "failed"]


def test_missing_original_fails_cleanly(api, upload, work, workspace, invoice_bytes) -> None:
    document = upload(invoice_bytes)
    next((workspace / "files").iterdir()).unlink()
    work()
    assert (
        api.get(f"/api/v1/documents/{document['id']}")
        .json()["error_message"]
        .startswith("The original file is no longer stored")
    )


def test_only_one_worker_gets_a_job(upload, invoice_bytes) -> None:
    upload(invoice_bytes)
    sessions = get_session_factory()
    with sessions() as first, sessions() as second:
        assert claim_next(first, "host:1:a") is not None
        assert claim_next(second, "host:2:b") is None


def test_database_refuses_a_second_active_job(session, upload, invoice_bytes) -> None:
    document = upload(invoice_bytes)
    session.add(ProcessingJob(document_id=document["id"], attempt_number=2, status=JobStatus.QUEUED))
    with pytest.raises(IntegrityError):
        session.flush()


def _abandon(upload, content: bytes, name: str = "a.pdf") -> str:
    document = upload(content, name, allow_duplicate="true")
    with get_session_factory()() as session:
        job_id = claim_next(session, "elsewhere:1:dead")
        job = session.get(ProcessingJob, job_id)
        job.heartbeat_at = utcnow() - timedelta(minutes=10)
        session.commit()
    return document["id"]


def test_interrupted_job_restarts_as_a_new_attempt(api, upload, work, invoice_bytes) -> None:
    document_id = _abandon(upload, invoice_bytes)
    assert api.get(f"/api/v1/documents/{document_id}").json()["status"] == "processing"
    Worker().recover()
    assert work() == 1
    result = api.get(f"/api/v1/review/{document_id}").json()
    assert result["document"]["status"] == "needs_review"
    assert [(a["status"], a["trigger"]) for a in result["attempts"]] == [
        ("completed", "recovery"),
        ("interrupted", "upload"),
    ]


def test_document_that_keeps_crashing_the_worker_is_failed(session, upload, invoice_bytes) -> None:
    document_id = _abandon(upload, invoice_bytes)
    for _ in range(3):
        recover_interrupted(session, stale_seconds=45, max_recoveries=2, own_id="me")
        job_id = claim_next(session, "elsewhere:1:dead")
        if job_id:
            session.get(ProcessingJob, job_id).heartbeat_at = utcnow() - timedelta(minutes=10)
            session.commit()
    document = session.get(Document, document_id, populate_existing=True)
    assert document.processing_status == DocumentStatus.FAILED
    assert "3 times" in document.error_message
    assert claim_next(session, "x") is None


def test_running_job_with_a_recent_heartbeat_is_left_alone(session, upload, invoice_bytes) -> None:
    upload(invoice_bytes)
    claim_next(session, "elsewhere:1:busy")
    assert recover_interrupted(session, stale_seconds=45, max_recoveries=2, own_id="me") == []


def test_dead_local_process_is_noticed_without_waiting(session, upload, invoice_bytes) -> None:
    import socket
    import subprocess
    import sys

    finished = subprocess.Popen([sys.executable, "-c", ""])
    finished.wait()
    upload(invoice_bytes)
    claim_next(session, f"{socket.gethostname()}:{finished.pid}:x")
    assert len(recover_interrupted(session, stale_seconds=3600, max_recoveries=2, own_id="me")) == 1


def test_worker_that_lost_its_job_cannot_overwrite_the_result(session, upload, invoice_bytes) -> None:
    document = upload(invoice_bytes)
    job_id = claim_next(session, "elsewhere:1:slow")
    job = session.get(ProcessingJob, job_id)
    job.status = JobStatus.INTERRUPTED
    session.commit()
    assert Pipeline(get_session_factory()).run(job_id, "elsewhere:1:slow") == JobStatus.INTERRUPTED
    assert session.get(Document, document["id"], populate_existing=True).document_type is None


def test_deleting_a_document_mid_way_stops_the_job(api, session, upload, invoice_bytes, monkeypatch, workspace) -> None:
    from app.services import pipeline

    document = upload(invoice_bytes)
    original = pipeline.extract_fields

    def delete_then_extract(*args):
        assert api.delete(f"/api/v1/documents/{document['id']}").status_code == 200
        return original(*args)

    monkeypatch.setattr(pipeline, "extract_fields", delete_then_extract)
    assert Worker().run_once()
    assert api.get("/api/v1/documents").json()["total"] == 0
    assert list((workspace / "files").iterdir()) == [] and list((workspace / "derived").iterdir()) == []


def test_persisted_after_restart(api, processed, workspace) -> None:
    from fastapi.testclient import TestClient

    from app.core import database
    from app.main import create_app

    document_id = processed()["document"]["id"]
    database.get_engine().dispose()
    database.get_engine.cache_clear()
    database.get_session_factory.cache_clear()
    with TestClient(create_app(), base_url="http://localhost") as fresh:
        assert fresh.get(f"/api/v1/review/{document_id}").json()["document"]["reference"] == "HP-20418"
