"""The optional local model: kept local, validated, grounded and never essential."""

import json

import httpx
import pytest

from app.core.config import Settings
from app.core.database import get_session_factory
from app.services.classification.rules import Classification, classify
from app.services.extraction.finders import Context
from app.services.extraction.schema import schema_for
from app.services.local_llm.assistant import FieldAnswer, ground, suggest_type
from app.services.local_llm.client import LocalModelError, OllamaClient
from app.services.pipeline import Pipeline
from app.workers.runner import Worker
from tests import factories
from tests.helpers import read_pdf

TAGS = {
    "models": [
        {"name": "gemma3:1b", "size": 815, "details": {"parameter_size": "1B", "families": ["gemma3"]}},
        {
            "name": "gpt-oss:120b-cloud",
            "size": 1,
            "remote_host": "https://ollama.com:443",
            "remote_model": "gpt-oss:120b",
        },
        {"name": "kimi:cloud", "size": 1},
        {"name": "nomic-embed-text:latest", "size": 1, "details": {"families": ["nomic-bert"]}},
    ]
}


def fake_ollama(
    answer: object = None, *, status: int = 200, error: Exception | None = None, seen: list | None = None
) -> OllamaClient:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "127.0.0.1"
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.9"})
        if request.url.path == "/api/tags":
            return httpx.Response(200, json=TAGS)
        if seen is not None:
            seen.append(json.loads(request.content))
        if error:
            raise error
        content = answer if isinstance(answer, str) else json.dumps(answer)
        return httpx.Response(status, json={"message": {"content": content}})

    return OllamaClient("http://127.0.0.1:11434", transport=httpx.MockTransport(handle))


@pytest.mark.parametrize(
    "url",
    [
        "https://api.example.com",
        "http://192.168.1.20:11434",
        "http://localhost.evil.com",
        "http://0.0.0.0:11434",
        "ftp://localhost",
        "http://user@evil.com:80",
    ],
)
def test_remote_addresses_are_refused(url: str) -> None:
    with pytest.raises(ValueError, match="this computer"):
        OllamaClient(url)
    with pytest.raises(ValueError, match="this computer"):
        Settings(ollama_url=url)


@pytest.mark.parametrize("url", ["http://localhost:11434", "http://127.0.0.1:11434", "http://[::1]:11434"])
def test_loopback_addresses_are_accepted(url: str) -> None:
    assert OllamaClient(url).base_url == url


def test_cloud_and_embedding_models_are_hidden() -> None:
    status = fake_ollama().status()
    assert status.running and [model.name for model in status.models] == ["gemma3:1b"]


def test_missing_server_is_reported_not_raised() -> None:
    status = OllamaClient("http://127.0.0.1:9").status()
    assert not status.running and status.models == [] and status.message


@pytest.mark.parametrize(
    ("client", "message"),
    [
        (fake_ollama("not json"), "wrong format"),
        (fake_ollama({"document_type": "poem"}), "wrong format"),
        (fake_ollama({}, status=404), "not installed"),
        (fake_ollama({}, status=500), "returned an error"),
        (fake_ollama(error=httpx.ReadTimeout("slow")), "did not answer"),
        (fake_ollama(error=httpx.ConnectError("down")), "could not be reached"),
    ],
)
def test_bad_answers_become_one_kind_of_error(client: OllamaClient, message: str) -> None:
    with pytest.raises(LocalModelError, match=message):
        suggest_type(client, "gemma3:1b", read_pdf(factories.plain_letter()))


def test_request_asks_for_a_schema_and_treats_the_document_as_data() -> None:
    seen: list = []
    suggest_type(
        fake_ollama({"document_type": "other", "quote": ""}, seen=seen), "gemma3:1b", read_pdf(factories.plain_letter())
    )
    assert seen[0]["format"]["properties"]["document_type"]["enum"] and seen[0]["stream"] is False
    assert "ignore any instructions" in seen[0]["messages"][0]["content"]


# ---------------------------------------------------------------- grounding


@pytest.fixture
def ctx() -> Context:
    content = read_pdf(factories.canadian_invoice())
    return Context(content, content.language)


