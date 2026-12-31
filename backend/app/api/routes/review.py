"""The review workspace."""

from fastapi import APIRouter

from app.api.deps import PreferencesDep, SessionDep, StorageDep
from app.schemas.review import ApproveRequest, FieldChanges, QueueNeighbours, RejectRequest, ReviewWorkspace
from app.services import review as service

router = APIRouter(prefix="/review", tags=["review"])


@router.get("/{document_id}", response_model=ReviewWorkspace, summary="Everything needed to review a document")
def workspace(document_id: str, session: SessionDep, storage: StorageDep) -> ReviewWorkspace:
    return service.build_workspace(session, storage, document_id)


@router.get("/{document_id}/next", response_model=QueueNeighbours, summary="Find the next document waiting for review")
def following(document_id: str, session: SessionDep) -> QueueNeighbours:
    return service.neighbours(session, document_id)


@router.patch("/{document_id}/fields", response_model=ReviewWorkspace, summary="Save corrected values")
def correct(
    document_id: str, body: FieldChanges, session: SessionDep, storage: StorageDep, preferences: PreferencesDep
) -> ReviewWorkspace:
    service.save_corrections(session, document_id, body.changes, preferences)
    return service.build_workspace(session, storage, document_id)


@router.post("/{document_id}/approve", response_model=ReviewWorkspace, summary="Approve a document")
def approve(
    document_id: str, body: ApproveRequest, session: SessionDep, storage: StorageDep, preferences: PreferencesDep
) -> ReviewWorkspace:
    service.approve(session, document_id, preferences, body.comments, body.acknowledge_issues)
    return service.build_workspace(session, storage, document_id)


@router.post("/{document_id}/reject", response_model=ReviewWorkspace, summary="Reject a document")
def reject(
    document_id: str, body: RejectRequest, session: SessionDep, storage: StorageDep, preferences: PreferencesDep
) -> ReviewWorkspace:
    service.reject(session, document_id, preferences, body.comments)
    return service.build_workspace(session, storage, document_id)


@router.post("/{document_id}/reopen", response_model=ReviewWorkspace, summary="Reopen a decided document")
def reopen(document_id: str, session: SessionDep, storage: StorageDep, preferences: PreferencesDep) -> ReviewWorkspace:
    service.reopen(session, document_id, preferences)
    return service.build_workspace(session, storage, document_id)
