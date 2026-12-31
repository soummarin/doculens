"""Corrections, decisions and the audit trail."""

import pytest

from tests.conftest import SAMPLES

R = "/api/v1/review"


def field(workspace: dict, name: str) -> dict:
    return next(item for item in workspace["fields"] if item["name"] == name)


def change(api, document_id: str, **values):
    return api.patch(
        f"{R}/{document_id}/fields", json={"changes": [{"name": k, "value": v} for k, v in values.items()]}
    )


@pytest.fixture
def named(api) -> None:
    preferences = api.get("/api/v1/settings").json()["preferences"]
    api.put("/api/v1/settings", json={**preferences, "reviewer_name": "Amina"})


def test_workspace_describes_every_field(processed) -> None:
    result = processed()
    assert len(result["fields"]) == 17
    total = field(result, "total_amount")
    assert (total["label"], total["type"], total["required"], total["value"], total["page"]) == (
        "Total",
        "amount",
        True,
        1571.36,
        1,
    )
    assert total["boxes"] and total["evidence_text"] and total["confidence_factors"]
    assert result["can_edit"] and result["file_available"]
    assert result["decision"]["status"] == "pending"


def test_correction_is_saved_and_the_old_value_is_kept(api, named, processed) -> None:
    document_id = processed()["document"]["id"]
    response = change(api, document_id, vendor_name="Halden and Pryce", total_amount="1,600.00")
    assert response.status_code == 200
    vendor = field(response.json(), "vendor_name")
    assert (vendor["value"], vendor["original_value"]) == ("Halden and Pryce", "Halden & Pryce Stationers LLC")
    assert vendor["is_corrected"] and vendor["corrected_by"] == "Amina" and vendor["corrected_at"]
    assert response.json()["decision"]["status"] == "in_progress"
    assert "total_mismatch" in {issue["code"] for issue in response.json()["issues"]}, (
        "rules run again on the new values"
    )

    entries = [
        e for e in api.get(f"/api/v1/documents/{document_id}/history").json() if e["action"] == "field_corrected"
    ]
    assert {(e["field_label"], e["previous_value"], e["new_value"], e["performed_by"]) for e in entries} == {
        ("Vendor", "Halden & Pryce Stationers LLC", "Halden and Pryce", "Amina"),
        ("Total", 1571.36, 1600, "Amina"),
    }
    listed = api.get("/api/v1/documents").json()["items"][0]
    assert (listed["party"], listed["amount"], listed["warning_count"]) == ("Halden and Pryce", 1600, 1)
    assert api.get(f"{R}/{document_id}").json()["fields"] == response.json()["fields"], "still there on reload"


def test_unchanged_values_are_not_logged(api, processed) -> None:
    document_id = processed()["document"]["id"]
    change(api, document_id, total_amount=1571.36)
    assert "field_corrected" not in {e["action"] for e in api.get(f"/api/v1/documents/{document_id}/history").json()}


def test_restoring_the_extracted_value_clears_the_correction(api, processed) -> None:
    document_id = processed()["document"]["id"]
    change(api, document_id, invoice_number="X-1")
    restored = field(change(api, document_id, invoice_number="HP-20418").json(), "invoice_number")
    assert not restored["is_corrected"] and restored["corrected_by"] is None


def test_invalid_corrections_are_refused_together(api, processed) -> None:
    document_id = processed()["document"]["id"]
    response = change(api, document_id, invoice_number="NEW", invoice_date="2026-02-30", nonsense="x")
    assert response.status_code == 422
    assert set(response.json()["error"]["details"]) == {"invoice_date", "nonsense"}
    assert field(api.get(f"{R}/{document_id}").json(), "invoice_number")["value"] == "HP-20418"


def test_line_items_can_be_edited(api, processed) -> None:
    document_id = processed()["document"]["id"]
    rows = field(api.get(f"{R}/{document_id}").json(), "line_items")["value"]
    rows[0]["quantity"] = "25"
    result = change(api, document_id, line_items=rows[:2]).json()
    assert len(field(result, "line_items")["value"]) == 2
    assert {"item_mismatch", "items_sum_mismatch"} <= {issue["code"] for issue in result["issues"]}
    entry = next(
        e for e in api.get(f"/api/v1/documents/{document_id}/history").json() if e["action"] == "field_corrected"
    )
    assert (entry["previous_value"], entry["new_value"]) == ("4 rows", "2 rows")


