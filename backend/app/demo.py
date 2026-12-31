"""Add the fictional sample documents and read them: ``python -m app.demo``."""

import sys
import time

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.logging import configure_logging
from app.models import Document
from app.models.enums import DocumentStatus
from app.repositories.documents import summarise
from app.services.extraction.schema import schema_for
from app.services.ingestion.service import load_samples
from app.services.ingestion.storage import FileStorage
from app.services.preferences import load_preferences
from app.services.system_status import check_worker
from app.workers.runner import Worker

UNFINISHED = (DocumentStatus.QUEUED, DocumentStatus.PROCESSING)
WAIT_SECONDS = 180


def main() -> int:
    configure_logging("ERROR")
    sessions = get_session_factory()
    with sessions() as session:
        added, present = load_samples(session, FileStorage(), load_preferences(session))
        ids = [document.id for document in added]
        worker_running = check_worker(session).status == "ok"
    if not added and not present:
        print(f"No sample documents in {get_settings().samples_dir.name}/. Create them with: ./doculens samples")
        return 1
    if not added:
        print(f"All {present} sample documents are already in the workspace.")
        return 0

    print(f"Added {len(added)} fictional documents. Reading them now.")
    if worker_running:
        deadline = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < deadline:
            with sessions() as session:
                if not session.scalars(
                    select(Document.id).where(Document.id.in_(ids), Document.processing_status.in_(UNFINISHED))
                ).first():
                    break
            time.sleep(0.5)
    else:
        Worker().drain()

    with sessions() as session:
        documents = session.scalars(
            select(Document).where(Document.id.in_(ids)).order_by(Document.original_filename)
        ).all()
        for item in summarise(session, documents):
            kind = schema_for(item.document_type).label if item.document_type else "Not classified"
            score = f"{item.overall_confidence:.0%}" if item.overall_confidence is not None else "-"
            print(f"  {item.filename:<36} {kind:<18} {item.status.replace('_', ' '):<14} {score}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
