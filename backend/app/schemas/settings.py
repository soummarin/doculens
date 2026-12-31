from typing import Literal

from pydantic import BaseModel, Field

from app.services.preferences import Preferences


class SettingsResponse(BaseModel):
    preferences: Preferences
    max_upload_mb_ceiling: int
    max_pages_ceiling: int


class ClearWorkspaceRequest(BaseModel):
    confirmation: str = Field(description="The exact workspace name.")


class ExportRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=2000)
    format: Literal["csv", "json", "xlsx"]
    layout: Literal["documents", "line_items"] = Field(
        "documents", description="CSV only: one row per document, or per line item."
    )


class CheckResult(BaseModel):
    status: Literal["ok", "warning", "unavailable", "off"]
    summary: str
    detail: str | None = None


class LanguagePack(BaseModel):
    code: str
    label: str
    pack: str
    installed: bool
    enabled: bool


class LocalModelInfo(BaseModel):
    name: str
    size_bytes: int | None
    parameters: str | None


class StorageUsage(BaseModel):
    originals_bytes: int
    derived_bytes: int
    database_bytes: int | None
    documents: int


class SystemStatus(BaseModel):
    version: str
    api: CheckResult
    database: CheckResult
    worker: CheckResult
    ocr: CheckResult
    photo_ocr: CheckResult
    local_model: CheckResult
    languages: list[LanguagePack]
    other_language_packs: int
    local_models: list[LocalModelInfo]
    selected_model: str | None
    queue_length: int
    storage: StorageUsage
