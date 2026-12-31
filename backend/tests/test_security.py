"""Protections that matter for an unauthenticated server on someone's own computer."""

import io
import json
import logging
import os
import re
from pathlib import Path

import pytest

from app.core.errors import NotFoundError
from app.core.logging import JsonFormatter
from app.services.ingestion.storage import FileStorage
from tests import factories


def test_other_websites_cannot_post(api, invoice_bytes) -> None:
    files = {"files": ("x.pdf", io.BytesIO(invoice_bytes), "application/pdf")}
    response = api.post("/api/v1/documents", files=files, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403 and response.json()["error"]["code"] == "forbidden_origin"
    assert (
        api.post(
            "/api/v1/workspace/clear", json={"confirmation": "My workspace"}, headers={"Origin": "null"}
        ).status_code
        == 403
    )
    assert api.get("/api/v1/documents").json()["total"] == 0


def test_own_interface_can_post(api) -> None:
    for origin in ("http://localhost:5173", "http://127.0.0.1:8000"):
        assert api.post("/api/v1/documents/samples", headers={"Origin": origin}).status_code == 200


def test_cors_answers_only_the_configured_origins(api) -> None:
    allowed = api.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    other = api.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in other.headers


def test_unknown_host_names_are_refused(api) -> None:
    assert api.get("/api/v1/documents", headers={"Host": "rebound.example"}).status_code == 400


@pytest.mark.parametrize(
    "name", ["../../etc/passwd", "a.pdf", "/etc/passwd", "0" * 32 + ".exe", "0" * 32 + ".pdf/../x"]
)
def test_storage_refuses_names_it_did_not_generate(workspace: Path, name: str) -> None:
    with pytest.raises(NotFoundError):
        FileStorage().path(name)
    with pytest.raises(NotFoundError):
        FileStorage().derived(name)


@pytest.mark.parametrize("path", ["/api/v1/documents/..%2F..%2Fetc%2Fpasswd/file", "/api/v1/documents/%2e%2e/file"])
def test_traversal_in_urls_goes_nowhere(api, path: str) -> None:
    assert api.get(path).status_code == 404


def test_responses_never_contain_internal_names_or_paths(api, processed, workspace: Path) -> None:
    document_id = processed()["document"]["id"]
    stored = next((workspace / "files").iterdir()).name
    for url in (
        f"/api/v1/documents/{document_id}",
        f"/api/v1/review/{document_id}",
        "/api/v1/documents",
        "/api/v1/system/status",
        "/api/v1/dashboard",
        f"/api/v1/documents/{document_id}/history",
    ):
        text = api.get(url).text
        assert stored not in text and str(workspace) not in text and "/Users/" not in text, url


def test_validation_errors_do_not_echo_values(api) -> None:
    response = api.put("/api/v1/settings", json={"workspace_name": "ok", "max_pages": "confidential words"})
    assert response.status_code == 422 and "confidential words" not in response.text


def test_logs_leave_out_content_names_and_searches(api, work, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="doculens")
    api.post(
        "/api/v1/documents",
        files={"files": ("private-name.pdf", io.BytesIO(factories.canadian_invoice()), "application/pdf")},
    )
    work()
    api.get("/api/v1/documents", params={"q": "secretsearch"})
    lines = "\n".join(JsonFormatter().format(record) for record in caplog.records)
    assert "job_completed" in lines
    assert not re.search(r"private-name|secretsearch|Pinegrove|829\.92", lines)
    assert all(json.loads(line) for line in lines.splitlines())


def test_unknown_endpoint_uses_the_error_format(api) -> None:
    assert api.get("/api/v1/nope").json()["error"]["code"] == "not_found"


def test_health(api) -> None:
    assert api.get("/api/v1/health").json()["status"] == "ok"
    assert api.get("/api/v1/health/ready").json() == {"status": "ok", "database": True}


def test_the_api_reference_is_served_from_this_computer(api) -> None:
    page = api.get("/api/docs")
    assert page.status_code == 200
    assert "http" not in page.text, "no script, style or picture may come from another server"
    for name in ("swagger-ui.css", "swagger-ui-bundle.js", "start.js"):
        assert api.get(f"/api/docs/{name}").status_code == 200
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert api.get("/api/docs/../../main.py").status_code == 404


def test_vulnerable_pillow_module_is_not_used() -> None:
    """CVE-2026-137940 crashes ImageMath in Pillow 13.0.0. No fixed version exists yet, and DocuLens does not need it."""
    source = Path(__file__).resolve().parents[1] / "app"
    assert not [path.name for path in source.rglob("*.py") if "ImageMath" in path.read_text(encoding="utf-8")]


def test_every_answer_carries_the_security_headers(api, upload, invoice_bytes) -> None:
    document = upload(invoice_bytes)
    for path in ("/api/v1/health", f"/api/v1/documents/{document['id']}/pages/1/image", "/api/nothing"):
        headers = api.get(path).headers
        assert headers["x-content-type-options"] == "nosniff" and headers["x-frame-options"] == "DENY"
        assert headers["cross-origin-resource-policy"] == "same-origin" and headers["referrer-policy"] == "no-referrer"
        assert "object-src 'none'" in headers["content-security-policy"]


@pytest.mark.skipif(bool(os.environ.get("DOCULENS_TEST_POSTGRES")), reason="PostgreSQL manages its own files.")
def test_deleted_text_is_gone_from_every_file(api, processed, workspace: Path, invoice_bytes) -> None:
    """The journal of SQLite kept the text of deleted documents, even after DocuLens was stopped."""

    def files_with(text: str) -> list[str]:
        return [path.name for path in workspace.rglob("*") if path.is_file() and text.encode() in path.read_bytes()]

    document = processed(invoice_bytes)["document"]
    vendor = next(
        f["value"] for f in api.get(f"/api/v1/review/{document['id']}").json()["fields"] if f["name"] == "vendor_name"
    )
    assert files_with(vendor)
    assert api.delete(f"/api/v1/documents/{document['id']}").status_code == 200
    assert files_with(vendor) == []


def test_a_body_without_a_stated_length_is_refused(api) -> None:
    """Otherwise the size limit could only be applied after everything had been written to disk."""
    refused = api.post(
        "/api/v1/documents", content=iter([b"x" * 1000]), headers={"Content-Type": "multipart/form-data; boundary=x"}
    )
    assert refused.status_code == 411 and refused.json()["error"]["code"] == "length_required"