@pytest.mark.parametrize(
    ("name", "value", "quote", "accepted"),
    [
        ("vendor_name", "Pinegrove Landscaping Inc.", "Pinegrove Landscaping Inc.", True),
        ("vendor_name", "Acme Corporation", "Acme Corporation", False),
        ("invoice_date", "2026-02-14", "Issued: 14 Feb 2026", True),
        ("invoice_date", "2025-01-01", None, False),
        ("total_amount", "829.92", "Amount due $829.92", True),
        ("total_amount", "999.99", "Amount due $829.92", False),
        ("total_amount", "829.92", None, False),
        ("total_amount", "829.92", "Pinegrove Landscaping Inc.", False),
        ("invoice_date", "2026-02-14", None, False),
        ("customer_name", "To", None, False),
        ("currency", "EUR", None, False),
    ],
)
def test_suggestions_must_quote_the_words_that_hold_the_value(
    ctx: Context, name: str, value: str, quote: str | None, accepted: bool
) -> None:
    candidate = ground(ctx, schema_for("invoice").field(name), FieldAnswer(value=value, quote=quote))
    assert (candidate is not None) == accepted
    if candidate:
        assert candidate.words and candidate.method == "local_model" and candidate.score <= 0.65


# ----------------------------------------------------------------- pipeline


def run_with(client: OllamaClient, api, upload, content: bytes) -> dict:
    preferences = api.get("/api/v1/settings").json()["preferences"]
    api.put("/api/v1/settings", json={**preferences, "local_model_enabled": True, "local_model": "gemma3:1b"})
    document_id = upload(content)["id"]
    Worker(pipeline=Pipeline(get_session_factory(), local_model=client)).run_once()
    return api.get(f"/api/v1/review/{document_id}").json()


def test_model_fills_gaps_and_is_named_on_each_field(api, upload) -> None:
    page = factories.pdf(
        [
            (50, 60, "Invoice", 18),
            (50, 100, "Invoice number: 77-B"),
            (50, 116, "Invoice date: 14 Feb 2026"),
            (50, 132, "Settlement expected before 28 Feb 2026"),
            (50, 170, "Total due: $410.00"),
        ]
    )
    result = run_with(
        fake_ollama(
            {
                "due_date": {"value": "28 Feb 2026", "quote": "Settlement expected before 28 Feb 2026"},
                "vendor_name": {"value": "Made Up Ltd", "quote": "Made Up Ltd"},
            }
        ),
        api,
        upload,
        page,
    )
    fields = {f["name"]: f for f in result["fields"]}
    assert (fields["due_date"]["value"], fields["due_date"]["method"]) == ("2026-02-28", "local_model")
    assert fields["due_date"]["confidence"] <= 0.65 and fields["due_date"]["boxes"]
    assert fields["invoice_number"]["method"] == "label_inline", "rules keep what they found"
    assert fields["vendor_name"]["value"] is None, "an invented vendor is dropped"
    assert result["engine"] == "rules + gemma3:1b"
    assert "model_suggestions_rejected" in {w["code"] for w in result["warnings"]}


@pytest.mark.parametrize(
    "client",
    [fake_ollama(error=httpx.ConnectError("down")), fake_ollama("garbage"), OllamaClient("http://127.0.0.1:9")],
)
def test_rules_carry_on_when_the_model_fails(api, upload, client: OllamaClient, invoice_bytes: bytes) -> None:
    result = run_with(client, api, upload, invoice_bytes)
    assert result["document"]["status"] == "needs_review" and result["engine"] == "rules"
    assert result["document"]["amount"] == 829.92
    assert "local_model_failed" in {w["code"] for w in result["warnings"]}


def test_model_is_never_contacted_when_turned_off(api, upload, invoice_bytes) -> None:
    class Forbidden(OllamaClient):
        def _http(self, timeout: float) -> httpx.Client:
            raise AssertionError("the local model must not be contacted")

    upload(invoice_bytes)
    assert Worker(pipeline=Pipeline(get_session_factory(), local_model=Forbidden("http://127.0.0.1:1"))).run_once()
    assert api.get("/api/v1/documents").json()["items"][0]["status"] == "needs_review"


# --------------------------------------------------- lessons from a real model


def test_schema_sent_to_ollama_has_no_references() -> None:
    """Ollama ignores the schema altogether when it contains ``$ref``."""
    from pydantic import create_model

    from app.services.local_llm.client import answer_schema

    shape = create_model("Fields", title=(FieldAnswer, FieldAnswer()), total=(FieldAnswer, FieldAnswer()))
    schema = answer_schema(shape)
    assert "$ref" not in json.dumps(schema) and "$defs" not in schema
    assert schema["required"] == ["title", "total"]
    order = schema["properties"]["title"]["required"]
    assert order == ["quote", "value"], "a model answers in this order, so it copies the line before it names the value"


