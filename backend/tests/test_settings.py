"""Preferences, retention, clearing the workspace and system status."""

from datetime import timedelta

import pytest

from app.core.database import utcnow
from app.models import AuditLog, Document, WorkerHeartbeat
from app.services.lifecycle import apply_retention
from app.services.ocr import engine as ocr
from app.services.preferences import load_preferences

S = "/api/v1/settings"


def save(api, **changes):
    return api.put(S, json={**api.get(S).json()["preferences"], **changes})


def test_preferences_are_saved_and_logged(api, session) -> None:
    response = save(api, workspace_name="Ledger room", reviewer_name="Amina", date_format="YYYY-MM-DD")
    assert response.status_code == 200
    assert api.get(S).json()["preferences"]["workspace_name"] == "Ledger room"
    logged = {
        entry.field_name: entry.new_value for entry in session.query(AuditLog).filter_by(action="settings_changed")
    }
    assert logged == {"workspace_name": "Ledger room", "reviewer_name": "Amina", "date_format": "YYYY-MM-DD"}


@pytest.mark.parametrize(
    "changes",
    [
        {"workspace_name": " "},
        {"max_upload_mb": 0},
        {"max_upload_mb": 100000},
        {"max_pages": 100000},
        {"default_currency": "ZZZ"},
        {"ocr_languages": []},
        {"ocr_languages": ["xx"]},
        {"retention_days": 1},
        {"date_format": "YY"},
    ],
)
def test_invalid_preferences_are_refused(api, changes: dict) -> None:
    before = api.get(S).json()
    assert save(api, **changes).status_code == 422
    assert api.get(S).json() == before


def test_local_model_needs_a_model(api) -> None:
    assert save(api, local_model_enabled=True).json()["error"]["code"] == "model_required"


def test_default_type_and_language_apply_to_uploads(api, upload, work, invoice_bytes) -> None:
    save(api, default_document_type="receipt", default_language="fr")
    document_id = upload(invoice_bytes)["id"]
    work()
    result = api.get(f"/api/v1/review/{document_id}").json()
    assert (result["document"]["document_type"], result["classification"]["method"], result["language"]) == (
        "receipt",
        "manual",
        "fr",
    )


def test_date_preference_decides_ambiguous_dates(api, upload, work) -> None:
    from tests import factories

    save(api, date_format="MM/DD/YYYY")
    document_id = upload(factories.us_letter_invoice("03/04/2026"))["id"]
    work()
    fields = {f["name"]: f["value"] for f in api.get(f"/api/v1/review/{document_id}").json()["fields"]}
    assert fields["invoice_date"] == "2026-03-04"


def test_clearing_needs_the_exact_name(api, processed, workspace) -> None:
    processed()
    refused = api.post("/api/v1/workspace/clear", json={"confirmation": "my workspace"})
    assert refused.json()["error"]["code"] == "confirmation_mismatch"
    assert api.get("/api/v1/documents").json()["total"] == 1
    assert api.post("/api/v1/workspace/clear", json={"confirmation": "My workspace"}).json() == {"deleted": 1}
    assert api.get("/api/v1/documents").json()["total"] == 0
    assert list((workspace / "files").iterdir()) == [] and list((workspace / "derived").iterdir()) == []
    assert [e["action"] for e in api.get("/api/v1/dashboard").json()["activity"]] == ["workspace_cleared"]


# --------------------------------------------------------------- retention


def _age(session, document_id: str, days: int) -> None:
    session.get(Document, document_id).reviewed_at = utcnow() - timedelta(days=days)
    session.commit()


