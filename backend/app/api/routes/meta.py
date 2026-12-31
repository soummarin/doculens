"""Health checks, and the vocabulary the interface is built from."""

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from app import __version__
from app.api.deps import SessionDep
from app.services.extraction.parsers import CURRENCIES
from app.services.extraction.schema import SCHEMAS
from app.services.ocr.engine import LANGUAGES

router = APIRouter(tags=["meta"])


class Health(BaseModel):
    status: str
    version: str


class Readiness(BaseModel):
    status: str
    database: bool


class TypeOut(BaseModel):
    type: str
    label: str
    plural: str


class Choice(BaseModel):
    code: str
    label: str


class ConfidenceBands(BaseModel):
    """A score at or above ``high`` needs a glance; below ``medium`` it needs a real check."""

    high: float
    medium: float


class Meta(BaseModel):
    version: str
    document_types: list[TypeOut]
    languages: list[Choice]
    currencies: list[Choice]
    confidence_bands: ConfidenceBands
    confidence_note: str


@router.get("/health", response_model=Health, summary="Is the API running?")
def health() -> Health:
    return Health(status="ok", version=__version__)


@router.get("/health/ready", response_model=Readiness, summary="Can the API reach its database?")
def ready(session: SessionDep, response: Response) -> Readiness:
    try:
        session.execute(text("SELECT 1 FROM documents LIMIT 1"))
        return Readiness(status="ok", database=True)
    except Exception:
        session.rollback()
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Readiness(status="unavailable", database=False)


@router.get("/meta", response_model=Meta, summary="Document types, languages and currencies")
def meta() -> Meta:
    return Meta(
        version=__version__,
        document_types=[
            TypeOut(type=schema.type, label=schema.label, plural=schema.plural) for schema in SCHEMAS.values()
        ],
        languages=[Choice(code=item.code, label=item.label) for item in LANGUAGES.values()],
        currencies=[Choice(code=code, label=label) for code, label in CURRENCIES.items()],
        confidence_bands=ConfidenceBands(high=0.85, medium=0.65),
        confidence_note=(
            "Scores are estimates built from evidence on the page, such as how clear the label is and whether the amounts add up. "
            "They show what deserves a closer look. They are not statistical probabilities."
        ),
    )
