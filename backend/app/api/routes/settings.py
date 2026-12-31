"""Preferences, system status and workspace deletion."""

from fastapi import APIRouter

from app.api.deps import PreferencesDep, SessionDep, StorageDep
from app.core.config import get_settings
from app.core.database import forget_deleted
from app.core.errors import AppError
from app.models.enums import AuditAction
from app.schemas.documents import DeletedResponse
from app.schemas.settings import ClearWorkspaceRequest, SettingsResponse, SystemStatus
from app.services.audit.log import record
from app.services.lifecycle import clear_workspace
from app.services.preferences import Preferences, save_preferences
from app.services.system_status import system_status

router = APIRouter(tags=["settings"])


def _response(preferences: Preferences) -> SettingsResponse:
    limits = get_settings()
    return SettingsResponse(
        preferences=preferences,
        max_upload_mb_ceiling=limits.hard_max_upload_mb,
        max_pages_ceiling=limits.hard_max_pages,
    )


@router.get("/settings", response_model=SettingsResponse, summary="Get preferences")
def read(preferences: PreferencesDep) -> SettingsResponse:
    return _response(preferences)


@router.put("/settings", response_model=SettingsResponse, summary="Replace preferences")
def write(body: Preferences, session: SessionDep, preferences: PreferencesDep) -> SettingsResponse:
    if body.local_model_enabled and not body.local_model:
        raise AppError("Choose a model before turning on the local model.", code="model_required")
    before, after = preferences.model_dump(mode="json"), body.model_dump(mode="json")
    changed = [name for name in after if before[name] != after[name]]
    if changed:
        save_preferences(session, body)
        for name in changed:
            record(
                session,
                AuditAction.SETTINGS_CHANGED,
                actor=body.actor,
                field=name,
                previous=before[name],
                new=after[name],
            )
        session.commit()
    return _response(body)


@router.get("/system/status", response_model=SystemStatus, summary="Run live checks on every component")
def status(session: SessionDep, storage: StorageDep, preferences: PreferencesDep) -> SystemStatus:
    return system_status(session, storage, preferences)


@router.post("/workspace/clear", response_model=DeletedResponse, summary="Delete every document and its history")
def clear(
    body: ClearWorkspaceRequest, session: SessionDep, storage: StorageDep, preferences: PreferencesDep
) -> DeletedResponse:
    if body.confirmation.strip() != preferences.workspace_name:
        raise AppError("The name does not match this workspace, so nothing was deleted.", code="confirmation_mismatch")
    deleted = clear_workspace(session, storage, actor=preferences.actor)
    forget_deleted(session.get_bind())
    return DeletedResponse(deleted=deleted)