def test_retention_removes_originals_but_keeps_data(api, session, processed, workspace) -> None:
    from app.services.ingestion.storage import FileStorage

    document_id = processed()["document"]["id"]
    api.post(f"/api/v1/review/{document_id}/approve", json={})
    save(api, retention_days=30)
    assert apply_retention(session, FileStorage(), load_preferences(session)) == 0, "a recent document is kept"
    _age(session, document_id, 31)
    assert apply_retention(session, FileStorage(), load_preferences(session)) == 1
    assert list((workspace / "files").iterdir()) == []
    result = api.get(f"/api/v1/review/{document_id}").json()
    assert not result["file_available"] and result["document"]["reference"] == "HP-20418"
    assert api.get(f"/api/v1/documents/{document_id}/file").status_code == 404
    assert api.post(f"/api/v1/documents/{document_id}/reprocess").json()["error"]["code"] == "file_missing"
    assert apply_retention(session, FileStorage(), load_preferences(session)) == 0, "it runs once per document"


def test_retention_can_remove_everything_but_never_undecided_documents(api, session, processed, upload, work) -> None:
    from app.services.ingestion.storage import FileStorage
    from tests import factories

    decided = processed()["document"]["id"]
    waiting = upload(factories.french_order())["id"]
    work()
    api.post(f"/api/v1/review/{decided}/reject", json={"comments": "no"})
    save(api, retention_days=30, retention_scope="documents")
    _age(session, decided, 40)
    session.get(Document, waiting).uploaded_at = utcnow() - timedelta(days=400)
    session.commit()
    assert apply_retention(session, FileStorage(), load_preferences(session)) == 1
    assert [d["id"] for d in api.get("/api/v1/documents").json()["items"]] == [waiting]


# ------------------------------------------------------------------ status


def test_status_reports_what_is_really_there(api, session) -> None:
    body = api.get("/api/v1/system/status").json()
    assert body["database"]["status"] == "ok" and body["database"]["detail"] == "Schema version 0001"
    assert body["worker"]["status"] == "unavailable"
    assert body["local_model"]["status"] == "off"
    session.add(WorkerHeartbeat(worker_id="w", last_seen_at=utcnow()))
    session.commit()
    assert api.get("/api/v1/system/status").json()["worker"]["status"] == "ok"
    session.get(WorkerHeartbeat, "w").last_seen_at = utcnow() - timedelta(minutes=5)
    session.commit()
    assert api.get("/api/v1/system/status").json()["worker"]["status"] == "unavailable", (
        "an old heartbeat is not a running worker"
    )


def test_status_without_tesseract(api, monkeypatch) -> None:
    monkeypatch.setattr(ocr, "find_tesseract", lambda: None)
    body = api.get("/api/v1/system/status").json()
    assert body["ocr"]["status"] == "unavailable" and "ocr-setup" in body["ocr"]["detail"]
    assert not any(pack["installed"] for pack in body["languages"])


def test_status_with_a_missing_language_pack(api, monkeypatch) -> None:
    from app.services import system_status

    monkeypatch.setattr(system_status, "check_ocr", lambda: ocr.OcrStatus(True, "5.0", ["eng", "osd"]))
    body = api.get("/api/v1/system/status").json()
    assert body["ocr"]["status"] == "warning" and "French, Arabic" in body["ocr"]["detail"]


def test_enabled_model_without_ollama_is_a_warning(api) -> None:
    save(api, local_model_enabled=True, local_model="gemma3:1b")
    assert api.get("/api/v1/system/status").json()["local_model"]["status"] == "warning"


def test_storage_is_measured_while_files_come_and_go(workspace, monkeypatch) -> None:
    from app.services.ingestion import storage as module

    storage = module.FileStorage()
    (storage.files_dir / ".incoming-a").write_bytes(b"12345")
    (storage.files_dir / ".incoming-b").write_bytes(b"123")
    real_stat = module.Path.stat

    def stat(path, **options):
        if path.name == ".incoming-a":  # Renamed into place between being listed and being measured.
            raise FileNotFoundError(path)
        return real_stat(path, **options)

    monkeypatch.setattr(module.Path, "stat", stat)
    assert storage.usage() == {"originals_bytes": 3, "derived_bytes": 0}
    assert storage.remove_abandoned_uploads(older_than_seconds=-1e12, now=0) == 1
