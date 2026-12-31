"""Bulk export of approved documents."""

from fastapi import APIRouter, Response

from app.api.deps import PreferencesDep, SessionDep
from app.api.downloads import attachment
from app.schemas.settings import ExportRequest
from app.services.export.service import export

router = APIRouter(prefix="/exports", tags=["exports"])


@router.post("", summary="Export selected approved documents")
def create(body: ExportRequest, session: SessionDep, preferences: PreferencesDep) -> Response:
    """Refuses the whole request if any selected document is not approved."""
    result = export(session, body.document_ids, body.format, actor=preferences.actor, layout=body.layout)
    return Response(result.content, media_type=result.media_type, headers=attachment(result.filename))
