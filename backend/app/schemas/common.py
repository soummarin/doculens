from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict

Item = TypeVar("Item")


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[Item]):
    items: list[Item]
    total: int
    page: int
    page_size: int
    pages: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class Message(BaseModel):
    message: str


class AuditEntry(ApiModel):
    id: int
    document_id: str | None
    document_name: str | None
    action: str
    field_name: str | None
    field_label: str | None = None
    previous_value: Any | None
    new_value: Any | None
    note: str | None
    performed_by: str
    timestamp: datetime