def test_approve_and_reopen(api, named, processed) -> None:
    document_id = processed()["document"]["id"]
    approved = api.post(f"{R}/{document_id}/approve", json={"comments": "Matches the order"}).json()
    assert approved["document"]["status"] == "approved" and approved["document"]["approved_at"]
    assert approved["decision"] | {"updated_at": None} == {
        "status": "approved",
        "reviewer": "Amina",
        "comments": "Matches the order",
        "updated_at": None,
    }
    assert not approved["can_edit"]

    refused = change(api, document_id, invoice_number="Z")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "already_decided"
    assert api.post(f"{R}/{document_id}/approve", json={}).status_code == 409

    reopened = api.post(f"{R}/{document_id}/reopen").json()
    assert reopened["document"]["status"] == "needs_review" and reopened["document"]["approved_at"] is None
    assert change(api, document_id, invoice_number="Z").status_code == 200
    actions = [e["action"] for e in api.get(f"/api/v1/documents/{document_id}/history").json()]
    assert actions.count("approved") == 1 and actions.count("reopened") == 1


def test_missing_required_fields_need_acknowledgement(api, processed) -> None:
    document_id = processed()["document"]["id"]
    change(api, document_id, invoice_number=None)
    refused = api.post(f"{R}/{document_id}/approve", json={})
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "unresolved_issues"
    assert refused.json()["error"]["details"][0]["field"] == "invoice_number"
    accepted = api.post(f"{R}/{document_id}/approve", json={"acknowledge_issues": True}).json()
    assert accepted["document"]["status"] == "approved"
    assert "Invoice number is missing" in accepted["decision"]["comments"]


def test_warnings_never_block_approval(api, processed) -> None:
    result = processed((SAMPLES / "invoice-tessellate-7731.pdf").read_bytes())
    assert [issue["code"] for issue in result["issues"]] == ["total_mismatch"]
    assert api.post(f"{R}/{result['document']['id']}/approve", json={}).status_code == 200


def test_reject_needs_a_reason(api, processed) -> None:
    document_id = processed()["document"]["id"]
    assert api.post(f"{R}/{document_id}/reject", json={"comments": ""}).status_code == 422
    result = api.post(f"{R}/{document_id}/reject", json={"comments": "Wrong supplier"}).json()
    assert result["document"]["status"] == "rejected" and result["decision"]["comments"] == "Wrong supplier"


def test_document_that_is_not_processed_cannot_be_reviewed(api, upload, invoice_bytes) -> None:
    document_id = upload(invoice_bytes)["id"]
    assert api.post(f"{R}/{document_id}/approve", json={}).json()["error"]["code"] == "not_reviewable"
    assert not api.get(f"{R}/{document_id}").json()["can_edit"]


def test_reprocessing_supersedes_the_open_review(api, work, processed) -> None:
    document_id = processed()["document"]["id"]
    change(api, document_id, invoice_number="EDITED")
    api.post(f"/api/v1/documents/{document_id}/reprocess")
    work()
    result = api.get(f"{R}/{document_id}").json()
    assert result["decision"]["status"] == "pending"
    assert field(result, "invoice_number")["value"] == "HP-20418"
    history = api.get(f"/api/v1/documents/{document_id}/history").json()
    assert any(e["new_value"] == "EDITED" for e in history), "the earlier correction stays in the history"


def test_queue_moves_to_the_next_oldest_and_wraps(api, upload, work, invoice_bytes) -> None:
    ids = [upload(invoice_bytes, f"{n}.pdf", allow_duplicate="true")["id"] for n in range(3)]
    work()
    assert api.get(f"{R}/{ids[0]}/next").json() == {"waiting": 2, "next_id": ids[1]}
    assert api.get(f"{R}/{ids[2]}/next").json()["next_id"] == ids[0]
    for document_id in ids[1:]:
        api.post(f"{R}/{document_id}/approve", json={})
    assert api.get(f"{R}/{ids[0]}/next").json() == {"waiting": 0, "next_id": None}


def test_unknown_document(api) -> None:
    response = api.get(f"{R}/{'0' * 32}")
    assert response.status_code == 404 and response.json()["error"]["code"] == "not_found"
