"""Dashboard and analytics figures are checked against rows written directly to the database."""

import itertools
from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.database import get_session_factory
from app.models import Document, ExtractedField, ExtractionResult, ProcessingJob, Review
from app.services.reporting import _buckets


def test_empty_workspace_reports_zero_not_sample_numbers(api) -> None:
    body = api.get("/api/v1/dashboard").json()
    assert set(body["totals"].values()) == {0}
    assert (body["recent"], body["activity"], body["types"], body["oldest_waiting"]) == ([], [], [], None)
    assert len(body["trend"]) == 14 and all(day["processed"] == day["failed"] == 0 for day in body["trend"])
    figures = api.get("/api/v1/analytics").json()
    assert (
        figures["failure_rate"] is None and figures["approval_rate"] is None and figures["average_duration_ms"] is None
    )


def test_dashboard_counts_real_documents(api, processed, upload, work) -> None:
    approved = processed()["document"]["id"]
    api.post(f"/api/v1/review/{approved}/approve", json={})
    upload(b"%PDF-1.4\n" + _blank_pdf()[9:], "blank.pdf")
    body = api.get("/api/v1/dashboard").json()
    assert body["totals"] == {
        "documents": 2,
        "processed": 1,
        "in_progress": 1,
        "needs_review": 0,
        "approved": 1,
        "rejected": 0,
        "failed": 0,
    }
    assert body["types"] == [{"type": "invoice", "label": "Invoices", "count": 1}]
    assert [e["action"] for e in body["activity"]] == ["uploaded", "approved", "processed", "uploaded"]
    assert body["trend"][-1]["processed"] == 1


def _blank_pdf() -> bytes:
    import pymupdf

    document = pymupdf.open()
    document.new_page()
    return document.tobytes()


@pytest.fixture
def history(workspace) -> None:
    """Four documents over two months: three completed attempts, one failure, two decisions."""
    rows = [
        ("invoice", "approved", datetime(2026, 3, 2, 9, tzinfo=UTC), "completed", 1000),
        ("invoice", "rejected", datetime(2026, 3, 2, 23, 30, tzinfo=UTC), "completed", 3000),
        ("contract", "needs_review", datetime(2026, 3, 20, 12, tzinfo=UTC), "completed", 8000),
        (None, "failed", datetime(2026, 4, 10, 12, tzinfo=UTC), "failed", 500),
    ]
    with get_session_factory()() as session:
        for index, (kind, status, moment, job_status, duration) in enumerate(rows):
            document = Document(
                id=f"{index:032x}",
                original_filename=f"{index}.pdf",
                stored_filename=f"{index:032x}.pdf",
                mime_type="application/pdf",
                file_size=1,
                sha256=f"{index}",
                document_type=kind,
                processing_status=status,
                uploaded_at=moment,
                processed_at=moment,
            )
            session.add(document)
            session.flush()
            session.add(
                ProcessingJob(
                    document_id=document.id,
                    attempt_number=1,
                    status=job_status,
                    completed_at=moment,
                    duration_ms=duration,
                    engine="rules 1.0, tesseract 5.5.6" if duration == 8000 else "rules 1.0",
                )
            )
            if status in {"approved", "rejected"}:
                session.add(Review(document_id=document.id, review_status=status, updated_at=moment))
            if kind == "invoice":
                result = ExtractionResult(
                    document_id=document.id,
                    schema_version="1.0",
                    document_type=kind,
                    extraction_engine="rules",
                    raw_extracted_text="",
                    structured_data={},
                    created_at=moment,
                )
                result.fields = [
                    ExtractedField(field_name="vendor_name", is_corrected=True),
                    ExtractedField(field_name="total_amount", is_corrected=index == 0),
                ]
                session.add(result)
        session.commit()


def test_figures_for_a_range(api, history) -> None:
    body = api.get("/api/v1/analytics", params={"from_date": "2026-03-01", "to_date": "2026-03-31"}).json()
    assert (body["documents_uploaded"], body["processed"], body["failed"], body["failure_rate"]) == (3, 3, 0, 0)
    assert (body["average_duration_ms"], body["median_duration_ms"]) == (4000, 3000)
    assert (body["decisions"], body["approved"], body["approval_rate"]) == (2, 1, 0.5)
    assert body["backlog"] == 1 and body["oldest_waiting_since"].startswith("2026-03-20")
    assert {(t["type"], t["count"]) for t in body["types"]} == {("invoice", 2), ("contract", 1)}
    assert [(c["field_label"], c["corrections"], c["extracted"]) for c in body["corrections"]] == [
        ("Vendor", 2, 2),
        ("Total", 1, 2),
    ]
    assert body["bucket"] == "day" and {d["start"]: d["processed"] for d in body["series"] if d["processed"]} == {
        "2026-03-02": 2,
        "2026-03-20": 1,
    }


def test_scans_are_timed_apart_from_digital_documents(api, history) -> None:
    body = api.get("/api/v1/analytics", params={"from_date": "2026-03-01", "to_date": "2026-04-30"}).json()
    assert body["timings"] == [
        {"kind": "digital", "runs": 2, "median_ms": 2000, "average_ms": 2000, "slowest_ms": 3000},
        {"kind": "scanned", "runs": 1, "median_ms": 8000, "average_ms": 8000, "slowest_ms": 8000},
    ]


def test_reading_a_document_again_is_a_run_not_another_document(api, processed, work) -> None:
    document_id = processed()["document"]["id"]
    assert api.post(f"/api/v1/documents/{document_id}/reprocess", json={}).status_code == 202
    work()
    body = api.get("/api/v1/analytics").json()
    assert (body["processed"], body["documents_processed"]) == (2, 1)


def test_failures_and_weekly_buckets(api, history) -> None:
    body = api.get("/api/v1/analytics", params={"from_date": "2026-03-01", "to_date": "2026-04-30"}).json()
    assert body["failure_rate"] == 0.25 and body["bucket"] == "week"
    assert (
        sum(week["processed"] for week in body["series"]) == 3 and sum(week["failed"] for week in body["series"]) == 1
    )


def test_days_follow_the_readers_time_zone(api, history) -> None:
    params = {"from_date": "2026-03-01", "to_date": "2026-03-05"}
    utc = api.get("/api/v1/analytics", params=params).json()["series"]
    tunis = api.get("/api/v1/analytics", params={**params, "tz": "Africa/Tunis"}).json()["series"]
    assert [d["processed"] for d in utc] == [0, 2, 0, 0, 0]
    assert [d["processed"] for d in tunis] == [0, 1, 1, 0, 0]


@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({"from_date": "2026-05-01", "to_date": "2026-04-01"}, "invalid_range"),
        ({"tz": "Mars/Base"}, "invalid_time_zone"),
        ({"from_date": "2000-01-01"}, "invalid_range"),
    ],
)
def test_bad_ranges(api, params: dict, code: str) -> None:
    assert api.get("/api/v1/analytics", params=params).json()["error"]["code"] == code


@pytest.mark.parametrize("days", [1, 31, 32, 190, 191, 800])
def test_buckets_cover_the_range_exactly_once(days: int) -> None:
    first = date(2026, 1, 15)
    last = first + timedelta(days=days - 1)
    _, buckets = _buckets(first, last)
    assert buckets[0][0] == first and buckets[-1][1] == last
    for (_, end), (start, _) in itertools.pairwise(buckets):
        assert start == end + timedelta(days=1)
