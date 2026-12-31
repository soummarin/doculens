"""Workspace preferences: what a user can change from the Settings page."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import WorkspacePreferences
from app.services.extraction.parsers import CURRENCIES
from app.services.ocr.engine import LANGUAGES

DateFormat = Literal["DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD", "D MMM YYYY"]
TypeChoice = Literal["auto", "invoice", "receipt", "purchase_order", "contract", "insurance_claim", "other"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    workspace_name: str = Field("My workspace", min_length=1, max_length=80)
    reviewer_name: str = Field("", max_length=80)
    default_language: Literal["auto", "en", "fr", "ar"] = "auto"
    date_format: DateFormat = "DD/MM/YYYY"
    default_currency: str = "USD"

    default_document_type: TypeChoice = "auto"
    ocr_languages: list[str] = Field(default_factory=lambda: ["en", "fr", "ar"], min_length=1)
    max_upload_mb: int = Field(25, ge=1)
    max_pages: int = Field(50, ge=1)
    local_model_enabled: bool = False
    local_model: str | None = Field(None, max_length=120)

    retention_days: Literal[30, 90, 180, 365, 730] | None = None
    retention_scope: Literal["originals", "documents"] = "originals"

    @field_validator("default_currency")
    @classmethod
    def _known_currency(cls, value: str) -> str:
        if value.upper() not in CURRENCIES:
            raise ValueError("Choose a supported currency.")
        return value.upper()

    @field_validator("ocr_languages")
    @classmethod
    def _known_languages(cls, value: list[str]) -> list[str]:
        unknown = [code for code in value if code not in LANGUAGES]
        if unknown:
            raise ValueError("Choose supported OCR languages.")
        return list(dict.fromkeys(value))

    @field_validator("max_upload_mb")
    @classmethod
    def _size_ceiling(cls, value: int) -> int:
        ceiling = get_settings().hard_max_upload_mb
        if value > ceiling:
            raise ValueError(f"The upload limit cannot be higher than {ceiling} MB.")
        return value

    @field_validator("max_pages")
    @classmethod
    def _page_ceiling(cls, value: int) -> int:
        ceiling = get_settings().hard_max_pages
        if value > ceiling:
            raise ValueError(f"The page limit cannot be higher than {ceiling}.")
        return value

    @property
    def actor(self) -> str:
        """Name written to the audit log. There are no accounts, so this is self-declared."""
        return self.reviewer_name or "Local user"

    @property
    def day_first(self) -> bool:
        return self.date_format != "MM/DD/YYYY"


def load_preferences(session: Session) -> Preferences:
    row = session.get(WorkspacePreferences, 1)
    return Preferences.model_validate(row.values) if row else Preferences()


def save_preferences(session: Session, preferences: Preferences) -> None:
    row = session.get(WorkspacePreferences, 1)
    values = preferences.model_dump(mode="json")
    if row is None:
        session.add(WorkspacePreferences(id=1, values=values))
    else:
        row.values = values
    session.flush()