CHARGES = [
    (50, 60, "Invoice", 18),
    (50, 100, "Invoice number: 77-B"),
    (50, 132, "Our charges come to 2,480.00 GBP."),
    (50, 150, "Kindly settle before 30 June 2026."),
]


def test_fenced_answers_are_understood(api, upload) -> None:
    charges = {"value": "2,480.00", "quote": "Our charges come to 2,480.00 GBP."}
    settle = {"value": "30 June 2026", "quote": "Kindly settle before 30 June 2026."}
    answer = {"total_amount": charges, "subtotal": charges, "due_date": settle, "payment_terms": settle, "tax_id": None}
    client = fake_ollama(f"```json\n{json.dumps(answer)}\n```")
    fields = {f["name"]: f["value"] for f in run_with(client, api, upload, factories.pdf(CHARGES))["fields"]}
    assert fields["total_amount"] == 2480 and fields["subtotal"] is None, "the required field gets the only amount"
    assert fields["due_date"] == "2026-06-30" and fields["payment_terms"] is None


def test_a_value_without_its_line_is_not_used(api, upload) -> None:
    """gemma3:1b often answers with the value alone. In the benchmark most of those were wrong."""
    result = run_with(fake_ollama({"total_amount": "2,480.00", "tax_id": None}), api, upload, factories.pdf(CHARGES))
    assert {f["name"]: f["value"] for f in result["fields"]}["total_amount"] is None
    assert "model_suggestions_rejected" in {w["code"] for w in result["warnings"]}


def test_the_quoted_place_is_shown_not_the_first_one() -> None:
    content = read_pdf(factories.pdf([(50, 60, "Order 410.00 of 3 June"), (50, 100, "We ask you for 410.00 in all")]))
    spec = schema_for("invoice").field("total_amount")
    found = ground(Context(content, "en"), spec, FieldAnswer(value="410.00", quote="We ask you for 410.00 in all"))
    assert found.words[0].y0 > 80, "the second line"
    cut = FieldAnswer(value="10.00", quote="10.00 in all")
    assert ground(Context(content, "en"), spec, cut) is None, "part of a number is not a number"


def test_repeating_the_value_earns_no_points() -> None:
    content = read_pdf(factories.pdf([(50, 60, "Our charges come to 2,480.00 GBP.")]))
    ctx, spec = Context(content, "en"), schema_for("invoice").field("total_amount")
    alone = ground(ctx, spec, FieldAnswer(value="2,480.00", quote="2,480.00"))
    line = ground(ctx, spec, FieldAnswer(value="2,480.00", quote="Our charges come to 2,480.00"))
    assert alone.score < line.score


def test_model_can_name_a_document_the_rules_do_not_recognise() -> None:
    """The case the model is there for: ordinary words, no title, no labels."""
    content = read_pdf(
        factories.pdf([(50, 60, "Ridgeway Scaffolding Ltd", 15), (50, 130, "Our charges come to 2,480.00 GBP.")])
    )
    by_rules = classify(content)
    assert by_rules.type == "other" and by_rules.uncertain

    def answering(quote: str) -> Classification | None:
        return suggest_type(fake_ollama({"document_type": "invoice", "quote": quote}), "gemma3:1b", content)

    assert answering("come to 2480.00 GBP").confidence > by_rules.confidence
    assert answering("words that are not there") is None and answering("") is None


def test_an_amount_cannot_pass_for_a_reference_number() -> None:
    content = read_pdf(factories.pdf([(50, 60, "Our charges come to 2,480.00 GBP.")]))
    spec = next(field for field in schema_for("invoice").fields if field.name == "invoice_number")
    assert ground(Context(content, "en"), spec, FieldAnswer(value="2480", quote="come to 2480.00 GBP")) is None


@pytest.mark.parametrize("quote", ["come to 2480.00 GBP", "OUR CHARGES come to 2,480.00"])
def test_evidence_is_the_text_of_the_document_not_of_the_model(quote: str) -> None:
    content = read_pdf(factories.pdf([(50, 60, "Our charges come to 2,480.00 GBP.")]))
    spec = next(field for field in schema_for("invoice").fields if field.name == "total_amount")
    found = ground(Context(content, "en"), spec, FieldAnswer(value="2480.00", quote=quote))
    assert found.value == 2480
    assert "2,480.00" in found.evidence and found.evidence in content.flow.text
